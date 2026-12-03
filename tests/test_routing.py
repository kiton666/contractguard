"""合同范围解析、题型判断与答案槽位。"""

from __future__ import annotations

from answer import detect_question_type, detect_slots, slot_present
from routing import extract_contract_ids, resolve_contracts


def test_extract_contract_ids_keeps_order_and_dedupes():
    text = "对比 service_007 和 service_008，再参考 service_007 的约定"
    assert extract_contract_ids(text) == ["service_007", "service_008"]


def test_resolve_contracts_explicit_context_missing():
    assert resolve_contracts("对比 lease_001 和 lease_002") == (
        ["lease_001", "lease_002"],
        "explicit",
    )
    assert resolve_contracts("租金是多少？", ["lease_003"]) == (["lease_003"], "context")
    assert resolve_contracts("租金是多少？") == ([], "missing")


def test_detect_question_type():
    assert detect_question_type("对比 lease_004 和 lease_005 在维修责任上的差异") == "comparison"
    # 改写题可能不写“对比”，但同时点名两个合同编号。
    assert detect_question_type("lease_001 和 lease_002 的验收期限差多少？") == "comparison"
    assert detect_question_type("如果乙方逾期交货，违约责任是什么？合同解除如何约定？") == "multi_hop"
    assert detect_question_type("租赁期限从什么时候到什么时候？") == "factoid"


def test_detect_slots_uses_primary_intent():
    # 问的是时间，不应同时要求金额。
    assert detect_slots("租金应在每月几日前支付？") == ["duration"]
    # P1 修复：「百分之」必须命中比例槽，而不是金额槽。
    assert detect_slots("先付总价的百分之几？") == ["ratio"]
    assert detect_slots("设备保险的免赔额是多少？") == ["amount"]
    assert detect_slots("租赁期限从什么时候到什么时候？") == ["duration"]
    assert detect_slots("合同是谁签的？") == []


def test_slot_present_rejects_wrong_value_type():
    assert slot_present("amount", "每月租金为人民币 48,000.00 元")
    assert not slot_present("amount", "甲方应在收货后 7 个工作日内完成验收")
    assert slot_present("duration", "合同生效后 60 日内交付")
    assert slot_present("ratio", "按合同总价的 5% 支付")
    assert not slot_present("ratio", "按合同总价支付")
