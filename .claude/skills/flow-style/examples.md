# flow-style 示例：每条规则的违规写法和改法

[SKILL.md](SKILL.md) 是规则卡（每条规则禁止和允许什么）；这里是成对的"违规写法 → 改法"、允许的写法汇总、
检查器查不出来的写法和长说明。

## 类写法

类写法（节选自示例；步骤和判断是类的方法，编排方法里用 `self.方法(...)` 调用它们）。完整的写法——冻结资金、
`try` 里执行转账失败后解冻、逐条记账的循环、三种结局——看 `examples/transfer/transfer_workflow.py`：

<!-- ok -->
```python
from pystepkit import condition, node, outcome, workflow

@workflow(name="TransferWorkflow", title="账户转账", version="1.0")
class TransferWorkflow:
    async def run(self, req):  # 编排方法：默认叫 run，可以用 @workflow(entry="方法名") 换
        balance = await self.load_balance(req)
        if self.lacks_balance(req, balance):
            return outcome("failed", title="余额不足，已拒绝")
        return outcome("ok", title="转账完成")

    @node(title="查询可用余额")
    async def load_balance(self, req) -> dict: ...

    @condition(title="余额不足？")
    def lacks_balance(self, req, balance: dict) -> bool:
        return balance["available"] < req.amount
```

## 四条规则

每组代码都是完整的文件，`# ← SMxxx` 标出检查器报违规的行；测试 `kit/tests/test_skill.py` 会把每个代码块放进
临时项目跑检查，确认违规写法恰好报这些行、改法零违规。

### SM001 编排函数只能调用步骤

报：`SM001 编排函数只能调用步骤：X(…) 不是步骤`。编排函数体里的每个调用必须是下面之一：

1. 步骤、判断函数、别的工作流（带 pystepkit 标记的；同模块的、导入的、类写法里的 `self.方法(...)` 都认）；
2. `outcome(...)`；
3. 构造对象：名字大写开头的调用（`Decimal("0.01")`、`TransferRequest(...)`、`raise TransferError("…")`），或本模块
   里定义的类。检查器只看首字母，所以大写开头的工厂、客户端、会话（`httpx.AsyncClient()`、`SessionLocal()`）
   也不报——它们照样不该出现在编排函数里；
4. Python 内置函数，直接按名字调用：`len`、`str`、`min`、`range`、`isinstance`、`sorted` 等。所有内置函数都不报，
   包括有副作用的 `print`、`open`、`input`、`exec`、`eval`——这几个照样不该出现在编排函数里；
5. 在局部变量或参数上直接调用方法，且**不 `await`**、不是项目里的函数：`entries.append(e)`、`req.memo.strip()`、
   `(check or {}).get("reason")`；
6. 方法链：从步骤结果开始的（`(await validate(req)).get("reason")`、`r.get("reason").strip()`，`r` 来自步骤），或链上
   全是取值方法的（`get`、`pop`、`items`、`keys`、`values`、`copy`、`strip`、`split`、`splitlines`、`lower`、`upper`、
   `startswith`、`endswith`、`replace`），如 `req.memo.strip().lower()`；
7. 派发任务（taskiq 的 `任务.kiq(...)`）和框架编排原语（项目用 DBOS 时白名单上的 `DBOS.sleep` 等，见 [dbos.md](dbos.md)）；
8. `asyncio.to_thread(f, …)` 按调用 `f(…)` 判断：`f` 是步骤就放行，是普通函数照报。在线程里跑同步步骤就用它
   （`asyncio.get_running_loop()` 本身报 SM001，所以别在编排函数里取 loop 再 `run_in_executor`）。

其余一律报：日志（`logger.info`）、计数、模块函数（`time.time()`、`json.dumps(...)`、`uuid.uuid4()`）、没有标记的
项目函数（`fee_of(x)`、`self._helper()`）、`await` 局部对象或参数上的方法（`await client.get(url)`）。

