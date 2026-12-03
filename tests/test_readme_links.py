"""仓库 Markdown 本地链接回归：指向本仓库文件的链接必须真实存在。"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKIP_PARTS = {".pytest_cache", "__pycache__", ".git", ".ruff_cache"}


def test_all_markdown_local_links_exist():
    missing = []
    for path in ROOT.rglob("*.md"):
        if SKIP_PARTS & set(path.parts):
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        for target in re.findall(r"\]\(([^)\s]+)\)", text):
            if target.startswith(("http://", "https://", "#", "mailto:", "file:")):
                continue
            link = target.split("#", 1)[0]
            if link and not (path.parent / link).exists():
                missing.append((str(path.relative_to(ROOT)), target))
    assert not missing, f"这些本地链接不存在：{missing[:20]}"
