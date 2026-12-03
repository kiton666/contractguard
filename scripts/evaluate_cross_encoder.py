"""评测 Cross-Encoder rerank，重点验证 Q057 的语义缺口。"""

from __future__ import annotations

import json
import sys
import time
from collections import defaultdict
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
MODES = ("scoped", "global")
METHODS = (
    "bm25_syn",
    "hybrid",
    "hybrid_syn",
    "hybrid_syn_ce",
    "hybrid_syn_ce_rrf",
    "selective",
)
METHOD_LABELS = {
    "bm25_syn": "BM25 + 同义词",
    "hybrid": "混合 RRF",
    "hybrid_syn": "混合 + 同义词",
    "hybrid_syn_ce": "混合 + 同义词 + Cross-Encoder",
    "hybrid_syn_ce_rrf": "混合 + 同义词 + CE RRF",
    "selective": "按题型 / 范围路由",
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
        vector_index, bm25_index, rrf_k=60, candidate_depth=CANDIDATE_DEPTH
    )
    reranker = CrossEncoderReranker()

    questions = json.loads((DATA / "questions.json").read_text(encoding="utf-8"))
    answerable = [item for item in questions if item["answerable"]]

    # 每条问题只跑一次 CE，供纯 CE 和 CE+RRF 复用。
    ce_cache: dict[tuple[str, str], tuple[list[dict], list[dict]]] = {}
    for mode in MODES:
        for index, question in enumerate(answerable, 1):
            contract_ids = question["contract_ids"] if mode == "scoped" else None
            candidates = hybrid_index.search(
                expand_query(question["question"]),
                top_k=CANDIDATE_DEPTH,
                contract_ids=contract_ids,
            )
            ce_cache[(mode, question["id"])] = (
                candidates,
                reranker.score(question["question"], candidates),
            )
            if index % 20 == 0:
                print(f"{mode} cross-encoder {index}/{len(answerable)}", flush=True)

    def search(method: str, question: dict, mode: str) -> list[dict]:
        contract_ids = question["contract_ids"] if mode == "scoped" else None
        query = question["question"]
        if method == "bm25_syn":
            return bm25_index.search(
                expand_query(query), top_k=TOP_K, contract_ids=contract_ids
            )
        if method == "hybrid":
            return hybrid_index.search(query, top_k=TOP_K, contract_ids=contract_ids)
        if method == "hybrid_syn":
            return hybrid_index.search(
                expand_query(query), top_k=TOP_K, contract_ids=contract_ids
            )
        if method == "hybrid_syn_ce":
            return ce_cache[(mode, question["id"])][1][:TOP_K]
        if method == "hybrid_syn_ce_rrf":
            base, ce_ranked = ce_cache[(mode, question["id"])]
            return rrf_fuse([base, ce_ranked], k=60, top_k=TOP_K)
        if method == "selective":
            if mode == "global":
                return hybrid_index.search(query, top_k=TOP_K, contract_ids=None)
            if question["type"] == "comparison":
                base, ce_ranked = ce_cache[(mode, question["id"])]
                return rrf_fuse([base, ce_ranked], k=60, top_k=TOP_K)
            return hybrid_index.search(
                expand_query(query), top_k=TOP_K, contract_ids=contract_ids
            )
        raise ValueError(method)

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

    q057 = next(item for item in questions if item["id"] == "Q057")
    q057_results = {}
    for method in METHODS:
        retrieved = search(method, q057, "scoped")
        scored = score_retrieval(retrieved, q057["gold_clause_ids"])
        q057_results[method] = {
            "top_k": [item["clause_id"] for item in retrieved],
            "gold_hits": scored["gold_hits"],
            "recall_all": scored["recall_all"],
            "first_relevant_rank": scored["first_relevant_rank"],
        }

    runtime_seconds = round(time.perf_counter() - started, 1)
    output = {
        "config": {
            "top_k": TOP_K,
            "candidate_depth": CANDIDATE_DEPTH,
            "modes": list(MODES),
            "methods": list(METHODS),
            "cross_encoder": reranker.model_name,
            "query_expansion": "domain synonym append",
            "fusion": "rrf k=60 for CE+base",
            "runtime_seconds": runtime_seconds,
            "answerable_questions": len(answerable),
        },
        "metrics": metrics,
        "by_type": by_type,
        "errors": errors,
        "q057": q057_results,
        "per_question": per_question,
    }
    (DATA / "retrieval_cross_encoder.json").write_text(
        json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    lines = [
        "# ContractGuard Cross-Encoder Rerank",
        "",
        "## 配置",
        "",
        f"- Cross-Encoder：`{reranker.model_name}`，CPU 推理；",
        f"- 候选深度：{CANDIDATE_DEPTH}，最终 Top-K={TOP_K}；",
        f"- 评测：{len(answerable)} 条可回答问题；",
        "- scoped：只在问题引用的合同内检索；global：在全部条款中检索；",
        "- 纯 CE：直接用 CE 分数排序；CE RRF：基础检索排名与 CE 排名做 RRF；",
        "- 路由：scoped 对比题走 CE RRF，scoped 事实 / 多跳走混合+同义词，global 走不扩展的混合检索；",
        "- 输入：问题与「条款标题 + 条款正文」配对打分。",
        "",
        "## 主结果",
        "",
        "| 模式 | 方法 | 问题数 | Recall@5(any) | Recall@5(all) | MRR | Gold coverage@5 |",
        "|---|---|---:|---:|---:|---:|---:|",
    ]
    for mode in MODES:
        for method in METHODS:
            item = metrics[mode][method]
            lines.append(
                f"| {mode} | {METHOD_LABELS[method]} | {item['questions']} | "
                f"{pct(item['recall_at_5_any'])} | {pct(item['recall_at_5_all'])} | "
                f"{item['mrr']:.4f} | {pct(item['gold_coverage_at_5'])} |"
            )

    lines.extend([
        "",
        "## Q057 修复验证",
        "",
        f"问题：{q057['question']}",
        "",
        f"gold：{', '.join(q057['gold_clause_ids'])}",
        "",
        "| 方法 | gold 命中 | 是否全覆盖 | 首个相关排名 | top5 |",
        "|---|---:|---:|---:|---|",
    ])
    for method in METHODS:
        item = q057_results[method]
        lines.append(
            f"| {METHOD_LABELS[method]} | {', '.join(item['gold_hits']) or '-'} | "
            f"{'是' if item['recall_all'] else '否'} | "
            f"{item['first_relevant_rank'] or '-'} | {', '.join(item['top_k'])} |"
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
        "| 模式 | " + " | ".join(METHOD_LABELS[method] for method in METHODS) + " |",
        "|---|" + "---:|" * len(METHODS),
    ])
    for mode in MODES:
        values = " | ".join(str(len(errors[mode][method])) for method in METHODS)
        lines.append(f"| {mode} | {values} |")

    scoped = metrics["scoped"]
    global_metrics = metrics["global"]
    rrf_errors = errors["scoped"]["hybrid_syn_ce_rrf"]
    rrf_error_ids = ", ".join(item["id"] for item in rrf_errors) or "无"
    lines.extend([
        "",
        "## 结论",
        "",
        f"- Q057：混合+同义词只召回 {len(q057_results['hybrid_syn']['gold_hits'])}/2 条 gold；"
        f"纯 CE 召回 {len(q057_results['hybrid_syn_ce']['gold_hits'])}/2 条，"
        f"CE+RRF 召回 {len(q057_results['hybrid_syn_ce_rrf']['gold_hits'])}/2 条，"
        f"路由召回 {len(q057_results['selective']['gold_hits'])}/2 条。",
        f"- scoped：BM25+同义词 Recall@5(all) 为 {pct(scoped['bm25_syn']['recall_at_5_all'])}，"
        f"混合+同义词为 {pct(scoped['hybrid_syn']['recall_at_5_all'])}；"
        f"纯 CE 降到 {pct(scoped['hybrid_syn_ce']['recall_at_5_all'])}，"
        f"CE+RRF 为 {pct(scoped['hybrid_syn_ce_rrf']['recall_at_5_all'])}，"
        f"路由为 {pct(scoped['selective']['recall_at_5_all'])}。",
        "- 纯 CE 虽然修了 Q057，但把大量多 gold 的对比 / 多跳题重排坏了，不能直接用；",
        f"- CE+RRF 保留了基础检索的优势，scoped MRR 为 {scoped['hybrid_syn_ce_rrf']['mrr']:.4f}，"
        f"gold coverage 为 {pct(scoped['hybrid_syn_ce_rrf']['gold_coverage_at_5'])}；"
        f"剩余未全召回：{rrf_error_ids}（对比题被修好，多跳题的劣势还在）。",
        f"- 按题型路由后，scoped Recall@5(any/all) 为 "
        f"{pct(scoped['selective']['recall_at_5_any'])} / {pct(scoped['selective']['recall_at_5_all'])}，"
        f"MRR 为 {scoped['selective']['mrr']:.4f}，未全召回 {len(errors['scoped']['selective'])} 条："
        "对比题用 CE 补语义，多跳题保留混合+同义词的召回优势。",
        f"- global：纯 CE 的 Recall@5(all) 为 {pct(global_metrics['hybrid_syn_ce']['recall_at_5_all'])}，"
        f"CE+RRF 为 {pct(global_metrics['hybrid_syn_ce_rrf']['recall_at_5_all'])}，"
        f"路由为 {pct(global_metrics['selective']['recall_at_5_all'])}；"
        "跨合同仍受候选召回上限影响，CE 不能凭空找回不在候选里的条款。",
        f"- 耗时：{runtime_seconds} 秒（CPU，180 次 CE 打分，每次 20 个候选）；生产要批处理和缓存。",
        "- 结论：scoped 对比题用 CE+RRF 补语义缺口，事实 / 多跳用混合+同义词；"
        "global 维持不扩展的混合检索；不要用纯 CE 全量替换。",
        "",
    ])
    (DATA / "retrieval_cross_encoder.md").write_text("\n".join(lines), encoding="utf-8")

    print(json.dumps({
        "metrics": metrics,
        "q057": q057_results,
        "errors": {
            mode: {method: len(items) for method, items in errors[mode].items()}
            for mode in MODES
        },
        "runtime_seconds": runtime_seconds,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
