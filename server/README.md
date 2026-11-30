# pystepmap

**把 Python 后端代码画成业务流程图。** 每个接口、后台任务、命令各画成一条"功能线"：先做什么 → 判断什么 →
在什么情况下以什么结局结束。让 AI 替你写后端时，不读代码也能看懂它写了什么流程、改了哪里、测试走到了哪些路。

![pystepmap 平台：左边是功能线列表，中间是「账户转账」的流程图，右边是选中节点的源码](https://raw.githubusercontent.com/xiaoyin1993/pystepmap/main/docs/images/overview.png)

- 代码不需要任何标记：认得出 FastAPI / Flask 的接口，taskiq / Celery / DBOS 的任务和工作流，click / typer 的命令和脚本
- 分析只读，不导入、不执行被分析项目的代码；平台只监听 `127.0.0.1`，数据存在 `~/.pystepmap/`
- 代码改了标出流程哪里变了；跑测试看真实走过的路；先写需求再对照实现
- `pystepmap mcp` 把同一份数据交给 Claude Code

## 安装

需要 Python 3.12 及以上。

```bash
uv tool install pystepmap      # 或者：pip install pystepmap
```

## 开始

```bash
pystepmap serve                                    # 打开平台 http://127.0.0.1:5179，点"添加第一个项目"
pystepmap analyze /path/to/project -o graph.json   # 只用命令行
claude mcp add --scope user pystepmap -- pystepmap mcp   # 接入 Claude Code
```

想让 AI 写的流程代码带全中文标题、遵守编排约束时，在项目里装标记包 `pystepkit`，再用
`pystepmap kit install <项目目录>` 装上约束套件。

完整文档见 [GitHub](https://github.com/xiaoyin1993/pystepmap)。
