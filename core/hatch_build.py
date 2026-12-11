"""打包时把约束套件的文件放进 pystepmap/kit_assets/（pystepmap kit install 装进别的项目的就是它们）。

这些文件在仓库里各在自己用的位置（core/ 之外），不能写死在 pyproject.toml 的 force-include 里：从源码包（sdist）
再打 wheel 时，解开的源码包里没有 core/ 之外的目录。所以：
- 在仓库里构建：从原来的位置拿，wheel 里放 pystepmap/kit_assets/，源码包里放 src/pystepmap/kit_assets/
- 从源码包构建 wheel：文件已经在包目录 src/pystepmap/kit_assets/ 里，按普通文件打进去
- 可编辑安装（uv sync）不放：运行时直接用仓库里的位置（kit.asset_sources）
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from hatchling.builders.hooks.plugin.interface import BuildHookInterface

ASSETS = {  # 相对仓库根目录的位置 → kit_assets/ 里的文件名
    ".claude/skills/flow-style/SKILL.md": "SKILL.md",
    ".claude/skills/flow-style/dbos.md": "dbos.md",
    ".claude/skills/flow-style/requirements.md": "requirements.md",
    ".claude/skills/flow-style/routes.md": "routes.md",
    ".claude/skills/flow-style/examples.md": "examples.md",
    "examples/transfer/transfer_workflow.py": "transfer_workflow.py",
    "kit/hooks/check_edited_file.py": "check_edited_file.py",
    "kit/hooks/pre-commit": "pre-commit",
    "kit/openspec/flow-rules.yaml": "openspec-flow-rules.yaml",
}
PACKED = "src/pystepmap/kit_assets"


class KitAssetsHook(BuildHookInterface):
    def initialize(self, version: str, build_data: dict[str, Any]) -> None:
        if version == "editable":
            return
        root = Path(self.root)
        for source, name in ASSETS.items():
            in_repo = root.parent / source
            if in_repo.is_file():
                dest = f"{PACKED}/{name}" if self.target_name == "sdist" else f"pystepmap/kit_assets/{name}"
                build_data["force_include"][str(in_repo)] = dest
            elif not (root / PACKED / name).is_file():
                raise FileNotFoundError(f"找不到约束套件的文件 {source}（也不在 {PACKED}/ 里）")
