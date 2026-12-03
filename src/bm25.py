"""零依赖 BM25 索引，与向量索引使用同一套条款文本。"""

from __future__ import annotations

import math

from embeddings import HashEmbedder


class BM25Index:
    def __init__(self, index_data: dict):
        config = index_data["config"]
        self.config = config
        self.documents = index_data["documents"]
        self.doc_len = index_data["doc_len"]
        self.postings = index_data["postings"]
        self.avgdl = config["avgdl"]
        self.k1 = config["k1"]
        self.b = config["b"]
        self.total_docs = len(self.documents)
        self.embedder = HashEmbedder(dim=config.get("dim", 256))
        self._idf_cache: dict[str, float] = {}

    def _idf(self, token: str) -> float:
        if token not in self._idf_cache:
            df = len(self.postings.get(token, []))
            self._idf_cache[token] = math.log(
                1 + (self.total_docs - df + 0.5) / (df + 0.5)
            )
        return self._idf_cache[token]

    def idf(self, token: str) -> float:
        """查询词权重：越罕见的词 IDF 越高，供证据覆盖打分复用。"""
        return self._idf(token)

    def search(self, query: str, top_k: int = 5, contract_ids: list[str] | None = None) -> list[dict]:
        allowed = set(contract_ids) if contract_ids else None
        scores: dict[int, float] = {}
        for token in set(self.embedder.tokenize(query)):
            posting = self.postings.get(token)
            if not posting:
                continue
            idf = self._idf(token)
            for doc_index, term_freq in posting:
                document = self.documents[doc_index]
                if allowed is not None and document["contract_id"] not in allowed:
                    continue
                doc_len = self.doc_len[doc_index]
                denominator = term_freq + self.k1 * (
                    1 - self.b + self.b * doc_len / self.avgdl
                )
                score = idf * term_freq * (self.k1 + 1) / denominator
                scores[doc_index] = scores.get(doc_index, 0.0) + score

        ranked = sorted(
            scores.items(),
            key=lambda item: (-item[1], self.documents[item[0]]["clause_id"]),
        )
        results = []
        for doc_index, score in ranked[:top_k]:
            document = self.documents[doc_index]
            results.append({
                "clause_id": document["clause_id"],
                "contract_id": document["contract_id"],
                "heading": document["heading"],
                "text": document["text"],
                "score": round(score, 6),
            })
        return results
