"""基于解析后的条款构建纯向量索引。"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from embeddings import HashEmbedder  # noqa: E402
from indexing import clause_search_text  # noqa: E402

DATA = ROOT / "data"
DIM = 1024


def main():
    clauses = json.loads((DATA / "parsed_clauses.json").read_text(encoding="utf-8"))
    embedder = HashEmbedder(dim=DIM)
    items = []
    for clause in clauses:
        item = dict(clause)
        search_text = clause_search_text(clause)
        item["vector"] = [round(value, 6) for value in embedder.embed(search_text)]
        items.append(item)

    index = {
        "config": {
            "embedder": "hash-char-bigram-ascii",
            "dim": DIM,
            "normalized": "l2",
            "similarity": "cosine",
            "text_fields": "contract_no+title+parties+heading+text",
            "clauses": len(items),
        },
        "items": items,
    }
    path = DATA / "index_hash.json"
    path.write_text(json.dumps(index, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({
        "index": str(path.relative_to(ROOT)),
        "clauses": len(items),
        "dim": DIM,
        "size_kb": round(path.stat().st_size / 1024, 1),
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
