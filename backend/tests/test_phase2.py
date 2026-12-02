"""Phase 2 tests: BKT + Forgetting, Revision Gate, Telemetry Flags, WHY Policy, and FSM Leak Guardrail."""

from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys

from fastapi.testclient import TestClient
import pytest

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.pedagogy.fsm import passes_answer_leak_guard
from app.student_model.bkt import compute_retention, update_bkt_and_forgetting


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'test_p2.db'}")
    monkeypatch.setenv("STORAGE_ROOT", str(tmp_path / "storage"))
    for mod in list(sys.modules):
        if mod == "app" or mod.startswith("app."):
            del sys.modules[mod]

    from app.db.session import init_db
    from app.main import app

    init_db()
    with TestClient(app) as tc:
        yield tc


def test_bkt_format_awareness_and_forgetting_decay():
    now = datetime.now(timezone.utc)
    # Short-answer correct answer boosts mastery significantly more than Yes/No (high guess rate)
    res_short = update_bkt_and_forgetting(
        prior_mastery=0.35,
        stability_hours=48.0,
        last_practiced_at=now,
        is_correct=True,
        question_format="short",
        now=now,
    )
    res_yn = update_bkt_and_forgetting(
        prior_mastery=0.35,
        stability_hours=48.0,
        last_practiced_at=now,
        is_correct=True,
        question_format="yes_no",
        now=now,
    )
    assert res_short.next_mastery > res_yn.next_mastery
    assert res_short.stability_hours > 48.0

    # Time elapsed decays retention
    decayed = compute_retention(0.90, now - timedelta(hours=72), stability_hours=48.0, now=now)
    assert decayed < 0.30


def test_answer_leak_guardrail():
    assert passes_answer_leak_guard("Try breaking the problem into subproblems.", "Memoization")
    assert not passes_answer_leak_guard("The answer is Memoization for dynamic programming.", "Memoization")


def test_revision_gate_telemetry_proactive_and_chat_flow(client: TestClient):
    # Setup admin, course, allowlisted content, and mixed-format questions
    r_admin = client.post(
        "/api/auth/register",
        json={"name": "Prof", "email": "prof@iiests.ac.in", "password": "secret123", "role": "admin"},
    )
    admin_token = r_admin.json()["access_token"]

    course_id = client.post(
        "/api/courses",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={"code": "CS501", "title": "Intelligent Tutoring", "description": ""},
    ).json()["id"]

    client.post(
        f"/api/courses/{course_id}/urls",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={
            "url": "https://www.geeksforgeeks.org/dynamic-programming/",
            "title": "Dynamic Programming Intro",
            "raw_text_override": (
                "Dynamic programming optimizes overlapping subproblems by caching subproblem results. "
                "Top-down caching is known as memoization, while bottom-up builds a table."
            ),
        },
    )

    q_id = client.post(
        f"/api/courses/{course_id}/questions",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={
            "format": "one_word",
            "difficulty": 2,
            "prompt": "What is top-down caching in Dynamic Programming called?",
            "answer_key": "Memoization",
        },
    ).json()["id"]

    # Student logs in and starts a proactive session
    student_token = client.post(
        "/api/auth/register",
        json={"name": "Mohit", "email": "mohit@students.iiests.ac.in", "password": "secret123"},
    ).json()["access_token"]

    sess = client.post(
        "/api/sessions/start",
        headers={"Authorization": f"Bearer {student_token}"},
        json={"course_id": course_id, "experiment_arm": "proactive"},
    ).json()
    session_id = sess["session_id"]

    # Revision warm-up with wrong answer routes student to targeted revision
    warmup = client.get(
        f"/api/sessions/{session_id}/warmup",
        headers={"Authorization": f"Bearer {student_token}"},
    ).json()
    assert len(warmup["questions"]) >= 1

    submit_w = client.post(
        f"/api/sessions/{session_id}/warmup/submit",
        headers={"Authorization": f"Bearer {student_token}"},
        json={"answers": [{"question_id": q_id, "answer": "Recursion", "response_time_ms": 6000, "attempt_count": 1}]},
    ).json()
    assert submit_w["route_decision"] == "revise"

    # Client camera distraction telemetry triggers proactive voice check-in
    tel = client.post(
        f"/api/sessions/{session_id}/telemetry/batch",
        headers={"Authorization": f"Bearer {student_token}"},
        json={
            "question_id": q_id,
            "idle_streak_ms": 14000,
            "concentration_state": "DISTRACTED",
            "distraction_streak_ms": 9000,
        },
    ).json()
    assert any(f["flag_type"] == "CONCENTRATION_LOSS" for f in tel["flags"])
    assert tel["proactive_intervention"] is not None
    assert tel["proactive_intervention"]["policy_action"] == "PROACTIVE_VOICE_CHECKIN"

    # Immediate second distraction batch within cooldown is suppressed
    tel2 = client.post(
        f"/api/sessions/{session_id}/telemetry/batch",
        headers={"Authorization": f"Bearer {student_token}"},
        json={"concentration_state": "DISTRACTED", "distraction_streak_ms": 9500},
    ).json()
    assert tel2["proactive_intervention"] is None

    # Student asks a direct question while active question key is Memoization -> leak guard guarantees key isn't leaked
    chat = client.post(
        f"/api/sessions/{session_id}/chat",
        headers={"Authorization": f"Bearer {student_token}"},
        json={"message": "Explain top-down caching in Dynamic Programming", "active_question_id": q_id},
    ).json()
    assert passes_answer_leak_guard(chat["reply"], "Memoization")
    assert len(chat["citations"]) >= 1
