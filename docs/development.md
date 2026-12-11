# 开发

仓库结构、怎么跑 pystepmap 自己的测试、改前端时的开发模式。回到 [README](../README.md)。

## 仓库结构

仓库里有三个包和一个前端：

- `core`（`pystepmap-core`）：分析引擎、命令行 `pystepmap`、记录插件 `pystepmap.trace`。
- `kit/pystepkit`（`pystepkit`）：给业务代码打流程标记的装饰器（`@workflow`、`@step` / `@node`、`@condition`、
  `outcome(...)`），零依赖、运行时零开销。不打标记的代码照样能分析；标记只影响标题、分组和约束检查。
- `server`（`pystepmap`）：平台后端（FastAPI，SQLite 存储，只监听 `127.0.0.1`）和给 Claude Code 用的 MCP 服务
  （`pystepmap mcp`）。引擎不依赖它。发布名就叫 `pystepmap`：它依赖另外两个包，`pip install pystepmap` 装上全部。
- `web/`：平台的前端（Vue 3 + Vue Flow + elkjs），打包后由 `pystepmap serve` 直接提供；发布时打进 `pystepmap` 包里。

## 从源码运行

需要 Python 3.12 及以上、[uv](https://docs.astral.sh/uv/) 和 Node.js 20.19+ 或 22.12+（打包前端用）：

```bash
git clone https://github.com/xiaoyin1993/pystepmap.git
cd pystepmap
uv sync                                          # 三个包以可编辑方式装进 .venv
cd web && npm install && npm run build && cd ..  # 打包前端到 web/dist（第一次，和前端代码更新以后）
uv run pystepmap serve
```

## 跑测试

需要 Python 3.12 及以上和 [uv](https://docs.astral.sh/uv/)。在仓库根目录：

```bash
uv sync                  # 建 .venv，装好 core、pystepkit 和开发依赖
uv run pytest -q -n auto # 跑 pystepmap 自己的全部测试：多进程（pytest-xdist），约 1 分钟，一个进程要近 4 分钟
```

`-n auto` 没有写进 pytest 配置的 `addopts`：只跑一个文件、一个测试时起几个工作进程反而多花几秒，`--pdb` 也不能和多进程
一起用。

## 开发模式（改前端时）

两个终端：

```bash
uv run pystepmap serve --no-open   # 终端 1：后端，端口 5179
cd web && npm run dev            # 终端 2：Vite 开发服务器，打开 http://localhost:5180（改代码自动刷新）
```

开发服务器把 `/api` 转给 `http://127.0.0.1:5179`（`web/vite.config.ts`）。后端用了别的端口时，启动开发服务器前设
环境变量 `PYSTEPMAP_API`，例如 `PYSTEPMAP_API=http://127.0.0.1:5191 npm run dev`；开发服务器换端口用
`npm run dev -- --port 5181`，页面要用 `http://localhost:<端口>` 打开（它只监听 localhost）。前端的测试：`cd web && npm test`
（设 `PYSTEPMAP_TEST_GRAPHS=<放了图 JSON 的目录>` 时，再对目录里每张真实图的每条功能线做排版检查；设
`PYSTEPMAP_TEST_DIFFS=<目录>` 时，用存下来的图和 `/diff` 响应检查画布标记，见 `web/src/diffview.acceptance.test.ts`；设
`PYSTEPMAP_TEST_API=http://127.0.0.1:<端口>/api` 时，对一个开着的后端最近一次运行的每个测试检查运行路径叠到图上的结果，见
`web/src/runview.acceptance.test.ts`）、`npm run build`。

## 发布到 PyPI

三个包一起发版、版本号一致，发版时改这几处：`core/pyproject.toml`、`kit/pystepkit/pyproject.toml`、
`server/pyproject.toml` 的 `version`，`server/pyproject.toml` 里依赖 `pystepmap-core==` 的版本，`core/src/pystepmap/__init__.py`
和 `server/src/pystepmap_server/__init__.py` 的 `__version__`。提交之后打标签推上去：

```bash
git tag v0.1.1
git push origin main v0.1.1
```

`.github/workflows/release.yml` 接着做：核对标签和上面几处版本号一致 → 打包前端 → `uv build --all-packages`（每个包都是
先打源码包、再从源码包打 wheel，前端打进 `pystepmap` 包的 `pystepmap_server/web/`，约束套件的文件打进 `pystepmap-core`
的 `pystepmap/kit_assets/`）→ 在干净的环境里装一遍做冒烟检查 → 用 PyPI 的 Trusted Publishing 上传（不用存 token；
每个包一个上传任务，`pystepmap-core`、`pystepkit` 先传，`pystepmap` 最后）。在 GitHub 的 Actions 页面手动运行这个
工作流时只打包、检查，不上传。

PyPI 上每个项目配一个 trusted publisher（第一次发布前项目还不存在，在
[账号的 Publishing 页面](https://pypi.org/manage/account/publishing/) 加 pending publisher）。Owner `xiaoyin1993`、
Repository `pystepmap`、Workflow `release.yml` 都一样，Environment 各不相同：

| PyPI 项目 | Environment |
|---|---|
| `pystepmap` | `pypi` |
| `pystepmap-core` | `pypi-core` |
| `pystepkit` | `pypi-kit` |

三个项目不能共用一个 Environment：PyPI 上同一组（仓库、工作流、环境）只能登记给一个待创建的项目，一次上传也只能新建
一个项目。

本地检查打包：

```bash
cd web && npm run build && cd ..
uv build --all-packages -o dist
```

打 `pystepmap` 的 wheel 时找不到 `web/dist` 只给一条警告，包里没有界面；发布时设了 `PYSTEPMAP_REQUIRE_WEB=1`，找不到就报错。
