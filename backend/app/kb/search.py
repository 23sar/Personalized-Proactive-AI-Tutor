"""Hybrid Search (Dense Vector + Keyword RRF) over the Dual-Level Knowledge Base."""

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.db.models import KnowledgeChunk
from app.db.session import is_postgres
from app.kb.embeddings import cosine_similarity, embed_text, tokenize


def _rrf_merge(ranked_lists: list[list[str]], k: int = 60) -> dict[str, float]:
    """Compute Reciprocal Rank Fusion scores across multiple ranked chunk-ID lists."""
    scores: dict[str, float] = {}
    for ranked in ranked_lists:
        for rank, chunk_id in enumerate(ranked, start=1):
            scores[chunk_id] = scores.get(chunk_id, 0.0) + 1.0 / (k + rank)
    return scores


def hybrid_search(db: Session, *, course_id: str, query: str, top_k: int = 5) -> list[dict]:
    """Retrieve top_k course-grounded chunks combining semantic similarity and keyword match."""
    q_vec = embed_text(query)
    q_tokens = set(tokenize(query))

    if is_postgres():
        vec_literal = "[" + ",".join(f"{x:.6f}" for x in q_vec) + "]"
        vec_rows = db.execute(
            text(
                """
                SELECT id FROM knowledge_chunks
                WHERE course_id = :cid
                ORDER BY embedding <=> CAST(:qvec AS vector)
                LIMIT :lim
                """
            ),
            {"cid": course_id, "qvec": vec_literal, "lim": max(top_k * 3, 15)},
        ).scalars().all()

        kw_rows = db.execute(
            text(
                """
                SELECT id FROM knowledge_chunks
                WHERE course_id = :cid
                  AND to_tsvector('english', content) @@ plainto_tsquery('english', :q)
                ORDER BY ts_rank(to_tsvector('english', content), plainto_tsquery('english', :q)) DESC
                LIMIT :lim
                """
            ),
            {"cid": course_id, "q": query, "lim": max(top_k * 3, 15)},
        ).scalars().all()

        rrf_scores = _rrf_merge([list(vec_rows), list(kw_rows)])
        top_ids = [cid for cid, _ in sorted(rrf_scores.items(), key=lambda x: x[1], reverse=True)[:top_k]]
        if not top_ids:
            return []
        chunks_by_id = {
            c.id: c for c in db.scalars(select(KnowledgeChunk).where(KnowledgeChunk.id.in_(top_ids))).all()
        }
        return [
            _format_hit(chunks_by_id[cid], rrf_scores[cid])
            for cid in top_ids
            if cid in chunks_by_id
        ]

    # Dialect-independent / SQLite fallback with in-process cosine + keyword overlap RRF
    chunks = db.scalars(select(KnowledgeChunk).where(KnowledgeChunk.course_id == course_id)).all()
    if not chunks:
        return []

    by_vec = sorted(
        chunks,
        key=lambda c: cosine_similarity(q_vec, c.embedding),
        reverse=True,
    )
    by_kw = sorted(
        chunks,
        key=lambda c: len(q_tokens & set(tokenize(c.content))) / max(1, len(q_tokens)),
        reverse=True,
    )

    rrf_scores = _rrf_merge(
        [[c.id for c in by_vec[: max(top_k * 3, 15)]], [c.id for c in by_kw[: max(top_k * 3, 15)]]]
    )
    top_ids = [cid for cid, _ in sorted(rrf_scores.items(), key=lambda x: x[1], reverse=True)[:top_k]]
    chunks_by_id = {c.id: c for c in chunks}
    return [_format_hit(chunks_by_id[cid], rrf_scores[cid]) for cid in top_ids if cid in chunks_by_id]


def _format_hit(chunk: KnowledgeChunk, score: float) -> dict:
    return {
        "chunk_id": chunk.id,
        "micro_lesson_id": chunk.micro_lesson_id,
        "source_type": chunk.source_type,
        "source_title": chunk.source_title,
        "document_id": chunk.document_id,
        "page_number": chunk.page_number,
        "source_url": chunk.source_url,
        "score": round(score, 5),
        "content": chunk.content,
    }
