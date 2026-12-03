import { FormEvent, useCallback, useEffect, useState } from "react";
import {
  BookOpen,
  Camera,
  CameraOff,
  Columns2,
  Eye,
  GraduationCap,
  LogOut,
  Maximize2,
  Mic,
  Radio,
  Send,
  Shield,
  Sparkles,
  Upload,
  Volume2,
} from "lucide-react";
import { OriginalPageModal } from "./components/OriginalPageModal";
import { TeacherLiveConsole } from "./components/TeacherLiveConsole";
import { ThemeToggle } from "./components/ThemeToggle";
import { useCameraFocus } from "./hooks/useCameraFocus";
import { useTelemetry } from "./hooks/useTelemetry";
import { useVoiceTutor } from "./hooks/useVoiceTutor";
import { CourseItem, MicroLessonItem, useAppStore } from "./store/useAppStore";

type ActiveTab = "learn" | "teacher" | "teacher_live" | "admin";

interface WarmupQuestion {
  id: string;
  format: "mcq" | "short" | "one_word" | "yes_no";
  difficulty: number;
  prompt: string;
  options: string[];
}

interface ChatItem {
  sender_role: string;
  content: string;
  citations?: Array<{ source_title: string; page_number: number | null; source_url: string | null }>;
}

interface VoiceItem {
  id: string;
  name: string;
  provider: string;
  owner_role: string;
  has_ref_audio: boolean;
}

