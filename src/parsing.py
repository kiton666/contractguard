"""Markdown 合同解析与条款切分。

合同结构约定：
    # 标题
    合同编号：LEASE-001
    甲方（出租方）：...
    乙方（承租方）：...
    签订日期：...
    合同类型：租赁

    ## 第 1 条 租赁标的
    正文...

解析器只依赖 Markdown 标题和“第 N 条”规则，不读取 contracts.json 的条款内容，
避免用标注结果反向生成解析结果。
"""

from __future__ import annotations

import re
from pathlib import Path

TITLE_PREFIX = "# "
CLAUSE_RE = re.compile(r"^##\s*第\s*(\d+)\s*条\s*(.+?)\s*$")
META_RE = re.compile(r"^([^：:]+)[：:]\s*(.*)$")
TYPE_MAP = {"租赁": "lease", "采购": "procurement", "服务": "service"}


def normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def parse_contract(path: Path) -> dict:
    """解析一份 Markdown 合同，返回合同元数据和条款列表。"""
    contract_id = path.stem
    lines = path.read_text(encoding="utf-8").splitlines()
    title = ""
    meta: dict[str, str] = {}
    clauses: list[dict] = []
    current: dict | None = None
    body: list[str] = []

    def flush():
        nonlocal current, body
        if current is None:
            return
        text = normalize_text(" ".join(body))
        current["text"] = text
        current["char_count"] = len(text)
        clauses.append(current)
        current = None
        body = []

    for line in lines:
        stripped = line.strip()
        if stripped.startswith(TITLE_PREFIX) and not title:
            title = stripped[len(TITLE_PREFIX):].strip()
            continue
        match = CLAUSE_RE.match(stripped)
        if match:
            flush()
            number = int(match.group(1))
            current = {
                "id": f"{contract_id}_c{number:02d}",
                "number": number,
                "no": f"第 {number} 条",
                "heading": match.group(2).strip(),
                "page": None,
            }
            continue
        if current is not None:
            body.append(line)
            continue
        meta_match = META_RE.match(stripped)
        if meta_match:
            meta[meta_match.group(1).strip()] = meta_match.group(2).strip()
    flush()

    party_a_key = next((key for key in meta if key.startswith("甲方")), "")
    party_b_key = next((key for key in meta if key.startswith("乙方")), "")
    type_label = meta.get("合同类型", "")
    contract_type = TYPE_MAP.get(type_label, contract_id.split("_")[0])
    contract_no = meta.get("合同编号", "")

    return {
        "contract_id": contract_id,
        "contract_no": contract_no,
        "title": title,
        "contract_type": contract_type,
        "type_label": type_label,
        "party_a": meta.get(party_a_key, ""),
        "party_b": meta.get(party_b_key, ""),
        "party_a_label": party_a_key,
        "party_b_label": party_b_key,
        "sign_date": meta.get("签订日期", ""),
        "source_file": f"contracts/{path.name}",
        "clauses": clauses,
    }


def parse_all(contract_dir: Path) -> list[dict]:
    paths = sorted(contract_dir.glob("*.md"))
    return [parse_contract(path) for path in paths]
