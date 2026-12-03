"""对比同义词扩展与启发式 rerank 对检索的影响。"""

from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from bm25 import BM25Index  # noqa: E402
from hybrid import HybridIndex  # noqa: E402
from query_expansion import expand_query  # noqa: E402
from rerank import HeuristicReranker  # noqa: E402
from retrieval import VectorIndex, aggregate, score_retrieval  # noqa: E402

DATA = ROOT / "data"
TOP_K = 5
CANDIDATE_DEPTH = 30
MODES = ("scoped", "global")
METHODS = ("vector", "bm25", "bm25_syn", "hybrid", "hybrid_syn", "hybrid_syn_rerank")
METHOD_LABELS = {
    "vector": "纯向量",
    "bm25": "BM25",
    "bm25_syn": "BM25 + 同义词",
    "hybrid": "混合 RRF",
    "hybrid_syn": "混合 + 同义词",
    "hybrid_syn_rerank": "混合 + 同义词 + rerank",
}
TYPE_LABELS = {
    "factoid": "事实型",
    "comparison": "对比型",
    "multi_hop": "多跳型",
}


def pct(value: float) -> str:
    return f"{value * 100:.1f}%"


def metric_row(mode: str, method: str, metrics: dict) -> str:
    return (
        f"| {mode} | {METHOD_LABELS[method]} | {metrics['questions']} | "
        f"{pct(metrics['recall_at_5_any'])} | {pct(metrics['recall_at_5_all'])} | "
        f"{metrics['mrr']:.4f} | {pct(metrics['gold_coverage_at_5'])} |"
    )


