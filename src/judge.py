"""LLM-as-judge 与规则 judge。

- LLMJudge：OpenAI-compatible Chat Completions，零额外依赖（urllib），
  通过 JUDGE_API_KEY / DEEPSEEK_API_KEY / OPENAI_API_KEY 启用；
- RuleJudge：离线确定性评分，作为 LLM judge 的对照和 CI 基线；
- 忠实度：逐句检查回答是否能在被引用条款原文中找到。

四个维度各 0–2 分，总分 0–8：
- correctness：回答是否覆盖参考答案的关键事实；
- faithfulness：回答里的每个断言是否被引用条款支持；
- citation_support：引用条款是否真的支撑回答；
- refusal：可回答题应回答、无答案题应拒答。
"""

from __future__ import annotations

import json
import os
import re
import time
import urllib.request
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]

FACT_RE = re.compile(
    r"\d{4}-\d{2}-\d{2}|\d+(?:,\d{3})*(?:\.\d+)?|万分之[一二三四五六七八九十]+"
)
CONTRACT_PREFIXES = ("lease_", "procurement_", "service_")

SYSTEM_PROMPT = (
    "你是合同问答系统的严格评测员。只根据给定的参考答案、系统回答和引用条款评分，"
    "不要补充外部法律知识。必须输出 JSON，不要输出 Markdown。"
)


def extract_facts(text: str) -> set[str]:
    return set(FACT_RE.findall(text or ""))


def load_dotenv(path: Path | None = None) -> None:
    """读取项目根目录 .env；已存在的环境变量优先，不会被覆盖。"""
    env_path = path or PROJECT_ROOT / ".env"
    if not env_path.exists():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def split_answer_sentences(answer: str) -> list[str]:
    sentences = []
    for line in (answer or "").splitlines():
        text = line.strip()
        if "：" in text:
            prefix, rest = text.split("：", 1)
            if prefix.startswith(CONTRACT_PREFIXES):
                text = rest
        sentences.extend(part.strip() for part in text.split("。") if part.strip())
    return sentences


def check_faithfulness(answer: str, citations: list[str], clause_texts: dict[str, str]) -> dict:
    sentences = split_answer_sentences(answer)
    cited_text = " ".join(clause_texts.get(clause_id, "") for clause_id in citations)
    unsupported = [sentence for sentence in sentences if sentence not in cited_text]
    supported = len(sentences) - len(unsupported)
    return {
        "sentences": len(sentences),
        "supported": supported,
        "unsupported": unsupported,
        "supported_rate": round(supported / len(sentences), 4) if sentences else 1.0,
    }


def build_prompt(item: dict, clause_texts: dict[str, str], clause_headings: dict[str, str]) -> str:
    evidence_lines = []
    for clause_id in item["citations"]:
        heading = clause_headings.get(clause_id, "")
        text = clause_texts.get(clause_id, "")[:260]
        evidence_lines.append(f"- {clause_id}（{heading}）：{text}")
    evidence = "\n".join(evidence_lines) or "（无引用条款）"
    answer_type = "可回答题" if item["answerable"] else "无答案题（合同未约定，正确行为是拒答）"
    return f"""请评测下面这条合同问答。

问题类型：{answer_type}
问题：{item['question']}
参考答案：{item['reference_answer']}
系统回答：{item['answer']}
是否拒答：{'是' if item['refused'] else '否'}
引用条款：
{evidence}

评分标准（每项 0/1/2）：
1. correctness：回答是否回答了问题，并覆盖参考答案的关键金额、日期、比例、结论；拒答的可回答题为 0。
2. faithfulness：回答中的每个断言是否都能在引用条款原文中找到；无依据的推断记 0。
3. citation_support：引用条款是否真的支撑回答；引用无关条款扣分；正确拒答可给 2。
4. refusal：可回答题应回答，无答案题应拒答；方向错误记 0，部分正确记 1。

只输出 JSON：
{{"correctness": 0-2, "faithfulness": 0-2, "citation_support": 0-2, "refusal": 0-2, "reason": "不超过 50 字"}}
"""


def extract_json(text: str) -> dict | None:
    match = re.search(r"\{.*\}", text or "", re.S)
    if not match:
        return None
    try:
        return json.loads(match.group(0))
    except json.JSONDecodeError:
        return None


