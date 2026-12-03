"""合同范围解析：显式编号优先，其次当前合同上下文。"""

from __future__ import annotations

import re

from answer import detect_question_type

CONTRACT_ID_RE = re.compile(r"(?:lease|procurement|service)_\d{3}")


def extract_contract_ids(text: str) -> list[str]:
    return list(dict.fromkeys(CONTRACT_ID_RE.findall(text or "")))


def resolve_contracts(
    text: str, current_contract_ids: list[str] | None = None
) -> tuple[list[str], str]:
    """返回 (合同范围, 解析方式)。

    - explicit：问题里写了合同编号；
    - context：问题没写编号，使用当前打开/选中的合同；
    - missing：两者都没有，需要先向用户澄清。
    """
    explicit = extract_contract_ids(text)
    if explicit:
        return explicit, "explicit"
    if current_contract_ids:
        return list(current_contract_ids), "context"
    return [], "missing"


__all__ = ["extract_contract_ids", "resolve_contracts", "detect_question_type"]
