"""阶段：函数体最外层的语句按空行（或阶段注释）切成几段，图上一段一栏（docs/graph-schema.md 的 stages）。"""

from __future__ import annotations

import json
from itertools import pairwise
from pathlib import Path

from conftest import analyze_files, fg_of, find_fn
from pystepmap.analyze import analyze_project
from pystepmap.model import from_json, to_json

HELPERS = '''
async def load(x):
    """查询状态"""
async def check(x):
    """参数校验"""
async def save(x):
    """保存结果"""
async def notify(x):
    """发送通知"""
def too_big(x):
    """超过单笔限额？"""
'''


def stages_of(tmp_path, body: str, name: str = "run"):
    return fg_of(tmp_path, HELPERS + body, name).stages


def titles(stages):
    return [s.title for s in stages]


THREE = '''
async def run(x):
    a = await load(x)

    b = await check(a)

    await save(b)
'''


def test_blank_lines_cut(tmp_path):
    st = stages_of(tmp_path, THREE)
    assert titles(st) == ["查询状态", "参数校验", "保存结果"]
    assert {s.source for s in st} == {"auto"}


def test_spans_are_contiguous(tmp_path):
    g = fg_of(tmp_path, HELPERS + THREE, "run")
    st = g.stages
    assert all(a.end_line + 1 == b.line for a, b in pairwise(st))
    assert st[-1].end_line == g.end_line


def test_comment_only_line_does_not_cut(tmp_path):
    st = stages_of(tmp_path, '''
async def run(x):
    a = await load(x)
    # 接着校验
    b = await check(a)

    await save(b)
''')
    assert len(st) == 2


def test_stage_comments_override_blank_lines(tmp_path):
    st = stages_of(tmp_path, '''
async def run(x):
    # pystepmap: 阶段 校验
    a = await load(x)

    b = await check(a)

    # pystepmap：stage 记账
    await save(b)

    await notify(b)
''')
    assert titles(st) == ["校验", "记账"]
    assert {s.source for s in st} == {"comment"}


def test_statements_before_first_stage_comment(tmp_path):
    st = stages_of(tmp_path, '''
async def run(x):
    a = await load(x)
    # pystepmap: 阶段 校验
    b = await check(a)
    # pystepmap: 阶段 记账
    await save(b)
''')
    assert [(s.title, s.source) for s in st] == [("查询状态", "auto"), ("校验", "comment"), ("记账", "comment")]


def test_stage_comment_without_title(tmp_path):
    st = stages_of(tmp_path, '''
async def run(x):
    # pystepmap: 阶段
    a = await load(x)
    # pystepmap: 阶段 记账
    await save(a)
''')
    assert [(s.title, s.source) for s in st] == [("查询状态", "comment"), ("记账", "comment")]


def test_title_drops_trailing_question_mark(tmp_path):
    st = stages_of(tmp_path, '''
async def run(x):
    # 超过单笔限额？
    if too_big(x):
        return {"status": "failed"}

    await save(x)
''')
    assert titles(st) == ["超过单笔限额", "保存结果"]


def test_empty_span_merges_forward(tmp_path):
    src = HELPERS + '''
async def run(x):
    total = 0

    a = await load(x)

    await save(a)
'''
    st = fg_of(tmp_path, src, "run").stages
    assert titles(st) == ["查询状态", "保存结果"]
    assert st[0].line == src.splitlines().index("    total = 0") + 1  # 从没有节点的那一段开始


def test_empty_last_span_merges_backward(tmp_path):
    g = fg_of(tmp_path, HELPERS + '''
async def run(x):
    a = await load(x)

    await save(a)

    total = 0
''', "run")
    assert titles(g.stages) == ["查询状态", "保存结果"]
    assert g.stages[-1].end_line == g.end_line


def test_docstring_is_not_a_stage(tmp_path):
    st = stages_of(tmp_path, '''
async def run(x):
    """编排"""

    a = await load(x)

    await save(a)
''')
    assert titles(st) == ["查询状态", "保存结果"]


def test_single_with_descends(tmp_path):
    st = stages_of(tmp_path, '''
async def run(x):
    async with lock:
        a = await load(x)

        b = await check(a)

        await save(b)
''')
    assert titles(st) == ["查询状态", "参数校验", "保存结果"]


def test_single_with_header_node_does_not_name_the_stage(tmp_path):
    g = fg_of(tmp_path, HELPERS + '''
async def open_session(x):
    """打开会话"""
async def run(x):
    async with await open_session(x) as s:
        a = await load(x)

        await save(a)
''', "run")
    assert "打开会话" in [n.title for n in g.nodes]
    assert titles(g.stages) == ["查询状态", "保存结果"]


def test_single_try_descends_and_handlers_are_the_last_stage(tmp_path):
    """整个流程包在一个 try 里：按 try 里面的语句切，except 那一段另成最后一栏"异常处理"。"""
    st = stages_of(tmp_path, '''
async def run(x):
    try:
        a = await load(x)

        await save(a)
    except ValueError:
        await notify(x)
''')
    assert titles(st) == ["查询状态", "保存结果", "异常处理"]


