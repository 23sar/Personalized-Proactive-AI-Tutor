"""Phases 3-5 tests: Teacher Live Console, Explainability, Overrides, WebSockets, and Voice Cloning."""

from pathlib import Path
import sys

from fastapi.testclient import TestClient
import pytest

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'test_p345.db'}")
    monkeypatch.setenv("STORAGE_ROOT", str(tmp_path / "storage"))
    for mod in list(sys.modules):
        if mod == "app" or mod.startswith("app."):
            del sys.modules[mod]

    from app.db.session import init_db
    from app.main import app

    init_db()
    with TestClient(app) as tc:
        yield tc


def test_teacher_live_console_override_and_voice_synthesis(client: TestClient):
    # 1. Create admin -> teacher -> course -> content -> student
    admin_tok = client.post(
        "/api/auth/register",
        json={"name": "Admin", "email": "admin@iiests.ac.in", "password": "secret123", "role": "admin"},
    ).json()["access_token"]

    client.post(
        "/api/admin/users",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={"name": "Prof. Manas Hira", "email": "prof@iiests.ac.in", "password": "secret123", "role": "teacher"},
    )
    teacher_tok = client.post(
        "/api/auth/login",
        json={"email": "prof@iiests.ac.in", "password": "secret123"},
    ).json()["access_token"]

    course_id = client.post(
        "/api/courses",
        headers={"Authorization": f"Bearer {teacher_tok}"},
        json={"code": "CS601", "title": "Cognitive AI", "description": ""},
    ).json()["id"]

    client.post(
        f"/api/courses/{course_id}/urls",
        headers={"Authorization": f"Bearer {teacher_tok}"},
        json={
            "url": "https://www.w3schools.com/python/",
            "title": "W3Schools Python",
            "raw_text_override": "Python uses indentation to define code blocks and supports dynamic typing.",
        },
    )

    # 2. Teacher creates a voice profile, uploads reference sample, and assigns it to the course
    vp_id = client.post(
        "/api/voices",
        headers={"Authorization": f"Bearer {teacher_tok}"},
        json={"name": "Prof. Manas Hira Cloned Voice", "provider": "openvoice"},
    ).json()["id"]

    r_sample = client.post(
        f"/api/voice/profiles/{vp_id}/sample",
        headers={"Authorization": f"Bearer {teacher_tok}"},
        files={"file": ("input.wav", b"RIFF0000WAVEfmt ", "audio/wav")},
    )
    assert r_sample.status_code == 200
    assert r_sample.json()["has_ref_audio"] is True

    r_def = client.post(
        f"/api/voice/courses/{course_id}/default-voice",
        headers={"Authorization": f"Bearer {teacher_tok}"},
        json={"voice_profile_id": vp_id},
    )
    assert r_def.status_code == 200

    # 3. Student starts session & triggers camera distraction alert
    student_tok = client.post(
        "/api/auth/register",
        json={"name": "Sarthak", "email": "sarthak@students.iiests.ac.in", "password": "secret123"},
    ).json()["access_token"]

    session_id = client.post(
        "/api/sessions/start",
        headers={"Authorization": f"Bearer {student_tok}"},
        json={"course_id": course_id, "experiment_arm": "proactive"},
    ).json()["session_id"]

    client.post(
        f"/api/sessions/{session_id}/telemetry/batch",
        headers={"Authorization": f"Bearer {student_tok}"},
        json={"concentration_state": "DISTRACTED", "distraction_streak_ms": 10000},
    )

    # 4. Student synthesizes voice audio using course default OpenVoice profile (falls back safely to WAV when no GPU server is up)
    r_tts = client.post(
        "/api/voice/synthesize",
        headers={"Authorization": f"Bearer {student_tok}"},
        json={"text": "Let us review Python indentation together.", "course_id": course_id},
    )
    assert r_tts.status_code == 200
    assert r_tts.headers["content-type"].startswith("audio/wav")
    assert r_tts.content[:4] == b"RIFF"

    # 5. Teacher inspects live classroom view & 'Why flagged?' explainability
    live = client.get(
        f"/api/teacher/courses/{course_id}/live",
        headers={"Authorization": f"Bearer {teacher_tok}"},
    ).json()
    assert len(live["students"]) == 1
    assert live["students"][0]["status_band"] == "amber"
    assert live["students"][0]["latest_flag"]["flag_type"] == "CONCENTRATION_LOSS"

    explain = client.get(
        f"/api/teacher/sessions/{session_id}/explain",
        headers={"Authorization": f"Bearer {teacher_tok}"},
    ).json()
    assert len(explain["attention_flags"]) >= 1
    assert len(explain["interventions"]) >= 1

    # 6. Teacher connects via WebSocket/REST override: Pause AI + Direct Message
    r_pause = client.post(
        f"/api/teacher/sessions/{session_id}/override",
        headers={"Authorization": f"Bearer {teacher_tok}"},
        json={"action_type": "pause_ai"},
    )
    assert r_pause.status_code == 200
    assert r_pause.json()["ai_paused"] is True

    # Student chat respects TEACHER_OVERRIDE_PAUSED
    r_chat = client.post(
        f"/api/sessions/{session_id}/chat",
        headers={"Authorization": f"Bearer {student_tok}"},
        json={"message": "Can you help me?"},
    )
    assert r_chat.json()["fsm_state"] == "TEACHER_OVERRIDE_PAUSED"

    r_msg = client.post(
        f"/api/teacher/sessions/{session_id}/override",
        headers={"Authorization": f"Bearer {teacher_tok}"},
        json={"action_type": "direct_message", "message": "Let me explain indentation directly."},
    )
    assert r_msg.status_code == 200

    # 7. Teacher adjusts concept mastery & resumes AI
    concept_id = explain["concept_mastery"][0]["concept_id"] if explain["concept_mastery"] else None
    if concept_id:
        r_m = client.post(
            f"/api/teacher/sessions/{session_id}/override",
            headers={"Authorization": f"Bearer {teacher_tok}"},
            json={
                "action_type": "adjust_mastery",
                "concept_id": concept_id,
                "mastery_prob": 0.88,
                "misconception_note": "Verified manually",
            },
        )
        assert r_m.status_code == 200
