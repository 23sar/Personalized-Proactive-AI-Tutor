import { FormEvent, useEffect, useState } from "react";
import { AlertTriangle, Pause, Play, RefreshCw, Send } from "lucide-react";

interface LiveStudentRow {
  session_id: string;
  student_name: string;
  student_email: string;
  fsm_state: string;
  route_decision: string;
  ai_paused: boolean;
  current_difficulty: number;
  average_mastery: number;
  max_forgetting_risk: number;
  status_band: "green" | "amber" | "red";
  latest_flag: {
    flag_type: string;
    severity_score: number;
    concentration_state: string;
    explanation: string;
  } | null;
}

interface ExplainPayload {
  session_id: string;
  student_name: string;
  ai_paused: boolean;
  current_difficulty: number;
  concept_mastery: Array<{ concept_name: string; mastery_prob: number; forgetting_risk: number }>;
  attention_flags: Array<{ flag_type: string; severity_score: number; explanation: string }>;
  interventions: Array<{ detected_cause: string; policy_action: string; explanation_text: string; tutor_message: string }>;
  transcript: Array<{ sender_role: string; content: string }>;
}

interface ArmMetric {
  experiment_arm: string;
  session_count: number;
  continue_count: number;
  revise_count: number;
  avg_mastery: number;
  avg_forgetting_risk: number;
  intervention_count: number;
  attention_flag_count: number;
  avg_response_ms: number;
}

interface TeacherLiveConsoleProps {
  courseId: string;
  token: string;
}

