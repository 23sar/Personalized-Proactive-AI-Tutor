"""Explicit FSM Pedagogical Orchestrator with programmatic Answer-Leak Guardrail."""

from dataclasses import dataclass
import re

from sqlalchemy.orm import Session

from app.kb.search import hybrid_search
from app.llm.bridge import get_llm_bridge


FSM_STATES = (
    "REVISION_GATE",
    "MICRO_LESSON_STUDY",
    "PRACTICE_OBSERVING",
    "DIAGNOSING",
    "POLICY_SELECTED",
    "RAG_RETRIEVING",
    "GENERATING_SOCRATIC",
    "LEAK_GUARDRAIL_CHECK",
    "DELIVERED",
    "TEACHER_OVERRIDE_PAUSED",
)


@dataclass
class OrchestratedTurn:
    fsm_state: str
    reply_text: str
    citations: list[dict]
    leak_rewritten: bool


def passes_answer_leak_guard(reply_text: str, answer_key: str | None) -> bool:
    """Return False if `reply_text` leaks the active question's answer key directly."""
    if not answer_key:
        return True
    key = answer_key.strip().lower()
    if len(key) < 3 and not key.isdigit():
        return True

    norm_reply = re.sub(r"\s+", " ", reply_text.lower())
    pattern = r"(?<![a-z0-9])" + re.escape(key) + r"(?![a-z0-9])"
    if re.search(pattern, norm_reply):
        return False
    return True


def run_socratic_fsm_turn(
    db: Session,
    *,
    course_id: str,
    student_message: str,
    policy_action: str,
    preferred_language: str = "en",
    explanation_style: str = "standard",
    active_answer_key: str | None = None,
    ai_paused: bool = False,
) -> OrchestratedTurn:
    """Execute FSM: RAG_RETRIEVING -> GENERATING_SOCRATIC -> LEAK_GUARDRAIL_CHECK -> DELIVERED."""
    if ai_paused:
        return OrchestratedTurn(
            fsm_state="TEACHER_OVERRIDE_PAUSED",
            reply_text="AI tutoring is currently paused while your teacher steps in directly.",
            citations=[],
            leak_rewritten=False,
        )

    rag_hits = hybrid_search(db, course_id=course_id, query=student_message, top_k=4)
    citations = [
        {
            "chunk_id": h["chunk_id"],
            "source_type": h["source_type"],
            "source_title": h["source_title"],
            "document_id": h["document_id"],
            "page_number": h["page_number"],
            "source_url": h["source_url"],
        }
        for h in rag_hits
    ]

    bridge = get_llm_bridge()
    draft = bridge.generate_socratic_reply(
        student_message=student_message,
        policy_action=policy_action,
        rag_hits=rag_hits,
        preferred_language=preferred_language,
        explanation_style=explanation_style,
        avoid_answer=active_answer_key,
    )

    leak_rewritten = False
    if not passes_answer_leak_guard(draft, active_answer_key):
        leak_rewritten = True
        cite_label = citations[0]["source_title"] if citations else "your course notes"
        draft = (
            f"I can't give away the final answer directly, but let's work toward it using {cite_label}. "
            "Which core concept or condition from the lesson applies to the very first step here?"
        )

    return OrchestratedTurn(
        fsm_state="DELIVERED",
        reply_text=draft,
        citations=citations,
        leak_rewritten=leak_rewritten,
    )
