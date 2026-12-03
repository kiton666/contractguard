"""人工抽检一致率：人工 labels vs LLM judge / 规则 judge。

前置：先运行 scripts/evaluate_judge.py，且 judge_eval.json 中含逐条 LLM 分数。
人工分数在 data/judge_spotcheck_labels.json 中维护，修改后重跑本脚本即可重算。

注意：重跑会按**当前** answer_eval.json 重算规则分，并覆盖默认输出文件。
历史快照（2026-11-28 的 judge_spotcheck.json / .md）不要覆盖；需要新口径时
用 --labels / --json / --md 指定新文件，旧文件保持原样。

可选参数（默认行为与原版一致，旧产物不被覆盖）：
  --labels  标签文件名（默认 judge_spotcheck_labels.json）
  --json    输出 JSON 名（默认 judge_spotcheck.json）
  --md      输出 Markdown 名（默认 judge_spotcheck.md）
  --caveat  在「方法」一节追加的说明，用于标注口径（如 30 条 AI 重评、LLM judge 分数已过期）
  --reviewer 一致性表里的评审方称呼（默认「人工」；AI 重评时传「AI 初评」）
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from judge import RuleJudge  # noqa: E402

DATA = ROOT / "data"
DIMENSIONS = ("correctness", "faithfulness", "citation_support", "refusal")
DIMENSION_LABELS = {
    "correctness": "正确性",
    "faithfulness": "忠实度",
    "citation_support": "引用支撑",
    "refusal": "拒答",
}
TYPE_LABELS = {
    "factoid": "事实型",
    "comparison": "对比型",
    "multi_hop": "多跳型",
    "unanswerable": "无答案型",
}
PASS_THRESHOLD = 6
PROVENANCE_LABELS = {
    "author_reviewed": "作者逐条确认",
    "ai_initial_author_delegated": "作者授权按 AI 初评合并（未逐条复核）",
    "ai_reviewed_20261129": "由 AI 按 rubric 重评（非作者复核）",
}


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="人工/AI 抽检标签与 judge 的一致率")
    parser.add_argument("--labels", default="judge_spotcheck_labels.json", help="标签文件名（data/ 下）")
    parser.add_argument("--judge", dest="judge_name", default="judge_eval.json", help="LLM judge 报告名（data/ 下）")
    parser.add_argument("--json", dest="json_name", default="judge_spotcheck.json", help="输出 JSON 名")
    parser.add_argument("--md", dest="md_name", default="judge_spotcheck.md", help="输出 Markdown 名")
    parser.add_argument("--caveat", default="", help="在方法一节追加的口径说明")
    parser.add_argument("--reviewer", default="人工", help="评审方称呼，默认「人工」")
    return parser.parse_args(argv)


def provenance_note(provenance: dict) -> str:
    """把 provenance 计数拼成一句话；未知来源保留原始 key。"""
    parts = [
        f"{count} 条{PROVENANCE_LABELS.get(key, key)}"
        for key, count in provenance.items()
        if key != "note" and isinstance(count, int) and count > 0
    ]
    return "：" + " + ".join(parts) if parts else ""


def load(name: str):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def agreement(pairs: list[tuple[int, int]]) -> dict:
    if not pairs:
        return {"exact": 0.0, "within_one": 0.0}
    return {
        "exact": round(sum(left == right for left, right in pairs) / len(pairs), 4),
        "within_one": round(
            sum(abs(left - right) <= 1 for left, right in pairs) / len(pairs), 4
        ),
    }


def pct(value: float) -> str:
    return f"{value * 100:.1f}%"


def compare(rows: list[dict], key: str) -> dict:
    """人工分数与某一方 judge（llm / rule）的一致率。"""
    dimensions = {
        dim: agreement([(row["human"][dim], row[key][dim]) for row in rows])
        for dim in DIMENSIONS
    }
    overall = agreement([(row["human"]["overall"], row[key]["overall"]) for row in rows])
    pass_agreement = sum(
        (row["human"]["overall"] >= PASS_THRESHOLD)
        == (row[key]["overall"] >= PASS_THRESHOLD)
        for row in rows
    ) / len(rows)
    mean_abs = sum(
        abs(row["human"]["overall"] - row[key]["overall"]) for row in rows
    ) / len(rows)
    return {
        "dimensions": dimensions,
        "overall": overall,
        "pass_agreement": round(pass_agreement, 4),
        "mean_abs_overall_diff": round(mean_abs, 4),
        "other_mean": round(sum(row[key]["overall"] for row in rows) / len(rows), 4),
    }


def dimension_text(row: dict, key: str) -> str:
    return "/".join(str(row[key][dim]) for dim in DIMENSIONS)


def main(argv=None) -> None:
    args = parse_args(argv)
    questions = {item["id"]: item for item in load("questions.json")}
    answers = {
        item["id"]: item for item in load("answer_eval.json")["per_question"]
    }
    clauses = {item["clause_id"]: item for item in load("parsed_clauses.json")}
    judge = load(args.judge_name)
    labels_doc = load(args.labels)
    labels = labels_doc["labels"]

    llm_items = judge["llm_judge"].get("items") or []
    if not llm_items:
        raise SystemExit(
            "judge_eval.json 缺少逐条 LLM 分数，请先运行："
            "python scripts/evaluate_judge.py"
        )
    llm_by_id = {item["id"]: item for item in llm_items}

    # labels 文件里显式给出 sample_ids 时以它为准（扩样后 50 条），
    # 否则沿用 evaluate_judge.py 的 20 条分层抽检。
    spotcheck_ids = labels_doc.get("sample_ids") or [
        item["id"] for item in judge["spotcheck"]
    ]
    missing = [item_id for item_id in spotcheck_ids if item_id not in labels]
    if missing:
        raise SystemExit(f"人工 labels 缺少：{', '.join(missing)}")
    missing_llm = [item_id for item_id in spotcheck_ids if item_id not in llm_by_id]
    if missing_llm:
        raise SystemExit(f"LLM 分数缺少：{', '.join(missing_llm)}")

    clause_texts = {
        clause_id: item["text"] for clause_id, item in clauses.items()
    }
    rule_judge = RuleJudge()
    rows = []
    for item_id in spotcheck_ids:
        question = questions[item_id]
        answer = answers[item_id]
        human = {dim: int(labels[item_id][dim]) for dim in DIMENSIONS}
        human["overall"] = sum(human[dim] for dim in DIMENSIONS)
        llm = {dim: int(llm_by_id[item_id][dim]) for dim in DIMENSIONS}
        llm["overall"] = sum(llm[dim] for dim in DIMENSIONS)
        rule = rule_judge.judge(answer, clause_texts)
        rows.append({
            "id": item_id,
            "type": question["type"],
            "question": question["question"],
            "citations": answer["citations"],
            "human": human,
            "llm": llm,
            "rule": {dim: rule[dim] for dim in DIMENSIONS} | {"overall": rule["overall"]},
            "human_note": labels[item_id].get("note", ""),
            "llm_reason": llm_by_id[item_id].get("reason", ""),
        })

    human_vs_llm = compare(rows, "llm")
    human_vs_rule = compare(rows, "rule")
    overall_vs_llm = human_vs_llm["overall"]
    overall_vs_rule = human_vs_rule["overall"]
    pass_agree_llm = human_vs_llm["pass_agreement"]
    pass_agree_rule = human_vs_rule["pass_agreement"]
    human_mean = sum(row["human"]["overall"] for row in rows) / len(rows)
    llm_mean = human_vs_llm["other_mean"]
    rule_mean = human_vs_rule["other_mean"]
    mae_llm = human_vs_llm["mean_abs_overall_diff"]
    mae_rule = human_vs_rule["mean_abs_overall_diff"]

    dimension_differences = [
        row for row in rows
        if any(row["human"][dim] != row["llm"][dim] for dim in DIMENSIONS)
    ]
    exact_dimensions = sum(
        row["human"][dim] == row["llm"][dim]
        for row in rows
        for dim in DIMENSIONS
    )
    total_dimensions = len(rows) * len(DIMENSIONS)

    metrics = {
        "sample_size": len(rows),
        "pass_threshold": PASS_THRESHOLD,
        "human_vs_llm": {
            "dimensions": human_vs_llm["dimensions"],
            "exact_dimension_rate": round(exact_dimensions / total_dimensions, 4),
            "overall": overall_vs_llm,
            "pass_agreement": pass_agree_llm,
            "mean_abs_overall_diff": mae_llm,
            "human_mean": round(human_mean, 4),
            "llm_mean": llm_mean,
        },
        "human_vs_rule": {
            "dimensions": human_vs_rule["dimensions"],
            "overall": overall_vs_rule,
            "pass_agreement": pass_agree_rule,
            "mean_abs_overall_diff": mae_rule,
            "rule_mean": rule_mean,
        },
    }
    # 30 条扩样是作者授权后按 AI 初评合并的，和 LLM 比属于同源，会高估一致率；
    # 因此单独给出「作者逐条确认」子集的数字，README 以这一组为准。
    independent_rows = [
        row for row in rows
        if labels.get(row["id"], {}).get("source") == "author_reviewed"
    ]
    if independent_rows and len(independent_rows) < len(rows):
        independent_llm = compare(independent_rows, "llm")
        independent_rule = compare(independent_rows, "rule")
        metrics["independent_subset"] = {
            "sample_size": len(independent_rows),
            "human_vs_llm": {
                "overall": independent_llm["overall"],
                "pass_agreement": independent_llm["pass_agreement"],
                "mean_abs_overall_diff": independent_llm["mean_abs_overall_diff"],
                "human_mean": round(
                    sum(row["human"]["overall"] for row in independent_rows)
                    / len(independent_rows),
                    4,
                ),
                "llm_mean": independent_llm["other_mean"],
            },
            "human_vs_rule": {
                "overall": independent_rule["overall"],
                "pass_agreement": independent_rule["pass_agreement"],
                "mean_abs_overall_diff": independent_rule["mean_abs_overall_diff"],
                "rule_mean": independent_rule["other_mean"],
            },
        }

    output = {
        "reviewed_at": labels_doc.get("reviewed_at"),
        "note": labels_doc.get("note"),
        "metrics": metrics,
        "rows": rows,
    }
    (DATA / args.json_name).write_text(
        json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    provenance = labels_doc.get("provenance") or {}
    sample_note = provenance_note(provenance)
    lines = [
        f"# 人工抽检与一致率（{len(rows)} 条）",
        "",
        "## 方法",
        "",
        f"- 样本：分层抽检 {len(rows)} 条{sample_note}；",
        "- 评分：正确性 / 忠实度 / 引用支撑 / 拒答，各 0–2 分，总分 ≥ 6 视为通过；",
        "- 人工分数记录在 `data/judge_spotcheck_labels.json`，初评时未参考 LLM 输出；",
        "- 本文件由 `scripts/judge_spotcheck.py` 生成，修改人工分数后重跑即可更新。",
        "",
    ]
    if args.caveat:
        lines.extend([f"> 注意：{args.caveat}", ""])
    lines.extend([
        "## 一致率",
        "",
        "| 维度 | 人工 vs LLM 完全一致 | 相差 ≤1 | 人工 vs 规则 完全一致 | 相差 ≤1 |",
        "|---|---:|---:|---:|---:|",
    ])
    for dim in DIMENSIONS:
        lines.append(
            f"| {DIMENSION_LABELS[dim]} | {pct(human_vs_llm['dimensions'][dim]['exact'])} | "
            f"{pct(human_vs_llm['dimensions'][dim]['within_one'])} | "
            f"{pct(human_vs_rule['dimensions'][dim]['exact'])} | "
            f"{pct(human_vs_rule['dimensions'][dim]['within_one'])} |"
        )
    lines.extend([
        "",
        "| 指标 | 人工 vs LLM | 人工 vs 规则 |",
        "|---|---:|---:|",
        f"| 总分完全一致 | {pct(overall_vs_llm['exact'])} | {pct(overall_vs_rule['exact'])} |",
        f"| 总分相差 ≤1 | {pct(overall_vs_llm['within_one'])} | {pct(overall_vs_rule['within_one'])} |",
        f"| 通过 / 未通过判定一致 | {pct(pass_agree_llm)} | {pct(pass_agree_rule)} |",
        f"| 平均总分差（绝对） | {mae_llm:.2f} | {mae_rule:.2f} |",
        f"| 平均总分 | 人工 {human_mean:.2f} / LLM {llm_mean:.2f} | 人工 {human_mean:.2f} / 规则 {rule_mean:.2f} |",
        "",
        f"- 四维共 {total_dimensions} 个评分点，人工与 LLM 完全一致 {exact_dimensions} 个"
        f"（{pct(exact_dimensions / total_dimensions)}）；",
        f"- 有维度分歧的题目：{len(dimension_differences)} / {len(rows)}。",
    ])
    if "independent_subset" in metrics:
        subset = metrics["independent_subset"]
        lines.extend([
            "",
            f"## 独立人工子集（{subset['sample_size']} 条，作者逐条确认）",
            "",
            "| 指标 | 人工 vs LLM | 人工 vs 规则 |",
            "|---|---:|---:|",
            f"| 总分完全一致 | {pct(subset['human_vs_llm']['overall']['exact'])} | "
            f"{pct(subset['human_vs_rule']['overall']['exact'])} |",
            f"| 通过判定一致 | {pct(subset['human_vs_llm']['pass_agreement'])} | "
            f"{pct(subset['human_vs_rule']['pass_agreement'])} |",
            f"| 平均总分差 | {subset['human_vs_llm']['mean_abs_overall_diff']:.2f} | "
            f"{subset['human_vs_rule']['mean_abs_overall_diff']:.2f} |",
            "",
            "扩样部分与 LLM 同源，50 条口径会高估一致率，对外结论以上表为准。",
        ])
    lines.extend([
        "",
        "## 逐条分数",
        "",
        "| ID | 类型 | 引用 | 规则总分 | LLM（四维 / 总分） | 人工（四维 / 总分） | 人工备注 |",
        "|---|---|---|---:|---|---|---|",
    ])
    for row in rows:
        citations = " ".join(row["citations"]) or "-"
        lines.append(
            f"| {row['id']} | {TYPE_LABELS[row['type']]} | {citations} | "
            f"{row['rule']['overall']} | {dimension_text(row, 'llm')} / {row['llm']['overall']} | "
            f"{dimension_text(row, 'human')} / {row['human']['overall']} | "
            f"{row['human_note']} |"
        )

    lines.extend(["", "## 人工与 LLM 的分歧", ""])
    differences = [
        row for row in rows
        if any(row["human"][dim] != row["llm"][dim] for dim in DIMENSIONS)
    ]
    if not differences:
        lines.append("无维度分歧。")
    for row in differences:
        changed = "，".join(
            f"{DIMENSION_LABELS[dim]} 人工 {row['human'][dim]} / LLM {row['llm'][dim]}"
            for dim in DIMENSIONS
            if row["human"][dim] != row["llm"][dim]
        )
        verdict = (
            f"总分 {row['human']['overall']} vs {row['llm']['overall']}，"
            f"判定 {'通过' if row['human']['overall'] >= PASS_THRESHOLD else '未通过'}"
            f" vs {'通过' if row['llm']['overall'] >= PASS_THRESHOLD else '未通过'}"
        )
        lines.append(
            f"- {row['id']}：{changed}；{verdict}。"
            f"人工备注：{row['human_note']} LLM 理由：{row['llm_reason']}"
        )

    lines.extend(["", "## 人工与规则 judge 的分歧", ""])
    rule_differences = [
        row for row in rows
        if any(row["human"][dim] != row["rule"][dim] for dim in DIMENSIONS)
    ]
    if not rule_differences:
        lines.append("无维度分歧。")
    for row in rule_differences:
        changed = "，".join(
            f"{DIMENSION_LABELS[dim]} 人工 {row['human'][dim]} / 规则 {row['rule'][dim]}"
            for dim in DIMENSIONS
            if row["human"][dim] != row["rule"][dim]
        )
        lines.append(
            f"- {row['id']}：{changed}；总分 人工 {row['human']['overall']} / "
            f"规则 {row['rule']['overall']}。{row['human_note']}"
        )

    rule_lenient = [
        row for row in rows
        if row["rule"]["overall"] - row["human"]["overall"] >= 2
    ]
    rule_lenient_ids = [row["id"] for row in rule_lenient][:5]
    zero_correctness_passed = [
        row for row in rows
        if row["human"]["correctness"] == 0
        and row["human"]["overall"] >= PASS_THRESHOLD
    ]
    zero_ids = [row["id"] for row in zero_correctness_passed]

    lines.extend([
        "",
        "## 结论",
        "",
        f"- 人工平均总分 {human_mean:.2f}（{len(rows)} 条），LLM 平均 {llm_mean:.2f}，"
        f"规则平均 {rule_mean:.2f}；",
        f"- 人工与 LLM 总分完全一致 {pct(overall_vs_llm['exact'])}、"
        f"四维完全一致 {pct(exact_dimensions / total_dimensions)}、"
        f"通过判定一致 {pct(pass_agree_llm)}；人工与规则总分完全一致 "
        f"{pct(overall_vs_rule['exact'])}、通过判定一致 {pct(pass_agree_rule)}；",
        f"- 规则 judge 比人工宽松 ≥2 分的题目：{len(rule_lenient)} 条"
        f"{'（' + '、'.join(rule_lenient_ids) + '）' if rule_lenient_ids else ''}；",
        f"- 正确性为 0 但总分仍 ≥6 的题目：{len(zero_correctness_passed)} 条"
        f"{'（' + '、'.join(zero_ids) + '）' if zero_ids else ''}，"
        "说明 ≥6 的通过线偏松，看通过率时要同时看正确性 0 分的占比；",
    ])
    if "independent_subset" in metrics:
        lines.append(
            f"- 本节 {len(rows)} 条含 {provenance.get('ai_initial_author_delegated', 0)} 条 "
            "AI 初评合并的扩样，与 LLM 同源；"
            f"对外引用一致率请用「独立人工子集」一节的 {provenance.get('author_reviewed', 0)} 条数字。"
        )
    text = "\n".join(lines)
    if args.reviewer != "人工":
        text = text.replace("人工", args.reviewer)
    (DATA / args.md_name).write_text(text, encoding="utf-8")

    print(json.dumps(metrics, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

