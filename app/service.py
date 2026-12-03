"""ContractGuard 服务层：加载索引、路由、检索与抽取式回答。

默认 auto：优先加载 BGE + Cross-Encoder；模型或索引不可用时降级为 hash + BM25，
并在 /api/health 中说明降级原因。hash 模式只用于演示和测试，指标以 BGE 链路为准。
"""

from __future__ import annotations

import json
import re
import sys
import threading
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from answer import ExtractiveAnswerer, detect_question_type  # noqa: E402
from bm25 import BM25Index  # noqa: E402
from comparison_retrieval import retrieve_per_contract  # noqa: E402
from cross_encoder_rerank import CrossEncoderReranker  # noqa: E402
from fusion import rrf_fuse  # noqa: E402
from hybrid import HybridIndex  # noqa: E402
from pdf_parsing import parse_pdf_bytes  # noqa: E402
from pdf_session import PdfContractSession, PdfSessionStore  # noqa: E402
from query_decomposition import decompose_query  # noqa: E402
from query_expansion import expand_query  # noqa: E402
from real_embeddings import BGEEmbedder, BGEVectorIndex  # noqa: E402
from retrieval import VectorIndex  # noqa: E402
from routing import resolve_contracts  # noqa: E402

DATA = ROOT / "data"
TOP_K = 5
CANDIDATE_DEPTH = 20
PER_QUERY_K = 3
OPERATING_THRESHOLD = 0.25
MAX_PDF_BYTES = 20 * 1024 * 1024
MAX_BGE_PDF_CLAUSES = 120


class _BaseRankReranker:
    """hash 模式占位 reranker：保留基础排序，不引入 CE 分数。"""

    def score(self, query: str, candidates: list[dict]) -> list[dict]:
        return [
            {**item, "ce_score": float(item.get("score", 0.0))}
            for item in candidates
        ]


