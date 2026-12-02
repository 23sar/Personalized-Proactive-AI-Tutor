"""Dual-level Knowledge Base ingestion for course PDFs and allowlisted educational URLs."""

from io import BytesIO
import re
from urllib.parse import urlparse

from bs4 import BeautifulSoup
import httpx
from pypdf import PdfReader
from sqlalchemy.orm import Session

from app.config import settings
from app.db.models import ApprovedURL, Concept, Document, KnowledgeChunk, MicroLesson
from app.kb.embeddings import embed_text
from app.storage.local import storage


def chunk_words(text: str, target_words: int | None = None, overlap_words: int | None = None) -> list[str]:
    """Split text into overlapping word windows for dense + keyword retrieval."""
    target = target_words or settings.chunk_word_target
    overlap = overlap_words or settings.chunk_word_overlap
    words = text.split()
    if not words:
        return []
    if len(words) <= target:
        return [" ".join(words)]

    chunks: list[str] = []
    step = max(1, target - overlap)
    for start in range(0, len(words), step):
        window = words[start : start + target]
        if window:
            chunks.append(" ".join(window))
        if start + target >= len(words):
            break
    return chunks


def _extract_key_points(text: str, limit: int = 3) -> list[str]:
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if len(s.strip()) > 25]
    return [s[:220] for s in sentences[:limit]] or [text[:200].strip()]


def _build_micro_lesson_summary(title: str, page_text: str) -> tuple[str, list[str], str]:
    cleaned = re.sub(r"\s+", " ", page_text).strip()
    summary = cleaned[:650] + ("..." if len(cleaned) > 650 else "")
    points = _extract_key_points(cleaned)
    check_prompt = f"In your own words, what is the core idea covered in '{title}'?"
    return summary, points, check_prompt


def ingest_pdf_bytes(
    db: Session,
    *,
    course_id: str,
    filename: str,
    raw_bytes: bytes,
    uploaded_by: str,
    concept_id: str | None = None,
) -> dict:
    """Persist PDF to storage, extract pages into Micro-Lessons + searchable KnowledgeChunks."""
    storage_key = storage.save_bytes(f"courses/{course_id}/pdfs", filename, raw_bytes)
    reader = PdfReader(BytesIO(raw_bytes))
    page_count = len(reader.pages)

    doc = Document(
        course_id=course_id,
        filename=filename,
        storage_key=storage_key,
        page_count=page_count,
        status="ready",
        uploaded_by=uploaded_by,
    )
    db.add(doc)
    db.flush()

    created_lessons = 0
    created_chunks = 0

    for idx, page in enumerate(reader.pages, start=1):
        raw_page_text = (page.extract_text() or "").strip()
        if not raw_page_text:
            continue

        first_line = raw_page_text.splitlines()[0].strip()[:120] if raw_page_text.splitlines() else ""
        lesson_title = first_line if len(first_line) > 5 else f"{filename} — Page {idx}"
        summary, points, check_prompt = _build_micro_lesson_summary(lesson_title, raw_page_text)

        lesson = MicroLesson(
            course_id=course_id,
            concept_id=concept_id,
            order_idx=idx,
            title=lesson_title,
            summary_md=summary,
            key_points=points,
            micro_check_prompt=check_prompt,
            source_type="pdf",
            document_id=doc.id,
            page_number=idx,
        )
        db.add(lesson)
        db.flush()
        created_lessons += 1

        for c_idx, chunk_text in enumerate(chunk_words(raw_page_text)):
            chunk = KnowledgeChunk(
                course_id=course_id,
                micro_lesson_id=lesson.id,
                document_id=doc.id,
                source_type="pdf",
                source_title=filename,
                page_number=idx,
                chunk_index=c_idx,
                content=chunk_text,
                embedding=embed_text(chunk_text),
            )
            db.add(chunk)
            created_chunks += 1

    if concept_id is None:
        concept = Concept(course_id=course_id, name=filename.rsplit(".", 1)[0], description=f"Auto-created from {filename}")
        db.add(concept)

    db.commit()
    db.refresh(doc)
    return {
        "document_id": doc.id,
        "filename": doc.filename,
        "page_count": doc.page_count,
        "micro_lessons_created": created_lessons,
        "chunks_created": created_chunks,
    }


def extract_clean_text_from_html(html: str) -> tuple[str, str]:
    """Strip boilerplate tags from fetched HTML and return (title, clean_text)."""
    soup = BeautifulSoup(html, "html.parser")
    title = soup.title.string.strip() if soup.title and soup.title.string else "Approved Web Resource"
    for tag in soup(["script", "style", "nav", "footer", "header", "aside"]):
        tag.decompose()
    text = re.sub(r"\s+", " ", soup.get_text(" ", strip=True)).strip()
    return title[:240], text


def ingest_approved_url(
    db: Session,
    *,
    course_id: str,
    url: str,
    added_by: str,
    title_override: str | None = None,
    raw_text_override: str | None = None,
) -> dict:
    """Fetch and index a teacher-allowlisted educational URL into Dual-Level KB."""
    parsed = urlparse(url.strip())
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("URL must be a valid http(s) address")

    domain = parsed.netloc.lower()
    if raw_text_override is not None:
        page_title = title_override or domain
        clean_text = raw_text_override.strip()
    else:
        with httpx.Client(timeout=12.0, follow_redirects=True) as client:
            resp = client.get(url, headers={"User-Agent": "AI-Tutor-RAG-Ingestor/1.0"})
            resp.raise_for_status()
        page_title, clean_text = extract_clean_text_from_html(resp.text)
        if title_override:
            page_title = title_override

    if not clean_text:
        raise ValueError("No readable text extracted from the URL")

    url_record = ApprovedURL(
        course_id=course_id,
        domain=domain,
        url=url.strip(),
        title=page_title,
        status="ready",
        added_by=added_by,
    )
    db.add(url_record)
    db.flush()

    summary, points, check_prompt = _build_micro_lesson_summary(page_title, clean_text)
    lesson = MicroLesson(
        course_id=course_id,
        order_idx=1,
        title=page_title,
        summary_md=summary,
        key_points=points,
        micro_check_prompt=check_prompt,
        source_type="url",
        approved_url_id=url_record.id,
        source_url=url_record.url,
    )
    db.add(lesson)
    db.flush()

    chunks_created = 0
    for c_idx, chunk_text in enumerate(chunk_words(clean_text)):
        chunk = KnowledgeChunk(
            course_id=course_id,
            micro_lesson_id=lesson.id,
            approved_url_id=url_record.id,
            source_type="url",
            source_title=page_title,
            source_url=url_record.url,
            chunk_index=c_idx,
            content=chunk_text,
            embedding=embed_text(chunk_text),
        )
        db.add(chunk)
        chunks_created += 1

    db.commit()
    db.refresh(url_record)
    return {
        "approved_url_id": url_record.id,
        "domain": url_record.domain,
        "title": url_record.title,
        "micro_lessons_created": 1,
        "chunks_created": chunks_created,
    }
