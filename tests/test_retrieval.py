"""检索指标：Recall@5(any/all)、MRR 与 Gold coverage。"""

from __future__ import annotations

from retrieval import aggregate, score_retrieval


def test_score_retrieval_partial_hits():
    result = score_retrieval(
        [{"clause_id": "c01"}, {"clause_id": "c02"}, {"clause_id": "c03"}],
        ["c02", "c09"],
    )
    assert result["recall_any"] is True
    assert result["recall_all"] is False
    assert result["gold_coverage"] == 0.5
    assert result["first_relevant_rank"] == 2
    assert result["mrr"] == 0.5
    assert result["gold_hits"] == ["c02"]


def test_score_retrieval_full_and_miss():
    full = score_retrieval([{"clause_id": "c01"}, {"clause_id": "c02"}], ["c01", "c02"])
    assert full["recall_all"] is True
    assert full["gold_coverage"] == 1.0
    assert full["mrr"] == 1.0

    miss = score_retrieval([{"clause_id": "c01"}], ["c09"])
    assert miss["recall_any"] is False
    assert miss["recall_all"] is False
    assert miss["gold_coverage"] == 0.0
    assert miss["first_relevant_rank"] is None
    assert miss["mrr"] == 0.0


def test_aggregate_averages_and_empty():
    results = [
        {"recall_any": True, "recall_all": False, "mrr": 1.0, "gold_coverage": 0.5},
        {"recall_any": True, "recall_all": True, "mrr": 0.5, "gold_coverage": 1.0},
    ]
    summary = aggregate(results)
    assert summary["questions"] == 2
    assert summary["recall_at_5_any"] == 1.0
    assert summary["recall_at_5_all"] == 0.5
    assert summary["mrr"] == 0.75
    assert summary["gold_coverage_at_5"] == 0.75

    empty = aggregate([])
    assert empty["questions"] == 0
    assert empty["recall_at_5_all"] == 0.0
