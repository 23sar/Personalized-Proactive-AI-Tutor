"""Course, Dual-Level Knowledge Base, Hybrid Search, Question Bank, and Voice Profile routes."""

from io import BytesIO

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile, status
from pydantic import BaseModel, Field
from pypdf import PdfReader
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.security import get_current_user, require_roles
from app.db.models import (
    ApprovedURL,
    Concept,
    Course,
    Document,
    Enrollment,
    MicroLesson,
    Question,
    User,
    VoiceProfile,
)
from app.db.session import get_db
from app.kb.ingest import ingest_approved_url, ingest_pdf_bytes
from app.kb.search import hybrid_search
from app.storage.local import storage

router = APIRouter(prefix="/api", tags=["courses-kb"])


class CourseCreate(BaseModel):
    code: str = Field(min_length=2, max_length=32)
    title: str = Field(min_length=3, max_length=200)
    description: str = ""


class URLIngestRequest(BaseModel):
    url: str
    title: str | None = None
    raw_text_override: str | None = None


class MicroLessonUpdate(BaseModel):
    title: str | None = None
    summary_md: str | None = None
    key_points: list[str] | None = None
    micro_check_prompt: str | None = None


class SearchRequest(BaseModel):
    query: str = Field(min_length=2)
    top_k: int = Field(default=5, ge=1, le=20)


class QuestionCreate(BaseModel):
    concept_id: str | None = None
    source_type: str = Field(default="prof_bank", pattern="^(prof_bank|llm_generated)$")
    format: str = Field(pattern="^(mcq|short|one_word|yes_no)$")
    difficulty: int = Field(default=2, ge=1, le=5)
    prompt: str = Field(min_length=5)
    options: list[str] = Field(default_factory=list)
    answer_key: str = Field(min_length=1)
    explanation: str = ""


class VoiceProfileCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    provider: str = Field(default="openvoice", pattern="^(openvoice|minimax|gemini_tts|browser)$")
    external_voice_id: str | None = None


def _ensure_course_exists(db: Session, course_id: str) -> Course:
    course = db.get(Course, course_id)
    if course is None:
        raise HTTPException(status_code=404, detail="Course not found")
    return course


