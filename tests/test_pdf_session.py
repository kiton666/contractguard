"""上传 PDF 会话：短字段词法兜底与结构性候选（其他专用条款 / 合同份数）。"""

from __future__ import annotations

from answer import ExtractiveAnswerer
from pdf_session import PdfContractSession, wants_exact_value


def make_clause(clause_id: str, heading: str, text: str) -> dict:
    return {
        "clause_id": clause_id,
        "contract_id": "pdf_demo",
        "heading": heading,
        "text": text,
        "page": 2,
        "pages": [2],
        "source_file": "demo.pdf",
    }


class FakeBm25:
    def __init__(self, hits: list[dict]):
        self.hits = hits
        self.calls: list[dict] = []

    def search(self, query, top_k=5, contract_ids=None):
        self.calls.append({"query": query, "contract_ids": contract_ids})
        return self.hits[:top_k]


class FakeHybrid:
    def __init__(self, base_hits: list[dict], lexical_hits: list[dict]):
        self.base_hits = base_hits
        self.bm25_index = FakeBm25(lexical_hits)

    def search(self, query, top_k=5, contract_ids=None):
        return self.base_hits[:top_k]


class FakeReranker:
    def __init__(self, preferred: str):
        self.preferred = preferred
        self.seen: list[str] = []

    def score(self, query, candidates):
        self.seen = [item["clause_id"] for item in candidates]
        return [
            {
                **item,
                "ce_score": 0.9 if item["clause_id"] == self.preferred else 0.1,
            }
            for item in candidates
        ]


def build_session(mode: str, preferred: str) -> PdfContractSession:
    base = [
        make_clause("pdf_demo_c33", "其他条款", "其他事项按采购文件执行。"),
        make_clause("pdf_demo_c12", "合同价款", "合同价款以中标结果为准。"),
    ]
    lexical = [
        make_clause(
            "pdf_demo_c01",
            "项目信息",
            "(1)采购项目名称：病理研究公共科研平台 采购项目编号：[350201]JBT[GK]2025003",
        )
    ]
    contract = {
        "contract_id": "pdf_demo",
        "title": "演示合同",
        "contract_type": "procurement",
        "type_label": "采购",
        "clauses": base + lexical,
    }
    return PdfContractSession(
        "session",
        contract,
        FakeHybrid(base, lexical),
        ExtractiveAnswerer(),
        reranker=FakeReranker(preferred) if mode == "bge" else None,
        mode=mode,
    )


def test_bge_short_field_query_adds_lexical_candidates():
    session = build_session("bge", preferred="pdf_demo_c01")
    retrieved, scores = session._retrieve("采购项目名称是什么？", "factoid")

    clause_ids = [item["clause_id"] for item in retrieved]
    assert "pdf_demo_c01" in clause_ids
    assert session.hybrid.bm25_index.calls
    assert scores["pdf_demo_c01"] == 0.9
    added = next(item for item in retrieved if item["clause_id"] == "pdf_demo_c01")
    assert added["pages"] == [2]


def test_non_value_question_keeps_hybrid_candidates():
    session = build_session("bge", preferred="pdf_demo_c33")
    session._retrieve("合同是否约定了竞业限制？", "factoid")

    assert session.hybrid.bm25_index.calls == []


def test_hash_mode_does_not_add_lexical_candidates():
    session = build_session("hash", preferred="pdf_demo_c33")
    retrieved, scores = session._retrieve("采购项目名称是什么？", "factoid")

    assert scores is None
    assert session.hybrid.bm25_index.calls == []
    assert all(item["clause_id"] != "pdf_demo_c01" for item in retrieved)


def build_none_session() -> PdfContractSession:
    base = [
        make_clause(
            "pdf_demo_c24",
            "迟延交货的违约责任",
            "乙方应按照本合同规定的时间、地点交货。",
        )
    ]
    none_clause = make_clause(
        "pdf_demo_c36_23_1", "其他专用条款", "其他专用条款：无"
    )
    contract = {
        "contract_id": "pdf_demo",
        "title": "演示合同",
        "contract_type": "procurement",
        "type_label": "采购",
        "clauses": base + [none_clause],
    }
    return PdfContractSession(
        "session",
        contract,
        FakeHybrid(base, []),
        ExtractiveAnswerer(),
        mode="hash",
    )


