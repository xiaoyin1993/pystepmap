"""阶段：把一个函数的流程分成几个大步骤，图上一段一栏。

只看函数体最外层的语句（嵌在 if、for、try 里面的跟着它所在的那条最外层语句走）。三种切法，按这个先后：

1. 按注释切：最外层有 `# pystepmap: 阶段 <标题>`（冒号全角半角都行，"阶段"也可以写 stage）时，只在注释处切；第一行
   阶段注释之前产生节点的语句自成一个阶段。写在嵌套的块里的阶段注释不认。
2. 按空行切：最外层语句之间有空行的地方切开（只有注释的行不算空行）。作者自己分好了段，照他的来——除非切出来不到
   两段，或者有一段太大（超过 BIG_STAGE 个节点：只隔了一两个空行的长函数）。
3. 按结构切：每遇到一条产生节点的复合语句（if、match、for、while、try、with）结束一段，它前面连着的普通语句和它
   算一段——"做一件事，再判断"是一栏。代码里一个空行都没有也分得出来。

最外层的 with / try 包着整个流程（别的最外层语句都不产生节点），或者它里面的节点超过 FLATTEN 个时，把它摊开、
按它里面的语句切；try 的 except / else / finally 另成一段，叫"异常处理"（只有 finally 时叫"收尾"）。可以连着摊开几层
（try 里面套 with）。里面只有几个节点的 try（"执行转账，失败了解冻"）不摊开，和它前面的语句是一段。

相邻两段首尾相接，最后一段到函数末尾。没有节点的段并进后面那一段（最后一段并进前面）；名字是注释里写的标题，
没写时取这一段第一个节点的标题、去掉末尾的问号。不到两段的函数没有阶段。阶段的变化不算流程变化（不进对比）。
"""

from __future__ import annotations

import ast
import re
from itertools import pairwise

from .model import Node, Stage

STAGE_COMMENT = "# pystepmap: 阶段"  # 给人和 AI 看的写法
STAGE_MARK = re.compile(r"^#\s*pystepmap\s*[:：]\s*(?:阶段|stage)\b\s*[:：]?\s*(.*)$", re.IGNORECASE)
BIG_STAGE = 12  # 按空行切出来的一段超过这么多个节点，改成按结构切
MAX_DESCENT = 4  # 最多摊开几层 with / try
FLATTEN = 6  # 一条 with / try 里面超过这么多个节点：它自己就该分几段，摊开
HANDLERS_TITLE, FINALLY_TITLE = "异常处理", "收尾"
_IMPLICIT = {"start", "end:implicit", "end:uncaught"}
_COMPOUND = (ast.If, ast.Match, ast.For, ast.AsyncFor, ast.While, ast.Try, ast.TryStar, ast.With, ast.AsyncWith)
_Start = tuple[int, str, str]  # (第一行, 标题, 来源)


def is_stage_comment(text: str) -> bool:
    """text：去掉首尾空白的一行。"""
    return STAGE_MARK.match(text) is not None


def _is_docstring(st: ast.stmt) -> bool:
    return isinstance(st, ast.Expr) and isinstance(st.value, ast.Constant) and isinstance(st.value.value, str)


def _first_line(st: ast.stmt) -> int:
    """语句的第一行：有装饰器的（内部函数、类）从第一个装饰器算。"""
    return min([st.lineno, *(d.lineno for d in getattr(st, "decorator_list", []))])


def _spans(starts: list[_Start], end: int) -> list[Stage]:
    ends = [nxt[0] - 1 for nxt in starts[1:]] + [end]
    return [Stage(title=t, line=ln, end_line=e, source=src) for (ln, t, src), e in zip(starts, ends, strict=True)]


