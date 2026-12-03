"""规则式多跳拆分。"""

from __future__ import annotations

from query_decomposition import decompose_query, is_multi_hop_like


def test_multi_hop_question_is_decomposed():
    question = "如果乙方逾期交货，违约责任是什么？合同解除条款如何约定？"
    aspects = decompose_query(question)
    labels = {item["aspect"] for item in aspects}
    assert len(aspects) >= 2
    assert {"breach", "termination"} <= labels
    for item in aspects:
        assert item["heading"]
        assert question in item["query"]


def test_factoid_question_is_not_decomposed():
    assert decompose_query("租赁期限从什么时候到什么时候？") == []


def test_single_aspect_is_not_decomposed():
    assert is_multi_hop_like("如果租金怎么算？")
    assert decompose_query("如果租金怎么算？") == []


def test_multi_hop_like_requires_two_marks_or_condition():
    assert is_multi_hop_like("自动续约怎么约定？租金怎么调整？")
    assert not is_multi_hop_like("自动续约怎么约定？")
