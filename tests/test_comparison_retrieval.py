"""对比题按合同分别检索、组内融合与合并重排。"""

from __future__ import annotations

from comparison_retrieval import retrieve_per_contract


class FakeSearch:
    def __init__(self):
        self.calls: list[tuple[str, int]] = []

    def __call__(self, text: str, contract_id: str, depth: int) -> list[dict]:
        self.calls.append((contract_id, depth))
        return [
            {
                "clause_id": f"{contract_id}_c{number:02d}",
                "contract_id": contract_id,
                "heading": f"标题 {number}",
                "text": f"正文 {number}",
                "score": round(1.0 / number, 6),
            }
            for number in range(1, depth + 1)
        ]


class FakeReranker:
    def __init__(self):
        self.queries: list[str] = []

    def score(self, query: str, candidates: list[dict]) -> list[dict]:
        self.queries.append(query)
        ranked = sorted(
            candidates,
            key=lambda item: int(item["clause_id"][-2:]),
            reverse=True,
        )
        return [
            {**item, "ce_score": float(int(item["clause_id"][-2:]))}
            for item in ranked
        ]


def test_each_contract_gets_quota_and_merged_by_ce():
    search = FakeSearch()
    reranker = FakeReranker()
    retrieved, ce_scores = retrieve_per_contract(
        "验收 期限",
        "对比两份合同的验收期限",
        ["lease_001", "lease_002"],
        search,
        reranker,
        candidate_depth=6,
        per_contract_k=2,
        top_k=5,
    )

    assert search.calls == [("lease_001", 6), ("lease_002", 6)]
    assert reranker.queries == ["对比两份合同的验收期限"] * 2
    assert len(ce_scores) == 12

    # 每份合同组内 RRF 取 2 条，合并后按 CE 分数降序。
    assert len(retrieved) == 4
    assert {item["contract_id"] for item in retrieved} == {"lease_001", "lease_002"}
    for contract_id in ("lease_001", "lease_002"):
        assert sum(item["contract_id"] == contract_id for item in retrieved) == 2
    scores = [ce_scores[item["clause_id"]] for item in retrieved]
    assert scores == sorted(scores, reverse=True)


def test_top_k_truncates_merged_candidates():
    retrieved, _ = retrieve_per_contract(
        "验收",
        "验收",
        ["lease_001", "lease_002"],
        FakeSearch(),
        FakeReranker(),
        candidate_depth=6,
        per_contract_k=2,
        top_k=3,
    )
    assert len(retrieved) == 3


def test_duplicate_clause_ids_are_deduplicated():
    def duplicate_search(text, contract_id, depth):
        return [{
            "clause_id": "shared_c01",
            "contract_id": contract_id,
            "heading": "共享条款",
            "text": "同一段正文",
            "score": 1.0,
        }]

    retrieved, ce_scores = retrieve_per_contract(
        "共享",
        "共享",
        ["lease_001", "lease_002"],
        duplicate_search,
        FakeReranker(),
    )
    assert [item["clause_id"] for item in retrieved] == ["shared_c01"]
    assert ce_scores == {"shared_c01": 1.0}


def test_contract_without_candidates_is_skipped():
    def partial_search(text, contract_id, depth):
        if contract_id == "service_002":
            return []
        return FakeSearch()(text, contract_id, depth)

    retrieved, ce_scores = retrieve_per_contract(
        "验收",
        "验收",
        ["lease_001", "service_002"],
        partial_search,
        FakeReranker(),
        candidate_depth=6,
        per_contract_k=2,
    )
    assert retrieved
    assert {item["contract_id"] for item in retrieved} == {"lease_001"}
    assert len(ce_scores) == 6
