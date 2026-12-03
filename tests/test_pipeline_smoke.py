"""真实索引冒烟：hash + BM25 混合检索在 scoped 下命中 Q001 的 gold 条款。"""

from __future__ import annotations

import json
from pathlib import Path

from bm25 import BM25Index
from hybrid import HybridIndex
from query_expansion import expand_query
from retrieval import VectorIndex

DATA = Path(__file__).resolve().parents[1] / "data"


def load(name: str):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def test_hash_plus_bm25_finds_q001_gold():
    hybrid = HybridIndex(
        VectorIndex(load("index_hash.json")),
        BM25Index(load("index_bm25.json")),
    )
    results = hybrid.search(
        expand_query("租赁期限从什么时候到什么时候？"),
        top_k=5,
        contract_ids=["lease_001"],
    )
    assert results
    assert all(item["contract_id"] == "lease_001" for item in results)
    assert "lease_001_c02" in [item["clause_id"] for item in results]


def test_scoped_search_does_not_leak_other_contracts():
    index = VectorIndex(load("index_hash.json"))
    results = index.search("保密期限", top_k=5, contract_ids=["service_007"])
    assert results
    assert {item["contract_id"] for item in results} == {"service_007"}
