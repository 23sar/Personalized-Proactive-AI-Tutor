"""Hybrid Bayesian Knowledge Tracing (BKT) + Exponential Temporal Forgetting Model."""

from dataclasses import dataclass
from datetime import datetime, timezone
import math

FORMAT_GUESS_PROBS: dict[str, float] = {
    "yes_no": 0.50,
    "mcq": 0.25,
    "one_word": 0.05,
    "short": 0.05,
}


@dataclass
class BKTUpdateResult:
    prior_mastery: float
    effective_retention_before: float
    posterior_mastery: float
    next_mastery: float
    stability_hours: float
    forgetting_risk: float


def compute_retention(mastery_prob: float, last_practiced_at: datetime | None, stability_hours: float, now: datetime | None = None) -> float:
    """Compute decayed retention R_c(dt) = P(L_t) * exp(-dt / S_c)."""
    if last_practiced_at is None:
        return mastery_prob
    ref_now = now or datetime.now(timezone.utc)
    if last_practiced_at.tzinfo is None:
        last_practiced_at = last_practiced_at.replace(tzinfo=timezone.utc)
    elapsed_hours = max(0.0, (ref_now - last_practiced_at).total_seconds() / 3600.0)
    decay = math.exp(-elapsed_hours / max(1.0, stability_hours))
    return max(0.0, min(1.0, mastery_prob * decay))


def update_bkt_and_forgetting(
    *,
    prior_mastery: float,
    stability_hours: float,
    last_practiced_at: datetime | None,
    is_correct: bool,
    question_format: str,
    attempt_count: int = 1,
    hint_used: bool = False,
    p_t: float = 0.15,
    p_s: float = 0.10,
    now: datetime | None = None,
) -> BKTUpdateResult:
    """Apply time-decay followed by format-aware BKT Bayesian update and stability adjustment."""
    p_g = FORMAT_GUESS_PROBS.get(question_format, 0.20)
    decayed_prior = compute_retention(prior_mastery, last_practiced_at, stability_hours, now=now)
    # Clamp slightly away from 0/1 so Bayes updates stay responsive.
    p_l = max(0.02, min(0.98, decayed_prior))

    if is_correct:
        denom = p_l * (1.0 - p_s) + (1.0 - p_l) * p_g
        posterior = (p_l * (1.0 - p_s)) / max(1e-6, denom)
    else:
        denom = p_l * p_s + (1.0 - p_l) * (1.0 - p_g)
        posterior = (p_l * p_s) / max(1e-6, denom)

    # Extra attempts or hints soften the learning transition gain.
    effective_p_t = p_t * (0.5 if (hint_used or attempt_count > 1) else 1.0)
    next_mastery = posterior + (1.0 - posterior) * effective_p_t
    next_mastery = round(max(0.01, min(0.99, next_mastery)), 4)

    if is_correct and not hint_used and attempt_count == 1:
        next_stability = min(720.0, stability_hours * 1.45)
    elif is_correct:
        next_stability = min(720.0, stability_hours * 1.10)
    else:
        next_stability = max(12.0, stability_hours * 0.65)

    forgetting_risk = round(max(0.0, min(1.0, 1.0 - next_mastery)), 4)
    return BKTUpdateResult(
        prior_mastery=round(prior_mastery, 4),
        effective_retention_before=round(decayed_prior, 4),
        posterior_mastery=round(posterior, 4),
        next_mastery=next_mastery,
        stability_hours=round(next_stability, 2),
        forgetting_risk=forgetting_risk,
    )
