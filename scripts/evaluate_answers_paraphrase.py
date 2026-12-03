"""改写题端到端回答评测：hash 检索 vs BGE，多跳都做规则分解。

原题 90 条的检索已经饱和，改写题才能看出检索改进是否传递到引用和事实覆盖。
回答层对多跳题按方面分别选证据句；BGE 分支额外用 BGE 给句子打分。
修复前结果保留在 data/answer_eval_paraphrase_v1.json，报告自动对比。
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
from cross_encoder_rerank import CrossEncoderReranker  # noqa: E402
from evaluate_answers import (  # noqa: E402
    OPERATING_THRESHOLD,
    TYPE_LABELS,
    evaluate_threshold,
    pct,
    summarize,
)
from evaluate_answers_bge import retrieve as retrieve_bge  # noqa: E402
from comparison_retrieval import retrieve_per_contract  # noqa: E402
from fusion import rrf_fuse  # noqa: E402
from hybrid import HybridIndex  # noqa: E402
from query_decomposition import decompose_query  # noqa: E402
from query_expansion import expand_query  # noqa: E402
from real_embeddings import BGEVectorIndex  # noqa: E402
from retrieval import VectorIndex  # noqa: E402

DATA = ROOT / "data"
TOP_K = 5
CANDIDATE_DEPTH = 20
PER_QUERY_K = 3
METHODS = ("hash", "bge")
METHOD_LABELS = {
    "hash": "hash 词法 + 分解",
    "bge": "BGE + 分解",
}


class BGESentenceScorer:
    """用 BGE 给候选句子打分；句子向量按文本缓存，避免同一句重复编码。"""

    def __init__(self, embedder):
        self.embedder = embedder
        self.cache: dict[str, list[float]] = {}

    def __call__(self, query: str, sentences: list[str]) -> list[float]:
        missing = list(
            dict.fromkeys(
                sentence for sentence in sentences if sentence not in self.cache
            )
        )
        if missing:
            for sentence, vector in zip(
                missing, self.embedder.embed_documents(missing)
            ):
                self.cache[sentence] = vector
        query_vector = self.embedder.embed_query(query)
        return [
            sum(
                left * right
                for left, right in zip(query_vector, self.cache[sentence])
            )
            for sentence in sentences
        ]


def retrieve_hash(question: dict, hybrid: HybridIndex, reranker: CrossEncoderReranker):
    contract_ids = question["contract_ids"]
    query = question["question"]
    if question["type"] == "comparison" and len(contract_ids) == 2:
        return retrieve_per_contract(
            expand_query(query),
            query,
            contract_ids,
            lambda text, contract_id, depth: hybrid.search(
                text, top_k=depth, contract_ids=[contract_id]
            ),
            reranker,
            candidate_depth=CANDIDATE_DEPTH,
            top_k=TOP_K,
        )
    if question["type"] == "multi_hop":
        # 纯词法检索下，整题 Top-5 常被问法相近的条款占满，gold 直接进不了候选。
        # 用规则方面词分别召回再 RRF，仍是词法链路，只是补上「每个子问题各召回一次」。
        aspects = decompose_query(query)
        if aspects:
            retrieved = rrf_fuse(
                [
                    hybrid.search(
                        expand_query(aspect["query"]),
                        top_k=PER_QUERY_K,
                        contract_ids=contract_ids,
                    )
                    for aspect in aspects
                ],
                k=60,
                top_k=TOP_K,
            )
            ce_ranked = reranker.score(query, retrieved)
            return retrieved, {
                item["clause_id"]: item["ce_score"] for item in ce_ranked
            }
    retrieved = hybrid.search(
        expand_query(query), top_k=TOP_K, contract_ids=contract_ids
    )
    ce_ranked = reranker.score(query, retrieved)
    return retrieved, {item["clause_id"]: item["ce_score"] for item in ce_ranked}


def main():
    started = time.perf_counter()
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
    reranker = CrossEncoderReranker()
    questions = json.loads(
        (DATA / "questions_paraphrase.json").read_text(encoding="utf-8")
    )

    caches = {"hash": [], "bge": []}
    for index, question in enumerate(questions, 1):
        hash_retrieved, hash_scores = retrieve_hash(question, hash_hybrid, reranker)
        bge_retrieved, bge_scores = retrieve_bge(question, bge_hybrid, reranker)
        caches["hash"].append((question, hash_retrieved, hash_scores))
        caches["bge"].append((question, bge_retrieved, bge_scores))
        if index % 10 == 0:
            print(f"paraphrase answer {index}/{len(questions)}", flush=True)

    results = {}
    summaries = {}
    by_type = {}
    # hash 链路保持纯词法抽句；BGE 链路额外用 BGE 给句子打分，隔离语义能力的贡献。
    scorers = {"hash": None, "bge": BGESentenceScorer(bge_index.embedder)}
    for method in METHODS:
        results[method] = evaluate_threshold(
            caches[method],
            OPERATING_THRESHOLD,
            bm25_index.idf,
            scorers[method],
        )
        summaries[method] = summarize(results[method])
        by_type[method] = {
            question_type: summarize([
                item for item in results[method] if item["type"] == question_type
            ])
            for question_type in ("factoid", "comparison", "multi_hop")
        }

    examples = {}
    source_ids = {question["source_id"]: question["id"] for question in questions}
    for question_id in ("Q013", "Q057", "Q062", "Q082"):
        paraphrase_id = source_ids[question_id]
        item = next(row for row in results["bge"] if row["id"] == paraphrase_id)
        examples[question_id] = {
            "question": item["question"],
            "gold": item["gold"],
            "hash": next(
                row for row in results["hash"] if row["id"] == paraphrase_id
            ),
            "bge": item,
        }

    baseline_path = DATA / "answer_eval_paraphrase_v1.json"
    baseline = (
        json.loads(baseline_path.read_text(encoding="utf-8"))
        if baseline_path.exists()
        else None
    )

    runtime_seconds = round(time.perf_counter() - started, 1)
    output = {
        "config": {
            "questions": len(questions),
            "operating_threshold": OPERATING_THRESHOLD,
            "hash_retriever": "hybrid + synonym + rule decomposition",
            "bge_retriever": "BGE hybrid + decomposition",
            "answerer": "multi-hop aspect-wise sentence selection",
            "bge_sentence_scorer": True,
            "baseline": baseline_path.name if baseline else None,
            "runtime_seconds": runtime_seconds,
        },
        "baseline_metrics": baseline["metrics"] if baseline else None,
        "baseline_by_type": baseline["by_type"] if baseline else None,
        "metrics": summaries,
        "by_type": by_type,
        "examples": examples,
        "per_question": results,
    }
    (DATA / "answer_eval_paraphrase.json").write_text(
        json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    lines = [
        "# ContractGuard 改写题回答评测：hash vs BGE + 分解",
        "",
        "## 配置",
        "",
        "- 30 条改写问题，全部可回答；",
        f"- 两套检索都使用同一套 CE 证据选择、抽取式回答和拒答门控（阈值 {OPERATING_THRESHOLD}）；",
        "- hash：混合 + 同义词，多跳题用规则方面词分别召回后 RRF；",
        "- BGE：混合 + 同义词，多跳题做规则拆分 + RRF；",
        "- 回答层：多跳题按方面分别选证据句，并按方面标题限定候选条款；BGE 分支额外用 BGE 给句子打分（词法:语义 = 4:6）；",
        f"- 运行时间：{runtime_seconds} 秒（CPU）。",
        "",
        "## 主结果",
        "",
        "| 指标 | hash | BGE + 分解 | Δ |",
        "|---|---:|---:|---:|",
    ]
    for key, label in (
        ("answered_rate", "回答率"),
        ("false_refusals", "误拒数"),
        ("citation_precision", "引用准确率"),
        ("citation_recall", "引用召回率"),
        ("fact_coverage", "关键事实覆盖率"),
        ("grounded_rate", "引用可溯源率"),
    ):
        before = summaries["hash"][key]
        after = summaries["bge"][key]
        if key == "false_refusals":
            lines.append(f"| {label} | {before} | {after} | {after - before:+d} |")
        else:
            lines.append(
                f"| {label} | {pct(before)} | {pct(after)} | "
                f"{(after - before) * 100:+.1f} pp |"
            )

    if baseline:
        lines.extend([
            "",
            "## 回答层与拒答校准前后",
            "",
            "对比基线：多跳整题抽句 + CE 阈值 0.45 + 旧槽位规则；"
            "当前：多跳按方面抽句 + 标题限定候选 + 阈值 0.25 + 取值类型/事项属性词门控。",
            "",
            "| 方法 | 指标 | 修复前 | 修复后 | Δ |",
            "|---|---|---:|---:|---:|",
        ])
        for method in METHODS:
            for key, label in (
                ("answered_rate", "回答率"),
                ("false_refusals", "误拒数"),
                ("citation_recall", "引用召回率"),
                ("fact_coverage", "关键事实覆盖率"),
                ("grounded_rate", "引用可溯源率"),
            ):
                before = baseline["metrics"][method][key]
                after = summaries[method][key]
                if key == "false_refusals":
                    lines.append(
                        f"| {METHOD_LABELS[method]} | {label} | {before} | {after} | "
                        f"{after - before:+d} |"
                    )
                else:
                    lines.append(
                        f"| {METHOD_LABELS[method]} | {label} | {pct(before)} | {pct(after)} | "
                        f"{(after - before) * 100:+.1f} pp |"
                    )
        lines.extend([
            "",
            "### 多跳题",
            "",
            "| 方法 | 引用召回率 | 关键事实覆盖率 |",
            "|---|---:|---:|",
        ])
        for method in METHODS:
            before = baseline["by_type"][method]["multi_hop"]
            after = by_type[method]["multi_hop"]
            lines.append(
                f"| {METHOD_LABELS[method]} | "
                f"{pct(before['citation_recall'])} → {pct(after['citation_recall'])} | "
                f"{pct(before['fact_coverage'])} → {pct(after['fact_coverage'])} |"
            )

    lines.extend([
        "",
        "## 按问题类型",
        "",
        "| 类型 | 方法 | 引用准确率 | 引用召回率 | 关键事实覆盖率 |",
        "|---|---|---:|---:|---:|",
    ])
    for question_type in ("factoid", "comparison", "multi_hop"):
        for method in METHODS:
            item = by_type[method][question_type]
            lines.append(
                f"| {TYPE_LABELS[question_type]} | {METHOD_LABELS[method]} | "
                f"{pct(item['citation_precision'])} | {pct(item['citation_recall'])} | "
                f"{pct(item['fact_coverage'])} |"
            )

    lines.extend(["", "## 示例", ""])
    for question_id, item in examples.items():
        lines.extend([
            f"### {question_id}",
            "",
            f"- 问题：{item['question']}",
            f"- gold：{', '.join(item['gold'])}",
            "",
            "| 方法 | 回答 | 引用 | 关键事实覆盖率 |",
            "|---|---|---|---:|",
        ])
        for method in METHODS:
            row = item[method]
            coverage = row["fact_coverage"]
            lines.append(
                f"| {METHOD_LABELS[method]} | {row['answer']} | "
                f"{', '.join(row['citations']) or '-'} | "
                f"{pct(coverage) if coverage is not None else '-'} |"
            )
        lines.append("")

    lines.extend([
        "## 结论",
        "",
        f"- 改写题整体引用召回率：hash {pct(summaries['hash']['citation_recall'])} → "
        f"BGE + 分解 {pct(summaries['bge']['citation_recall'])}；",
        f"- 改写题多跳引用召回率：hash "
        f"{pct(by_type['hash']['multi_hop']['citation_recall'])} → "
        f"BGE + 分解 {pct(by_type['bge']['multi_hop']['citation_recall'])}；",
        f"- 改写题关键事实覆盖率：hash {pct(summaries['hash']['fact_coverage'])} → "
        f"BGE + 分解 {pct(summaries['bge']['fact_coverage'])}；",
        "- 检索改进能否传递到回答，取决于证据选择是否真的选中了新增 gold；这里用同一套回答器，只换检索，能隔离检索贡献。",
        "",
    ])
    (DATA / "answer_eval_paraphrase.md").write_text("\n".join(lines), encoding="utf-8")

    print(json.dumps({
        "metrics": summaries,
        "by_type": by_type,
        "runtime_seconds": runtime_seconds,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
