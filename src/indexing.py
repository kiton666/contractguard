"""条款索引文本的统一构造，避免向量索引和 BM25 使用不同字段。"""

from __future__ import annotations


def clause_search_text(clause: dict) -> str:
    return (
        f"{clause['contract_no']} {clause['contract_title']} "
        f"{clause['party_a']} {clause['party_b']} "
        f"{clause['heading']} {clause['text']}"
    )
