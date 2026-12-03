"""上传 PDF 的接口契约：解析、按页引用、会话清理。"""

from __future__ import annotations

import pymupdf
import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient

from app.main import create_app


def build_pdf() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_textbox(
        pymupdf.Rect(50, 50, 550, 800),
        "设备租赁合同\n"
        "合同编号：LEASE-TEST-002\n"
        "甲方（出租方）：北京示例科技有限公司\n"
        "乙方（承租方）：上海测试设备有限公司\n\n"
        "第一条 租赁期限\n"
        "本合同租赁期限为 12 个月，自 2026 年 1 月 1 日起至 2026 年 12 月 31 日止。",
        fontname="china-s",
        fontsize=11,
    )
    page2 = doc.new_page()
    page2.insert_textbox(
        pymupdf.Rect(50, 50, 550, 800),
        "第二条 租金及支付方式\n"
        "每月租金为人民币 48,000 元，乙方应在每月 5 日前支付。",
        fontname="china-s",
        fontsize=11,
    )
    data = doc.tobytes()
    doc.close()
    return data


@pytest.fixture(scope="module")
def client():
    with TestClient(create_app(mode="hash")) as test_client:
        yield test_client


@pytest.fixture(scope="module")
def session(client):
    response = client.post(
        "/api/pdf/upload",
        files={"file": ("sample.pdf", build_pdf(), "application/pdf")},
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_upload_returns_pages_and_clauses(session):
    assert session["session_id"]
    contract = session["contract"]
    assert contract["title"] == "设备租赁合同"
    assert contract["page_count"] == 2
    assert contract["clause_count"] == 2
    assert session["extraction"]["method"] == "clause_heading"


def test_pdf_ask_returns_page_citation(client, session):
    response = client.post(
        "/api/pdf/ask",
        json={"session_id": session["session_id"], "question": "租赁期限是多久？"},
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["refused"] is False
    assert data["scope_source"] == "pdf"
    citation = data["citations"][0]
    assert citation["clause_id"].endswith("_c01")
    assert citation["page"] == 1
    assert citation["pages"] == [1]
    assert "12 个月" in data["answer"]


def test_pdf_ask_rejects_comparison(client, session):
    response = client.post(
        "/api/pdf/ask",
        json={"session_id": session["session_id"], "question": "对比两份合同的租金差异"},
    )
    assert response.status_code == 400
    assert "对比" in response.json()["detail"]


def test_upload_rate_limit():
    with TestClient(create_app(mode="hash")) as client:
        files = {"file": ("x.pdf", b"not a pdf", "application/pdf")}
        statuses = [
            client.post("/api/pdf/upload", files=files).status_code
            for _ in range(9)
        ]
    assert statuses[:8] == [400] * 8
    assert statuses[8] == 429


def test_delete_pdf_session(client):
    uploaded = client.post(
        "/api/pdf/upload",
        files={"file": ("temp.pdf", build_pdf(), "application/pdf")},
    ).json()
    response = client.delete(f"/api/pdf/{uploaded['session_id']}")
    assert response.status_code == 204
    missing = client.post(
        "/api/pdf/ask",
        json={"session_id": uploaded["session_id"], "question": "租金是多少？"},
    )
    assert missing.status_code == 400
    assert "会话" in missing.json()["detail"]
