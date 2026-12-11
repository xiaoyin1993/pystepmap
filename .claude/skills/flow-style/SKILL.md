---
name: flow-style
description: 在本仓库（pystepmap）里新增或修改带 pystepkit 标记的流程代码时使用：写或改编排函数（@workflow 标的函数、@workflow 标的类里的 run 方法、标了 @workflow 的 FastAPI 接口函数）、@step / @node 步骤、@condition 判断函数，或者编辑后的钩子、提交前检查退回了 SM001–SM004 违规时。内容：五个标记的用法、四条约束规则各自禁止和允许什么、检查器查不出来的写法、怎么拆步骤、改逻辑时怎么改、改完必须跑的检查。
---

# flow-style：带 pystepkit 标记的流程代码怎么写

**一句话：编排函数只写走向（先后调用哪些步骤、按哪个判断分支、以什么结局结束），所有干活的事都放进步骤。**
日志、计数、读写数据库、网络请求、读文件、取时间、读配置、生成编号，都是"干活"：它们在图上看不见，会重放
工作流的引擎（DBOS 等）重放编排函数体时还会重复发生，只有步骤的结果被记录。

谁来判定：`pystepmap check`（SM001–SM004，代码在 `core/src/pystepmap/lint.py`）。改完一个 `.py` 文件，钩子
`kit/hooks/check_edited_file.py` 检查它，有违规以退出码 2 退回给你；`git commit` 时 `kit/hooks/pre-commit` 按暂存区查。
编排函数查 SM001、SM002、SM004，步骤只查 SM003，判断函数不查；标记必须从 pystepkit 导入。**通过检查不等于写对了。**
成对的"违规写法 → 改法"见 [examples.md](examples.md)，完整示例是 `examples/transfer/transfer_workflow.py`。

## 五个标记

- `@workflow`：编排函数，或类（编排方法默认 `run`，`entry="方法名"` 换）。参数 `name`、`title`、`group`、`version`。
- `@step` / `@node`：步骤（`node` 是别名）；`title` 是图上节点的中文。
- `@condition`：只返回是或否的判断函数，`title` 写成问句。
- `outcome(kind, title=…, **字段)`：编排函数的 `return`，`kind` 是 `"ok"`、`"skipped"`、`"failed"`。
- 参数写字符串字面量或模块级常量；算出来的值读不出来。

<!-- ok -->
```python
from pystepkit import condition, outcome, step, workflow

@step(title="参数校验")
async def validate(req) -> dict:
    return {"ok": req.amount > 0}

@condition(title="参数不合法？")
def is_invalid(check: dict) -> bool:
    return not check["ok"]

@workflow(title="账户转账")
async def transfer(req):
    check = await validate(req)
    if is_invalid(check):
        return outcome("failed", title="参数不合法，已拒绝")
    return outcome("ok", title="转账完成")
```

## 四条规则

- **SM001 编排函数只能调用步骤。** 允许：步骤、判断函数、别的工作流（含 `self.方法(...)`）；`outcome(...)`；
  大写开头的构造（`Decimal("0.01")`、`raise XxxError(...)`）；内置函数；局部变量或参数上**不 `await`** 的方法
  （`entries.append(e)`）；从步骤结果开始、或全是取值方法的方法链；taskiq 的 `.kiq(...)`、DBOS 白名单原语；
  `asyncio.to_thread(步骤, …)`。其余都报：日志、`time.time()`、没有标记的项目函数、
  `await client.get(url)`。改法：挪进步骤。
- **SM002 判断条件里不能做计算。** `if` / `elif` / `while` 的条件里只能调用步骤或判断函数（可以 `await`）、内置函数、
  局部变量上的方法、DBOS 白名单原语；不含调用的比较照常写。会变的数据由步骤读出来，判断函数只判断传给它的参数。不含调用的判断直接写在 `if` 里，别包函数；要菱形显示中文标题，条件就单独调用一次判断函数。
- **SM003 步骤不调用其他步骤**（`asyncio.to_thread(另一个步骤, …)` 也算）。先后做两件事就在编排函数里先后调用；
  共用代码抽成普通函数。
- **SM004 编排函数里不能定义内部函数**：`def`、`lambda`（包括 `sorted(key=lambda …)`）。排序、过滤放进产出数据的步骤。

这些检查器不报、但同样不许出现在编排函数里：`print`、`open` 等有副作用的内置函数；大写开头的客户端和
会话（`httpx.AsyncClient()`、`SessionLocal()`）；局部变量、参数（含 `self`）上不 `await` 的方法（`f.read()`、
`session.commit()`）。纯函数辅助会被误报 SM001：能用内置函数就用，否则在步骤里算。
不要为过检查去掉标记、把逻辑挪进没有标记的函数、改钩子配置。

## 怎么拆步骤、怎么改逻辑（约定，检查器不查）

- 一个步骤做一件能用一句中文说清的事，这句话就是 `title`；要并列两个不相干的动作才说得清的，拆成两个。
- 每个出口 `return outcome(kind, title="…")`（接口函数当编排函数时用 `return` 响应和 `raise HTTPException`，见
  [routes.md](routes.md)）；会失败的步骤用 `try` / `except` 接住，在 `except` 里调用补偿步骤。
- 改逻辑先改编排函数的走向：加分支是加 `if`，加环节是加一次步骤调用；不要把判断塞进已有步骤里绕。用空行把
  编排函数分段，一段是画布上一栏；自定栏名在段上写 `# pystepmap: 阶段 参数校验`。
- 改之前用 pystepmap MCP 的 `find_nodes`、`get_flow` 看清位置；改完调用 `analyze_project`，结果里就有流程变化
  （只看哪些线变了给 `detail="summary"`）。接到需求时的顺序见 [requirements.md](requirements.md)。

## 改完必须做的事

1. 在仓库根目录检查改过的文件（路径相对仓库根，可以列多个）：

   ```bash
   uv run pystepmap check . --files examples/transfer/transfer_workflow.py
   ```

   必须输出"共 0 处违规"、退出码 0；标准错误有 `警告: --files 里的 …` 时什么都没检查。

2. 重新出图（"走不到的节点: 0"、"无出口的节点: 0"），按连线打印这条线核对走向（换成你的目录和限定名）：

   ```bash
   uv run pystepmap analyze examples/transfer -o /tmp/flow.json
   python3 - /tmp/flow.json TransferWorkflow.run <<'EOF'
   import json, sys
   g = json.load(open(sys.argv[1], encoding="utf-8"))
   fn = next(f for f in g["functions"].values() if f["qualname"] == sys.argv[2])
   name = {n["id"]: f'{n["type"]} {n["title"]}' for n in fn["nodes"]}
   for e in fn["edges"]:
       print(f'{name[e["src"]]}  --{e["kind"]}-->  {name[e["dst"]]}')
   EOF
   ```

3. 钩子退回时按 `文件:行: 代码` 改；钩子没动静也自己跑第 1 步。提交被拒绝就改完重新 `git add`，不用 `--no-verify`。

项目用 DBOS（`from dbos import DBOS`）时读 [dbos.md](dbos.md)。
