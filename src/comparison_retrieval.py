"""对比题按合同分别检索，再融合成统一候选。

两份合同的条款混在一个候选池时，CE 会给更贴近问法的那份合同更高分，
另一份合同的相关条款容易被挤出 Top-K。按合同各召回一次，保证两边都有代表。
"""

from __future__ import annotations

from fusion import rrf_fuse

COMPARISON_PER_CONTRACT = 4


def retrieve_per_contract(
    search_query: str,
    rerank_query: str,
    contract_ids: list[str],
    search,
    reranker,
    candidate_depth: int = 20,
    per_contract_k: int = COMPARISON_PER_CONTRACT,
    top_k: int = 5,
) -> tuple[list[dict], dict[str, float]]:
    """每份合同各召回 candidate_depth 条，组内 RRF 后取 per_contract_k 条，
    合并后按 CE 分数重排取 top_k。"""
    fused_items: list[dict] = []
    ce_scores: dict[str, float] = {}
    for contract_id in contract_ids:
        candidates = search(search_query, contract_id, candidate_depth)
        if not candidates:
            continue
        ce_ranked = reranker.score(rerank_query, candidates)
        for item in ce_ranked:
            ce_scores[item["clause_id"]] = item["ce_score"]
        fused_items.extend(
            rrf_fuse([candidates, ce_ranked], k=60, top_k=per_contract_k)
        )

    unique = []
    seen = set()
    for item in fused_items:
        if item["clause_id"] in seen:
            continue
        seen.add(item["clause_id"])
        unique.append(item)
    unique.sort(
        key=lambda item: (
            -ce_scores.get(item["clause_id"], 0.0),
            item["clause_id"],
        )
    )
    return unique[:top_k], ce_scores
