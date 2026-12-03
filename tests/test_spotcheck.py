"""抽检标签 v2（AI 重评）与历史快照的边界与一致率。

约束：旧文件 judge_spotcheck_labels.json / judge_spotcheck.json / judge_spotcheck.md
是 2026-11-28 的历史快照，不得被 v2 流程改写；v2 只新增文件。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

from judge_spotcheck import provenance_note  # noqa: E402

DIMENSIONS = ("correctness", "faithfulness", "citation_support", "refusal")


def load(name: str) -> dict:
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def test_historical_labels_are_preserved():
    doc = load("judge_spotcheck_labels.json")
    assert len(doc["labels"]) == 50
    assert doc["reviewed_at"] == "2026-11-28"
    assert doc["provenance"]["author_reviewed"] == 20
    assert doc["provenance"]["ai_initial_author_delegated"] == 30
    assert sum(item["source"] == "author_reviewed" for item in doc["labels"].values()) == 20


def test_v2_labels_cover_the_same_30_samples():
    old = load("judge_spotcheck_labels.json")
    new = load("judge_spotcheck_labels_v2.json")
    expected = [
        qid
        for qid in old["sample_ids"]
        if old["labels"][qid]["source"] == "ai_initial_author_delegated"
    ]
    assert new["sample_ids"] == expected
    assert list(new["labels"]) == expected
    assert new["provenance"]["ai_reviewed_20261129"] == 30
    assert new["confirmed_by_author"] is False
    for item in new["labels"].values():
        assert item["source"] == "ai_reviewed_20261129"
        assert item["note"]
        for dim in DIMENSIONS:
            assert isinstance(item[dim], int) and 0 <= item[dim] <= 2


def test_v2_scores_are_reviewed_not_copied():
    old = load("judge_spotcheck_labels.json")["labels"]
    new = load("judge_spotcheck_labels_v2.json")["labels"]
    changed = [
        qid
        for qid in new
        if any(new[qid][dim] != old[qid][dim] for dim in DIMENSIONS)
    ]
    # 旧初评里 7 条漏要点的用例，按新回答重评后全部补齐
    assert len(changed) == 7
    for qid in changed:
        assert all(new[qid][dim] == 2 for dim in DIMENSIONS)


def test_v2_agreement_output_is_consistent():
    doc = load("judge_spotcheck_v2.json")
    metrics = doc["metrics"]
    assert metrics["sample_size"] == 30
    assert len(doc["rows"]) == 30
    assert all(row["human"]["overall"] == 8 for row in doc["rows"])
    assert metrics["human_vs_rule"]["pass_agreement"] == 1.0
    assert metrics["human_vs_rule"]["overall"]["exact"] >= 0.9
    assert metrics["human_vs_llm"]["pass_agreement"] == 1.0
    # v2 全是 AI 重评，不应出现「独立人工子集」
    assert "independent_subset" not in metrics


def test_provenance_note_labels_sources():
    note = provenance_note(
        {"author_reviewed": 20, "ai_initial_author_delegated": 30, "note": "说明"}
    )
    assert note == "：20 条作者逐条确认 + 30 条作者授权按 AI 初评合并（未逐条复核）"
    assert (
        provenance_note({"ai_reviewed_20261129": 30})
        == "：30 条由 AI 按 rubric 重评（非作者复核）"
    )