def split_stages(fn_node: ast.FunctionDef | ast.AsyncFunctionDef, lines: list[str], nodes: list[Node]) -> list[Stage]:
    """只切，不并、不取名（name_stages 做）：title 是注释里写的标题、"异常处理" / "收尾"，或 ""。"""
    real = sorted(n.line for n in nodes if n.sid not in _IMPLICIT and n.line > 0)

    def count(lo: int, hi: int) -> int:
        return sum(1 for ln in real if lo <= ln <= hi)

    def has_nodes(st: ast.stmt) -> bool:
        return count(_first_line(st), st.end_lineno) > 0

    indents: set[int] = set()  # 认阶段注释的缩进：摊开过的每一层
    # 摊开之后的语句序列。每项：(语句, None)，或者 (None, 一段 except / finally 的开头)——它和它后面那条语句都另起一段
    seq: list[tuple[ast.stmt | None, _Start | None]] = []

    def flatten(body: list[ast.stmt], depth: int) -> None:
        if not body:
            return
        indents.add(body[0].col_offset)
        busy = [st for st in body if has_nodes(st)]
        for st in body:
            wraps = isinstance(st, ast.With | ast.AsyncWith | ast.Try | ast.TryStar)
            inner = count(st.body[0].lineno, st.body[-1].end_lineno) if wraps else 0
            # 包着整个流程的，或者里面的节点多到自己就该分几段的 with / try：摊开，按它里面的语句切
            if wraps and depth < MAX_DESCENT and has_nodes(st) and (len(busy) == 1 or inner > FLATTEN):
                flatten(st.body, depth + 1)
                if isinstance(st, ast.Try | ast.TryStar):
                    after = [*st.orelse, *st.finalbody]
                    if st.handlers:
                        seq.append((None, (st.handlers[0].lineno, HANDLERS_TITLE, "auto")))
                    elif after:  # else / finally 那一行在它里面第一条语句的上面
                        seq.append((None, (max(st.body[-1].end_lineno + 1, after[0].lineno - 1), FINALLY_TITLE, "auto")))
            else:
                seq.append((st, None))

    flatten(list(fn_node.body), 0)
    while seq and seq[0][0] is not None and _is_docstring(seq[0][0]):
        seq.pop(0)
    stmts = [st for st, _ in seq if st is not None]
    if not stmts:
        return []
    end = fn_node.end_lineno
    first = _first_line(stmts[0])

    def mark_at(i: int) -> re.Match | None:
        """第 i 行（从 1 起）是写在这几层的阶段注释时，它的匹配。"""
        row = lines[i - 1] if 0 < i <= len(lines) else ""
        if len(row) - len(row.lstrip()) not in indents:
            return None
        return STAGE_MARK.match(row.strip())

    # 每条语句上方的空当：(上一条语句之后的第一行, 这条语句的第一行)。第一条上方从函数头找起（含包着它的那几行）
    gaps = [(fn_node.lineno + 1, first)] + [(a.end_lineno + 1, _first_line(b)) for a, b in pairwise(stmts)]
    marks = [(i, m) for lo, hi in gaps for i in range(lo, hi) if (m := mark_at(i))]
    if marks:  # 作者自己定了栏：只在注释处切，不另加"异常处理"
        starts: list[_Start] = [(first, "", "auto")] if first < marks[0][0] else []
        return _spans(starts + [(i, m.group(1).strip(), "comment") for i, m in marks], end)

    # 不论哪种切法都要另起一段的地方：except / finally 那一段，和它后面的那条语句
    forced: list[_Start] = [(first, "", "auto")]
    after_tail = False
    for st, tail in seq:
        if tail is not None:
            forced.append(tail)
            after_tail = True
        elif after_tail:
            forced.append((_first_line(st), "", "auto"))
            after_tail = False

    def merged(extra: list[_Start]) -> list[_Start]:
        by_line = {s[0]: s for s in extra}
        by_line.update({s[0]: s for s in forced})
        return [by_line[k] for k in sorted(by_line)]

    blank: list[_Start] = []
    for (lo, hi), st in zip(gaps[1:], stmts[1:], strict=True):
        empty = [i for i in range(lo, hi) if not lines[i - 1].strip()]
        if empty and empty[-1] + 1 <= _first_line(st):
            blank.append((empty[-1] + 1, "", "auto"))  # 紧挨在语句上方的注释跟着这条语句
    struct = [(_first_line(b), "", "auto") for a, b in pairwise(stmts) if isinstance(a, _COMPOUND) and has_nodes(a)]

    def sizes(starts: list[_Start]) -> list[int]:
        """每一段里的节点数（没有节点的段不算）。"""
        ends = [nxt[0] - 1 for nxt in starts[1:]] + [end]
        return [c for (ln, _, _), e in zip(starts, ends, strict=True) if (c := count(ln, e))]

    by_blank, by_struct = merged(blank), merged(struct)
    if len(sizes(by_blank)) >= 2 and max(sizes(by_blank)) <= BIG_STAGE:
        return _spans(by_blank, end)
    return _spans(by_struct if len(sizes(by_struct)) >= 2 else by_blank, end)


def name_stages(spans: list[Stage], nodes: list[Node]) -> list[Stage]:
    """并掉没有节点的段、取名；结果不到 2 个时返回 []。"""
    if len(spans) < 2:
        return []
    real = sorted((n for n in nodes if n.sid not in _IMPLICIT and n.line >= spans[0].line), key=lambda n: n.line)
    out: list[Stage] = []
    carry: int | None = None  # 前面没有节点的段的第一行，并给后面第一个有节点的段
    for s in spans:
        inside = [n for n in real if s.line <= n.line <= s.end_line]
        line = s.line if carry is None else carry
        if not inside:
            carry = line
            continue
        carry = None
        title = s.title or inside[0].title.rstrip("？?").rstrip()
        out.append(Stage(title=title, line=line, end_line=s.end_line, source=s.source))
    if out:
        out[-1].end_line = spans[-1].end_line
    return out if len(out) >= 2 else []
