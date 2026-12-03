# Whole-Project Implementation Plan: Personalized Proactive AI Tutor

**Project:** MP/1 — Personalized Proactive AI Tutor  
**Team:** Sarthak Singh (`2023CSB055`) & Mohit (`2023CSB096`)  
**Supervisor:** Prof. Manas Hira (`manas.cs@faculty.iiests.ac.in`), Department of Computer Science & Technology, IIEST Shibpur  
**Target Scale:** Demo (`5–20` users) → Classroom scale (`50–120` concurrent students)

---

## 1. Executive Summary & Confirmed Specifications

This blueprint defines the end-to-end architecture for a **Personalized Proactive AI Tutor** that transforms generative AI from passive answer generation into voice-enabled, learner-aware, teacher-supervised pedagogy.

### All User-Confirmed Architectural Decisions
1. **Roles, Scale & Permissions:**
   - **Roles (3):** `Student`, `Teacher`, and `Admin` (JWT role-based access control).
   - **Permissions:** Both **Admin** and **Teacher** have full control over courses and content (create/edit subjects, upload/delete PDFs, manage allowlisted URLs, edit Question Bank and Micro-Lessons). **Teachers** additionally hold full live override permissions (`Pause AI`, `Take Over Chat` via text/voice, `Change Difficulty / Force Revision`, `Override Mastery / Mark Misconception`). **Admin** also manages user/teacher approvals and system/GPU usage.
   - **Privacy Scope:** Teachers/Admins see **attention flags and scores only** (zero raw camera video uploaded or stored).
2. **Frontend Stack, Layout & Screens:**
   - **Framework:** **React + Vite** (TypeScript + Tailwind CSS + Zustand).
   - **UI Modes:** Toggleable **Split-Screen Mode** *(Micro-Lesson/Practice left + Voice/Socratic Chat right)* vs. **Full-Screen Mode** *(distraction-free view with floating voice orb/drawer)*, plus **Normal (Light) Mode** and **Dark Mode**.
   - **Student Views (4):** `Login & Subject Picker`, `Revision Gate`, `Study & Practice Workspace`, `Profile & Preferences` (voice, language, camera toggle).
   - **Staff Views (3):** `Teacher Studio`, `Teacher Live Console`, `Admin Panel`.
3. **Pedagogical Flow & Learning Model:**
   - **Revision-First Entry Gate:** Multi-subject login → mixed-format warm-up (`MCQ`, `Short Answer`, `One-Word`, `Yes/No`) → **Hybrid BKT + Exponential Forgetting + Warm-up Rules** routing to *Continue Learning* or *Targeted Revision*.
   - **Learning UX:** **Micro-Lesson Cards + "View Original Page" Modal** backed by a hybrid question pool (Professor Question Bank + LLM-generated items from PDFs).
4. **LLM Role & Grounding:**
   - **Swappable LLM Adapter (Google Gemini default)** acting **strictly as a grounded pedagogical bridge** between the student and the RAG pipeline—never answering from unconstrained parametric memory outside course PDFs and teacher-allowlisted URLs (e.g., GeeksforGeeks, W3Schools).
5. **Multimodal Sensing & Voice:**
   - **Transport:** **Option 1 (`3–5s` micro-batching + sliding window)** for DOM signals and client-side MediaPipe camera attention flags.
   - **Two-Way Voice & Cloning:** Student STT (Web Speech / Whisper on GPU) + pluggable `VoiceProvider` (**OpenVoice**, **MiniMax**, **Gemini TTS**, browser fallback), configurable by **both Teacher and Student**, with proactive voice interruption subject to cooldowns.
6. **Backend, Database & Knowledge Base Storage:**
   - **Backend:** **Python FastAPI** modular monolith (with separable GPU Voice/Ingestion worker for classroom scale), **WebSockets** for proactive interruptions & live teacher override + sentence-by-sentence streaming.
   - **Unified Database & Vector Store:** **PostgreSQL + `pgvector`** running in **Docker (`pgvector/pgvector:pg16`)** alongside native **FastAPI + OpenVoice** (`.venv` for direct GPU access) and **React + Vite** (`npm run dev`) for the local demo; switches via `DATABASE_URL` to **cloud-hosted `PostgreSQL + pgvector`** (e.g., Neon / Supabase) or full cloud containers at classroom scale—storing all relational tables, telemetry summaries, and RAG embeddings in one atomic database (with optional Redis sliding-window cache).
   - **Dual-Level Knowledge Base & Hybrid Search:** `Micro-Lesson Cards` for UI pacing + `400–600 word overlapping searchable chunks` indexed with **Hybrid Search** (semantic vector cosine similarity + PostgreSQL full-text keyword `TSVECTOR` search).
   - **Media Storage:** Local `./storage/...` (PDFs, rendered page snapshots, reference `INPUT.wav` & cached TTS clips) behind an S3/MinIO-swappable storage interface.

