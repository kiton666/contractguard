"""Cross-Encoder reranker（可选依赖 sentence-transformers）。

默认模型：BAAI/bge-reranker-base。
如果没安装 sentence-transformers，会给出明确错误；不影响零依赖 baseline。
"""

from __future__ import annotations

import os


class CrossEncoderReranker:
    def __init__(self, model_name: str | None = None, max_length: int = 512):
        try:
            from sentence_transformers import CrossEncoder
        except ImportError as exc:
            raise RuntimeError(
                "Cross-Encoder rerank 需要 sentence-transformers："
                "pip install sentence-transformers"
            ) from exc
        self.model_name = model_name or os.environ.get(
            "CE_RERANK_MODEL", "BAAI/bge-reranker-base"
        )
        self.model = CrossEncoder(self.model_name, max_length=max_length)

    def score(self, query: str, candidates: list[dict]) -> list[dict]:
        if not candidates:
            return []
        pairs = [
            (query, f"{candidate['heading']} {candidate['text']}")
            for candidate in candidates
        ]
        scores = self.model.predict(pairs, show_progress_bar=False)
        ranked = sorted(
            zip(scores, candidates),
            key=lambda row: (-float(row[0]), row[1]["clause_id"]),
        )
        return [
            {**candidate, "ce_score": round(float(score), 6)}
            for score, candidate in ranked
        ]

    def rerank(self, query: str, candidates: list[dict], top_k: int = 5) -> list[dict]:
        return self.score(query, candidates)[:top_k]
