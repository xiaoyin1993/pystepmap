"""业务需求：先设计流程，实现后对照（设计见 docs/superpowers/specs/2026-11-18-requirements-design.md）。

需求存在被分析的项目里：<项目>/.pystepmap/requirements/<编号>-<短标题>.md，一条一个文件：

    # 大额转账要人工复核

    - 编号：R003
    - 状态：已确认
    - 功能线：账户转账

    ## 说明

    单笔超过 5 万的转账先交人工复核。

    ## 设计的流程

    ```flow
    步骤：参数校验
    判断：需要人工复核？
      是：
        步骤：提交人工复核
        结局（跳过）：已提交人工复核
    步骤：执行转账
    结局（成功）：转账完成
    ```

流程的写法（缩进文本，行首关键字，冒号、括号全角半角都认，缩进用空格）：
- `步骤：标题`，下面可以缩进一个 `失败时：`，带一段这一步出错（抛出异常被接住）之后的内容；`判断：标题`，下面缩进的
  `是：` / `否：` 各带一段更深一层的内容；`循环：标题`，下面缩进的是循环体；`结局（成功 | 跳过 | 失败）：标题`。
- 一段内容从上到下依次执行；判断的分支里没有走到结局的，走完回到判断后面的那一行；没写的分支就是直接往下走。
- 标题就是图上节点的标题。不写变量、参数、代码。

对照（compare）：设计的节点和实现的图按"类型 + 标题"配对（标题去掉空白和句末标点，问号不分全角半角），报告：
- missing：设计里有、实现里没有的步骤 / 判断 / 循环 / 结局（在这条功能线的根函数和它派发的任务里都找不到）；
- extra：功能线的根函数里有、设计里没有的（只看带中文标题的步骤 / 判断 / 循环 / 结局；"执行到函数末尾"、
  "未捕获异常退出"这类隐含结局和捕获节点不算）；
- retitled：位置相同、只有标题不一样——设计里缺的一个节点和根函数里多出来的一个同类节点在同一个位置上（_retitled：
  把实现里那个当成设计里的这个，经过它的设计的路都走得通，候选唯一），并成一处，不再报成一个 missing 加一个 extra；
  `return 步骤()` 的结局标题是从步骤标题来的（"返回「步骤标题」的结果"），跟着变的结局并进步骤那一处（folded）。
  不下结论是改了标题没有重画设计、还是这一步还没照设计改；经过它的路照常比走向，设计的结局照样找得到实现里的节点；
- kind：结局的分类不一样（设计是失败，实现是跳过）；
- order：走向不一致——（几条路都走不通、而且拿掉同一个节点之后都走得通时，只报这一个节点"位置和设计不一样"，
  见 _misplaced）设计里到某个结局的一条路上依次经过的节点（判断带着走的是"是"还是"否"），在根函数里到
  同一个结局的任何一条路上都不是按这个顺序、这些分支出现的。路上配不上的步骤 / 循环（已经在 missing 里）先拿掉再比；
  路上有配不上的判断时这条路不比（实现里没有它，两个分支分不开），在 notes 里说明。
功能线找不到时所有设计的节点都算 missing，并说明。局限：靠标题配对，标题改了、位置又认不出来（同一个位置上多出来不止
一个、设计的节点一个都没对上）就配不上；循环只比有没有、不比次数；
走向只在根函数里比（派发出去的任务里的顺序不比）。

项目用 OpenSpec 管需求时不用另写需求文件：OpenSpec 的 Markdown 文件（openspec/changes/<变更>/ 下的；openspec/specs/ 下的；
已归档的 openspec/changes/archive/<变更>/ 下的也读，编号是 archive/<变更名>，状态"已归档"，排在最后——见下面"已归档的设计"）
里每个 ```flow 代码块就是一条需求，写法同上，块里第一行写 `功能线：账户转账`。编号是变更名
（一个变更里有几块时第二块起是 `变更名#2`；specs 下的是 `specs/<能力名>`），标题是变更名加代码块上方最近的标题（同一个小节里放了
几块时改用各自写的功能线，免得重名）。
状态不存在文件里（变更的进度由 OpenSpec 管）：进行中的变更按"已确认"对照，specs 下的按"已实现"对照。
删掉一条功能线写一个删除块：块里 `功能线：账户转账` 下面只有一行 `删除`（deletes）。它也是一条需求，标题末尾带"（删除）"，
对照反过来——图上没有这条功能线才对得上，还在时一处 not_deleted；不画设计图。只写一个 `### <功能线>（删除）` 小节、
不写删除块的旧写法由 deletion_headings 认出来，只用来找已归档的设计"后来被谁删了"。
已归档的设计（load_requirements 里 _link_later 填）：之后第一个动过同一条功能线的已归档变更（或 specs/）是 later.next——
写了同名功能线的 flow 块是改过（和那一版设计直接比，不再和现在的代码比），删除块或"（删除）"小节是删掉了；没有这些块时
再看已归档变更的正文（prose_events，宁可认不出，不能认错）："「旧名字」改名为「新名字」"这样紧挨着写的是改名，"删除一条
功能线："下面的列表项、"删掉功能线「旧名字」"这样的一句是删掉了；说的是步骤、函数、字段，说没改、没删、保留的，只是提到的，都
不算。先后按目录名开头的日期、再按目录第一次进 git 的时间（没提交的最新）；同一天又分不清先后（同一个提交、没有 git）
时不下结论，记进 unordered。之后没有变更再动它的是这条线最新的一版，照常和代码对照（对不上时说 ARCHIVED_DRIFT / ARCHIVED_GONE）。

只用标准库；只读项目文件——写文件只有 save_requirement，由调用方（MCP 的保存工具）明确调用，只写
.pystepmap/requirements/，不写 OpenSpec 的文件。
"""

from __future__ import annotations

import math
import re
import subprocess
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from pathlib import Path

from .model import FunctionGraph, Node, ProjectGraph

DIR = ".pystepmap/requirements"
ARCHIVE_DIR = "archive"  # openspec/changes/archive/：已归档的变更
ARCHIVED = "已归档"  # 已归档的变更里的流程的状态（不在 STATUSES 里：不能存成这个状态，对照结果也不改它）
OPENSPEC_DIR = "openspec"  # 项目用 OpenSpec 时，它的文件里的 ```flow 代码块也是需求
MAX_OPENSPEC_FILES = 5000  # openspec/ 下最多看这么多个 Markdown 文件
STATUSES = ("草稿", "已确认", "已实现", "已完成")
END_KINDS = {"成功": "ok", "跳过": "skipped", "失败": "failed"}
END_NAMES = {v: k for k, v in END_KINDS.items()}
TYPE_NAMES = {"step": "步骤", "cond": "判断", "loop": "循环", "end": "结局"}
MAX_PATHS = 2000  # 设计的流程最多展开这么多条路；再多就不比走向（判断一个接一个、都不带结局时路数翻倍）
MAX_RETITLE = 5000  # 设计里缺的 × 实现里多的 × 设计的路数超过这么多，就不找"位置相同、只有标题不一样"的（那是重写，不是改标题）
MAX_FILE = 200_000  # 需求文件最大字节数（再大不读）
_ID = re.compile(r"^R\d{3,}$")
_CJK = re.compile(r"[一-鿿]")
_COLON = "：:"


class RequirementError(ValueError):
    """需求写不了：编号、状态不合法，或者流程解析不了。"""


@dataclass
class Item:
    """设计流程里的一个节点。kind：step / cond / loop / end。"""

    kind: str
    title: str
    line: int  # 在流程文本里的行号（从 1 起）
    end_kind: str = ""  # 结局：ok / skipped / failed
    yes: list[Item] = field(default_factory=list)  # 判断的"是"分支
    no: list[Item] = field(default_factory=list)  # 判断的"否"分支
    body: list[Item] = field(default_factory=list)  # 循环体
    fail: list[Item] = field(default_factory=list)  # 步骤的"失败时"


@dataclass
class Requirement:
    id: str
    title: str
    status: str
    line: str  # 功能线：标题、sid 或入口函数的限定名（空 = 没写）
    description: str
    flow_text: str
    file: str = ""  # 相对项目根目录的路径
    items: list[Item] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)  # 文件、流程哪里读不懂（有的话不对照）
    text: str = ""  # 文件的原文（从文件读出来的才有；给界面看）
    source: str = "pystepmap"  # pystepmap：.pystepmap/requirements/ 里的文件；openspec：OpenSpec 文件里的 flow 代码块
    archived: bool = False  # OpenSpec 已归档的变更（openspec/changes/archive/<变更>/）里的：当时的设计，列出来但和正在做的分开
    deletes: bool = False  # OpenSpec 的删除块（功能线下面只有一行「删除」）：这个变更删掉这条功能线，对照时代码里没有它才对
    later: Later | None = None  # 已归档的：之后的变更怎么动了这条功能线（_link_later 填；没有时这一版就是最新的）
    unordered: list[str] = field(default_factory=list)  # 已归档的：同一天归档、分不清先后、也写了这条线的变更（change_label）
    also_changing: list[str] = field(default_factory=list)  # 已归档的最新一版：进行中的变更里也写了这条线的变更名
    history: list[HistoryStep] = field(default_factory=list)  # 已归档、specs/ 的：这条线从最早一版到最后的整条变化（_link_later 填）


@dataclass
class Difference:
    kind: str  # missing / extra / retitled / kind / order / no_line；删除块：not_deleted
    text: str  # 给人看的一句
    type: str = ""  # 节点类型 step / cond / loop / end
    title: str = ""  # retitled：设计里的标题
    node: str = ""  # extra、kind、retitled：实现里那个节点的 sid
    folded: list[tuple[str, str]] = field(default_factory=list)  # retitled：并进这一处的设计节点 (类型, 标题)——标题跟着它变的结局


