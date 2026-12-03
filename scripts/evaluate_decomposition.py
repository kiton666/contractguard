"""评测多跳 query decomposition。

对比：
- 不拆分的 hash / BGE 混合检索；
- 规则拆分 + 每个方面拼条款标题 + RRF；
- 原始多跳题与改写多跳题。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from bm25 import BM25Index  # noqa: E402
from fusion import rrf_fuse  # noqa: E402
from hybrid import HybridIndex  # noqa: E402
from query_decomposition import decompose_query  # noqa: E402
from query_expansion import expand_query  # noqa: E402
from real_embeddings import BGEVectorIndex  # noqa: E402
from retrieval import VectorIndex, aggregate, score_retrieval  # noqa: E402

DATA = ROOT / "data"
TOP_K = 5
PER_QUERY_K = 3
METHODS = (
    "hash_hybrid_syn",
    "bge_vector",
    "bge_hybrid_syn",
    "decomposed_hash",
    "decomposed_bge",
    "decomposed_bge_vector",
)
METHOD_LABELS = {
    "hash_hybrid_syn": "hash 混合 + 同义词",
    "bge_vector": "BGE 纯向量",
    "bge_hybrid_syn": "BGE 混合 + 同义词",
    "decomposed_hash": "拆分 + hash 混合",
    "decomposed_bge": "拆分 + BGE 混合",
    "decomposed_bge_vector": "拆分 + BGE 纯向量",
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

    def decompose_rank(
        index, question: str, contract_ids: list[str], expanded: bool
    ) -> tuple[list[dict], list[dict]]:
        aspects = decompose_query(question)
        if not aspects:
            query = expand_query(question) if expanded else question
            return index.search(query, top_k=TOP_K, contract_ids=contract_ids), []
        rankings = [
            index.search(
                expand_query(aspect["query"]) if expanded else aspect["query"],
                top_k=PER_QUERY_K,
                contract_ids=contract_ids,
            )
            for aspect in aspects
        ]
        return rrf_fuse(rankings, k=60, top_k=TOP_K), aspects

    def search(
        method: str, question: str, contract_ids: list[str]
    ) -> tuple[list[dict], list[dict]]:
        if method == "hash_hybrid_syn":
            return hash_hybrid.search(
                expand_query(question), top_k=TOP_K, contract_ids=contract_ids
            ), []
        if method == "bge_vector":
            return bge_index.search(
                question, top_k=TOP_K, contract_ids=contract_ids
            ), []
        if method == "bge_hybrid_syn":
            return bge_hybrid.search(
                expand_query(question), top_k=TOP_K, contract_ids=contract_ids
            ), []
        if method == "decomposed_hash":
            return decompose_rank(hash_hybrid, question, contract_ids, True)
        if method == "decomposed_bge":
            return decompose_rank(bge_hybrid, question, contract_ids, True)
        if method == "decomposed_bge_vector":
            return decompose_rank(bge_index, question, contract_ids, False)
        raise ValueError(method)

    def evaluate(items: list[dict]) -> dict:
        metrics = {}
        per_question = {}
        for method in METHODS:
            results = []
            for item in items:
                retrieved, aspects = search(
                    method, item["question"], item["contract_ids"]
                )
                scored = score_retrieval(retrieved, item["gold_clause_ids"])
                results.append({
                    "id": item.get("source_id", item["id"]),
                    "type": item["type"],
                    "question": item["question"],
                    "gold": item["gold_clause_ids"],
                    "aspects": [aspect["aspect"] for aspect in aspects],
                    "headings": [aspect["heading"] for aspect in aspects],
                    "top_k": [hit["clause_id"] for hit in retrieved],
                    **scored,
                })
            metrics[method] = aggregate(results)
            per_question[method] = results
        return {"metrics": metrics, "per_question": per_question}

    questions = json.loads((DATA / "questions.json").read_text(encoding="utf-8"))
    paraphrases = json.loads(
        (DATA / "questions_paraphrase.json").read_text(encoding="utf-8")
    )
    original_multi = [
        item for item in questions
        if item["answerable"] and item["type"] == "multi_hop"
    ]
    paraphrase_multi = [
        item for item in paraphrases if item["type"] == "multi_hop"
    ]

    original_eval = evaluate(original_multi)
    paraphrase_multi_eval = evaluate(paraphrase_multi)
    paraphrase_all_eval = evaluate(paraphrases)

    def delta(before: dict, after: dict) -> dict:
        return {
            "recall_at_5_all": round(
                after["recall_at_5_all"] - before["recall_at_5_all"], 4
            ),
            "mrr": round(after["mrr"] - before["mrr"], 4),
            "gold_coverage_at_5": round(
                after["gold_coverage_at_5"] - before["gold_coverage_at_5"], 4
            ),
        }

    deltas = {
        "original_decomposed_bge_vs_baseline": delta(
            original_eval["metrics"]["bge_hybrid_syn"],
            original_eval["metrics"]["decomposed_bge"],
        ),
        "paraphrase_decomposed_bge_vs_baseline": delta(
            paraphrase_multi_eval["metrics"]["bge_hybrid_syn"],
            paraphrase_multi_eval["metrics"]["decomposed_bge"],
        ),
        "paraphrase_decomposed_bge_vector_vs_baseline": delta(
            paraphrase_multi_eval["metrics"]["bge_vector"],
            paraphrase_multi_eval["metrics"]["decomposed_bge_vector"],
        ),
    }

    examples = {}
    for source_id in ("Q062", "Q082"):
        item = next(
            (row for row in paraphrases if row["source_id"] == source_id), None
        )
        if item:
            examples[source_id] = {
                "question": item["question"],
                "gold": item["gold_clause_ids"],
                "aspects": decompose_query(item["question"]),
                "results": {
                    method: next(
                        row for row in paraphrase_multi_eval["per_question"][method]
                        if row["id"] == source_id
                    )
                    for method in METHODS
                },
            }

    output = {
        "config": {
            "top_k": TOP_K,
            "per_query_k": PER_QUERY_K,
            "rrf_k": 60,
            "original_multi_hop": len(original_multi),
            "paraphrase_multi_hop": len(paraphrase_multi),
            "paraphrase_all": len(paraphrases),
        },
        "original_multi_hop": original_eval,
        "paraphrase_multi_hop": paraphrase_multi_eval,
        "paraphrase_all": paraphrase_all_eval,
        "deltas": deltas,
        "examples": examples,
    }
    (DATA / "decomposition_eval.json").write_text(
        json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    lines = [
        "# ContractGuard 多跳 Query Decomposition 评测",
        "",
        "## 配置",
        "",
        "- 规则识别问题中的多个方面（如自动续约 / 租赁期限 / 租金）；",
        "- 每个方面拼上对应条款标题作为子查询，各取 Top-3，再做 RRF（k=60）；",
        "- 子查询同样做领域同义词扩展；最终 Top-5；",
        f"- 原始多跳题 {len(original_multi)} 条，改写多跳题 {len(paraphrase_multi)} 条。",
        "",
        "## 原始多跳题",
        "",
        "| 方法 | Recall@5(any) | Recall@5(all) | MRR | Gold coverage@5 |",
        "|---|---:|---:|---:|---:|",
    ]
    for method in METHODS:
        item = original_eval["metrics"][method]
        lines.append(
            f"| {METHOD_LABELS[method]} | {pct(item['recall_at_5_any'])} | "
            f"{pct(item['recall_at_5_all'])} | {item['mrr']:.4f} | "
            f"{pct(item['gold_coverage_at_5'])} |"
        )

    lines.extend([
        "",
        "## 改写多跳题",
        "",
        "| 方法 | Recall@5(any) | Recall@5(all) | MRR | Gold coverage@5 |",
        "|---|---:|---:|---:|---:|",
    ])
    for method in METHODS:
        item = paraphrase_multi_eval["metrics"][method]
        lines.append(
            f"| {METHOD_LABELS[method]} | {pct(item['recall_at_5_any'])} | "
            f"{pct(item['recall_at_5_all'])} | {item['mrr']:.4f} | "
            f"{pct(item['gold_coverage_at_5'])} |"
        )

    lines.extend([
        "",
        "## 改写全部 30 条",
        "",
        "| 方法 | Recall@5(all) | MRR | Gold coverage@5 |",
        "|---|---:|---:|---:|",
    ])
    for method in METHODS:
        item = paraphrase_all_eval["metrics"][method]
        lines.append(
            f"| {METHOD_LABELS[method]} | {pct(item['recall_at_5_all'])} | "
            f"{item['mrr']:.4f} | {pct(item['gold_coverage_at_5'])} |"
        )

    lines.extend(["", "## 示例", ""])
    for source_id, item in examples.items():
        lines.extend([
            f"### {source_id}",
            "",
            f"- 问题：{item['question']}",
            f"- gold：{', '.join(item['gold'])}",
            f"- 识别到的方面：{', '.join(aspect['aspect'] for aspect in item['aspects']) or '无'}",
            "",
            "| 方法 | Recall@5(all) | 首个相关排名 | top5 |",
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

    original_delta = deltas["original_decomposed_bge_vs_baseline"]
    paraphrase_delta = deltas["paraphrase_decomposed_bge_vs_baseline"]
    vector_delta = deltas["paraphrase_decomposed_bge_vector_vs_baseline"]
    lines.extend([
        "## 结论",
        "",
        f"- 原始多跳：拆分 + BGE 混合相对 BGE 混合 Recall@5(all) "
        f"{original_delta['recall_at_5_all'] * 100:+.1f} pp，MRR {original_delta['mrr']:+.4f}；",
        f"- 改写多跳：拆分 + BGE 混合相对 BGE 混合 Recall@5(all) "
        f"{paraphrase_delta['recall_at_5_all'] * 100:+.1f} pp，MRR {paraphrase_delta['mrr']:+.4f}；",
        f"- 改写多跳：拆分 + BGE 纯向量相对 BGE 纯向量 Recall@5(all) "
        f"{vector_delta['recall_at_5_all'] * 100:+.1f} pp；",
        "- 拆分规则依赖领域词表，跨领域迁移需要替换词表；没有用 LLM 做拆分，成本和延迟更低。",
        "",
    ])
    (DATA / "decomposition_eval.md").write_text("\n".join(lines), encoding="utf-8")

    print(json.dumps({
        "original_multi_hop": {
            method: original_eval["metrics"][method]["recall_at_5_all"]
            for method in METHODS
        },
        "paraphrase_multi_hop": {
            method: paraphrase_multi_eval["metrics"][method]["recall_at_5_all"]
            for method in METHODS
        },
        "paraphrase_all": {
            method: paraphrase_all_eval["metrics"][method]["recall_at_5_all"]
            for method in METHODS
        },
        "deltas": deltas,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
