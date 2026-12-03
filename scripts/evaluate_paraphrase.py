"""对比原始问题与改写问题的检索表现，量化词法捷径。

同一批 30 条 gold 条款、同一套索引，只改问法：
- 原始问题复用条款标题词；
- 改写问题去掉标题词，换成业务口语。
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from bm25 import BM25Index  # noqa: E402
from cross_encoder_rerank import CrossEncoderReranker  # noqa: E402
from fusion import rrf_fuse  # noqa: E402
from hybrid import HybridIndex  # noqa: E402
from query_expansion import expand_query  # noqa: E402
from retrieval import VectorIndex, aggregate, score_retrieval  # noqa: E402

DATA = ROOT / "data"
TOP_K = 5
CANDIDATE_DEPTH = 20
METHODS = ("bm25", "bm25_syn", "hybrid", "hybrid_syn", "selective")
METHOD_LABELS = {
    "bm25": "BM25",
    "bm25_syn": "BM25 + 同义词",
    "hybrid": "混合 RRF",
    "hybrid_syn": "混合 + 同义词",
    "selective": "选择性路由（CE）",
}
TYPE_LABELS = {
    "factoid": "事实型",
    "comparison": "对比型",
    "multi_hop": "多跳型",
}


def pct(value: float) -> str:
    return f"{value * 100:.1f}%"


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

    originals = {
        item["id"]: item
        for item in json.loads((DATA / "questions.json").read_text(encoding="utf-8"))
    }
    paraphrases = json.loads(
        (DATA / "questions_paraphrase.json").read_text(encoding="utf-8")
    )

    def search(method: str, item: dict, text: str) -> list[dict]:
        contract_ids = item["contract_ids"]
        if method == "bm25":
            return bm25_index.search(text, top_k=TOP_K, contract_ids=contract_ids)
        if method == "bm25_syn":
            return bm25_index.search(
                expand_query(text), top_k=TOP_K, contract_ids=contract_ids
            )
        if method == "hybrid":
            return hybrid_index.search(text, top_k=TOP_K, contract_ids=contract_ids)
        if method == "hybrid_syn":
            return hybrid_index.search(
                expand_query(text), top_k=TOP_K, contract_ids=contract_ids
            )
        if method == "selective":
            if item["type"] == "comparison":
                candidates = hybrid_index.search(
                    expand_query(text),
                    top_k=CANDIDATE_DEPTH,
                    contract_ids=contract_ids,
                )
                ce_ranked = reranker.score(text, candidates)
                return rrf_fuse([candidates, ce_ranked], k=60, top_k=TOP_K)
            return hybrid_index.search(
                expand_query(text), top_k=TOP_K, contract_ids=contract_ids
            )
        raise ValueError(method)

    def evaluate(items: list[dict], text_field: str) -> dict:
        metrics = {}
        per_question = {}
        for method in METHODS:
            results = []
            for item in items:
                retrieved = search(method, item, item[text_field])
                scored = score_retrieval(retrieved, item["gold_clause_ids"])
                results.append({
                    "id": item["id"],
                    "source_id": item.get("source_id", item["id"]),
                    "type": item["type"],
                    "question": item[text_field],
                    "gold": item["gold_clause_ids"],
                    "top_k": [hit["clause_id"] for hit in retrieved],
                    **scored,
                })
            metrics[method] = aggregate(results)
            per_question[method] = results
        return {"metrics": metrics, "per_question": per_question}

    original_items = [originals[item["source_id"]] for item in paraphrases]
    original_eval = evaluate(original_items, "question")
    paraphrase_eval = evaluate(paraphrases, "question")

    deltas = {}
    for method in METHODS:
        before = original_eval["metrics"][method]
        after = paraphrase_eval["metrics"][method]
        deltas[method] = {
            "recall_at_5_any": round(after["recall_at_5_any"] - before["recall_at_5_any"], 4),
            "recall_at_5_all": round(after["recall_at_5_all"] - before["recall_at_5_all"], 4),
            "mrr": round(after["mrr"] - before["mrr"], 4),
            "gold_coverage_at_5": round(
                after["gold_coverage_at_5"] - before["gold_coverage_at_5"], 4
            ),
        }

    by_type = {}
    for method in ("bm25_syn", "hybrid_syn", "selective"):
        by_type[method] = {}
        for question_type in ("factoid", "comparison", "multi_hop"):
            before = [
                item for item in original_eval["per_question"][method]
                if item["type"] == question_type
            ]
            after = [
                item for item in paraphrase_eval["per_question"][method]
                if item["type"] == question_type
            ]
            by_type[method][question_type] = {
                "original": aggregate(before),
                "paraphrase": aggregate(after),
            }

    regressions = []
    for method in METHODS:
        before = {
            item["source_id"]: item
            for item in original_eval["per_question"][method]
        }
        for item in paraphrase_eval["per_question"][method]:
            original = before[item["source_id"]]
            if original["recall_all"] and not item["recall_all"]:
                regressions.append({
                    "method": method,
                    "id": item["source_id"],
                    "paraphrase_id": item["id"],
                    "question": item["question"],
                    "gold": item["gold"],
                    "original_top5": original["top_k"],
                    "paraphrase_top5": item["top_k"],
                })

    examples = {}
    for source_id in ("Q002", "Q013", "Q057"):
        paraphrase_item = next(
            item for item in paraphrases if item["source_id"] == source_id
        )
        examples[source_id] = {
            "original_question": paraphrase_item["original_question"],
            "paraphrase": paraphrase_item["question"],
            "gold": paraphrase_item["gold_clause_ids"],
            "methods": {
                method: next(
                    item for item in paraphrase_eval["per_question"][method]
                    if item["source_id"] == source_id
                )
                for method in ("bm25", "bm25_syn", "hybrid_syn", "selective")
            },
        }

    runtime_seconds = round(time.perf_counter() - started, 1)
    output = {
        "config": {
            "questions": len(paraphrases),
            "by_type": {
                "factoid": 10,
                "comparison": 10,
                "multi_hop": 10,
            },
            "top_k": TOP_K,
            "cross_encoder": reranker.model_name,
            "runtime_seconds": runtime_seconds,
        },
        "original": {
            "metrics": original_eval["metrics"],
            "per_question": original_eval["per_question"],
        },
        "paraphrase": {
            "metrics": paraphrase_eval["metrics"],
            "per_question": paraphrase_eval["per_question"],
        },
        "deltas": deltas,
        "by_type": by_type,
        "regressions": regressions,
        "examples": examples,
    }
    (DATA / "paraphrase_eval.json").write_text(
        json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    lines = [
        "# ContractGuard 改写题集评测",
        "",
        "## 配置",
        "",
        f"- {len(paraphrases)} 条改写问题：事实型 / 对比型 / 多跳型各 10 条；",
        "- 保留原 gold 条款，只去掉条款标题词、改成业务口语；",
        "- scoped 检索，同一套 360 条条款索引；",
        "- 选择性路由：对比题走 CE+RRF，其余走混合+同义词；",
        f"- 运行时间：{runtime_seconds} 秒（CPU）。",
        "",
        "## 主结果",
        "",
        "| 方法 | 原题 Recall@5(all) | 改写 Recall@5(all) | Δ | 原题 MRR | 改写 MRR | Δ |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for method in METHODS:
        before = original_eval["metrics"][method]
        after = paraphrase_eval["metrics"][method]
        delta = deltas[method]
        lines.append(
            f"| {METHOD_LABELS[method]} | {pct(before['recall_at_5_all'])} | "
            f"{pct(after['recall_at_5_all'])} | {delta['recall_at_5_all'] * 100:+.1f} pp | "
            f"{before['mrr']:.4f} | {after['mrr']:.4f} | {delta['mrr']:+.4f} |"
        )

    lines.extend([
        "",
        "## 按问题类型",
        "",
        "| 方法 | 类型 | 原题 Recall@5(all) | 改写 Recall@5(all) | 原题 MRR | 改写 MRR |",
        "|---|---|---:|---:|---:|---:|",
    ])
    for method in ("bm25_syn", "hybrid_syn", "selective"):
        for question_type in ("factoid", "comparison", "multi_hop"):
            item = by_type[method][question_type]
            lines.append(
                f"| {METHOD_LABELS[method]} | {TYPE_LABELS[question_type]} | "
                f"{pct(item['original']['recall_at_5_all'])} | "
                f"{pct(item['paraphrase']['recall_at_5_all'])} | "
                f"{item['original']['mrr']:.4f} | {item['paraphrase']['mrr']:.4f} |"
            )

    lines.extend([
        "",
        "## 改写后失效的问题",
        "",
        "| 方法 | 原问题 | 改写 | gold | 改写 top5 |",
        "|---|---|---|---|---|",
    ])
    if regressions:
        for item in regressions:
            lines.append(
                f"| {METHOD_LABELS[item['method']]} | {item['id']} | {item['question']} | "
                f"{', '.join(item['gold'])} | {', '.join(item['paraphrase_top5'])} |"
            )
    else:
        lines.append("| - | - | - | - | 无 |")

    lines.extend(["", "## 示例", ""])
    for source_id, item in examples.items():
        lines.extend([
            f"### {source_id}",
            "",
            f"- 原问题：{item['original_question']}",
            f"- 改写：{item['paraphrase']}",
            f"- gold：{', '.join(item['gold'])}",
            "",
            "| 方法 | Recall@5(all) | gold 排名 | top5 |",
            "|---|---:|---:|---|",
        ])
        for method, result in item["methods"].items():
            rank = result["first_relevant_rank"] or "-"
            lines.append(
                f"| {METHOD_LABELS[method]} | "
                f"{'是' if result['recall_all'] else '否'} | {rank} | "
                f"{', '.join(result['top_k'])} |"
            )
        lines.append("")

    lines.extend([
        "## 结论",
        "",
    ])
    bm25_delta = deltas["bm25_syn"]["recall_at_5_all"] * 100
    hybrid_delta = deltas["hybrid_syn"]["recall_at_5_all"] * 100
    selective_delta = deltas["selective"]["recall_at_5_all"] * 100
    lines.extend([
        f"- BM25+同义词在改写集上 Recall@5(all) 变化 {bm25_delta:+.1f} pp，"
        f"混合+同义词 {hybrid_delta:+.1f} pp，选择性路由 {selective_delta:+.1f} pp；",
        "- 原题高分有一部分来自问题复用了条款标题词，改写集给出了更接近真实用户问法的估计；",
        "- 改写集规模只有 30 条，结论用于方向判断，不替代更大规模的人工评测。",
        "",
    ])
    (DATA / "paraphrase_eval.md").write_text("\n".join(lines), encoding="utf-8")

    print(json.dumps({
        "original": {
            method: original_eval["metrics"][method]["recall_at_5_all"]
            for method in METHODS
        },
        "paraphrase": {
            method: paraphrase_eval["metrics"][method]["recall_at_5_all"]
            for method in METHODS
        },
        "deltas": {method: deltas[method]["recall_at_5_all"] for method in METHODS},
        "regressions": len(regressions),
        "runtime_seconds": runtime_seconds,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
