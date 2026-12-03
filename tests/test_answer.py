"""抽取式回答：对比题双侧引用、多跳按方面抽句、拒答门控。"""

from __future__ import annotations

from answer import (
    ExtractiveAnswerer,
    detect_slots,
    explicit_none,
    is_party_block,
    slot_present,
    special_terms_none,
    split_sentences,
)


def clause(clause_id: str, contract_id: str, heading: str, text: str) -> dict:
    return {
        "clause_id": clause_id,
        "contract_id": contract_id,
        "heading": heading,
        "text": text,
        "score": 0.5,
    }


def test_comparison_answer_cites_both_contracts():
    retrieved = [
        clause(
            "lease_001_c05",
            "lease_001",
            "验收",
            "甲方应在收到货物后 10 个工作日内完成验收。",
        ),
        # 邻接条款正文也提到“验收”，标题却是质保，不应被选中。
        clause(
            "lease_001_c06",
            "lease_001",
            "质保",
            "验收合格之日起 36 个月内提供质保。",
        ),
        clause(
            "lease_002_c05",
            "lease_002",
            "验收",
            "甲方应在收到货物后 20 个工作日内完成验收。",
        ),
    ]
    question = {
        "question": "对比 lease_001 和 lease_002 在「验收期限」上的差异",
        "contract_ids": ["lease_001", "lease_002"],
    }
    result = ExtractiveAnswerer().answer(
        question,
        retrieved,
        {"lease_001_c05": 0.9, "lease_001_c06": 0.8, "lease_002_c05": 0.85},
    )

    assert result["refused"] is False
    assert result["citations"] == ["lease_001_c05", "lease_002_c05"]
    assert "lease_001" in result["answer"]
    assert "lease_002" in result["answer"]


def test_comparison_without_ce_falls_back_to_heading_rank():
    retrieved = [
        clause("lease_001_c05", "lease_001", "验收", "甲方应在 10 个工作日内完成验收。"),
        clause("lease_001_c06", "lease_001", "质保", "验收合格后质保 36 个月。"),
        clause("lease_002_c05", "lease_002", "验收", "甲方应在 20 个工作日内完成验收。"),
    ]
    result = ExtractiveAnswerer().answer(
        {
            "question": "对比 lease_001 和 lease_002 的验收期限",
            "contract_ids": ["lease_001", "lease_002"],
        },
        retrieved,
    )
    assert result["citations"] == ["lease_001_c05", "lease_002_c05"]


def test_multi_hop_picks_evidence_per_aspect():
    retrieved = [
        clause(
            "lease_001_c09",
            "lease_001",
            "自动续约",
            "租赁期限届满前 30 日，双方未提出异议的，本合同自动续约一年。",
        ),
        clause(
            "lease_001_c02",
            "lease_001",
            "租赁期限",
            "租赁期限为 12 个月，自 2026-01-01 起至 2027-01-01 止。",
        ),
        clause(
            "lease_001_c03",
            "lease_001",
            "租金及支付方式",
            "每月租金为人民币 48,000 元，按季度支付。",
        ),
    ]
    question = {
        "question": "如果租赁期限到期，自动续约怎么约定？租金如何调整？",
        "contract_ids": ["lease_001"],
    }
    result = ExtractiveAnswerer().answer(
        question,
        retrieved,
        {item["clause_id"]: 0.9 for item in retrieved},
    )

    assert result["refused"] is False
    assert set(result["citations"]) == {
        "lease_001_c02",
        "lease_001_c03",
        "lease_001_c09",
    }
    assert "自动续约" in result["answer"]
    assert "48,000" in result["answer"]


def test_comparison_quotes_whole_rent_clause():
    # Q031：只答付款日期会漏掉两侧租金金额 48,000 / 25,000。
    retrieved = [
        clause(
            "lease_001_c03",
            "lease_001",
            "租金及支付方式",
            "每月租金为人民币 48,000.00 元（含税）。乙方应于每月 15 日前以银行转账方式支付当月租金。",
        ),
        clause(
            "lease_002_c03",
            "lease_002",
            "租金及支付方式",
            "每月租金为人民币 25,000.00 元（含税）。乙方应于每月 30 日前以银行转账方式支付当月租金。",
        ),
    ]
    result = ExtractiveAnswerer().answer(
        {
            "question": "对比 lease_001 和 lease_002 在「租金及支付方式」上的约定有什么差异？",
            "contract_ids": ["lease_001", "lease_002"],
        },
        retrieved,
        {"lease_001_c03": 0.9, "lease_002_c03": 0.85},
    )
    assert result["citations"] == ["lease_001_c03", "lease_002_c03"]
    assert "48,000" in result["answer"] and "25,000" in result["answer"]
    assert "15 日" in result["answer"] and "30 日" in result["answer"]


def test_comparison_quotes_acceptance_deadline_sentence():
    # Q043：条款第一句才是 10 / 7 个工作日的差异，不能只答第二句的不合格处理。
    retrieved = [
        clause(
            "procurement_003_c05",
            "procurement_003",
            "验收",
            "甲方应在收货后 10 个工作日内完成验收。验收不合格的，甲方有权要求乙方更换、退货或减少价款。",
        ),
        clause(
            "procurement_004_c05",
            "procurement_004",
            "验收",
            "甲方应在收货后 7 个工作日内完成验收。验收不合格的，甲方有权要求乙方更换、退货或减少价款。",
        ),
    ]
    result = ExtractiveAnswerer().answer(
        {
            "question": "对比 procurement_003 和 procurement_004 在「验收期限」上的约定有什么差异？",
            "contract_ids": ["procurement_003", "procurement_004"],
        },
        retrieved,
        {"procurement_003_c05": 0.9, "procurement_004_c05": 0.85},
    )
    assert "10 个工作日" in result["answer"]
    assert "7 个工作日" in result["answer"]


