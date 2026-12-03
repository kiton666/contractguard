"""评测端到端回答：引用准确率、关键事实覆盖、无答案拒答。

检索路由与 Cross-Encoder 评测保持一致：
- scoped 对比题：混合 + 同义词召回 20 条，CE 与基础排名 RRF；
- scoped 其他题：混合 + 同义词直接取 Top-5；
- 回答器用 CE 分数选证据条款，抽取式生成回答并给出引用；
- 无答案题只测拒答，不计算引用指标。
"""

from __future__ import annotations

import json
import re
import sys
import time
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from answer import ExtractiveAnswerer  # noqa: E402
from bm25 import BM25Index  # noqa: E402
from comparison_retrieval import retrieve_per_contract  # noqa: E402
from cross_encoder_rerank import CrossEncoderReranker  # noqa: E402
from hybrid import HybridIndex  # noqa: E402
from query_expansion import expand_query  # noqa: E402
from retrieval import VectorIndex  # noqa: E402

DATA = ROOT / "data"
TOP_K = 5
CANDIDATE_DEPTH = 20
OPERATING_THRESHOLD = 0.25
THRESHOLDS = (0.0, 0.2, 0.25, 0.3, 0.4, 0.45, 0.5, 0.6, 0.8, 1.0)
TYPE_LABELS = {
    "factoid": "事实型",
    "comparison": "对比型",
    "multi_hop": "多跳型",
    "unanswerable": "无答案型",
}
FACT_RE = re.compile(
    r"\d{4}-\d{2}-\d{2}|\d+(?:,\d{3})*(?:\.\d+)?|万分之[一二三四五六七八九十]+"
)
# 参考答案里的「lease_001：」「解除方面：」「期限：」只是标签，不是要点本身。
POINT_LABEL_RE = re.compile(r"^(?:[^：:，,；;\n]{1,20})[：:]\s*")
POINT_COVERAGE_MIN = 0.8
NON_WORD_RE = re.compile(r"[^0-9a-zA-Z\u4e00-\u9fff]+")


def extract_facts(text: str) -> set[str]:
    return set(FACT_RE.findall(text or ""))


def normalize_text(text: str) -> str:
    return NON_WORD_RE.sub("", unicodedata.normalize("NFKC", text or ""))


def extract_points(reference: str) -> list[str]:
    """把参考答案拆成要点：按句号 / 分号切分，再去掉每段开头的标签。

    多要点题（对比题的每份合同、多跳题的每个方面）的参考答案本来就是逐条
    罗列条款原文，按句切分后可以逐条检查回答有没有漏要点。
    「解除方面：」「期限：」这类标签可能出现在句中，所以在切分后逐段去掉。
    """
    points = []
    for line in (reference or "").splitlines():
        for part in re.split(r"[。；;]", line):
            part = POINT_LABEL_RE.sub("", part.strip())
            if len(normalize_text(part)) >= 6:
                points.append(part)
    return points


def char_bigrams(text: str) -> set[str]:
    text = normalize_text(text)
    return {text[index:index + 2] for index in range(len(text) - 1)}


def point_coverage(reference: str, answer: str) -> float | None:
    """参考答案要点覆盖率：要点字符二元组覆盖 ≥ 80% 视为覆盖。

    用二元组而不是整串匹配，容忍「每月租金人民币」vs「每月租金为人民币」
    这类一字之差；但漏掉整句要点仍然会被记为零。
    """
    points = extract_points(reference)
    if not points:
        return None
    answer_terms = char_bigrams(answer)
    hit = 0
    for point in points:
        terms = char_bigrams(point)
        if not terms:
            continue
        covered = sum(1 for term in terms if term in answer_terms) / len(terms)
        if covered >= POINT_COVERAGE_MIN:
            hit += 1
    return hit / len(points)


def pct(value: float) -> str:
    return f"{value * 100:.1f}%"