@dataclass
class Comparison:
    line_sid: str = ""  # 对上的功能线（没找到时空）
    line_title: str = ""
    differences: list[Difference] = field(default_factory=list)
    outcomes: list[tuple[str, str, str]] = field(default_factory=list)  # 设计的结局：(标题, 分类, 实现里的节点 sid 或 "")
    notes: list[str] = field(default_factory=list)
    deletes: bool = False  # 删除块的对照：没有找到功能线才是对的

    @property
    def matches(self) -> bool:
        return (bool(self.line_sid) or self.deletes) and not self.differences


@dataclass
class Version:
    """一条功能线在某个变更里的一版（_link_later 用）。"""

    change: str  # 编号前缀：archive/<目录名> 或 specs/<能力>
    kind: str  # changed（写了整条流程）/ deleted（删除块、"（删除）"小节或正文）/ renamed（正文里写了改名）
    req: Requirement | None  # 那一版的需求（flow 块、删除块；renamed 是新名字那块 flow）；"（删除）"小节、正文里的删除时 None
    file: str  # 那一版所在的文件（相对项目根）
    to: str = ""  # renamed：新名字（原样的标题）
    evidence: str = ""  # 从正文认出来的：原句（去掉列表符号、合并空白）；flow 块、删除块、小节来的为空


@dataclass
class Later:
    """一条已归档的需求之后，同一条功能线怎么样了。"""

    next: Version  # 之后第一个动过这条线的
    latest: Version | None  # 这条线最后一版；就是 next、或者最后几版分不清先后时 None
    differences: list[Difference]  # next 改过、两版都读得懂时：later_removed / later_added / later_kind
    notes: list[str]


@dataclass
class HistoryStep:
    """一条功能线整条变化里的一步（Requirement.history）。"""

    change: str
    kind: str  # first（最早一版）/ changed / renamed / deleted
    title: str  # 这一步之后功能线的标题（renamed 是新名字）
    req: Requirement | None  # 那一版的需求（能点过去看）；"（删除）"小节、正文里的删除时 None
    file: str
    differences: list[Difference]  # 和前一步的设计比（两版都读得懂时）
    evidence: str  # 从正文认出来的原句


# 已归档的最新一版（之后没有变更再动它）和代码对不上时的说法：不替人下结论
ARCHIVED_DRIFT = "最后一次设计之后代码又变了：可能是代码要改，也可能是后来的变更改了标题、没有重画设计"
ARCHIVED_GONE = "现在的代码里没有这条功能线了，归档里查不到是哪个变更删的或改了名"
_DATED = re.compile(r"^(\d{4}-\d{2}-\d{2})-(.+)$")  # 归档目录名：OpenSpec 归档时加的日期 + 变更名


# ---------- 读文件 ----------

def _norm(title: str) -> str:
    """配对用的标题：去掉空白、反引号，问号不分全角半角，去掉句末的句号、分号。"""
    s = "".join(title.replace("`", "").split()).replace("?", "？")
    return s.rstrip("。；;.")


def parse_flow(text: str) -> tuple[list[Item], list[str]]:
    """流程文本 → (节点树, 读不懂的地方)。有读不懂的地方时节点树不可靠，调用方不该拿去对照。"""
    errors: list[str] = []
    rows: list[tuple[int, int, str]] = []  # (行号, 缩进, 内容)
    for no, raw in enumerate(text.splitlines(), 1):
        if not raw.strip() or raw.strip().startswith("#"):
            continue
        if "\t" in raw[: len(raw) - len(raw.lstrip())]:
            errors.append(f"第 {no} 行：缩进要用空格，不要用制表符")
            continue
        rows.append((no, len(raw) - len(raw.lstrip(" ")), raw.strip()))
    pos = 0

    def head(content: str) -> tuple[str, str, str]:
        """(关键字, 括号里的, 冒号后面的)；不是"关键字：……"的样子时关键字为空。"""
        m = re.match(r"^(步骤|判断|循环|结局|失败时|是|否)\s*(?:[（(]\s*([^）)]*)\s*[）)])?\s*[：:]\s*(.*)$", content)
        return (m.group(1), (m.group(2) or "").strip(), m.group(3).strip()) if m else ("", "", "")

    def block(indent: int) -> list[Item]:
        nonlocal pos
        out: list[Item] = []
        while pos < len(rows):
            no, ind, content = rows[pos]
            if ind < indent:
                break
            if ind > indent:
                errors.append(f"第 {no} 行：缩进多了（上一行不是判断的分支、也不是循环）")
                pos += 1
                continue
            key, paren, rest = head(content)
            if key in ("", "是", "否", "失败时"):
                errors.append(f"第 {no} 行：读不懂 {content!r}——每行以 步骤： / 判断： / 循环： / 结局（成功|跳过|失败）： 开头"
                              if key == "" else f"第 {no} 行：{key}： 只能写在{'步骤' if key == '失败时' else '判断'}的下面")
                pos += 1
                continue
            if not rest:
                errors.append(f"第 {no} 行：{key} 没有写标题")
            pos += 1
            if out and out[-1].kind == "end":
                errors.append(f"第 {no} 行：前面已经是结局，这一行走不到")
            if key == "步骤":
                item = Item("step", rest, no)
                if pos < len(rows) and rows[pos][1] > indent and head(rows[pos][2])[0] == "失败时":
                    fno, find, fcontent = rows[pos]
                    if head(fcontent)[2]:
                        errors.append(f"第 {fno} 行：失败时： 后面不要接内容，内容写在下一行并再缩进一层")
                    pos += 1
                    item.fail = block(_deeper(find))
                    if not item.fail:
                        errors.append(f"第 {fno} 行：失败时： 下面没有内容")
                out.append(item)
            elif key == "结局":
                if paren not in END_KINDS:
                    errors.append(f"第 {no} 行：结局要写成 结局（成功）： / 结局（跳过）： / 结局（失败）：")
                out.append(Item("end", rest, no, end_kind=END_KINDS.get(paren, "ok")))
            elif key == "循环":
                item = Item("loop", rest, no)
                item.body = block(_deeper(indent))
                out.append(item)
            else:
                item = Item("cond", rest, no)
                seen: set[str] = set()
                while pos < len(rows) and rows[pos][1] > indent:
                    bno, bind, bcontent = rows[pos]
                    bkey, _, brest = head(bcontent)
                    if bkey not in ("是", "否"):
                        errors.append(f"第 {bno} 行：判断的下面只能是 是： 或 否：，然后再缩进一层写内容")
                        pos += 1
                        continue
                    if bkey in seen:
                        errors.append(f"第 {bno} 行：{bkey}： 写了两次")
                    seen.add(bkey)
                    if brest:
                        errors.append(f"第 {bno} 行：{bkey}： 后面不要接内容，内容写在下一行并再缩进一层")
                    pos += 1
                    inner = block(_deeper(bind))
                    if bkey == "是":
                        item.yes = inner
                    else:
                        item.no = inner
                out.append(item)
        return out

    def _deeper(indent: int) -> int:
        return rows[pos][1] if pos < len(rows) and rows[pos][1] > indent else indent + 1

    items = block(rows[0][1] if rows else 0)
    if not rows:
        errors.append("流程是空的")
    return items, errors


def parse_requirement(text: str, file: str = "") -> Requirement:
    """需求文件的内容 → Requirement。读不懂的地方记在 errors 里，不抛异常。"""
    title, meta, sections, current, fence = "", {}, {}, "", False
    for raw in text.splitlines():
        if raw.strip().startswith("```"):
            fence = not fence
            if current == "设计的流程":
                continue
        if not fence and raw.startswith("# ") and not title:
            title = raw[2:].strip()
        elif not fence and raw.startswith("## "):
            current = raw[3:].strip()
            sections[current] = []
        elif current:
            sections[current].append(raw)
        else:
            m = re.match(r"^\s*[-*]\s*(编号|状态|功能线)\s*[：:]\s*(.*)$", raw)
            if m:
                meta[m.group(1)] = m.group(2).strip()
    flow_text = "\n".join(sections.get("设计的流程", [])).strip("\n")
    r = Requirement(id=meta.get("编号", ""), title=title, status=meta.get("状态", ""), line=meta.get("功能线", ""),
                    description="\n".join(sections.get("说明", [])).strip(), flow_text=flow_text, file=file)
    if not title:
        r.errors.append("没有标题（第一行写 # 标题）")
    if not _ID.match(r.id):
        r.errors.append(f"编号要写成 R 加至少三位数字（- 编号：R001），现在是 {r.id!r}")
    if r.status not in STATUSES:
        r.errors.append(f"状态要是 {' / '.join(STATUSES)} 之一，现在是 {r.status!r}")
    if "设计的流程" not in sections:
        r.errors.append("没有「## 设计的流程」一节")
    else:
        r.items, errors = parse_flow(flow_text)
        r.errors += [f"设计的流程 {e}" for e in errors]
    return r


_FENCE = re.compile(r"^(`{3,}|~{3,})\s*([^\s`]*)")
_LINE_HEAD = re.compile(r"^\s*功能线\s*[：:]\s*(.*)$")
_DELETE = re.compile(r"^[（(]?\s*删除\s*[）)]?\s*[：:]?$")  # 删除块里那一行
_DELETED_HEADING = re.compile(r"^(.*?)\s*[（(]\s*删除\s*[）)]$")  # 旧写法：小节标题 "<功能线>（删除）"


def flow_blocks(text: str) -> list[tuple[str, str]]:
    """Markdown 里的 ```flow 代码块（~~~ 也认）：[(代码块上方最近的标题，没有时 "", 块里的文本)]。别的代码块里的
    标题、围栏不算。"""
    out: list[tuple[str, str]] = []
    heading, fence, is_flow, buf = "", "", False, []
    for raw in text.splitlines():
        s = raw.strip()
        if fence:
            if s.startswith(fence) and not s.strip(fence[0]):
                if is_flow:
                    out.append((heading, "\n".join(buf)))
                fence = ""
            else:
                buf.append(raw)
        elif m := _FENCE.match(s):
            fence, is_flow, buf = m.group(1), m.group(2).lower() == "flow", []
        elif s.startswith("#"):
            heading = s.lstrip("#").strip()
    return out


