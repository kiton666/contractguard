"""对比纯向量、BM25 和 RRF 混合检索。"""

from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from bm25 import BM25Index  # noqa: E402
from hybrid import HybridIndex  # noqa: E402
from retrieval import VectorIndex, aggregate, score_retrieval  # noqa: E402

DATA = ROOT / "data"
TOP_K = 5
MODES = ("scoped", "global")
METHODS = ("vector", "bm25", "hybrid")
METHOD_LABELS = {"vector": "纯向量", "bm25": "BM25", "hybrid": "混合 RRF"}
TYPE_LABELS = {
    "factoid": "事实型",
    "comparison": "对比型",
    "multi_hop": "多跳型",
}
CONTRACT_TYPE_LABELS = {"lease": "租赁", "procurement": "采购", "service": "服务"}


def pct(value: float) -> str:
    return f"{value * 100:.1f}%"


def metric_row(mode: str, method: str, metrics: dict) -> str:
    return (
        f"| {mode} | {METHOD_LABELS[method]} | {metrics['questions']} | "
        f"{pct(metrics['recall_at_5_any'])} | {pct(metrics['recall_at_5_all'])} | "
        f"{metrics['mrr']:.4f} | {pct(metrics['gold_coverage_at_5'])} |"
    )


def delta_rows(mode: str, metrics: dict) -> list[str]:
    rows = []
    for left, right in (("hybrid", "vector"), ("hybrid", "bm25"), ("bm25", "vector")):
        delta_any = metrics[left]["recall_at_5_any"] - metrics[right]["recall_at_5_any"]
        delta_all = metrics[left]["recall_at_5_all"] - metrics[right]["recall_at_5_all"]
        delta_mrr = metrics[left]["mrr"] - metrics[right]["mrr"]
        delta_cov = metrics[left]["gold_coverage_at_5"] - metrics[right]["gold_coverage_at_5"]
        rows.append(
            f"| {mode} | {METHOD_LABELS[left]} - {METHOD_LABELS[right]} | "
            f"{delta_any * 100:+.1f} pp | {delta_all * 100:+.1f} pp | "
            f"{delta_mrr:+.4f} | {delta_cov * 100:+.1f} pp |"
        )
    return rows


