"""扫描件 OCR 评测集契约：只校验结构与扫描件属性，OCR 重解析留给评测脚本。"""

from __future__ import annotations

import json
from pathlib import Path

import pymupdf

ROOT = Path(__file__).resolve().parents[1]
DATASET = json.loads((ROOT / "data" / "pdf_qa_ocr.json").read_text(encoding="utf-8"))


def test_ocr_dataset_counts_and_ids():
    questions = DATASET["questions"]
    assert len(questions) == 51
    assert len({item["id"] for item in questions}) == 51
    assert sum(item["answerable"] for item in questions) == 39
    assert sum(not item["answerable"] for item in questions) == 12
    assert set(DATASET["contracts"]) == {"pdf_shaanxi_lease_scan"}


def test_ocr_contract_is_a_scan_without_text_layer():
    meta = DATASET["contracts"]["pdf_shaanxi_lease_scan"]
    path = ROOT / "data" / "pdf_contracts" / meta["file"]
    doc = pymupdf.open(path)
    assert doc.page_count == meta["pages"] == 6
    assert sum(len(page.get_text().strip()) for page in doc) == 0


def test_ocr_gold_points_into_the_scan():
    for item in DATASET["questions"]:
        if not item["answerable"]:
            assert item["gold_clause_ids"] == []
            assert item["gold_pages"] == []
            continue
        assert item["gold_clause_ids"], item["id"]
        assert item["gold_pages"], item["id"]
        assert all(
            clause_id.startswith("pdf_shaanxi_lease_scan_")
            for clause_id in item["gold_clause_ids"]
        ), item["id"]
        assert all(1 <= page <= 6 for page in item["gold_pages"]), item["id"]