def deletion_headings(text: str) -> list[str]:
    """Markdown 里代码围栏之外、以「（删除）」结尾的标题：去掉这个后缀的标题文字（"### 把 Key 转为服务 Key（删除）" →
    "把 Key 转为服务 Key"）。删掉一条功能线的旧写法——只写一个这样的小节、不写删除块——靠它认出来。"""
    out: list[str] = []
    fence = ""
    for raw in text.splitlines():
        s = raw.strip()
        if fence:
            if s.startswith(fence) and not s.strip(fence[0]):
                fence = ""
        elif m := _FENCE.match(s):
            fence = m.group(1)
        elif s.startswith("#") and (h := _DELETED_HEADING.match(s.lstrip("#").strip())) and h.group(1).strip():
            out.append(h.group(1).strip())
    return out


_LIST_ITEM = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+(.*)$")
_RENAME_WORDS = ("改名", "更名", "重命名", "改叫")
# 说删掉一条功能线的词；后面紧跟"里、上、中、内、下、的"时说的是线上的东西（去掉功能线上的判断），不算
_DELETE_LINE = re.compile(r"(删除|删掉|去掉)了?(一条|这条|整条|几条|两条|三条|\d+条)?功能线(?![里上中内下的])")
_LEAD_COUNT = {"一条": 1, "这条": 1, "整条": 1, "两条": 2, "三条": 3}
_PUNCT = "，。；：,.;:！!？、（()）"
_QUOTES = "「」“”\"『』'‘’"
_NEGATION = re.compile(r"[不没未别]|无需|无须")
_ON_LINE = re.compile(r"步骤|判断|循环|结局|节点")  # 说的是线上的东西
_NOT_LINE = re.compile(_ON_LINE.pattern + r"|字段|函数|参数|接口|方法|变量|文件")  # 线上的东西或者代码
_KEEP = re.compile(r"保留|留着|不动|不删|不变")
_LINE_SUBJECT = re.compile(r"(这条|整条|那条)?(功能)?线?的?(标题|名字|名称)?")
_RENAME_TAIL = re.compile(r"(为|成|叫)?[：:]?[「“\"『'‘]?")
_DELETE_TAIL = re.compile(r"[：:]?[「“\"『'‘]?")


def prose_units(text: str) -> list[tuple[str, str]]:
    """Markdown 正文切成一段一段（代码围栏里的不算）：[(kind, 文字)]，kind 是 item（顶格的列表项连着它折行的续行）、
    subitem（缩进两格以上的子项）、para（普通段落）、heading（标题）。文字去掉列表符号、标题的 #，空白合并成一个空格。"""
    out: list[tuple[str, str]] = []
    kind, buf, fence = "", [], ""

    def flush() -> None:
        nonlocal kind, buf
        if kind and (s := " ".join(" ".join(buf).split())):
            out.append((kind, s))
        kind, buf = "", []

    for raw in text.splitlines():
        s = raw.strip()
        if fence:
            if s.startswith(fence) and not s.strip(fence[0]):
                fence = ""
        elif m := _FENCE.match(s):
            flush()
            fence = m.group(1)
        elif not s:
            flush()
        elif s.startswith("#"):
            flush()
            out.append(("heading", " ".join(s.lstrip("#").split())))
        elif m := _LIST_ITEM.match(raw):
            flush()
            wide = raw.expandtabs(4)
            kind, buf = "subitem" if len(wide) - len(wide.lstrip()) >= 2 else "item", [m.group(1)]
        elif kind:
            buf.append(s)
        else:
            kind, buf = "para", [s]
    flush()
    return [(k, s) for k, s in out if s]


def _plain(text: str) -> str:
    """正文里找功能线名字用的写法：同 _norm，但不去掉句末的标点（位置要留着）。"""
    return "".join(text.replace("`", "").split()).replace("?", "？")


def _mentions(unit: str, names: list[str]) -> list[tuple[int, str]]:
    """一段里出现的候选名字（_norm 过的）：[(位置, 名字)]，按位置排；被更长的候选名字包住的那次出现不算。"""
    found = []
    for name in names:
        start = unit.find(name)
        while start >= 0:
            found.append((start, start + len(name), name))
            start = unit.find(name, start + 1)
    kept = [(s, n) for s, e, n in found
            if not any(s2 <= s and e <= e2 and e2 - s2 > e - s for s2, e2, _ in found)]
    return sorted(kept)


def _name_at(flat: str, pos: int, names: list[str]) -> str:
    """flat 里从 pos 起最长的候选名字；后面紧跟着一段的末尾、引号或标点才算（"订单退款两条"里的不算），没有时是空串。"""
    name = max((n for n in names if flat.startswith(n, pos)), key=len, default="")
    end = pos + len(name)
    return name if name and (end == len(flat) or flat[end] in _QUOTES + _PUNCT) else ""


_CLAUSE_END = re.compile(f"[{re.escape(_PUNCT)}]")


def _clause(text: str, names: list[str]) -> str:
    """text 按标点切开的最后一小句，去掉引号和候选名字（names 要长的在前；名字里的"不"不当否定）。"""
    last = _CLAUSE_END.split(text)[-1]
    for name in names:
        if name in last:
            last = last.replace(name, "")
    return "".join(c for c in last if c not in _QUOTES)


def _renamed(flat: str, word: int, old: dict[str, str], new: dict[str, str], names: list[str],
             seen: list[tuple[int, str]]) -> tuple[str, str] | None:
    """改名的词在 word 处：前面恰好一个旧名字，并且紧挨着（中间只有引号、标点，或者"这条功能线""功能线"之类，不说步骤、函数、
    字段这些）；这个词所在的小句里没有否定（不、没、未……）；词后面隔着"为 / 成 / 叫"、冒号、引号紧跟一个新名字。"""
    before = list(dict.fromkeys(n for s, n in seen if s < word and n in old))
    if len(before) != 1 or _NEGATION.search(_clause(flat[:word], names)):
        return None
    was = before[0]
    gap = flat[max(s for s, n in seen if n == was and s < word) + len(was):word]
    last = _clause(gap, names)
    near = all(c in _QUOTES + _PUNCT for c in gap) or "功能线" in last or bool(last and _LINE_SUBJECT.fullmatch(last))
    if not near or _NOT_LINE.search(last):
        return None
    word_end = word + next(len(w) for w in _RENAME_WORDS if flat.startswith(w, word))
    to = _name_at(flat, _RENAME_TAIL.match(flat, word_end).end(), names)
    return (was, to) if to in new and to != was else None


def _deleted(flat: str, said: re.Match[str], old: dict[str, str], names: list[str], olds: list[str]) -> str:
    """一句里说删掉功能线（said）：前面这一小句没有否定、整句不说步骤判断这些，说删除的词后面（隔着冒号、引号）紧跟一个旧
    名字，并且这句只提到这一个旧名字。认出来时返回它，否则空串。"""
    if _NEGATION.search(_clause(flat[:said.start()], names)) or _ON_LINE.search(flat):
        return ""
    was = _name_at(flat, _DELETE_TAIL.match(flat, said.end()).end(), names)
    return was if was in old and olds == [was] else ""


def prose_events(text: str, old: dict[str, str], new: dict[str, str]) -> list[tuple[str, str, str, str]]:
    """已归档变更的正文里写的改名、删除（宁可认不出，不能认错）。old：之前有、这个变更里没有 flow 块的功能线；new：这个
    变更里 flow 块的功能线；都是 {_norm(标题): 标题}。返回 [("renamed", 旧, 新, 原句) | ("deleted", 旧, "", 原句)]（旧、新是
    _norm 过的）。
    改名（_renamed）：一段里第一个"改名 / 更名 / 重命名 / 改叫"，"「旧名字」改名为「新名字」"这样紧挨着写。
    删除：一句里"删掉功能线「旧名字」"（_deleted）；或者只写了"删除一条功能线："（说删除的词后面只有冒号）的段落下面，顶格的
    列表项里恰好一个旧名字、是这一项第一个提到的名字、没说保留 / 不动、没说步骤判断这些——引子说了几条（一条、两条……）而认出来的
    条数不一样时都不算。缩进的子项不当要删的线，也不打断引子；下一个段落或标题结束引子。"""
    whole = _plain(text)
    # 这份正文里出现过的候选名字（长的在前）：之后每一段只找它们。一段的写法（_plain）是整篇写法的一部分，不会漏
    names = sorted((n for n in {**old, **new} if n and n in whole), key=len, reverse=True)
    out: list[tuple[str, str, str, str]] = []
    lead: tuple[int | None, list[tuple[str, str, str, str]]] | None = None  # 引子说了几条、下面认出来的

    def close_lead() -> None:
        nonlocal lead
        if lead is not None and lead[0] in (None, len(lead[1])):
            out.extend(lead[1])
        lead = None

    for kind, unit in prose_units(text):
        if kind in ("para", "heading"):
            close_lead()
        flat = _plain(unit)
        word = min((i for w in _RENAME_WORDS if (i := flat.find(w)) >= 0), default=-1)
        said = _DELETE_LINE.search(flat)
        under_lead = kind == "item" and lead is not None
        if word < 0 and said is None and not under_lead:
            continue
        seen = _mentions(flat, names)
        olds = list(dict.fromkeys(n for _, n in seen if n in old))
        if word >= 0:
            if pair := _renamed(flat, word, old, new, names, seen):
                out.append(("renamed", *pair, unit))
        elif lead is not None and under_lead:
            if len(olds) == 1 and seen[0][1] == olds[0] and not _KEEP.search(flat) and not _ON_LINE.search(flat):
                lead[1].append(("deleted", olds[0], "", unit))
        elif said is None:
            continue
        elif kind == "para" and flat[said.end():] in ("：", ":") and not _NEGATION.search(_clause(flat[:said.start()], names)):
            count = said.group(2) or ""
            lead = (int(count[:-1]) if count[:-1].isdigit() else _LEAD_COUNT.get(count), [])
        elif was := _deleted(flat, said, old, names, olds):
            out.append(("deleted", was, "", unit))
    close_lead()
    return list(dict.fromkeys(out))


