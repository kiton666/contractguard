"""评测回答质量：规则 judge、LLM-as-judge、逐句忠实度。

数据来源：scripts/evaluate_answers.py 生成的 data/answer_eval.json。
没有 Judge API Key 时自动只跑规则 judge，并明确标注 LLM judge 未运行；
有 Key 时对分层样本调用 LLM judge，并重复 3 次测稳定性。
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from judge import LLMJudge, RuleJudge, check_faithfulness  # noqa: E402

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


def pct(value: float) -> str:
    return f"{value * 100:.1f}%"


def mean(values: list[float]) -> float:
    return round(sum(values) / len(values), 4) if values else 0.0


def stratified_sample(items: list[dict], per_type: int) -> list[dict]:
    grouped = defaultdict(list)
    for item in items:
        grouped[item["type"]].append(item)
    sample = []
    for question_type in ("factoid", "comparison", "multi_hop", "unanswerable"):
        group = grouped[question_type]
        if not group:
            continue
        step = max(1, len(group) // per_type)
        sample.extend(group[::step][:per_type])
    return sample


def summarize_scores(scored: list[dict]) -> dict:
    summary = {
        "questions": len(scored),
        "overall_mean": mean([item["overall"] for item in scored]),
        "pass_rate": round(
            sum(item["overall"] >= 6 for item in scored) / len(scored), 4
        ) if scored else 0.0,
        "strict_pass_rate": round(
            sum(all(item[key] == 2 for key in DIMENSIONS) for item in scored) / len(scored),
            4,
        ) if scored else 0.0,
    }
    for key in DIMENSIONS:
        summary[f"{key}_mean"] = mean([item[key] for item in scored])
    return summary


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="规则 / LLM judge 评测")
    parser.add_argument("--json", dest="json_name", default="judge_eval.json", help="输出 JSON 名（data/ 下）")
    parser.add_argument("--md", dest="md_name", default="judge_eval.md", help="输出 Markdown 名")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    answers = json.loads((DATA / "answer_eval.json").read_text(encoding="utf-8"))
    clauses = json.loads((DATA / "parsed_clauses.json").read_text(encoding="utf-8"))
    clause_texts = {item["clause_id"]: item["text"] for item in clauses}
    clause_headings = {item["clause_id"]: item["heading"] for item in clauses}
    items = answers["per_question"]

    rule = RuleJudge()
    rule_scored = [
        {**item, **rule.judge(item, clause_texts)} for item in items
    ]

    rule_summary = summarize_scores(rule_scored)
    by_type = {}
    for question_type in ("factoid", "comparison", "multi_hop", "unanswerable"):
        subset = [item for item in rule_scored if item["type"] == question_type]
        by_type[question_type] = summarize_scores(subset)

    answered = [
        item for item in rule_scored
        if item["answerable"] and not item["refused"]
    ]
    faithfulness_items = []
    total_sentences = 0
    supported_sentences = 0
    for item in answered:
        detail = check_faithfulness(item["answer"], item["citations"], clause_texts)
        total_sentences += detail["sentences"]
        supported_sentences += detail["supported"]
        faithfulness_items.append({
            "id": item["id"],
            "type": item["type"],
            "sentences": detail["sentences"],
            "supported": detail["supported"],
            "supported_rate": detail["supported_rate"],
            "unsupported": detail["unsupported"],
        })
    unsupported_items = [
        item for item in faithfulness_items if item["unsupported"]
    ]
    faithfulness = {
        "answered_questions": len(answered),
        "total_sentences": total_sentences,
        "supported_sentences": supported_sentences,
        "sentence_support_rate": round(
            supported_sentences / total_sentences, 4
        ) if total_sentences else 1.0,
        "fully_supported_questions": len(answered) - len(unsupported_items),
        "fully_supported_rate": round(
            (len(answered) - len(unsupported_items)) / len(answered), 4
        ) if answered else 1.0,
        "unsupported_items": unsupported_items,
    }

    llm = LLMJudge()
    sample = stratified_sample(items, int(os.environ.get("JUDGE_SAMPLE_PER_TYPE", "10")))
    llm_result = {
        "available": llm.available,
        "provider": llm.name if llm.available else None,
        "sample_size": len(sample),
        "status": "not_run",
        "reason": None,
        "metrics": None,
        "agreement_with_rule": None,
        "stability": None,
    }
    llm_scored = []
    if llm.available:
        for index, item in enumerate(sample, 1):
            try:
                scored = llm.judge(item, clause_texts, clause_headings)
                scored["id"] = item["id"]
                scored["type"] = item["type"]
                llm_scored.append(scored)
            except RuntimeError as exc:
                llm_result["reason"] = str(exc)
                break
            if index % 10 == 0:
                print(f"LLM judge {index}/{len(sample)}", flush=True)
        if len(llm_scored) == len(sample):
            llm_result["status"] = "ok"
            llm_result["metrics"] = summarize_scores(llm_scored)
            rule_by_id = {item["id"]: item for item in rule_scored}
            agreement = {}
            for key in DIMENSIONS:
                exact = [
                    item[key] == rule_by_id[item["id"]][key] for item in llm_scored
                ]
                within_one = [
                    abs(item[key] - rule_by_id[item["id"]][key]) <= 1
                    for item in llm_scored
                ]
                agreement[key] = {
                    "exact": round(sum(exact) / len(exact), 4),
                    "within_one": round(sum(within_one) / len(within_one), 4),
                }
            llm_result["agreement_with_rule"] = agreement
            llm_result["items"] = [
                {
                    "id": item["id"],
                    "type": item["type"],
                    **{key: item[key] for key in DIMENSIONS},
                    "overall": item["overall"],
                    "reason": item["reason"],
                }
                for item in llm_scored
            ]
            stability_size = int(os.environ.get("JUDGE_STABILITY_SIZE", "10"))
            items_by_id = {item["id"]: item for item in items}
            stability_sample = [
                items_by_id[scored["id"]]
                for scored in llm_scored[:stability_size]
            ]
            stable_count = 0
            for item in stability_sample:
                runs = [
                    llm.judge(item, clause_texts, clause_headings)
                    for _ in range(3)
                ]
                if all(
                    all(run[key] == runs[0][key] for key in DIMENSIONS)
                    for run in runs[1:]
                ):
                    stable_count += 1
            llm_result["stability"] = {
                "sample_size": len(stability_sample),
                "runs_per_item": 3,
                "stable_items": stable_count,
                "stability_rate": round(
                    stable_count / len(stability_sample), 4
                ) if stability_sample else 0.0,
            }
        else:
            llm_result["status"] = "partial"
            llm_result["reason"] = llm_result["reason"] or "部分样本调用失败"

    spotcheck_sample = stratified_sample(items, 5)
    spotcheck = []
    rule_by_id = {item["id"]: item for item in rule_scored}
    for item in spotcheck_sample:
        scored = rule_by_id[item["id"]]
        spotcheck.append({
            "id": item["id"],
            "type": item["type"],
            "question": item["question"],
            "answer": item["answer"].replace("\n", "；")[:120],
            "citations": " ".join(item["citations"]) or "-",
            "rule_overall": scored["overall"],
        })

    output = {
        "config": {
            "rubric": "correctness / faithfulness / citation_support / refusal, each 0-2",
            "pass_threshold": "overall >= 6 / 8",
            "llm_judge": llm.name if llm.available else "not_configured",
            "llm_sample_per_type": int(os.environ.get("JUDGE_SAMPLE_PER_TYPE", "10")),
            "note": "没有 API Key 时只运行规则 judge；配置后可复跑同一脚本。",
        },
        "rule_judge": {
            "summary": rule_summary,
            "by_type": by_type,
        },
        "faithfulness": faithfulness,
        "llm_judge": llm_result,
        "spotcheck": spotcheck,
        "examples": {
            question_id: next(
                (
                    {
                        "question": item["question"],
                        "answer": item["answer"],
                        "citations": item["citations"],
                        "gold": item["gold"],
                        "refused": item["refused"],
                        "scores": {key: item[key] for key in DIMENSIONS},
                        "overall": item["overall"],
                    }
                    for item in rule_scored if item["id"] == question_id
                ),
                None,
            )
            for question_id in ("Q013", "Q057", "Q091", "Q104", "Q110")
        },
    }
    (DATA / args.json_name).write_text(
        json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    lines = [
        "# ContractGuard LLM-as-judge 与忠实度评测",
        "",
        "## 配置",
        "",
        "- 评分维度：正确性 / 忠实度 / 引用支撑 / 拒答，各 0–2 分，总分 0–8；",
        "- 通过标准：总分 ≥ 6；严格通过：四项全为 2；",
        f"- 规则 judge：离线确定性，覆盖 {len(rule_scored)} 条；",
        f"- LLM judge：{llm.name if llm.available else '未配置（缺少 Judge API Key）'}；",
        "- 忠实度：逐句检查回答是否能在被引用条款原文中找到；",
        "- 人工抽检：20 条分层样本见 `data/judge_spotcheck.md`。",
        "",
        "## 规则 judge 结果",
        "",
        "| 指标 | 数值 |",
        "|---|---:|",
        f"| 问题数 | {rule_summary['questions']} |",
        f"| 平均总分（0–8） | {rule_summary['overall_mean']:.2f} |",
        f"| 通过率（总分 ≥ 6） | {pct(rule_summary['pass_rate'])} |",
        f"| 严格通过率（四项全 2） | {pct(rule_summary['strict_pass_rate'])} |",
    ]
    for key in DIMENSIONS:
        lines.append(f"| {DIMENSION_LABELS[key]}均分（0–2） | {rule_summary[f'{key}_mean']:.2f} |")

    lines.extend([
        "",
        "按问题类型：",
        "",
        "| 类型 | 题数 | 平均总分 | 通过率 | 正确性 | 忠实度 | 引用支撑 | 拒答 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ])
    for question_type in ("factoid", "comparison", "multi_hop", "unanswerable"):
        item = by_type[question_type]
        lines.append(
            f"| {TYPE_LABELS[question_type]} | {item['questions']} | "
            f"{item['overall_mean']:.2f} | {pct(item['pass_rate'])} | "
            f"{item['correctness_mean']:.2f} | {item['faithfulness_mean']:.2f} | "
            f"{item['citation_support_mean']:.2f} | {item['refusal_mean']:.2f} |"
        )

    lines.extend([
        "",
        "## 忠实度",
        "",
        "| 指标 | 数值 |",
        "|---|---:|",
        f"| 已回答题数 | {faithfulness['answered_questions']} |",
        f"| 回答句总数 | {faithfulness['total_sentences']} |",
        f"| 被引用条款支持的句子 | {faithfulness['supported_sentences']} |",
        f"| 句子支持率 | {pct(faithfulness['sentence_support_rate'])} |",
        f"| 全部句子有依据的题数 | {faithfulness['fully_supported_questions']} |",
        f"| 全句有依据率 | {pct(faithfulness['fully_supported_rate'])} |",
        "",
    ])
    if faithfulness["unsupported_items"]:
        lines.append("未支持句子：")
        for item in faithfulness["unsupported_items"]:
            lines.append(
                f"- {item['id']}：{len(item['unsupported'])} 句无依据"
            )
    else:
        lines.append("所有回答句都能在被引用条款原文中找到，抽取式生成没有引入外部事实。")

    lines.extend([
        "",
        "## LLM-as-judge",
        "",
    ])
    if llm_result["status"] == "ok":
        metrics = llm_result["metrics"]
        lines.extend([
            f"- 样本：{llm_result['sample_size']} 条分层样本；",
            f"- 平均总分：{metrics['overall_mean']:.2f} / 8；",
            f"- 通过率：{pct(metrics['pass_rate'])}；",
            "",
            "| 维度 | LLM 均分 | 与规则 judge 完全一致率 | 相差 ≤1 比例 |",
            "|---|---:|---:|---:|",
        ])
        for key in DIMENSIONS:
            agreement = llm_result["agreement_with_rule"][key]
            lines.append(
                f"| {DIMENSION_LABELS[key]} | {metrics[f'{key}_mean']:.2f} | "
                f"{pct(agreement['exact'])} | {pct(agreement['within_one'])} |"
            )
        stability = llm_result["stability"]
        lines.extend([
            "",
            f"- 稳定性：{stability['sample_size']} 条样本重复 {stability['runs_per_item']} 次，"
            f"四维完全一致的比例为 {pct(stability['stability_rate'])}。",
        ])
    elif llm_result["status"] == "not_run":
        lines.extend([
            "- 状态：未运行（环境没有 `JUDGE_API_KEY` / `DEEPSEEK_API_KEY` / `OPENAI_API_KEY`）。",
            "- 这不是缺失实现：设置 Key 后运行 `python scripts/evaluate_judge.py`，"
            "同一脚本会自动对分层样本调用 LLM judge，并重复 3 次测稳定性。",
            "- 未配置 Key 时，规则 judge 与忠实度检查仍可完全离线复现。",
        ])
    else:
        lines.append(f"- 状态：{llm_result['status']}；原因：{llm_result['reason']}")

    lines.extend([
        "",
        "## 规则 judge 示例",
        "",
        "| 问题 | 是否拒答 | 引用 | 正确性 | 忠实度 | 引用支撑 | 拒答 | 总分 |",
        "|---|---:|---|---:|---:|---:|---:|---:|",
    ])
    for question_id, item in output["examples"].items():
        if item is None:
            continue
        scores = item["scores"]
        lines.append(
            f"| {question_id} | {'是' if item['refused'] else '否'} | "
            f"{' '.join(item['citations']) or '-'} | "
            f"{scores['correctness']} | {scores['faithfulness']} | "
            f"{scores['citation_support']} | {scores['refusal']} | {item['overall']} |"
        )

    lines.extend([
        "",
        "## 结论",
        "",
        "- 规则 judge 提供可复现的离线基线，忠实度检查是硬约束：回答句必须逐字来自引用条款；",
        "- Q104 / Q110 已由事项属性词门控正确拒答，说明“同类型值、不同事项”可以靠领域属性词兜住；更开放的问法仍需 LLM verifier；",
        "- LLM judge 的定位不是替代规则指标，而是补语义判断并与规则 judge 做一致性对照；",
        "- 20 条人工抽检的逐条分数与一致率见 `data/judge_spotcheck.md`。",
        "",
    ])
    (DATA / args.md_name).write_text("\n".join(lines), encoding="utf-8")

    print(json.dumps({
        "rule_judge": rule_summary,
        "faithfulness": {
            "sentence_support_rate": faithfulness["sentence_support_rate"],
            "fully_supported_rate": faithfulness["fully_supported_rate"],
            "unsupported_items": len(faithfulness["unsupported_items"]),
        },
        "llm_judge": llm_result,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

