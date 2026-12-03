"""评测纯向量检索 baseline。

两种检索范围：
- scoped：只在问题引用的合同内检索（真实合同审查的主场景）；
- global：在全部 360 条条款中检索（更难的诊断场景）。

只评测 90 条可回答问题；30 条无答案问题用于观察 top1 分数，不计算召回。
"""

from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from retrieval import VectorIndex, aggregate, score_retrieval  # noqa: E402

DATA = ROOT / "data"
TOP_K = 5
MODES = ("scoped", "global")
TYPE_LABELS = {
    "factoid": "事实型",
    "comparison": "对比型",
    "multi_hop": "多跳型",
    "unanswerable": "无答案型",
}
CONTRACT_TYPE_LABELS = {"lease": "租赁", "procurement": "采购", "service": "服务"}


def pct(value: float) -> str:
    return f"{value * 100:.1f}%"


def metrics_row(name: str, metrics: dict) -> str:
    return (
        f"| {name} | {metrics['questions']} | {pct(metrics['recall_at_5_any'])} | "
        f"{pct(metrics['recall_at_5_all'])} | {metrics['mrr']:.4f} | "
        f"{pct(metrics['gold_coverage_at_5'])} |"
    )


def main():
    index_data = json.loads((DATA / "index_hash.json").read_text(encoding="utf-8"))
    questions = json.loads((DATA / "questions.json").read_text(encoding="utf-8"))
    index = VectorIndex(index_data)

    answerable = [item for item in questions if item["answerable"]]
    unanswerable = [item for item in questions if not item["answerable"]]

    metrics = {}
    by_type = {}
    by_contract_type = {}
    errors = {}
    per_question = {}
    unanswerable_scores = {}

    for mode in MODES:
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
        metrics[mode] = aggregate(results)
        per_question[mode] = results

        type_groups = defaultdict(list)
        contract_groups = defaultdict(list)
        for result in results:
            type_groups[result["type"]].append(result)
            contract_groups[result["contract_ids"][0].split("_")[0]].append(result)
        by_type[mode] = {key: aggregate(value) for key, value in type_groups.items()}
        by_contract_type[mode] = {key: aggregate(value) for key, value in contract_groups.items()}
        errors[mode] = [item for item in results if not item["recall_all"]]

        scores = []
        for question in unanswerable:
            contract_ids = question["contract_ids"] if mode == "scoped" else None
            retrieved = index.search(question["question"], top_k=1, contract_ids=contract_ids)
            scores.append(retrieved[0]["score"] if retrieved else 0.0)
        unanswerable_scores[mode] = {
            "count": len(scores),
            "mean_top1_score": round(sum(scores) / len(scores), 4) if scores else 0.0,
            "max_top1_score": round(max(scores), 4) if scores else 0.0,
        }

    output = {
        "config": {
            "index": index_data["config"],
            "top_k": TOP_K,
            "modes": list(MODES),
            "answerable_questions": len(answerable),
            "unanswerable_questions": len(unanswerable),
        },
        "metrics": metrics,
        "by_type": by_type,
        "by_contract_type": by_contract_type,
        "unanswerable": unanswerable_scores,
        "errors": errors,
        "per_question": per_question,
    }
    (DATA / "retrieval_baseline.json").write_text(
        json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    lines = [
        "# ContractGuard 纯向量检索 Baseline",
        "",
        f"- 索引：{index_data['config']['clauses']} 条条款，hash embedding，"
        f"{index_data['config']['dim']} 维，余弦相似度；",
        f"- 评测：{len(answerable)} 条可回答问题（事实 / 对比 / 多跳各 30 条）；",
        f"- 无答案问题：{len(unanswerable)} 条，只观察 top1 分数；",
        f"- Top-K：{TOP_K}；",
        "- scoped：只在问题引用的合同内检索；global：在全部条款中检索。",
        "",
        "## 主结果",
        "",
        "| 模式 | 问题数 | Recall@5(any) | Recall@5(all) | MRR | Gold coverage@5 |",
        "|---|---:|---:|---:|---:|---:|",
        metrics_row("scoped", metrics["scoped"]),
        metrics_row("global", metrics["global"]),
        "",
        "> Recall@5(any)：前 5 条至少命中一条 gold；Recall@5(all)：前 5 条覆盖全部 gold。",
        "> 对比题和多跳题有 2–3 条 gold，`all` 更严格。",
        "",
        "## 按问题类型",
        "",
        "| 模式 | 类型 | 问题数 | Recall@5(any) | Recall@5(all) | MRR | Gold coverage@5 |",
        "|---|---|---:|---:|---:|---:|---:|",
    ]
    for mode in MODES:
        for question_type in ("factoid", "comparison", "multi_hop"):
            if question_type in by_type[mode]:
                row = metrics_row(mode, by_type[mode][question_type])
                lines.append(row.replace(f"| {mode} |", f"| {mode} | {TYPE_LABELS[question_type]} |"))

    lines.extend([
        "",
        "## 按合同类型（scoped）",
        "",
        "| 合同类型 | 问题数 | Recall@5(any) | Recall@5(all) | MRR | Gold coverage@5 |",
        "|---|---:|---:|---:|---:|---:|",
    ])
    for contract_type in ("lease", "procurement", "service"):
        if contract_type in by_contract_type["scoped"]:
            metrics_item = by_contract_type["scoped"][contract_type]
            lines.append(metrics_row(CONTRACT_TYPE_LABELS[contract_type], metrics_item))

    lines.extend([
        "",
        "## 无答案问题观察",
        "",
        "| 模式 | 数量 | top1 平均分 | top1 最高分 |",
        "|---|---:|---:|---:|",
    ])
    for mode in MODES:
        item = unanswerable_scores[mode]
        lines.append(
            f"| {mode} | {item['count']} | {item['mean_top1_score']:.4f} | "
            f"{item['max_top1_score']:.4f} |"
        )

    lines.extend([
        "",
        "## 错误示例（scoped 未全召回）",
        "",
    ])
    scoped_errors = errors["scoped"][:10]
    if not scoped_errors:
        lines.append("scoped 模式下所有可回答问题都覆盖了全部 gold clauses。")
    else:
        for item in scoped_errors:
            lines.append(f"### {item['id']}（{TYPE_LABELS[item['type']]}）")
            lines.append("")
            lines.append(f"- 问题：{item['question']}")
            lines.append(f"- gold：{', '.join(item['gold_clause_ids'])}")
            lines.append(f"- top5：{', '.join(item['top_k'])}")
            lines.append(f"- 覆盖：{pct(item['gold_coverage'])}；首个相关排名：{item['first_relevant_rank']}")
            lines.append("")

    lines.extend([
        "",
        "## 解读",
        "",
        "- 这是词法 hash 向量 baseline，不是语义 embedding；分数用于建立可复现起点，不是最终效果。",
        "- scoped 比 global 高是预期的：真实合同审查通常已知合同范围，global 用来观察跨合同混淆。",
        "- 下一步加 BM25 混合检索和 rerank；如果 gold coverage 仍不足，优先检查条款切分和 query 改写。",
        "",
    ])
    (DATA / "retrieval_baseline.md").write_text("\n".join(lines), encoding="utf-8")

    print(json.dumps({
        "scoped": metrics["scoped"],
        "global": metrics["global"],
        "unanswerable": unanswerable_scores,
        "scoped_errors": len(errors["scoped"]),
        "global_errors": len(errors["global"]),
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
