"""拒答阈值校准：原题 + 改写可答 / 无答案，在 hash 与 BGE 两条链路上扫 CE 阈值。

原来 0.45 的阈值只在原题上调过；原题问法复用了条款标题，CE 分数偏高。
改写题问法更自然，同一阈值会误拒；因此需要同时看可答题误拒和无答案题误答。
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
from evaluate_answers import evaluate_threshold, summarize  # noqa: E402
from evaluate_answers_bge import retrieve as retrieve_bge  # noqa: E402
from evaluate_answers_paraphrase import (  # noqa: E402
    BGESentenceScorer,
    retrieve_hash,
)
from hybrid import HybridIndex  # noqa: E402
from real_embeddings import BGEVectorIndex  # noqa: E402
from retrieval import VectorIndex  # noqa: E402

DATA = ROOT / "data"
THRESHOLDS = (0.0, 0.2, 0.25, 0.3, 0.35, 0.4, 0.45, 0.5, 0.6, 0.8)


def build_cache(questions, retrieve_fn, index, reranker):
    cache = []
    for index_in_set, question in enumerate(questions, 1):
        retrieved, scores = retrieve_fn(question, index, reranker)
        cache.append((question, retrieved, scores))
        if index_in_set % 30 == 0:
            print(f"  retrieve {index_in_set}/{len(questions)}", flush=True)
    return cache


def scan(cache, idf, sentence_scorer=None):
    rows = []
    for threshold in THRESHOLDS:
        results = evaluate_threshold(cache, threshold, idf, sentence_scorer)
        answerable = summarize([item for item in results if item["answerable"]])
        unanswerable = summarize([item for item in results if not item["answerable"]])
        rows.append({
            "threshold": threshold,
            "answerable": answerable["answerable"],
            "answered": answerable["answered"],
            "false_refusals": answerable["false_refusals"],
            "answered_rate": answerable["answered_rate"],
            "unanswerable": unanswerable["unanswerable"],
            "refused": unanswerable["refused"],
            "refusal_rate": unanswerable["refusal_rate"],
        })
    return rows


def combined(original, paraphrase):
    answerable = original["answerable"] + paraphrase["answerable"]
    answered = original["answered"] + paraphrase["answered"]
    unanswerable = original["unanswerable"] + paraphrase["unanswerable"]
    refused = original["refused"] + paraphrase["refused"]
    return {
        "answerable": answerable,
        "answered": answered,
        "false_refusals": answerable - answered,
        "answered_rate": round(answered / answerable, 4) if answerable else 0.0,
        "unanswerable": unanswerable,
        "refused": refused,
        "refusal_rate": round(refused / unanswerable, 4) if unanswerable else 0.0,
        "balanced_accuracy": round(
            (
                (answered / answerable if answerable else 0.0)
                + (refused / unanswerable if unanswerable else 0.0)
            ) / 2,
            4,
        ),
    }


def main():
    started = time.perf_counter()
    original = json.loads(
        (DATA / "questions.json").read_text(encoding="utf-8")
    )
    paraphrase = json.loads(
        (DATA / "questions_paraphrase.json").read_text(encoding="utf-8")
    )
    paraphrase_unanswerable = json.loads(
        (DATA / "questions_paraphrase_unanswerable.json").read_text(encoding="utf-8")
    )

    hash_index = VectorIndex(
        json.loads((DATA / "index_hash.json").read_text(encoding="utf-8"))
    )
    bge_index = BGEVectorIndex(
        json.loads((DATA / "index_bge.json").read_text(encoding="utf-8"))
    )
    bm25_index = BM25Index(
        json.loads((DATA / "index_bm25.json").read_text(encoding="utf-8"))
    )
    reranker = CrossEncoderReranker()
    hash_hybrid = HybridIndex(hash_index, bm25_index, rrf_k=60, candidate_depth=50)
    bge_hybrid = HybridIndex(bge_index, bm25_index, rrf_k=60, candidate_depth=50)

    print("cache: original (hash)", flush=True)
    original_hash = build_cache(original, retrieve_hash, hash_hybrid, reranker)
    print("cache: paraphrase (hash)", flush=True)
    paraphrase_hash = build_cache(paraphrase, retrieve_hash, hash_hybrid, reranker)
    print("cache: paraphrase unanswerable (hash)", flush=True)
    paraphrase_unanswerable_hash = build_cache(
        paraphrase_unanswerable, retrieve_hash, hash_hybrid, reranker
    )
    print("cache: original (BGE)", flush=True)
    original_bge = build_cache(original, retrieve_bge, bge_hybrid, reranker)
    print("cache: paraphrase (BGE)", flush=True)
    paraphrase_bge = build_cache(paraphrase, retrieve_bge, bge_hybrid, reranker)
    print("cache: paraphrase unanswerable (BGE)", flush=True)
    paraphrase_unanswerable_bge = build_cache(
        paraphrase_unanswerable, retrieve_bge, bge_hybrid, reranker
    )

    bge_scorer = BGESentenceScorer(bge_index.embedder)
    scans = {}
    for method, original_cache, paraphrase_cache, scorer in (
        ("hash", original_hash, paraphrase_hash + paraphrase_unanswerable_hash, None),
        (
            "bge",
            original_bge,
            paraphrase_bge + paraphrase_unanswerable_bge,
            bge_scorer,
        ),
    ):
        print(f"scan: {method}", flush=True)
        original_rows = scan(original_cache, bm25_index.idf, scorer)
        paraphrase_rows = scan(paraphrase_cache, bm25_index.idf, scorer)
        rows = []
        for original_row, paraphrase_row in zip(original_rows, paraphrase_rows):
            item = {
                "threshold": original_row["threshold"],
                "original": original_row,
                "paraphrase": paraphrase_row,
            }
            item["combined"] = combined(original_row, paraphrase_row)
            rows.append(item)
        scans[method] = rows

    recommendations = []
    for index, threshold in enumerate(THRESHOLDS):
        score = sum(
            scans[method][index]["combined"]["balanced_accuracy"]
            for method in scans
        ) / len(scans)
        recommendations.append((round(score, 4), threshold))
    best_score, best_threshold = max(
        recommendations, key=lambda pair: (pair[0], pair[1])
    )

    runtime_seconds = round(time.perf_counter() - started, 1)
    output = {
        "config": {
            "thresholds": list(THRESHOLDS),
            "original": len(original),
            "paraphrase_answerable": len(paraphrase),
            "paraphrase_unanswerable": len(paraphrase_unanswerable),
            "reranker": reranker.model_name,
            "runtime_seconds": runtime_seconds,
        },
        "scans": scans,
        "recommended_threshold": best_threshold,
        "recommended_score": best_score,
    }
    (DATA / "refusal_calibration.json").write_text(
        json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    lines = [
        "# ContractGuard 拒答阈值校准",
        "",
        "## 配置",
        "",
        f"- 原题：{sum(item['answerable'] for item in original)} 可答 + "
        f"{sum(not item['answerable'] for item in original)} 无答案；",
        f"- 改写：{len(paraphrase)} 可答 + {len(paraphrase_unanswerable)} 无答案；",
        "- 阈值作用于 CE 证据分数，hash 与 BGE 检索共用同一套回答器和门控；",
        "- 槽位规则在「百分之」之外补充了「返工 / 交接 / 标准 / 行使」等事项属性词；",
        "",
    ]
    labels = {"hash": "hash 混合 + 同义词", "bge": "BGE + 分解"}
    for method in ("hash", "bge"):
        lines.extend([
            f"## {labels[method]}",
            "",
            "| 阈值 | 原题误拒 | 改写误拒 | 原题无答案拒答 | 改写无答案拒答 | 综合 balanced acc |",
            "|---:|---:|---:|---:|---:|---:|",
        ])
        for row in scans[method]:
            lines.append(
                f"| {row['threshold']} | {row['original']['false_refusals']}/"
                f"{row['original']['answerable']} | "
                f"{row['paraphrase']['false_refusals']}/"
                f"{row['paraphrase']['answerable']} | "
                f"{row['original']['refused']}/{row['original']['unanswerable']} | "
                f"{row['paraphrase']['refused']}/{row['paraphrase']['unanswerable']} | "
                f"{row['combined']['balanced_accuracy']:.4f} |"
            )
        lines.append("")

    lines.extend([
        "## 建议",
        "",
        f"- 两条链路的综合 balanced accuracy 在阈值 {best_threshold} 最高"
        f"（{best_score:.4f}）；同分时取更高阈值，避免把弱相关证据放进来。",
    ])
    for row in scans["bge"]:
        if row["threshold"] == best_threshold:
            lines.extend([
                f"- 该阈值下原题误拒 {row['original']['false_refusals']}、"
                f"改写误拒 {row['paraphrase']['false_refusals']}、"
                f"改写无答案误答 {row['paraphrase']['unanswerable'] - row['paraphrase']['refused']}；",
            ])
    lines.extend([
        "- 原题误拒和无答案误答都要看：只降阈值会把一部分无答案题变成错误回答。",
        "",
    ])
    (DATA / "refusal_calibration.md").write_text(
        "\n".join(lines), encoding="utf-8"
    )

    print(json.dumps({
        "recommended_threshold": best_threshold,
        "recommended_score": best_score,
        "hash": [
            {
                "threshold": row["threshold"],
                "false_refusals": row["paraphrase"]["false_refusals"],
                "refused_unanswerable": row["paraphrase"]["refused"],
                "balanced_accuracy": row["combined"]["balanced_accuracy"],
            }
            for row in scans["hash"]
        ],
        "bge": [
            {
                "threshold": row["threshold"],
                "false_refusals": row["paraphrase"]["false_refusals"],
                "refused_unanswerable": row["paraphrase"]["refused"],
                "balanced_accuracy": row["combined"]["balanced_accuracy"],
            }
            for row in scans["bge"]
        ],
        "runtime_seconds": runtime_seconds,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