def change_of(r: Requirement) -> str:
    """OpenSpec 的需求属于哪个变更（规格）：编号去掉末尾的 #n（archive/2026-12-10-service-keys#2 → archive/2026-12-10-service-keys）。"""
    return re.sub(r"#\d+$", "", r.id)


def _openspec_files(root: Path) -> list[tuple[Path, str]]:
    """OpenSpec 里要看的 Markdown 文件：[(路径, 所属的编号前缀)]。进行中的变更（openspec/changes/<变更>/）前缀是变更名；
    当前规格（openspec/specs/<能力>/）前缀是 specs/<能力>；已归档的变更（openspec/changes/archive/<变更>/）前缀是
    archive/<变更>，排在最后。链接不跟。"""
    base = root / OPENSPEC_DIR
    if not base.is_dir() or base.is_symlink():
        return []
    groups: list[tuple[Path, str]] = []
    for kind in ("changes", "specs"):
        top = base / kind
        if not top.is_dir() or top.is_symlink():
            continue
        for sub in sorted(top.iterdir()):
            if sub.is_dir() and not sub.is_symlink() and not (kind == "changes" and sub.name == ARCHIVE_DIR):
                groups.append((sub, sub.name if kind == "changes" else f"specs/{sub.name}"))
    archive = base / "changes" / ARCHIVE_DIR
    if archive.is_dir() and not archive.is_symlink():
        groups += [(sub, f"{ARCHIVE_DIR}/{sub.name}") for sub in sorted(archive.iterdir())
                   if sub.is_dir() and not sub.is_symlink()]
    out: list[tuple[Path, str]] = []
    for folder, prefix in groups:
        for path in sorted(folder.rglob("*.md")):
            if len(out) >= MAX_OPENSPEC_FILES:
                return out
            if path.is_file() and not path.is_symlink() and not any((root / p).is_symlink() for p in path.relative_to(root).parents):
                out.append((path, prefix))
    return out


def load_openspec(root: Path) -> list[Requirement]:
    """OpenSpec 文件里的 flow 代码块，每块一条需求（见模块说明）。没有 openspec/ 目录、没有 flow 代码块时空。"""
    out: list[Requirement] = []
    counts: dict[str, int] = {}
    for path, prefix in _openspec_files(root):
        rel = path.relative_to(root).as_posix()
        try:
            if path.stat().st_size > MAX_FILE:
                continue
            text = path.read_text(encoding="utf-8")
        except (OSError, ValueError):
            continue  # OpenSpec 的文件读不了不是需求的错：不列
        if "flow" not in text:
            continue
        blocks = flow_blocks(text)
        shared = {h for h, _ in blocks if sum(1 for x, _ in blocks if x == h) > 1}  # 一个小节里放了几块：标题会重名
        for heading, body in blocks:
            line, rows = "", []
            for raw in body.splitlines():
                m = _LINE_HEAD.match(raw)
                if m and not line:
                    line = " ".join(m.group(1).split())
                    rows.append("")  # 留一个空行：流程里报错的行号还是代码块里的行号
                else:
                    rows.append(raw)
            counts[prefix] = counts.get(prefix, 0) + 1
            rid = prefix if counts[prefix] == 1 else f"{prefix}#{counts[prefix]}"
            archived = prefix.startswith(ARCHIVE_DIR + "/")
            name = prefix.split("/", 1)[1] if archived else prefix
            # 标题：变更名加代码块上方最近的小节标题；同一个小节里有几块时小节标题分不开它们，改用各自写的功能线
            said = line if line and (heading in shared or not heading) else heading
            r = Requirement(id=rid, title=f"{name}：{said}" if said else name,
                            status=ARCHIVED if archived else "已实现" if prefix.startswith("specs/") else "已确认",
                            line=line, description="", flow_text="\n".join(rows).strip("\n"), file=rel, text=text,
                            source="openspec", archived=archived)
            kept = [x.strip() for x in rows if x.strip() and not x.strip().startswith("#")]
            if any(_DELETE.match(x) for x in kept):
                if len(kept) == 1:  # 删除块：没有设计的流程，不解析
                    r.deletes = True
                    if not _DELETED_HEADING.match(r.title):
                        r.title += "（删除）"
                    if not line:
                        r.errors.append("flow 代码块里没有写功能线（块里第一行写 功能线：<功能线的标题>）")
                    out.append(r)
                    continue
                r.errors.append("删除块里只能有一行「删除」，不能和步骤、判断写在一起（要删掉整条功能线就只写「删除」，"
                                "要改流程就把改完之后的整条流程写出来）")
            r.items, errors = parse_flow(r.flow_text)
            r.errors += [f"设计的流程 {e}" for e in errors]
            if not line:
                r.errors.append("flow 代码块里没有写功能线（块里第一行写 功能线：<功能线的标题>）")
            out.append(r)
    return out


def uses_openspec(root: Path) -> bool:
    """项目是不是用 OpenSpec 管需求（根目录下有 openspec/ 目录）。"""
    return (root / OPENSPEC_DIR).is_dir()


def load_requirements(root: Path) -> list[Requirement]:
    """项目里的全部需求：.pystepmap/requirements/ 里的文件（按编号、文件名排序），后面是 OpenSpec 文件里的 flow 代码块
    （load_openspec）。都没有时空；读不了、太大的需求文件也列出来（errors 里说明）。链接到别处的文件不读。已归档的
    填上 later / unordered / also_changing（_link_later）。"""
    found = _load_own(root) + load_openspec(root)
    _link_later(root, found)
    return found


# ---------- 已归档的设计：后来被哪个变更改掉了 ----------

def archive_times(root: Path) -> dict[str, float] | None:
    """已归档的变更目录（openspec/changes/archive/<目录>）第一次进 git 的提交时间（unix 秒）：目录名 → 时间；不在字典里的
    目录还没提交。git 跑不了、不是 git 仓库时 None。只读：一次 git log。--no-renames：用 git mv 搬进 archive/ 的也算
    搬进来那一次；--relative：项目是仓库的子目录时路径照样从项目根算；--root：配置了 log.showRoot=false 时根提交里的
    文件也要列（不然根提交里归档的目录算成没提交、最新，先后就说反了）。"""
    base = f"{OPENSPEC_DIR}/changes/{ARCHIVE_DIR}"
    try:
        run = subprocess.run(["git", "-c", "core.quotepath=off", "log", "--root", "--no-renames", "--relative", "--diff-filter=A",
                              "--format=%x00%ct", "--name-only", "--", base],
                             cwd=root, capture_output=True, text=True, timeout=10, check=False)
    except (OSError, subprocess.SubprocessError, ValueError):
        return None
    if run.returncode != 0:
        return None
    out: dict[str, float] = {}
    when = 0.0
    for raw in run.stdout.splitlines():
        if raw.startswith("\0"):
            try:
                when = float(raw[1:])
            except ValueError:
                when = 0.0
        elif raw.startswith(base + "/"):
            name = raw[len(base) + 1:].split("/", 1)[0]
            out[name] = min(out.get(name, when), when)
    return out


def change_label(change: str) -> str:
    """变更在文字里的写法：archive/2026-12-10-rework-service-keys → rework-service-keys（2026-12-10）；别的照原样。"""
    if change.startswith(ARCHIVE_DIR + "/"):
        name = change.split("/", 1)[1]
        m = _DATED.match(name)
        return f"{m.group(2)}（{m.group(1)}）" if m else name
    return change


def _spaced(label: str) -> str:
    """句子里引用一个变更的写法（change_label），后面接中文时补一个空格（以全角括号结尾的不补）。"""
    return label if label.endswith("）") else label + " "


def _cite(change: str) -> str:
    return _spaced(change_label(change))


def side_notes(r: Requirement) -> list[str]:
    """需求旁边要提一句的：同一天归档、分不清先后、也写了这条线的变更；也在改这条线的进行中的变更。"""
    return ([f"同一天归档的 {_spaced(c)}也写了这条线，分不清哪个在后" for c in r.unordered]
            + [f"进行中的变更 {_spaced(c)}也在改这条线" for c in r.also_changing])


def design_differences(old: list[Item], new: list[Item]) -> list[Difference]:
    """两版设计的差异，按"类型 + 标题"配对（同对照），每个节点只报一次：这一版有、后来没有（later_removed，按这一版的
    先后）；后来有、这一版没有（later_added，按后来那一版的先后）；结局分类变了（later_kind）。走向不比。"""
    def firsts(items: list[Item]) -> dict[tuple[str, str], Item]:
        out: dict[tuple[str, str], Item] = {}
        for it in _all_items(items):
            out.setdefault((it.kind, _norm(it.title)), it)
        return out

    a, b = firsts(old), firsts(new)
    diffs = [Difference("later_removed", f"{TYPE_NAMES[it.kind]}「{it.title}」后来去掉了", it.kind, it.title)
             for key, it in a.items() if key not in b]
    diffs += [Difference("later_added", f"后来加了{TYPE_NAMES[it.kind]}「{it.title}」", it.kind, it.title)
              for key, it in b.items() if key not in a]
    diffs += [Difference("later_kind", f"结局「{it.title}」后来改成了{END_NAMES.get(b[key].end_kind, b[key].end_kind)}"
                                       f"（原来是{END_NAMES.get(it.end_kind, it.end_kind)}）", "end", it.title)
              for key, it in a.items() if it.kind == "end" and key in b and b[key].end_kind != it.end_kind]
    return diffs


