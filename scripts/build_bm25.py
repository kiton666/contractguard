"""构建 BM25 索引。"""

from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from embeddings import HashEmbedder  # noqa: E402
from indexing import clause_search_text  # noqa: E402

DATA = ROOT / "data"
K1 = 1.5
B = 0.75


def main():
    clauses = json.loads((DATA / "parsed_clauses.json").read_text(encoding="utf-8"))
    embedder = HashEmbedder(dim=256)
    documents = []
    doc_len = []
    postings: dict[str, list[list[int]]] = defaultdict(list)

    for index, clause in enumerate(clauses):
        tokens = embedder.tokenize(clause_search_text(clause))
        counts = Counter(tokens)
        doc_len.append(len(tokens))
        for token, term_freq in counts.items():
            postings[token].append([index, term_freq])
        documents.append({
            "clause_id": clause["clause_id"],
            "contract_id": clause["contract_id"],
            "contract_type": clause["contract_type"],
            "heading": clause["heading"],
            "text": clause["text"],
        })

    avgdl = sum(doc_len) / len(doc_len) if doc_len else 0.0
    index = {
        "config": {
            "k1": K1,
            "b": B,
            "avgdl": round(avgdl, 6),
            "docs": len(documents),
            "text_fields": "contract_no+title+parties+heading+text",
        },
        "documents": documents,
        "doc_len": doc_len,
        "postings": dict(postings),
    }
    path = DATA / "index_bm25.json"
    path.write_text(json.dumps(index, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({
        "index": str(path.relative_to(ROOT)),
        "documents": len(documents),
        "terms": len(postings),
        "avgdl": index["config"]["avgdl"],
        "size_kb": round(path.stat().st_size / 1024, 1),
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
