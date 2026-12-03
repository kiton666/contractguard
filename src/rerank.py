"""轻量启发式 reranker。

没有 cross-encoder 时，用“检索分数 + 查询词覆盖率 + 标题命中”做二次排序。
它不读取 gold clause，只使用查询和候选条款本身。
"""

from __future__ import annotations

from embeddings import HashEmbedder
from query_expansion import expand_query


class HeuristicReranker:
    def __init__(
        self,
        dim: int = 256,
        base_weight: float = 0.6,
        overlap_weight: float = 0.3,
        heading_weight: float = 0.1,
    ):
        self.embedder = HashEmbedder(dim=dim)
        self.base_weight = base_weight
        self.overlap_weight = overlap_weight
        self.heading_weight = heading_weight

    def _features(self, query: str, candidate: dict) -> tuple[float, float]:
        query_tokens = set(self.embedder.tokenize(expand_query(query)))
        document_tokens = set(
            self.embedder.tokenize(f"{candidate['heading']} {candidate['text']}")
        )
        heading_tokens = set(self.embedder.tokenize(candidate["heading"]))
        overlap = (
            len(query_tokens & document_tokens) / len(query_tokens)
            if query_tokens else 0.0
        )
        heading = (
            len(query_tokens & heading_tokens) / len(query_tokens)
            if query_tokens else 0.0
        )
        return overlap, heading

    def rerank(self, query: str, candidates: list[dict], top_k: int = 5) -> list[dict]:
        if not candidates:
            return []
        scores = [candidate["score"] for candidate in candidates]
        low, high = min(scores), max(scores)
        ranked = []
        for candidate in candidates:
            base = (candidate["score"] - low) / (high - low) if high > low else 0.0
            overlap, heading = self._features(query, candidate)
            final = (
                self.base_weight * base
                + self.overlap_weight * overlap
                + self.heading_weight * heading
            )
            ranked.append((final, candidate))
        ranked.sort(key=lambda row: (-row[0], row[1]["clause_id"]))
        return [
            {**candidate, "rerank_score": round(score, 6)}
            for score, candidate in ranked[:top_k]
        ]
