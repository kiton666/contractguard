"""生成人工抽检扩样（20 → 50 条）的待标注表。

现有 20 条人工标签已经作者确认；本脚本按题型分层再选 30 条，输出：
- `data/judge_spotcheck_review.md`：逐条给出问题、参考答案、系统回答、
  引用条款原文与规则 judge 分数，**不显示 LLM judge 分数**，避免影响人工判断；
- `data/judge_spotcheck_candidates.json`：30 条的 ID、我的初评分数占位，
  供作者逐条确认后再合并进 `judge_spotcheck_labels.json`。

选样是确定性的：每个题型内按 ID 排序、排除已标注的题后等距抽取，
不按分数好坏挑选，避免把一致率算出偏差。
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
DIMENSIONS = ("correctness", "faithfulness", "citation_support", "refusal")
TYPE_LABELS = {
    "factoid": "事实型",
    "comparison": "对比型",
    "multi_hop": "多跳型",
    "unanswerable": "无答案型",
}
# 50 条 = 现有 20 条（每类 5 条）+ 新增 30 条；新增数量按题型分配。
ADD_PER_TYPE = {"factoid": 8, "comparison": 8, "multi_hop": 7, "unanswerable": 7}
CLAUSE_PREVIEW = 320


def load(name: str):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def spread(ids: list[str], count: int) -> list[str]:
    """在题型内等距抽取，保证覆盖整份题集而不是只看开头几条。"""
    if count >= len(ids):
        return ids
    step = len(ids) / count
    return [ids[int(index * step)] for index in range(count)]


def main() -> None:
    questions = {item["id"]: item for item in load("questions.json")}
    answers = {item["id"]: item for item in load("answer_eval.json")["per_question"]}
    clauses = {item["clause_id"]: item for item in load("parsed_clauses.json")}
    labels_doc = load("judge_spotcheck_labels.json")
    existing = set(labels_doc["labels"])

    grouped: dict[str, list[str]] = {key: [] for key in ADD_PER_TYPE}
    for question_id, item in sorted(questions.items()):
        if question_id in existing or item["type"] not in grouped:
            continue
        grouped[item["type"]].append(question_id)

    picked: list[str] = []
    for question_type, count in ADD_PER_TYPE.items():
        picked.extend(spread(grouped[question_type], count))

    # 重跑时保留已经写好的初评分数和确认状态，避免覆盖作者确认到一半的内容。
    previous = {}
    previous_doc = {}
    candidates_path = DATA / "judge_spotcheck_candidates.json"
    if candidates_path.exists():
        previous_doc = json.loads(candidates_path.read_text(encoding="utf-8"))
        previous = {item["id"]: item for item in previous_doc["candidates"]}

    candidates = []
    for question_id in sorted(picked):
        question = questions[question_id]
        answer = answers[question_id]
        cited = []
        for clause_id in answer["citations"]:
            clause = clauses.get(clause_id, {})
            cited.append({
                "clause_id": clause_id,
                "heading": clause.get("heading", ""),
                "text": clause.get("text", ""),
            })
        candidates.append({
            "id": question_id,
            "type": question["type"],
            "question": question["question"],
            "reference_answer": question.get("reference_answer", ""),
            "answer": answer["answer"],
            "refused": answer["refused"],
            "citations": cited,
            "initial": (previous.get(question_id) or {}).get(
                "initial", {key: None for key in DIMENSIONS}
            ),
            "initial_note": (previous.get(question_id) or {}).get("initial_note", ""),
            "confirmed": (previous.get(question_id) or {}).get("confirmed", False),
        })

    (DATA / "judge_spotcheck_candidates.json").write_text(
        json.dumps({
            "note": "30 条扩样候选，initial 为 AI 初评。"
                    "确认后把分数合并进 judge_spotcheck_labels.json 的 labels。",
            "rubric": labels_doc["rubric"],
            "reviewed_at": previous_doc.get("reviewed_at"),
            "confirmed_by_author": previous_doc.get("confirmed_by_author", False),
            "confirmation": previous_doc.get("confirmation"),
            "candidates": candidates,
        }, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    lines = [
        "# 人工抽检扩样（30 条）",
        "",
        "现有 20 条已确认标签不动；这里按题型分层再抽 30 条，扩到 50 条。",
        "每条给出问题、参考答案、系统回答、引用条款原文，"
        "**不给 LLM judge 分数**，避免影响判断。",
        "",
        "评分口径：正确性 / 忠实度 / 引用支撑 / 拒答，各 0–2 分，总分 ≥ 6 视为通过。",
        "确认方式：在 `data/judge_spotcheck_candidates.json` 里把 `confirmed` 改成 true，"
        "或直接改 `initial` 的四维分数，然后告诉我，我合并进 labels 并重算一致率。",
        "",
    ]
    if previous_doc.get("confirmed_by_author"):
        lines.extend([
            f"> 确认状态：{previous_doc.get('confirmation') or '已确认'}。",
            "",
        ])
    for index, item in enumerate(candidates, 1):
        lines.extend([
            f"## {index}. {item['id']}（{TYPE_LABELS[item['type']]}）",
            "",
            f"- 问题：{item['question']}",
            f"- 参考答案：{item['reference_answer'] or '（无答案题，应拒答）'}",
            f"- 系统回答：{item['answer'] or '（拒答）'}",
            f"- 是否拒答：{'是' if item['refused'] else '否'}",
            "- 引用条款：",
        ])
        if not item["citations"]:
            lines.append("  - （无引用）")
        for clause in item["citations"]:
            text = clause["text"][:CLAUSE_PREVIEW]
            suffix = "…" if len(clause["text"]) > CLAUSE_PREVIEW else ""
            lines.append(f"  - `{clause['clause_id']}` {clause['heading']}：{text}{suffix}")
        if all(value is not None for value in item["initial"].values()):
            total = sum(item["initial"].values())
            lines.append(
                f"- AI 初评（待确认）：正确性 {item['initial']['correctness']} / "
                f"忠实度 {item['initial']['faithfulness']} / "
                f"引用支撑 {item['initial']['citation_support']} / "
                f"拒答 {item['initial']['refusal']}，总分 {total}"
            )
            if item["initial_note"]:
                lines.append(f"- 备注：{item['initial_note']}")
        lines.append("")

    (DATA / "judge_spotcheck_review.md").write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps({
        "candidates": len(candidates),
        "by_type": {
            key: sum(item["type"] == key for item in candidates) for key in ADD_PER_TYPE
        },
        "ids": [item["id"] for item in candidates],
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