<!-- violates: SM001 -->
```python
import asyncio
import logging
import time
from pystepkit import outcome, step, workflow

logger = logging.getLogger(__name__)

def fee_of(amount):
    return min(amount * 0.001, 25)

@step(title="执行转账")
async def execute_transfer(req, fee):
    return {"receipt_no": f"TR-{req.request_id}", "fee": fee}

@workflow(title="跨币种转账")
async def transfer(req, client):
    started = time.time()  # ← SM001
    fee = await asyncio.to_thread(fee_of, req.amount)  # ← SM001
    quote = await client.get(f"/quotes/{req.currency}")  # ← SM001
    receipt = await execute_transfer(req, fee)
    logger.info("转账完成 %s", receipt["receipt_no"])  # ← SM001
    return outcome("ok", title="转账完成", receipt=receipt, started=started, quote=quote)
```

改法：取时间、算手续费、发请求、写日志都挪进步骤。

<!-- ok -->
```python
import logging
import time
from pystepkit import outcome, step, workflow

logger = logging.getLogger(__name__)

def fee_of(amount):
    return min(amount * 0.001, 25)

@step(title="查询汇率报价")
async def fetch_quote(client, currency):
    return await client.get(f"/quotes/{currency}")

@step(title="执行转账")
async def execute_transfer(req, quote):
    receipt = {"receipt_no": f"TR-{req.request_id}", "fee": fee_of(req.amount), "at": time.time()}
    logger.info("转账完成 %s", receipt["receipt_no"])
    return receipt

@workflow(title="跨币种转账")
async def transfer(req, client):
    quote = await fetch_quote(client, req.currency)
    receipt = await execute_transfer(req, quote)
    return outcome("ok", title="转账完成", receipt_no=receipt["receipt_no"])
```

允许的写法汇总（零违规）：

<!-- ok -->
```python
import asyncio
from decimal import Decimal
from pystepkit import outcome, step, workflow

@step(title="参数校验")
def validate(req) -> dict:
    return {"ok": True, "reason": ""}

@step(title="生成记账分录")
async def build_entries(req) -> list:
    return [{"account": req.from_account, "amount": req.amount}]

@workflow(title="账户转账")
async def transfer(req):
    check = await asyncio.to_thread(validate, req)  # 同步步骤放进线程：按被执行的步骤判断
    reason = (await asyncio.to_thread(validate, req)).get("reason")  # 步骤结果上直接取值
    first = check.get("reason").strip()  # 方法链从步骤结果开始
    memo = req.memo.strip().lower()  # 参数上全是取值方法的链
    entries = await build_entries(req)
    amounts = [e["amount"] for e in entries]  # 推导式
    notes = []
    notes.append(f"共 {len(entries)} 笔")  # 局部变量上的方法、内置函数、f-string
    total = Decimal(0) + sum(amounts)  # 构造对象（大写开头）
    if total > 50000:  # 条件里只有比较
        raise ValueError(str(reason))
    return outcome("ok", title="转账完成", first=first, memo=memo, notes=notes)
```

### SM002 判断条件里不能做计算

报：`SM002 判断条件里不能做计算：X(…)，改为引用步骤结果或判断函数`。

`if` / `elif` / `while` 的条件里，调用只能是：步骤或判断函数（可以 `await`）、内置函数（`if len(entries) > 3:`）、
局部变量或参数上的方法（同 SM001 第 5、6 条），以及项目用 DBOS 时白名单上的 DBOS 原语（`if DBOS.patch("…"):` 是
正当写法；白名单上的其他原语写在条件里也不报）。条件里调用普通函数、构造对象、`outcome`、taskiq 的 `.kiq(...)`：
报 SM002。不含调用的比较照常写：`if check["ok"]:`、`if req.amount > SINGLE_LIMIT:`。