def later_text(r: Requirement) -> str:
    """一句话：后来在 X 里改过 / 改名为「新」/ 删掉了（再后来在 Y 里删掉了；最新的一版在 Y）。没有 later 时空串。"""
    if r.later is None:
        return ""
    n, last = r.later.next, r.later.latest
    did = {"deleted": "删掉了", "renamed": f"改名为「{n.to}」"}.get(n.kind, "改过")
    text = f"后来在 {_cite(n.change)}里{did}"
    if last is not None:
        text += (f"，再后来在 {_cite(last.change)}里删掉了" if last.kind == "deleted"
                 else f"；最新的一版在 {change_label(last.change)}")
    return text


def history_text(r: Requirement) -> str:
    """整条变化的一行：a（2026-01-01）→ b（2026-01-02，改名为「新」，这一版）→ c（2026-01-03，删掉了）。少于两步时空串。"""
    if len(r.history) < 2:
        return ""
    parts = []
    for s in r.history:
        bits = {"changed": ["改过"], "renamed": [f"改名为「{s.title}」"], "deleted": ["删掉了"]}.get(s.kind, [])
        bits += ["这一版"] if s.req is r else []
        label = change_label(s.change)
        if bits:
            label = f"{label[:-1]}，{'，'.join(bits)}）" if label.endswith("）") else f"{label}（{'，'.join(bits)}）"
        parts.append(label)
    return "".join(f"{_spaced(x)}→ " for x in parts[:-1]) + parts[-1]


def _read_prose(versions: dict[str, dict[str, Version]], titles: dict[str, str],
                texts: dict[str, list[tuple[str, str]]], order: Callable[[str], tuple]) -> None:
    """已归档变更 C 的正文里写的改名、删除（prose_events）加进 versions。候选只看 flow 块、删除块、"（删除）"小节来的版本：
    旧名字是 C 之前有版本、C 里没有的线，新名字是 C 里有 flow 块的线——C 里有块的线不看正文（块优先）。同一条旧线在 C 里
    认出不止一件事（改成两个名字、又改名又删除）时不下结论。"""
    found: list[tuple[str, str, Version]] = []
    since = {line: min(map(order, by)) for line, by in versions.items() if by}  # 每条线最早一版的先后
    for change, files in texts.items():
        here = order(change)
        old = {line: titles.get(line, line) for line, by in versions.items()
               if change not in by and line in since and since[line] < here}
        new = {line: titles.get(line, line) for line, by in versions.items()
               if (v := by.get(change)) is not None and v.kind == "changed" and v.req is not None}
        if not old:
            continue
        events: dict[str, dict[tuple[str, str], tuple[str, str]]] = {}  # 旧线 → (kind, 新线) → (文件, 原句)
        for file, text in files:
            for kind, was, to, said in prose_events(text, old, new):
                events.setdefault(was, {}).setdefault((kind, to), (file, said))
        for was, ways in events.items():
            if len(ways) != 1:
                continue
            [((kind, to), (file, said))] = ways.items()
            req = versions[to][change].req if kind == "renamed" else None
            found.append((was, change, Version(change, kind, req, file, to=new.get(to, ""), evidence=said)))
    for was, change, v in found:
        versions[was][change] = v


def _link_later(root: Path, reqs: list[Requirement]) -> None:
    """给每条已归档的需求找"之后第一个动过同一条功能线的变更"（later）。版本来自已归档变更和 specs/ 里的 flow 块、删除块，
    以及已归档变更里的"<功能线>（删除）"小节；同一个变更里同一条线只留一版（有删除就算删除，不然取最后一块）。先后：
    已归档的按目录名开头的日期，再按目录第一次进 git 的时间（没提交的最新）；specs/ 比所有归档都新。先后键相同（同一天、
    同一个提交，或者没有 git）就分不清——记进 unordered，谁也不算谁的后来。只在说得准时说"在 X 改过 / 删掉了"。"""
    archived = [r for r in reqs if r.archived]
    if not archived:
        return
    times = archive_times(root)
    orders: dict[str, tuple] = {}  # 变更 → 先后（同一次载入里一个变更只算一次）

    def order(change: str) -> tuple:
        if (have := orders.get(change)) is not None:
            return have
        if not change.startswith(ARCHIVE_DIR + "/"):
            found: tuple = (1, "", 0.0)  # specs/：比所有归档都新
        else:
            name = change.split("/", 1)[1]
            m = _DATED.match(name)
            found = (0, m.group(1) if m else "", 0.0 if times is None else times.get(name, math.inf))
        orders[change] = found
        return found

    versions: dict[str, dict[str, Version]] = {}  # 功能线（_norm）→ 变更 → 那一版
    doing: dict[str, list[str]] = {}  # 功能线 → 进行中的变更里也写了它的变更名
    titles: dict[str, str] = {}  # 功能线（_norm）→ 原样的标题
    for r in reqs:
        if r.source != "openspec" or not r.line.strip():
            continue
        change, line = change_of(r), _norm(r.line)
        if r.archived or change.startswith("specs/"):
            titles.setdefault(line, r.line)
            have = versions.setdefault(line, {}).get(change)
            if have is None or have.kind != "deleted":
                versions[line][change] = Version(change, "deleted" if r.deletes else "changed", r, r.file)
        else:
            doing.setdefault(line, []).append(change)
    texts: dict[str, list[tuple[str, str]]] = {}  # 已归档的变更 → [(文件, 原文)]
    for path, prefix in _openspec_files(root):
        if not prefix.startswith(ARCHIVE_DIR + "/"):
            continue
        try:
            text = path.read_text(encoding="utf-8") if path.stat().st_size <= MAX_FILE else ""
        except (OSError, ValueError):
            continue
        texts.setdefault(prefix, []).append((path.relative_to(root).as_posix(), text))
        for title in deletion_headings(text):
            line = _norm(title)
            titles.setdefault(line, title)
            have = versions.setdefault(line, {}).get(prefix)
            if have is None or have.kind != "deleted":
                versions[line][prefix] = Version(prefix, "deleted", None, path.relative_to(root).as_posix())
    _read_prose(versions, titles, texts, order)

    def key(v: Version) -> tuple:
        return (order(v.change), v.change)

    chains: dict[tuple[str, str], list[HistoryStep]] = {}
    into: dict[tuple[str, str], list[str]] = {}
    for was, by in versions.items():
        for v in by.values():
            if v.kind == "renamed":
                into.setdefault((_norm(v.to), v.change), []).append(was)
    for r in reqs:
        if r.source != "openspec" or not r.line.strip() or not (r.archived or change_of(r).startswith("specs/")):
            continue
        line, mine = _norm(r.line), change_of(r)
        here = order(mine)
        r.history = _history(r, versions, titles, key, into, chains)
        if not r.archived:
            continue
        ranked = sorted(versions.get(line, {}).values(), key=key)
        r.unordered = [change_label(v.change) for v in ranked if v.change != mine and order(v.change) == here]
        chain = _walk(versions, line, here, key)
        if not chain:
            r.also_changing = list(dict.fromkeys(doing.get(line, [])))
            continue
        nxt = chain[0][1]
        last_line, last = chain[-1]
        ties = [v for v in versions[last_line].values() if v is not last and order(v.change) == order(last.change)]
        latest = last if len(chain) > 1 and not ties else None
        diffs: list[Difference] = []
        notes: list[str] = []
        if nxt.evidence:
            said = nxt.evidence if len(nxt.evidence) <= 80 else nxt.evidence[:80] + "…"
            notes.append(f"是按 {_cite(nxt.change)}的正文认出来的：「{said}」")
        if nxt.kind in ("changed", "renamed") and nxt.req is not None:
            if nxt.req.errors:
                notes.append(f"后来在 {_cite(nxt.change)}改过，那一版读不懂，比不了")
            elif not r.errors:
                diffs = design_differences(r.items, nxt.req.items)
                if not diffs:
                    notes.append(f"后来在 {_cite(nxt.change)}重画过，节点没有变化（走向的变化这里不比）")
        r.later = Later(nxt, latest, diffs, notes)


def _walk(versions: dict[str, dict[str, Version]], line: str, after: tuple,
          key: Callable[[Version], tuple]) -> list[tuple[str, Version]]:
    """从功能线 line、先后 after 往后走：每一步取这条线上比当前靠后、按（先后，变更名）排第一的那一版；改名就换到新名字
    那条线、从改名的那个变更之后接着找（新名字在那个变更里的 flow 块就是改名这一步）；删掉了就停。[(那一版所在的线, 那一版)]。"""
    out: list[tuple[str, Version]] = []
    while True:
        later = [v for v in versions.get(line, {}).values() if key(v)[0] > after]
        if not later:
            return out
        v = min(later, key=key)
        out.append((line, v))
        if v.kind == "deleted":
            return out
        if v.kind == "renamed":
            line = _norm(v.to)
        after = key(v)[0]


def _first_since_deleted(by: dict[str, Version], upto: tuple, key: Callable[[Version], tuple]) -> Version | None:
    """一条线在 upto（含）之前的版本里，最后一次删掉之后的第一版（删掉过又用同一个名字建出来的线从重建的那一版算起）。"""
    ranked = sorted((v for v in by.values() if key(v) <= upto), key=key)
    cut = max((i + 1 for i, v in enumerate(ranked) if v.kind == "deleted" and key(v) < upto), default=0)
    return ranked[cut] if cut < len(ranked) else None


