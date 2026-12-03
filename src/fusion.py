"""通用 RRF 融合。"""

from __future__ import annotations


def rrf_fuse(
    rankings: list[list[dict]],
    k: int = 60,
    top_k: int = 5,
    weights: list[float] | None = None,
) -> list[dict]:
    if not rankings:
        return []
    if weights is None:
        weights = [1.0] * len(rankings)
    if len(weights) != len(rankings):
        raise ValueError("weights 数量必须与 rankings 一致")

    scores: dict[str, float] = {}
    items: dict[str, dict] = {}
    for ranking, weight in zip(rankings, weights):
        for rank, item in enumerate(ranking, 1):
            clause_id = item["clause_id"]
            scores[clause_id] = scores.get(clause_id, 0.0) + weight / (k + rank)
            items.setdefault(clause_id, item)

    ordered = sorted(scores.items(), key=lambda row: (-row[1], row[0]))
    return [
        {**items[clause_id], "score": round(score, 6)}
        for clause_id, score in ordered[:top_k]
    ]