为什么：判断决定走向。条件里算出来的值不在图上、也不被记录，重放时可能算出不同的结果。写成 `@condition`，菱形
就有中文标题——但判断函数本身也不被记录，它若自己去读会变的状态（时间、配置、数据库），重放时照样可能走另一条路。
所以**会变的数据由步骤读出来（步骤的结果会被记录），判断函数只判断传给它的参数**。

<!-- violates: SM002 -->
```python
from pystepkit import outcome, step, workflow
from app.settings import feature_enabled

@step(title="提交人工复核")
async def submit_for_review(req): ...

@workflow(title="账户转账")
async def transfer(req):
    if feature_enabled("manual_review") and req.amount > 20000:  # ← SM002
        await submit_for_review(req)
        return outcome("skipped", title="已转人工复核")
    return outcome("ok", title="转账完成")
```

改法：步骤读开关，判断函数只判断步骤的结果。

<!-- ok -->
```python
from pystepkit import condition, outcome, step, workflow
from app.settings import feature_enabled

@step(title="读取复核开关")
async def load_review_switch() -> dict:
    return {"enabled": feature_enabled("manual_review")}

@condition(title="需要人工复核？")
def needs_review(req, switch: dict) -> bool:
    return switch["enabled"] and req.amount > 20000

@step(title="提交人工复核")
async def submit_for_review(req): ...

@workflow(title="账户转账")
async def transfer(req):
    switch = await load_review_switch()
    if needs_review(req, switch):
        await submit_for_review(req)
        return outcome("skipped", title="已转人工复核")
    return outcome("ok", title="转账完成")
```

判断函数的写法：

- **不含调用的判断直接写在 `if` 里，不要为它包一个函数**：`if job is None or row is None:`、`if not ok:`、`if running:` 都不违规，
  图上照样是一个菱形（显示条件的原文）。`def already_running(running): return running` 这样的包装只让读代码的人多跳一层。
  判断里有真正的逻辑（几项条件的组合、要单独测试、几处共用），或者它要有中文标题（写进了需求的流程）时，才写成 `@condition`。
- 参数是步骤的结果或请求本身，函数体只做判断（示例里"查询可用余额"把数据查出来，"余额不足？"只判断它的结果）。
  检查器不查判断函数内部，这一条靠自觉。
- 在条件里**单独**调用它（可以 `await`）。`if not cond(...)`、`if a(x) and b(x)` 不违规，但菱形只在条件恰好是对判断
  函数的一次调用时才显示它的标题，否则显示代码原文；要反过来就写反向的判断函数（`lacks_balance`，不是 `not has_balance`）。

### SM003 步骤不调用其他步骤

报：`SM003 步骤 A 里不能调用另一个步骤 B`。`asyncio.to_thread(另一个步骤, …)`、`asyncio.to_thread(lambda: 另一个步骤(…))` 也算。步骤里可以调用普通函数、
判断函数，也可以递归调用自己。

为什么：步骤是图上的一个节点，步骤里再调用的步骤藏进了节点里，图上看不到，也不会被单独记录。要先后做两件事，
就在编排函数里先后调用两个步骤；要共用代码，就抽成普通函数让两个步骤各自调用（示例里的 `send_message`）。

<!-- violates: SM003 -->
```python
from pystepkit import outcome, step, workflow

@step(title="发通知")
async def notify(account: str, text: str) -> None:
    print(account, text)

@step(title="拒绝并说明原因")
async def reject(req, reason: str) -> None:
    req.status = "rejected"
    await notify(req.from_account, f"转账被拒绝：{reason}")  # ← SM003

@workflow(title="账户转账")
async def transfer(req):
    await reject(req, "余额不足")
    return outcome("failed", title="余额不足，已拒绝")
```

改法：两个步骤都调用同一个普通函数（类写法里 `self.另一个步骤(...)` 同样报 SM003，改法相同）。