def _history(r: Requirement, versions: dict[str, dict[str, Version]], titles: dict[str, str],
             key: Callable[[Version], tuple], into: dict[tuple[str, str], list[str]],
             cache: dict[tuple[str, str], list[HistoryStep]]) -> list[HistoryStep]:
    """r 所在的这条功能线从最早一版到最后的整条变化。最早一版：r 这一版之前、这条线最后一次删掉之后的第一版；那个变更里有
    别的线改名成这条线（恰好一条）时接着往那条线前面找。从最早一版沿 _walk 走到底。r 不在这条链上、或者只有一步时空。
    into：（新名字的线，变更）→ 在那个变更里改名成它的旧线。cache：同一次载入里按（最早一版的线，变更）存走出来的链，
    同一条链上的需求共用。"""
    line, seen = _norm(r.line), set()
    mine = versions.get(line, {}).get(change_of(r))
    if mine is None:
        return []
    upto = key(mine)
    while True:
        seen.add(line)
        first = _first_since_deleted(versions[line], upto, key)
        if first is None:
            return []
        came = into.get((line, first.change), [])
        if len(came) != 1 or came[0] in seen:
            break
        line, upto = came[0], key(versions[came[0]][first.change])
    if first.kind != "changed":
        return []
    if (line, first.change) not in cache:
        cache[line, first.change] = _steps(line, first, versions, titles, key)
    steps = cache[line, first.change]
    return list(steps) if any(s.req is r for s in steps) else []


def _steps(line: str, first: Version, versions: dict[str, dict[str, Version]], titles: dict[str, str],
           key: Callable[[Version], tuple]) -> list[HistoryStep]:
    """从 line 的 first 这一版沿 _walk 走到底的每一步；只有一步时空。"""
    steps: list[HistoryStep] = []
    prev: Requirement | None = None
    for at, v in [(line, first), *_walk(versions, line, key(first)[0], key)]:
        diffs = []
        if steps and v.kind in ("changed", "renamed") and v.req is not None and prev is not None \
                and not v.req.errors and not prev.errors:
            diffs = design_differences(prev.items, v.req.items)
        title = v.to if v.kind == "renamed" else v.req.line if v.kind == "changed" and v.req else titles.get(at, at)
        steps.append(HistoryStep(v.change, "first" if not steps else v.kind, title, v.req, v.file, diffs, v.evidence))
        if v.req is not None and not v.req.deletes:
            prev = v.req
    return steps if len(steps) >= 2 else []


def _load_own(root: Path) -> list[Requirement]:
    folder = root / DIR
    if not folder.is_dir() or folder.is_symlink():
        return []
    out: list[Requirement] = []
    for path in sorted(folder.glob("*.md")):
        rel = f"{DIR}/{path.name}"
        if path.is_symlink() or not path.is_file():
            continue
        try:
            if path.stat().st_size > MAX_FILE:
                raise ValueError(f"文件太大（超过 {MAX_FILE} 字节）")
            text = path.read_text(encoding="utf-8")
            out.append(parse_requirement(text, rel))
            out[-1].text = text
        except (OSError, ValueError) as e:
            out.append(Requirement(id="", title=path.name, status="", line="", description="", flow_text="", file=rel,
                                   errors=[f"读不了：{e}"]))
    ids: dict[str, str] = {}
    for r in out:
        if r.id and r.id in ids:
            r.errors.append(f"编号 {r.id} 和 {ids[r.id]} 重复")
        ids.setdefault(r.id, r.file)
    return sorted(out, key=lambda r: (r.id or "~", r.file))


# ---------- 写文件 ----------

def render_requirement(r: Requirement) -> str:
    body = f"# {r.title}\n\n- 编号：{r.id}\n- 状态：{r.status}\n- 功能线：{r.line}\n\n## 说明\n\n{r.description.strip()}\n\n"
    return body + f"## 设计的流程\n\n```flow\n{r.flow_text.strip(chr(10))}\n```\n"


def next_id(existing: list[Requirement]) -> str:
    numbers = [int(r.id[1:]) for r in existing if _ID.match(r.id)]
    return f"R{max(numbers, default=0) + 1:03d}"


def _slug(title: str) -> str:
    s = re.sub(r'[\s/\\:*?"<>|.\x00-\x1f]+', "-", title).strip("-")
    return s[:40] or "需求"


def save_requirement(root: Path, *, title: str, line: str, description: str, flow: str, status: str = "草稿",
                     id: str | None = None) -> Requirement:
    """新建（id 不给）或整条改写（id 给出、已经存在）一条需求，写进 <root>/.pystepmap/requirements/。这是唯一写
    项目文件的地方。标题、状态、流程不合法时抛 RequirementError，什么都不写。返回写下的需求。"""
    title, line = " ".join(title.split()), " ".join(line.split())
    if not title:
        raise RequirementError("需求没有标题")
    if status not in STATUSES:
        raise RequirementError(f"状态要是 {' / '.join(STATUSES)} 之一，现在是 {status!r}")
    _, errors = parse_flow(flow)
    if errors:
        raise RequirementError("设计的流程读不懂：" + "；".join(errors[:8]))
    if "```" in flow or "```" in description:
        raise RequirementError("说明和流程里不要写 ``` 代码块围栏")
    existing = _load_own(root)
    if id is not None and not any(r.id == id for r in existing) and any(r.id == id for r in load_openspec(root)):
        raise RequirementError(f"{id} 写在 OpenSpec 的文件里：直接改那个文件里的 flow 代码块，save_requirement 不写 OpenSpec 的文件")
    folder = root / DIR
    if folder.is_symlink() or (root / ".pystepmap").is_symlink():
        raise RequirementError(f"{DIR} 是一个链接，不往里写")
    if id is None:
        new = Requirement(next_id(existing), title, status, line, description, flow)
        target = folder / f"{new.id}-{_slug(title)}.md"
    else:
        found = [r for r in existing if r.id == id]
        if not found:
            raise RequirementError(f"没有编号是 {id} 的需求（新建时不要给编号）")
        new = Requirement(id, title, status, line, description, flow)
        target = root / found[0].file
    folder.mkdir(parents=True, exist_ok=True)
    target.write_text(render_requirement(new), encoding="utf-8")
    new.file = str(target.relative_to(root))
    new.items, _ = parse_flow(flow)
    return new


# ---------- 对照 ----------

Step = tuple[str, str, str]  # (类型, 配对用的标题, 判断走的分支 yes / no；其余为空)
Key = tuple[str, str]  # 配对用的：(类型, 配对用的标题)


def design_paths(items: list[Item]) -> tuple[list[tuple[list[Step], Item | None]], bool]:
    """设计的流程里的每一条路：(依次经过的节点, 走到的结局；走到末尾没有结局时 None)。循环体按走一遍算，再加一条
    不进循环体的路。第二项：路太多（超过 MAX_PATHS）被截断了没有。"""
    done: list[tuple[list[Step], Item | None]] = []
    cut = False

    def walk(seq: list[Item], prefix: list[Step], rest: list[list[Item]]) -> None:
        nonlocal cut
        if len(done) >= MAX_PATHS:
            cut = True
            return
        for i, it in enumerate(seq):
            after = [seq[i + 1:], *rest]
            if it.kind == "end":
                done.append((prefix, it))
                return
            if it.kind == "step":
                prefix = [*prefix, ("step", _norm(it.title), "")]
                if it.fail:
                    walk(it.fail, prefix, after)
            elif it.kind == "loop":
                here = [*prefix, ("loop", _norm(it.title), "")]
                if it.body:
                    walk(it.body, here, after)
                prefix = here
            else:
                walk(it.yes, [*prefix, ("cond", _norm(it.title), "yes")], after)
                walk(it.no, [*prefix, ("cond", _norm(it.title), "no")], after)
                return
        if rest:
            walk(rest[0], prefix, rest[1:])
        else:
            done.append((prefix, None))

    walk(items, [], [])
    return done, cut


def _all_items(items: list[Item]) -> list[Item]:
    out: list[Item] = []
    for it in items:
        out.append(it)
        out += _all_items(it.yes) + _all_items(it.no) + _all_items(it.body) + _all_items(it.fail)
    return out


def _line_candidates(graph: ProjectGraph, name: str) -> list:
    """需求里写的功能线 → 图上的功能线：sid、标题（含手工没改过的完整标题）、入口函数的限定名，按这个顺序找，第一种
    有命中的那一组（可能不止一条）；都没有时空。"""
    name = name.strip()
    if not name:
        return []
    for pick in (lambda ln: ln.sid == name,
                 lambda ln: _norm(name) in (_norm(ln.title), _norm(ln.title_full or "")),
                 lambda ln: graph.functions[ln.root.function].qualname == name):
        hits = [ln for ln in graph.lines if pick(ln)]
        if hits:
            return hits
    return []


def find_line(graph: ProjectGraph, name: str):
    """需求里写的功能线 → 图上的功能线（_line_candidates 恰好一条时）；找不到、或者对上不止一条时 None。"""
    hits = _line_candidates(graph, name)
    return hits[0] if len(hits) == 1 else None


def _line_functions(graph: ProjectGraph, line) -> list[FunctionGraph]:
    out, stack = [], [line.root]
    while stack:
        task = stack.pop()
        if task.function in graph.functions and not task.goto:
            out.append(graph.functions[task.function])
        stack += task.children
    return out


def _shown(node) -> bool:
    """实现里算数的节点：步骤、判断、循环、写出来的结局（隐含的"执行到函数末尾""未捕获异常退出"不算）。"""
    if node.type == "end":
        return node.sid not in ("end:implicit", "end:uncaught") and node.end_kind != "exception"
    return node.type in ("step", "cond", "loop")


