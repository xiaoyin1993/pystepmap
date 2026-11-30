# pystepkit

[pystepmap](https://github.com/xiaoyin1993/pystepmap) 的流程标记：`@workflow`、`@step` / `@node`、`@condition`、
`outcome(...)`。只给函数挂属性并原样返回，零依赖、运行时零开销。

pystepmap 不打标记也能分析代码；标记只用来给流程图起全中文的标题、分组，以及让 `pystepmap check` 检查编排约束。

```bash
uv add pystepkit      # 或者：pip install pystepkit
```

```python
from pystepkit import condition, outcome, step, workflow


@step(title="扣减余额")
def debit(account, amount): ...


@condition(title="余额够吗？")
def enough(account, amount) -> bool: ...


@workflow(title="账户转账")
def transfer(account, amount):
    if not enough(account, amount):
        return outcome("failed", title="余额不足")
    debit(account, amount)
    return outcome("ok", title="转账成功")
```

标记怎么写、四条约束各自禁止什么，见
[SKILL.md](https://github.com/xiaoyin1993/pystepmap/blob/main/.claude/skills/flow-style/SKILL.md)。
