"""对比 hash embedding 与 BGE 真实 embedding。

覆盖：
- 原始 90 条可回答问题：scoped / global；
- 30 条改写问题：scoped；
- 纯向量与混合检索；
- 索引大小与单次查询延迟。
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from bm25 import BM25Index  # noqa: E402
from hybrid import HybridIndex  # noqa: E402
from query_expansion import expand_query  # noqa: E402
from real_embeddings import BGEVectorIndex  # noqa: E402
from retrieval import VectorIndex, aggregate, score_retrieval  # noqa: E402

DATA = ROOT / "data"
TOP_K = 5
METHODS = (
    "hash_vector",
    "bge_vector",
    "hash_hybrid",
    "bge_hybrid",
    "hash_hybrid_syn",
    "bge_hybrid_syn",
)
METHOD_LABELS = {
    "hash_vector": "hash 纯向量",
    "bge_vector": "BGE 纯向量",
    "hash_hybrid": "hash 混合",
    "bge_hybrid": "BGE 混合",
    "hash_hybrid_syn": "hash 混合 + 同义词",
    "bge_hybrid_syn": "BGE 混合 + 同义词",
}
TYPE_LABELS = {
    "factoid": "事实型",
    "comparison": "对比型",
    "multi_hop": "多跳型",
}


def pct(value: float) -> str:
    return f"{value * 100:.1f}%"


def main():
    hash_index = VectorIndex(
        json.loads((DATA / "index_hash.json").read_text(encoding="utf-8"))
    )
    bge_index = BGEVectorIndex(
        json.loads((DATA / "index_bge.json").read_text(encoding="utf-8"))
    )
    bm25_index = BM25Index(
        json.loads((DATA / "index_bm25.json").read_text(encoding="utf-8"))
    )
    hash_hybrid = HybridIndex(hash_index, bm25_index, rrf_k=60, candidate_depth=50)
    bge_hybrid = HybridIndex(bge_index, bm25_index, rrf_k=60, candidate_depth=50)

    def search(method: str, text: str, contract_ids: list[str] | None) -> list[dict]:
        expanded = expand_query(text)
        if method == "hash_vector":
            return hash_index.search(text, top_k=TOP_K, contract_ids=contract_ids)
        if method == "bge_vector":
            return bge_index.search(text, top_k=TOP_K, contract_ids=contract_ids)
        if method == "hash_hybrid":
            return hash_hybrid.search(text, top_k=TOP_K, contract_ids=contract_ids)
        if method == "bge_hybrid":
            return bge_hybrid.search(text, top_k=TOP_K, contract_ids=contract_ids)
        if method == "hash_hybrid_syn":
            return hash_hybrid.search(expanded, top_k=TOP_K, contract_ids=contract_ids)
        if method == "bge_hybrid_syn":
            return bge_hybrid.search(expanded, top_k=TOP_K, contract_ids=contract_ids)
        raise ValueError(method)

    def evaluate(items: list[dict], mode: str) -> dict:
        metrics = {}
        per_question = {}
        for method in METHODS:
            results = []
            for item in items:
                contract_ids = item["contract_ids"] if mode == "scoped" else None
                retrieved = search(method, item["question"], contract_ids)
                scored = score_retrieval(retrieved, item["gold_clause_ids"])
                results.append({
                    "id": item.get("source_id", item["id"]),
                    "type": item["type"],
                    "question": item["question"],
                    "gold": item["gold_clause_ids"],
                    "top_k": [hit["clause_id"] for hit in retrieved],
                    **scored,
                })
            metrics[method] = aggregate(results)
            per_question[method] = results
        return {"metrics": metrics, "per_question": per_question}

    questions = json.loads((DATA / "questions.json").read_text(encoding="utf-8"))
    answerable = [item for item in questions if item["answerable"]]
    paraphrases = json.loads(
        (DATA / "questions_paraphrase.json").read_text(encoding="utf-8")
    )

    original_scoped = evaluate(answerable, "scoped")
    original_global = evaluate(answerable, "global")
    paraphrase_scoped = evaluate(paraphrases, "scoped")

    paraphrase_by_type = {}
    for method in METHODS:
        paraphrase_by_type[method] = {}
        for question_type in ("factoid", "comparison", "multi_hop"):
            results = [
                item for item in paraphrase_scoped["per_question"][method]
                if item["type"] == question_type
            ]
            paraphrase_by_type[method][question_type] = aggregate(results)

    def latency(index, label: str) -> dict:
        sample = answerable[:30]
        index.search(sample[0]["question"], top_k=TOP_K, contract_ids=sample[0]["contract_ids"])
        started = time.perf_counter()
        for item in sample:
            index.search(item["question"], top_k=TOP_K, contract_ids=item["contract_ids"])
        elapsed = time.perf_counter() - started
        return {
            "label": label,
            "queries": len(sample),
            "avg_ms": round(elapsed / len(sample) * 1000, 2),
        }

    latencies = [
        latency(hash_hybrid, "hash 混合"),
        latency(bge_hybrid, "BGE 混合"),
    ]
    sizes = {
        "hash_index_mb": round((DATA / "index_hash.json").stat().st_size / 1024 / 1024, 2),
        "bge_index_mb": round((DATA / "index_bge.json").stat().st_size / 1024 / 1024, 2),
    }

    def compare_rows(before: dict, after: dict) -> dict:
        return {
            "recall_at_5_any": round(
                after["recall_at_5_any"] - before["recall_at_5_any"], 4
            ),
            "recall_at_5_all": round(
                after["recall_at_5_all"] - before["recall_at_5_all"], 4
            ),
            "mrr": round(after["mrr"] - before["mrr"], 4),
            "gold_coverage_at_5": round(
                after["gold_coverage_at_5"] - before["gold_coverage_at_5"], 4
            ),
        }

    deltas = {
        "original_scoped_bge_vs_hash": compare_rows(
            original_scoped["metrics"]["hash_hybrid"],
            original_scoped["metrics"]["bge_hybrid"],
        ),
        "original_global_bge_vs_hash": compare_rows(
            original_global["metrics"]["hash_hybrid"],
            original_global["metrics"]["bge_hybrid"],
        ),
        "paraphrase_bge_vs_hash": compare_rows(
            paraphrase_scoped["metrics"]["hash_hybrid_syn"],
            paraphrase_scoped["metrics"]["bge_hybrid_syn"],
        ),
    }

    examples = {}
    for source_id in ("Q013", "Q057", "Q082"):
        item = next(
            (row for row in paraphrases if row["source_id"] == source_id), None
        )
        if not item:
            continue
        examples[source_id] = {
            "question": item["question"],
            "gold": item["gold_clause_ids"],
            "results": {
                method: next(
                    row for row in paraphrase_scoped["per_question"][method]
                    if row["id"] == source_id
                )
                for method in ("hash_hybrid_syn", "bge_hybrid_syn")
            },
        }

    output = {
        "config": {
            "bge_model": bge_index.embedder.model_name,
            "bge_dim": bge_index.embedder.dim,
            "hash_dim": hash_index.config["dim"],
            "top_k": TOP_K,
            "methods": list(METHODS),
            "answerable_questions": len(answerable),
            "paraphrase_questions": len(paraphrases),
        },
        "original_scoped": original_scoped,
        "original_global": original_global,
        "paraphrase_scoped": paraphrase_scoped,
        "paraphrase_by_type": paraphrase_by_type,
        "deltas": deltas,
        "latency": latencies,
        "sizes": sizes,
        "examples": examples,
    }
    (DATA / "bge_eval.json").write_text(
        json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    lines = [
        "# ContractGuard 真实 Embedding 对比：hash vs BGE",
        "",
        "## 配置",
        "",
        "- hash：1024 维字符 n-gram，零依赖；",
        f"- BGE：`{bge_index.embedder.model_name}`，{bge_index.embedder.dim} 维，"
        "查询侧加中文检索指令；",
        f"- 索引：360 条条款；Top-K={TOP_K}；",
        f"- 原始问题：{len(answerable)} 条可回答；改写问题：{len(paraphrases)} 条；",
        "- scoped：只在问题引用的合同内检索；global：全部条款检索。",
        "",
        "## 原始问题（scoped）",
        "",
        "| 方法 | Recall@5(any) | Recall@5(all) | MRR | Gold coverage@5 |",
        "|---|---:|---:|---:|---:|",
    ]
    for method in METHODS:
        item = original_scoped["metrics"][method]
        lines.append(
            f"| {METHOD_LABELS[method]} | {pct(item['recall_at_5_any'])} | "
            f"{pct(item['recall_at_5_all'])} | {item['mrr']:.4f} | "
            f"{pct(item['gold_coverage_at_5'])} |"
        )

    lines.extend([
        "",
        "## 原始问题（global）",
        "",
        "| 方法 | Recall@5(any) | Recall@5(all) | MRR | Gold coverage@5 |",
        "|---|---:|---:|---:|---:|",
    ])
    for method in METHODS:
        item = original_global["metrics"][method]
        lines.append(
            f"| {METHOD_LABELS[method]} | {pct(item['recall_at_5_any'])} | "
            f"{pct(item['recall_at_5_all'])} | {item['mrr']:.4f} | "
            f"{pct(item['gold_coverage_at_5'])} |"
        )

    lines.extend([
        "",
        "## 改写问题（scoped）",
        "",
        "| 方法 | Recall@5(any) | Recall@5(all) | MRR | Gold coverage@5 |",
        "|---|---:|---:|---:|---:|",
    ])
    for method in METHODS:
        item = paraphrase_scoped["metrics"][method]
        lines.append(
            f"| {METHOD_LABELS[method]} | {pct(item['recall_at_5_any'])} | "
            f"{pct(item['recall_at_5_all'])} | {item['mrr']:.4f} | "
            f"{pct(item['gold_coverage_at_5'])} |"
        )

    lines.extend([
        "",
        "## 改写问题按类型（BGE 混合 + 同义词）",
        "",
        "| 类型 | Recall@5(any) | Recall@5(all) | MRR | Gold coverage@5 |",
        "|---|---:|---:|---:|---:|",
    ])
    for question_type in ("factoid", "comparison", "multi_hop"):
        item = paraphrase_by_type["bge_hybrid_syn"][question_type]
        lines.append(
            f"| {TYPE_LABELS[question_type]} | {pct(item['recall_at_5_any'])} | "
            f"{pct(item['recall_at_5_all'])} | {item['mrr']:.4f} | "
            f"{pct(item['gold_coverage_at_5'])} |"
        )

    lines.extend([
        "",
        "## 成本",
        "",
        "| 项目 | hash | BGE |",
        "|---|---:|---:|",
        f"| 索引大小 | {sizes['hash_index_mb']} MB | {sizes['bge_index_mb']} MB |",
        f"| 平均查询延迟 | {latencies[0]['avg_ms']} ms | {latencies[1]['avg_ms']} ms |",
        "",
        "## 示例",
        "",
    ])
    for source_id, item in examples.items():
        lines.extend([
            f"### {source_id}",
            "",
            f"- 改写：{item['question']}",
            f"- gold：{', '.join(item['gold'])}",
            "",
            "| 方法 | Recall@5(all) | gold 排名 | top5 |",
            "|---|---:|---:|---|",
        ])
        for method, result in item["results"].items():
            lines.append(
                f"| {METHOD_LABELS[method]} | "
                f"{'是' if result['recall_all'] else '否'} | "
                f"{result['first_relevant_rank'] or '-'} | "
                f"{', '.join(result['top_k'])} |"
            )
        lines.append("")

    scoped_delta = deltas["original_scoped_bge_vs_hash"]["recall_at_5_all"] * 100
    global_delta = deltas["original_global_bge_vs_hash"]["recall_at_5_all"] * 100
    paraphrase_delta = deltas["paraphrase_bge_vs_hash"]["recall_at_5_all"] * 100
    lines.extend([
        "## 结论",
        "",
        f"- 原始 scoped：BGE 混合相对 hash 混合 Recall@5(all) 变化 {scoped_delta:+.1f} pp；",
        f"- 原始 global：变化 {global_delta:+.1f} pp；",
        f"- 改写 scoped：变化 {paraphrase_delta:+.1f} pp；",
        f"- 代价：BGE 索引 {sizes['bge_index_mb']} MB，平均查询延迟 "
        f"{latencies[1]['avg_ms']} ms（hash 为 {latencies[0]['avg_ms']} ms）；",
        "- 结论以实测为准；如果 BGE 只在改写集提升，说明它补的是语义泛化，而不是原题里的标题词匹配。",
        "",
    ])
    (DATA / "bge_eval.md").write_text("\n".join(lines), encoding="utf-8")

    print(json.dumps({
        "original_scoped": {
            method: original_scoped["metrics"][method]["recall_at_5_all"]
            for method in METHODS
        },
        "original_global": {
            method: original_global["metrics"][method]["recall_at_5_all"]
            for method in METHODS
        },
        "paraphrase": {
            method: paraphrase_scoped["metrics"][method]["recall_at_5_all"]
            for method in METHODS
        },
        "deltas": deltas,
        "latency": latencies,
        "sizes": sizes,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