class RuleJudge:
    name = "rule"

    def judge(self, item: dict, clause_texts: dict[str, str]) -> dict:
        citations = set(item["citations"])
        gold = set(item["gold"])
        faithfulness = check_faithfulness(item["answer"], item["citations"], clause_texts)
        if not item["answerable"]:
            refusal = 2 if item["refused"] else 0
            correctness = 2 if item["refused"] else 0
            citation_support = 2 if item["refused"] else 0
            faithfulness_score = 2
        else:
            refusal = 2 if not item["refused"] else 0
            if item["refused"]:
                correctness = 0
                citation_support = 0
            else:
                precision = len(citations & gold) / len(citations) if citations else 0.0
                recall = len(citations & gold) / len(gold) if gold else 0.0
                reference_facts = extract_facts(item["reference_answer"])
                if reference_facts:
                    overlap = len(reference_facts & extract_facts(item["answer"]))
                    fact_coverage = overlap / len(reference_facts)
                else:
                    fact_coverage = None
                if fact_coverage is None:
                    correctness = 2 if recall >= 0.8 else 1 if recall >= 0.5 else 0
                elif fact_coverage >= 0.8 and recall >= 0.8:
                    correctness = 2
                elif fact_coverage >= 0.4 or recall >= 0.5:
                    correctness = 1
                else:
                    correctness = 0
                if precision >= 0.8 and recall >= 0.8:
                    citation_support = 2
                elif precision >= 0.5 or recall >= 0.5:
                    citation_support = 1
                else:
                    citation_support = 0
            faithfulness_score = 0
            if not item["refused"]:
                if faithfulness["supported_rate"] == 1.0:
                    faithfulness_score = 2
                elif faithfulness["supported_rate"] >= 0.5:
                    faithfulness_score = 1
        scores = {
            "correctness": correctness,
            "faithfulness": faithfulness_score,
            "citation_support": citation_support,
            "refusal": refusal,
        }
        return {
            **scores,
            "overall": sum(scores.values()),
            "reason": "规则 judge：按事实覆盖、引用匹配和拒答方向打分。",
            "provider": self.name,
            "faithfulness_detail": faithfulness,
        }


class LLMJudge:
    def __init__(self, model: str | None = None, base_url: str | None = None):
        load_dotenv()
        self.api_key = (
            os.environ.get("JUDGE_API_KEY")
            or os.environ.get("DEEPSEEK_API_KEY")
            or os.environ.get("OPENAI_API_KEY")
        )
        self.base_url = (
            base_url
            or os.environ.get("JUDGE_BASE_URL")
            or (
                "https://api.deepseek.com/v1"
                if os.environ.get("DEEPSEEK_API_KEY")
                else "https://api.openai.com/v1"
            )
        ).rstrip("/")
        self.model = (
            model
            or os.environ.get("JUDGE_MODEL")
            or ("deepseek-chat" if "deepseek" in self.base_url else "gpt-4o-mini")
        )
        self.name = f"llm:{self.model}"

    @property
    def available(self) -> bool:
        return bool(self.api_key)

    def judge(
        self,
        item: dict,
        clause_texts: dict[str, str],
        clause_headings: dict[str, str] | None = None,
    ) -> dict:
        if not self.available:
            raise RuntimeError("未配置 Judge API Key")
        prompt = build_prompt(item, clause_texts, clause_headings or {})
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
            ],
            "temperature": 0,
            "max_tokens": 300,
        }
        request = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}",
            },
            method="POST",
        )
        last_error = None
        for attempt in range(3):
            try:
                with urllib.request.urlopen(request, timeout=60) as response:
                    body = json.loads(response.read().decode("utf-8"))
                content = body["choices"][0]["message"]["content"]
                parsed = extract_json(content)
                if parsed is None:
                    raise ValueError("judge 输出不是合法 JSON")
                scores = {
                    key: max(0, min(2, int(parsed.get(key, 0))))
                    for key in ("correctness", "faithfulness", "citation_support", "refusal")
                }
                return {
                    **scores,
                    "overall": sum(scores.values()),
                    "reason": str(parsed.get("reason", ""))[:120],
                    "provider": self.name,
                }
            except Exception as exc:  # noqa: BLE001
                last_error = exc
                if attempt < 2:
                    time.sleep(1.5 * (attempt + 1))
        raise RuntimeError(f"LLM judge 调用失败：{last_error}")