---

## 2. End-to-End Architecture (5-Tier + 15-Step Closed Loop)

```mermaid
flowchart TD
    L["0. JWT Login (Student, Teacher, Admin) + Subject Picker"] --> RG["0b. Revision Gate (MCQ, Short, One-Word, Yes/No)"]
    RG --> BR{"Continue Learning or Revise?"}
    BR -- "Revise" --> ML["1. Micro-Lesson Cards + Practice (Split/Full + Light/Dark + Original Page Modal)"]
    BR -- "Continue" --> ML
    ML --> T["2. 3-5s Telemetry Micro-Batch (DOM Signals + Client Camera Attention Flags + Voice STT)"]
    T --> E["3. Instant Evaluation (Correctness, Tries, Time)"]
    E --> D{"4. On Track?"}
    D -- "YES" --> C["5. Unlock Next Micro-Lesson or Topic"]
    D -- "NO or DISTRACTED" --> SM["6. Hybrid Student Model (BKT + Forgetting + Behaviour + Cognitive + Prefs)"]
    KB["Unified PostgreSQL + pgvector Dual-Level KB (PDFs + Allowlisted URLs + Prof Bank)"] --> SM
    SM --> ND["7. Need & Concentration Loss Detection"]
    ND --> CA["8. WHY? Cause Analysis (Concept Gap, Forgotten, Distracted, Too Hard, Careless, Stuck)"]
    CA --> IP["9. Intervention Policy Engine (Wait, Voice Interrupt, Hint, Socratic Q, Example, Recap, Escalate)"]
    IP --> FSM["10. FastAPI + LangGraph/FSM Orchestrator"]
    FSM <--> TD["Tier 5: Teacher Live Console (Flags/Scores, Pause AI, Takeover, Override) + Admin Panel"]
    FSM --> LLM["11. Swappable LLM Bridge (Gemini Default - Strict RAG Grounding Only)"]
    LLM <--> RAG["12. Hybrid Search RAG (pgvector Cosine + Postgres TSVECTOR Keyword)"]
    LLM --> VC["13. Cloned Voice TTS (OpenVoice / MiniMax / Gemini) + Streamed Text"]
    VC --> OE["14. Outcome Evaluation (Response, Focus Recovery, Attempts)"]
    OE --> UP["15. Update Student Model & Stability"]
    TD --> UP
    UP --> ML
```

---

## 3. Unified Technology Stack

| Layer | Selected Technology | Role & Scaling Path |
| :--- | :--- | :--- |
| **Frontend** | **React + Vite, TypeScript, Tailwind CSS, Zustand, Recharts** | Fast SPA with Split/Full-Screen & Light/Dark toggles, `PDF.js` modal preview |
| **Client Vision** | **MediaPipe Face Landmarker (Browser WASM/WebGL)** | Local-only gaze/drowsiness flags; zero raw video leaves device |
| **Backend API** | **Python FastAPI, Uvicorn, Pydantic, WebSockets, SSE** | Modular monolith for demo; split GPU Worker (`Celery/ARQ` or worker process) for classroom |
| **Orchestration & KT** | **LangGraph / Custom FSM, NumPy/SciPy** | Hybrid BKT + forgetting decay, `WHY?` diagnosis, answer-leak guardrails |
| **LLM Bridge** | **Swappable `LLMProvider` (Google Gemini API default)** | Strictly grounded in retrieved RAG chunks + FSM policy; refuses ungrounded guessing |
| **Voice Pipeline** | **Whisper (GPU STT) + `VoiceProvider` (OpenVoice / MiniMax / Gemini TTS)** | Two-way cloned voice; sentence-level streaming synthesis |
| **Unified DB & KB** | **PostgreSQL + `pgvector` + PostgreSQL Full-Text (`TSVECTOR`), SQLAlchemy** | Single transactional store for users, BKT, logs, Micro-Lessons, and Hybrid Search chunks *(optional Redis cache for classroom scale)* |
| **File Storage** | **Local `./storage/` behind `StorageBackend` interface** | Stores PDFs, page snapshots, `INPUT.wav` samples; swappable to S3/MinIO |

---

## 4. Frontend Functionalities & Screen Map (React + Vite)