def test_multi_hop_quotes_full_breach_clause_with_cap():
    # Q061 / Q067：违约责任条款里「赔偿上限」和「逾期违约金」是两句，不能只抽一句。
    retrieved = [
        clause(
            "lease_001_c03",
            "lease_001",
            "租金及支付方式",
            "每月租金为人民币 48,000.00 元（含税）。乙方应于每月 15 日前以银行转账方式支付当月租金。",
        ),
        clause(
            "lease_001_c07",
            "lease_001",
            "违约责任",
            "任何一方违约的，应赔偿守约方因此遭受的直接损失；"
            "除故意或重大过失外，累计赔偿总额不超过本合同年度租金总额。"
            "乙方逾期支付租金的，每逾期一日按未付金额的万分之五支付违约金。",
        ),
        clause(
            "lease_001_c08",
            "lease_001",
            "合同解除",
            "任何一方需提前解除本合同的，应提前 30 日书面通知对方；"
            "因一方违约导致合同解除的，违约方应赔偿守约方损失。",
        ),
    ]
    result = ExtractiveAnswerer().answer(
        {
            "question": "如果乙方逾期支付租金，合同约定的违约责任是什么？甲方在什么情况下可以解除合同？",
            "contract_ids": ["lease_001"],
        },
        retrieved,
        {item["clause_id"]: 0.9 for item in retrieved},
    )
    assert result["refused"] is False
    assert "累计赔偿总额" in result["answer"]
    assert "万分之五" in result["answer"]
    assert "提前 30 日" in result["answer"]


def test_multi_hop_includes_third_party_claim_sentence():
    # Q073 / Q079：知识产权条款第二句才是「第三方主张时负责处理并赔偿」。
    retrieved = [
        clause(
            "procurement_003_c07",
            "procurement_003",
            "违约责任",
            "乙方逾期交货的，每逾期一日按未交付货物金额的万分之三支付违约金。"
            "任何一方违约的，应赔偿守约方因此遭受的直接损失；"
            "除故意或重大过失外，累计赔偿总额不超过本合同总价。",
        ),
        clause(
            "procurement_003_c09",
            "procurement_003",
            "知识产权",
            "乙方保证其交付的货物及相关技术资料不侵犯任何第三方的知识产权。"
            "如发生第三方主张，乙方应负责处理并赔偿甲方因此遭受的直接损失。",
        ),
    ]
    result = ExtractiveAnswerer().answer(
        {
            "question": "如果货物侵犯第三方知识产权，乙方需要承担什么责任？",
            "contract_ids": ["procurement_003"],
        },
        retrieved,
        {item["clause_id"]: 0.9 for item in retrieved},
    )
    assert result["refused"] is False
    assert "第三方主张" in result["answer"]
    assert "负责处理并赔偿" in result["answer"]


def test_broad_liability_question_quotes_whole_clause():
    # Q016：问「逾期交货的违约责任」要同时答违约金和累计赔偿上限。
    retrieved = [
        clause(
            "procurement_006_c07",
            "procurement_006",
            "违约责任",
            "乙方逾期交货的，每逾期一日按未交付货物金额的万分之五支付违约金。"
            "任何一方违约的，应赔偿守约方因此遭受的直接损失；"
            "除故意或重大过失外，累计赔偿总额不超过本合同总价。",
        )
    ]
    result = ExtractiveAnswerer().answer(
        {"question": "逾期交货的违约责任是什么？", "contract_ids": ["procurement_006"]},
        retrieved,
        {"procurement_006_c07": 0.9},
    )
    assert "万分之五" in result["answer"]
    assert "累计赔偿总额" in result["answer"]


def test_broad_termination_question_quotes_whole_clause():
    # Q017：解除条款里「连续两次验收不合格」和「提前 30 日通知」是两句。
    retrieved = [
        clause(
            "procurement_007_c08",
            "procurement_007",
            "合同解除",
            "任何一方需提前解除本合同的，应提前 30 日书面通知对方。"
            "乙方交付的货物连续两次验收不合格的，甲方有权解除合同。",
        )
    ]
    result = ExtractiveAnswerer().answer(
        {"question": "甲方在什么情况下可以解除合同？", "contract_ids": ["procurement_007"]},
        retrieved,
        {"procurement_007_c08": 0.9},
    )
    assert "提前 30 日" in result["answer"]
    assert "连续两次验收不合格" in result["answer"]


def test_responsibility_question_quotes_whole_ip_clause():
    # Q018：问「由谁承担责任」时，第二句「负责处理并赔偿」才是答案。
    retrieved = [
        clause(
            "procurement_008_c09",
            "procurement_008",
            "知识产权",
            "乙方保证其交付的货物及相关技术资料不侵犯任何第三方的知识产权。"
            "如发生第三方主张，乙方应负责处理并赔偿甲方因此遭受的直接损失。",
        )
    ]
    result = ExtractiveAnswerer().answer(
        {
            "question": "货物侵犯第三方知识产权时由谁承担责任？",
            "contract_ids": ["procurement_008"],
        },
        retrieved,
        {"procurement_008_c09": 0.9},
    )
    assert "第三方主张" in result["answer"]
    assert "负责处理并赔偿" in result["answer"]


def test_factoid_answer_is_grounded_and_cited():
    retrieved = [
        clause(
            "lease_001_c03",
            "lease_001",
            "租金及支付方式",
            "每月租金为人民币 48,000 元。付款方式为银行转账。",
        )
    ]
    result = ExtractiveAnswerer().answer(
        {"question": "每月租金是多少？", "contract_ids": ["lease_001"]},
        retrieved,
        {"lease_001_c03": 0.9},
    )
    assert result["refused"] is False
    assert result["citations"] == ["lease_001_c03"]
    for sentence in split_sentences(result["answer"]):
        assert sentence in retrieved[0]["text"]


def test_refuses_when_required_slot_is_missing():
    retrieved = [
        clause(
            "lease_001_c07",
            "lease_001",
            "保险",
            "乙方应投保设备保险，保险费用由乙方承担。",
        )
    ]
    result = ExtractiveAnswerer().answer(
        {"question": "设备保险的免赔额是多少？", "contract_ids": ["lease_001"]},
        retrieved,
        {"lease_001_c07": 0.8},
    )
    assert result["refused"] is True
    assert "amount" in result["refusal_reason"]
    assert result["citations"] == []


def test_refuses_when_evidence_below_threshold():
    retrieved = [
        clause(
            "lease_001_c03",
            "lease_001",
            "租金及支付方式",
            "每月租金为人民币 48,000 元。",
        )
    ]
    result = ExtractiveAnswerer(min_evidence=0.25).answer(
        {"question": "每月租金是多少？", "contract_ids": ["lease_001"]},
        retrieved,
        {"lease_001_c03": 0.1},
    )
    assert result["refused"] is True
    assert "低于阈值" in result["refusal_reason"]