def main():
    vector_index = VectorIndex(
        json.loads((DATA / "index_hash.json").read_text(encoding="utf-8"))
    )
    bm25_index = BM25Index(
        json.loads((DATA / "index_bm25.json").read_text(encoding="utf-8"))
    )
    hybrid_index = HybridIndex(vector_index, bm25_index, rrf_k=60, candidate_depth=50)
    indexes = {"vector": vector_index, "bm25": bm25_index, "hybrid": hybrid_index}

    questions = json.loads((DATA / "questions.json").read_text(encoding="utf-8"))
    answerable = [item for item in questions if item["answerable"]]
    unanswerable = [item for item in questions if not item["answerable"]]

    metrics: dict[str, dict[str, dict]] = {mode: {} for mode in MODES}
    by_type: dict[str, dict[str, dict]] = {mode: {} for mode in MODES}
    unanswerable_scores: dict[str, dict[str, dict]] = {mode: {} for mode in MODES}
    errors: dict[str, dict[str, list]] = {mode: {} for mode in MODES}
    per_question: dict[str, dict[str, list]] = {mode: {} for mode in MODES}

    for mode in MODES:
        for method in METHODS:
            index = indexes[method]
            results = []
            for question in answerable:
                contract_ids = question["contract_ids"] if mode == "scoped" else None
                retrieved = index.search(question["question"], top_k=TOP_K, contract_ids=contract_ids)
                scored = score_retrieval(retrieved, question["gold_clause_ids"])
                results.append({
                    "id": question["id"],
                    "type": question["type"],
                    "contract_ids": question["contract_ids"],
                    "question": question["question"],
                    "gold_clause_ids": question["gold_clause_ids"],
                    **scored,
                })
            metrics[mode][method] = aggregate(results)
            per_question[mode][method] = results

            type_groups = defaultdict(list)
            for result in results:
                type_groups[result["type"]].append(result)
            by_type[mode][method] = {
                key: aggregate(value) for key, value in type_groups.items()
            }
            errors[mode][method] = [item for item in results if not item["recall_all"]]

            scores = []
            for question in unanswerable:
                contract_ids = question["contract_ids"] if mode == "scoped" else None
                retrieved = index.search(question["question"], top_k=1, contract_ids=contract_ids)
                scores.append(retrieved[0]["score"] if retrieved else 0.0)
            unanswerable_scores[mode][method] = {
                "count": len(scores),
                "mean_top1_score": round(sum(scores) / len(scores), 4) if scores else 0.0,
                "max_top1_score": round(max(scores), 4) if scores else 0.0,
            }

    output = {
        "config": {
            "top_k": TOP_K,
            "modes": list(MODES),
            "methods": list(METHODS),
            "vector": vector_index.config,
            "bm25": bm25_index.config,
            "hybrid": {
                "fusion": "reciprocal_rank_fusion",
                "rrf_k": 60,
                "candidate_depth": 50,
            },
            "answerable_questions": len(answerable),
            "unanswerable_questions": len(unanswerable),
        },
        "metrics": metrics,
        "by_type": by_type,
        "unanswerable": unanswerable_scores,
        "errors": errors,
        "per_question": per_question,
    }
    (DATA / "retrieval_comparison.json").write_text(
        json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    lines = [
        "# ContractGuard 检索对比：纯向量 vs BM25 vs 混合 RRF",
        "",
        "## 配置",
        "",
        f"- 索引：{len(vector_index.items)} 条条款；",
        "- 纯向量：hash embedding，1024 维，余弦相似度；",
        f"- BM25：k1={bm25_index.k1}，b={bm25_index.b}，avgdl={bm25_index.avgdl:.2f}；",
        "- 混合：Reciprocal Rank Fusion，k=60，候选深度 50；",
        f"- 评测：{len(answerable)} 条可回答问题，Top-K={TOP_K}；",
        f"- 无答案问题：{len(unanswerable)} 条，只观察 top1 分数；",
        "- scoped：只在问题引用的合同内检索；global：在全部条款中检索。",
        "",
        "## 主结果",
        "",
        "| 模式 | 方法 | 问题数 | Recall@5(any) | Recall@5(all) | MRR | Gold coverage@5 |",
        "|---|---|---:|---:|---:|---:|---:|",
    ]
    for mode in MODES:
        for method in METHODS:
            lines.append(metric_row(mode, method, metrics[mode][method]))

    lines.extend([
        "",
        "> Recall@5(any)：前 5 条至少命中一条 gold；Recall@5(all)：前 5 条覆盖全部 gold。",
        "> 对比题和多跳题有 2–3 条 gold，`all` 更严格。",
        "",
        "## 未全召回数量",
        "",
        "| 模式 | 纯向量 | BM25 | 混合 RRF |",
        "|---|---:|---:|---:|",
        f"| scoped | {len(errors['scoped']['vector'])} | "
        f"{len(errors['scoped']['bm25'])} | {len(errors['scoped']['hybrid'])} |",
        f"| global | {len(errors['global']['vector'])} | "
        f"{len(errors['global']['bm25'])} | {len(errors['global']['hybrid'])} |",
        "",
        "## 相对变化",
        "",
        "| 模式 | 对比 | ΔRecall@5(any) | ΔRecall@5(all) | ΔMRR | ΔGold coverage@5 |",
        "|---|---|---:|---:|---:|---:|",
    ])
    for mode in MODES:
        lines.extend(delta_rows(mode, metrics[mode]))

    lines.extend([
        "",
        "## 按问题类型（scoped）",
        "",
        "| 方法 | 类型 | 问题数 | Recall@5(any) | Recall@5(all) | MRR | Gold coverage@5 |",
        "|---|---|---:|---:|---:|---:|---:|",
    ])
    for method in METHODS:
        for question_type in ("factoid", "comparison", "multi_hop"):
            item = by_type["scoped"][method][question_type]
            lines.append(
                f"| {METHOD_LABELS[method]} | {TYPE_LABELS[question_type]} | {item['questions']} | "
                f"{pct(item['recall_at_5_any'])} | {pct(item['recall_at_5_all'])} | "
                f"{item['mrr']:.4f} | {pct(item['gold_coverage_at_5'])} |"
            )

    lines.extend([
        "",
        "## 无答案问题观察",
        "",
        "| 模式 | 方法 | 数量 | top1 平均分 | top1 最高分 |",
        "|---|---|---:|---:|---:|",
    ])
    for mode in MODES:
        for method in METHODS:
            item = unanswerable_scores[mode][method]
            lines.append(
                f"| {mode} | {METHOD_LABELS[method]} | {item['count']} | "
                f"{item['mean_top1_score']:.4f} | {item['max_top1_score']:.4f} |"
            )

    lines.extend([
        "",
        "## 混合检索错误示例（scoped 未全召回）",
        "",
    ])
    hybrid_errors = errors["scoped"]["hybrid"][:10]
    if not hybrid_errors:
        lines.append("scoped 混合检索覆盖了全部 gold clauses。")
    else:
        for item in hybrid_errors:
            lines.append(f"### {item['id']}（{TYPE_LABELS[item['type']]}）")
            lines.append("")
            lines.append(f"- 问题：{item['question']}")
            lines.append(f"- gold：{', '.join(item['gold_clause_ids'])}")
            lines.append(f"- top5：{', '.join(item['top_k'])}")
            lines.append(
                f"- 覆盖：{pct(item['gold_coverage'])}；"
                f"首个相关排名：{item['first_relevant_rank']}"
            )
            lines.append("")

    scoped = metrics["scoped"]
    global_metrics = metrics["global"]
    lines.extend([
        "",
        "## 解读",
        "",
        f"- scoped：BM25 的 Recall@5(all) 最高（{pct(scoped['bm25']['recall_at_5_all'])}），"
        f"混合 RRF 为 {pct(scoped['hybrid']['recall_at_5_all'])}，"
        f"纯向量为 {pct(scoped['vector']['recall_at_5_all'])}。"
        f"混合比纯向量 {(scoped['hybrid']['recall_at_5_all'] - scoped['vector']['recall_at_5_all']) * 100:+.1f} pp，"
        f"但比 BM25 {(scoped['hybrid']['recall_at_5_all'] - scoped['bm25']['recall_at_5_all']) * 100:+.1f} pp；"
        f"MRR 混合最高（{scoped['hybrid']['mrr']:.4f}）。",
        f"- global：混合 RRF 最优（Recall@5(all) {pct(global_metrics['hybrid']['recall_at_5_all'])}，"
        f"MRR {global_metrics['hybrid']['mrr']:.4f}），说明跨合同场景融合有价值。",
        "- 这个合成集的问题大量复用条款标题词，BM25 的词法优势被放大；真实复述场景应补语义 embedding。",
        "- Q013 仍失败：问“交货周期”，条款写“交付”，BM25 和向量都没有同义词扩展。",
        "- Q057：BM25 单独能召回两条保密条款，RRF 被向量候选稀释，漏掉 service_008_c08；"
        "说明融合权重和候选深度需要调。",
        "- BM25 的分数与向量 / RRF 不同尺度，不能直接比较 top1 绝对值；"
        "无答案阈值要在同一方法内校准。",
        "- 下一步：对 top-20 候选加 cross-encoder / LLM rerank，或做 query 同义词扩展。",
        "",
    ])
    (DATA / "retrieval_comparison.md").write_text("\n".join(lines), encoding="utf-8")

    print(json.dumps({
        "metrics": metrics,
        "unanswerable": unanswerable_scores,
        "errors": {
            mode: {method: len(items) for method, items in errors[mode].items()}
            for mode in MODES
        },
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
