"""向量检索 + BM25 的 RRF 混合检索。"""

from __future__ import annotations


class HybridIndex:
    def __init__(self, vector_index, bm25_index, rrf_k: int = 60, candidate_depth: int = 50):
        self.vector_index = vector_index
        self.bm25_index = bm25_index
        self.rrf_k = rrf_k
        self.candidate_depth = candidate_depth

    def search(self, query: str, top_k: int = 5, contract_ids: list[str] | None = None) -> list[dict]:
        candidates: dict[str, dict] = {}
        for results in (
            self.vector_index.search(query, top_k=self.candidate_depth, contract_ids=contract_ids),
            self.bm25_index.search(query, top_k=self.candidate_depth, contract_ids=contract_ids),
        ):
            for rank, item in enumerate(results, 1):
                clause_id = item["clause_id"]
                entry = candidates.setdefault(clause_id, {"item": item, "score": 0.0})
                entry["score"] += 1.0 / (self.rrf_k + rank)

        ranked = sorted(
            candidates.values(),
            key=lambda entry: (-entry["score"], entry["item"]["clause_id"]),
        )
        return [
            {**entry["item"], "score": round(entry["score"], 6)}
            for entry in ranked[:top_k]
        ]
