"""Phase 1 integration tests: RBAC, Courses, Dual-Level KB (PDF + URL), Hybrid Search, and Voice Profiles."""

from io import BytesIO
from pathlib import Path
import sys

from fastapi.testclient import TestClient
from pypdf import PdfWriter
import pytest

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))


def _make_sample_pdf_bytes() -> bytes:
    """Create a minimal valid 1-page PDF in memory using pypdf."""
    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    buf = BytesIO()
    writer.write(buf)
    return buf.getvalue()


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'test.db'}")
    monkeypatch.setenv("STORAGE_ROOT", str(tmp_path / "storage"))

    # Reload config & session with isolated test database/storage paths.
    for mod in list(sys.modules):
        if mod == "app" or mod.startswith("app."):
            del sys.modules[mod]

    from app.main import app
    from app.db.session import init_db

    init_db()
    with TestClient(app) as tc:
        yield tc


def test_health_and_rbac_flow(client: TestClient):
    res = client.get("/api/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"

    # Bootstrap first user as admin
    r_admin = client.post(
        "/api/auth/register",
        json={"name": "Admin User", "email": "admin@iiests.ac.in", "password": "secret123", "role": "admin"},
    )
    assert r_admin.status_code == 201
    admin_token = r_admin.json()["access_token"]

    # Admin creates a teacher account
    r_teacher = client.post(
        "/api/admin/users",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={"name": "Prof. Manas Hira", "email": "mh@iiests.ac.in", "password": "secret123", "role": "teacher"},
    )
    assert r_teacher.status_code == 201

    # Teacher logs in and creates a course
    r_tlogin = client.post("/api/auth/login", json={"email": "mh@iiests.ac.in", "password": "secret123"})
    teacher_token = r_tlogin.json()["access_token"]

    r_course = client.post(
        "/api/courses",
        headers={"Authorization": f"Bearer {teacher_token}"},
        json={"code": "CS401", "title": "Artificial Intelligence", "description": "Proactive AI Tutor Demo"},
    )
    assert r_course.status_code == 201
    course_id = r_course.json()["id"]

    # Self-registered student cannot create a course (403)
    r_student = client.post(
        "/api/auth/register",
        json={"name": "Sarthak", "email": "sarthak@students.iiests.ac.in", "password": "secret123"},
    )
    assert r_student.status_code == 201
    student_token = r_student.json()["access_token"]

    r_forbidden = client.post(
        "/api/courses",
        headers={"Authorization": f"Bearer {student_token}"},
        json={"code": "CS999", "title": "Unauthorized", "description": ""},
    )
    assert r_forbidden.status_code == 403

    # Student cannot self-register as teacher once admin exists
    r_elevate = client.post(
        "/api/auth/register",
        json={"name": "Sneaky", "email": "sneaky@test.com", "password": "secret123", "role": "teacher"},
    )
    assert r_elevate.status_code == 403

    # Ingest an allowlisted URL with text override and test Hybrid Search
    r_url = client.post(
        f"/api/courses/{course_id}/urls",
        headers={"Authorization": f"Bearer {teacher_token}"},
        json={
            "url": "https://www.geeksforgeeks.org/bayesian-knowledge-tracing/",
            "title": "GFG: Bayesian Knowledge Tracing",
            "raw_text_override": (
                "Bayesian Knowledge Tracing (BKT) tracks student mastery probability P(Lt) "
                "across concepts using prior knowledge, learning rate, slip, and guess parameters."
            ),
        },
    )
    assert r_url.status_code == 201
    assert r_url.json()["chunks_created"] == 1

    r_lessons = client.get(
        f"/api/courses/{course_id}/micro-lessons",
        headers={"Authorization": f"Bearer {student_token}"},
    )
    assert r_lessons.status_code == 200
    assert len(r_lessons.json()) == 1

    r_search = client.post(
        f"/api/courses/{course_id}/search",
        headers={"Authorization": f"Bearer {student_token}"},
        json={"query": "How does Bayesian Knowledge Tracing track mastery?", "top_k": 3},
    )
    assert r_search.status_code == 200
    hits = r_search.json()["hits"]
    assert len(hits) == 1
    assert "Bayesian Knowledge Tracing" in hits[0]["content"]


def test_pdf_upload_and_modal_page_endpoint(client: TestClient, monkeypatch: pytest.MonkeyPatch):
    # Patch pypdf extract_text on blank page to simulate readable PDF content
    from pypdf import PageObject

    monkeypatch.setattr(PageObject, "extract_text", lambda self: "Dynamic Programming breaks problems into overlapping subproblems.")

    r_admin = client.post(
        "/api/auth/register",
        json={"name": "Admin", "email": "a@iiests.ac.in", "password": "secret123", "role": "admin"},
    )
    token = r_admin.json()["access_token"]
    course_id = client.post(
        "/api/courses",
        headers={"Authorization": f"Bearer {token}"},
        json={"code": "CS402", "title": "Algorithms", "description": ""},
    ).json()["id"]

    pdf_bytes = _make_sample_pdf_bytes()
    r_up = client.post(
        f"/api/courses/{course_id}/documents",
        headers={"Authorization": f"Bearer {token}"},
        files={"file": ("dp_notes.pdf", pdf_bytes, "application/pdf")},
    )
    assert r_up.status_code == 201
    doc_id = r_up.json()["document_id"]
    assert r_up.json()["micro_lessons_created"] == 1

    r_page = client.get(
        f"/api/courses/{course_id}/documents/{doc_id}/pages/1",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert r_page.status_code == 200
    assert "Dynamic Programming" in r_page.json()["text"]
