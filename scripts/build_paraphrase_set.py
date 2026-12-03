"""生成改写问题：30 条可回答 + 30 条无答案。

原始问题大量复用条款标题（如「保密期限」「付款方式」），会放大 BM25 的词法优势。
可回答改写集保留同一批 gold 条款，只改问法，用来量化词法捷径贡献了多少指标。
无答案改写集把「合同是否约定了 X？」换成自然口语，用来校准拒答阈值在改写分布上的表现。
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"

PARAPHRASES = {
    # 事实型：10 条
    "Q002": "我每个月要付给房东多少钱？",
    "Q004": "房租最晚每个月几号交？",
    "Q007": "如果我想提前退租，要提前多久跟对方打招呼？",
    "Q009": "合作结束后，对方的内部资料还得继续不外传多久？",
    "Q012": "签完合同先付总价的百分之几？",
    "Q013": "下单后多久能把货送到？",
    "Q015": "东西坏了，对方免费修多久？",
    "Q018": "如果这批货被别的公司告侵权，谁来担责？",
    "Q023": "每个月要给服务商多少钱？",
    "Q026": "做出来的方案和代码最后归谁？",
    # 对比型：10 条
    "Q031": "lease_001 和 lease_002 每个月各交多少钱、最晚几号交？",
    "Q035": "如果一方没按约定做，最多要赔多少，lease_005 和 lease_006 一样吗？",
    "Q038": "lease_008 和 lease_009 对合作结束后资料多久不能外传，要求一样吗？",
    "Q041": "procurement_001 和 procurement_002 的货款怎么付、先付多少，有什么不同？",
    "Q044": "procurement_004 和 procurement_005 对东西坏了免费修多久，约定有什么不同？",
    "Q048": "procurement_008 和 procurement_009 对合作结束后资料多久不能外传，要求一样吗？",
    "Q051": "service_001 和 service_002 各自负责做哪些事？",
    "Q054": "service_004 和 service_005 收到发票后多久必须打款？",
    "Q057": "service_007 和 service_008 对合作结束后资料多久不能外传，要求一样吗？",
    "Q059": "service_009 和 service_010 在什么情况下可以提前结束合作？",
    # 多跳型：10 条
    "Q061": "如果租客拖着不交房租，合同规定要承担什么后果？房东在哪些情况下能把合同收回去？",
    "Q062": "如果到期后合同自己延续，下一阶段的租期和每月付的钱怎么定？",
    "Q068": "如果到期后合同自己延续，下一阶段的租期和每月付的钱怎么定？",
    "Q071": "如果送来的货不合格，买方可以怎么处理？卖方要不要为此担责？",
    "Q072": "如果卖方晚送到，要承担什么后果？什么情况下买方可以终止合同？",
    "Q073": "如果这批货被别的公司告侵权，卖方要承担什么责任？",
    "Q081": "如果服务经常中断、达不到承诺，服务商要承担什么后果？什么情况下可以终止合同？",
    "Q082": "项目做出来的成果最后归谁？合作结束后资料还要不要继续不外传？",
    "Q087": "如果服务经常中断、达不到承诺，服务商要承担什么后果？什么情况下可以终止合同？",
    "Q090": "项目做出来的成果最后归谁？合作结束后资料还要不要继续不外传？",
}

UNANSWERABLE_PARAPHRASES = {
    "Q091": "设备真出事走保险的话，我们自己要先掏多少？",
    "Q092": "合同里登记设备编号和保单号了吗？",
    "Q093": "遇到不可抗力，房租能减多少？",
    "Q094": "提前退租的话，装修花的钱会补给我们吗？",
    "Q095": "搬设备产生的费用谁出？",
    "Q096": "租到期后想把设备买下来，价格怎么算？",
    "Q097": "合同里有写担保人是谁吗？",
    "Q098": "设备保险按多少钱投保的？",
    "Q099": "仲裁的话，仲裁员是谁？",
    "Q100": "设备平时多久保养一次？",
    "Q101": "原材料涨价的话，合同价按什么公式调？",
    "Q102": "运输保险的保额是多少？",
    "Q103": "乙方这个项目的负责人是谁，怎么联系？",
    "Q104": "验收不合格的话，返工要在几天内完成？",
    "Q105": "质保到期后继续延保要交多少钱？",
    "Q106": "甲方找第三方来做最终验收，按什么标准？",
    "Q107": "设备安装调试要另外收多少钱？",
    "Q108": "乙方派来的人做不做背景调查？",
    "Q109": "如果走仲裁，仲裁员是谁？",
    "Q110": "乙方晚交货的话，甲方必须在多久内提出解除合同？",
    "Q111": "服务人员是谁，身份证号写进合同了吗？",
    "Q112": "服务断了超过一天，能赔多少钱？",
    "Q113": "服务团队在哪里办公？",
    "Q114": "我们的数据多久备份一次？",
    "Q115": "分包商具体是哪家公司？",
    "Q116": "服务结束后做交接，要付多少交接费？",
    "Q117": "服务人员做背景调查吗？",
    "Q118": "仲裁时由哪位仲裁员处理？",
    "Q119": "服务费每年涨多少？",
    "Q120": "甲方会提供多大规模的测试数据？",
}


def main():
    questions = {
        item["id"]: item
        for item in json.loads((DATA / "questions.json").read_text(encoding="utf-8"))
    }
    contracts = {
        item["id"]: item
        for item in json.loads((DATA / "contracts.json").read_text(encoding="utf-8"))
    }
    clauses = {
        item["clause_id"]: item
        for item in json.loads((DATA / "parsed_clauses.json").read_text(encoding="utf-8"))
    }

    items = []
    for index, (source_id, paraphrase) in enumerate(PARAPHRASES.items(), 1):
        source = questions[source_id]
        for clause_id in source["gold_clause_ids"]:
            heading = clauses[clause_id]["heading"]
            if heading and heading in paraphrase:
                raise ValueError(f"{source_id} 的改写仍包含条款标题词「{heading}」")
        for contract_id in source["contract_ids"]:
            if contract_id not in contracts:
                raise ValueError(f"{source_id} 引用了不存在的合同 {contract_id}")
        items.append({
            "id": f"P{index:03d}",
            "source_id": source_id,
            "type": source["type"],
            "contract_ids": source["contract_ids"],
            "question": paraphrase,
            "original_question": source["question"],
            "answerable": True,
            "gold_clause_ids": source["gold_clause_ids"],
            "reference_answer": source["reference_answer"],
            "risk_labels": source["risk_labels"],
        })

    counts = Counter(item["type"] for item in items)
    if len(items) != 30 or counts != {"factoid": 10, "comparison": 10, "multi_hop": 10}:
        raise ValueError(f"改写集规模或类型分布不符合预期：{len(items)} {dict(counts)}")

    (DATA / "questions_paraphrase.json").write_text(
        json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    unanswerable_items = []
    for index, (source_id, paraphrase) in enumerate(
        UNANSWERABLE_PARAPHRASES.items(), 1
    ):
        source = questions[source_id]
        if source["answerable"]:
            raise ValueError(f"{source_id} 不是无答案题")
        if "是否约定" in paraphrase:
            raise ValueError(f"{source_id} 的改写仍是模板问法")
        unanswerable_items.append({
            "id": f"PU{index:03d}",
            "source_id": source_id,
            "type": "unanswerable",
            "contract_ids": source["contract_ids"],
            "question": paraphrase,
            "original_question": source["question"],
            "answerable": False,
            "gold_clause_ids": [],
            "reference_answer": source["reference_answer"],
            "risk_labels": source.get("risk_labels", []),
        })
    if len(unanswerable_items) != 30:
        raise ValueError(f"无答案改写集规模不符合预期：{len(unanswerable_items)}")
    (DATA / "questions_paraphrase_unanswerable.json").write_text(
        json.dumps(unanswerable_items, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    unanswerable_lines = [
        "# ContractGuard 无答案改写问题集",
        "",
        "保留原题的合同与「未约定事项」，把模板问法换成自然口语，用于拒答校准。",
        "",
        "| ID | 原问题 | 改写 | 合同 |",
        "|---|---|---|---|",
    ]
    for item in unanswerable_items:
        unanswerable_lines.append(
            f"| {item['id']} | {item['original_question']} | {item['question']} | "
            f"{item['contract_ids'][0]} |"
        )
    (DATA / "questions_paraphrase_unanswerable_preview.md").write_text(
        "\n".join(unanswerable_lines) + "\n", encoding="utf-8"
    )

    lines = [
        "# ContractGuard 改写问题集",
        "",
        "30 条问题保留原 gold 条款，去掉条款标题词，改用业务口语问法。",
        "",
        "| ID | 原问题 | 改写 | 类型 | gold |",
        "|---|---|---|---|---|",
    ]
    for item in items:
        lines.append(
            f"| {item['id']} | {item['original_question']} | {item['question']} | "
            f"{item['type']} | {', '.join(item['gold_clause_ids'])} |"
        )
    (DATA / "questions_paraphrase_preview.md").write_text(
        "\n".join(lines) + "\n", encoding="utf-8"
    )

    print(json.dumps({
        "questions": len(items),
        "by_type": dict(counts),
        "unanswerable": len(unanswerable_items),
        "explicit_contract_ids": sum(
            1 for item in items if "_" in item["question"] and any(
                contract_id in item["question"] for contract_id in item["contract_ids"]
            )
        ),
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
