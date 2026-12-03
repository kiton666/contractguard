"""构建 BGE 真实 embedding 索引。"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from indexing import clause_search_text  # noqa: E402
from real_embeddings import QUERY_PREFIX, BGEEmbedder  # noqa: E402

DATA = ROOT / "data"


def main():
    started = time.perf_counter()
    clauses = json.loads((DATA / "parsed_clauses.json").read_text(encoding="utf-8"))
    embedder = BGEEmbedder()
    load_seconds = time.perf_counter() - started

    encode_started = time.perf_counter()
    vectors = embedder.embed_documents(
        [clause_search_text(clause) for clause in clauses]
    )
    encode_seconds = time.perf_counter() - encode_started

    items = [
        {
            "clause_id": clause["clause_id"],
            "contract_id": clause["contract_id"],
            "heading": clause["heading"],
            "text": clause["text"],
            "vector": [round(value, 6) for value in vector],
        }
        for clause, vector in zip(clauses, vectors)
    ]
    output = {
        "config": {
            "model": embedder.model_name,
            "dim": embedder.dim,
            "query_prefix": QUERY_PREFIX,
            "clauses": len(items),
            "load_seconds": round(load_seconds, 1),
            "encode_seconds": round(encode_seconds, 1),
        },
        "items": items,
    }
    path = DATA / "index_bge.json"
    path.write_text(json.dumps(output, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({
        "model": embedder.model_name,
        "dim": embedder.dim,
        "clauses": len(items),
        "load_seconds": round(load_seconds, 1),
        "encode_seconds": round(encode_seconds, 1),
        "index_mb": round(path.stat().st_size / 1024 / 1024, 2),
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