<!-- ok -->
```python
from pystepkit import outcome, step, workflow

def send_message(account: str, text: str) -> None:
    print(account, text)

@step(title="发通知")
async def notify(account: str, text: str) -> None:
    send_message(account, text)

@step(title="拒绝并说明原因")
async def reject(req, reason: str) -> None:
    req.status = "rejected"
    send_message(req.from_account, f"转账被拒绝：{reason}")

@workflow(title="账户转账")
async def transfer(req):
    await reject(req, "余额不足")
    return outcome("failed", title="余额不足，已拒绝")
```

### SM004 编排函数里不能定义内部函数

报：`SM004 编排函数里不能定义内部函数`。编排函数体里的 `def`、`async def`、`lambda` 都算，包括
`sorted(xs, key=lambda e: …)` 里的 lambda。为什么：内部函数被当作数据传给别处执行，里面的逻辑在图上看不到。

<!-- violates: SM004 -->
```python
from pystepkit import outcome, step, workflow

@step(title="生成记账分录")
async def build_entries(req) -> list:
    return [{"seq": 2, "side": "贷"}, {"seq": 1, "side": "借"}]

@step(title="记一笔账")
async def post_entry(entry: dict) -> None: ...

@workflow(title="账户转账")
async def transfer(req):
    entries = await build_entries(req)
    for entry in sorted(entries, key=lambda e: e["seq"]):  # ← SM004
        await post_entry(entry)
    return outcome("ok", title="转账完成")
```

改法：排序、过滤放进产出数据的步骤里，编排函数只做循环。

<!-- ok -->
```python
from pystepkit import outcome, step, workflow

@step(title="生成记账分录")
async def build_entries(req) -> list:
    entries = [{"seq": 2, "side": "贷"}, {"seq": 1, "side": "借"}]
    return sorted(entries, key=lambda e: e["seq"])

@step(title="记一笔账")
async def post_entry(entry: dict) -> None: ...

@workflow(title="账户转账")
async def transfer(req):
    entries = await build_entries(req)
    for entry in entries:
        await post_entry(entry)
    return outcome("ok", title="转账完成")
```

## 检查器查不出来的写法

检查器宁可漏报也不误报。下面这些在编排函数里**不报，但同样不允许**——通过检查不等于写对了，照样放进步骤（另外，
判断函数内部不检查，步骤内部只查 SM003）：

- 有副作用的内置函数：`print`、`open`、`input`、`exec`、`eval`（所有内置函数都不报）；
- 大写开头的调用：工厂、客户端、会话（`httpx.AsyncClient()`、`SessionLocal()`），检查器当作构造数据；
- 局部变量、参数（包括 `self`）上**不 `await`** 的单个方法调用：`f.read()`、`session.execute(q)`、`session.commit()`、
  `self.repo.save(x)`。检查器分不出这个变量是数据还是文件、会话、客户端。

下面这个编排函数检查器一处都不报，但标了 `# ← 漏报` 的每一行都该挪进步骤：

<!-- missed: 有副作用的内置函数、大写开头的客户端和会话、局部变量上的方法 -->
```python
import httpx
from pystepkit import outcome, workflow
from app.db import SessionLocal

@workflow(title="账户转账")
async def transfer(req):
    print("开始转账", req.request_id)  # ← 漏报
    with open("/etc/transfer-limits.json") as f:  # ← 漏报
        limits = f.read()  # ← 漏报
    client = httpx.AsyncClient()  # ← 漏报
    with SessionLocal() as session:  # ← 漏报
        session.execute("update accounts set frozen = 1")  # ← 漏报
        session.commit()  # ← 漏报
    return outcome("ok", title="转账完成", limits=limits, client=client)
```

反过来，有两类误报（检查器报了，其实没有重放风险）。换写法避开，不要为此关掉检查、
去掉标记或改钩子：**纯函数辅助**（K2、K3，如 `_error_text(e)`、`_attempts(total, interval)`）照报 SM001——能用内置函数
就用（`str(e)`），只依赖常量的在模块级算成常量，其余在步骤里算；**装满 DBOS 句柄的列表上的方法链**（R3）见 [dbos.md](dbos.md)。
