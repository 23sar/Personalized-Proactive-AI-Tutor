"""Teacher Live Console, Explainability ('Why flagged?'), Override APIs, and WebSockets."""

from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.security import require_roles
from app.db.models import (
    AttentionFlag,
    ChatMessage,
    Concept,
    Course,
    Intervention,
    StudentConceptState,
    TeacherOverride,
    TelemetrySummary,
    TutorSession,
    User,
)
from app.db.session import get_db
from app.realtime.hub import hub

router = APIRouter(tags=["teacher-realtime"])


class TeacherOverrideRequest(BaseModel):
    action_type: str = Field(
        pattern="^(pause_ai|resume_ai|direct_message|force_revision|adjust_difficulty|adjust_mastery)$"
    )
    message: str | None = None
    difficulty: int | None = Field(default=None, ge=1, le=5)
    concept_id: str | None = None
    mastery_prob: float | None = Field(default=None, ge=0.01, le=0.99)
    misconception_note: str | None = None


@router.get("/api/teacher/courses/{course_id}/live")
def get_live_classroom_view(
    course_id: str,
    _: User = Depends(require_roles("teacher", "admin")),
    db: Session = Depends(get_db),
) -> dict:
    course = db.get(Course, course_id)
    if course is None:
        raise HTTPException(status_code=404, detail="Course not found")

    sessions = db.scalars(
        select(TutorSession).where(TutorSession.course_id == course_id).order_by(TutorSession.created_at.desc())
    ).all()

    student_ids = list({s.student_id for s in sessions})
    users = {u.id: u for u in db.scalars(select(User).where(User.id.in_(student_ids))).all()} if student_ids else {}

    rows = []
    for s in sessions:
        student = users.get(s.student_id)
        states = db.scalars(
            select(StudentConceptState).where(StudentConceptState.student_id == s.student_id)
        ).all()
        avg_mastery = round(sum(st.mastery_prob for st in states) / len(states), 3) if states else 0.3
        max_forgetting = round(max((st.forgetting_risk for st in states), default=0.0), 3)
        latest_flag = db.scalar(
            select(AttentionFlag).where(AttentionFlag.session_id == s.id).order_by(AttentionFlag.created_at.desc())
        )
        latest_intervention = db.scalar(
            select(Intervention).where(Intervention.session_id == s.id).order_by(Intervention.created_at.desc())
        )

        status_band = "green"
        if latest_intervention and latest_intervention.policy_action == "ESCALATE_TO_TEACHER":
            status_band = "red"
        elif latest_flag and latest_flag.severity_score >= 0.65:
            status_band = "amber"

        rows.append(
            {
                "session_id": s.id,
                "student_id": s.student_id,
                "student_name": student.name if student else "Student",
                "student_email": student.email if student else "",
                "experiment_arm": s.experiment_arm,
                "fsm_state": s.fsm_state,
                "route_decision": s.route_decision,
                "ai_paused": s.ai_paused,
                "current_difficulty": s.current_difficulty,
                "average_mastery": avg_mastery,
                "max_forgetting_risk": max_forgetting,
                "status_band": status_band,
                "latest_flag": (
                    {
                        "flag_type": latest_flag.flag_type,
                        "severity_score": latest_flag.severity_score,
                        "concentration_state": latest_flag.concentration_state,
                        "explanation": latest_flag.explanation,
                    }
                    if latest_flag
                    else None
                ),
            }
        )

    return {"course_id": course_id, "course_title": course.title, "students": rows}