def main():
    vector_index = VectorIndex(
        json.loads((DATA / "index_hash.json").read_text(encoding="utf-8"))
    )
    bm25_index = BM25Index(
        json.loads((DATA / "index_bm25.json").read_text(encoding="utf-8"))
    )
    hybrid_index = HybridIndex(
        vector_index, bm25_index, rrf_k=60, candidate_depth=CANDIDATE_DEPTH
    )
    reranker = HeuristicReranker()

    def search(method: str, question: dict, mode: str) -> list[dict]:
        contract_ids = question["contract_ids"] if mode == "scoped" else None
        query = question["question"]
        if method == "vector":
            return vector_index.search(query, top_k=TOP_K, contract_ids=contract_ids)
        if method == "bm25":
            return bm25_index.search(query, top_k=TOP_K, contract_ids=contract_ids)
        if method == "bm25_syn":
            return bm25_index.search(expand_query(query), top_k=TOP_K, contract_ids=contract_ids)
        if method == "hybrid":
            return hybrid_index.search(query, top_k=TOP_K, contract_ids=contract_ids)
        if method == "hybrid_syn":
            return hybrid_index.search(expand_query(query), top_k=TOP_K, contract_ids=contract_ids)
        if method == "hybrid_syn_rerank":
            candidates = hybrid_index.search(
                expand_query(query), top_k=CANDIDATE_DEPTH, contract_ids=contract_ids
            )
            return reranker.rerank(query, candidates, top_k=TOP_K)
        raise ValueError(method)

    questions = json.loads((DATA / "questions.json").read_text(encoding="utf-8"))
    answerable = [item for item in questions if item["answerable"]]

    metrics: dict[str, dict[str, dict]] = {mode: {} for mode in MODES}
    by_type: dict[str, dict[str, dict]] = {mode: {} for mode in MODES}
    errors: dict[str, dict[str, list]] = {mode: {} for mode in MODES}
    per_question: dict[str, dict[str, list]] = {mode: {} for mode in MODES}

    for mode in MODES:
        for method in METHODS:
            results = []
            for question in answerable:
                retrieved = search(method, question, mode)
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

    q013 = next(item for item in questions if item["id"] == "Q013")
    q013_results = {}
    for method in METHODS:
        retrieved = search(method, q013, "scoped")
        q013_results[method] = {
            "top_k": [item["clause_id"] for item in retrieved],
            "contains_gold": any(
                item["clause_id"] in q013["gold_clause_ids"] for item in retrieved
            ),
            "rank": next(
                (
                    index + 1
                    for index, item in enumerate(retrieved)
                    if item["clause_id"] in q013["gold_clause_ids"]
                ),
                None,
            ),
        }

    changed_top5 = {}
    for mode in MODES:
        before = {
            item["id"]: item["top_k"] for item in per_question[mode]["hybrid_syn"]
        }
        after = {
            item["id"]: item["top_k"] for item in per_question[mode]["hybrid_syn_rerank"]
        }
        changed_top5[mode] = sum(1 for key in before if before[key] != after[key])

    output = {
        "config": {
            "top_k": TOP_K,
            "candidate_depth": CANDIDATE_DEPTH,
            "modes": list(MODES),
            "methods": list(METHODS),
            "query_expansion": "domain synonym append",
            "reranker": {
                "type": "heuristic",
                "base_weight": reranker.base_weight,
                "overlap_weight": reranker.overlap_weight,
                "heading_weight": reranker.heading_weight,
            },
            "answerable_questions": len(answerable),
        },
        "metrics": metrics,
        "by_type": by_type,
        "errors": errors,
        "q013": q013_results,
        "changed_top5": changed_top5,
        "per_question": per_question,
    }
    (DATA / "retrieval_rerank.json").write_text(
        json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    lines = [
        "# ContractGuard 检索增强：同义词扩展 + 启发式 rerank",
        "",
        "## 配置",
        "",
        f"- 索引：{len(vector_index.items)} 条条款；",
        "- 同义词：领域词表追加扩展，例如 交货 → 交付 / 供货，账期 → 付款期限；",
        "- rerank：启发式，0.6 × 归一化检索分数 + 0.3 × 查询词覆盖 + 0.1 × 标题命中；",
        f"- 候选深度：{CANDIDATE_DEPTH}，最终 Top-K={TOP_K}；",
        f"- 评测：{len(answerable)} 条可回答问题；",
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
        "## 关键变化",
        "",
        "| 模式 | 对比 | ΔRecall@5(all) | ΔMRR | ΔGold coverage@5 |",
        "|---|---|---:|---:|---:|",
    ])
    for mode in MODES:
        for left, right in (
            ("bm25_syn", "bm25"),
            ("hybrid_syn", "hybrid"),
            ("hybrid_syn_rerank", "hybrid_syn"),
            ("hybrid_syn_rerank", "vector"),
        ):
            lines.append(
                f"| {mode} | {METHOD_LABELS[left]} - {METHOD_LABELS[right]} | "
                f"{(metrics[mode][left]['recall_at_5_all'] - metrics[mode][right]['recall_at_5_all']) * 100:+.1f} pp | "
                f"{metrics[mode][left]['mrr'] - metrics[mode][right]['mrr']:+.4f} | "
                f"{(metrics[mode][left]['gold_coverage_at_5'] - metrics[mode][right]['gold_coverage_at_5']) * 100:+.1f} pp |"
            )

    lines.extend([
        "",
        "## Q013 修复验证",
        "",
        f"问题：{q013['question']}",
        "",
        f"gold：{', '.join(q013['gold_clause_ids'])}",
        "",
        "| 方法 | gold 是否在前 5 | gold 排名 | top5 |",
        "|---|---:|---:|---|",
    ])
    for method in METHODS:
        item = q013_results[method]
        lines.append(
            f"| {METHOD_LABELS[method]} | {'是' if item['contains_gold'] else '否'} | "
            f"{item['rank'] or '-'} | {', '.join(item['top_k'])} |"
        )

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
        "## 未全召回数量",
        "",
        "| 模式 | 纯向量 | BM25 | BM25+同义词 | 混合 | 混合+同义词 | 混合+同义词+rerank |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ])
    for mode in MODES:
        values = " | ".join(str(len(errors[mode][method])) for method in METHODS)
        lines.append(f"| {mode} | {values} |")

    lines.extend([
        "",
        "## top5 排序变化",
        "",
        "| 模式 | 混合+同义词 → 再加 rerank 后 top5 变化的问题数 |",
        "|---|---:|",
        f"| scoped | {changed_top5['scoped']} / {len(answerable)} |",
        f"| global | {changed_top5['global']} / {len(answerable)} |",
        "",
        "## 结论",
        "",
        "- 同义词扩展直接修复了 Q013：`BM25+同义词` 中 gold 排第 2，"
        "`混合+同义词` 和 `混合+同义词+rerank` 中 gold 排第 1；",
        f"- scoped 下 `BM25+同义词` 的 Recall@5(all) 达到 "
        f"{pct(metrics['scoped']['bm25_syn']['recall_at_5_all'])}，"
        f"`混合+同义词` 的 MRR 达到 {metrics['scoped']['hybrid_syn']['mrr']:.4f}；",
        f"- rerank 改变了 scoped {changed_top5['scoped']}/{len(answerable)} 条问题的 top5 排序，"
        "但在这个已接近饱和的集合上没有带来指标提升；不把排序变化包装成效果提升；",
        f"- global 下同义词扩展反而让混合检索从 "
        f"{pct(metrics['global']['hybrid']['recall_at_5_all'])} 降到 "
        f"{pct(metrics['global']['hybrid_syn']['recall_at_5_all'])}，"
        "说明扩展应只在已知合同范围内启用；",
        "- Q057 仍失败：service_008_c08 写的是“永久保密”，没有“期限”字样；"
        "词法 rerank 无法理解“永久”就是期限，需要 cross-encoder 或 LLM rerank；",
        "- 结论：scoped 优先 BM25 + 同义词；global 暂用不扩展的混合检索；"
        "真正的语义 rerank 需要模型。",
        "",
    ])
    (DATA / "retrieval_rerank.md").write_text("\n".join(lines), encoding="utf-8")

    print(json.dumps({
        "metrics": metrics,
        "q013": q013_results,
        "errors": {
            mode: {method: len(items) for method, items in errors[mode].items()}
            for mode in MODES
        },
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
