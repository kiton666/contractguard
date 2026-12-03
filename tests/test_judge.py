"""规则 judge：事实抽取、忠实度与拒答方向打分。"""

from __future__ import annotations

from judge import (
    RuleJudge,
    check_faithfulness,
    extract_facts,
    split_answer_sentences,
)


def test_extract_facts_covers_dates_amounts_and_ratios():
    facts = extract_facts("租期 12 个月，自 2026-01-01 起，违约金为万分之五。")
    assert {"12", "2026-01-01", "万分之五"} <= facts


def test_split_answer_sentences_strips_contract_prefix():
    answer = (
        "lease_001_c05：甲方应在 10 个工作日内完成验收。\n"
        "lease_002_c05：甲方应在 20 个工作日内完成验收。"
    )
    assert split_answer_sentences(answer) == [
        "甲方应在 10 个工作日内完成验收",
        "甲方应在 20 个工作日内完成验收",
    ]


def test_check_faithfulness_detects_unsupported_sentence():
    answer = "甲方应在 10 个工作日内完成验收。乙方承担全部运费。"
    result = check_faithfulness(
        answer,
        ["lease_001_c05"],
        {"lease_001_c05": "甲方应在 10 个工作日内完成验收。"},
    )
    assert result["sentences"] == 2
    assert result["supported"] == 1
    assert result["unsupported"] == ["乙方承担全部运费"]
    assert result["supported_rate"] == 0.5


def test_rule_judge_scores_correct_answerable_item():
    answer = "租赁期限为 12 个月，自 2026-01-01 起至 2027-01-01 止。"
    item = {
        "answer": answer,
        "citations": ["lease_001_c02"],
        "gold": ["lease_001_c02"],
        "answerable": True,
        "refused": False,
        "reference_answer": "12 个月",
    }
    result = RuleJudge().judge(item, {"lease_001_c02": answer})
    assert result["overall"] == 8
    assert result["correctness"] == 2
    assert result["faithfulness"] == 2
    assert result["citation_support"] == 2
    assert result["refusal"] == 2


def test_rule_judge_requires_refusal_for_unanswerable():
    refused = RuleJudge().judge(
        {
            "answer": "合同未约定该事项。",
            "citations": [],
            "gold": [],
            "answerable": False,
            "refused": True,
            "reference_answer": "合同未约定该事项。",
        },
        {},
    )
    assert refused["overall"] == 8

    answered = RuleJudge().judge(
        {
            "answer": "免赔额为 10,000 元。",
            "citations": ["lease_001_c07"],
            "gold": [],
            "answerable": False,
            "refused": False,
            "reference_answer": "合同未约定该事项。",
        },
        {"lease_001_c07": "乙方应投保设备保险。"},
    )
    assert answered["refusal"] == 0
    assert answered["correctness"] == 0
    assert answered["citation_support"] == 0