async function apiFetch<T>(path: string, token: string | null, init?: RequestInit): Promise<T> {
  const headers = new Headers(init?.headers || {});
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (!(init?.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  const resp = await fetch(path, { ...init, headers });
  if (!resp.ok) {
    const err = await resp.json().catch(() => ({ detail: resp.statusText }));
    throw new Error(err.detail || "Request failed");
  }
  return (await resp.json()) as T;
}

export function App() {
  const {
    token,
    user,
    layoutMode,
    activeCourse,
    setAuth,
    logout,
    setLayoutMode,
    setActiveCourse,
  } = useAppStore();

  const [tab, setTab] = useState<ActiveTab>("learn");
  const [authMode, setAuthMode] = useState<"login" | "register">("login");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [registerRole, setRegisterRole] = useState<"student" | "admin">("student");
  const [error, setError] = useState<string | null>(null);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);

  const [courses, setCourses] = useState<CourseItem[]>([]);
  const [lessons, setLessons] = useState<MicroLessonItem[]>([]);
  const [activeLessonIdx, setActiveLessonIdx] = useState(0);
  const [drawerOpen, setDrawerOpen] = useState(false);

  // Session, Experiment Arm, Revision Gate & Practice state
  const [experimentArm, setExperimentArm] = useState<"proactive" | "personalized_reactive" | "reactive">("proactive");
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [aiPaused, setAiPaused] = useState(false);
  const [warmupQuestions, setWarmupQuestions] = useState<WarmupQuestion[]>([]);
  const [warmupAnswers, setWarmupAnswers] = useState<Record<string, string>>({});
  const [gateResult, setGateResult] = useState<{ route_decision: string; recommendation: string; average_mastery: number } | null>(null);
  const [chatMessages, setChatMessages] = useState<ChatItem[]>([]);
  const [chatInput, setChatInput] = useState("");
  const [proactiveNotice, setProactiveNotice] = useState<string | null>(null);
  const [practiceQuestions, setPracticeQuestions] = useState<WarmupQuestion[]>([]);
  const [practiceIdx, setPracticeIdx] = useState(0);
  const [practiceAnswer, setPracticeAnswer] = useState("");
  const [practiceAttempt, setPracticeAttempt] = useState(1);
  const [practiceFeedback, setPracticeFeedback] = useState<string | null>(null);

  // Camera & Voice preferences
  const [cameraEnabled, setCameraEnabled] = useState(false);
  const [autoSpeak, setAutoSpeak] = useState(true);
  const [voices, setVoices] = useState<VoiceItem[]>([]);
  const [selectedVoiceId, setSelectedVoiceId] = useState<string>("");

  // Modal state for "View Original Page"
  const [modalOpen, setModalOpen] = useState(false);
  const [modalTitle, setModalTitle] = useState("");
  const [modalPage, setModalPage] = useState<number | null>(null);
  const [modalUrl, setModalUrl] = useState<string | null>(null);
  const [modalText, setModalText] = useState("");

  // Teacher studio inputs
  const [newCode, setNewCode] = useState("");
  const [newTitle, setNewTitle] = useState("");
  const [newUrl, setNewUrl] = useState("");
  const [pdfFile, setPdfFile] = useState<File | null>(null);
  const [voiceName, setVoiceName] = useState("");
  const [voiceProvider, setVoiceProvider] = useState<"openvoice" | "minimax" | "gemini_tts" | "browser">("openvoice");
  const [voiceSampleFile, setVoiceSampleFile] = useState<File | null>(null);
  const [qFormat, setQFormat] = useState<"mcq" | "short" | "one_word" | "yes_no">("mcq");
  const [qPrompt, setQPrompt] = useState("");
  const [qOptions, setQOptions] = useState("");
  const [qAnswerKey, setQAnswerKey] = useState("");

  // Admin inputs
  const [adminUsers, setAdminUsers] = useState<Array<{ id: string; name: string; email: string; role: string; is_active: boolean }>>([]);
  const [staffName, setStaffName] = useState("");
  const [staffEmail, setStaffEmail] = useState("");
  const [staffPass, setStaffPass] = useState("");
  const [staffRole, setStaffRole] = useState<"teacher" | "student" | "admin">("teacher");

  const { concentrationState, distractionStreakMs, cameraActive, cameraError, videoRef } =
    useCameraFocus(cameraEnabled);
  const { listening, speaking, speakText, startListening } = useVoiceTutor(
    token,
    activeCourse?.id || null
  );

  const handleProactive = useCallback(
    (intervention: { explanation: string; message: string }) => {
      setProactiveNotice(intervention.explanation);
      setChatMessages((prev) => [...prev, { sender_role: "ai_tutor", content: intervention.message }]);
      if (autoSpeak) {
        speakText(intervention.message, selectedVoiceId || null);
      }
    },
    [autoSpeak, speakText, selectedVoiceId]
  );

  useTelemetry({
    sessionId,
    token,
    enabled: Boolean(sessionId && gateResult),
    concentrationState,
    distractionStreakMs,
    onProactiveIntervention: handleProactive,
  });

  // WebSocket listener for live teacher overrides during an active student session
  useEffect(() => {
    if (!sessionId) return;
    const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
    const ws = new WebSocket(`${proto}//${window.location.host}/ws/sessions/${sessionId}`);
    ws.onmessage = (ev) => {
      try {
        const evt = JSON.parse(ev.data);
        if (evt.action_type === "pause_ai") setAiPaused(true);
        if (evt.action_type === "resume_ai") setAiPaused(false);
        if (evt.action_type === "direct_message" && evt.message) {
          setChatMessages((prev) => [...prev, { sender_role: "teacher", content: evt.message }]);
          if (autoSpeak) speakText(evt.message, selectedVoiceId || null);
        }
        if (evt.action_type === "force_revision") {
          setProactiveNotice("Your teacher switched this session to Targeted Revision.");
        }
      } catch {
        // ignore malformed websocket event
      }
    };
    return () => ws.close();
  }, [sessionId, autoSpeak, speakText, selectedVoiceId]);

  useEffect(() => {
    if (!token) return;
    apiFetch<NonNullable<typeof user>>("/api/auth/me", token)
      .then((me) => {
        setAuth(token, me);
        if (me.preferred_voice_id) setSelectedVoiceId(me.preferred_voice_id);
      })
      .catch(() => logout());
  }, [token]);

  const refreshCourses = async () => {
    if (!token) return;
    const list = await apiFetch<CourseItem[]>("/api/courses", token);
    setCourses(list);
    if (!activeCourse && list.length > 0) {
      setActiveCourse(list[0]);
    }
  };

  const refreshVoices = async () => {
    if (!token) return;
    const vlist = await apiFetch<VoiceItem[]>("/api/voices", token);
    setVoices(vlist);
  };

  useEffect(() => {
    if (user && token) {
      refreshCourses().catch((e) => setError(e.message));
      refreshVoices().catch(() => {});
      if (user.role === "admin") {
        apiFetch<typeof adminUsers>("/api/admin/users", token)
          .then(setAdminUsers)
          .catch(() => {});
      }
    }
  }, [user?.id]);

  useEffect(() => {
    if (!token || !activeCourse) return;
    setSessionId(null);
    setAiPaused(false);
    setWarmupQuestions([]);
    setGateResult(null);
    setChatMessages([]);
    apiFetch<MicroLessonItem[]>(`/api/courses/${activeCourse.id}/micro-lessons`, token)
      .then((items) => {
        setLessons(items);
        setActiveLessonIdx(0);
      })
      .catch((e) => setError(e.message));
    apiFetch<WarmupQuestion[]>(`/api/courses/${activeCourse.id}/questions`, token)
      .then((qs) => {
        setPracticeQuestions(qs);
        setPracticeIdx(0);
        setPracticeAnswer("");
        setPracticeAttempt(1);
        setPracticeFeedback(null);
      })
      .catch(() => {});
  }, [activeCourse?.id, token]);

  const handleAuthSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      const endpoint = authMode === "login" ? "/api/auth/login" : "/api/auth/register";
      const body =
        authMode === "login"
          ? { email, password }
          : { name, email, password, role: registerRole };
      const data = await apiFetch<{ access_token: string; user: NonNullable<typeof user> }>(
        endpoint,
        null,
        { method: "POST", body: JSON.stringify(body) }
      );
      setAuth(data.access_token, data.user);
    } catch (err) {
      setError((err as Error).message);
    }
  };

  const handleStartSession = async () => {
    if (!token || !activeCourse) return;
    setError(null);
    try {
      const s = await apiFetch<{ session_id: string }>("/api/sessions/start", token, {
        method: "POST",
        body: JSON.stringify({ course_id: activeCourse.id, experiment_arm: experimentArm }),
      });
      setSessionId(s.session_id);
      setAiPaused(false);
      const w = await apiFetch<{ questions: WarmupQuestion[] }>(
        `/api/sessions/${s.session_id}/warmup`,
        token
      );
      setWarmupQuestions(w.questions);
      setWarmupAnswers({});
      setGateResult(null);
      if (w.questions.length === 0) {
        setGateResult({
          route_decision: "continue",
          recommendation: "No prior revision items yet—proceeding to Micro-Lessons.",
          average_mastery: 0.5,
        });
      }
    } catch (err) {
      setError((err as Error).message);
    }
  };

  const handleSubmitWarmup = async (e: FormEvent) => {
    e.preventDefault();
    if (!token || !sessionId) return;
    setError(null);
    try {
      const payload = {
        answers: warmupQuestions.map((q) => ({
          question_id: q.id,
          answer: warmupAnswers[q.id] || "",
          response_time_ms: 5000,
          attempt_count: 1,
        })),
      };
      const res = await apiFetch<NonNullable<typeof gateResult>>(
        `/api/sessions/${sessionId}/warmup/submit`,
        token,
        { method: "POST", body: JSON.stringify(payload) }
      );
      setGateResult(res);
      setWarmupQuestions([]);
    } catch (err) {
      setError((err as Error).message);
    }
  };

  const sendTutorMessage = async (rawText: string) => {
    if (!token || !sessionId || !rawText.trim()) return;
    const msg = rawText.trim();
    setChatMessages((prev) => [...prev, { sender_role: "student", content: msg }]);
    try {
      const res = await apiFetch<{ reply: string; citations: ChatItem["citations"] }>(
        `/api/sessions/${sessionId}/chat`,
        token,
        { method: "POST", body: JSON.stringify({ message: msg }) }
      );
      setChatMessages((prev) => [
        ...prev,
        { sender_role: "ai_tutor", content: res.reply, citations: res.citations },
      ]);
      if (autoSpeak) {
        speakText(res.reply, selectedVoiceId || null);
      }
    } catch (err) {
      setError((err as Error).message);
    }
  };

  const handleSendChat = async (e: FormEvent) => {
    e.preventDefault();
    const msg = chatInput;
    setChatInput("");
    await sendTutorMessage(msg);
  };

  const handleVoiceChange = async (voiceId: string) => {
    setSelectedVoiceId(voiceId);
    if (!token) return;
    await apiFetch("/api/auth/preferences", token, {
      method: "PATCH",
      body: JSON.stringify({ preferred_voice_id: voiceId }),
    }).catch(() => {});
  };

  const openOriginalSource = async (lesson: MicroLessonItem) => {
    if (!token || !activeCourse) return;
    setError(null);
    if (lesson.source_type === "pdf" && lesson.document_id && lesson.page_number) {
      const page = await apiFetch<{ filename: string; page_number: number; text: string }>(
        `/api/courses/${activeCourse.id}/documents/${lesson.document_id}/pages/${lesson.page_number}`,
        token
      );
      setModalTitle(page.filename);
      setModalPage(page.page_number);
      setModalUrl(null);
      setModalText(page.text);
      setModalOpen(true);
    } else {
      setModalTitle(lesson.title);
      setModalPage(null);
      setModalUrl(lesson.source_url);
      setModalText(lesson.summary_md);
      setModalOpen(true);
    }
  };

  const handleCreateCourse = async (e: FormEvent) => {
    e.preventDefault();
    if (!token) return;
    setError(null);
    try {
      const created = await apiFetch<CourseItem>("/api/courses", token, {
        method: "POST",
        body: JSON.stringify({ code: newCode, title: newTitle, description: "Course module" }),
      });
      setNewCode("");
      setNewTitle("");
      setStatusMsg(`Created course ${created.code}`);
      await refreshCourses();
      setActiveCourse(created);
    } catch (err) {
      setError((err as Error).message);
    }
  };

  const handleUploadPdf = async (e: FormEvent) => {
    e.preventDefault();
    if (!token || !activeCourse || !pdfFile) return;
    setError(null);
    const fd = new FormData();
    fd.append("file", pdfFile);
    try {
      const res = await apiFetch<{ micro_lessons_created: number; chunks_created: number }>(
        `/api/courses/${activeCourse.id}/documents`,
        token,
        { method: "POST", body: fd }
      );
      setPdfFile(null);
      setStatusMsg(`Indexed ${res.micro_lessons_created} Micro-Lessons & ${res.chunks_created} RAG chunks`);
      const items = await apiFetch<MicroLessonItem[]>(`/api/courses/${activeCourse.id}/micro-lessons`, token);
      setLessons(items);
    } catch (err) {
      setError((err as Error).message);
    }
  };

  const handleAddUrl = async (e: FormEvent) => {
    e.preventDefault();
    if (!token || !activeCourse || !newUrl.trim()) return;
    setError(null);
    try {
      const res = await apiFetch<{ title: string; chunks_created: number }>(
        `/api/courses/${activeCourse.id}/urls`,
        token,
        { method: "POST", body: JSON.stringify({ url: newUrl }) }
      );
      setNewUrl("");
      setStatusMsg(`Indexed URL "${res.title}" (${res.chunks_created} chunks)`);
      const items = await apiFetch<MicroLessonItem[]>(`/api/courses/${activeCourse.id}/micro-lessons`, token);
      setLessons(items);
    } catch (err) {
      setError((err as Error).message);
    }
  };

  const handleCreateVoiceProfile = async (e: FormEvent) => {
    e.preventDefault();
    if (!token || !voiceName.trim()) return;
    setError(null);
    try {
      const vp = await apiFetch<{ id: string }>("/api/voices", token, {
        method: "POST",
        body: JSON.stringify({ name: voiceName, provider: voiceProvider }),
      });
      if (voiceSampleFile) {
        const fd = new FormData();
        fd.append("file", voiceSampleFile);
        await apiFetch(`/api/voice/profiles/${vp.id}/sample`, token, { method: "POST", body: fd });
      }
      if (activeCourse && (user?.role === "teacher" || user?.role === "admin")) {
        await apiFetch(`/api/voice/courses/${activeCourse.id}/default-voice`, token, {
          method: "POST",
          body: JSON.stringify({ voice_profile_id: vp.id }),
        });
      }
      setVoiceName("");
      setVoiceSampleFile(null);
      setStatusMsg("Voice cloning profile created.");
      await refreshVoices();
    } catch (err) {
      setError((err as Error).message);
    }
  };

  const handleSubmitPractice = async (e: FormEvent) => {
    e.preventDefault();
    const activeQ = practiceQuestions[practiceIdx];
    if (!token || !sessionId || !activeQ || !practiceAnswer.trim()) return;
    setError(null);
    try {
      const res = await apiFetch<{
        is_correct: boolean;
        mastery_prob: number;
        detected_cause: string;
        guidance?: { message: string } | null;
      }>(`/api/sessions/${sessionId}/submit`, token, {
        method: "POST",
        body: JSON.stringify({
          question_id: activeQ.id,
          answer: practiceAnswer,
          response_time_ms: 6000,
          attempt_count: practiceAttempt,
        }),
      });
      if (res.is_correct) {
        setPracticeFeedback(`Correct! Updated mastery: ${(res.mastery_prob * 100).toFixed(0)}%.`);
        setPracticeAttempt(1);
      } else {
        setPracticeFeedback(
          `Not quite (Cause: ${res.detected_cause}, Mastery: ${(res.mastery_prob * 100).toFixed(0)}%). Try another attempt or check the tutor.`
        );
        setPracticeAttempt((n) => n + 1);
        if (res.guidance?.message) {
          setChatMessages((prev) => [...prev, { sender_role: "ai_tutor", content: res.guidance!.message }]);
          if (autoSpeak) speakText(res.guidance.message, selectedVoiceId || null);
        }
      }
    } catch (err) {
      setError((err as Error).message);
    }
  };

  const handleCreateQuestion = async (e: FormEvent) => {
    e.preventDefault();
    if (!token || !activeCourse) return;
    setError(null);
    try {
      const opts = qOptions
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean);
      await apiFetch(`/api/courses/${activeCourse.id}/questions`, token, {
        method: "POST",
        body: JSON.stringify({
          format: qFormat,
          difficulty: 2,
          prompt: qPrompt,
          options: opts,
          answer_key: qAnswerKey,
        }),
      });
      setQPrompt("");
      setQOptions("");
      setQAnswerKey("");
      setStatusMsg("Added question to Professor Question Bank.");
      setPracticeQuestions(await apiFetch<WarmupQuestion[]>(`/api/courses/${activeCourse.id}/questions`, token));
    } catch (err) {
      setError((err as Error).message);
    }
  };

  const handleAdminCreateUser = async (e: FormEvent) => {
    e.preventDefault();
    if (!token) return;
    setError(null);
    try {
      await apiFetch("/api/admin/users", token, {
        method: "POST",
        body: JSON.stringify({ name: staffName, email: staffEmail, password: staffPass, role: staffRole }),
      });
      setStaffName("");
      setStaffEmail("");
      setStaffPass("");
      setAdminUsers(await apiFetch<typeof adminUsers>("/api/admin/users", token));
    } catch (err) {
      setError((err as Error).message);
    }
  };

  if (!user) {
    return (
      <div className="app-shell">
        <header className="topbar">
          <div className="brand-title">
            <GraduationCap size={22} />
            <span>Personalized Proactive AI Tutor</span>
          </div>
          <ThemeToggle />
        </header>

        <main style={{ maxWidth: 440, width: "100%", margin: "48px auto", padding: "0 16px" }}>
          <div className="card">
            <h2 style={{ marginTop: 0 }}>{authMode === "login" ? "Sign In" : "Create Account"}</h2>
            {error && <p style={{ color: "var(--accent-orange)", fontWeight: 600 }}>{error}</p>}
            <form onSubmit={handleAuthSubmit} style={{ display: "grid", gap: 12 }}>
              {authMode === "register" && (
                <input
                  className="input"
                  placeholder="Full Name"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  required
                />
              )}
              <input
                className="input"
                type="email"
                placeholder="Email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                required
              />
              <input
                className="input"
                type="password"
                placeholder="Password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
              />
              {authMode === "register" && (
                <select
                  className="select"
                  value={registerRole}
                  onChange={(e) => setRegisterRole(e.target.value as "student" | "admin")}
                >
                  <option value="student">Student</option>
                  <option value="admin">Admin (first-user bootstrap only)</option>
                </select>
              )}
              <button type="submit" className="btn btn-primary" style={{ justifyContent: "center" }}>
                {authMode === "login" ? "Sign In" : "Register"}
              </button>
            </form>
            <button
              type="button"
              className="btn"
              style={{ marginTop: 12, width: "100%", justifyContent: "center" }}
              onClick={() => setAuthMode(authMode === "login" ? "register" : "login")}
            >
              {authMode === "login" ? "Need an account? Register" : "Already registered? Sign In"}
            </button>
          </div>
        </main>
      </div>
    );
  }

  const currentLesson = lessons[activeLessonIdx] || null;
  const canManageContent = user.role === "teacher" || user.role === "admin";

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand-title">
          <GraduationCap size={22} />
          <span>Proactive AI Tutor</span>
          <span className="badge">{user.role.toUpperCase()}</span>
        </div>

        <nav className="nav-tabs" aria-label="Primary sections">
          <button type="button" className={`nav-tab ${tab === "learn" ? "active" : ""}`} onClick={() => setTab("learn")}>
            <BookOpen size={14} style={{ marginRight: 5 }} />
            Study Workspace
          </button>
          {canManageContent && (
            <>
              <button type="button" className={`nav-tab ${tab === "teacher" ? "active" : ""}`} onClick={() => setTab("teacher")}>
                <Upload size={14} style={{ marginRight: 5 }} />
                Teacher Studio
              </button>
              <button type="button" className={`nav-tab ${tab === "teacher_live" ? "active" : ""}`} onClick={() => setTab("teacher_live")}>
                <Radio size={14} style={{ marginRight: 5 }} />
                Live Console
              </button>
            </>
          )}
          {user.role === "admin" && (
            <button type="button" className={`nav-tab ${tab === "admin" ? "active" : ""}`} onClick={() => setTab("admin")}>
              <Shield size={14} style={{ marginRight: 5 }} />
              Admin Panel
            </button>
          )}
        </nav>

        <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 8 }}>
          {tab === "learn" && (
            <button
              type="button"
              className="btn"
              onClick={() => setLayoutMode(layoutMode === "split" ? "full" : "split")}
            >
              {layoutMode === "split" ? <Maximize2 size={15} /> : <Columns2 size={15} />}
              <span>{layoutMode === "split" ? "Full-Screen Mode" : "Split-Screen Mode"}</span>
            </button>
          )}
          <ThemeToggle />
          <button type="button" className="btn" onClick={logout}>
            <LogOut size={15} />
            <span>Sign Out</span>
          </button>
        </div>
      </header>

      {(error || statusMsg || proactiveNotice || cameraError) && (
        <div style={{ padding: "8px 24px", display: "flex", flexWrap: "wrap", gap: 8 }}>
          {error && <div className="badge" style={{ color: "var(--accent-orange)" }}>{error}</div>}
          {cameraError && <div className="badge" style={{ color: "var(--accent-orange)" }}>Camera: {cameraError}</div>}
          {statusMsg && <div className="badge">{statusMsg}</div>}
          {proactiveNotice && (
            <div className="badge" style={{ color: "var(--brand)" }}>
              <Sparkles size={13} /> Proactive Trigger: {proactiveNotice}
            </div>
          )}
        </div>
      )}

      {tab === "learn" && (
        <main className={`workspace-grid ${layoutMode}`}>
          <section style={{ display: "flex", flexDirection: "column", gap: 16 }}>
            <div className="card" style={{ display: "flex", flexWrap: "wrap", gap: 10, alignItems: "center", justifyContent: "space-between" }}>
              <div style={{ flex: "1 1 200px" }}>
                <div style={{ fontSize: "0.78rem", color: "var(--text-muted)" }}>Active Subject</div>
                <select
                  className="select"
                  value={activeCourse?.id || ""}
                  onChange={(e) => setActiveCourse(courses.find((c) => c.id === e.target.value) || null)}
                >
                  {courses.length === 0 && <option value="">No courses available yet</option>}
                  {courses.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.code} — {c.title}
                    </option>
                  ))}
                </select>
              </div>

              <div style={{ display: "flex", flexWrap: "wrap", gap: 8, alignItems: "center" }}>
                <select
                  className="select"
                  style={{ width: "auto" }}
                  value={experimentArm}
                  onChange={(e) => setExperimentArm(e.target.value as typeof experimentArm)}
                  aria-label="Tutor mode"
                >
                  <option value="proactive">Proactive AI</option>
                  <option value="personalized_reactive">Personalized Reactive</option>
                  <option value="reactive">Reactive Baseline</option>
                </select>

                <button
                  type="button"
                  className="btn"
                  onClick={() => setCameraEnabled((v) => !v)}
                  title="Client-side only; no raw video leaves your browser"
                >
                  {cameraEnabled ? <Camera size={15} /> : <CameraOff size={15} />}
                  <span>{cameraActive ? `Focus: ${concentrationState}` : "Camera Off"}</span>
                </button>

                {activeCourse && !sessionId && (
                  <button type="button" className="btn btn-primary" onClick={handleStartSession}>
                    Start Session &amp; Revision Gate
                  </button>
                )}
              </div>
            </div>

            {cameraEnabled && (
              <video ref={videoRef} muted playsInline style={{ display: "none" }} />
            )}

            {warmupQuestions.length > 0 && (
              <form className="card" onSubmit={handleSubmitWarmup} style={{ display: "grid", gap: 14 }}>
                <h2 style={{ margin: 0 }}>Revision Gate Warm-Up</h2>
                <p style={{ margin: 0, color: "var(--text-muted)" }}>
                  Answer these mixed-format questions so the tutor decides whether to continue forward or revise rusty concepts.
                </p>
                {warmupQuestions.map((q, idx) => (
                  <div key={q.id} style={{ padding: 12, borderRadius: 8, background: "var(--bg-muted)" }}>
                    <div style={{ fontWeight: 600, marginBottom: 8 }}>
                      Q{idx + 1} [{q.format.toUpperCase()}]: {q.prompt}
                    </div>
                    {q.options.length > 0 ? (
                      <div style={{ display: "flex", flexWrap: "wrap", gap: 10 }}>
                        {q.options.map((opt) => (
                          <label key={opt} style={{ display: "inline-flex", alignItems: "center", gap: 6, cursor: "pointer" }}>
                            <input
                              type="radio"
                              name={q.id}
                              value={opt}
                              checked={warmupAnswers[q.id] === opt}
                              onChange={(e) => setWarmupAnswers({ ...warmupAnswers, [q.id]: e.target.value })}
                              required
                            />
                            <span>{opt}</span>
                          </label>
                        ))}
                      </div>
                    ) : (
                      <input
                        className="input"
                        placeholder="Type your answer..."
                        value={warmupAnswers[q.id] || ""}
                        onChange={(e) => setWarmupAnswers({ ...warmupAnswers, [q.id]: e.target.value })}
                        required
                      />
                    )}
                  </div>
                ))}
                <button type="submit" className="btn btn-primary">
                  Submit Warm-Up &amp; Evaluate Readiness
                </button>
              </form>
            )}

            {gateResult && (
              <div className="card" style={{ borderLeft: "4px solid var(--brand)" }}>
                <strong>{gateResult.route_decision === "continue" ? "Continue Learning:" : "Targeted Revision:"}</strong>{" "}
                {gateResult.recommendation} (Mastery {(gateResult.average_mastery * 100).toFixed(0)}%)
              </div>
            )}

            {currentLesson ? (
              <article className="card">
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 12 }}>
                  <div>
                    <span className="badge">
                      Micro-Lesson {activeLessonIdx + 1} / {lessons.length}
                    </span>
                    <h2 style={{ margin: "10px 0 6px" }}>{currentLesson.title}</h2>
                  </div>
                  <button type="button" className="btn" onClick={() => openOriginalSource(currentLesson)}>
                    <Eye size={15} />
                    <span>View Original Page</span>
                  </button>
                </div>

                <p>{currentLesson.summary_md}</p>

                {currentLesson.key_points.length > 0 && (
                  <ul>
                    {currentLesson.key_points.map((pt, i) => (
                      <li key={i}>{pt}</li>
                    ))}
                  </ul>
                )}

                <div style={{ marginTop: 14, padding: 12, borderRadius: 8, background: "var(--bg-muted)" }}>
                  <strong>Quick Self-Check:</strong> {currentLesson.micro_check_prompt}
                </div>

                <div style={{ display: "flex", justifyContent: "space-between", marginTop: 16 }}>
                  <button
                    type="button"
                    className="btn"
                    disabled={activeLessonIdx === 0}
                    onClick={() => setActiveLessonIdx((i) => Math.max(0, i - 1))}
                  >
                    Previous Card
                  </button>
                  <button
                    type="button"
                    className="btn btn-primary"
                    disabled={activeLessonIdx >= lessons.length - 1}
                    onClick={() => setActiveLessonIdx((i) => Math.min(lessons.length - 1, i + 1))}
                  >
                    Next Micro-Lesson
                  </button>
                </div>
              </article>
            ) : (
              <div className="card">
                <p style={{ margin: 0, color: "var(--text-muted)" }}>
                  No Micro-Lesson cards yet. A Teacher or Admin can upload a PDF or allowlisted URL in Teacher Studio.
                </p>
              </div>
            )}

            {sessionId && gateResult && practiceQuestions[practiceIdx] && (
              <form className="card" onSubmit={handleSubmitPractice} style={{ display: "grid", gap: 12 }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                  <h3 style={{ margin: 0 }}>
                    Practice Problem ({practiceIdx + 1} / {practiceQuestions.length})
                  </h3>
                  <span className="badge">{practiceQuestions[practiceIdx].format.toUpperCase()}</span>
                </div>
                <p style={{ margin: 0, fontWeight: 600 }}>{practiceQuestions[practiceIdx].prompt}</p>
                {practiceQuestions[practiceIdx].options.length > 0 ? (
                  <div style={{ display: "flex", flexWrap: "wrap", gap: 10 }}>
                    {practiceQuestions[practiceIdx].options.map((opt) => (
                      <label key={opt} style={{ display: "inline-flex", alignItems: "center", gap: 6, cursor: "pointer" }}>
                        <input
                          type="radio"
                          name="practice_q"
                          value={opt}
                          checked={practiceAnswer === opt}
                          onChange={(e) => setPracticeAnswer(e.target.value)}
                          required
                        />
                        <span>{opt}</span>
                      </label>
                    ))}
                  </div>
                ) : (
                  <input
                    className="input"
                    placeholder="Enter your answer..."
                    value={practiceAnswer}
                    onChange={(e) => setPracticeAnswer(e.target.value)}
                    required
                  />
                )}
                {practiceFeedback && (
                  <div style={{ padding: 10, borderRadius: 8, background: "var(--bg-muted)", fontSize: "0.9rem" }}>
                    {practiceFeedback}
                  </div>
                )}
                <div style={{ display: "flex", justifyContent: "space-between", gap: 8 }}>
                  <button type="submit" className="btn btn-primary">
                    Submit Answer
                  </button>
                  <button
                    type="button"
                    className="btn"
                    onClick={() => {
                      setPracticeIdx((i) => (i + 1) % practiceQuestions.length);
                      setPracticeAnswer("");
                      setPracticeAttempt(1);
                      setPracticeFeedback(null);
                    }}
                  >
                    Next Practice Question
                  </button>
                </div>
              </form>
            )}
          </section>

          {(layoutMode === "split" || drawerOpen) && (
            <aside className="card" style={{ display: "flex", flexDirection: "column", gap: 12 }}>
              <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
                <h3 style={{ margin: 0 }}>Socratic Voice Tutor</h3>
                <div style={{ display: "flex", gap: 6, alignItems: "center" }}>
                  <select
                    className="select"
                    style={{ width: "auto", padding: "4px 8px", fontSize: "0.8rem" }}
                    value={selectedVoiceId}
                    onChange={(e) => handleVoiceChange(e.target.value)}
                    aria-label="Tutor voice profile"
                  >
                    <option value="">Default Voice</option>
                    {voices.map((v) => (
                      <option key={v.id} value={v.id}>
                        {v.name} ({v.provider})
                      </option>
                    ))}
                  </select>
                  <button type="button" className="btn" onClick={() => setAutoSpeak((v) => !v)} title="Toggle voice playback">
                    <Volume2 size={14} />
                    <span>{autoSpeak ? (speaking ? "Speaking" : "Voice On") : "Muted"}</span>
                  </button>
                </div>
              </div>

              {aiPaused && (
                <div className="badge" style={{ color: "var(--accent-orange)" }}>
                  AI paused by instructor — teacher will guide you directly.
                </div>
              )}

              <div style={{ flex: 1, minHeight: 240, maxHeight: 420, overflowY: "auto", display: "flex", flexDirection: "column", gap: 10 }}>
                {chatMessages.length === 0 && (
                  <p style={{ color: "var(--text-muted)", fontSize: "0.9rem" }}>
                    {sessionId
                      ? "Ask by voice or text. Replies are strictly grounded in approved PDFs & URLs with answer-leak protection."
                      : "Click 'Start Session & Revision Gate' to begin."}
                  </p>
                )}
                {chatMessages.map((m, idx) => (
                  <div
                    key={idx}
                    style={{
                      padding: 10,
                      borderRadius: 10,
                      background: m.sender_role === "student" ? "var(--bg-muted)" : "var(--bg-page)",
                      border: "1px solid var(--border-color)",
                      fontSize: "0.9rem",
                    }}
                  >
                    <div style={{ display: "flex", justifyContent: "space-between", fontWeight: 700, fontSize: "0.75rem", marginBottom: 4 }}>
                      <span>{m.sender_role === "student" ? "You" : m.sender_role === "teacher" ? "Instructor" : "AI Tutor"}</span>
                      {m.sender_role !== "student" && (
                        <button
                          type="button"
                          onClick={() => speakText(m.content, selectedVoiceId || null)}
                          style={{ background: "none", border: "none", color: "var(--brand)", cursor: "pointer", padding: 0 }}
                        >
                          Play
                        </button>
                      )}
                    </div>
                    <div>{m.content}</div>
                    {m.citations && m.citations.length > 0 && (
                      <div style={{ marginTop: 6, display: "flex", flexWrap: "wrap", gap: 4 }}>
                        {m.citations.slice(0, 2).map((c, ci) => (
                          <span key={ci} className="badge">
                            {c.source_title} {c.page_number ? `p.${c.page_number}` : ""}
                          </span>
                        ))}
                      </div>
                    )}
                  </div>
                ))}
              </div>

              <form onSubmit={handleSendChat} style={{ display: "flex", gap: 8 }}>
                <button
                  type="button"
                  className="btn"
                  disabled={!sessionId}
                  onClick={() => startListening((t) => sendTutorMessage(t))}
                  title="Speak to tutor"
                >
                  <Mic size={15} />
                  <span>{listening ? "..." : ""}</span>
                </button>
                <input
                  className="input"
                  placeholder={sessionId ? "Ask or reply to the Socratic tutor..." : "Start session first..."}
                  value={chatInput}
                  onChange={(e) => setChatInput(e.target.value)}
                  disabled={!sessionId}
                />
                <button type="submit" className="btn btn-primary" disabled={!sessionId}>
                  <Send size={15} />
                </button>
              </form>
            </aside>
          )}

          {layoutMode === "full" && (
            <button type="button" className="floating-voice-orb" onClick={() => setDrawerOpen((v) => !v)}>
              <Mic size={18} />
              <span>{drawerOpen ? "Hide Tutor" : "AI Voice Tutor"}</span>
            </button>
          )}
        </main>
      )}

      {tab === "teacher" && canManageContent && (
        <main className="workspace-grid full">
          <section className="card">
            <h2 style={{ marginTop: 0 }}>Create Course</h2>
            <form onSubmit={handleCreateCourse} style={{ display: "grid", gap: 10, gridTemplateColumns: "1fr 2fr auto" }}>
              <input className="input" placeholder="Code (CS401)" value={newCode} onChange={(e) => setNewCode(e.target.value)} required />
              <input className="input" placeholder="Course Title" value={newTitle} onChange={(e) => setNewTitle(e.target.value)} required />
              <button type="submit" className="btn btn-primary">Create</button>
            </form>
          </section>

          {activeCourse && (
            <section className="card" style={{ display: "grid", gap: 16 }}>
              <h2 style={{ margin: 0 }}>Knowledge Base Ingestion — {activeCourse.code}</h2>
              <form onSubmit={handleUploadPdf} style={{ display: "flex", gap: 10, alignItems: "center" }}>
                <input type="file" accept=".pdf" onChange={(e) => setPdfFile(e.target.files?.[0] || null)} />
                <button type="submit" className="btn btn-primary" disabled={!pdfFile}>
                  Upload &amp; Index PDF
                </button>
              </form>
              <form onSubmit={handleAddUrl} style={{ display: "flex", gap: 10 }}>
                <input
                  className="input"
                  placeholder="Allowlisted URL (e.g., https://www.geeksforgeeks.org/...)"
                  value={newUrl}
                  onChange={(e) => setNewUrl(e.target.value)}
                />
                <button type="submit" className="btn btn-primary">Ingest URL</button>
              </form>
            </section>
          )}

          <section className="card" style={{ display: "grid", gap: 12 }}>
            <h2 style={{ margin: 0 }}>Voice Cloning Profile Studio</h2>
            <form onSubmit={handleCreateVoiceProfile} style={{ display: "grid", gap: 10 }}>
              <div style={{ display: "grid", gap: 10, gridTemplateColumns: "1.5fr 1fr" }}>
                <input className="input" placeholder="Profile Name (e.g., Prof. Manas Hira Voice)" value={voiceName} onChange={(e) => setVoiceName(e.target.value)} required />
                <select className="select" value={voiceProvider} onChange={(e) => setVoiceProvider(e.target.value as typeof voiceProvider)}>
                  <option value="openvoice">OpenVoice (Local/Cloud GPU)</option>
                  <option value="minimax">MiniMax Voice Cloning</option>
                  <option value="gemini_tts">Gemini TTS</option>
                  <option value="browser">Browser Speech Fallback</option>
                </select>
              </div>
              <div style={{ display: "flex", gap: 10, alignItems: "center" }}>
                <input type="file" accept="audio/*" onChange={(e) => setVoiceSampleFile(e.target.files?.[0] || null)} />
                <button type="submit" className="btn btn-primary">Save &amp; Assign Voice Profile</button>
              </div>
            </form>
          </section>

          {activeCourse && (
            <section className="card" style={{ display: "grid", gap: 10 }}>
              <h2 style={{ margin: 0 }}>Professor Question Bank — {activeCourse.code}</h2>
              <form onSubmit={handleCreateQuestion} style={{ display: "grid", gap: 10 }}>
                <div style={{ display: "grid", gap: 10, gridTemplateColumns: "1fr 2fr" }}>
                  <select className="select" value={qFormat} onChange={(e) => setQFormat(e.target.value as typeof qFormat)}>
                    <option value="mcq">MCQ</option>
                    <option value="short">Short Answer</option>
                    <option value="one_word">One-Word</option>
                    <option value="yes_no">Yes / No</option>
                  </select>
                  <input className="input" placeholder="Answer Key" value={qAnswerKey} onChange={(e) => setQAnswerKey(e.target.value)} required />
                </div>
                <input className="input" placeholder="Question Prompt" value={qPrompt} onChange={(e) => setQPrompt(e.target.value)} required />
                {(qFormat === "mcq" || qFormat === "yes_no") && (
                  <input
                    className="input"
                    placeholder="Comma-separated options (e.g., Yes, No)"
                    value={qOptions}
                    onChange={(e) => setQOptions(e.target.value)}
                  />
                )}
                <button type="submit" className="btn btn-primary">Add to Question Bank</button>
              </form>
            </section>
          )}
        </main>
      )}

      {tab === "teacher_live" && canManageContent && (
        <main className="workspace-grid full">
          {activeCourse ? (
            <TeacherLiveConsole courseId={activeCourse.id} token={token!} />
          ) : (
            <div className="card">Select or create a course first to monitor live sessions.</div>
          )}
        </main>
      )}

      {tab === "admin" && user.role === "admin" && (
        <main className="workspace-grid full">
          <section className="card">
            <h2 style={{ marginTop: 0 }}>Admin — Provision User / Teacher</h2>
            <form onSubmit={handleAdminCreateUser} style={{ display: "grid", gap: 10, gridTemplateColumns: "1fr 1.2fr 1fr 0.8fr auto" }}>
              <input className="input" placeholder="Name" value={staffName} onChange={(e) => setStaffName(e.target.value)} required />
              <input className="input" type="email" placeholder="Email" value={staffEmail} onChange={(e) => setStaffEmail(e.target.value)} required />
              <input className="input" type="password" placeholder="Password" value={staffPass} onChange={(e) => setStaffPass(e.target.value)} required />
              <select className="select" value={staffRole} onChange={(e) => setStaffRole(e.target.value as "teacher" | "student" | "admin")}>
                <option value="teacher">Teacher</option>
                <option value="student">Student</option>
                <option value="admin">Admin</option>
              </select>
              <button type="submit" className="btn btn-primary">Add User</button>
            </form>

            <h3 style={{ marginTop: 20 }}>Registered Accounts ({adminUsers.length})</h3>
            <ul>
              {adminUsers.map((u) => (
                <li key={u.id}>
                  <strong>{u.name}</strong> ({u.email}) — <span className="badge">{u.role}</span>
                </li>
              ))}
            </ul>
          </section>
        </main>
      )}

      <OriginalPageModal
        open={modalOpen}
        title={modalTitle}
        pageNumber={modalPage}
        sourceUrl={modalUrl}
        content={modalText}
        onClose={() => setModalOpen(false)}
      />
    </div>
  );
}

export default App;