def test_comparison_topic_beats_adjacent_heading_word():
    # Q034：问题里的「责任」同时命中「违约责任」，但 CE 明确指向维修与保养。
    retrieved = [
        clause(
            "lease_004_c06",
            "lease_004",
            "维修与保养",
            "租赁期间设备的全部维修和保养由乙方负责，费用由乙方承担。",
        ),
        clause(
            "lease_004_c07",
            "lease_004",
            "违约责任",
            "任何一方违约的，应赔偿守约方因此遭受的损失。",
        ),
        clause(
            "lease_005_c06",
            "lease_005",
            "维修与保养",
            "日常保养由乙方负责，重大故障由甲方负责维修并承担费用。",
        ),
    ]
    result = ExtractiveAnswerer().answer(
        {
            "question": "对比 lease_004 和 lease_005 在「维修责任」上的约定有什么差异？",
            "contract_ids": ["lease_004", "lease_005"],
        },
        retrieved,
        {"lease_004_c06": 0.4147, "lease_004_c07": 0.0668, "lease_005_c06": 0.5517},
    )
    assert result["citations"] == ["lease_004_c06", "lease_005_c06"]
    assert "维修" in result["answer"]


def test_amount_slot_accepts_real_contract_wording():
    # 真实政府采购合同常写「合同金额小写：2,133,150.00 大写：…」，数字后没有「元」。
    retrieved = [
        clause(
            "pdf_demo_c02",
            "pdf_demo",
            "合同金额",
            "（1）合同金额小写：2,133,150.00 大写：贰佰壹拾叁万叁仟壹佰伍拾元整。",
        )
    ]
    result = ExtractiveAnswerer().answer(
        {"question": "合同金额是多少？", "contract_ids": ["pdf_demo"]},
        retrieved,
        {"pdf_demo_c02": 0.9},
    )
    assert result["refused"] is False
    assert result["citations"] == ["pdf_demo_c02"]


def test_slot_aware_selection_prefers_clause_with_actual_value():
    # 真实合同里「合同标的及金额」是泛条款，「合同金额」才含数值；CE 可能排反。
    retrieved = [
        clause(
            "pdf_demo_c09",
            "pdf_demo",
            "合同标的及金额",
            "合同标的及金额应与中标结果一致，乙方履行合同的所有费用均包含在合同价款中。",
        ),
        clause(
            "pdf_demo_c02",
            "pdf_demo",
            "合同金额",
            "（1）合同金额小写：2,689,000 大写：贰佰陆拾捌万玖仟元整。",
        ),
    ]
    result = ExtractiveAnswerer().answer(
        {"question": "合同金额是多少？", "contract_ids": ["pdf_demo"]},
        retrieved,
        {"pdf_demo_c09": 0.9, "pdf_demo_c02": 0.6},
    )
    assert result["refused"] is False
    assert result["citations"] == ["pdf_demo_c02"]


def test_refuses_purchase_price_when_only_deposit_amount_exists():
    # Q096：问租赁期满后的购买价格，条款只有押金金额。
    retrieved = [
        clause(
            "lease_006_c04",
            "lease_006",
            "押金与退还",
            "租赁期满且无违约、无损坏的，甲方应在 15 个工作日内无息退还。"
            "乙方应于本合同签订后 5 个工作日内支付押金人民币 36,000.00 元。",
        )
    ]
    result = ExtractiveAnswerer().answer(
        {
            "question": "合同是否约定了租赁期满后的购买价格？",
            "contract_ids": ["lease_006"],
        },
        retrieved,
        {"lease_006_c04": 0.9},
    )
    assert result["refused"] is True
    assert "购买" in result["refusal_reason"]


def test_refuses_when_attribute_item_is_absent():
    # 同类型值、不同事项：有「个工作日」，但问的是返工期限。
    retrieved = [
        clause(
            "procurement_004_c05",
            "procurement_004",
            "验收",
            "验收不合格的，甲方有权要求乙方更换、退货或减少价款。甲方应在收货后 7 个工作日内完成验收。",
        )
    ]
    result = ExtractiveAnswerer().answer(
        {
            "question": "验收不合格的话，返工要在几天内完成？",
            "contract_ids": ["procurement_004"],
        },
        retrieved,
        {"procurement_004_c05": 0.9},
    )
    assert result["refused"] is True
    assert "返工" in result["refusal_reason"]


def test_refuses_when_growth_rate_is_asked_but_only_amount_given():
    retrieved = [
        clause(
            "service_009_c03",
            "service_009",
            "服务费用",
            "服务费为每月人民币 40,000.00 元（含税）。",
        )
    ]
    result = ExtractiveAnswerer().answer(
        {"question": "服务费每年涨多少？", "contract_ids": ["service_009"]},
        retrieved,
        {"service_009_c03": 0.85},
    )
    assert result["refused"] is True
    assert "ratio" in result["refusal_reason"]


def test_answerable_factoid_without_attribute_item_still_answers():
    # 回归：普通期限问题不因事项门控被误拒。
    retrieved = [
        clause(
            "procurement_004_c05",
            "procurement_004",
            "验收",
            "甲方应在收货后 7 个工作日内完成验收。",
        )
    ]
    result = ExtractiveAnswerer().answer(
        {"question": "验收期限是多少个工作日？", "contract_ids": ["procurement_004"]},
        retrieved,
        {"procurement_004_c05": 0.9},
    )
    assert result["refused"] is False
    assert result["citations"] == ["procurement_004_c05"]


def test_sentence_scorer_is_fused_with_lexical_score():
    answerer = ExtractiveAnswerer(sentence_scorer=lambda query, sentences: [1.0] * len(sentences))
    scores = answerer._score_sentences("租金", {"租金"}, ["租金为人民币 100 元"])
    assert scores == [1.0]


def test_effectiveness_question_does_not_require_date_slot():
    assert detect_slots("合同从什么时候生效？") == []


def test_explicit_none_is_accepted_for_missing_quality_period():
    assert explicit_none("质量保证期是多久？", "货物质量保证期 无") is True


def test_explicit_none_ignores_warranty_quality_phrase():
    text = "待验收合格满一年，无质量问题后原额无息退还履约保证金"
    assert explicit_none("履约保证金金额是多少？", text) is False


