"""上传 PDF 的会话内检索与回答。

PDF 解析后按上传会话在内存里建索引，不写入磁盘、不污染示例合同索引。
BGE 可用时用 BGE + Cross-Encoder，否则退回 hash + BM25；条款页码随引用返回。
"""

from __future__ import annotations

import threading
from collections import Counter, OrderedDict, defaultdict

from answer import (
    NONE_HEADS,
    SHARE_HINTS,
    SHARE_TEXT_RE,
    ExtractiveAnswerer,
    asks_parties,
    detect_question_type,
    detect_slots,
    is_party_block,
    is_special_terms_none,
)
from bm25 import BM25Index
from fusion import rrf_fuse
from hybrid import HybridIndex
from indexing import clause_search_text
from query_decomposition import decompose_query
from query_expansion import expand_query
from real_embeddings import BGEVectorIndex
from retrieval import VectorIndex

TOP_K = 5
PER_QUERY_K = 3
OPERATING_THRESHOLD = 0.25
MAX_CLAUSES = 600
# BGE 向量对短字段不敏感，RRF 的 Top-5 可能挤掉真正含字段的条款。
# 这里只补充词法候选，最终排序仍交给 Cross-Encoder。
LEXICAL_FALLBACK_K = 3
MAX_RERANK_CANDIDATES = 8
VALUE_HINTS = (
    "日期", "合同号", "项目号", "期数", "账号", "开户", "账户", "银行", "定价方式",
)


def wants_exact_value(question: str) -> bool:
    """问题是否在问具体字段值（名称 / 编号 / 金额 / 期限 / 地点等）。"""
    return bool(detect_slots(question)) or any(hint in question for hint in VALUE_HINTS)


def build_bm25_data(clauses: list[dict], embedder) -> dict:
    documents = []
    doc_len = []
    postings: dict[str, list[list[int]]] = defaultdict(list)
    for index, clause in enumerate(clauses):
        tokens = embedder.tokenize(clause_search_text(clause))
        counts = Counter(tokens)
        doc_len.append(len(tokens))
        for token, term_freq in counts.items():
            postings[token].append([index, term_freq])
        documents.append({
            "clause_id": clause["clause_id"],
            "contract_id": clause["contract_id"],
            "contract_type": clause.get("contract_type", "other"),
            "heading": clause["heading"],
            "text": clause["text"],
        })
    avgdl = sum(doc_len) / len(doc_len) if doc_len else 0.0
    return {
        "config": {"k1": 1.5, "b": 0.75, "avgdl": round(avgdl, 6), "docs": len(documents)},
        "documents": documents,
        "doc_len": doc_len,
        "postings": dict(postings),
    }


def build_hash_data(clauses: list[dict], embedder) -> dict:
    items = []
    for clause in clauses:
        items.append({
            **{key: clause[key] for key in (
                "clause_id", "contract_id", "heading", "text", "page", "pages",
            )},
            "vector": [round(value, 6) for value in embedder.embed(clause_search_text(clause))],
        })
    return {
        "config": {"dim": embedder.dim, "clauses": len(items)},
        "items": items,
    }


