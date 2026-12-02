"""Three-arm comparative evaluation metrics API (Reactive vs. Personalized Reactive vs. Proactive)."""

from collections import defaultdict

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.security import require_roles
from app.db.models import (
    AttentionFlag,
    Concept,
    Course,
    Intervention,
    StudentConceptState,
    TelemetrySummary,
    TutorSession,
    User,
)
from app.db.session import get_db

router = APIRouter(prefix="/api/evaluation", tags=["evaluation"])


@router.get("/courses/{course_id}/summary")
def get_course_evaluation_summary(
    course_id: str,
    _: User = Depends(require_roles("teacher", "admin")),
    db: Session = Depends(get_db),
) -> dict:
    """Aggregate comparative metrics across experiment arms for MP/2 empirical evaluation."""
    course = db.get(Course, course_id)
    if course is None:
        raise HTTPException(status_code=404, detail="Course not found")

    sessions = db.scalars(select(TutorSession).where(TutorSession.course_id == course_id)).all()
    concepts = db.scalars(select(Concept).where(Concept.course_id == course_id)).all()
    concept_ids = [c.id for c in concepts]

    arm_buckets: dict[str, dict] = {
        arm: {
            "experiment_arm": arm,
            "session_count": 0,
            "continue_count": 0,
            "revise_count": 0,
            "avg_mastery": 0.0,
            "avg_forgetting_risk": 0.0,
            "intervention_count": 0,
            "attention_flag_count": 0,
            "avg_response_ms": 0,
            "cause_breakdown": defaultdict(int),
        }
        for arm in ("reactive", "personalized_reactive", "proactive")
    }

    mastery_acc: dict[str, list[float]] = defaultdict(list)
    forget_acc: dict[str, list[float]] = defaultdict(list)
    latency_acc: dict[str, list[int]] = defaultdict(list)

    for s in sessions:
        arm = s.experiment_arm if s.experiment_arm in arm_buckets else "proactive"
        b = arm_buckets[arm]
        b["session_count"] += 1
        if s.route_decision == "continue":
            b["continue_count"] += 1
        elif s.route_decision == "revise":
            b["revise_count"] += 1

        if concept_ids:
            states = db.scalars(
                select(StudentConceptState).where(
                    StudentConceptState.student_id == s.student_id,
                    StudentConceptState.concept_id.in_(concept_ids),
                )
            ).all()
            for st in states:
                mastery_acc[arm].append(st.mastery_prob)
                forget_acc[arm].append(st.forgetting_risk)

        interventions = db.scalars(select(Intervention).where(Intervention.session_id == s.id)).all()
        b["intervention_count"] += len(interventions)
        for iv in interventions:
            b["cause_breakdown"][iv.detected_cause] += 1

        flags = db.scalars(select(AttentionFlag).where(AttentionFlag.session_id == s.id)).all()
        b["attention_flag_count"] += len(flags)

        tel_rows = db.scalars(select(TelemetrySummary).where(TelemetrySummary.session_id == s.id)).all()
        for t in tel_rows:
            if t.total_response_ms > 0:
                latency_acc[arm].append(t.total_response_ms)

    arms_summary = []
    for arm, b in arm_buckets.items():
        m_list = mastery_acc[arm]
        f_list = forget_acc[arm]
        l_list = latency_acc[arm]
        arms_summary.append(
            {
                "experiment_arm": arm,
                "session_count": b["session_count"],
                "continue_count": b["continue_count"],
                "revise_count": b["revise_count"],
                "avg_mastery": round(sum(m_list) / len(m_list), 3) if m_list else 0.0,
                "avg_forgetting_risk": round(sum(f_list) / len(f_list), 3) if f_list else 0.0,
                "intervention_count": b["intervention_count"],
                "attention_flag_count": b["attention_flag_count"],
                "avg_response_ms": int(sum(l_list) / len(l_list)) if l_list else 0,
                "cause_breakdown": dict(b["cause_breakdown"]),
            }
        )

    return {"course_id": course_id, "course_title": course.title, "arms": arms_summary}