### 4.1 Student Screens
1. **Login & Subject Picker (`/login`, `/subjects`):** JWT login; subject cards showing current mastery %, due-revision indicators, and quick entry into the Revision Gate.
2. **Revision Gate (`/courses/:id/warmup`):** Mixed-format quiz card (`MCQ`, `Short Answer`, `One-Word`, `Yes/No`) with silent telemetry tracking → shows explainable score breakdown and **Continue Learning** vs. **Start Targeted Revision** routing.
3. **Study & Practice Workspace (`/courses/:id/learn`):**
   - **Layout Switcher:** `Split-Screen Mode` (Micro-Lesson/Practice left, Voice + Socratic Chat right) ↔ `Full-Screen Mode` (focused workspace with floating voice orb & slide-out chat drawer).
   - **Theme Switcher:** `Normal (Light) Mode` ↔ `Dark Mode`.
   - **Micro-Lesson Card + `"View Original Page"` Modal:** Step-by-step topic cards, inline source badges (`[Lecture_2.pdf • p. 8]` or `[GFG • Recursion]`), practice problems, and a clean modal rendering the original PDF page or allowlisted excerpt.
   - **Voice & Focus Bar:** Mic push-to-talk / hands-free toggle, cloned-voice audio player, and a clear camera-active status badge.
4. **Profile & Preferences (`/profile`):** Choose/preview cloned voice profile, preferred explanation language/style (`Standard`, `ELI10`), and camera focus-monitoring toggle.

### 4.2 Teacher & Admin Screens
5. **Teacher Studio (`/teacher/studio`):** Create/edit courses, upload/delete PDFs (with ingestion status), manage allowlisted domain URLs (e.g., `geeksforgeeks.org`, `w3schools.com`), author/approve Question Bank & AI-generated Micro-Lesson Cards, manage student enrollment, and upload/select course voice samples.
6. **Teacher Live Console (`/teacher/live`):** Real-time WebSocket classroom grid color-coded by attention/mastery flags & scores; **"Why flagged?"** explainability drawer; live override controls (`Pause AI`, `Take Over Chat` via text or voice, `Force Revision / Change Difficulty`, `Override Mastery / Tag Misconception`).
7. **Admin Panel (`/admin`):** Manage all users & role approvals (`Student`, `Teacher`, `Admin`), oversee all courses/content, and monitor backend/GPU/LLM API health and usage quotas.

---

## 5. Backend, Database & Knowledge Base Design

### 5.1 Unified PostgreSQL + `pgvector` Schema
- **Auth & Courses:** `users` (`id`, `role`, `name`, `email`, `password_hash`, `preferred_language`, `preferred_voice_id`), `courses`, `enrollments`
- **Dual-Level Knowledge Base:**
  - `documents` (`id`, `course_id`, `filename`, `storage_key`, `page_count`, `status`)
  - `approved_urls` (`id`, `course_id`, `domain`, `url`, `title`, `status`)
  - `micro_lessons` (`id`, `course_id`, `concept_id`, `order_idx`, `title`, `summary_md`, `key_points_json`, `source_ref_json`)
  - `knowledge_chunks` (`id`, `course_id`, `micro_lesson_id`, `source_type` [`pdf`|`url`], `page_number`, `source_url`, `content`, `tsv tsvector`, `embedding vector(768)`)
- **Assessment & Voice:** `concepts` (`id`, `course_id`, `prerequisite_ids[]`, `bkt_params_json`), `questions` (`source_type` [`prof_bank`|`llm_generated`], `format` [`mcq`|`short`|`one_word`|`yes_no`], `difficulty`), `voice_profiles` (`owner_id`, `owner_role`, `provider`, `ref_audio_key`, `external_voice_id`)
- **Runtime State & Logs:** `sessions` (`student_id`, `course_id`, `experiment_arm`, `fsm_state`, `ai_paused`, `last_interruption_at`), `student_concept_states` (`mastery_prob`, `stability_hours`, `forgetting_risk`, `last_practiced_at`), `telemetry_summaries`, `attention_flags` (flags/scores only, no raw video), `interventions`, `teacher_overrides`

### 5.2 Hybrid Search & LLM-as-Bridge Contract
1. **Ingestion Pipeline (Async Background Worker):** Extracts PDF pages/text (`PyMuPDF`) and allowlisted URL text → generates **Micro-Lesson Cards** (editable by Teacher/Admin) + `400–600` word overlapping `knowledge_chunks` → computes dense embeddings + PostgreSQL `TSVECTOR` index.
2. **Hybrid Retrieval:** Given a student query or active concept, runs Reciprocal Rank Fusion (RRF) combining `pgvector` cosine similarity and `ts_rank` keyword matching filtered strictly by `WHERE course_id = :cid`.
3. **Strict Bridge Guardrail:** The LLM receives *only* the retrieved chunks, the FSM pedagogical policy (`SOCRATIC_QUESTION`, `HINT`, `SMART_RECAP`, etc.), and student preferences. If retrieval confidence falls below threshold, the tutor declines to invent an answer and either asks for clarification, points to the closest Micro-Lesson, or flags the teacher.