class PdfContractSession:
    def __init__(
        self,
        session_id: str,
        contract: dict,
        hybrid: HybridIndex,
        answerer: ExtractiveAnswerer,
        reranker=None,
        mode: str = "hash",
    ):
        self.session_id = session_id
        self.contract = contract
        self.contract_id = contract["contract_id"]
        self.clauses = contract["clauses"]
        self.hybrid = hybrid
        self.answerer = answerer
        self.reranker = reranker
        self.mode = mode
        self.clause_map = {clause["clause_id"]: clause for clause in self.clauses}
        self._lock = threading.Lock()

    @classmethod
    def create(
        cls,
        session_id: str,
        contract: dict,
        hash_embedder,
        bge_embedder=None,
        reranker=None,
        sentence_scorer=None,
    ) -> "PdfContractSession":
        clauses = contract["clauses"]
        if len(clauses) > MAX_CLAUSES:
            raise ValueError(f"条款数超过上限（{MAX_CLAUSES} 条），请拆分 PDF 后再上传。")

        bm25 = BM25Index(build_bm25_data(clauses, hash_embedder))
        if bge_embedder is not None:
            vectors = bge_embedder.embed_documents(
                [clause_search_text(clause) for clause in clauses]
            )
            index_data = {
                "config": {"model": bge_embedder.model_name, "clauses": len(clauses)},
                "items": [
                    {
                        **{key: clause[key] for key in (
                            "clause_id", "contract_id", "heading", "text", "page", "pages",
                        )},
                        "vector": vector,
                    }
                    for clause, vector in zip(clauses, vectors)
                ],
            }
            vector_index = BGEVectorIndex(index_data, embedder=bge_embedder)
            mode = "bge"
        else:
            vector_index = VectorIndex(build_hash_data(clauses, hash_embedder))
            mode = "hash"

        answerer = ExtractiveAnswerer(
            min_evidence=OPERATING_THRESHOLD,
            weight_fn=bm25.idf,
            sentence_scorer=sentence_scorer if mode == "bge" else None,
        )
        return cls(
            session_id,
            contract,
            HybridIndex(vector_index, bm25),
            answerer,
            reranker=reranker if mode == "bge" else None,
            mode=mode,
        )

    def summary(self) -> dict:
        return {
            "session_id": self.session_id,
            "contract": {
                "id": self.contract_id,
                "title": self.contract["title"],
                "type": self.contract["contract_type"],
                "type_label": self.contract["type_label"],
                "contract_no": self.contract.get("contract_no", ""),
                "party_a": self.contract.get("party_a", ""),
                "party_b": self.contract.get("party_b", ""),
                "page_count": self.contract.get("page_count", 0),
                "clause_count": len(self.clauses),
            },
            "extraction": self.contract.get("extraction", {}),
            "mode": self.mode,
        }

    def _merge_lexical_candidates(self, question: str, retrieved: list[dict]) -> list[dict]:
        """把 BM25 命中补进 CE 候选，修复短字段条款被 RRF 挤出 Top-5 的问题。"""
        lexical = self.hybrid.bm25_index.search(
            expand_query(question),
            top_k=LEXICAL_FALLBACK_K,
            contract_ids=[self.contract_id],
        )
        merged: list[dict] = []
        seen: set[str] = set()
        for item in retrieved:
            if item["clause_id"] in seen:
                continue
            seen.add(item["clause_id"])
            merged.append(item)
        for item in lexical:
            if len(merged) >= MAX_RERANK_CANDIDATES:
                break
            if item["clause_id"] in seen:
                continue
            seen.add(item["clause_id"])
            clause = self.clause_map.get(item["clause_id"], {})
            merged.append({
                **item,
                "page": clause.get("page"),
                "pages": clause.get("pages", []),
                "source_file": clause.get("source_file", ""),
            })
        return merged

    @staticmethod
    def _candidate(clause: dict) -> dict:
        return {
            "clause_id": clause["clause_id"],
            "contract_id": clause["contract_id"],
            "heading": clause["heading"],
            "text": clause["text"],
            "page": clause.get("page"),
            "pages": clause.get("pages", []),
            "source_file": clause.get("source_file", ""),
        }

    def _append_special_terms_none(self, question: str, retrieved: list[dict]) -> list[dict]:
        """问题点名专用条款字段、且合同整表填「无」时，把该行补进候选。

        这类条款正文只有「其他专用条款：无」，与问题既无字面重合也无语义信息，
        向量和 BM25 都召回不到；但它是合同对该字段的明确约定。
        """
        if not any(head in question for head in NONE_HEADS):
            return retrieved
        if any(
            is_special_terms_none(f"{item['heading']} {item['text']}")
            for item in retrieved
        ):
            return retrieved
        for clause in self.clauses:
            if not is_special_terms_none(f"{clause['heading']} {clause['text']}"):
                continue
            return retrieved + [self._candidate(clause)]
        return retrieved

    def _append_share_clause(self, question: str, retrieved: list[dict]) -> list[dict]:
        """问「几份 / 多少份」时，把标题含「份数」的条款补进候选。

        真实合同的「合同份数」条款正文只写「一式陆份」，与问法重合度低，
        RRF 容易把它挤出 Top-5；回答器有标题偏好，但前提是候选里有这条。
        """
        if not any(hint in question for hint in SHARE_HINTS):
            return retrieved
        if any("份数" in item["heading"] for item in retrieved):
            return retrieved
        for clause in self.clauses:
            if "份数" in clause["heading"]:
                return retrieved + [self._candidate(clause)]
        # 标题没写「份数」时，用正文里的「一式肆份」兜底。
        for clause in self.clauses:
            if SHARE_TEXT_RE.search(clause["text"]):
                return retrieved + [self._candidate(clause)]
        return retrieved

    def _append_party_clause(self, question: str, retrieved: list[dict]) -> list[dict]:
        """问甲乙方是谁时，把签署信息条款补进候选。

        真实合同的实际名称常只出现在「合同份数 / 签署」条款，正文的当事人条款
        只给「甲方是指……」的定义，向量检索会把定义条款排在前面。
        """
        if not asks_parties(question):
            return retrieved

        if any(is_party_block(item["text"]) for item in retrieved):
            return retrieved
        for clause in self.clauses:
            if is_party_block(clause["text"]):
                return retrieved + [self._candidate(clause)]
        return retrieved

    def _retrieve(self, question: str, question_type: str) -> tuple[list[dict], dict | None]:
        contract_ids = [self.contract_id]
        if question_type == "multi_hop":
            aspects = decompose_query(question)
            if aspects:
                retrieved = rrf_fuse(
                    [
                        self.hybrid.search(
                            expand_query(aspect["query"]),
                            top_k=PER_QUERY_K,
                            contract_ids=contract_ids,
                        )
                        for aspect in aspects
                    ],
                    k=60,
                    top_k=TOP_K,
                )
            else:
                retrieved = self.hybrid.search(
                    expand_query(question), top_k=TOP_K, contract_ids=contract_ids
                )
        else:
            retrieved = self.hybrid.search(
                expand_query(question), top_k=TOP_K, contract_ids=contract_ids
            )
            if self.mode == "bge" and wants_exact_value(question):
                retrieved = self._merge_lexical_candidates(question, retrieved)
            retrieved = self._append_special_terms_none(question, retrieved)
            retrieved = self._append_share_clause(question, retrieved)
            retrieved = self._append_party_clause(question, retrieved)

        if self.reranker is None:
            return retrieved, None
        ce_ranked = self.reranker.score(question, retrieved)
        return retrieved, {
            item["clause_id"]: item["ce_score"] for item in ce_ranked
        }

    def _citation(self, clause_id: str) -> dict:
        clause = self.clause_map.get(clause_id, {})
        return {
            "clause_id": clause_id,
            "contract_id": self.contract_id,
            "contract_title": self.contract["title"],
            "heading": clause.get("heading", ""),
            "text": clause.get("text", ""),
            "page": clause.get("page"),
            "pages": clause.get("pages", []),
            "source_file": clause.get("source_file", ""),
            "risk_labels": [],
        }

    def ask(self, question: str) -> dict:
        question = (question or "").strip()
        if not question:
            raise ValueError("问题不能为空。")
        question_type = detect_question_type(question)
        if question_type == "comparison":
            raise ValueError("上传 PDF 模式暂不支持对比题；请分别对两份 PDF 提问。")

        with self._lock:
            retrieved, scores = self._retrieve(question, question_type)
            payload = {
                "id": "pdf-adhoc",
                "question": question,
                "contract_ids": [self.contract_id],
                "type": question_type,
                "answerable": True,
                "gold_clause_ids": [],
                "reference_answer": "",
            }
            output = self.answerer.answer(payload, retrieved, scores)

        return {
            "question": question,
            "question_type": question_type,
            "contract_ids": [self.contract_id],
            "scope_source": "pdf",
            "answer": output["answer"],
            "citations": [self._citation(clause_id) for clause_id in output["citations"]],
            "refused": output["refused"],
            "refusal_reason": output.get("refusal_reason"),
            "confidence": output["confidence"],
            "mode": self.mode,
            "session_id": self.session_id,
        }


class PdfSessionStore:
    def __init__(self, max_sessions: int = 16):
        self.max_sessions = max_sessions
        self._items: OrderedDict[str, PdfContractSession] = OrderedDict()
        self._lock = threading.Lock()

    def put(self, session: PdfContractSession) -> None:
        with self._lock:
            self._items[session.session_id] = session
            self._items.move_to_end(session.session_id)
            while len(self._items) > self.max_sessions:
                self._items.popitem(last=False)

    def get(self, session_id: str) -> PdfContractSession | None:
        with self._lock:
            session = self._items.get(session_id)
            if session is not None:
                self._items.move_to_end(session_id)
            return session

    def delete(self, session_id: str) -> bool:
        with self._lock:
            return self._items.pop(session_id, None) is not None
