"""真实 PDF 页码级评测：条款命中、页码命中、事实覆盖与拒答。

数据集 data/pdf_qa.json 的 gold 条款和页码由人工核对。脚本按合同上传 PDF，
复用生产问答链路（hash 或 BGE），输出 JSON 与 Markdown 报告。

用法：
    python scripts/evaluate_pdf_qa.py --mode hash
    python scripts/evaluate_pdf_qa.py --mode bge
    python scripts/evaluate_pdf_qa.py --mode hash --dataset data/pdf_qa_ocr.json
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from app.service import ContractGuardService  # noqa: E402
from evaluate_answers import extract_facts  # noqa: E402

DATA = ROOT / "data"
DATASET = DATA / "pdf_qa.json"
DATE_CN_RE = re.compile(r"(\d{4})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日")

# CI 门禁：闭集上不允许出现误拒 / 无答案误答，其余指标允许小幅回退。
GATE_THRESHOLDS = {
    "answered_rate": 0.96,
    "clause_hit_rate": 0.98,
    "page_hit_rate": 0.98,
    "fact_coverage": 0.98,
}
GATE_ZERO_METRICS = ("false_refusals", "wrong_unanswerable")


def check_gate(metrics: dict) -> list[str]:
    """返回未达标的门禁项；空列表表示通过。"""
    problems = [
        f"{key} {metrics.get(key, 0.0):.4f} < {minimum:.2f}"
        for key, minimum in GATE_THRESHOLDS.items()
        if metrics.get(key, 0.0) < minimum
    ]
    problems.extend(
        f"{key} = {metrics[key]}（要求 0）"
        for key in GATE_ZERO_METRICS
        if metrics.get(key, 0) != 0
    )
    return problems


def normalize_dates(text: str) -> str:
    """把合同里的「2025年07月25日」归一成 ISO 日期，再交给事实抽取。

    真实合同普遍用年月日，而 extract_facts 只认 YYYY-MM-DD；不归一化会把
    正确的日期答案记成 0 覆盖。PDF 抽出的日期常带空格（「2025 年11 月10
    日」），因此允许数字与年月日之间出现空白。
    """
    return DATE_CN_RE.sub(
        lambda match: (
            f"{match.group(1)}-{int(match.group(2)):02d}-{int(match.group(3)):02d}"
        ),
        text or "",
    )


def pct(value: float | None) -> str:
    return "—" if value is None else f"{value * 100:.1f}%"


def summarize(rows: list[dict]) -> dict:
    answerable = [row for row in rows if row["answerable"]]
    unanswerable = [row for row in rows if not row["answerable"]]
    answered = [row for row in answerable if not row["refused"]]
    page_rows = [row for row in answered if row["gold_pages"]]
    fact_rows = [row for row in answered if row["fact_coverage"] is not None]
    return {
        "answerable": len(answerable),
        "answered": len(answered),
        "false_refusals": len(answerable) - len(answered),
        "answered_rate": round(len(answered) / len(answerable), 4) if answerable else 0.0,
        "clause_hit_rate": round(
            sum(row["clause_hit"] for row in answered) / len(answered), 4
        ) if answered else 0.0,
        "page_hit_rate": round(
            sum(row["page_hit"] for row in page_rows) / len(page_rows), 4
        ) if page_rows else 0.0,
        "citation_precision": round(
            sum(row["citation_precision"] for row in answered) / len(answered), 4
        ) if answered else 0.0,
        "citation_recall": round(
            sum(row["citation_recall"] for row in answered if row["citation_recall"] is not None)
            / len([row for row in answered if row["citation_recall"] is not None]),
            4,
        ) if any(row["citation_recall"] is not None for row in answered) else 0.0,
        "fact_coverage": round(
            sum(row["fact_coverage"] for row in fact_rows) / len(fact_rows), 4
        ) if fact_rows else 0.0,
        "grounded_rate": round(
            sum(row["grounded"] for row in answered) / len(answered), 4
        ) if answered else 0.0,
        "unanswerable": len(unanswerable),
        "refused": sum(row["refused"] for row in unanswerable),
        "refusal_rate": round(
            sum(row["refused"] for row in unanswerable) / len(unanswerable), 4
        ) if unanswerable else 0.0,
        "wrong_unanswerable": sum(not row["refused"] for row in unanswerable),
    }


def evaluate(mode: str, dataset_path: Path) -> dict:
    started = time.perf_counter()
    dataset = json.loads(dataset_path.read_text(encoding="utf-8"))
    service = ContractGuardService(mode=mode)

    sessions: dict[str, str] = {}
    upload_latency: dict[str, float] = {}
    for contract_id, meta in dataset["contracts"].items():
        data = (DATA / "pdf_contracts" / meta["file"]).read_bytes()
        summary = service.create_pdf_session(meta["file"], data)
        sessions[contract_id] = summary["session_id"]
        upload_latency[contract_id] = summary["upload_latency_ms"]

    rows = []
    for item in dataset["questions"]:
        result = service.ask_pdf(sessions[item["contract_id"]], item["question"])
        cited_ids = {citation["clause_id"] for citation in result["citations"]}
        cited_pages: set[int] = set()
        for citation in result["citations"]:
            pages = citation.get("pages") or ([citation["page"]] if citation.get("page") else [])
            cited_pages.update(pages)
        gold_ids = set(item["gold_clause_ids"])
        gold_pages = set(item["gold_pages"])
        clause_hit = bool(cited_ids & gold_ids)
        page_hit = bool(cited_pages & gold_pages)
        coverage = None
        reference_facts = extract_facts(normalize_dates(item["reference_answer"]))
        if item["answerable"] and reference_facts and not result["refused"]:
            answer_facts = extract_facts(normalize_dates(result["answer"]))
            coverage = len(reference_facts & answer_facts) / len(reference_facts)

        cited_text = " ".join(
            citation.get("text", "") for citation in result["citations"]
        )
        sentences = [
            part.strip()
            for line in result["answer"].splitlines()
            for part in line.replace("：", "。").split("。")
            if part.strip() and not part.startswith(("lease_", "procurement_", "service_"))
        ]
        grounded = (
            all(sentence in cited_text for sentence in sentences)
            if result["citations"] else True
        )

        rows.append({
            **item,
            "answer": result["answer"],
            "citations": sorted(cited_ids),
            "citation_pages": sorted(cited_pages),
            "refused": result["refused"],
            "refusal_reason": result.get("refusal_reason"),
            "confidence": result["confidence"],
            "latency_ms": result["latency_ms"],
            "clause_hit": clause_hit,
            "page_hit": page_hit,
            "citation_precision": (
                len(cited_ids & gold_ids) / len(cited_ids) if cited_ids else 0.0
            ),
            "citation_recall": (
                len(cited_ids & gold_ids) / len(gold_ids) if gold_ids else None
            ),
            "fact_coverage": coverage,
            "grounded": grounded,
        })

    summary = summarize(rows)
    by_contract = {
        contract_id: summarize([row for row in rows if row["contract_id"] == contract_id])
        for contract_id in dataset["contracts"]
    }
    by_type = {
        question_type: summarize([row for row in rows if row["type"] == question_type])
        for question_type in ("factoid", "multi_hop", "unanswerable")
    }
    errors = {
        "false_refusals": [
            {
                "id": row["id"],
                "question": row["question"],
                "reason": row["refusal_reason"],
            }
            for row in rows if row["answerable"] and row["refused"]
        ],
        "wrong_unanswerable": [
            {
                "id": row["id"],
                "question": row["question"],
                "answer": row["answer"],
                "citations": row["citations"],
            }
            for row in rows if not row["answerable"] and not row["refused"]
        ],
        "page_misses": [
            {
                "id": row["id"],
                "question": row["question"],
                "gold_pages": row["gold_pages"],
                "citation_pages": row["citation_pages"],
                "citations": row["citations"],
            }
            for row in rows if row["answerable"] and not row["refused"] and not row["page_hit"]
        ],
    }
    try:
        dataset_label = str(dataset_path.relative_to(ROOT))
    except ValueError:
        dataset_label = str(dataset_path)
    return {
        "config": {
            "mode": service.mode,
            "dataset": dataset_label,
            "questions": len(rows),
            "answerable": sum(row["answerable"] for row in rows),
            "unanswerable": sum(not row["answerable"] for row in rows),
            "contracts": {
                contract_id: {
                    "file": meta["file"],
                    "pages": meta["pages"],
                    "upload_latency_ms": upload_latency[contract_id],
                }
                for contract_id, meta in dataset["contracts"].items()
            },
            "runtime_seconds": round(time.perf_counter() - started, 1),
        },
        "metrics": summary,
        "by_contract": by_contract,
        "by_type": by_type,
        "errors": errors,
        "per_question": rows,
    }


def write_markdown(report: dict, path: Path) -> None:
    metrics = report["metrics"]
    lines = [
        "# 真实 PDF 页码评测",
        "",
        f"- 模式：`{report['config']['mode']}`",
        f"- 题数：{report['config']['questions']}（可答 {metrics['answerable']} / 无答案 {metrics['unanswerable']}）",
        f"- 合同：{len(report['config']['contracts'])} 份",
        f"- 运行：{report['config']['runtime_seconds']} 秒",
        "",
        "## 总体",
        "",
        "| 指标 | 数值 |",
        "|---|---:|",
        f"| 回答率 | {pct(metrics['answered_rate'])} |",
        f"| 误拒 | {metrics['false_refusals']} |",
        f"| 条款命中率 | {pct(metrics['clause_hit_rate'])} |",
        f"| 页码命中率 | {pct(metrics['page_hit_rate'])} |",
        f"| 引用精确率 | {pct(metrics['citation_precision'])} |",
        f"| 引用召回率 | {pct(metrics['citation_recall'])} |",
        f"| 关键事实覆盖 | {pct(metrics['fact_coverage'])} |",
        f"| 忠实度 | {pct(metrics['grounded_rate'])} |",
        f"| 无答案拒答 | {metrics['refused']}/{metrics['unanswerable']} |",
        "",
        "## 分合同",
        "",
        "| 合同 | 回答率 | 条款命中 | 页码命中 | 事实覆盖 | 无答案拒答 |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for contract_id, item in report["by_contract"].items():
        lines.append(
            f"| `{contract_id}` | {pct(item['answered_rate'])} | "
            f"{pct(item['clause_hit_rate'])} | {pct(item['page_hit_rate'])} | "
            f"{pct(item['fact_coverage'])} | {item['refused']}/{item['unanswerable']} |"
        )
    lines.extend([
        "",
        "## 错误",
        "",
        f"- 误拒：{len(report['errors']['false_refusals'])}",
        f"- 无答案误答：{len(report['errors']['wrong_unanswerable'])}",
        f"- 页码未命中：{len(report['errors']['page_misses'])}",
        "",
    ])
    for title, key in (
        ("误拒", "false_refusals"),
        ("无答案误答", "wrong_unanswerable"),
        ("页码未命中", "page_misses"),
    ):
        items = report["errors"][key]
        if not items:
            continue
        lines.append(f"### {title}")
        lines.append("")
        for item in items:
            detail = item.get("reason") or item.get("answer") or ""
            extra = ""
            if key == "page_misses":
                extra = f" gold={item['gold_pages']} cited={item['citation_pages']}"
            lines.append(f"- `{item['id']}` {item['question']} — {detail}{extra}")
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="真实 PDF 页码级评测")
    parser.add_argument("--mode", choices=("hash", "bge"), default="hash")
    parser.add_argument(
        "--dataset",
        default=str(DATASET),
        help="评测集路径，默认 data/pdf_qa.json；OCR 集用 data/pdf_qa_ocr.json",
    )
    parser.add_argument(
        "--gate",
        action="store_true",
        help="按 CI 门禁断言：0 误拒 / 0 无答案误答，其余指标不低于阈值",
    )
    args = parser.parse_args()
    dataset_path = Path(args.dataset)
    if not dataset_path.is_absolute():
        dataset_path = ROOT / dataset_path
    dataset_path = dataset_path.resolve()
    report = evaluate(args.mode, dataset_path)
    json_path = DATA / f"{dataset_path.stem}_eval_{args.mode}.json"
    md_path = DATA / f"{dataset_path.stem}_eval_{args.mode}.md"
    json_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    write_markdown(report, md_path)
    metrics = report["metrics"]
    print(json.dumps({
        "mode": report["config"]["mode"],
        "answered_rate": metrics["answered_rate"],
        "false_refusals": metrics["false_refusals"],
        "clause_hit_rate": metrics["clause_hit_rate"],
        "page_hit_rate": metrics["page_hit_rate"],
        "citation_precision": metrics["citation_precision"],
        "citation_recall": metrics["citation_recall"],
        "fact_coverage": metrics["fact_coverage"],
        "refusal_rate": metrics["refusal_rate"],
        "wrong_unanswerable": metrics["wrong_unanswerable"],
        "runtime_seconds": report["config"]["runtime_seconds"],
    }, ensure_ascii=False, indent=2))
    print(f"wrote {json_path.relative_to(ROOT)} and {md_path.relative_to(ROOT)}")
    if args.gate:
        problems = check_gate(metrics)
        if problems:
            raise SystemExit("门禁未通过：" + "；".join(problems))
        print("门禁通过")


if __name__ == "__main__":
    main()
