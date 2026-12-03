"""README 里的评测规模必须与数据文件一致，防止文档漂移。"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_readme_dataset_counts_match_data():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    pdf_count = len(
        json.loads((ROOT / "data" / "pdf_qa.json").read_text(encoding="utf-8"))["questions"]
    )
    ocr_count = len(
        json.loads((ROOT / "data" / "pdf_qa_ocr.json").read_text(encoding="utf-8"))["questions"]
    )
    assert f"真实 PDF 页码评测（{pdf_count} 题" in readme, f"README 未同步 {pdf_count} 题主集"
    assert f"扫描件 OCR 专项（{ocr_count} 题" in readme, f"README 未同步 {ocr_count} 题 OCR 集"