@router.get("/api/teacher/sessions/{session_id}/explain")
def explain_student_session(
    session_id: str,
    _: User = Depends(require_roles("teacher", "admin")),
    db: Session = Depends(get_db),
) -> dict:
    session = db.get(TutorSession, session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found")

    student = db.get(User, session.student_id)
    concepts = {
        c.id: c.name
        for c in db.scalars(select(Concept).where(Concept.course_id == session.course_id)).all()
    }
    concept_states = db.scalars(
        select(StudentConceptState).where(
            StudentConceptState.student_id == session.student_id,
            StudentConceptState.concept_id.in_(list(concepts.keys())) if concepts else True,
        )
    ).all()
    flags = db.scalars(
        select(AttentionFlag).where(AttentionFlag.session_id == session.id).order_by(AttentionFlag.created_at.desc()).limit(15)
    ).all()
    interventions = db.scalars(
        select(Intervention).where(Intervention.session_id == session.id).order_by(Intervention.created_at.desc()).limit(15)
    ).all()
    telemetry = db.scalars(
        select(TelemetrySummary).where(TelemetrySummary.session_id == session.id).order_by(TelemetrySummary.created_at.desc()).limit(10)
    ).all()
    messages = db.scalars(
        select(ChatMessage).where(ChatMessage.session_id == session.id).order_by(ChatMessage.created_at.asc())
    ).all()

    return {
        "session_id": session.id,
        "student_name": student.name if student else "Student",
        "fsm_state": session.fsm_state,
        "ai_paused": session.ai_paused,
        "current_difficulty": session.current_difficulty,
        "concept_mastery": [
            {
                "concept_id": st.concept_id,
                "concept_name": concepts.get(st.concept_id, "Concept"),
                "mastery_prob": st.mastery_prob,
                "forgetting_risk": st.forgetting_risk,
                "stability_hours": st.stability_hours,
            }
            for st in concept_states
        ],
        "attention_flags": [
            {
                "flag_type": f.flag_type,
                "severity_score": f.severity_score,
                "concentration_state": f.concentration_state,
                "explanation": f.explanation,
                "created_at": f.created_at.isoformat(),
            }
            for f in flags
        ],
        "interventions": [
            {
                "detected_cause": i.detected_cause,
                "policy_action": i.policy_action,
                "explanation_text": i.explanation_text,
                "tutor_message": i.tutor_message,
                "created_at": i.created_at.isoformat(),
            }
            for i in interventions
        ],
        "recent_telemetry": [
            {
                "idle_streak_ms": t.idle_streak_ms,
                "erase_ratio": t.erase_ratio,
                "backspace_count": t.backspace_count,
                "tab_blur_count": t.tab_blur_count,
            }
            for t in telemetry
        ],
        "transcript": [
            {"sender_role": m.sender_role, "content": m.content, "created_at": m.created_at.isoformat()}
            for m in messages
        ],
    }


@router.post("/api/teacher/sessions/{session_id}/override")
async def apply_teacher_override(
    session_id: str,
    payload: TeacherOverrideRequest,
    teacher: User = Depends(require_roles("teacher", "admin")),
    db: Session = Depends(get_db),
) -> dict:
    session = db.get(TutorSession, session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found")

    action = payload.action_type
    ws_event: dict = {"type": "teacher_override", "action_type": action, "teacher_name": teacher.name}

    if action == "pause_ai":
        session.ai_paused = True
        session.fsm_state = "TEACHER_OVERRIDE_PAUSED"
    elif action == "resume_ai":
        session.ai_paused = False
        session.fsm_state = "MICRO_LESSON_STUDY"
    elif action == "direct_message":
        if not payload.message or not payload.message.strip():
            raise HTTPException(status_code=400, detail="Direct message text is required")
        msg_text = payload.message.strip()
        db.add(
            ChatMessage(
                session_id=session.id,
                sender_role="teacher",
                content=msg_text,
                fsm_state=session.fsm_state,
            )
        )
        ws_event["message"] = msg_text
    elif action == "force_revision":
        session.route_decision = "revise"
        session.fsm_state = "REVISION_GATE"
        db.add(
            ChatMessage(
                session_id=session.id,
                sender_role="teacher",
                content="Your instructor switched your session to Targeted Revision.",
                fsm_state=session.fsm_state,
            )
        )
        ws_event["route_decision"] = "revise"
    elif action == "adjust_difficulty":
        if payload.difficulty is None:
            raise HTTPException(status_code=400, detail="Difficulty value (1-5) is required")
        session.current_difficulty = payload.difficulty
        ws_event["difficulty"] = payload.difficulty
    elif action == "adjust_mastery":
        if not payload.concept_id or payload.mastery_prob is None:
            raise HTTPException(status_code=400, detail="concept_id and mastery_prob are required")
        st = db.scalar(
            select(StudentConceptState).where(
                StudentConceptState.student_id == session.student_id,
                StudentConceptState.concept_id == payload.concept_id,
            )
        )
        if st is None:
            raise HTTPException(status_code=404, detail="Concept state not found for student")
        st.mastery_prob = payload.mastery_prob
        st.forgetting_risk = round(max(0.0, 1.0 - payload.mastery_prob), 4)
        if payload.misconception_note:
            meta = dict(st.meta or {})
            meta["teacher_misconception_note"] = payload.misconception_note
            st.meta = meta
        ws_event["mastery_prob"] = payload.mastery_prob

    db.add(
        TeacherOverride(
            teacher_id=teacher.id,
            session_id=session.id,
            action_type=action,
            payload=payload.model_dump(exclude_none=True),
        )
    )
    db.commit()

    await hub.send_to_session(session.id, ws_event)
    await hub.broadcast_to_teachers(session.course_id, {"type": "classroom_refresh", "session_id": session.id})

    return {
        "session_id": session.id,
        "action_type": action,
        "ai_paused": session.ai_paused,
        "fsm_state": session.fsm_state,
        "route_decision": session.route_decision,
        "current_difficulty": session.current_difficulty,
    }


@router.websocket("/ws/sessions/{session_id}")
async def student_session_ws(ws: WebSocket, session_id: str) -> None:
    await hub.connect_session(session_id, ws)
    try:
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        hub.disconnect_session(session_id, ws)


@router.websocket("/ws/teacher/courses/{course_id}")
async def teacher_course_ws(ws: WebSocket, course_id: str) -> None:
    await hub.connect_teacher_course(course_id, ws)
    try:
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        hub.disconnect_teacher_course(course_id, ws)
