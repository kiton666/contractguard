"""端到端回答评测：BGE 检索 + 多跳 query decomposition。

对比已有 `answer_eval.json` 的 hash 选择性路由：
- 对比题：BGE 混合 + CE RRF；
- 多跳题：规则拆分 + BGE 混合 + RRF，再用 CE 给证据打分；
- 事实 / 无答案题：BGE 混合 + 同义词 Top-5。
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from bm25 import BM25Index  # noqa: E402
from comparison_retrieval import retrieve_per_contract  # noqa: E402
from cross_encoder_rerank import CrossEncoderReranker  # noqa: E402
from evaluate_answers import (  # noqa: E402
    OPERATING_THRESHOLD,
    THRESHOLDS,
    TYPE_LABELS,
    evaluate_threshold,
    pct,
    summarize,
)
from fusion import rrf_fuse  # noqa: E402
from hybrid import HybridIndex  # noqa: E402
from query_decomposition import decompose_query  # noqa: E402
from query_expansion import expand_query  # noqa: E402
from real_embeddings import BGEVectorIndex  # noqa: E402

DATA = ROOT / "data"
TOP_K = 5
CANDIDATE_DEPTH = 20
PER_QUERY_K = 3


def retrieve(question: dict, bge_hybrid: HybridIndex, reranker: CrossEncoderReranker):
    contract_ids = question["contract_ids"]
    query = question["question"]
    if question["type"] == "comparison" and len(contract_ids) == 2:
        return retrieve_per_contract(
            expand_query(query),
            query,
            contract_ids,
            lambda text, contract_id, depth: bge_hybrid.search(
                text, top_k=depth, contract_ids=[contract_id]
            ),
            reranker,
            candidate_depth=CANDIDATE_DEPTH,
            top_k=TOP_K,
        )

    if question["type"] == "multi_hop":
        aspects = decompose_query(query)
        if aspects:
            rankings = [
                bge_hybrid.search(
                    expand_query(aspect["query"]),
                    top_k=PER_QUERY_K,
                    contract_ids=contract_ids,
                )
                for aspect in aspects
            ]
            retrieved = rrf_fuse(rankings, k=60, top_k=TOP_K)
        else:
            retrieved = bge_hybrid.search(
                expand_query(query), top_k=TOP_K, contract_ids=contract_ids
            )
    else:
        retrieved = bge_hybrid.search(
            expand_query(query), top_k=TOP_K, contract_ids=contract_ids
        )
    ce_ranked = reranker.score(query, retrieved)
    return retrieved, {item["clause_id"]: item["ce_score"] for item in ce_ranked}


def main():
    started = time.perf_counter()
    bge_index = BGEVectorIndex(
        json.loads((DATA / "index_bge.json").read_text(encoding="utf-8"))
    )
    bm25_index = BM25Index(
        json.loads((DATA / "index_bm25.json").read_text(encoding="utf-8"))
    )
    bge_hybrid = HybridIndex(bge_index, bm25_index, rrf_k=60, candidate_depth=50)
    reranker = CrossEncoderReranker()
    questions = json.loads((DATA / "questions.json").read_text(encoding="utf-8"))

    cache = []
    for index, question in enumerate(questions, 1):
        retrieved, scores = retrieve(question, bge_hybrid, reranker)
        cache.append((question, retrieved, scores))
        if index % 20 == 0:
            print(f"BGE retrieve + CE {index}/{len(questions)}", flush=True)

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
                (summary["answered_rate"] + summary["refusal_rate"]) / 2, 4
            ),
        })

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
            if item["answerable"] and item["citations"]
            and not set(item["gold"]).issubset(item["citations"])
        ],
    }

    baseline = json.loads((DATA / "answer_eval.json").read_text(encoding="utf-8"))
    baseline_metrics = baseline["metrics"]
    baseline_by_type = baseline["by_type"]

    examples = {}
    for question_id in ("Q013", "Q057", "Q062", "Q081", "Q091"):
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

    runtime_seconds = round(time.perf_counter() - started, 1)
    output = {
        "config": {
            "retriever": "BGE hybrid + query decomposition",
            "embedding_model": bge_index.embedder.model_name,
            "operating_threshold": OPERATING_THRESHOLD,
            "runtime_seconds": runtime_seconds,
        },
        "metrics": metrics,
        "baseline_metrics": baseline_metrics,
        "by_type": by_type,
        "baseline_by_type": baseline_by_type,
        "threshold_sensitivity": sensitivity,
        "examples": examples,
        "per_question": results,
        "errors": errors,
    }
    (DATA / "answer_eval_bge.json").write_text(
        json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    def delta(key: str) -> str:
        return f"{(metrics[key] - baseline_metrics[key]) * 100:+.1f} pp"

    lines = [
        "# ContractGuard 回答评测：BGE + 多跳分解",
        "",
        "## 配置",
        "",
        f"- 检索：BGE `{bge_index.embedder.model_name}` + BM25 混合；",
        "- 对比题：CE + RRF；多跳题：规则拆分 + RRF；其余：混合 + 同义词 Top-5；",
        f"- 回答与拒答逻辑与 hash 版本一致，CE 阈值 {OPERATING_THRESHOLD}；",
        f"- 运行时间：{runtime_seconds} 秒（CPU）。",
        "",
        "## 主结果对比",
        "",
        "| 指标 | hash 选择性路由 | BGE + 分解 | Δ |",
        "|---|---:|---:|---:|",
    ]
    labels = {
        "answered_rate": "回答率",
        "false_refusals": "误拒数",
        "citation_precision": "引用准确率",
        "citation_recall": "引用召回率",
        "citation_recall_all": "引用召回率（端到端）",
        "fact_coverage": "关键事实覆盖率",
        "grounded_rate": "引用可溯源率",
        "refusal_rate": "无答案正确拒答率",
        "wrong_unanswerable": "无答案误答数",
    }
    for key, label in labels.items():
        before = baseline_metrics[key]
        after = metrics[key]
        if key in ("false_refusals", "wrong_unanswerable"):
            lines.append(f"| {label} | {before} | {after} | {after - before:+d} |")
        else:
            lines.append(
                f"| {label} | {pct(before)} | {pct(after)} | {delta(key)} |"
            )

    lines.extend([
        "",
        "## 按问题类型",
        "",
        "| 类型 | 检索 | 引用准确率 | 引用召回率 | 关键事实覆盖率 |",
        "|---|---|---:|---:|---:|",
    ])
    for question_type in ("factoid", "comparison", "multi_hop"):
        before = baseline_by_type[question_type]
        after = by_type[question_type]
        lines.append(
            f"| {TYPE_LABELS[question_type]} | hash | {pct(before['citation_precision'])} | "
            f"{pct(before['citation_recall'])} | {pct(before['fact_coverage'])} |"
        )
        lines.append(
            f"| {TYPE_LABELS[question_type]} | BGE + 分解 | {pct(after['citation_precision'])} | "
            f"{pct(after['citation_recall'])} | {pct(after['fact_coverage'])} |"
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
        + ("：" + "；".join(item["id"] for item in errors["false_refusals"])
           if errors["false_refusals"] else ""),
        f"- 无答案误答：{len(errors['wrong_unanswerable'])} 条"
        + ("：" + "；".join(item["id"] for item in errors["wrong_unanswerable"])
           if errors["wrong_unanswerable"] else ""),
        f"- 引用未覆盖全部 gold：{len(errors['citation_misses'])} 条"
        + ("：" + "；".join(item["id"] for item in errors["citation_misses"])
           if errors["citation_misses"] else ""),
        "",
        "## 结论",
        "",
        f"- 多跳引用召回率：hash {pct(baseline_by_type['multi_hop']['citation_recall'])} → "
        f"BGE + 分解 {pct(by_type['multi_hop']['citation_recall'])}；",
        f"- 多跳关键事实覆盖率：hash {pct(baseline_by_type['multi_hop']['fact_coverage'])} → "
        f"BGE + 分解 {pct(by_type['multi_hop']['fact_coverage'])}；",
        f"- 整体引用召回率：hash {pct(baseline_metrics['citation_recall'])} → "
        f"BGE + 分解 {pct(metrics['citation_recall'])}；",
        "- 检索提升不保证回答一定变好：回答器仍依赖 CE 选证据和规则槽位，需结合错误分析看。",
        "",
    ])
    (DATA / "answer_eval_bge.md").write_text("\n".join(lines), encoding="utf-8")

    print(json.dumps({
        "metrics": metrics,
        "baseline_metrics": baseline_metrics,
        "multi_hop": {
            "hash": baseline_by_type["multi_hop"],
            "bge": by_type["multi_hop"],
        },
        "errors": {
            "false_refusals": len(errors["false_refusals"]),
            "wrong_unanswerable": len(errors["wrong_unanswerable"]),
            "citation_misses": len(errors["citation_misses"]),
        },
        "runtime_seconds": runtime_seconds,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