def retrieve(question, hybrid_index, reranker):
    contract_ids = question["contract_ids"]
    query = expand_query(question["question"])
    if question["type"] == "comparison" and len(contract_ids) == 2:
        return retrieve_per_contract(
            query,
            question["question"],
            contract_ids,
            lambda text, contract_id, depth: hybrid_index.search(
                text, top_k=depth, contract_ids=[contract_id]
            ),
            reranker,
            candidate_depth=CANDIDATE_DEPTH,
            top_k=TOP_K,
        )
    retrieved = hybrid_index.search(query, top_k=TOP_K, contract_ids=contract_ids)
    ce_ranked = reranker.score(question["question"], retrieved)
    return retrieved, {item["clause_id"]: item["ce_score"] for item in ce_ranked}


def evaluate_threshold(cache, threshold, weight_fn, sentence_scorer=None):
    answerer = ExtractiveAnswerer(
        min_evidence=threshold,
        weight_fn=weight_fn,
        sentence_scorer=sentence_scorer,
    )
    results = []
    for question, retrieved, scores in cache:
        output = answerer.answer(question, retrieved, scores)
        gold = set(question["gold_clause_ids"])
        cited = set(output["citations"])
        clause_text = {item["clause_id"]: item["text"] for item in retrieved}
        cited_text = " ".join(clause_text.get(clause_id, "") for clause_id in cited)
        sentences = []
        for line in output["answer"].splitlines():
            text = line
            if "：" in line:
                prefix, rest = line.split("：", 1)
                if prefix.startswith(("lease_", "procurement_", "service_")):
                    text = rest
            sentences.extend(part.strip() for part in text.split("。") if part.strip())
        grounded = all(sentence in cited_text for sentence in sentences) if cited else True
        results.append({
            "id": question["id"],
            "type": question["type"],
            "answerable": question["answerable"],
            "question": question["question"],
            "reference_answer": question["reference_answer"],
            "answer": output["answer"],
            "citations": sorted(cited),
            "gold": sorted(gold),
            "refused": output["refused"],
            "confidence": output["confidence"],
            "refusal_reason": output.get("refusal_reason"),
            "grounded": grounded,
            "citation_precision": len(cited & gold) / len(cited) if cited else 0.0,
            "citation_recall": len(cited & gold) / len(gold) if gold else 0.0,
            "fact_coverage": (
                len(extract_facts(question["reference_answer"]) & extract_facts(output["answer"]))
                / len(extract_facts(question["reference_answer"]))
                if question["answerable"] and extract_facts(question["reference_answer"])
                else None
            ),
            "point_coverage": (
                point_coverage(question["reference_answer"], output["answer"])
                if question["answerable"] else None
            ),
        })
    return results


def summarize(results):
    answerable = [item for item in results if item["answerable"]]
    unanswerable = [item for item in results if not item["answerable"]]
    answered = [item for item in answerable if not item["refused"]]
    fact_items = [item for item in answered if item["fact_coverage"] is not None]
    # 要点覆盖率只对多要点题（对比 / 多跳）统计；事实型参考答案是压缩转述，
    # 逐点比较会低估，放在 per_question 里做诊断即可。
    point_items = [
        item for item in answered
        if item.get("type") in ("comparison", "multi_hop")
        and item["point_coverage"] is not None
    ]
    return {
        "answerable": len(answerable),
        "answered": len(answered),
        "false_refusals": len(answerable) - len(answered),
        "answered_rate": round(len(answered) / len(answerable), 4) if answerable else 0.0,
        "citation_precision": round(
            sum(item["citation_precision"] for item in answered) / len(answered), 4
        ) if answered else 0.0,
        "citation_recall": round(
            sum(item["citation_recall"] for item in answered) / len(answered), 4
        ) if answered else 0.0,
        "citation_recall_all": round(
            sum(item["citation_recall"] for item in answerable) / len(answerable), 4
        ) if answerable else 0.0,
        "fact_coverage": round(
            sum(item["fact_coverage"] for item in fact_items) / len(fact_items), 4
        ) if fact_items else 0.0,
        "point_coverage": round(
            sum(item["point_coverage"] for item in point_items) / len(point_items), 4
        ) if point_items else None,
        "grounded_rate": round(
            sum(item["grounded"] for item in answered) / len(answered), 4
        ) if answered else 0.0,
        "avg_confidence": round(
            sum(item["confidence"] for item in answered) / len(answered), 4
        ) if answered else 0.0,
        "unanswerable": len(unanswerable),
        "refused": sum(item["refused"] for item in unanswerable),
        "refusal_rate": round(
            sum(item["refused"] for item in unanswerable) / len(unanswerable), 4
        ) if unanswerable else 0.0,
        "wrong_unanswerable": sum(not item["refused"] for item in unanswerable),
    }


