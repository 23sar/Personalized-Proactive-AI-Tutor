"""3-5s micro-batch telemetry sliding window and Cognitive Flag extractor."""

from collections import defaultdict, deque
from dataclasses import dataclass
from statistics import median


@dataclass
class TelemetryBatchInput:
    question_id: str | None = None
    time_to_first_key_ms: int = 0
    total_response_ms: int = 0
    idle_streak_ms: int = 0
    backspace_count: int = 0
    erase_ratio: float = 0.0
    attempt_count: int = 0
    hint_request_count: int = 0
    tab_blur_count: int = 0
    concentration_state: str = "FOCUSED"  # FOCUSED | DRIFTING | DISTRACTED | ABSENT
    distraction_streak_ms: int = 0


@dataclass
class CognitiveFlagEvent:
    flag_type: str
    severity_score: float
    concentration_state: str
    explanation: str


class SlidingTelemetryWindow:
    """In-memory per-session sliding window (swappable to Redis at classroom scale)."""

    def __init__(self, maxlen: int = 30) -> None:
        self._windows: dict[str, deque[TelemetryBatchInput]] = defaultdict(lambda: deque(maxlen=maxlen))

    def push(self, session_id: str, batch: TelemetryBatchInput) -> list[TelemetryBatchInput]:
        win = self._windows[session_id]
        win.append(batch)
        return list(win)

    def median_response_ms(self, session_id: str, fallback_ms: int = 15_000) -> int:
        win = self._windows.get(session_id)
        if not win:
            return fallback_ms
        samples = [b.total_response_ms for b in win if b.total_response_ms > 0]
        return int(median(samples)) if samples else fallback_ms

    def clear(self, session_id: str) -> None:
        self._windows.pop(session_id, None)


telemetry_window = SlidingTelemetryWindow()


def extract_cognitive_flags(
    *,
    batch: TelemetryBatchInput,
    baseline_latency_ms: int,
    mastery_prob: float,
    forgetting_risk: float,
    is_correct: bool | None = None,
    distraction_threshold_ms: int = 8_000,
) -> list[CognitiveFlagEvent]:
    """Infer explainable cognitive/attention flags without storing raw camera media."""
    flags: list[CognitiveFlagEvent] = []

    if batch.concentration_state in {"DISTRACTED", "ABSENT"} or batch.distraction_streak_ms >= distraction_threshold_ms:
        flags.append(
            CognitiveFlagEvent(
                flag_type="CONCENTRATION_LOSS",
                severity_score=0.85 if batch.concentration_state == "ABSENT" else 0.72,
                concentration_state=batch.concentration_state,
                explanation=(
                    f"Client camera flagged {batch.concentration_state.lower()} "
                    f"for {batch.distraction_streak_ms / 1000:.1f}s."
                ),
            )
        )

    if batch.idle_streak_ms >= max(12_000, int(1.8 * baseline_latency_ms)):
        flags.append(
            CognitiveFlagEvent(
                flag_type="HESITATION_SPIKE",
                severity_score=0.65,
                concentration_state=batch.concentration_state,
                explanation=(
                    f"Idle pause of {batch.idle_streak_ms / 1000:.1f}s exceeds student baseline "
                    f"({baseline_latency_ms / 1000:.1f}s)."
                ),
            )
        )

    if batch.erase_ratio >= 0.45 and batch.total_response_ms > baseline_latency_ms:
        flags.append(
            CognitiveFlagEvent(
                flag_type="HIGH_COGNITIVE_LOAD",
                severity_score=0.75,
                concentration_state=batch.concentration_state,
                explanation=(
                    f"High editing friction (erase ratio {batch.erase_ratio:.0%}, "
                    f"{batch.backspace_count} backspaces)."
                ),
            )
        )

    if batch.attempt_count >= 2 and is_correct is False:
        flags.append(
            CognitiveFlagEvent(
                flag_type="REPEATED_FAILURE",
                severity_score=min(0.95, 0.55 + 0.15 * batch.attempt_count),
                concentration_state=batch.concentration_state,
                explanation=f"{batch.attempt_count} unsuccessful attempts on current item.",
            )
        )

    if batch.hint_request_count >= 2 and batch.attempt_count == 0:
        flags.append(
            CognitiveFlagEvent(
                flag_type="HINT_DEPENDENCE",
                severity_score=0.60,
                concentration_state=batch.concentration_state,
                explanation=f"Requested {batch.hint_request_count} hints before submitting an attempt.",
            )
        )

    if is_correct is False and mastery_prob >= 0.75 and 0 < batch.total_response_ms < int(0.4 * baseline_latency_ms):
        flags.append(
            CognitiveFlagEvent(
                flag_type="CARELESS_SLIP",
                severity_score=0.45,
                concentration_state=batch.concentration_state,
                explanation=(
                    f"Rapid incorrect answer ({batch.total_response_ms / 1000:.1f}s) "
                    f"despite {mastery_prob:.0%} prior mastery."
                ),
            )
        )

    if forgetting_risk >= 0.45 and mastery_prob < 0.65:
        flags.append(
            CognitiveFlagEvent(
                flag_type="FORGETTING_RISK",
                severity_score=round(forgetting_risk, 2),
                concentration_state=batch.concentration_state,
                explanation=f"Elevated forgetting risk ({forgetting_risk:.0%}) on this concept.",
            )
        )

    return flags
