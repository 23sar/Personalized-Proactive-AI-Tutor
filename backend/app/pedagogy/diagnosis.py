"""WHY? Root-Cause Diagnosis and Cooldown-Aware Pedagogical Policy Engine."""

from dataclasses import dataclass
from datetime import datetime, timezone

from app.telemetry.engine import CognitiveFlagEvent


@dataclass
class PolicyDecision:
    detected_cause: str
    policy_action: str
    should_interrupt: bool
    explanation_text: str


def _cooldown_active(last_interruption_at: datetime | None, cooldown_seconds: int, now: datetime | None = None) -> bool:
    if last_interruption_at is None:
        return False
    ref_now = now or datetime.now(timezone.utc)
    if last_interruption_at.tzinfo is None:
        last_interruption_at = last_interruption_at.replace(tzinfo=timezone.utc)
    return (ref_now - last_interruption_at).total_seconds() < cooldown_seconds


def diagnose_cause_and_policy(
    *,
    experiment_arm: str,
    flags: list[CognitiveFlagEvent],
    mastery_prob: float,
    forgetting_risk: float,
    attempt_count: int,
    is_correct: bool | None,
    ai_paused: bool,
    last_interruption_at: datetime | None,
    cooldown_seconds: int = 45,
    now: datetime | None = None,
) -> PolicyDecision:
    """Map behavioral/cognitive evidence into root cause and bounded intervention action."""
    if ai_paused:
        return PolicyDecision(
            detected_cause="TEACHER_OVERRIDE",
            policy_action="DO_NOTHING",
            should_interrupt=False,
            explanation_text="AI paused by teacher override.",
        )

    if experiment_arm == "reactive":
        return PolicyDecision(
            detected_cause="REACTIVE_BASELINE",
            policy_action="DO_NOTHING",
            should_interrupt=False,
            explanation_text="Reactive baseline arm waits for explicit student queries.",
        )

    flag_types = {f.flag_type for f in flags}
    in_cooldown = _cooldown_active(last_interruption_at, cooldown_seconds, now=now)

    # Persistent failure escalates even during cooldown so teachers see critical struggles immediately.
    if attempt_count >= 3 and is_correct is False:
        return PolicyDecision(
            detected_cause="PERSISTENT_FAILURE",
            policy_action="ESCALATE_TO_TEACHER",
            should_interrupt=experiment_arm == "proactive",
            explanation_text="Student reached 3+ unsuccessful attempts; escalating alert and scaffolding.",
        )

    if is_correct is True and "CONCENTRATION_LOSS" not in flag_types:
        return PolicyDecision(
            detected_cause="ON_TRACK",
            policy_action="DO_NOTHING",
            should_interrupt=False,
            explanation_text="Student answered correctly and remains focused.",
        )

    if experiment_arm != "proactive":
        return PolicyDecision(
            detected_cause="PERSONALIZED_PASSIVE",
            policy_action="DO_NOTHING",
            should_interrupt=False,
            explanation_text="Personalized reactive arm updates student model without unsolicited interruption.",
        )

    if "CONCENTRATION_LOSS" in flag_types:
        return PolicyDecision(
            detected_cause="CONCENTRATION_LOSS",
            policy_action="PROACTIVE_VOICE_CHECKIN",
            should_interrupt=not in_cooldown,
            explanation_text="Sustained distraction detected by client camera; offering brief voice check-in.",
        )

    if "CARELESS_SLIP" in flag_types:
        return PolicyDecision(
            detected_cause="CARELESS_SLIP",
            policy_action="GENTLE_NUDGE",
            should_interrupt=not in_cooldown,
            explanation_text="Fast error despite high mastery suggests a careless slip or misread.",
        )

    if "FORGETTING_RISK" in flag_types or (is_correct is False and mastery_prob >= 0.65 and forgetting_risk >= 0.40):
        return PolicyDecision(
            detected_cause="FORGOTTEN_CONCEPT",
            policy_action="SMART_RECAP",
            should_interrupt=not in_cooldown,
            explanation_text="Prior mastery decayed over time; triggering concise Smart Recap.",
        )

    if "HIGH_COGNITIVE_LOAD" in flag_types or "HESITATION_SPIKE" in flag_types:
        return PolicyDecision(
            detected_cause="HIGH_COGNITIVE_LOAD",
            policy_action="STEP_DOWN_DIFFICULTY",
            should_interrupt=not in_cooldown,
            explanation_text="Elevated editing friction/hesitation suggests task difficulty is currently too high.",
        )

    if is_correct is False or mastery_prob < 0.45:
        return PolicyDecision(
            detected_cause="CONCEPT_GAP",
            policy_action="SOCRATIC_QUESTION",
            should_interrupt=not in_cooldown,
            explanation_text="Low mastery or error indicates a conceptual gap; delivering Socratic guidance.",
        )

    return PolicyDecision(
        detected_cause="ON_TRACK",
        policy_action="DO_NOTHING",
        should_interrupt=False,
        explanation_text="No intervention required at this step.",
    )
