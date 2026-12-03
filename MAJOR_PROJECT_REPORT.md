# Design and Implementation of a Personalized Proactive AI Tutor: From Reactive Answer Generation to Voice-Enabled, Learner-Aware Pedagogy

**Authors:** Sarthak Singh (`2023CSB055`), Mohit (`2023CSB096`)  
**Supervisor:** Prof. Manas Hira (`manas.cs@faculty.iiests.ac.in`)  
**Institution:** Department of Computer Science & Technology, Indian Institute of Engineering Science and Technology (IIEST), Shibpur  
**Course / Stage:** Major Project Part 1 (`MP/1`)

---

## Abstract

Generative Artificial Intelligence (GenAI) has dramatically expanded on-demand academic assistance, yet modern conversational AI tutors remain overwhelmingly *reactive*—waiting passively for student prompts and frequently revealing direct answers that promote answer dependence over genuine conceptual understanding. Grounded in Bloom's 2-Sigma Problem, Vygotsky's Zone of Proximal Development, Cognitive Load Theory (CLT), and Multimedia Learning Theory (MLT), this report presents the complete design, literature synthesis, and implementation blueprint of a **Personalized Proactive AI Tutor** (`MP/1`). The proposed five-tier architecture converts generative AI from an unconstrained answer generator into an active, voice-enabled, teacher-supervised pedagogical partner through six coordinated innovations: (1) a **Revision-First Entry Gate** administering mixed-format quizzes (`MCQ`, `Short Answer`, `One-Word`, `Yes/No`) driven by a **Hybrid Bayesian Knowledge Tracing (BKT) and Exponential Forgetting Model**; (2) **Dual-Level Knowledge Grounding** inside unified `PostgreSQL + pgvector` combining **Micro-Lesson Cards** with Hybrid Search (`pgvector` semantic + `TSVECTOR` keyword) over instructor PDFs and teacher-allowlisted educational domains, verified via a **"View Original Page" Modal**; (3) an LLM adapter acting **strictly as a pedagogical bridge** over retrieved course evidence rather than parametric memory; (4) `3–5s` micro-batched **browser DOM telemetry** fused with **privacy-first client-side camera concentration flags**; (5) a **LangGraph / Finite State Machine (FSM) Orchestrator** enforcing programmatic answer-leak guardrails and **proactive Socratic voice interruptions** via a configurable **Voice Cloning** layer (**OpenVoice**, **MiniMax**, **Gemini TTS**); and (6) role-based **Teacher and Admin Consoles** (`React + Vite` with Split/Full-Screen and Light/Dark modes) offering explainable cognitive flags and live AI override. We synthesize 24 primary academic works, benchmark our architecture against *Jill Watson*, *MuDoC*, *CS50 Duck*, *Khanmigo*, *LearnLM*, *LLMKT*, and *Lumilo*, and detail our hybrid Docker-DB + native-GPU deployment architecture, experimental evaluation protocol, and future research roadmap.

**Index Terms:** Proactive AI Tutor, Intelligent Tutoring Systems, Bayesian Knowledge Tracing, Socratic Dialogue, Retrieval-Augmented Generation, Voice Cloning, Cognitive Load Theory, Teacher-in-the-Loop, Learning Analytics.

---

## I. Introduction

### A. Background & Motivation
One-to-one human tutoring remains the empirical gold standard of instruction. In his landmark 1984 study, Benjamin Bloom demonstrated that students receiving individualized mastery tutoring achieve performance gains of two standard deviations ($2\sigma$) over conventional lecture-based instruction—outperforming approximately 98% of control-group peers—a challenge framed as **Bloom's 2-Sigma Problem** [1]. While human educators adapt difficulty dynamically, detect silent confusion, and scaffold reasoning within a learner's capabilities, continuous 1-to-1 instruction cannot scale economically across large classrooms.