def test_delivery_time_query_appends_special_terms_none_clause():
    session = build_none_session()
    retrieved, _ = session._retrieve("交货时间是什么时候？", "factoid")

    assert retrieved[-1]["clause_id"] == "pdf_demo_c36_23_1"
    assert retrieved[-1]["pages"] == [2]


def test_unrelated_question_does_not_append_special_terms_none_clause():
    session = build_none_session()
    retrieved, _ = session._retrieve("合同是否约定了竞业限制？", "factoid")

    assert all(item["clause_id"] != "pdf_demo_c36_23_1" for item in retrieved)


def test_delivery_time_answers_none_from_special_terms_row():
    result = build_none_session().ask("交货时间是什么时候？")

    assert result["refused"] is False
    citation = result["citations"][0]
    assert citation["clause_id"] == "pdf_demo_c36_23_1"
    assert citation["page"] == 2
    assert "无" in result["answer"]


def build_share_session() -> PdfContractSession:
    base = [
        make_clause(
            "pdf_demo_c13",
            "合同履行",
            "甲乙双方应当按照约定的顺序履行合同义务。",
        )
    ]
    share_clause = make_clause(
        "pdf_demo_c07",
        "合同份数",
        "本合同一式 陆 份，甲方执 叁 份，乙方执 叁 份，均具有同等法律效力。",
    )
    contract = {
        "contract_id": "pdf_demo",
        "title": "演示合同",
        "contract_type": "procurement",
        "type_label": "采购",
        "clauses": base + [share_clause],
    }
    return PdfContractSession(
        "session",
        contract,
        FakeHybrid(base, []),
        ExtractiveAnswerer(),
        mode="hash",
    )


def test_share_question_appends_share_clause():
    session = build_share_session()
    retrieved, _ = session._retrieve("合同一式几份，甲乙双方各执几份？", "factoid")

    assert retrieved[-1]["clause_id"] == "pdf_demo_c07"
    assert retrieved[-1]["page"] == 2


def test_share_question_answers_share_clause():
    result = build_share_session().ask("合同一式几份，甲乙双方各执几份？")

    assert result["refused"] is False
    citation = result["citations"][0]
    assert citation["clause_id"] == "pdf_demo_c07"
    assert "陆" in result["answer"]


def test_unrelated_question_does_not_append_share_clause():
    session = build_share_session()
    retrieved, _ = session._retrieve("合同的履行顺序是什么？", "factoid")

    assert all(item["clause_id"] != "pdf_demo_c07" for item in retrieved)


def build_party_session() -> PdfContractSession:
    base = [
        make_clause("pdf_demo_c08", "合同当事人", "甲方是指采购人，乙方是指供应商。")
    ]
    signature = make_clause(
        "pdf_demo_c07",
        "合同份数",
        "甲方（采购人）单位名称：某某中心。乙方（供应商）单位名称：某某公司。",
    )
    contract = {
        "contract_id": "pdf_demo",
        "title": "演示合同",
        "contract_type": "procurement",
        "type_label": "采购",
        "clauses": base + [signature],
    }
    return PdfContractSession(
        "session",
        contract,
        FakeHybrid(base, []),
        ExtractiveAnswerer(),
        mode="hash",
    )


def test_party_question_appends_signature_clause():
    session = build_party_session()
    retrieved, _ = session._retrieve("合同的甲方和乙方分别是谁？", "factoid")

    assert retrieved[-1]["clause_id"] == "pdf_demo_c07"


def test_party_question_answers_signature_clause():
    result = build_party_session().ask("合同的甲方和乙方分别是谁？")

    assert result["refused"] is False
    assert result["citations"][0]["clause_id"] == "pdf_demo_c07"


def test_rights_question_does_not_append_signature_clause():
    session = build_party_session()
    retrieved, _ = session._retrieve("甲方的权利和义务是什么？", "factoid")

    assert all(item["clause_id"] != "pdf_demo_c07" for item in retrieved)


def test_pricing_method_is_a_field_value_question():
    # 「定价方式」是表单字段值，BGE 模式要补词法候选，否则会被通用条款顶掉。
    assert wants_exact_value("合同定价方式是什么？") is True