def test_special_terms_none_answers_delivery_time():
    # 真实合同把整张「其他专用条款」表填成「无」，交货时间应回答未约定而不是误拒。
    retrieved = [
        clause(
            "pdf_demo_c36_23_1",
            "pdf_demo",
            "其他专用条款",
            "其他专用条款：无",
        )
    ]
    result = ExtractiveAnswerer().answer(
        {"question": "交货时间是什么时候？", "contract_ids": ["pdf_demo"]},
        retrieved,
        {"pdf_demo_c36_23_1": 0.5},
    )
    assert result["refused"] is False
    assert result["citations"] == ["pdf_demo_c36_23_1"]
    assert "无" in result["answer"]


def test_special_terms_none_does_not_override_real_value():
    # 同一条专用条款里真的写了交货时间时，仍然回答具体值。
    retrieved = [
        clause(
            "pdf_demo_c36_23_1",
            "pdf_demo",
            "其他专用条款",
            "其他专用条款：交货时间：合同签订后 90 个工作日内交货。",
        ),
        clause(
            "pdf_demo_c36_99",
            "pdf_demo",
            "其他专用条款",
            "其他专用条款：无",
        ),
    ]
    result = ExtractiveAnswerer().answer(
        {"question": "交货时间是什么时候？", "contract_ids": ["pdf_demo"]},
        retrieved,
        {"pdf_demo_c36_23_1": 0.9, "pdf_demo_c36_99": 0.1},
    )
    assert result["refused"] is False
    assert result["citations"] == ["pdf_demo_c36_23_1"]
    assert "90" in result["answer"]


def test_special_terms_none_does_not_release_unrelated_question():
    # 「其他专用条款：无」只对专用条款表跟踪的字段生效，不能放宽其他无答案题。
    retrieved = [
        clause(
            "pdf_demo_c36_23_1",
            "pdf_demo",
            "其他专用条款",
            "其他专用条款：无",
        )
    ]
    result = ExtractiveAnswerer().answer(
        {"question": "合同是否约定了房屋租赁押金？", "contract_ids": ["pdf_demo"]},
        retrieved,
        {"pdf_demo_c36_23_1": 0.9},
    )
    assert result["refused"] is True
    assert "押金" in result["refusal_reason"]


def test_special_terms_none_requires_tracked_field():
    assert special_terms_none(
        "交货时间是什么时候？", "其他专用条款 其他专用条款：无"
    ) is True
    assert special_terms_none(
        "房屋租金是多少？", "其他专用条款 其他专用条款：无"
    ) is False


def test_effectiveness_question_prefers_effectiveness_clause():
    # 问「什么时候生效」时，不能被 CE 更高但写「终止 / 通知送达生效」的条款带偏。
    retrieved = [
        clause("pdf_demo_c28", "pdf_demo", "合同的终止", "合同因有效期限届满而终止。"),
        clause("pdf_demo_c35", "pdf_demo", "通知", "通知自送达之日起生效。"),
        clause("pdf_demo_c06", "pdf_demo", "合同生效", "本合同自甲乙双方盖章生效。"),
    ]
    result = ExtractiveAnswerer().answer(
        {"question": "合同从什么时候生效？", "contract_ids": ["pdf_demo"]},
        retrieved,
        {"pdf_demo_c28": 0.63, "pdf_demo_c35": 0.60, "pdf_demo_c06": 0.57},
    )
    assert result["citations"] == ["pdf_demo_c06"]
    assert "盖章生效" in result["answer"]


def test_party_question_prefers_signature_clause():
    # 「甲方是指……」是定义条款，不是具体当事人；应选带单位名称的签署条款。
    retrieved = [
        clause(
            "pdf_demo_c08",
            "pdf_demo",
            "合同当事人",
            "甲方是指采购人，乙方是指供应商。",
        ),
        clause(
            "pdf_demo_c07",
            "pdf_demo",
            "合同份数",
            "甲方（采购人）单位名称：某某中心。乙方（供应商）单位名称：某某公司。",
        ),
    ]
    result = ExtractiveAnswerer().answer(
        {"question": "合同的甲方和乙方分别是谁？", "contract_ids": ["pdf_demo"]},
        retrieved,
        {"pdf_demo_c08": 0.92, "pdf_demo_c07": 0.80},
    )
    assert result["citations"] == ["pdf_demo_c07"]
    assert "某某中心" in result["answer"]


def test_party_question_without_ce_uses_structural_confidence():
    # 真实签署块很长，词法覆盖率会被稀释；结构命中时不应因低分误拒。
    retrieved = [
        clause(
            "pdf_demo_c07",
            "pdf_demo",
            "合同份数",
            "本合同一式 6 份，甲方执 1 份，乙方执 1 份，均具有同等法律效力。"
            "合同订立时间：2025年07月25日。甲方（采购人）单位名称：某某中心。"
            "乙方（供应商）单位名称：某某公司。法定代表人：某某。",
        )
    ]
    result = ExtractiveAnswerer().answer(
        {"question": "合同的甲方和乙方分别是谁？", "contract_ids": ["pdf_demo"]},
        retrieved,
    )
    assert result["refused"] is False
    assert result["citations"] == ["pdf_demo_c07"]
    assert result["confidence"] == 1.0


def test_installment_question_prefers_payment_schedule_clause():
    # 「分几期」要选写了期数 / 分期安排的条款，CE 低也不应被阈值误拒。
    retrieved = [
        clause(
            "pdf_demo_c20",
            "pdf_demo",
            "合同价款支付",
            "甲方应自收到发票后 10 个工作日内付款。",
        ),
        clause(
            "pdf_demo_c02",
            "pdf_demo",
            "合同金额",
            "付款期数：三期。第 1 期支付 50%。",
        ),
    ]
    result = ExtractiveAnswerer().answer(
        {"question": "合同约定分几期付款？", "contract_ids": ["pdf_demo"]},
        retrieved,
        {"pdf_demo_c20": 0.56, "pdf_demo_c02": 0.20},
    )
    assert result["refused"] is False
    assert result["citations"] == ["pdf_demo_c02"]
    assert "三期" in result["answer"]


