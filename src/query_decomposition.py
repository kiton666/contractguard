"""规则式多跳 query decomposition。

多跳问题通常同时问 2–3 个方面（如「自动续约 + 租期 + 租金」）。
这里用领域词表识别方面，把每个方面拼上对应条款标题，分别检索后做 RRF。
不依赖额外模型，便于复现和解释。
"""

from __future__ import annotations

import re

from query_expansion import expand_query
from fusion import rrf_fuse

# (方面, 条款标题, 触发词)
ASPECTS = (
    ("renewal", "自动续约", ("自动续约", "续约", "延续", "顺延")),
    ("term", "租赁期限", ("租赁期限", "租期", "起租", "到期", "期限")),
    ("rent", "租金及支付方式", ("租金", "房租", "每月付", "交多少钱", "付给房东")),
    ("deposit", "押金", ("押金", "保证金")),
    ("maintenance", "维修保养", ("维修", "保养")),
    ("breach", "违约责任", ("违约", "赔偿", "赔多少", "后果", "担责", "责任")),
    ("termination", "合同解除", ("解除", "终止", "收回", "结束合作", "提前结束")),
    ("confidentiality", "保密", ("保密", "不外传", "不能外传")),
    ("dispute", "争议解决", ("争议", "法院", "仲裁")),
    ("delivery", "交付", ("交付期", "逾期交付", "交货", "送到", "送货", "晚到")),
    ("acceptance", "验收", ("验收", "不合格", "合格")),
    ("warranty", "质保", ("质保", "保修", "免费修")),
    ("ip", "知识产权", ("知识产权", "侵权", "归谁", "成果")),
    ("payment", "付款方式", ("付款", "账期", "打款", "发票", "先付")),
    ("price", "合同总价", ("总价", "合同价", "总共", "货款")),
    ("sla", "服务标准与 SLA", ("SLA", "响应", "中断", "服务标准", "达不到承诺")),
    ("service_fee", "服务费用", ("服务费", "服务商多少钱")),
    ("scope", "服务范围", ("服务范围", "负责做", "做哪些")),
)


# 商业条款方面：出现在「如果乙方逾期支付租金，…」这类前提里时，只是触发条件，
# 不是被问的对象；而验收 / 交付 / SLA / 知识产权等过程性方面即使写在前提里，
# 后面问的「可以采取哪些措施」也要靠它回答，不能剪。
BASIC_TERM_ASPECTS = frozenset(
    {"rent", "deposit", "price", "payment", "service_fee"}
)


def is_multi_hop_like(question: str) -> bool:
    return question.count("？") + question.count("?") >= 2 or "如果" in question


# 条件从句标记：出现在「如果乙方逾期支付租金，…」这类前提里。
PREMISE_MARKERS = ("如果", "假如", "倘若", "一旦")


def asked_segments(question: str) -> str:
    """去掉条件从句，只保留真正在提问的部分。"""
    parts = re.split(r"[，,；;。]", question)
    asked = [part for part in parts if not any(marker in part for marker in PREMISE_MARKERS)]
    return "，".join(asked).strip()


def drop_premise_only_aspects(question: str, aspects: list[dict]) -> list[dict]:
    """剪掉「只作为前提出现的商业条款方面」。

    多跳题经常先给前提再问后果（如「如果乙方逾期支付租金，违约责任是什么？
    甲方在什么情况下可以解除合同？」）——租金只是触发条件，真正被问的是违约
    与解除，按租金方面选条款会多引用租金支付条款（Q061/Q063/Q065/Q067/Q069）。
    过程性方面（验收 / 交付 / SLA / 知识产权）不剪，否则会丢掉前提对应的答案。
    剪完若方面为空，回退到原始列表，避免退化成非多跳路径。
    """
    asked = asked_segments(question)
    if not asked:
        return aspects
    kept = [
        aspect
        for aspect in aspects
        if aspect.get("aspect") not in BASIC_TERM_ASPECTS
        or any(pattern in asked for pattern in aspect.get("patterns", []))
    ]
    return kept or aspects


def decompose_query(question: str) -> list[dict]:
    """返回方面列表；不足 2 个方面时不做拆分。"""
    if not is_multi_hop_like(question):
        return []
    matched = []
    seen = set()
    for label, heading, patterns in ASPECTS:
        if label in seen:
            continue
        positions = [question.find(pattern) for pattern in patterns if pattern in question]
        if positions:
            matched.append({
                "aspect": label,
                "heading": heading,
                "query": f"{question} {heading}",
                # 命中的触发词：供上层判断该方面是否只出现在条件从句里。
                "patterns": [pattern for pattern in patterns if pattern in question],
                # 方面在问题里第一次出现的位置，用来按提问顺序组织回答。
                "position": min(positions),
            })
            seen.add(label)
    return matched if len(matched) >= 2 else []


def retrieve_decomposed(
    index,
    question: str,
    contract_ids: list[str] | None,
    top_k: int = 5,
    per_query_k: int = 3,
) -> tuple[list[dict], list[dict]]:
    aspects = decompose_query(question)
    if not aspects:
        return index.search(
            expand_query(question), top_k=top_k, contract_ids=contract_ids
        ), []
    rankings = [
        index.search(
            expand_query(aspect["query"]),
            top_k=per_query_k,
            contract_ids=contract_ids,
        )
        for aspect in aspects
    ]
    return rrf_fuse(rankings, k=60, top_k=top_k), aspects