def _order_holds(fg: FunctionGraph, steps: list[Step], end: Item) -> bool:
    """根函数里有没有一条路：按 steps 的顺序经过这些节点（判断从写明的那个分支出去），最后到 end 这个结局。实现里
    多出来的节点可以夹在中间。状态 (节点, i)：到了这个节点，它前面已经按顺序对上了 steps 的前 i 个。"""
    by_id = {n.id: n for n in fg.nodes}
    outs: dict[str, list] = {}
    for e in fg.edges:
        outs.setdefault(e.src, []).append(e)
    start = next((n.id for n in fg.nodes if n.type == "start"), None)
    if start is None:
        return False
    want_end = _norm(end.title)
    seen = {(start, 0)}
    queue = deque(seen)
    while queue:
        nid, i = queue.popleft()
        node = by_id[nid]
        if node.type == "end":
            if i == len(steps) and _norm(node.title) == want_end:
                return True
            continue
        moves = [(e.dst, i) for e in outs.get(nid, [])]  # 不把这个节点算作设计里的下一个
        if i < len(steps) and (node.type, _norm(node.title)) == steps[i][:2]:
            branch = steps[i][2]  # 是设计里的下一个：判断只从写明的分支出去
            moves += [(e.dst, i + 1) for e in outs.get(nid, []) if not branch or e.branch == branch]
        for state in moves:
            if state not in seen and state[0] in by_id:
                seen.add(state)
                queue.append(state)
    return False


def _path_text(steps: list[Step], end: Item) -> str:
    parts = [f"{t}{'（是）' if b == 'yes' else '（否）' if b == 'no' else ''}" for _, t, b in steps]
    return " → ".join([*parts, f"结局「{end.title}」"])


def _misplaced(fg: FunctionGraph, broken: list[tuple[list[Step], Item]]) -> tuple[str, str] | None:
    """几条路都走不通时，找那个"放错了位置"的节点：每条走不通的路上都有它，把它从路上拿掉之后每条路都走得通。
    返回它的（类型, 归一化的标题）；找不到这样的一个节点时 None（各条路照旧分别报）。按第一条路上的顺序找。"""
    shared = set.intersection(*({st[:2] for st in steps} for steps, _ in broken))
    for kind, title, _ in broken[0][0]:
        if (kind, title) in shared and all(
                _order_holds(fg, [st for st in steps if st[:2] != (kind, title)], end) for steps, end in broken):
            return kind, title
    return None


def _misplaced_difference(moved: tuple[str, str], in_root: dict, designed: list[Item],
                          broken: dict[str, tuple[list[Step], Item]]) -> Difference:
    """"放错位置"的一句话：设计里它前后是谁、实现里它在第几行、因此几条路走不通（附最短的一条当例子）。"""
    kind, key = moved
    title = next((it.title for it in designed if (it.kind, _norm(it.title)) == moved), key)
    names = {(it.kind, _norm(it.title)): it.title for it in designed}
    steps = next(steps for steps, _ in broken.values() if moved in {st[:2] for st in steps})
    at = next(i for i, st in enumerate(steps) if st[:2] == moved)
    before = f"「{names.get(steps[at - 1][:2], steps[at - 1][1])}」之后" if at else "最前面"
    after = f"、「{names.get(steps[at + 1][:2], steps[at + 1][1])}」之前" if at + 1 < len(steps) else ""
    node = in_root[moved]
    example = min(broken, key=len)
    return Difference(
        "order", f"走向不一致：{TYPE_NAMES[kind]}「{title}」的位置和设计不一样——设计里它在{before}{after}，实现里它在第 {node.line} 行；"
                 f"因此设计的 {len(broken)} 条路按顺序走不通，例如：{example}", kind, title, node.sid)


def _titled_as(fg: FunctionGraph, same: dict[Key, Key]) -> FunctionGraph:
    """实现的根函数按设计的标题看：same（设计的节点 → 实现里和它位置相同、只有标题不一样的节点）里配上的节点换成设计里
    的标题，别的不动。"""
    back = {x: m[1] for m, x in same.items()}
    return replace(fg, nodes=[replace(n, title=back[key]) if _shown(n) and (key := (n.type, _norm(n.title))) in back else n
                              for n in fg.nodes])


def _same_place(root: FunctionGraph, paths: list[tuple[list[Step], Item | None]], known: set[Key], missing: set[Key],
                same: dict[Key, Key], m: Key, backed: bool) -> bool:
    """按 same 的看法，设计里的节点 m 在实现里是不是就在设计的那个位置上：经过它的每条比得了的路都走得通，而且至少有一条
    路上有个标题原本就对得上的节点（不然"位置相同"没有依据；backed——标题里带着它的结局也跟着换了标题——时不用）。
    比不了的路同 compare：结局在根函数里没有、路上有实现里没有的判断。步骤、循环另外不看"拿掉它也走不通"的路：那是别处
    的走向不一致，说明不了它的位置。"""
    view = _titled_as(root, same)
    there = known | set(same)
    firm = backed
    for steps, end in paths:
        if end is None:
            continue
        end_key = ("end", _norm(end.title))
        if m != end_key and all(st[:2] != m for st in steps):
            continue
        if end_key not in there or any(st[0] == "cond" and st[:2] in missing and st[:2] not in there for st in steps):
            continue
        kept = [st for st in steps if st[:2] in there]
        if m[0] in ("step", "loop") and not _order_holds(view, [st for st in kept if st[:2] != m], end):
            continue
        if not _order_holds(view, kept, end):
            return False
        firm = firm or end_key not in same or any(st[:2] not in same for st in kept)
    return firm


def _retitled(root: FunctionGraph, paths: list[tuple[list[Step], Item | None]], in_root: dict[Key, Node],
              missing: dict[Key, Item], extra: dict[Key, Node]) -> dict[Key, Key]:
    """设计里缺的节点 → 实现里多出来的、和它位置相同只有标题不一样的那个节点（同一种节点，结局还要分类相同）。只把本来
    要分开报的"设计里有实现里没有"和"实现里多出来"并成一处，所以只在这两堆里配；配不准就不配：
    - 位置相同：把实现里那个节点当成设计里的这个，经过它的设计的路都走得通（_same_place）；
    - 候选唯一：设计的这个节点只有一个候选，而且那个候选不是别的设计节点的候选；
    - 设计里标题带着它的结局（`return 步骤()` 的结局"返回「步骤标题」的结果"）在实现里跟着换了标题时一起配，有这样的
      候选就只认这样的（它说明了是哪一个）。
    一次认一处，认了之后别的按它再看（步骤和它后面的结局都改了标题时，认了一个另一个才比得了）。"""
    same: dict[Key, Key] = {}
    if not missing or not extra or len(missing) * len(extra) * len(paths) > MAX_RETITLE:
        return same
    known, absent = set(in_root), set(missing)

    def alike(m: Key, x: Key) -> bool:
        return x[0] == m[0] and (m[0] != "end" or extra[x].end_kind == missing[m].end_kind)

    while True:
        left = [m for m in missing if m not in same]
        free = [x for x in extra if x not in same.values()]
        fits: dict[Key, list[dict[Key, Key]]] = {}
        for m in left:
            found: list[dict[Key, Key]] = []
            for x in free:
                if not alike(m, x):
                    continue
                pair = {m: x}
                if m[0] != "end":
                    for e in left:
                        then = ("end", e[1].replace(m[1], x[1]))
                        if e[0] == "end" and m[1] in e[1] and then in free and alike(e, then):
                            pair[e] = then
                if all(_same_place(root, paths, known, absent, {**same, **pair}, k, len(pair) > 1) for k in pair):
                    found.append(pair)
            fits[m] = [p for p in found if len(p) > 1] or found
        sure = [found[0] for m, found in fits.items() if len(found) == 1 and not any(
            x in found[0].values() for k, others in fits.items() if k not in found[0] for p in others for x in p.values())]
        if not sure:
            return same
        same.update(max(sure, key=len))