def test_refuses_existence_question_when_item_is_absent():
    # 真实误差：问体检，条款只写了服务人员与社保，语义相近但不是同一事项。
    retrieved = [
        clause(
            "pdf_demo_c05_2_1",
            "pdf_demo",
            "人员管理",
            "乙方全面负责派往甲方现场服务人员的用工管理、劳务纠纷处理与社保办理。",
        )
    ]
    result = ExtractiveAnswerer().answer(
        {"question": "合同是否约定了服务人员的体检要求？", "contract_ids": ["pdf_demo"]},
        retrieved,
        {"pdf_demo_c05_2_1": 0.9},
    )
    assert result["refused"] is True
    assert "体检" in result["refusal_reason"]


def test_existence_question_answers_when_item_is_present():
    retrieved = [
        clause(
            "pdf_demo_c05_2_7",
            "pdf_demo",
            "养护要求",
            "苗木成活率应达到 95% 以上，未达标的由乙方补植。",
        )
    ]
    result = ExtractiveAnswerer().answer(
        {"question": "合同是否约定了苗木成活率的要求？", "contract_ids": ["pdf_demo"]},
        retrieved,
        {"pdf_demo_c05_2_7": 0.88},
    )
    assert result["refused"] is False
    assert result["citations"] == ["pdf_demo_c05_2_7"]
    assert "95%" in result["answer"]


def test_existence_question_falls_back_to_lower_ranked_clause():
    # Top-1 只谈到苗木吊卸，真正的成活率条款排在后面，应改引后者而不是拒答。
    retrieved = [
        clause(
            "pdf_demo_c05_2_7",
            "pdf_demo",
            "人员管理",
            "乙方负责苗木的吊卸、运输、垃圾清运与绿地浇水。",
        ),
        clause(
            "pdf_demo_c05_3",
            "pdf_demo",
            "养护要求",
            "苗木成活率不得低于 95%，未达标由乙方无偿补植。",
        ),
    ]
    result = ExtractiveAnswerer().answer(
        {"question": "合同是否约定了苗木成活率的要求？", "contract_ids": ["pdf_demo"]},
        retrieved,
        {"pdf_demo_c05_2_7": 0.9, "pdf_demo_c05_3": 0.72},
    )
    assert result["refused"] is False
    assert result["citations"] == ["pdf_demo_c05_3"]


def test_existence_question_requires_tail_noun():
    # 「金额」在条款里，但问的是「押金」这个具体事项。
    retrieved = [
        clause(
            "pdf_demo_c03",
            "pdf_demo",
            "租金及支付",
            "该房屋租金金额按如下标准收取：合同价格为 4215494 元。",
        )
    ]
    result = ExtractiveAnswerer().answer(
        {"question": "合同是否约定了房屋租赁押金的具体金额？", "contract_ids": ["pdf_demo"]},
        retrieved,
        {"pdf_demo_c03": 0.9},
    )
    assert result["refused"] is True
    assert "押金" in result["refusal_reason"]


def test_list_question_is_not_treated_as_amount_slot():
    # 「包含哪些费用」要的是清单，不能因为出现「费用」就要求金额取值。
    retrieved = [
        clause(
            "pdf_demo_c04",
            "pdf_demo",
            "物业管理及其他费用",
            "能源费含公共区域水费、照明电费、现有电梯维保费、空调供冷、供热费。",
        )
    ]
    result = ExtractiveAnswerer().answer(
        {"question": "该房屋涉及的能源费包含哪些费用？", "contract_ids": ["pdf_demo"]},
        retrieved,
        {"pdf_demo_c04": 0.9},
    )
    assert result["refused"] is False
    assert "电梯维保费" in result["answer"]


def test_violation_amount_in_months_of_rent_is_a_value():
    retrieved = [
        clause(
            "pdf_demo_c07",
            "pdf_demo",
            "违约责任",
            "任何一方擅自解除合同的，应向守约方赔偿相当于违约行为发生时 1 个月租金的违约金。",
        )
    ]
    result = ExtractiveAnswerer().answer(
        {"question": "任何一方擅自解除或提前终止合同，应向守约方赔偿多少？", "contract_ids": ["pdf_demo"]},
        retrieved,
        {"pdf_demo_c07": 0.9},
    )
    assert result["refused"] is False
    assert "1 个月租金" in result["answer"]


def test_attribute_missing_falls_back_to_matching_clause():
    # 「逾期付款」条款 CE 更高，但问的是「逾期交付」，应改引含交付的条款。
    retrieved = [
        clause(
            "pdf_demo_c07_9",
            "pdf_demo",
            "违约责任",
            "乙方逾期支付款项的，每逾期一天按万分之五支付违约金，逾期超过 60 天甲方有权解除合同。",
        ),
        clause(
            "pdf_demo_c02",
            "pdf_demo",
            "房屋租赁",
            "若甲方逾期 15 日仍未向乙方交付该房屋的，则乙方有权单方面解除本合同。",
        ),
    ]
    result = ExtractiveAnswerer().answer(
        {"question": "甲方逾期多少日未交付房屋，乙方有权单方面解除合同？", "contract_ids": ["pdf_demo"]},
        retrieved,
        {"pdf_demo_c07_9": 0.82, "pdf_demo_c02": 0.61},
    )
    assert result["refused"] is False
    assert result["citations"] == ["pdf_demo_c02"]


def test_quantity_slot_accepts_form_label_and_comma_number():
    # 表单里写成「数量（台/套/个/架/组等）：1,000」，没有「1000 台」这种说法。
    retrieved = [
        clause(
            "pdf_demo_c01_p3",
            "pdf_demo",
            "",
            "（3）项目内容： 采购标的及数量（台/套/个/架/组等）：1,000 品牌：乐活天章规格型号： A4 70g。",
        )
    ]
    result = ExtractiveAnswerer().answer(
        {"question": "采购的货物品牌、规格型号和数量分别是什么？", "contract_ids": ["pdf_demo"]},
        retrieved,
        {"pdf_demo_c01_p3": 0.9},
    )
    assert result["refused"] is False
    assert "1,000" in result["answer"]


def test_amount_slot_accepts_table_money_and_ratio_wording():
    # 分期付款表里的「154,845.00」没有「元」；违约金常以比例表述。
    assert slot_present("amount", "12 154,845.00 2026-09-30")
    assert slot_present("amount", "乙方须按合同总额的30%支付违约金")
    assert slot_present("amount", "按逾期交付总额每日1‰向甲方支付违约金")