### 5.3 Real-Time Backend & Telemetry Handling
- **Micro-Batched Telemetry (`3–5s`):** `POST /api/telemetry/batch` (or WebSocket frame) updates a fast per-session sliding window (in-memory deque for demo; Redis for classroom scale) and persists summarized cognitive indicators + attention flags.
- **Bidirectional WebSocket (`/ws/session/{id}` & `/ws/teacher/courses/{id}`):** Pushes proactive tutor voice/text interruptions immediately to the student and synchronizes live teacher overrides (`Pause AI`, `Take Over Chat`, `Force Revision`) in real time.

---

## 6. Repository Layout & Team Ownership

```text
AI TUTOR/
├── Resources/                   # Cited 2022–2026 research PDFs (papers/), diagrams/, decks & workflow
├── IMPLEMENTATION_PLAN.md       # Finalized architecture & engineering plan
├── MAJOR_PROJECT_REPORT.md      # Research-paper-format report (Markdown)
├── MAJOR_PROJECT_REPORT.tex     # IEEE-format LaTeX source
├── docker-compose.yml           # PostgreSQL + pgvector (+ optional Redis) container for local demo
├── backend/                     # FastAPI, BKT/Forgetting, LangGraph FSM, Hybrid RAG, OpenVoice/MiniMax (Python .venv, native GPU)
│   ├── .env                     # DATABASE_URL (Docker local Postgres -> cloud Neon/Supabase)
│   └── storage/                 # Local PDF, page snapshot & voice audio storage (S3-swappable)
└── frontend/                    # React + Vite + TypeScript + Tailwind + Zustand + MediaPipe
```

### 2-Person Team Split
- **Sarthak Singh (`2023CSB055`):** Backend FastAPI core, Unified `PostgreSQL + pgvector` Dual-Level KB & Hybrid Search, Hybrid BKT + Forgetting engine, LangGraph/FSM Socratic bridge & answer-leak guard, `VoiceProvider` (`OpenVoice` + `MiniMax` + `Whisper`).
- **Mohit (`2023CSB096`):** React + Vite frontend (`Split-Screen`/`Full-Screen`, `Light`/`Dark`), Revision Gate UI, Micro-Lesson Cards + `"View Original Page"` Modal, `useTelemetry` DOM hook + MediaPipe client-side attention detector, Teacher Live Console & Admin Panel WebSockets.

---

## 7. Phased Roadmap & Comparative Evaluation

- **Phase 1 — Foundation & Unified KB:** `docker-compose.yml` for `PostgreSQL + pgvector` (+ optional Redis) while running FastAPI + OpenVoice in native `.venv` and React + Vite natively (swappable via `DATABASE_URL` to cloud Neon/Supabase later), JWT RBAC (`Student`, `Teacher`, `Admin`), `./storage` abstraction, PDF + allowlisted-URL ingestion into Micro-Lessons + Hybrid Search chunks.
- **Phase 2 — Student Model, Revision Gate & FSM Bridge:** BKT + forgetting decay, mixed-format warm-up gate, `WHY?` diagnosis, cooldown policy engine, LangGraph/FSM Socratic bridge + leak guardrail.
- **Phase 3 — React + Vite UI, Telemetry & Camera:** Split/Full-Screen & Light/Dark UI, Micro-Lesson + Original Page Modal, `3–5s` DOM telemetry + client-side MediaPipe flags.
- **Phase 4 — Two-Way Voice & Cloning:** Whisper STT + `OpenVoice` / `MiniMax` / `Gemini TTS` `VoiceProvider`, teacher/student voice config, WebSocket proactive voice interruption.
- **Phase 5 — Teacher Live Console & Admin Panel:** Live classroom heatmap, *"Why flagged?"* inspector, full override controls, Admin user/quota panel.
- **Phase 6 — Comparative Evaluation:**
  - **3-Arm Pedagogical Study:** *Reactive AI* vs. *Personalized Reactive AI* vs. *Personalized Proactive AI* (learning gain, delayed retention, time-to-mastery, independent solving rate, hint dependence, trust/cognitive load).
  - **Technical Benchmarks:** `OpenVoice` vs. `MiniMax` vs. `Gemini TTS` (latency, MOS, cost, offline readiness) and camera distraction trigger precision vs. false-positive rate.
