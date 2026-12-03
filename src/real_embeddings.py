"""BGE 真实 embedding 索引（可选依赖 sentence-transformers）。

和 hash embedding 保持同一套 `search` 接口，方便直接替换进 HybridIndex。
查询侧加 BGE 中文检索指令，文档侧不加。
"""

from __future__ import annotations

import os

QUERY_PREFIX = "为这个句子生成表示以用于检索相关文章："


class BGEEmbedder:
    def __init__(self, model_name: str | None = None, device: str | None = None):
        try:
            from sentence_transformers import SentenceTransformer
        except ImportError as exc:
            raise RuntimeError(
                "BGE embedding 需要 sentence-transformers："
                "pip install sentence-transformers"
            ) from exc
        self.model_name = model_name or os.environ.get(
            "BGE_MODEL", "BAAI/bge-small-zh-v1.5"
        )
        self.model = SentenceTransformer(self.model_name, device=device)
        get_dimension = getattr(self.model, "get_embedding_dimension", None)
        self.dim = (
            get_dimension()
            if get_dimension
            else self.model.get_sentence_embedding_dimension()
        )

    def embed_documents(self, texts: list[str], batch_size: int = 32) -> list[list[float]]:
        vectors = self.model.encode(
            list(texts),
            batch_size=batch_size,
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        return vectors.tolist()

    def embed_query(self, text: str) -> list[float]:
        vector = self.model.encode(
            QUERY_PREFIX + (text or ""),
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        return vector.tolist()


class BGEVectorIndex:
    def __init__(self, index_data: dict, embedder: BGEEmbedder | None = None):
        self.config = index_data["config"]
        self.items = index_data["items"]
        self.embedder = embedder or BGEEmbedder(self.config["model"])

    def search(
        self, query: str, top_k: int = 5, contract_ids: list[str] | None = None
    ) -> list[dict]:
        query_vector = self.embedder.embed_query(query)
        allowed = set(contract_ids) if contract_ids else None
        scored = []
        for item in self.items:
            if allowed is not None and item["contract_id"] not in allowed:
                continue
            score = sum(
                left * right for left, right in zip(query_vector, item["vector"])
            )
            scored.append((score, item["clause_id"], item))
        scored.sort(key=lambda row: (-row[0], row[1]))
        return [
            {
                "clause_id": clause_id,
                "contract_id": item["contract_id"],
                "heading": item["heading"],
                "text": item["text"],
                "score": round(score, 6),
            }
            for score, clause_id, item in scored[:top_k]
        ]
