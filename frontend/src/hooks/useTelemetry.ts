import { useEffect, useRef } from "react";
import { ConcentrationState } from "./useCameraFocus";

interface UseTelemetryOptions {
  sessionId: string | null;
  token: string | null;
  enabled: boolean;
  concentrationState: ConcentrationState;
  distractionStreakMs: number;
  onProactiveIntervention?: (intervention: {
    detected_cause: string;
    policy_action: string;
    explanation: string;
    message: string;
  }) => void;
}

export function useTelemetry({
  sessionId,
  token,
  enabled,
  concentrationState,
  distractionStreakMs,
  onProactiveIntervention,
}: UseTelemetryOptions) {
  const statsRef = useRef({
    firstKeyAt: 0,
    startedAt: Date.now(),
    lastActiveAt: Date.now(),
    totalTyped: 0,
    backspaces: 0,
    tabBlurs: 0,
  });
  const camRef = useRef({ concentrationState, distractionStreakMs });
  camRef.current = { concentrationState, distractionStreakMs };

  useEffect(() => {
    if (!enabled || !sessionId || !token) return;
    statsRef.current.startedAt = Date.now();
    statsRef.current.lastActiveAt = Date.now();

    const onKeyDown = (e: KeyboardEvent) => {
      const now = Date.now();
      if (statsRef.current.firstKeyAt === 0) {
        statsRef.current.firstKeyAt = now;
      }
      statsRef.current.lastActiveAt = now;
      if (e.key === "Backspace" || e.key === "Delete") {
        statsRef.current.backspaces += 1;
      } else if (e.key.length === 1) {
        statsRef.current.totalTyped += 1;
      }
    };

    const onPointerOrScroll = () => {
      statsRef.current.lastActiveAt = Date.now();
    };

    const onBlur = () => {
      statsRef.current.tabBlurs += 1;
    };

    window.addEventListener("keydown", onKeyDown);
    window.addEventListener("pointermove", onPointerOrScroll);
    window.addEventListener("blur", onBlur);

    const timer = window.setInterval(async () => {
      const now = Date.now();
      const s = statsRef.current;
      const idleMs = now - s.lastActiveAt;
      const eraseRatio =
        s.totalTyped + s.backspaces > 0
          ? Math.min(1, s.backspaces / (s.totalTyped + s.backspaces))
          : 0;

      try {
        const res = await fetch(`/api/sessions/${sessionId}/telemetry/batch`, {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            Authorization: `Bearer ${token}`,
          },
          body: JSON.stringify({
            time_to_first_key_ms: s.firstKeyAt > 0 ? s.firstKeyAt - s.startedAt : 0,
            total_response_ms: now - s.startedAt,
            idle_streak_ms: idleMs,
            backspace_count: s.backspaces,
            erase_ratio: Number(eraseRatio.toFixed(3)),
            tab_blur_count: s.tabBlurs,
            concentration_state: camRef.current.concentrationState,
            distraction_streak_ms: camRef.current.distractionStreakMs,
          }),
        });
        if (res.ok) {
          const data = await res.json();
          if (data.proactive_intervention && onProactiveIntervention) {
            onProactiveIntervention(data.proactive_intervention);
          }
        }
      } catch {
        // Ignore transient network errors during background telemetry batches
      }
    }, 4000);

    return () => {
      window.clearInterval(timer);
      window.removeEventListener("keydown", onKeyDown);
      window.removeEventListener("pointermove", onPointerOrScroll);
      window.removeEventListener("blur", onBlur);
    };
  }, [enabled, sessionId, token, onProactiveIntervention]);
}