Four practical classroom breakdowns further motivate this project:
1. **Classroom Disengagement:** Students increasingly bypass lectures in favor of general-purpose GenAI tools, treating passive attendance as redundant.
2. **Illusion of Mastery in Conventional Evaluation:** Last-minute reliance on unconstrained GenAI inflates short-term assignment/exam performance without building durable long-term recall.
3. **Regional Language & Pacing Barriers:** In diverse classrooms taught in a single common medium (e.g., English), instructors cannot simultaneously translate concepts or tailor pacing to each learner's linguistic comfort and cognitive speed.
4. **Invisibility of "Silent Strugglers":** Shy or overwhelmed students rarely ask questions aloud or type queries into reactive chatbots; without behavioral observation, instructors detect struggling students only after formal assessments fail.

### B. Problem Statement
Existing LLM-based educational assistants act as **reactive answer engines**: they wait passively for explicit prompts, retain limited or zero structured memory of topic forgetting, lack awareness of real-time learner hesitation or distraction, and offer instructors no live mechanism to audit or override ongoing tutoring dialogues.

### C. Core Contributions (`MP/1`)
1. **Closed-Loop Proactive Pedagogy:** Implements a continuous **15-step loop** (*Observe → Model → Detect → Understand WHY → Decide → Intervene → Evaluate → Update*) governed by explicit cooldowns so productive struggle is preserved.
2. **Revision-First Hybrid Student Modeling:** Integrates format-aware BKT mastery tracking with exponential temporal forgetting decay and warm-up decision rules at session entry.
3. **Strict RAG-Bridge Grounding without Cognitive Overload:** Replaces permanent split-screen PDF clutter (identified as a split-attention bottleneck in *MuDoC* [7]) with **Micro-Lesson Cards + a "View Original Page" Modal** backed by `PostgreSQL + pgvector` Hybrid Search over course PDFs and allowlisted URLs.
4. **Privacy-Preserving Sensing & Two-Way Cloned Voice:** Combines DOM friction telemetry with browser-local camera attention indicators (zero raw video transmitted) and a dual-configurable **OpenVoice / MiniMax / Gemini TTS** voice layer supporting proactive spoken check-ins.
5. **Teacher-in-the-Loop & Three-Role RBAC:** Provides granular `Student`, `Teacher`, and `Admin` roles with explainable flagging and live session takeover.

---

## II. Literature Review & Comparative Analysis

To ground the system scientifically and position it against state-of-the-art educational technology, we organize existing literature into six thematic pillars.

### A. Foundational Learning & Cognitive Science
- **Mastery Learning & Taxonomy ([1], [2]):** Bloom [1] established the $2\sigma$ benchmark for mastery-oriented 1-to-1 tutoring, while Anderson and Krathwohl's revised Bloom's Taxonomy [2] structured cognitive objectives from *Remember* and *Understand* through *Analyze* and *Create*—forming the rule hierarchy for our pedagogical policy router.
- **Scaffolding & Active Learning ([3], [14]):** Vygotsky's Zone of Proximal Development (ZPD) [3] argues that learning accelerates when assistance targets tasks just beyond independent capability and gradually fades. Freeman et al.'s meta-analysis of 225 STEM studies [14] confirmed that active learning raises examination scores and reduces failure rates compared to passive lecturing.
- **Cognitive Load & Multimedia Learning ([4], [5], [20]):** Sweller's Cognitive Load Theory (CLT) [4] distinguishes intrinsic, extraneous, and germane load, warning that poorly integrated multi-source interfaces trigger *split-attention* overload in limited working memory. Mayer's Multimedia Learning Theory (MLT) [5] demonstrates that pairing verbal and visual channels enhances transfer when extraneous clutter is minimized, and Craik and Lockhart's *levels of processing* model [20] explains why active verification and effortful retrieval strengthen long-term memory encoding.
- **Affective Dynamics & Adoption Reality ([13], [21]):** D'Mello and Graesser [13] modeled how learners transition dynamically between engagement, confusion, frustration, and boredom during complex problem solving—demonstrating that unresolved confusion decays into disengagement unless timely scaffolding arrives. Historically, Cuban [21] cautioned that classroom technologies remain *"oversold and underused"* whenever tools sideline teachers or ignore real instructional workflows.

