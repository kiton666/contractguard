"""FastAPI 接口契约：健康检查、合同列表、示例与提问。

用 hash 降级模式启动，避免在测试里加载 BGE / Cross-Encoder。
"""

from __future__ import annotations

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient

from app.main import create_app


@pytest.fixture(scope="module")
def client():
    with TestClient(create_app(mode="hash")) as test_client:
        yield test_client


def test_health_reports_hash_mode(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["mode"] == "hash"
    assert data["contracts"] == 30
    assert data["clauses"] == 360


def test_contracts_list(client):
    response = client.get("/api/contracts")
    assert response.status_code == 200
    contracts = response.json()["contracts"]
    assert len(contracts) == 30
    first = contracts[0]
    assert {"id", "type", "title", "clause_count"} <= set(first)


def test_examples_are_scoped_to_contract(client):
    response = client.get("/api/examples", params={"contract_id": "lease_001"})
    assert response.status_code == 200
    examples = response.json()["examples"]
    assert examples
    assert all("lease_001" in item["contract_ids"] for item in examples)

    missing = client.get("/api/examples", params={"contract_id": "lease_999"})
    assert missing.status_code == 404


def test_ask_factoid_returns_citation_details(client):
    response = client.post(
        "/api/ask",
        json={
            "question": "租赁期限从什么时候到什么时候？",
            "contract_ids": ["lease_001"],
        },
    )
    assert response.status_code == 200
    data = response.json()
    assert data["refused"] is False
    assert data["contract_ids"] == ["lease_001"]
    assert data["citations"]
    citation = data["citations"][0]
    assert citation["contract_id"] == "lease_001"
    assert citation["heading"]
    assert citation["text"]
    assert isinstance(citation["risk_labels"], list)


def test_ask_comparison_cites_both_contracts(client):
    response = client.post(
        "/api/ask",
        json={
            "question": "对比 service_007 和 service_008 在「保密期限」上的约定有什么差异？",
            "contract_ids": [],
        },
    )
    assert response.status_code == 200
    data = response.json()
    assert data["question_type"] == "comparison"
    assert data["refused"] is False
    assert {item["contract_id"] for item in data["citations"]} == {
        "service_007",
        "service_008",
    }


def test_ask_unanswerable_is_refused(client):
    response = client.post(
        "/api/ask",
        json={
            "question": "合同是否约定了设备保险的免赔额？",
            "contract_ids": ["lease_001"],
        },
    )
    assert response.status_code == 200
    data = response.json()
    assert data["refused"] is True
    assert data["refusal_reason"]
    assert data["citations"] == []


def test_ask_requires_scope(client):
    response = client.post("/api/ask", json={"question": "租金是多少？"})
    assert response.status_code == 400
    assert "合同" in response.json()["detail"]


def test_ask_rejects_unknown_contract(client):
    response = client.post(
        "/api/ask",
        json={"question": "租金是多少？", "contract_ids": ["lease_999"]},
    )
    assert response.status_code == 400
    assert "lease_999" in response.json()["detail"]


def test_ask_requires_two_distinct_contracts_for_comparison(client):
    response = client.post(
        "/api/ask",
        json={
            "question": "对比这两份合同的租金差异",
            "contract_ids": ["lease_001", "lease_001"],
        },
    )
    assert response.status_code == 400


def test_index_page_is_served(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "ContractGuard" in response.text