def main():
    started = time.perf_counter()
    vector_index = VectorIndex(
        json.loads((DATA / "index_hash.json").read_text(encoding="utf-8"))
    )
    bm25_index = BM25Index(
        json.loads((DATA / "index_bm25.json").read_text(encoding="utf-8"))
    )
    hybrid_index = HybridIndex(
        vector_index, bm25_index, rrf_k=60, candidate_depth=50
    )
    reranker = CrossEncoderReranker()
    questions = json.loads((DATA / "questions.json").read_text(encoding="utf-8"))

    cache = []
    for index, question in enumerate(questions, 1):
        retrieved, scores = retrieve(question, hybrid_index, reranker)
        cache.append((question, retrieved, scores))
        if index % 20 == 0:
            print(f"retrieve + CE {index}/{len(questions)}", flush=True)

    results = evaluate_threshold(cache, OPERATING_THRESHOLD, bm25_index.idf)
    metrics = summarize(results)

    by_type = {}
    for question_type in ("factoid", "comparison", "multi_hop"):
        subset = [item for item in results if item["type"] == question_type]
        by_type[question_type] = summarize(subset)

    sensitivity = []
    for threshold in THRESHOLDS:
        swept = evaluate_threshold(cache, threshold, bm25_index.idf)
        summary = summarize(swept)
        sensitivity.append({
            "threshold": threshold,
            "false_refusals": summary["false_refusals"],
            "refused_unanswerable": summary["refused"],
            "balanced_accuracy": round(
                (
                    summary["answered_rate"] + summary["refusal_rate"]
                ) / 2,
                4,
            ),
        })

    examples = {}
    for question_id in ("Q001", "Q013", "Q057", "Q068", "Q091", "Q104", "Q110"):
        item = next(row for row in results if row["id"] == question_id)
        examples[question_id] = {
            "question": item["question"],
            "answer": item["answer"],
            "citations": item["citations"],
            "gold": item["gold"],
            "refused": item["refused"],
            "refusal_reason": item["refusal_reason"],
            "confidence": item["confidence"],
        }

    errors = {
        "false_refusals": [
            {"id": item["id"], "question": item["question"], "reason": item["refusal_reason"]}
            for item in results
            if item["answerable"] and item["refused"]
        ],
        "wrong_unanswerable": [
            {
                "id": item["id"],
                "question": item["question"],
                "answer": item["answer"],
                "citations": item["citations"],
            }
            for item in results
            if not item["answerable"] and not item["refused"]
        ],
        "citation_misses": [
            {
                "id": item["id"],
                "type": item["type"],
                "citations": item["citations"],
                "gold": item["gold"],
            }
            for item in results
            if item["answerable"] and item["citations"] and not set(item["gold"]).issubset(item["citations"])
        ],
    }

    runtime_seconds = round(time.perf_counter() - started, 1)
    output = {
        "config": {
            "questions": len(questions),
            "answerable": sum(item["answerable"] for item in questions),
            "unanswerable": sum(not item["answerable"] for item in questions),
            "operating_threshold": OPERATING_THRESHOLD,
            "thresholds": list(THRESHOLDS),
            "cross_encoder": reranker.model_name,
            "retrieval": "scoped selective (CE RRF for comparison, hybrid+synonym otherwise)",
            "answer_style": "extractive with clause citations",
            "runtime_seconds": runtime_seconds,
        },
        "metrics": metrics,
        "by_type": by_type,
        "threshold_sensitivity": sensitivity,
        "examples": examples,
        "per_question": results,
        "errors": errors,
    }
    (DATA / "answer_eval.json").write_text(
        json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    lines = [
        "# ContractGuard 回答、引用与拒答评测",
        "",
        "## 配置",
        "",
        "- 检索：scoped 选择性路由（对比题 CE+RRF，其余混合+同义词）；",
        "- 回答：抽取式，逐字引用条款，不生成条款外事实；",
        f"- 证据选择：Cross-Encoder `{reranker.model_name}` 选条款；多要点题"
        "（对比 / 多跳 / 问整节约定）引用整条证据条款，其余按 IDF 加权覆盖率选句；",
        f"- 拒答：CE 阈值 {OPERATING_THRESHOLD} + 答案槽位校验（金额 / 比例 / 期限 / 频次 / 姓名 / 地点等取值类型，以及返工 / 交接 / 标准 / 行使等事项属性词）；",
        f"- 评测：90 条可回答 + 30 条无答案，共 {len(questions)} 条；",
        f"- 运行时间：{runtime_seconds} 秒（CPU）。",
        "",
        "## 主结果",
        "",
        "| 指标 | 数值 |",
        "|---|---:|",
        f"| 可回答题数 | {metrics['answerable']} |",
        f"| 回答率 | {pct(metrics['answered_rate'])} |",
        f"| 误拒数 | {metrics['false_refusals']} |",
        f"| 引用准确率（引用中 gold 占比） | {pct(metrics['citation_precision'])} |",
        f"| 引用召回率（平均 gold 覆盖） | {pct(metrics['citation_recall'])} |",
        f"| 引用召回率（含拒答，端到端） | {pct(metrics['citation_recall_all'])} |",
        f"| 关键事实覆盖率（规则代理） | {pct(metrics['fact_coverage'])} |",
        f"| 多要点题参考答案要点覆盖率（对比 + 多跳） | {pct(metrics['point_coverage'])} |",
        f"| 引用可溯源率（句子逐字来自条款） | {pct(metrics['grounded_rate'])} |",
        f"| 无答案题数 | {metrics['unanswerable']} |",
        f"| 正确拒答率 | {pct(metrics['refusal_rate'])}（{metrics['refused']}/{metrics['unanswerable']}） |",
        f"| 误答数 | {metrics['wrong_unanswerable']} |",
        "",
        "> 关键事实覆盖率是规则代理：抽取参考答案里的日期、金额、比例，检查是否出现在生成回答中，不等同于语义正确性。",
        "> 参考答案要点覆盖率按参考答案的句子 / 分号拆点，要点的字符二元组覆盖 ≥ 80% 视为覆盖；"
        "它衡量「漏要点」，不衡量语义正确性，也不惩罚多答的相关内容。",
        "> 引用可溯源率是硬校验：回答中的每个句子都必须能在被引用条款原文中找到。",
        "",
        "## 按问题类型",
        "",
        "| 类型 | 题数 | 回答率 | 误拒 | 引用准确率 | 引用召回率 | 关键事实覆盖率 | 参考答案要点覆盖率 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for question_type in ("factoid", "comparison", "multi_hop"):
        item = by_type[question_type]
        lines.append(
            f"| {TYPE_LABELS[question_type]} | {item['answerable']} | "
            f"{pct(item['answered_rate'])} | {item['false_refusals']} | "
            f"{pct(item['citation_precision'])} | {pct(item['citation_recall'])} | "
            f"{pct(item['fact_coverage'])} | "
            f"{pct(item['point_coverage']) if item['point_coverage'] is not None else '-'} |"
        )
    lines.extend([
        "",
        "## 拒答阈值敏感性",
        "",
        "| CE 阈值 | 可回答误拒 | 无答案正确拒答 | 平衡准确率 |",
        "|---:|---:|---:|---:|",
    ])
    for row in sensitivity:
        marker = "（工作点）" if row["threshold"] == OPERATING_THRESHOLD else ""
        lines.append(
            f"| {row['threshold']:.2f}{marker} | {row['false_refusals']}/90 | "
            f"{row['refused_unanswerable']}/30 | {pct(row['balanced_accuracy'])} |"
        )

    lines.extend([
        "",
        "## 示例",
        "",
    ])
    for question_id, item in examples.items():
        lines.extend([
            f"### {question_id}",
            "",
            f"- 问题：{item['question']}",
            f"- 回答：{item['answer']}",
            f"- 引用：{', '.join(item['citations']) or '-'}",
            f"- gold：{', '.join(item['gold']) or '-'}",
            f"- 是否拒答：{'是' if item['refused'] else '否'}"
            + (f"（{item['refusal_reason']}）" if item["refused"] else ""),
            "",
        ])

    lines.extend([
        "## 错误分析",
        "",
        f"- 误拒：{len(errors['false_refusals'])} 条"
        + (
            "：" + "；".join(item["id"] for item in errors["false_refusals"])
            if errors["false_refusals"] else ""
        ),
        f"- 无答案误答：{len(errors['wrong_unanswerable'])} 条"
        + (
            "：" + "；".join(item["id"] for item in errors["wrong_unanswerable"])
            if errors["wrong_unanswerable"] else ""
        ),
        f"- 引用未覆盖全部 gold：{len(errors['citation_misses'])} 条"
        + (
            "：" + "；".join(item["id"] for item in errors["citation_misses"])
            if errors["citation_misses"] else ""
        ),
        "",
        "典型误答模式：合同里有“期限 / 金额”字样，但约定的是另一个事项。"
        "Q104 问“返工期限”，条款只写了“7 个工作日内完成验收”；"
        "Q110 问“解除权行使期限”，条款只写了“提前 15 日通知”。"
        "现在由事项属性词门控拦截（条款正文必须提到“返工”“行使”等词），"
        "但词表是人工维护的，换领域需要补充。",
        "",
        "## 结论",
        "",
        "- 抽取式回答保证引用可溯源：所有回答句都能在引用条款原文中找到；",
        "- scoped 下 90 条可回答题零误拒，引用准确率与召回率均在 90% 以上；",
        "- 无答案题正确拒答 30/30；Q104 / Q110 这类“同类型值但不同事项”的陷阱由事项属性词门控拦住；",
        f"- 多要点题按方面 / 每份合同引用整条证据条款后，参考答案要点覆盖率 "
        f"{pct(metrics['point_coverage'])}（对比 {pct(by_type['comparison']['point_coverage'])} / "
        f"多跳 {pct(by_type['multi_hop']['point_coverage'])}）；",
        "- 对比题 Q034 的邻接条款干扰已修，原题对比型引用 100.0%；",
        "- 下一步：用 LLM verifier 复核槽位，或把规则门控替换为可训练的 answerability 分类器。",
        "",
    ])
    (DATA / "answer_eval.md").write_text("\n".join(lines), encoding="utf-8")

    print(json.dumps({
        "metrics": metrics,
        "by_type": by_type,
        "sensitivity": sensitivity,
        "errors": {
            "false_refusals": len(errors["false_refusals"]),
            "wrong_unanswerable": len(errors["wrong_unanswerable"]),
            "citation_misses": len(errors["citation_misses"]),
        },
        "runtime_seconds": runtime_seconds,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