### B. Historical ITS & Learning Analytics Telemetry
Early Intelligent Tutoring Systems (ITS) encoded expert domain rules and Bayesian Knowledge Tracing (BKT) to track mastery, while Learning Analytics research established unobtrusive behavioral inference. Kovanović et al. [15] demonstrated how web-log activity timestamps can estimate meaningful time-on-task and idle boundaries, informing our `3–5s` normalized DOM telemetry window (`time_to_first_key_ms`, `idle_streak_ms`, `erase_ratio`). Verbert et al. [18] surveyed learning analytics dashboards, showing that visual feedback only drives action when alerts are **interpretable**—directly motivating our *"Why flagged?"* explainability drawer.

### C. Course-Grounded Conversational Assistants (*Jill Watson* & *MuDoC*)
- **Jill Watson ([6]):** Introduced by Goel and Polepeddi (2016) and scaled via ChatGPT + RAG by Kakar et al. (2024) [6] across 1,500+ Georgia Tech and community college students, *Jill Watson* uses an LTI-embedded chat interface, an out-of-scope query classifier, moderation filters, and chat memory grounded in instructor courseware. A/B trials demonstrated statistically significant gains in teaching presence, higher completion rates, and higher mean grades (`91.4%` vs. `86.6%`). **Gap:** *Jill Watson* remains strictly reactive to typed student queries and performs no behavioral sensing, knowledge tracing, or forgetting modeling.
- **MuDoC ([7]):** Taneja and Goel (2025) [7] extended grounded educational chat into multimodality using Mask R-CNN layout analysis (PubLayNet), Tesseract OCR, GPT-3.5 text cleaning/summarization, GPT-4V figure captioning, DPR + CLIP dual retrieval, and a React + `PDF.js` side-by-side viewer featuring clickable citations, *Summarize*, and *ELI10*. In a controlled within-subjects study (`n = 30`) comparing *MuDoC* against text-only *TexDoC*, `22/30` preferred *MuDoC* overall, `28/30` preferred it for exploration, `26/30` for engagement, and `20/30` for trustworthiness—primarily because non-hallucinated document figures and one-click verification lowered the barrier to critical checking. Crucially, however, linear mixed-effects modeling showed **no significant problem-solving score improvement** ($\hat{\beta} = -0.350, \text{SE} = 0.542, p = 0.518$). Participants reported **information overload and split-attention strain** from verbose multi-image responses alongside continuous reading. **Design Implication:** Our system preserves *MuDoC*-level verifiability through **Micro-Lesson Cards + an on-demand "View Original Page" Modal** rather than permanently crowding a voice-and-practice screen with a raw PDF pane.

### D. Socratic & Pedagogically Aligned LLMs (*CS50 Duck*, *Khanmigo*, *LearnLM*)
- **CS50 Duck ([8]):** Harvard's specialized rubber-duck assistant [8] applies prompt guardrails and Teaching Fellow human-in-the-loop log reviews so the AI guides debugging style and logic without outputting assignment code.
- **Khanmigo ([9]):** Khan Academy's Socratic AI tutor and teacher co-pilot [9] refuses to solve math or coding exercises directly, relying on probing dialogue turns. Empirical deployments highlight a persistent engagement challenge: students frequently attempt to bypass Socratic prompting or disengage when frustrated.
- **LearnLM ([10]):** Google DeepMind's educational model family [10] aligns weights directly to learning-science objectives (managing cognitive load, adapting explanations, inspiring active learning). **Gap across all three:** Even pedagogically aligned models operate as stateless/session-reactive responders without browser hesitation telemetry, camera attention signals, forgetting-curve revision gates, or real-time teacher takeover.