def test_field_row_none_is_an_explicit_value_not_a_refusal():
    # 专用条款表把「迟延交货赔偿费」填成「不涉及」，这是合同的明确约定。
    retrieved = [
        clause(
            "pdf_demo_c07",
            "pdf_demo",
            "违约责任",
            "乙方逾期交货的，甲方有权从货款中扣除误期赔偿费。",
        ),
        clause(
            "pdf_demo_c36_15_2_2",
            "pdf_demo",
            "迟延交货赔偿费",
            "迟延交货赔偿费：不涉及",
        ),
    ]
    result = ExtractiveAnswerer().answer(
        {"question": "迟延交货赔偿费在专用条款中如何约定？", "contract_ids": ["pdf_demo"]},
        retrieved,
        {"pdf_demo_c07": 0.83, "pdf_demo_c36_15_2_2": 0.52},
    )
    assert result["refused"] is False
    assert result["citations"] == ["pdf_demo_c36_15_2_2"]
    assert "不涉及" in result["answer"]


def test_installment_ordinal_picks_the_matching_row():
    rows = "。".join(
        [
            "合同签订之日起14日， 1 154,105.00 2025-10-31 按月结算，支付合同总金额的8.33%",
            "合同签订之日起14日， 12 154,845.00 2026-09-30 按月结算，支付合同总金额的8.37%",
        ]
    )
    retrieved = [clause("pdf_demo_c09", "pdf_demo", "资金支付方式", rows + "。")]
    result = ExtractiveAnswerer().answer(
        {"question": "第12期支付金额是多少？", "contract_ids": ["pdf_demo"]},
        retrieved,
        {"pdf_demo_c09": 0.9},
    )
    assert result["refused"] is False
    assert "154,845.00" in result["answer"]


def test_party_block_excludes_share_and_effectiveness_clause():
    assert is_party_block(
        "甲方（采购人）：某市财政局（盖章） 法定（授权）代表人：张三 "
        "乙方（中标或成交人）：某物业公司（盖章） 法定（授权）代表人：李四"
    )
    # 正文条款同时出现「甲方」「乙方」「公章」，但不是签署块。
    assert not is_party_block(
        "17.2合同生效：合同经双方法定代表人或委托代理人签字并加盖单位公章后生效；"
        "17.4本合同正本一式肆份，甲方、乙方各执贰份。"
    )


def test_party_detail_question_uses_signature_block():
    # 联系人 / 开户行 / 账号只写在签署块里，和问法的字面重合很低，CE 分数也低。
    retrieved = [
        clause(
            "pdf_demo_c07",
            "pdf_demo",
            "甲方的权利与义务",
            "7.1甲方委派张三为联系人，联系方式 83333198，负责与乙方联系。",
        ),
        clause(
            "pdf_demo_c19",
            "pdf_demo",
            "",
            "甲方（采购人）：某市财政局（盖章） 联系人：李四 联系电话：0593-2153588 "
            "乙方（中标或成交人）：某物业公司（盖章） 法定代表人：王五 "
            "开户银行：兴业银行宁德分行 账号：137010100100503197",
        ),
    ]
    result = ExtractiveAnswerer().answer(
        {"question": "乙方的开户银行和银行账号是什么？", "contract_ids": ["pdf_demo"]},
        retrieved,
        {"pdf_demo_c07": 0.4, "pdf_demo_c19": 0.12},
    )
    assert result["refused"] is False
    assert result["citations"] == ["pdf_demo_c19"]
    assert "137010100100503197" in result["answer"]


def test_existence_question_does_not_use_party_block():
    # 「是否约定了分包供应商的名称」问的是有没有这项约定，不是问某方叫什么。
    retrieved = [
        clause(
            "pdf_demo_c08",
            "pdf_demo",
            "",
            "甲方（采购人）：某局（盖章） 乙方（供应商）：某公司（盖章） 单位名称（公章或合同章）",
        ),
        clause(
            "pdf_demo_c17",
            "pdf_demo",
            "合同分包",
            "乙方不得将合同转包给其他供应商。涉及合同分包的，乙方应根据采购文件和投标文件规定进行合同分包。",
        ),
    ]
    result = ExtractiveAnswerer().answer(
        {"question": "合同是否约定了分包供应商的名称？", "contract_ids": ["pdf_demo"]},
        retrieved,
        {"pdf_demo_c08": 0.8, "pdf_demo_c17": 0.5},
    )
    assert "pdf_demo_c08" not in result["citations"]


def test_installment_ordinal_is_field_level_confidence():
    # 「第1期」是期次表的行定位，不能因为 CE 分数低就拒答。
    text = (
        "期次支付金额（元） 计划支付日期 收款人 支付说明 工程竣工验收合格后支付合同总金额的 "
        "1 1,182,400.00 2025-10-30 某建设公司 80.0%。工程结算审核完成后 "
        "2 251,260.00 2025-11-12 某建设公司 拨付至结算审核价的97%，支付合同总金额的17.0%。"
    )
    retrieved = [clause("pdf_demo_c02", "pdf_demo", "合同价款", text)]
    result = ExtractiveAnswerer().answer(
        {"question": "第1期支付的金额和比例分别是多少？", "contract_ids": ["pdf_demo"]},
        retrieved,
        {"pdf_demo_c02": 0.17},
    )
    assert result["refused"] is False
    assert "1,182,400.00" in result["answer"]


def test_explicit_none_does_not_hijack_form_question():
    # 「履约保证金可以用哪些形式提交」问的是形式，不能被同条款里的「无」劫持。
    retrieved = [
        clause(
            "pdf_demo_c03",
            "pdf_demo",
            "合同履行",
            "（3）履约担保：是否收取履约保证金： 是否 （4）分期履行要求： 无 （5）风险处置措施： 无。",
        ),
        clause(
            "pdf_demo_c21",
            "pdf_demo",
            "履约保证金",
            "乙方应当以支票、汇票、本票或者金融机构、担保机构出具的保函等非现金形式提交。",
        ),
    ]
    result = ExtractiveAnswerer().answer(
        {"question": "履约保证金可以用哪些形式提交？", "contract_ids": ["pdf_demo"]},
        retrieved,
        {"pdf_demo_c03": 0.8, "pdf_demo_c21": 0.7},
    )
    assert result["refused"] is False
    assert result["citations"] == ["pdf_demo_c21"]
    assert "非现金形式" in result["answer"]


