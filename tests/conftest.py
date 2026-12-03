"""pytest 共享配置：把 src 加入导入路径，并提供只读数据 fixture。"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
DATA = ROOT / "data"

if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))


def read_json(name: str):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


@pytest.fixture(scope="session")
def contracts() -> list[dict]:
    return read_json("contracts.json")


@pytest.fixture(scope="session")
def questions() -> list[dict]:
    return read_json("questions.json")


@pytest.fixture(scope="session")
def clauses() -> list[dict]:
    return read_json("parsed_clauses.json")


@pytest.fixture(scope="session")
def paraphrases() -> list[dict]:
    return read_json("questions_paraphrase.json")


@pytest.fixture(scope="session")
def unanswerable_paraphrases() -> list[dict]:
    return read_json("questions_paraphrase_unanswerable.json")