### E. Agentic Reasoning, Knowledge Tracing in Dialogue & Classroom Orchestration (*ReAct*, *LLMKT*, *Lumilo*)
- **ReAct ([17]) & RAG ([16]):** Lewis et al. [16] formalized Retrieval-Augmented Generation to anchor parametric models in external non-parametric corpora, while Yao et al. [17] combined reasoning traces with tool calls (*ReAct*). In our architecture, the LLM operates **exclusively as a RAG-constrained pedagogical bridge**, invoking retrieval over indexed course chunks [19] and adhering to FSM state policies.
- **LLMKT ([11]):** Scarlatos, Baker, and Lan (LAK 2025) [11] showed that LLMs can tag Knowledge Components and evaluate correctness inside unstructured multi-turn tutoring dialogues, advancing conversational Knowledge Tracing. Our Hybrid model complements dialogue-level tracing with structured mixed-format warm-up items, DOM latency/erase metrics, and temporal forgetting decay.
- **Lumilo ([12]):** Holstein, McLaren, and Aleven (ACM CHI 2019) [12] equipped teachers with mixed-reality smart glasses streaming real-time ITS indicators (struggle, idle spinning, hint abuse), proving empirically that **Teacher–AI complementarity** boosts student learning and narrows achievement gaps. Our Tier-5 console brings this live awareness and bidirectional override into an accessible browser interface.

### F. Comprehensive Cross-System Comparison

| System / Research | Grounding & Verification | Student Modeling & Forgetting | Sensing / Telemetry | Initiative Mode | Answer-Leak Control | Voice & Cloning | Teacher Oversight |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Jill Watson** [6] | Course PDFs / Syllabus RAG | Chat memory only | None | Reactive | Classifier + prompt | Text only | Indirect (LMS logs) |
| **MuDoC** [7] | Multimodal PDF + `PDF.js` highlight | None | None | Reactive | Document grounding | Text + Figures | None |
| **CS50 Duck** [8] | Course context | None | None | Reactive | Prompt + TF audit | Text only | Post-hoc log review |
| **Khanmigo** [9] | Platform curriculum | Platform mastery | None | Reactive | Prompted Socratic | Text only | Post-hoc teacher summary |
| **LearnLM** [10] | Prompted context | Session context | None | Prompt-guided | Pedagogical fine-tuning | Text / Multimodal API | None |
| **LLMKT** [11] | Dialogue turns | Dialogue KC tracing | None | N/A (Tracing) | N/A | Text only | None |
| **Lumilo** [12] | Fixed ITS domain rules | Cognitive Tutor BKT | ITS step logs | Teacher alerts | Rule-based ITS | None | Mixed-reality glasses |
| **Proposed (`MP/1`)** | **Dual-Level PDF + Allowlist URLs + Modal** | **Hybrid BKT + Exponential Decay + Warm-up Gate** | **3–5s DOM + Client Camera Flags** | **Proactive (Voice + UI with Cooldowns)** | **LangGraph/FSM + Programmatic Leak Guard** | **Two-Way STT + OpenVoice / MiniMax / Gemini** | **Live Heatmap + Pause / Takeover / Override** |

---

## III. System Architecture & Engineering Design

### A. Target Scale, Roles & Access Control
The system is designed for immediate **Demo validation (`5–20` users)** and clean horizontal scaling to **Classroom deployment (`50–120` concurrent students)** under JWT role-based access control (**RBAC**):

| Role | Content & Course Permissions | Live Session & System Permissions | Privacy Visibility |
| :--- | :--- | :--- | :--- |
| **Student** | Browse enrolled subjects, study Micro-Lessons, inspect Original Page modal, attempt mixed-format quizzes | Configure personal voice/language/layout (`Split`/`Full`, `Light`/`Dark`), toggle camera | Own mastery, progress, and session history |
| **Teacher** | **Full course/content control:** create courses, upload/delete PDFs, manage allowlisted URLs, edit Question Bank & Micro-Lessons, configure course voice | **Full live override:** view classroom heatmap, inspect *"Why flagged?"*, `Pause AI`, `Take Over Chat` (text/voice), `Force Revision`, `Adjust Mastery` | **Attention flags & scores only** (no raw video) |
| **Admin** | **Full course/content control** across all departments + approve/manage `Teacher` & `Student` accounts | Monitor system health, GPU voice worker load, and LLM API quotas | Aggregate flags/scores & system logs |