def test_try_with_one_step_still_splits_off_the_handlers(tmp_path):
    """接口函数常见的写法：try 里一两句，后面一串 except——主体一栏，异常处理一栏。"""
    g = fg_of(tmp_path, HELPERS + '''
async def run(x):
    svc = object()
    try:
        return await load(x)
    except KeyError as e:
        raise await notify(e)
    except Exception as e:
        raise await save(e)
''', "run")
    assert titles(g.stages) == ["查询状态", "异常处理"]
    catch = next(n for n in g.nodes if n.type == "catch")
    assert g.stages[1].line == catch.line


def test_try_finally_only(tmp_path):
    st = stages_of(tmp_path, '''
async def run(x):
    try:
        a = await load(x)
        await check(a)
    finally:
        await save(x)
''')
    assert titles(st) == ["查询状态", "收尾"]


def test_try_inside_with_descends_both(tmp_path):
    st = stages_of(tmp_path, '''
async def run(x):
    async with lock:
        try:
            a = await load(x)

            await save(a)
        except ValueError:
            await notify(x)
''')
    assert titles(st) == ["查询状态", "保存结果", "异常处理"]


def test_a_big_try_in_the_middle_is_flattened(tmp_path):
    """前面有几步、后面一个很长的 try：try 里面超过 6 个节点，摊开按它里面的语句切，finally 另成一段。"""
    st = stages_of(tmp_path, '''
async def run(x):
    a = await load(x)
    if a:
        return {"status": "skipped"}
    conn = await check(x)
    try:
        b = await load(conn)
        if b:
            return {"status": "skipped"}
        c = await check(b)
        if c:
            return {"status": "failed"}
        await save(c)
        await notify(c)
        return {"status": "ok"}
    finally:
        await save(conn)
''')
    # try 前面的那一步（check）和 try 里的第一步、第一个判断连着，是一段
    assert titles(st) == ["查询状态", "参数校验", "参数校验", "保存结果", "收尾"]


def test_a_small_try_stays_with_the_step_before_it(tmp_path):
    st = stages_of(tmp_path, '''
async def run(x):
    a = await load(x)
    if a:
        return {"status": "skipped"}
    b = await check(a)
    try:
        await save(b)
    except ValueError:
        await notify(b)
        return {"status": "failed"}
    await notify(a)
''')
    assert titles(st) == ["查询状态", "参数校验", "发送通知"]


def test_no_blank_lines_cuts_after_each_compound_statement(tmp_path):
    """一个空行都没有：一个步骤连同它后面的判断是一段；连着的两个判断各是一段。"""
    st = stages_of(tmp_path, '''
async def run(x):
    a = await load(x)
    if a:
        return {"status": "skipped"}
    b = await check(a)
    if b:
        return {"status": "failed"}
    # 超过单笔限额？
    if too_big(x):
        return {"status": "failed"}
    await save(b)
    await notify(b)
''')
    assert titles(st) == ["查询状态", "参数校验", "超过单笔限额", "保存结果"]
    assert {s.source for s in st} == {"auto"}


def test_a_huge_blank_line_stage_falls_back_to_structure(tmp_path):
    """只隔了一个空行的长函数：按空行切有一段超过 12 个节点，改成按结构切。"""
    guards = "".join(f"    v{i} = await load(x)\n    if v{i}:\n        return {{'status': 'failed'}}\n" for i in range(6))
    st = stages_of(tmp_path, f'''
async def run(x):
{guards}
    await save(x)
''')
    assert len(st) == 7


def test_fewer_than_two_stages_is_empty(tmp_path):
    assert stages_of(tmp_path, '''
async def run(x):
    a = await load(x)
    await save(a)
''') == []


def test_nested_stage_comment_ignored(tmp_path):
    st = stages_of(tmp_path, '''
async def run(x):
    if x:
        # pystepmap: 阶段 里面
        await load(x)
        await check(x)
    await save(x)
''')
    assert "里面" not in titles(st)
    assert {s.source for s in st} == {"auto"}


def test_stage_comment_above_the_wrapping_with(tmp_path):
    st = stages_of(tmp_path, '''
async def run(x):
    # pystepmap: 阶段 外面
    async with lock:
        a = await load(x)
        # pystepmap: 阶段 里面
        await save(a)
''')
    assert titles(st) == ["外面", "里面"]


def test_stage_comment_is_not_a_node_title(tmp_path):
    g = fg_of(tmp_path, '''
async def run(x):
    # pystepmap: 阶段 校验
    await db.first(x)
    # 先查余额
    # pystepmap: 阶段 记账
    await db.second(x)
''', "run")
    assert not [n.title for n in g.nodes if "pystepmap" in n.title]
    assert "先查余额" in [n.title for n in g.nodes]


def test_transfer_example_has_seven_stages():
    g = analyze_project(Path(__file__).resolve().parents[2] / "examples" / "transfer")
    run = find_fn(g, "TransferWorkflow.run")
    assert titles(run.stages) == ["查询请求状态", "参数校验", "超过单笔限额", "查询可用余额", "需要人工复核", "冻结资金",
                                  "生成记账分录"]


def test_json_roundtrip(tmp_path):
    g = analyze_files(tmp_path, {"app.py": HELPERS + THREE})
    text = to_json(g)
    back = from_json(text)
    run, again = find_fn(g, "run"), find_fn(back, "run")
    assert again.stages == run.stages and len(run.stages) == 3
    data = json.loads(text)
    assert all(("stages" in fn) == (fn["qualname"] == "run") for fn in data["functions"].values())
