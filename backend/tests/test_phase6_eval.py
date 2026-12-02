"""Phase 6 tests: 3-Arm Comparative Evaluation Summary & Demo Seed verification."""

from pathlib import Path
import sys

from fastapi.testclient import TestClient
import pytest

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'test_p6.db'}")
    monkeypatch.setenv("STORAGE_ROOT", str(tmp_path / "storage"))
    for mod in list(sys.modules):
        if mod == "app" or mod.startswith("app."):
            del sys.modules[mod]

    from app.db.session import init_db
    from app.main import app

    init_db()
    with TestClient(app) as tc:
        yield tc


def test_three_arm_evaluation_summary(client: TestClient):
    admin_tok = client.post(
        "/api/auth/register",
        json={"name": "Admin", "email": "a@iiests.ac.in", "password": "secret123", "role": "admin"},
    ).json()["access_token"]
    course_id = client.post(
        "/api/courses",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={"code": "CS701", "title": "Eval Course", "description": ""},
    ).json()["id"]
    q_id = client.post(
        f"/api/courses/{course_id}/questions",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={"format": "yes_no", "difficulty": 1, "prompt": "Is 2+2=4?", "options": ["Yes", "No"], "answer_key": "Yes"},
    ).json()["id"]

    # Student 1 runs Reactive arm
    s1_tok = client.post(
        "/api/auth/register",
        json={"name": "S1", "email": "s1@iiests.ac.in", "password": "secret123"},
    ).json()["access_token"]
    s1_id = client.post(
        "/api/sessions/start",
        headers={"Authorization": f"Bearer {s1_tok}"},
        json={"course_id": course_id, "experiment_arm": "reactive"},
    ).json()["session_id"]
    client.post(
        f"/api/sessions/{s1_id}/submit",
        headers={"Authorization": f"Bearer {s1_tok}"},
        json={"question_id": q_id, "answer": "No", "response_time_ms": 4000, "attempt_count": 1},
    )

    # Student 2 runs Proactive arm
    s2_tok = client.post(
        "/api/auth/register",
        json={"name": "S2", "email": "s2@iiests.ac.in", "password": "secret123"},
    ).json()["access_token"]
    s2_id = client.post(
        "/api/sessions/start",
        headers={"Authorization": f"Bearer {s2_tok}"},
        json={"course_id": course_id, "experiment_arm": "proactive"},
    ).json()["session_id"]
    client.post(
        f"/api/sessions/{s2_id}/telemetry/batch",
        headers={"Authorization": f"Bearer {s2_tok}"},
        json={"concentration_state": "DISTRACTED", "distraction_streak_ms": 9500, "total_response_ms": 9500},
    )

    eval_data = client.get(
        f"/api/evaluation/courses/{course_id}/summary",
        headers={"Authorization": f"Bearer {admin_tok}"},
    ).json()

    arms = {a["experiment_arm"]: a for a in eval_data["arms"]}
    assert arms["reactive"]["session_count"] == 1
    assert arms["reactive"]["intervention_count"] == 0
    assert arms["proactive"]["session_count"] == 1
    assert arms["proactive"]["intervention_count"] >= 1
    assert arms["proactive"]["attention_flag_count"] >= 1