### B. Five-Tier System Architecture & 15-Step Closed Loop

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
    FSM <--> TD["Tier 5: Teacher Console (Flags/Scores, Pause AI, Takeover, Override) + Admin Panel"]
    FSM --> LLM["11. Swappable LLM Bridge (Gemini Default - Strict RAG Grounding Only)"]
    LLM <--> RAG["12. Hybrid Search RAG (pgvector Cosine + Postgres TSVECTOR Keyword)"]
    LLM --> VC["13. Cloned Voice TTS (OpenVoice / MiniMax / Gemini) + Streamed Text"]
    VC --> OE["14. Outcome Evaluation (Response, Focus Recovery, Attempts)"]
    OE --> UP["15. Update Student Model & Stability"]
    TD --> UP
    UP --> ML
```

### C. Frontend Architecture (`React + Vite`)
Built with **React + Vite**, **TypeScript**, **Tailwind CSS**, **Zustand**, and **Recharts**:
- **Dual Layout & Dual Theme:** Students can switch dynamically between **Split-Screen Mode** (Micro-Lesson/Practice left + Voice/Socratic Chat right) and **Full-Screen Mode** (distraction-free reading/solving with a floating voice orb & slide-out drawer), as well as **Normal (Light) Mode** and **Dark Mode**.
- **Student Views:** `Login & Subject Picker` (showing mastery % and revision-due badges), `Revision Gate`, `Study & Practice Workspace` (Micro-Lesson Cards + `"View Original Page"` Modal), and `Profile & Preferences`.
- **Staff Views:** `Teacher Studio` (content & voice management), `Teacher Live Console` (WebSocket heatmap + override controls), and `Admin Panel`.

### D. Backend, Hybrid Deployment & Unified Storage Design
- **Hybrid Local-Demo → Cloud-Classroom Stack:**
  - **Local Demo:** **`PostgreSQL + pgvector`** (plus optional **Redis**) runs inside **Docker** (`docker-compose.yml` using `pgvector/pgvector:pg16`), while **FastAPI + OpenVoice + Whisper** run natively in a Python `.venv` (giving direct access to the laptop GPU without WSL2 CUDA passthrough friction) and **React + Vite** runs natively via `npm run dev`.
  - **Classroom Scale:** Swaps via a single `DATABASE_URL` to **cloud-hosted `PostgreSQL + pgvector`** (e.g., Neon or Supabase) or containerized Linux GPU workers, splitting heavy PDF ingestion and OpenVoice synthesis into a background worker queue.
- **Unified Database & Dual-Level Knowledge Base:**
  - **Single Transactional Store (`PostgreSQL + pgvector`):** Eliminates dual-database sync bugs across relational metadata (`users`, `courses`, `concepts`, `questions`, `student_concept_states`, `attention_flags`, `interventions`) and RAG vectors [22].
  - **Dual-Level Indexing:** Level 1 stores topic-ordered **Micro-Lesson Cards** for UI pacing; Level 2 stores `400–600` word overlapping `knowledge_chunks` from PDFs and allowlisted URLs (`geeksforgeeks.org`, `w3schools.com`, etc.) with `page_number` and `source_url` metadata.
  - **Hybrid Search (RRF):** Combines `pgvector` semantic cosine similarity [19] with PostgreSQL `TSVECTOR` full-text keyword ranking filtered strictly by `course_id`, ensuring exact technical symbols and conceptual queries both resolve accurately.
  - **Media Storage Abstraction:** PDFs, rendered page snapshots, and voice reference clips (`INPUT.wav`) reside under local `./storage/` behind a `StorageBackend` interface swappable to S3/MinIO.

### E. Mathematical Student Model & Revision Gate
At login, the Revision Gate samples 3–5 previously studied topics ordered by forgetting risk across mixed formats (`MCQ`, `Short Answer`, `One-Word`, `Yes/No`) drawn from the hybrid question pool (professor bank + PDF-grounded LLM items). Each concept $c$ updates via format-aware **Bayesian Knowledge Tracing (BKT)** [12]:
$$P(L_t \mid \text{obs}_t) = \begin{cases} \dfrac{P(L_t)(1 - P(S))}{P(L_t)(1 - P(S)) + (1 - P(L_t))P(G)}, & \text{if correct} \\[8pt] \dfrac{P(L_t)P(S)}{P(L_t)P(S) + (1 - P(L_t))(1 - P(G))}, & \text{if incorrect} \end{cases}$$
$$P(L_{t+1}) = P(L_t \mid \text{obs}_t) + \bigl(1 - P(L_t \mid \text{obs}_t)\bigr) P(T)$$
where guess probability $P(G)$ reflects question format (`Yes/No`: `0.50`, `MCQ`: `0.25`, `One-Word`/`Short Answer`: `0.05`). Temporal memory decay is computed as:
$$R_c(\Delta t) = P(L_t) \cdot \exp\!\left(-\frac{\Delta t}{S_c}\right)$$
where memory stability $S_c$ increases upon unassisted recall. Combined with transparent warm-up accuracy, attempt count, and response-time rules, learners with $\bar{R} \ge 0.70$ unlock **Continue Learning**, while $\bar{R} < 0.70$ routes into **Targeted Revision**.

### F. Multimodal Telemetry, Strict RAG-Bridge FSM & Configurable Voice Cloning
- **3–5s Micro-Batched Sensing:** Browser DOM listeners track `time_to_first_key_ms`, `total_response_ms`, `idle_streak_ms`, `backspace_count`, `erase_ratio`, `attempt_count`, `hint_request_count`, and `tab_blur_count`. Client-side **MediaPipe Face Landmarker** computes gaze deviation and eye-closure ratios locally in WebAssembly/WebGL; **zero raw video leaves the browser**, transmitting only attention flags (`DRIFTING`, `DISTRACTED`, `ABSENT`) into a backend sliding window.
- **`WHY?` Cause Analysis & LangGraph/FSM Bridge:** Maps telemetry + BKT + forgetting risk into six diagnostic causes (*Concentration Loss*, *Careless Slip*, *Forgotten Concept*, *Concept Gap*, *High Cognitive Load*, *Persistent Failure*). A **swappable LLM adapter (Gemini default)** operates **strictly as a pedagogical bridge** over retrieved Hybrid-Search chunks—never answering from ungrounded memory—followed by a programmatic `LEAK_GUARDRAIL_CHECK` that suppresses direct solution leakage before streaming tokens via SSE/WebSocket.
- **Two-Way Cloned Voice (`VoiceProvider`):** Whisper STT transcribes student speech, while `VoiceProvider` unifies **OpenVoice** (GPU local/cloud), **MiniMax Voice Cloning**, and **Gemini TTS** (plus Web Speech fallback), configurable by both instructors and students.

---

## IV. Proposed Comparative Evaluation Framework

Once implementation completes (`MP/2`), the system will be evaluated across three structured experimental dimensions:

### A. Three-Arm Pedagogical Study
Following *MuDoC* [7] and *Lumilo* [12], students are evaluated across three randomized or counterbalanced conditions:
1. **Arm 1 — Reactive AI (Baseline):** Course-grounded RAG Q&A only; no student model or proactive interventions (analogous to *Jill Watson*).
2. **Arm 2 — Personalized Reactive AI:** Tracks BKT + forgetting state to adapt explanations, but responds only when asked.
3. **Arm 3 — Personalized Proactive AI (Proposed):** Full closed-loop system with Revision Gate, `3–5s` DOM + camera attention sensing, `WHY?` diagnosis, FSM voice interruptions, and Teacher Console oversight.

| Dimension | Metrics | Comparative Hypothesis |
| :--- | :--- | :--- |
| **Learning Efficacy** | Normalized pre/post gain $(\text{Post} - \text{Pre})/(1 - \text{Pre})$, delayed retention score | Arm 3 $>$ Arm 2 $>$ Arm 1 on delayed retention via Revision Gate & Socratic effort |
| **Efficiency & Autonomy** | Time to mastery ($P(L_t) \ge 0.85$), unassisted solving rate, hint-dependence ratio | Proactive scaffolding lowers hint dependence and speeds mastery recovery |
| **Trust & Cognitive Load** | 7-point Likert survey (trust, engagement, perceived split-attention load) | Micro-Lesson Cards + Original Page Modal retain *MuDoC*-level trust with lower load |

### B. Technical Component Benchmarks
1. **Voice Cloning Benchmark (`OpenVoice` vs. `MiniMax` vs. `Gemini TTS`):** Measures time-to-first-audio-byte (ms), Mean Opinion Score (MOS) naturalness, speaker similarity against reference `INPUT.wav`, API cost per 1K characters, and offline/regional reliability.
2. **Attention Trigger Ablation:** Measures precision and false-positive rates of client-side camera distraction flags during silent reading/thinking vs. genuine off-task behavior across tunable threshold and cooldown intervals.

---

## V. Current Status (`MP/1`) & Future Work

### A. Completed in `MP/1`
- **Literature & Comparative Synthesis:** Surveyed 24 foundational and contemporary works spanning Bloom's 2-Sigma, CLT, MLT, *Jill Watson*, *MuDoC*, *CS50 Duck*, *Khanmigo*, *LearnLM*, *LLMKT*, and *Lumilo*.
- **Preliminary Voice-Cloning Validation:** Evaluated **MiniMax** voice cloning (`INPUT.wav` → `OUTPUT_MINIMAX.mp3` and `OUTPUT_@_MINIMAX.mp3`), tested regional availability of **Gemini Speech Generation** (`gemini-3.8-flash-tts`), and selected **OpenVoice** as the primary open-source GPU target behind a pluggable `VoiceProvider`.
- **Full Engineering Specification:** Finalized the 5-tier architecture, React + Vite (`Split/Full`, `Light/Dark`) UI map, 3-role RBAC permissions, unified Docker `PostgreSQL + pgvector` + Dual-Level Hybrid Search schema, and phased roadmap (`IMPLEMENTATION_PLAN.md`).

### B. Future Work (`MP/2` & Long-Term Research Directions)
1. **Full-Stack Implementation & Classroom Pilot (`MP/2`):** Build the Phase 1–6 engineering stack (FastAPI, `pgvector`, LangGraph FSM, React + Vite, MediaPipe, OpenVoice, Teacher Live Console) and conduct controlled classroom trials at IIEST Shibpur.
2. **Multilingual & Regional-Language Tutoring:** Leverage the swappable LLM bridge and multilingual TTS/voice cloning so concepts taught in English can be scaffolded interactively in a student's native/regional language (addressing the linguistic barrier highlighted in our Motivation).
3. **Hybrid Dialogue-KT Fusion (BKT + LLMKT):** Combine discrete quiz-based BKT updates with *LLMKT*-style [11] open-ended conversational skill extraction so free-form voice dialogues directly refine concept mastery estimates.
4. **Automated Open-Ended & Code Grading Rubrics:** Extend the hybrid Question Bank evaluator beyond `MCQ`/`One-Word`/`Short Answer` to multi-step mathematical proofs and sandboxed code execution with AST-level misconception tagging.
5. **Multimodal Avatar & Edge/Mobile Optimization:** Evolve from 2D voice + Micro-Lesson Cards toward low-latency WebGPU on-device models and optional interactive video avatars, fulfilling the long-term universal mentor vision while maintaining strict privacy guarantees.

---

## References

[1] B. S. Bloom, "The 2 Sigma Problem: The Search for Methods of Group Instruction as Effective as One-to-One Tutoring," *Educational Researcher*, 1984.  
[2] L. W. Anderson and D. R. Krathwohl, *A Taxonomy for Learning, Teaching, and Assessing: A Revision of Bloom's Taxonomy of Educational Objectives*. Longman, 2001.  
[3] L. S. Vygotsky, *Mind in Society: The Development of Higher Psychological Processes*. Cambridge, MA: Harvard University Press, 1978.  
[4] J. Sweller, "Cognitive load during problem solving: Effects on learning," *Cognitive Science*, vol. 12, no. 2, pp. 257–285, 1988; and "Cognitive Load Theory," *Psychology of Learning and Motivation*, vol. 55, pp. 37–76, 2011.  
[5] R. E. Mayer, "Multimedia learning," *Psychology of Learning and Motivation*, vol. 41, pp. 85–139, 2002.  
[6] A. K. Goel and L. Polepeddi, "Jill Watson: A Virtual Teaching Assistant for Online Education," Georgia Institute of Technology, 2016; and S. Kakar et al., "Jill Watson: Scaling and Deploying an AI Conversational Agent in Online Classrooms," in *ITS 2024*, LNCS vol. 14798, Springer, pp. 78–90, 2024.  
[7] K. Taneja and A. K. Goel, "MuDoC: An Interactive Multimodal Document-grounded Conversational AI System," *AAAI Symposium Series (MAKE)*, arXiv:2502.09843, 2025; and K. Taneja, A. Singh, and A. K. Goel, "Towards a Multimodal Document-grounded Conversational AI System for Education," arXiv:2504.13884, 2025.  
[8] D. J. Malan et al., "CS50's rubber duck: A specialized LLM-based assistant," Harvard University, 2023.  
[9] S. Khan, "Harnessing AI so that all students benefit," Khan Academy Publications, 2023.  
[10] Google LearnLM Team, "Towards Responsible Development of Generative AI for Education," Google DeepMind Technical Report, 2024.  
[11] A. Scarlatos, R. S. Baker, and A. Lan, "Exploring Knowledge Tracing in Tutor-Student Dialogues using LLMs," in *Proc. LAK 2025* (arXiv preprint 2024).  
[12] K. Holstein, B. M. McLaren, and V. Aleven, "Student Learning Benefits of a Mixed-Reality Teacher Awareness Tool," in *Proc. ACM CHI*, 2019.  
[13] S. D'Mello and A. Graesser, "Dynamics of affective states during complex learning," *Learning and Instruction*, vol. 22, no. 2, pp. 145–157, 2012.  
[14] S. Freeman et al., "Active learning increases student performance in science, engineering, and mathematics," *PNAS*, vol. 111, no. 23, pp. 8410–8415, 2014.  
[15] V. Kovanović, D. Gašević, S. Dawson, S. Joksimović, and G. Siemens, "Estimating Learning Session Times from Web Logs," in *Proc. LAK*, pp. 245–254, 2015.  
[16] P. Lewis et al., "Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks," in *NeurIPS*, vol. 33, pp. 9459–9474, 2020.  
[17] S. Yao et al., "ReAct: Synergizing Reasoning and Acting in Language Models," in *ICLR*, 2022.  
[18] K. Verbert, N. Manouselis, H. Drachsler, and E. Duval, "Learning Analytics Dashboard Applications," *The American Behavioral Scientist*, vol. 57, no. 10, pp. 1500–1509, 2014.  
[19] J. Johnson, M. Douze, and H. Jégou, "Billion-scale similarity search with GPUs," *IEEE Transactions on Big Data*, vol. 7, no. 3, pp. 535–547, 2019.  
[20] F. I. M. Craik and R. S. Lockhart, "Levels of processing: A framework for memory research," *J. Verbal Learning and Verbal Behavior*, vol. 11, no. 6, pp. 671–684, 1972.  
[21] L. Cuban, *Oversold and Underused: Computers in the Classroom*. Cambridge, MA: Harvard University Press, 2001.  
[22] P. J. Sadalage and M. Fowler, *NoSQL Distilled: A Brief Guide to the Emerging World of Polyglot Persistence*. Addison-Wesley Professional, 2012.