export function TeacherLiveConsole({ courseId, token }: TeacherLiveConsoleProps) {
  const [students, setStudents] = useState<LiveStudentRow[]>([]);
  const [arms, setArms] = useState<ArmMetric[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [explain, setExplain] = useState<ExplainPayload | null>(null);
  const [directMsg, setDirectMsg] = useState("");
  const [error, setError] = useState<string | null>(null);

  const fetchLive = async () => {
    try {
      const res = await fetch(`/api/teacher/courses/${courseId}/live`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (!res.ok) throw new Error("Failed to fetch live classroom");
      const data = await res.json();
      setStudents(data.students || []);
      const evRes = await fetch(`/api/evaluation/courses/${courseId}/summary`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (evRes.ok) {
        const evData = await evRes.json();
        setArms(evData.arms || []);
      }
    } catch (e) {
      setError((e as Error).message);
    }
  };

  const fetchExplain = async (sessionId: string) => {
    try {
      const res = await fetch(`/api/teacher/sessions/${sessionId}/explain`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (!res.ok) throw new Error("Failed to inspect session");
      setExplain(await res.json());
    } catch (e) {
      setError((e as Error).message);
    }
  };

  useEffect(() => {
    fetchLive();
    const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
    const ws = new WebSocket(`${proto}//${window.location.host}/ws/teacher/courses/${courseId}`);
    ws.onmessage = () => {
      fetchLive();
      if (selectedId) fetchExplain(selectedId);
    };
    const poll = window.setInterval(fetchLive, 6000);
    return () => {
      ws.close();
      window.clearInterval(poll);
    };
  }, [courseId, token, selectedId]);

  const sendOverride = async (action_type: string, extra?: Record<string, unknown>) => {
    if (!selectedId) return;
    setError(null);
    const res = await fetch(`/api/teacher/sessions/${selectedId}/override`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${token}`,
      },
      body: JSON.stringify({ action_type, ...extra }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: "Override failed" }));
      setError(err.detail);
      return;
    }
    await fetchLive();
    await fetchExplain(selectedId);
  };

  const handleSendDirect = async (e: FormEvent) => {
    e.preventDefault();
    if (!directMsg.trim()) return;
    await sendOverride("direct_message", { message: directMsg.trim() });
    setDirectMsg("");
  };

  const bandColor = (band: string) =>
    band === "red" ? "#dc2626" : band === "amber" ? "#d97706" : "#0f766e";

  return (
    <div style={{ display: "grid", gap: 16 }}>
      <div className="card" style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
        <div>
          <h2 style={{ margin: 0 }}>Teacher Live Classroom Console</h2>
          <p style={{ margin: "4px 0 0", color: "var(--text-muted)", fontSize: "0.9rem" }}>
            Displays attention flags &amp; mastery scores only (privacy-preserved, zero raw video).
          </p>
        </div>
        <button type="button" className="btn" onClick={fetchLive}>
          <RefreshCw size={15} /> Refresh
        </button>
      </div>

      {error && <div className="badge" style={{ color: "var(--accent-orange)" }}>{error}</div>}

      <div style={{ display: "grid", gap: 16, gridTemplateColumns: "minmax(0, 1fr) minmax(0, 1.2fr)" }}>
        <section className="card" style={{ display: "flex", flexDirection: "column", gap: 10 }}>
          <h3 style={{ margin: 0 }}>Active Students ({students.length})</h3>
          {students.length === 0 && (
            <p style={{ color: "var(--text-muted)" }}>No student sessions started in this course yet.</p>
          )}
          {students.map((st) => (
            <button
              key={st.session_id}
              type="button"
              onClick={() => {
                setSelectedId(st.session_id);
                fetchExplain(st.session_id);
              }}
              style={{
                textAlign: "left",
                padding: 12,
                borderRadius: 10,
                border: `2px solid ${selectedId === st.session_id ? "var(--brand)" : "var(--border-color)"}`,
                background: "var(--bg-page)",
                color: "var(--text-primary)",
                cursor: "pointer",
              }}
            >
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <strong>{st.student_name}</strong>
                <span className="badge" style={{ color: bandColor(st.status_band) }}>
                  {st.status_band.toUpperCase()} {st.ai_paused ? "• AI PAUSED" : ""}
                </span>
              </div>
              <div style={{ fontSize: "0.82rem", color: "var(--text-muted)", marginTop: 4 }}>
                Mastery: {(st.average_mastery * 100).toFixed(0)}% • Forgetting Risk: {(st.max_forgetting_risk * 100).toFixed(0)}% • Route: {st.route_decision}
              </div>
              {st.latest_flag && (
                <div style={{ marginTop: 6, fontSize: "0.82rem", color: "var(--accent-orange)" }}>
                  <AlertTriangle size={12} style={{ marginRight: 4 }} />
                  {st.latest_flag.flag_type}: {st.latest_flag.explanation}
                </div>
              )}
            </button>
          ))}
        </section>

        <section className="card" style={{ display: "flex", flexDirection: "column", gap: 12 }}>
          {!explain ? (
            <p style={{ color: "var(--text-muted)", margin: 0 }}>
              Select a student session on the left to inspect &ldquo;Why flagged?&rdquo; evidence and apply live overrides.
            </p>
          ) : (
            <>
              <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
                <h3 style={{ margin: 0 }}>{explain.student_name} — Why Flagged &amp; Overrides</h3>
                <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                  <button
                    type="button"
                    className="btn"
                    onClick={() => sendOverride(explain.ai_paused ? "resume_ai" : "pause_ai")}
                  >
                    {explain.ai_paused ? <Play size={14} /> : <Pause size={14} />}
                    <span>{explain.ai_paused ? "Resume AI" : "Pause AI"}</span>
                  </button>
                  <button type="button" className="btn" onClick={() => sendOverride("force_revision")}>
                    Force Revision
                  </button>
                  <button
                    type="button"
                    className="btn"
                    onClick={() =>
                      sendOverride("adjust_difficulty", {
                        difficulty: Math.max(1, explain.current_difficulty - 1),
                      })
                    }
                  >
                    Step Down Difficulty
                  </button>
                </div>
              </div>

              <div>
                <strong>Attention &amp; Telemetry Flags:</strong>
                {explain.attention_flags.length === 0 ? (
                  <p style={{ color: "var(--text-muted)", fontSize: "0.88rem" }}>No flags raised yet.</p>
                ) : (
                  <ul style={{ margin: "6px 0", fontSize: "0.88rem" }}>
                    {explain.attention_flags.slice(0, 5).map((f, i) => (
                      <li key={i}>
                        <strong>{f.flag_type}</strong> ({(f.severity_score * 100).toFixed(0)}%): {f.explanation}
                      </li>
                    ))}
                  </ul>
                )}
              </div>

              <div>
                <strong>AI Interventions:</strong>
                {explain.interventions.length === 0 ? (
                  <p style={{ color: "var(--text-muted)", fontSize: "0.88rem" }}>No interventions triggered yet.</p>
                ) : (
                  <ul style={{ margin: "6px 0", fontSize: "0.88rem" }}>
                    {explain.interventions.slice(0, 4).map((iv, i) => (
                      <li key={i}>
                        <strong>{iv.detected_cause}</strong> → {iv.policy_action}: {iv.explanation_text}
                      </li>
                    ))}
                  </ul>
                )}
              </div>

              <form onSubmit={handleSendDirect} style={{ display: "flex", gap: 8 }}>
                <input
                  className="input"
                  placeholder="Send direct teacher guidance into student chat..."
                  value={directMsg}
                  onChange={(e) => setDirectMsg(e.target.value)}
                />
                <button type="submit" className="btn btn-primary">
                  <Send size={14} /> Send
                </button>
              </form>
            </>
          )}
        </section>
      </div>

      <section className="card">
        <h3 style={{ marginTop: 0 }}>3-Arm Comparative Evaluation Summary</h3>
        <div style={{ overflowX: "auto" }}>
          <table style={{ width: "100%", borderCollapse: "collapse", fontSize: "0.88rem" }}>
            <thead>
              <tr style={{ textAlign: "left", borderBottom: "1px solid var(--border-color)" }}>
                <th style={{ padding: "8px 6px" }}>Experiment Arm</th>
                <th style={{ padding: "8px 6px" }}>Sessions</th>
                <th style={{ padding: "8px 6px" }}>Continue / Revise</th>
                <th style={{ padding: "8px 6px" }}>Avg Mastery</th>
                <th style={{ padding: "8px 6px" }}>Avg Forgetting</th>
                <th style={{ padding: "8px 6px" }}>Interventions</th>
                <th style={{ padding: "8px 6px" }}>Attention Flags</th>
              </tr>
            </thead>
            <tbody>
              {arms.map((a) => (
                <tr key={a.experiment_arm} style={{ borderBottom: "1px solid var(--border-color)" }}>
                  <td style={{ padding: "8px 6px", fontWeight: 600 }}>{a.experiment_arm}</td>
                  <td style={{ padding: "8px 6px" }}>{a.session_count}</td>
                  <td style={{ padding: "8px 6px" }}>{a.continue_count} / {a.revise_count}</td>
                  <td style={{ padding: "8px 6px" }}>{(a.avg_mastery * 100).toFixed(0)}%</td>
                  <td style={{ padding: "8px 6px" }}>{(a.avg_forgetting_risk * 100).toFixed(0)}%</td>
                  <td style={{ padding: "8px 6px" }}>{a.intervention_count}</td>
                  <td style={{ padding: "8px 6px" }}>{a.attention_flag_count}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
