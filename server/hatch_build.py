"""打包时把打包好的前端（仓库的 web/dist，npm run build 的产物）放进 pystepmap_server/web/：pip install pystepmap
之后 pystepmap serve 直接有界面。web/dist 不进 git，在仓库里构建前先 npm run build。
- 在仓库里构建、web/dist 有：wheel 里放 pystepmap_server/web/，源码包（sdist）里放 src/pystepmap_server/web/
- 从源码包构建 wheel：前端已经在包目录 src/pystepmap_server/web/ 里，按普通文件打进去
- 都没有（比如 pip install git+… 直接从仓库装）：照样构建，只是没有界面，pystepmap serve 的首页说明怎么打包前端；
  设了环境变量 PYSTEPMAP_REQUIRE_WEB=1 时报错（发布用，免得发出没有界面的包）
- 可编辑安装（uv sync）不放：运行时直接用仓库里的 web/dist（app.default_web_dist）
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from hatchling.builders.hooks.plugin.interface import BuildHookInterface

PACKED = "src/pystepmap_server/web"


class WebDistHook(BuildHookInterface):
    def initialize(self, version: str, build_data: dict[str, Any]) -> None:
        if version == "editable":
            return
        root = Path(self.root)
        dist = root.parent / "web" / "dist"
        if (dist / "index.html").is_file():
            dest = PACKED if self.target_name == "sdist" else "pystepmap_server/web"
            build_data["force_include"][str(dist)] = dest
        elif not (root / PACKED / "index.html").is_file():
            message = "没有打包好的前端（web/dist/index.html）：先在 web/ 下 npm install && npm run build"
            if os.environ.get("PYSTEPMAP_REQUIRE_WEB") == "1":
                raise FileNotFoundError(message)
            self.app.display_warning(f"{message}；这次构建的包没有界面")