def test_party_block_accepts_colon_signature_style():
    # 电子合同的签署块写成「甲方：(盖电子公章)」，CE 分数很低也要按字段取。
    retrieved = [
        clause(
            "pdf_demo_c15",
            "pdf_demo",
            "其他约定",
            "15.2 本合同在甲乙双方盖章后正式生效。 甲方：(盖电子公章)某镇人民政府地址：某街 法定代表人：李文强委托代理人：陈桂阳联系电话及手机：13506079994 乙方：(盖电子公章)某公司地址：某路 法定代表人：谢秀梅",
        ),
    ]
    result = ExtractiveAnswerer().answer(
        {"question": "甲方的法定代表人和联系电话是什么？", "contract_ids": ["pdf_demo"]},
        retrieved,
        {"pdf_demo_c15": 0.11},
    )
    assert result["refused"] is False
    assert result["citations"] == ["pdf_demo_c15"]
    assert "13506079994" in result["answer"]


def test_field_head_prefers_clause_that_writes_the_field():
    # 「定价方式」是合同字段名，不能因为通用条款 CE 分数更高就引通用条款。
    retrieved = [
        clause(
            "pdf_demo_c10",
            "pdf_demo",
            "合同标的及金额",
            "2.1 合同标的及金额应与中标结果一致。乙方为履行本合同而发生的费用均应包含在合同价款中。",
        ),
        clause(
            "pdf_demo_c02",
            "pdf_demo",
            "合同金额",
            "（2）合同定价方式：☑固定总价 固定单价 成本补偿 绩效激励 其他",
        ),
    ]
    result = ExtractiveAnswerer().answer(
        {"question": "合同定价方式是什么？", "contract_ids": ["pdf_demo"]},
        retrieved,
        {"pdf_demo_c10": 0.35, "pdf_demo_c02": 0.2},
    )
    assert result["refused"] is False
    assert result["citations"] == ["pdf_demo_c02"]
    assert "固定总价" in result["answer"]


def test_multi_field_question_accepts_form_row_with_all_fields():
    # 货物名称 / 规格型号 / 数量挤在同一条表单里，按字段覆盖率选，不逐行匹配。
    retrieved = [
        clause(
            "pdf_demo_c01",
            "pdf_demo",
            "订单货物和订单价格",
            "货物名称多功能一体机 规格型号京瓷 ECOSYS M8130cidn 数量:1 单价（元） ￥19699.0000",
        ),
    ]
    result = ExtractiveAnswerer().answer(
        {
            "question": "采购的货物名称、品牌型号和数量分别是什么？",
            "contract_ids": ["pdf_demo"],
        },
        retrieved,
        {"pdf_demo_c01": 0.1},
    )
    assert result["refused"] is False
    assert result["citations"] == ["pdf_demo_c01"]
    assert "M8130cidn" in result["answer"]


def test_installment_header_words_make_schedule_structural():
    # 政府采购付款表的表头写「期次」而不是「期数 / 分期」，也应按分期结构满置信。
    retrieved = [
        clause(
            "pdf_demo_c03",
            "pdf_demo",
            "合同定价方式、付款进度和支付方式",
            "合同定价方式： 固定总价期次支付金额（元） 计划支付日期收款人支付说明 "
            "1 1,020,000.00 2025-06-30 某酒店 租赁期满，支付合同总金额的100.0%。",
        ),
    ]
    retrieved[0]["score"] = 0.12
    result = ExtractiveAnswerer().answer(
        {"question": "合同款分几期支付，支付比例是多少？", "contract_ids": ["pdf_demo"]},
        retrieved,
    )
    assert result["refused"] is False
    assert result["citations"] == ["pdf_demo_c03"]
    assert "1,020,000.00" in result["answer"]
    assert result["confidence"] == 1.0


def test_date_range_prefers_sentence_with_start_and_end():
    # 同一小节里既有「自 X 起至 Y 止」又有续签条款时，起止题要取含完整区间的句子。
    retrieved = [
        clause(
            "pdf_demo_c02",
            "pdf_demo",
            "租赁期限",
            "2.1 租赁期限为 1 年，自2025年4月1日起至2026年3月31日止。"
            "2.2 租赁期满，乙方应提前 3 个月书面告知，续签期限仍为 1 年，最多续签 2 次。",
        ),
    ]
    retrieved[0]["score"] = 0.1
    result = ExtractiveAnswerer().answer(
        {"question": "租赁期限的起止日期是什么？", "contract_ids": ["pdf_demo"]},
        retrieved,
    )
    assert result["refused"] is False
    assert "2025年4月1日" in result["answer"]
    assert "2026年3月31日" in result["answer"]
    assert "最多续签 2 次" not in result["answer"]


def test_effectiveness_clause_is_structural_confidence():
    # 「合同生效条件是什么」按「生效」条款结构命中，不因词法分数低而误拒。
    retrieved = [
        clause(
            "pdf_demo_c11",
            "pdf_demo",
            "其他约定",
            "12.2 本合同自双方法定代表人或授权代表盖章或签字，并经双方加盖公司印章后生效。",
        ),
    ]
    retrieved[0]["score"] = 0.1
    result = ExtractiveAnswerer().answer(
        {"question": "合同生效条件是什么？", "contract_ids": ["pdf_demo"]},
        retrieved,
    )
    assert result["refused"] is False
    assert result["confidence"] == 1.0
    assert "加盖公司印章后生效" in result["answer"]


def test_quantity_and_frequency_slots_cover_lease_wording():
    assert detect_slots("房屋层高要求不低于多少米？") == ["quantity"]
    assert detect_slots("甲方免费提供多少个车位？") == ["quantity"]
    assert detect_slots("最多可以续签几次？") == ["frequency"]
    assert slot_present("frequency", "续签期限仍为1年，最多续签2次") is True
    assert slot_present("quantity", "地下室面积不少于400平米") is True