def compare(req: Requirement, graph: ProjectGraph) -> Comparison:
    """需求的设计流程和图上的实现对照。req.errors 不为空时不该调用（设计读不懂，没法比）。删除块反过来：图上没有这条
    功能线才对得上。"""
    out = Comparison()
    if req.deletes:
        out.deletes = True
        hits = _line_candidates(graph, req.line)
        if len(hits) == 1:  # 还在：指向代码里那条线（界面上能点过去）
            out.line_sid, out.line_title = hits[0].sid, hits[0].title
            out.differences.append(Difference("not_deleted", f"功能线「{req.line}」代码里还在（这个变更要删掉它）",
                                              node=hits[0].sid))
        elif hits:
            out.differences.append(Difference("not_deleted", f"功能线「{req.line}」对上不止一条，没法核对删没删"))
        return out
    designed = _all_items(req.items)
    for it in designed:
        if it.kind == "end":
            out.outcomes.append((it.title, it.end_kind, ""))
    line = find_line(graph, req.line)
    if line is None:
        why = "需求里没有写功能线" if not req.line.strip() else f"图上找不到功能线「{req.line}」（还没有实现，或者名字对不上、对上不止一条）"
        out.differences.append(Difference("no_line", why))
        out.differences += [Difference("missing", f"{TYPE_NAMES[it.kind]}「{it.title}」还没有实现", it.kind, it.title)
                            for it in designed]
        return out
    out.line_sid, out.line_title = line.sid, line.title
    root = graph.functions[line.root.function]
    everywhere: dict[tuple[str, str], list] = {}
    for fg in _line_functions(graph, line):
        for n in fg.nodes:
            if _shown(n):
                everywhere.setdefault((n.type, _norm(n.title)), []).append(n)
    in_root = {(n.type, _norm(n.title)): n for n in reversed(root.nodes) if _shown(n)}
    wanted = {(it.kind, _norm(it.title)) for it in designed}
    # 入口函数没有写 return 的那条路（没有返回内容的接口）：结局是隐含的"执行到函数末尾"。设计里照这个标题写了才配它；
    # 没写时不算实现里多出来的（_shown 不认它）
    fell = next((n for n in root.nodes if n.sid == "end:implicit"), None)
    if fell is not None and ("end", _norm(fell.title)) in wanted:
        everywhere.setdefault(("end", _norm(fell.title)), []).append(fell)
        in_root.setdefault(("end", _norm(fell.title)), fell)

    missing: dict[Key, Item] = {}  # 设计里有、这条线上哪儿都没有的（按设计里的顺序，同一个只记第一处）
    for it in designed:
        if (key := (it.kind, _norm(it.title))) not in everywhere:
            missing.setdefault(key, it)
    extra = {key: n for key, n in in_root.items() if key not in wanted and _CJK.search(n.title)}
    paths, cut = design_paths(req.items)
    same = _retitled(root, paths, in_root, missing, extra)  # 位置相同、只有标题不一样的：并成一处
    follows: dict[Key, list[Key]] = {}  # 标题不一样的节点 → 标题跟着它变的结局（并进它那一处）
    for e, then in same.items():
        lead = next((m for m, x in same.items() if e[0] == "end" != m[0] and m[1] in e[1] and e[1].replace(m[1], x[1]) == then[1]),
                    None)
        if lead is not None:
            follows.setdefault(lead, []).append(e)
    folded = {e for ends in follows.values() for e in ends}
    said: set[Key] = set()
    for it in designed:
        key = (it.kind, _norm(it.title))
        if key in same:
            if key not in said and key not in folded:
                n = extra[same[key]]
                ends = follows.get(key, [])
                tail = "".join(f"；结局「{missing[e].title}」跟着是「{extra[same[e]].title}」" for e in ends)
                out.differences.append(Difference(
                    "retitled", f"标题不一样：设计里的{TYPE_NAMES[it.kind]}「{it.title}」，实现里同一个位置上是「{n.title}」{tail}",
                    it.kind, it.title, n.sid, [("end", missing[e].title) for e in ends]))
            said.add(key)
        elif key in missing:
            if key not in said:
                # 实现里成功的那条路没有写 return：标题对不上多半是因为这个，说明两种写法
                hint = (f"（实现里入口函数走到末尾没有写 return，那个结局的标题是「{fell.title}」：设计里写成 "
                        f"`结局（成功）：{fell.title}`，或者在代码末尾写 return outcome(\"ok\", title=\"{it.title}\")）"
                        if it.kind == "end" and it.end_kind == "ok" and fell is not None
                        and ("end", _norm(fell.title)) not in wanted else "")
                out.differences.append(Difference("missing", f"设计里的{TYPE_NAMES[it.kind]}「{it.title}」在实现里没有{hint}",
                                                  it.kind, it.title))
            said.add(key)
        elif it.kind == "end" and all(n.end_kind != it.end_kind for n in everywhere[key]):
            have = everywhere[key][0]
            out.differences.append(Difference(
                "kind", f"结局「{it.title}」设计的是{END_NAMES[it.end_kind]}，实现的是{END_NAMES.get(have.end_kind, have.end_kind)}",
                "end", it.title, have.sid))

    def end_sid(title: str) -> str:
        key = ("end", _norm(title))
        return extra[same[key]].sid if key in same else next((n.sid for n in everywhere.get(key, [])), "")

    out.outcomes = [(t, k, end_sid(t)) for t, k, _ in out.outcomes]
    for key, n in extra.items():
        if key not in same.values():
            out.differences.append(Difference("extra", f"实现里的{TYPE_NAMES[n.type]}「{n.title}」设计里没有", n.type, n.title, n.sid))

    absent = set(missing) - set(same)
    if same:  # 配上的节点按设计的标题看，经过它们的路照常比走向
        root = _titled_as(root, same)
        in_root = {**in_root, **{m: in_root[x] for m, x in same.items()}}
    if cut:
        out.notes.append(f"设计的流程展开超过 {MAX_PATHS} 条路，走向没有比全")
    broken: dict[str, tuple[list[Step], Item]] = {}  # 走不通的路：文字 -> (路上的节点, 结局)，按设计里的顺序
    for steps, end in paths:
        if end is None:
            out.notes.append("设计里有一条路走到末尾没有写结局，这条路的走向没有比")
            continue
        if ("end", _norm(end.title)) not in in_root:
            continue  # 这个结局配不上（已经在 missing 里），或者在派发出去的任务里：走向只在根函数里比
        # 路上有实现里没有的判断时不比：实现里没有它，它的两个分支分不开，拿掉它再比会把两个分支的内容都要求在同一条路上，
        # 走不通又会算到它前面那个位置没错的判断头上。这个判断已经报了 missing，实现之后再对照
        gone = next((st for st in steps if st[0] == "cond" and st[:2] in absent), None)
        if gone is not None:
            title = next(it.title for it in designed if (it.kind, _norm(it.title)) == gone[:2])
            out.notes.append(f"设计里的判断「{title}」在实现里没有，经过它的路走向没有比（实现了这个判断再对照）")
            continue
        # 路上配不上的步骤 / 循环（已经在 missing 里）、在派发出去的任务里的节点先拿掉，剩下的照样要按顺序走得通
        steps = [st for st in steps if (st[0], st[1]) in in_root]
        if not _order_holds(root, steps, end):
            broken.setdefault(_path_text(steps, end), (steps, end))
    moved = _misplaced(root, list(broken.values())) if len(broken) > 1 else None
    if moved is not None:
        out.differences.append(_misplaced_difference(moved, in_root, designed, broken))
    else:
        out.differences += [Difference("order", f"走向不一致：设计的这条路在实现里走不通——{text}", "end", end.title)
                            for text, (_, end) in broken.items()]
    if designed and len(missing) == len(wanted):
        out.notes.insert(0, "设计的节点一个都没配上：对照按标题配对，多半不是没实现，而是标题对不上——这条功能线的代码没有用 pystepkit "
                            "标记时，图上的标题来自文档注释或代码原文；用 get_flow 看图上现在的标题，把设计里的标题写成和它一样"
                            "（或者给代码加上 @step / @condition / outcome 的 title）")
    out.notes = list(dict.fromkeys(out.notes))
    return out


def reachable_status(req: Requirement, cmp: Comparison | None, covered: bool | None = None) -> str:
    """按对照结果，这条需求现在够得上的状态：设计读不懂、或者还是草稿 → 原样；对照有差异 → 已确认；没有差异 →
    已实现；并且设计的每个结局都有测试走到（covered 为 True）→ 已完成。covered 为 None 表示不知道（没跑过测试）。"""
    if req.errors or cmp is None or req.status not in STATUSES or req.status == "草稿":
        return req.status
    if not cmp.matches:
        return "已确认"
    return "已完成" if covered else "已实现"


# ---------- 设计的流程 → 图（给平台的画布画）----------

NO_END_TITLE = "（设计里没有写结局）"


def design_graph(reqs: list[Requirement]) -> ProjectGraph:
    """把读得懂的需求的设计流程变成一张图：每条需求一个函数图、一条"功能线"（分组"需求"），节点、连线的类型和代码
    分析出来的图一样，平台的画布可以直接画。函数的 key / sid 是"<需求文件>::<编号>"，节点的 sid 是"<类型>:L<流程
    文本里的行号>"（start、end:implicit 同代码的图），节点的行号都是 0（没有源码可看）。读不懂的需求不在图里。"""
    from .model import SCHEMA_VERSION, Edge, FlowLine, LineTask, SelfCheck

    functions: dict[str, FunctionGraph] = {}
    lines: list[FlowLine] = []
    for r in reqs:
        if r.errors or not r.id or r.deletes:  # 删除块没有设计的流程，不画
            continue
        nodes: list[Node] = [Node("n1", "start", r.title, sid="start")]
        edges: list[Edge] = []

        def add(node_type: str, title: str, sid: str, pending: list[tuple[str, str, str]], *, nodes=nodes, edges=edges,
                **attrs) -> str:
            nid = f"n{len(nodes) + 1}"
            nodes.append(Node(nid, node_type, title, sid=sid, **attrs))
            edges.extend(Edge(src, nid, kind, branch=branch) for src, kind, branch in pending)
            return nid

        def emit(items: list[Item], pending: list[tuple[str, str, str]], *, add=add,
                 edges=edges) -> list[tuple[str, str, str]]:
            """依次放 items，pending（来源节点、连线类型、分支）接到第一个节点上；返回走完之后还悬空的出边。"""
            for it in items:
                sid = f"{it.kind}:L{it.line}"
                if it.kind == "end":
                    add("end", it.title, sid, pending, end_kind=it.end_kind)
                    return []
                if it.kind == "step":
                    nid = add("step", it.title, sid, pending)
                    pending = [(nid, "next", ""), *(emit(it.fail, [(nid, "raise", "")]) if it.fail else [])]
                elif it.kind == "loop":
                    nid = add("loop", it.title, sid, pending)
                    if it.body:
                        edges.extend(Edge(src, nid, "loop_back") for src, _, _ in emit(it.body, [(nid, "loop_each", "")]))
                    pending = [(nid, "loop_exit", "")]
                else:
                    nid = add("cond", it.title, sid, pending)
                    pending = [*emit(it.yes, [(nid, "yes", "yes")]), *emit(it.no, [(nid, "no", "no")])]
            return pending

        left = emit(r.items, [("n1", "next", "")])
        if left:
            add("end", NO_END_TITLE, "end:implicit", left, end_kind="ok")
        key = f"{r.file}::{r.id}"
        functions[key] = FunctionGraph(key=key, file=r.file, qualname=r.id, line=0, end_line=0, kind="workflow",
                                       title=r.title, is_async=False, sid=key, marked=True, group="需求", nodes=nodes,
                                       edges=edges)
        lines.append(FlowLine(id=key, title=r.title, group="需求", kind="workflow", root=LineTask(function=key),
                              sid=f"line:{key}"))
    return ProjectGraph(schema_version=SCHEMA_VERSION, root="", functions=functions, lines=lines, common_tasks=[],
                        selfcheck=SelfCheck([], [], 0, 0, []), file_hashes={}, sids={k: k for k in sorted(functions)})
