"""Local-First SQLite report chunk store & hybrid lexical/dense retriever.

Enables zero-dependency RAG retrieval over uploaded medical reports and metrics
when Milvus or an external Embedding server is unavailable.
"""

from __future__ import annotations

import math
import re
from typing import Any, Dict, List, Optional

from app.data.models import ReportChunk
from app.data.mysql_client import get_mysql_client


def _tokenize(text: str) -> set[str]:
    """Extract mixed English words, numbers, and Chinese character unigrams/bigrams."""
    cleaned = re.sub(r"\s+", " ", (text or "").lower()).strip()
    if not cleaned:
        return set()
    tokens: set[str] = set()
    for word in re.findall(r"[a-z0-9_.+-]+", cleaned):
        if len(word) >= 2:
            tokens.add(word)
    cjk_runs = re.findall(r"[\u4e00-\u9fff]+", cleaned)
    for run in cjk_runs:
        if len(run) == 1:
            tokens.add(run)
        else:
            for idx in range(len(run) - 1):
                tokens.add(run[idx : idx + 2])
            for ch in run:
                tokens.add(ch)
    return tokens


def _cosine_similarity(vec_a: List[float], vec_b: List[float]) -> float:
    if not vec_a or not vec_b or len(vec_a) != len(vec_b):
        return 0.0
    dot = sum(a * b for a, b in zip(vec_a, vec_b))
    norm_a = math.sqrt(sum(a * a for a in vec_a))
    norm_b = math.sqrt(sum(b * b for b in vec_b))
    if norm_a <= 1e-12 or norm_b <= 1e-12:
        return 0.0
    return max(0.0, min(1.0, dot / (norm_a * norm_b)))


def _chunk_text(text: str, max_len: int = 450, overlap: int = 60) -> List[str]:
    stripped = (text or "").strip()
    if not stripped:
        return []
    if len(stripped) <= max_len:
        return [stripped]
    chunks: List[str] = []
    start = 0
    step = max(1, max_len - overlap)
    while start < len(stripped):
        piece = stripped[start : start + max_len].strip()
        if piece:
            chunks.append(piece)
        start += step
    return chunks


class LocalVectorStore:
    """SQLite-backed local chunk retriever with lexical + optional dense scoring."""

    def __init__(self, db_client=None) -> None:
        self._db_client = db_client

    def _get_db(self):
        client = self._db_client or get_mysql_client()
        if not client._tables_initialized:
            client.create_tables()
        return client

    def index_report(
        self,
        *,
        report_id: int,
        patient_id: str,
        text: str,
        department: Optional[str] = None,
        embedding: Optional[List[float]] = None,
    ) -> int:
        chunks = _chunk_text(text)
        if not chunks:
            return 0
        db = self._get_db()
        with db.get_session() as session:
            session.query(ReportChunk).filter(ReportChunk.report_id == report_id).delete()
            for idx, piece in enumerate(chunks):
                session.add(
                    ReportChunk(
                        report_id=report_id,
                        patient_id=patient_id,
                        department=department,
                        chunk_index=idx,
                        content=piece,
                        embedding=embedding if idx == 0 else None,
                    )
                )
        return len(chunks)

    def delete_by_report_id(self, report_id: int) -> None:
        db = self._get_db()
        with db.get_session() as session:
            session.query(ReportChunk).filter(ReportChunk.report_id == report_id).delete()

    def search(
        self,
        query: str,
        *,
        top_k: int = 5,
        department: Optional[str] = None,
        patient_id: Optional[str] = None,
        query_embedding: Optional[List[float]] = None,
    ) -> List[Dict[str, Any]]:
        q_tokens = _tokenize(query)
        if not q_tokens and not query_embedding:
            return []

        db = self._get_db()
        with db.get_session() as session:
            q = session.query(ReportChunk)
            if patient_id:
                q = q.filter(ReportChunk.patient_id == patient_id)
            if department:
                # Include department-matched and untagged general report chunks
                q = q.filter((ReportChunk.department == department) | (ReportChunk.department.is_(None)))
            rows = q.order_by(ReportChunk.created_at.desc()).limit(400).all()

            scored: List[Dict[str, Any]] = []
            for row in rows:
                doc_tokens = _tokenize(row.content)
                overlap = len(q_tokens & doc_tokens)
                lexical = overlap / max(1.0, math.sqrt(len(q_tokens) * max(1, len(doc_tokens)))) if q_tokens else 0.0
                dense = (
                    _cosine_similarity(query_embedding, row.embedding)
                    if query_embedding and isinstance(row.embedding, list)
                    else 0.0
                )
                score = dense * 0.65 + lexical * 0.35 if dense > 0 else lexical
                if score <= 0.02:
                    continue
                scored.append(
                    {
                        "id": row.id,
                        "report_id": row.report_id,
                        "patient_id": row.patient_id,
                        "department": row.department,
                        "content": row.content,
                        "score": round(float(score), 4),
                        "source": "vector",
                        "source_id": f"V-R{row.report_id}-{row.chunk_index + 1}",
                    }
                )

        scored.sort(key=lambda item: item["score"], reverse=True)
        return scored[:top_k]


_local_vector_store: Optional[LocalVectorStore] = None


def get_local_vector_store() -> LocalVectorStore:
    global _local_vector_store
    if _local_vector_store is None:
        _local_vector_store = LocalVectorStore()
    return _local_vector_store