@router.get("/courses")
def list_courses(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    courses = db.scalars(select(Course).order_by(Course.created_at.desc())).all()
    enrolled_ids = set(
        db.scalars(select(Enrollment.course_id).where(Enrollment.student_id == current_user.id)).all()
    )
    return [
        {
            "id": c.id,
            "code": c.code,
            "title": c.title,
            "description": c.description,
            "teacher_id": c.teacher_id,
            "default_voice_id": c.default_voice_id,
            "enrolled": c.id in enrolled_ids,
        }
        for c in courses
    ]


@router.post("/courses", status_code=status.HTTP_201_CREATED)
def create_course(
    payload: CourseCreate,
    current_user: User = Depends(require_roles("teacher", "admin")),
    db: Session = Depends(get_db),
) -> dict:
    code_norm = payload.code.strip().upper()
    if db.scalar(select(Course).where(Course.code == code_norm)):
        raise HTTPException(status_code=409, detail="Course code already exists")
    course = Course(
        code=code_norm,
        title=payload.title.strip(),
        description=payload.description.strip(),
        teacher_id=current_user.id,
    )
    db.add(course)
    db.commit()
    db.refresh(course)
    return {
        "id": course.id,
        "code": course.code,
        "title": course.title,
        "description": course.description,
        "teacher_id": course.teacher_id,
    }


@router.post("/courses/{course_id}/enroll")
def enroll_self(
    course_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    _ensure_course_exists(db, course_id)
    existing = db.scalar(
        select(Enrollment).where(Enrollment.course_id == course_id, Enrollment.student_id == current_user.id)
    )
    if existing is None:
        db.add(Enrollment(course_id=course_id, student_id=current_user.id))
        db.commit()
    return {"course_id": course_id, "student_id": current_user.id, "enrolled": True}


@router.post("/courses/{course_id}/documents", status_code=status.HTTP_201_CREATED)
async def upload_course_pdf(
    course_id: str,
    file: UploadFile = File(...),
    current_user: User = Depends(require_roles("teacher", "admin")),
    db: Session = Depends(get_db),
) -> dict:
    _ensure_course_exists(db, course_id)
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF uploads are supported")
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="Uploaded PDF is empty")
    try:
        return ingest_pdf_bytes(
            db,
            course_id=course_id,
            filename=file.filename,
            raw_bytes=raw,
            uploaded_by=current_user.id,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Failed to parse PDF: {exc}") from exc


@router.get("/courses/{course_id}/documents")
def list_documents(
    course_id: str,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    _ensure_course_exists(db, course_id)
    docs = db.scalars(select(Document).where(Document.course_id == course_id).order_by(Document.created_at.desc())).all()
    return [
        {
            "id": d.id,
            "filename": d.filename,
            "page_count": d.page_count,
            "status": d.status,
            "created_at": d.created_at.isoformat(),
        }
        for d in docs
    ]


@router.get("/courses/{course_id}/documents/{doc_id}/pages/{page_number}")
def get_original_pdf_page(
    course_id: str,
    doc_id: str,
    page_number: int,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Supports the 'View Original Page' verification modal."""
    doc = db.get(Document, doc_id)
    if doc is None or doc.course_id != course_id:
        raise HTTPException(status_code=404, detail="Document not found")
    if page_number < 1 or page_number > max(1, doc.page_count):
        raise HTTPException(status_code=400, detail="Page number out of range")
    raw = storage.read_bytes(doc.storage_key)
    reader = PdfReader(BytesIO(raw))
    text_content = (reader.pages[page_number - 1].extract_text() or "").strip()
    return {
        "document_id": doc.id,
        "filename": doc.filename,
        "page_number": page_number,
        "page_count": doc.page_count,
        "text": text_content,
        "pdf_url": f"/api/courses/{course_id}/documents/{doc_id}/file",
    }


@router.get("/courses/{course_id}/documents/{doc_id}/file")
def download_original_pdf(
    course_id: str,
    doc_id: str,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    doc = db.get(Document, doc_id)
    if doc is None or doc.course_id != course_id:
        raise HTTPException(status_code=404, detail="Document not found")
    raw = storage.read_bytes(doc.storage_key)
    return Response(content=raw, media_type="application/pdf")


@router.delete("/courses/{course_id}/documents/{doc_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(
    course_id: str,
    doc_id: str,
    _: User = Depends(require_roles("teacher", "admin")),
    db: Session = Depends(get_db),
) -> None:
    doc = db.get(Document, doc_id)
    if doc is None or doc.course_id != course_id:
        raise HTTPException(status_code=404, detail="Document not found")
    storage.delete(doc.storage_key)
    db.delete(doc)
    db.commit()


@router.post("/courses/{course_id}/urls", status_code=status.HTTP_201_CREATED)
def add_approved_url(
    course_id: str,
    payload: URLIngestRequest,
    current_user: User = Depends(require_roles("teacher", "admin")),
    db: Session = Depends(get_db),
) -> dict:
    _ensure_course_exists(db, course_id)
    try:
        return ingest_approved_url(
            db,
            course_id=course_id,
            url=payload.url,
            added_by=current_user.id,
            title_override=payload.title,
            raw_text_override=payload.raw_text_override,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"URL ingestion failed: {exc}") from exc


@router.get("/courses/{course_id}/urls")
def list_approved_urls(
    course_id: str,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    _ensure_course_exists(db, course_id)
    urls = db.scalars(select(ApprovedURL).where(ApprovedURL.course_id == course_id)).all()
    return [
        {"id": u.id, "domain": u.domain, "url": u.url, "title": u.title, "status": u.status}
        for u in urls
    ]


@router.get("/courses/{course_id}/micro-lessons")
def list_micro_lessons(
    course_id: str,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    _ensure_course_exists(db, course_id)
    lessons = db.scalars(
        select(MicroLesson).where(MicroLesson.course_id == course_id).order_by(MicroLesson.order_idx.asc())
    ).all()
    return [
        {
            "id": l.id,
            "order_idx": l.order_idx,
            "title": l.title,
            "summary_md": l.summary_md,
            "key_points": l.key_points,
            "micro_check_prompt": l.micro_check_prompt,
            "source_type": l.source_type,
            "document_id": l.document_id,
            "page_number": l.page_number,
            "source_url": l.source_url,
        }
        for l in lessons
    ]


@router.patch("/courses/{course_id}/micro-lessons/{lesson_id}")
def edit_micro_lesson(
    course_id: str,
    lesson_id: str,
    payload: MicroLessonUpdate,
    _: User = Depends(require_roles("teacher", "admin")),
    db: Session = Depends(get_db),
) -> dict:
    lesson = db.get(MicroLesson, lesson_id)
    if lesson is None or lesson.course_id != course_id:
        raise HTTPException(status_code=404, detail="Micro-lesson not found")
    if payload.title is not None:
        lesson.title = payload.title
    if payload.summary_md is not None:
        lesson.summary_md = payload.summary_md
    if payload.key_points is not None:
        lesson.key_points = payload.key_points
    if payload.micro_check_prompt is not None:
        lesson.micro_check_prompt = payload.micro_check_prompt
    db.commit()
    db.refresh(lesson)
    return {"id": lesson.id, "title": lesson.title, "summary_md": lesson.summary_md}


@router.post("/courses/{course_id}/search")
def search_course_kb(
    course_id: str,
    payload: SearchRequest,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    _ensure_course_exists(db, course_id)
    hits = hybrid_search(db, course_id=course_id, query=payload.query, top_k=payload.top_k)
    return {"course_id": course_id, "query": payload.query, "hits": hits}


@router.get("/courses/{course_id}/questions")
def list_questions(
    course_id: str,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    _ensure_course_exists(db, course_id)
    rows = db.scalars(select(Question).where(Question.course_id == course_id)).all()
    return [
        {
            "id": q.id,
            "concept_id": q.concept_id,
            "source_type": q.source_type,
            "format": q.format,
            "difficulty": q.difficulty,
            "prompt": q.prompt,
            "options": q.options,
        }
        for q in rows
    ]


@router.post("/courses/{course_id}/questions", status_code=status.HTTP_201_CREATED)
def create_question(
    course_id: str,
    payload: QuestionCreate,
    current_user: User = Depends(require_roles("teacher", "admin")),
    db: Session = Depends(get_db),
) -> dict:
    _ensure_course_exists(db, course_id)
    q = Question(
        course_id=course_id,
        concept_id=payload.concept_id,
        source_type=payload.source_type,
        format=payload.format,
        difficulty=payload.difficulty,
        prompt=payload.prompt,
        options=payload.options,
        answer_key=payload.answer_key,
        explanation=payload.explanation,
        created_by=current_user.id,
    )
    db.add(q)
    db.commit()
    db.refresh(q)
    return {"id": q.id, "format": q.format, "prompt": q.prompt}


@router.get("/voices")
def list_voices(
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    rows = db.scalars(select(VoiceProfile).order_by(VoiceProfile.created_at.desc())).all()
    return [
        {
            "id": v.id,
            "name": v.name,
            "provider": v.provider,
            "owner_role": v.owner_role,
            "has_ref_audio": v.ref_audio_key is not None,
        }
        for v in rows
    ]


@router.post("/voices", status_code=status.HTTP_201_CREATED)
def create_voice_profile(
    payload: VoiceProfileCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    vp = VoiceProfile(
        owner_id=current_user.id,
        owner_role=current_user.role,
        name=payload.name.strip(),
        provider=payload.provider,
        external_voice_id=payload.external_voice_id,
    )
    db.add(vp)
    db.commit()
    db.refresh(vp)
    return {"id": vp.id, "name": vp.name, "provider": vp.provider, "owner_role": vp.owner_role}
