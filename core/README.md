# pystepmap-core

[pystepmap](https://github.com/xiaoyin1993/pystepmap) 的分析引擎和命令行：把 Python 后端代码静态分析成业务流程图。
只用标准库。

一般不用单独装它：`pip install pystepmap`（或 `uv tool install pystepmap`）会连同平台、MCP 服务一起装上。只要命令行
（`pystepmap analyze`、`pystepmap check`、`pystepmap kit`）、不要平台时可以只装它：

```bash
pip install pystepmap-core
pystepmap analyze /path/to/project -o graph.json
```

文档见 [GitHub](https://github.com/xiaoyin1993/pystepmap)。
