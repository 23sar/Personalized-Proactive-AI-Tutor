"""Phase 2 API routes: Sessions, Revision Gate, 3-5s Telemetry, Practice Evaluation, and Socratic Chat."""

from datetime import datetime, timezone
import re

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.security import get_current_user
from app.db.models import (
    AttentionFlag,
    ChatMessage,
    Concept,
    Course,
    Enrollment,
    Intervention,
    MicroLesson,
    Question,
    StudentConceptState,
    TelemetrySummary,
    TutorSession,
    User,
)
from app.db.session import get_db
from app.pedagogy.diagnosis import diagnose_cause_and_policy
from app.pedagogy.fsm import run_socratic_fsm_turn
from app.student_model.bkt import compute_retention, update_bkt_and_forgetting
from app.telemetry.engine import TelemetryBatchInput, extract_cognitive_flags, telemetry_window

router = APIRouter(prefix="/api", tags=["pedagogy-sessions"])


class SessionStartRequest(BaseModel):
    course_id: str
    experiment_arm: str = Field(default="proactive", pattern="^(reactive|personalized_reactive|proactive)$")


class WarmupAnswerItem(BaseModel):
    question_id: str
    answer: str
    response_time_ms: int = Field(default=5000, ge=0)
    attempt_count: int = Field(default=1, ge=1)


class WarmupSubmitRequest(BaseModel):
    answers: list[WarmupAnswerItem] = Field(min_length=1)


class TelemetryBatchRequest(BaseModel):
    question_id: str | None = None
    time_to_first_key_ms: int = Field(default=0, ge=0)
    total_response_ms: int = Field(default=0, ge=0)
    idle_streak_ms: int = Field(default=0, ge=0)
    backspace_count: int = Field(default=0, ge=0)
    erase_ratio: float = Field(default=0.0, ge=0.0, le=1.0)
    attempt_count: int = Field(default=0, ge=0)
    hint_request_count: int = Field(default=0, ge=0)
    tab_blur_count: int = Field(default=0, ge=0)
    concentration_state: str = Field(default="FOCUSED", pattern="^(FOCUSED|DRIFTING|DISTRACTED|ABSENT)$")
    distraction_streak_ms: int = Field(default=0, ge=0)


class PracticeSubmitRequest(BaseModel):
    question_id: str
    answer: str
    response_time_ms: int = Field(default=5000, ge=0)
    attempt_count: int = Field(default=1, ge=1)
    hint_used: bool = False
    backspace_count: int = Field(default=0, ge=0)
    erase_ratio: float = Field(default=0.0, ge=0.0, le=1.0)


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    active_question_id: str | None = None
    explanation_style: str = Field(default="standard", pattern="^(standard|eli10|step_by_step)$")