class ContractGuardService:
    def __init__(self, mode: str = "auto"):
        self.contracts = self._load("contracts.json")
        self.clauses = self._load("parsed_clauses.json")
        self.questions = self._load("questions.json")

        self.contract_map = {item["id"]: item for item in self.contracts}
        self.contract_ids = set(self.contract_map)
        self.clause_map = {item["clause_id"]: item for item in self.clauses}
        self.risk_map = {
            clause["id"]: clause.get("risk_labels", [])
            for contract in self.contracts
            for clause in contract["clauses"]
        }

        self.hash_index = VectorIndex(self._load("index_hash.json"))
        self.bm25 = BM25Index(self._load("index_bm25.json"))
        self.hybrid = HybridIndex(self.hash_index, self.bm25)

        self.mode = "hash"
        self.mode_label = "hash + BM25（降级模式）"
        self.fallback_reason = "未加载 BGE / Cross-Encoder。"
        self.bge_hybrid = None
        self.embedder = None
        self.reranker = _BaseRankReranker()
        self._sentence_cache: dict[str, list[float]] = {}
        self._cache_lock = threading.Lock()

        if mode != "hash":
            self._enable_semantic()

        self.answerer = ExtractiveAnswerer(
            min_evidence=OPERATING_THRESHOLD,
            weight_fn=self.bm25.idf,
            sentence_scorer=self._semantic_scores if self.mode == "bge" else None,
        )
        self._lock = threading.Lock()
        self.pdf_sessions = PdfSessionStore()
        self._pdf_upload_lock = threading.Lock()

    @staticmethod
    def _load(name: str):
        return json.loads((DATA / name).read_text(encoding="utf-8"))

    def _enable_semantic(self) -> None:
        try:
            index_data = self._load("index_bge.json")
            self.embedder = BGEEmbedder()
            bge_index = BGEVectorIndex(index_data, embedder=self.embedder)
            self.bge_hybrid = HybridIndex(bge_index, self.bm25)
            self.reranker = CrossEncoderReranker()
            self.mode = "bge"
            self.mode_label = "BGE + Cross-Encoder"
            self.fallback_reason = None
        except Exception as exc:  # noqa: BLE001
            self.mode = "hash"
            self.mode_label = "hash + BM25（降级模式）"
            self.fallback_reason = f"BGE / CE 不可用，已降级：{exc}"

    def _semantic_scores(self, query: str, sentences: list[str]) -> list[float]:
        with self._cache_lock:
            missing = [
                sentence for sentence in sentences
                if sentence not in self._sentence_cache
            ]
            if missing:
                vectors = self.embedder.embed_documents(missing)
                self._sentence_cache.update(dict(zip(missing, vectors)))
        query_vector = self.embedder.embed_query(query)
        return [
            sum(left * right for left, right in zip(query_vector, self._sentence_cache[sentence]))
            for sentence in sentences
        ]

    def health(self) -> dict:
        return {
            "status": "ok",
            "mode": self.mode,
            "mode_label": self.mode_label,
            "note": self.fallback_reason,
            "contracts": len(self.contracts),
            "clauses": len(self.clauses),
            "questions": len(self.questions),
        }

    def list_contracts(self) -> list[dict]:
        rows = []
        for contract in sorted(self.contracts, key=lambda item: item["id"]):
            parties = contract.get("parties", {})
            rows.append({
                "id": contract["id"],
                "type": contract["type"],
                "title": contract["title"],
                "party_a": parties.get("party_a", ""),
                "party_b": parties.get("party_b", ""),
                "clause_count": len(contract["clauses"]),
            })
        return rows

    def examples(self, contract_id: str, limit: int = 6) -> list[dict]:
        items = [
            item for item in self.questions
            if contract_id in item["contract_ids"]
        ]
        buckets: dict[str, list[dict]] = {
            "factoid": [], "comparison": [], "multi_hop": [], "unanswerable": [],
        }
        for item in items:
            buckets[item["type"]].append(item)

        picked: list[dict] = []
        for question_type, quota in (
            ("factoid", 2), ("comparison", 2), ("multi_hop", 1), ("unanswerable", 1),
        ):
            picked.extend(buckets[question_type][:quota])
        return [
            {
                "id": item["id"],
                "type": item["type"],
                "question": item["question"],
                "contract_ids": item["contract_ids"],
            }
            for item in picked[:limit]
        ]

    def _search(self, query: str, contract_ids: list[str], top_k: int = TOP_K) -> list[dict]:
        index = self.bge_hybrid if self.mode == "bge" else self.hybrid
        return index.search(query, top_k=top_k, contract_ids=contract_ids)

    def _retrieve(
        self, question: str, question_type: str, contract_ids: list[str]
    ) -> tuple[list[dict], dict[str, float] | None]:
        if question_type == "comparison" and len(contract_ids) == 2:
            retrieved, ce_scores = retrieve_per_contract(
                expand_query(question),
                question,
                contract_ids,
                lambda text, contract_id, depth: self._search(
                    text, [contract_id], depth
                ),
                self.reranker,
                candidate_depth=CANDIDATE_DEPTH,
                top_k=TOP_K,
            )
            return retrieved, ce_scores if self.mode == "bge" else None

        if question_type == "multi_hop":
            # 整题召回在纯词法模式下很容易被某一个子问题占满，规则方面词
            # 只做分词与标题映射，hash 和 BGE 两种模式都适用。
            aspects = decompose_query(question)
            if aspects:
                rankings = [
                    self._search(expand_query(aspect["query"]), contract_ids, PER_QUERY_K)
                    for aspect in aspects
                ]
                retrieved = rrf_fuse(rankings, k=60, top_k=TOP_K)
            else:
                retrieved = self._search(expand_query(question), contract_ids)
        else:
            retrieved = self._search(expand_query(question), contract_ids)

        if self.mode != "bge":
            return retrieved, None
        ce_ranked = self.reranker.score(question, retrieved)
        return retrieved, {
            item["clause_id"]: item["ce_score"] for item in ce_ranked
        }

    def _citation(self, clause_id: str, retrieved_map: dict[str, dict]) -> dict:
        clause = self.clause_map.get(clause_id) or retrieved_map.get(clause_id, {})
        contract = self.contract_map.get(clause.get("contract_id", ""), {})
        return {
            "clause_id": clause_id,
            "contract_id": clause.get("contract_id", ""),
            "contract_title": contract.get("title", ""),
            "heading": clause.get("heading", ""),
            "text": clause.get("text", ""),
            "page": clause.get("page"),
            "pages": clause.get("pages", []),
            "source_file": clause.get("source_file", ""),
            "risk_labels": self.risk_map.get(clause_id, []),
        }

    def ask(self, question: str, contract_ids: list[str] | None = None) -> dict:
        started = time.perf_counter()
        question = (question or "").strip()
        if not question:
            raise ValueError("问题不能为空。")

        ids, source = resolve_contracts(question, contract_ids or None)
        unknown = sorted(set(ids) - self.contract_ids)
        if unknown:
            raise ValueError(f"未知合同编号：{', '.join(unknown)}")
        if not ids:
            raise ValueError("请选择合同，或在问题中写明合同编号（如 lease_001）。")

        question_type = detect_question_type(question)
        if question_type == "comparison" and (len(ids) != 2 or len(set(ids)) != 2):
            raise ValueError("对比题需要两个不同合同，请选择第二份合同或写明两个编号。")
        if question_type != "comparison" and len(ids) > 1:
            ids = ids[:1]

        with self._lock:
            retrieved, evidence_scores = self._retrieve(question, question_type, ids)
            payload = {
                "id": "adhoc",
                "question": question,
                "contract_ids": ids,
                "type": question_type,
                "answerable": True,
                "gold_clause_ids": [],
                "reference_answer": "",
            }
            output = self.answerer.answer(payload, retrieved, evidence_scores)

        retrieved_map = {item["clause_id"]: item for item in retrieved}
        citations = [
            self._citation(clause_id, retrieved_map)
            for clause_id in output["citations"]
        ]
        return {
            "question": question,
            "question_type": question_type,
            "contract_ids": ids,
            "scope_source": source,
            "answer": output["answer"],
            "citations": citations,
            "refused": output["refused"],
            "refusal_reason": output.get("refusal_reason"),
            "confidence": output["confidence"],
            "mode": self.mode,
            "latency_ms": round((time.perf_counter() - started) * 1000, 1),
        }

    @staticmethod
    def _pdf_contract_id(filename: str) -> str:
        stem = Path(filename or "contract").stem
        slug = re.sub(r"[^a-z0-9]+", "_", stem.lower()).strip("_")
        if not slug or slug.isdigit():
            slug = uuid.uuid4().hex[:8]
        return f"pdf_{slug[:32]}"

    def create_pdf_session(self, filename: str, data: bytes) -> dict:
        if not data:
            raise ValueError("上传文件为空。")
        if len(data) > MAX_PDF_BYTES:
            raise ValueError(f"PDF 超过大小上限（{MAX_PDF_BYTES // 1024 // 1024} MB）。")
        started = time.perf_counter()
        contract = parse_pdf_bytes(
            data, self._pdf_contract_id(filename), source_name=filename or "upload.pdf"
        )
        # 大文件用 BGE 编码太慢，超过阈值就退回 hash，并在响应里说明。
        use_bge = (
            self.mode == "bge"
            and self.embedder is not None
            and len(contract["clauses"]) <= MAX_BGE_PDF_CLAUSES
        )
        with self._pdf_upload_lock:
            session = PdfContractSession.create(
                uuid.uuid4().hex,
                contract,
                hash_embedder=self.hash_index.embedder,
                bge_embedder=self.embedder if use_bge else None,
                reranker=self.reranker if use_bge else None,
                sentence_scorer=self.answerer.sentence_scorer if use_bge else None,
            )
            self.pdf_sessions.put(session)
        summary = session.summary()
        summary["upload_latency_ms"] = round((time.perf_counter() - started) * 1000, 1)
        if self.mode == "bge" and not use_bge:
            summary["note"] = (
                f"条款数超过 {MAX_BGE_PDF_CLAUSES}，该 PDF 使用 hash 检索；"
                "示例合同仍使用 BGE。"
            )
        return summary

    def ask_pdf(self, session_id: str, question: str) -> dict:
        session = self.pdf_sessions.get(session_id)
        if session is None:
            raise ValueError("PDF 会话不存在或已过期，请重新上传。")
        started = time.perf_counter()
        result = session.ask(question)
        result["latency_ms"] = round((time.perf_counter() - started) * 1000, 1)
        return result

    def delete_pdf_session(self, session_id: str) -> bool:
        return self.pdf_sessions.delete(session_id)
