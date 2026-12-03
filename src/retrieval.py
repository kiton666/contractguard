"""纯向量检索索引与评测指标。"""

from __future__ import annotations

from embeddings import HashEmbedder


class VectorIndex:
    def __init__(self, index_data: dict):
        self.config = index_data["config"]
        self.items = index_data["items"]
        self.embedder = HashEmbedder(self.config["dim"])

    def search(self, query: str, top_k: int = 5, contract_ids: list[str] | None = None) -> list[dict]:
        query_vector = self.embedder.embed(query)
        allowed = set(contract_ids) if contract_ids else None
        scored = []
        for item in self.items:
            if allowed is not None and item["contract_id"] not in allowed:
                continue
            vector = item["vector"]
            score = sum(left * right for left, right in zip(query_vector, vector))
            scored.append((score, item["clause_id"], item))
        scored.sort(key=lambda row: (-row[0], row[1]))
        results = []
        for score, clause_id, item in scored[:top_k]:
            results.append({
                "clause_id": clause_id,
                "contract_id": item["contract_id"],
                "heading": item["heading"],
                "text": item["text"],
                "score": round(score, 6),
            })
        return results


def score_retrieval(retrieved: list[dict], gold_clause_ids: list[str]) -> dict:
    retrieved_ids = [item["clause_id"] for item in retrieved]
    gold = set(gold_clause_ids)
    hits = [clause_id for clause_id in retrieved_ids if clause_id in gold]
    first_rank = next(
        (index + 1 for index, clause_id in enumerate(retrieved_ids) if clause_id in gold),
        None,
    )
    return {
        "top_k": retrieved_ids,
        "gold_hits": sorted(set(hits)),
        "recall_any": bool(hits),
        "recall_all": gold.issubset(set(retrieved_ids)),
        "gold_coverage": len(set(hits)) / len(gold) if gold else 0.0,
        "first_relevant_rank": first_rank,
        "mrr": 1.0 / first_rank if first_rank else 0.0,
    }


def aggregate(results: list[dict]) -> dict:
    total = len(results)
    if total == 0:
        return {
            "questions": 0,
            "recall_at_5_any": 0.0,
            "recall_at_5_all": 0.0,
            "mrr": 0.0,
            "gold_coverage_at_5": 0.0,
        }
    return {
        "questions": total,
        "recall_at_5_any": round(sum(item["recall_any"] for item in results) / total, 4),
        "recall_at_5_all": round(sum(item["recall_all"] for item in results) / total, 4),
        "mrr": round(sum(item["mrr"] for item in results) / total, 4),
        "gold_coverage_at_5": round(sum(item["gold_coverage"] for item in results) / total, 4),
    }