def test_contract_total_prefers_clause_with_uppercase_amount():
    # 「合同总金额」优先选带大写金额的标的条款，别被分期付款表顶掉。
    retrieved = [
        clause(
            "pdf_demo_c01",
            "pdf_demo",
            "标的信息",
            "合计金额人民币（大写）：壹佰零贰万元整 （¥1,020,000.00 ）",
        ),
    ]
    retrieved[0]["score"] = 0.2
    result = ExtractiveAnswerer().answer(
        {"question": "合同总金额是多少？", "contract_ids": ["pdf_demo"]},
        retrieved,
    )
    assert result["refused"] is False
    assert result["confidence"] == 1.0
    assert "1,020,000.00" in result["answer"]


def test_court_question_accepts_place_based_jurisdiction():
    # 「租赁房屋所在地人民法院」没有具体法院名，但「人民法院 + 起诉」就是管辖条款。
    retrieved = [
        clause(
            "pdf_demo_c11",
            "pdf_demo",
            "合同生效及其他",
            "本合同在履行过程中，若发生争议，由甲乙双方协商解决，若协商未果，"
            "任何一方可向租赁房屋所在地人民法院提起诉讼。",
        ),
    ]
    retrieved[0]["score"] = 0.06
    result = ExtractiveAnswerer().answer(
        {"question": "争议起诉的管辖法院是哪里？", "contract_ids": ["pdf_demo"]},
        retrieved,
    )
    assert result["refused"] is False
    assert result["confidence"] == 1.0
    assert "租赁房屋所在地人民法院" in result["answer"]

def test_multi_hop_drops_premise_only_rent_aspect():
    """Q061/Q063/Q065/Q067/Q069：前提里的「逾期支付租金」不是被问的对象。

    多跳题先给前提再问后果（违约责任 + 何时可解除），按租金方面选条款会多引用
    租金支付条款；剪掉后只保留违约与解除条款，引用召回不能降。
    """
    retrieved = [
        clause(
            "lease_001_c03",
            "lease_001",
            "租金及支付方式",
            "每月租金为人民币 25,000.00 元（含税）。乙方应于每月 30 日前以银行转账方式支付当月租金。",
        ),
        clause(
            "lease_001_c07",
            "lease_001",
            "违约责任",
            "任何一方违约的，应赔偿守约方因此遭受的直接损失；乙方逾期支付租金的，"
            "每逾期一日按未付金额的万分之三支付违约金。",
        ),
        clause(
            "lease_001_c08",
            "lease_001",
            "合同解除",
            "任何一方需提前解除本合同的，应提前 30 日书面通知对方；"
            "因一方违约导致合同解除的，违约方应赔偿守约方损失。",
        ),
    ]
    result = ExtractiveAnswerer().answer(
        {
            "question": "如果乙方逾期支付租金，合同约定的违约责任是什么？"
            "甲方在什么情况下可以解除合同？",
            "contract_ids": ["lease_001"],
        },
        retrieved,
        {item["clause_id"]: 0.9 for item in retrieved},
    )
    assert result["refused"] is False
    assert set(result["citations"]) == {"lease_001_c07", "lease_001_c08"}
    assert "25,000" not in result["answer"]


def test_multi_hop_keeps_premise_aspect_that_answers_the_ask():
    """如果货物验收不合格，甲方可以采取哪些措施？——验收条款必须保留。

    与租金不同，「验收不合格」是问句要回答的对象（可采取哪些措施），
    过程性方面不能被前提剪枝误伤。
    """
    retrieved = [
        clause(
            "procurement_004_c05",
            "procurement_004",
            "验收",
            "甲方应在收货后 7 个工作日内完成验收。验收不合格的，"
            "甲方有权要求乙方更换、退货或减少价款。",
        ),
        clause(
            "procurement_004_c07",
            "procurement_004",
            "违约责任",
            "乙方逾期交货的，每逾期一日按未交付货物金额的万分之五支付违约金。",
        ),
    ]
    result = ExtractiveAnswerer().answer(
        {
            "question": "如果货物验收不合格，甲方可以采取哪些措施？乙方是否承担违约责任？",
            "contract_ids": ["procurement_004"],
        },
        retrieved,
        {item["clause_id"]: 0.9 for item in retrieved},
    )
    assert result["refused"] is False
    assert "procurement_004_c05" in result["citations"]
    assert "更换" in result["answer"]

def test_comparison_aligns_heading_when_paraphrase_drops_aspect_word():
    """P017：改写题「各自负责哪些事」丢了「服务范围」，CE 把另一侧选成人员条款。

    对比题两侧应回答同一事项：证据更强一侧（服务范围）定义标题，另一侧有同标题
    候选时对齐过去，避免「一边服务范围、一边人员替换」。
    """
    retrieved = [
        clause(
            "service_001_c01",
            "service_001",
            "服务范围",
            "乙方为甲方提供以下服务：设备日常运维、故障处理、月度巡检。",
        ),
        clause(
            "service_002_c06",
            "service_002",
            "人员替换",
            "乙方应指派具备相应资质的服务人员，服务人员应提前 5 个工作日通知甲方。",
        ),
        clause(
            "service_002_c01",
            "service_002",
            "服务范围",
            "乙方为甲方提供以下服务：报告类、实物识别、课件选型。",
        ),
    ]
    result = ExtractiveAnswerer().answer(
        {
            "question": "service_001 和 service_002 各自负责哪些事？",
            "contract_ids": ["service_001", "service_002"],
        },
        retrieved,
        {"service_001_c01": 0.9, "service_002_c06": 0.8, "service_002_c01": 0.05},
    )
    assert result["citations"] == ["service_001_c01", "service_002_c01"]
    assert "报告类" in result["answer"]


def test_comparison_keeps_headings_when_they_already_match():
    """两侧标题一致时不触发对齐，不能把正确结果改坏。"""
    retrieved = [
        clause("service_001_c06", "service_001", "人员替换", "乙方应指派具备资质的服务人员。"),
        clause("service_002_c06", "service_002", "人员替换", "乙方应指派具备资质的服务人员。"),
    ]
    result = ExtractiveAnswerer().answer(
        {
            "question": "service_001 和 service_002 在人员替换上怎么约定？",
            "contract_ids": ["service_001", "service_002"],
        },
        retrieved,
        {"service_001_c06": 0.9, "service_002_c06": 0.8},
    )
    assert result["citations"] == ["service_001_c06", "service_002_c06"]