def _get_owned_session(db: Session, session_id: str, user: User) -> TutorSession:
    session = db.get(TutorSession, session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Tutor session not found")
    if user.role == "student" and session.student_id != user.id:
        raise HTTPException(status_code=403, detail="Cannot access another student's session")
    return session


def _ensure_concept_states(db: Session, student_id: str, course_id: str) -> list[StudentConceptState]:
    concepts = db.scalars(select(Concept).where(Concept.course_id == course_id)).all()
    if not concepts:
        return []
    existing = {
        s.concept_id: s
        for s in db.scalars(
            select(StudentConceptState).where(
                StudentConceptState.student_id == student_id,
                StudentConceptState.concept_id.in_([c.id for c in concepts]),
            )
        ).all()
    }
    created = False
    for c in concepts:
        if c.id not in existing:
            state = StudentConceptState(
                student_id=student_id,
                concept_id=c.id,
                mastery_prob=c.bkt_params.get("p_l0", 0.30),
                stability_hours=48.0,
                forgetting_risk=0.25,
                studied=False,
            )
            db.add(state)
            existing[c.id] = state
            created = True
    if created:
        db.commit()
    return list(existing.values())


def _normalize_answer(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())


def _grade_answer(question: Question, student_answer: str) -> bool:
    expected = _normalize_answer(question.answer_key)
    actual = _normalize_answer(student_answer)
    if not actual:
        return False
    if question.format in {"mcq", "yes_no", "one_word"}:
        return actual == expected
    # Short-answer: accept exact match or all key terms (>= 60% token overlap)
    if actual == expected or expected in actual:
        return True
    exp_tokens = {t for t in re.findall(r"[a-z0-9]+", expected) if len(t) > 2}
    act_tokens = set(re.findall(r"[a-z0-9]+", actual))
    if not exp_tokens:
        return False
    return (len(exp_tokens & act_tokens) / len(exp_tokens)) >= 0.6


def _ensure_warmup_questions(db: Session, course_id: str, user_id: str) -> list[Question]:
    questions = db.scalars(select(Question).where(Question.course_id == course_id)).all()
    if questions:
        return list(questions)

    # Auto-seed mixed-format questions from course Micro-Lessons when bank is empty.
    lessons = db.scalars(select(MicroLesson).where(MicroLesson.course_id == course_id).limit(3)).all()
    concept = db.scalar(select(Concept).where(Concept.course_id == course_id))
    concept_id = concept.id if concept else None

    if not lessons:
        return []

    generated: list[Question] = []
    formats = ["yes_no", "mcq", "one_word", "short"]
    for idx, lesson in enumerate(lessons):
        fmt = formats[idx % len(formats)]
        title = lesson.title
        if fmt == "yes_no":
            q = Question(
                course_id=course_id,
                concept_id=lesson.concept_id or concept_id,
                source_type="llm_generated",
                format="yes_no",
                difficulty=1,
                prompt=f"True or False (Yes/No): '{title}' is part of this course's approved material.",
                options=["Yes", "No"],
                answer_key="Yes",
                explanation=lesson.summary_md[:180],
                created_by=user_id,
            )
        elif fmt == "mcq":
            q = Question(
                course_id=course_id,
                concept_id=lesson.concept_id or concept_id,
                source_type="llm_generated",
                format="mcq",
                difficulty=2,
                prompt=f"Which focus topic corresponds directly to '{title}'?",
                options=[title, "Unrelated Networking Hardware", "Manual Spreadsheet Formatting", "None of these"],
                answer_key=title,
                explanation=lesson.summary_md[:180],
                created_by=user_id,
            )
        elif fmt == "one_word":
            first_kw = next((w for w in re.findall(r"[A-Za-z]{4,}", title)), "Concept")
            q = Question(
                course_id=course_id,
                concept_id=lesson.concept_id or concept_id,
                source_type="llm_generated",
                format="one_word",
                difficulty=2,
                prompt=f"Give the single key term that completes this lesson title: '{title.replace(first_kw, '____', 1)}'",
                options=[],
                answer_key=first_kw,
                explanation=lesson.summary_md[:180],
                created_by=user_id,
            )
        else:
            q = Question(
                course_id=course_id,
                concept_id=lesson.concept_id or concept_id,
                source_type="llm_generated",
                format="short",
                difficulty=3,
                prompt=lesson.micro_check_prompt or f"Summarize the core idea of '{title}'.",
                options=[],
                answer_key=title,
                explanation=lesson.summary_md[:180],
                created_by=user_id,
            )
        db.add(q)
        generated.append(q)

    db.commit()
    for q in generated:
        db.refresh(q)
    return generated


@router.post("/sessions/start", status_code=status.HTTP_201_CREATED)
def start_session(
    payload: SessionStartRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    course = db.get(Course, payload.course_id)
    if course is None:
        raise HTTPException(status_code=404, detail="Course not found")

    if not db.scalar(
        select(Enrollment).where(Enrollment.course_id == course.id, Enrollment.student_id == current_user.id)
    ):
        db.add(Enrollment(course_id=course.id, student_id=current_user.id))

    session = TutorSession(
        student_id=current_user.id,
        course_id=course.id,
        experiment_arm=payload.experiment_arm,
        fsm_state="REVISION_GATE",
        route_decision="pending",
    )
    db.add(session)
    db.commit()
    db.refresh(session)
    _ensure_concept_states(db, current_user.id, course.id)

    return {
        "session_id": session.id,
        "course_id": session.course_id,
        "experiment_arm": session.experiment_arm,
        "fsm_state": session.fsm_state,
        "route_decision": session.route_decision,
    }


@router.get("/sessions/{session_id}/warmup")
def get_warmup_quiz(
    session_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    session = _get_owned_session(db, session_id, current_user)
    states = _ensure_concept_states(db, session.student_id, session.course_id)
    questions = _ensure_warmup_questions(db, session.course_id, current_user.id)

    # Prioritize questions linked to highest forgetting risk or lowest retention.
    risk_by_concept = {
        s.concept_id: 1.0 - compute_retention(s.mastery_prob, s.last_practiced_at, s.stability_hours)
        for s in states
    }
    ordered = sorted(
        questions,
        key=lambda q: risk_by_concept.get(q.concept_id or "", 0.5),
        reverse=True,
    )[:5]

    return {
        "session_id": session.id,
        "questions": [
            {
                "id": q.id,
                "concept_id": q.concept_id,
                "source_type": q.source_type,
                "format": q.format,
                "difficulty": q.difficulty,
                "prompt": q.prompt,
                "options": q.options,
            }
            for q in ordered
        ],
    }


@router.post("/sessions/{session_id}/warmup/submit")
def submit_warmup_quiz(
    session_id: str,
    payload: WarmupSubmitRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    session = _get_owned_session(db, session_id, current_user)
    states = {s.concept_id: s for s in _ensure_concept_states(db, session.student_id, session.course_id)}
    now = datetime.now(timezone.utc)

    results = []
    correct_count = 0
    for item in payload.answers:
        q = db.get(Question, item.question_id)
        if q is None or q.course_id != session.course_id:
            raise HTTPException(status_code=404, detail=f"Question not found: {item.question_id}")
        is_correct = _grade_answer(q, item.answer)
        if is_correct:
            correct_count += 1

        updated_mastery = None
        if q.concept_id and q.concept_id in states:
            st = states[q.concept_id]
            res = update_bkt_and_forgetting(
                prior_mastery=st.mastery_prob,
                stability_hours=st.stability_hours,
                last_practiced_at=st.last_practiced_at,
                is_correct=is_correct,
                question_format=q.format,
                attempt_count=item.attempt_count,
                now=now,
            )
            st.mastery_prob = res.next_mastery
            st.stability_hours = res.stability_hours
            st.forgetting_risk = res.forgetting_risk
            st.studied = True
            st.last_practiced_at = now
            updated_mastery = res.next_mastery

        results.append(
            {
                "question_id": q.id,
                "format": q.format,
                "is_correct": is_correct,
                "updated_mastery": updated_mastery,
            }
        )

    accuracy = correct_count / max(1, len(payload.answers))
    avg_mastery = (
        sum(s.mastery_prob for s in states.values()) / len(states) if states else accuracy
    )
    route_decision = "continue" if (accuracy >= 0.60 and avg_mastery >= 0.50) else "revise"

    session.route_decision = route_decision
    session.fsm_state = "MICRO_LESSON_STUDY"
    db.commit()

    return {
        "session_id": session.id,
        "accuracy": round(accuracy, 3),
        "average_mastery": round(avg_mastery, 3),
        "route_decision": route_decision,
        "recommendation": (
            "Great recall! You are ready to continue into new Micro-Lessons."
            if route_decision == "continue"
            else "Some prior concepts look rusty—starting with Targeted Revision is recommended."
        ),
        "results": results,
    }


@router.post("/sessions/{session_id}/telemetry/batch")
def ingest_telemetry_batch(
    session_id: str,
    payload: TelemetryBatchRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    session = _get_owned_session(db, session_id, current_user)
    batch = TelemetryBatchInput(**payload.model_dump())
    telemetry_window.push(session.id, batch)
    baseline_ms = telemetry_window.median_response_ms(session.id)

    db.add(
        TelemetrySummary(
            session_id=session.id,
            question_id=payload.question_id,
            time_to_first_key_ms=payload.time_to_first_key_ms,
            total_response_ms=payload.total_response_ms,
            idle_streak_ms=payload.idle_streak_ms,
            backspace_count=payload.backspace_count,
            erase_ratio=payload.erase_ratio,
            attempt_count=payload.attempt_count,
            hint_request_count=payload.hint_request_count,
            tab_blur_count=payload.tab_blur_count,
        )
    )

    states = _ensure_concept_states(db, session.student_id, session.course_id)
    avg_mastery = sum(s.mastery_prob for s in states) / len(states) if states else 0.4
    max_forgetting = max((s.forgetting_risk for s in states), default=0.0)

    flags = extract_cognitive_flags(
        batch=batch,
        baseline_latency_ms=baseline_ms,
        mastery_prob=avg_mastery,
        forgetting_risk=max_forgetting,
    )
    for fl in flags:
        db.add(
            AttentionFlag(
                session_id=session.id,
                flag_type=fl.flag_type,
                severity_score=fl.severity_score,
                concentration_state=fl.concentration_state,
                explanation=fl.explanation,
            )
        )

    decision = diagnose_cause_and_policy(
        experiment_arm=session.experiment_arm,
        flags=flags,
        mastery_prob=avg_mastery,
        forgetting_risk=max_forgetting,
        attempt_count=payload.attempt_count,
        is_correct=None,
        ai_paused=session.ai_paused,
        last_interruption_at=session.last_interruption_at,
    )

    proactive_intervention = None
    if decision.should_interrupt:
        lesson = db.scalar(select(MicroLesson).where(MicroLesson.course_id == session.course_id))
        query_hint = lesson.title if lesson else "course fundamentals"
        turn = run_socratic_fsm_turn(
            db,
            course_id=session.course_id,
            student_message=query_hint,
            policy_action=decision.policy_action,
            preferred_language=current_user.preferred_language,
            ai_paused=session.ai_paused,
        )
        session.last_interruption_at = datetime.now(timezone.utc)
        session.fsm_state = turn.fsm_state
        db.add(
            Intervention(
                session_id=session.id,
                question_id=payload.question_id,
                detected_cause=decision.detected_cause,
                policy_action=decision.policy_action,
                explanation_text=decision.explanation_text,
                tutor_message=turn.reply_text,
                rag_chunk_ids=[c["chunk_id"] for c in turn.citations],
            )
        )
        db.add(
            ChatMessage(
                session_id=session.id,
                sender_role="ai_tutor",
                content=turn.reply_text,
                citations=turn.citations,
                fsm_state=turn.fsm_state,
            )
        )
        proactive_intervention = {
            "detected_cause": decision.detected_cause,
            "policy_action": decision.policy_action,
            "explanation": decision.explanation_text,
            "message": turn.reply_text,
            "citations": turn.citations,
        }

    db.commit()
    return {
        "flags": [
            {"flag_type": f.flag_type, "severity": f.severity_score, "explanation": f.explanation}
            for f in flags
        ],
        "proactive_intervention": proactive_intervention,
    }


@router.post("/sessions/{session_id}/submit")
def submit_practice_answer(
    session_id: str,
    payload: PracticeSubmitRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    session = _get_owned_session(db, session_id, current_user)
    q = db.get(Question, payload.question_id)
    if q is None or q.course_id != session.course_id:
        raise HTTPException(status_code=404, detail="Question not found")

    is_correct = _grade_answer(q, payload.answer)
    now = datetime.now(timezone.utc)
    states = {s.concept_id: s for s in _ensure_concept_states(db, session.student_id, session.course_id)}

    mastery_prob = 0.4
    forgetting_risk = 0.3
    if q.concept_id and q.concept_id in states:
        st = states[q.concept_id]
        bkt = update_bkt_and_forgetting(
            prior_mastery=st.mastery_prob,
            stability_hours=st.stability_hours,
            last_practiced_at=st.last_practiced_at,
            is_correct=is_correct,
            question_format=q.format,
            attempt_count=payload.attempt_count,
            hint_used=payload.hint_used,
            now=now,
        )
        st.mastery_prob = bkt.next_mastery
        st.stability_hours = bkt.stability_hours
        st.forgetting_risk = bkt.forgetting_risk
        st.studied = True
        st.last_practiced_at = now
        mastery_prob = bkt.next_mastery
        forgetting_risk = bkt.forgetting_risk

    batch = TelemetryBatchInput(
        question_id=q.id,
        total_response_ms=payload.response_time_ms,
        attempt_count=payload.attempt_count,
        backspace_count=payload.backspace_count,
        erase_ratio=payload.erase_ratio,
        hint_request_count=1 if payload.hint_used else 0,
    )
    baseline_ms = telemetry_window.median_response_ms(session.id)
    flags = extract_cognitive_flags(
        batch=batch,
        baseline_latency_ms=baseline_ms,
        mastery_prob=mastery_prob,
        forgetting_risk=forgetting_risk,
        is_correct=is_correct,
    )
    decision = diagnose_cause_and_policy(
        experiment_arm=session.experiment_arm,
        flags=flags,
        mastery_prob=mastery_prob,
        forgetting_risk=forgetting_risk,
        attempt_count=payload.attempt_count,
        is_correct=is_correct,
        ai_paused=session.ai_paused,
        last_interruption_at=session.last_interruption_at,
    )

    guidance = None
    if decision.should_interrupt:
        turn = run_socratic_fsm_turn(
            db,
            course_id=session.course_id,
            student_message=f"Help with: {q.prompt}",
            policy_action=decision.policy_action,
            preferred_language=current_user.preferred_language,
            active_answer_key=q.answer_key,
            ai_paused=session.ai_paused,
        )
        session.last_interruption_at = now
        session.fsm_state = turn.fsm_state
        db.add(
            Intervention(
                session_id=session.id,
                question_id=q.id,
                detected_cause=decision.detected_cause,
                policy_action=decision.policy_action,
                explanation_text=decision.explanation_text,
                tutor_message=turn.reply_text,
                rag_chunk_ids=[c["chunk_id"] for c in turn.citations],
            )
        )
        db.add(
            ChatMessage(
                session_id=session.id,
                sender_role="ai_tutor",
                content=turn.reply_text,
                citations=turn.citations,
                fsm_state=turn.fsm_state,
            )
        )
        guidance = {
            "detected_cause": decision.detected_cause,
            "policy_action": decision.policy_action,
            "message": turn.reply_text,
            "citations": turn.citations,
            "leak_rewritten": turn.leak_rewritten,
        }

    db.commit()
    return {
        "question_id": q.id,
        "is_correct": is_correct,
        "mastery_prob": mastery_prob,
        "forgetting_risk": forgetting_risk,
        "detected_cause": decision.detected_cause,
        "policy_action": decision.policy_action,
        "guidance": guidance,
    }


@router.post("/sessions/{session_id}/chat")
def chat_with_tutor(
    session_id: str,
    payload: ChatRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    session = _get_owned_session(db, session_id, current_user)
    active_key = None
    if payload.active_question_id:
        q = db.get(Question, payload.active_question_id)
        if q and q.course_id == session.course_id:
            active_key = q.answer_key

    db.add(
        ChatMessage(
            session_id=session.id,
            sender_role="student",
            content=payload.message,
            fsm_state=session.fsm_state,
        )
    )

    turn = run_socratic_fsm_turn(
        db,
        course_id=session.course_id,
        student_message=payload.message,
        policy_action="SOCRATIC_QUESTION",
        preferred_language=current_user.preferred_language,
        explanation_style=payload.explanation_style,
        active_answer_key=active_key,
        ai_paused=session.ai_paused,
    )
    session.fsm_state = turn.fsm_state
    db.add(
        ChatMessage(
            session_id=session.id,
            sender_role="ai_tutor",
            content=turn.reply_text,
            citations=turn.citations,
            fsm_state=turn.fsm_state,
        )
    )
    db.commit()

    return {
        "session_id": session.id,
        "fsm_state": turn.fsm_state,
        "reply": turn.reply_text,
        "citations": turn.citations,
        "leak_rewritten": turn.leak_rewritten,
    }


@router.get("/sessions/{session_id}/state")
def get_session_state(
    session_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    session = _get_owned_session(db, session_id, current_user)
    states = _ensure_concept_states(db, session.student_id, session.course_id)
    messages = db.scalars(
        select(ChatMessage).where(ChatMessage.session_id == session.id).order_by(ChatMessage.created_at.asc())
    ).all()
    flags = db.scalars(
        select(AttentionFlag).where(AttentionFlag.session_id == session.id).order_by(AttentionFlag.created_at.desc()).limit(10)
    ).all()
    interventions = db.scalars(
        select(Intervention).where(Intervention.session_id == session.id).order_by(Intervention.created_at.desc()).limit(10)
    ).all()

    return {
        "session_id": session.id,
        "course_id": session.course_id,
        "experiment_arm": session.experiment_arm,
        "fsm_state": session.fsm_state,
        "route_decision": session.route_decision,
        "ai_paused": session.ai_paused,
        "current_difficulty": session.current_difficulty,
        "concept_states": [
            {
                "concept_id": s.concept_id,
                "mastery_prob": s.mastery_prob,
                "stability_hours": s.stability_hours,
                "forgetting_risk": s.forgetting_risk,
            }
            for s in states
        ],
        "recent_flags": [
            {"flag_type": f.flag_type, "severity": f.severity_score, "explanation": f.explanation}
            for f in flags
        ],
        "recent_interventions": [
            {"cause": i.detected_cause, "action": i.policy_action, "message": i.tutor_message}
            for i in interventions
        ],
        "messages": [
            {"sender_role": m.sender_role, "content": m.content, "citations": m.citations}
            for m in messages
        ],
    }
