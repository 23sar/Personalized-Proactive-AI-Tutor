# Personalized Proactive AI Tutor (`MP/1`)

**Team:** Sarthak Singh (`2023CSB055`) & Mohit (`2023CSB096`)  
**Supervisor:** Prof. Manas Hira (`manas.cs@faculty.iiests.ac.in`), Dept. of CST, IIEST Shibpur  

---

## Project Documents & Assets
- [Major_Project_Proposal_Report_Personalized_Proactive_AI_Tutor.docx](Major_Project_Proposal_Report_Personalized_Proactive_AI_Tutor.docx) — Audio-compliant MP/1 Major Project Proposal Report (`.docx`, IIEST Shibpur format, zero code, 2022–2026 survey, baseline comparison & block diagrams)
- [MAJOR_PROJECT_REPORT.md](MAJOR_PROJECT_REPORT.md) & [MAJOR_PROJECT_REPORT.tex](MAJOR_PROJECT_REPORT.tex) — Research-paper-format MP/1 report (Markdown & IEEE LaTeX)
- [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md) — End-to-end 5-tier architecture & 6-phase engineering blueprint
- [Resources/](Resources/) — All cited 2022–2026 research papers ([Resources/papers/](Resources/papers/)), architecture diagrams ([Resources/diagrams/](Resources/diagrams/)), flowchart, and presentation decks

---

## Architecture Highlights
- **Revision-First Entry Gate:** Mixed-format warm-up quiz (`MCQ`, `Short Answer`, `One-Word`, `Yes/No`) backed by **Hybrid Bayesian Knowledge Tracing (BKT)** and **Exponential Forgetting Decay**.
- **Dual-Level Course Grounding:** **Micro-Lesson Cards** + **Hybrid Search (`pgvector`/vector + keyword RRF)** over instructor PDFs and teacher-allowlisted URLs, verifiable via an on-demand **"View Original Page" Modal**.
- **Strict Pedagogical Bridge & FSM Guardrails:** Swappable LLM adapter (`mock` or `gemini`) constrained to retrieved chunks with programmatic answer-leak suppression and a 45 s proactive check-in cooldown.
- **Privacy-First Sensing & Two-Way Voice:** 4 s DOM friction micro-batches + client-side camera attention flags (zero raw video stored) paired with configurable **OpenVoice / MiniMax / Gemini TTS / Browser Speech** profiles.
- **Teacher Live Console & Admin RBAC:** Live classroom heatmap, explainable `"Why flagged?"` insights, AI pause/resume, direct messaging, forced revision, mastery/difficulty overrides, and 3-arm MP/2 evaluation metrics.

---

## Repository Structure

```text
AI TUTOR/
├── .env.example                 # Docker PostgreSQL / Redis environment template
├── .gitignore                   # Git ignore rules (secrets, venv, node_modules, local DB)
├── docker-compose.yml           # PostgreSQL + pgvector (+ optional Redis) containers
├── backend/                     # FastAPI, BKT/Forgetting, Hybrid RAG, FSM, Voice & Evaluation API
│   ├── .env.example             # Backend environment template (DB, JWT, Gemini, OpenVoice/MiniMax)
│   ├── app/                     # Modular routers & services
│   ├── scripts/seed_demo.py     # One-command demo user & CS401 course seeder
│   └── tests/                   # End-to-end pytest suite
├── frontend/                    # React + Vite + TypeScript UI (Split/Full-Screen, Light/Dark)
└── Resources/                   # 14 cited survey PDFs (papers/), architectural block diagrams (diagrams/), decks & workflow
```

---

## Quick Start (Hybrid Local Demo)

### 1. Environment Setup
Copy the templates before customizing secrets or external keys:
```powershell
Copy-Item .env.example .env
Copy-Item backend\.env.example backend\.env
```

Install dependencies:
```powershell
python -m venv backend\.venv
backend\.venv\Scripts\pip.exe install -r backend\requirements.txt
npm --prefix frontend install
```

### 2. Database (`PostgreSQL + pgvector` via Docker, or built-in SQLite dev fallback)
If Docker Desktop is installed:
```powershell
docker compose up -d postgres
```
Then set `DATABASE_URL=postgresql+psycopg://tutor:tutor_dev_pass@localhost:5432/ai_tutor` in `backend/.env`.  
*(If Docker isn't running, the backend automatically defaults to SQLite at `backend/storage/tutor_dev.db`.)*

### 3. Seed Demo Data (One-Command Setup)
```powershell
backend\.venv\Scripts\python.exe backend\scripts\seed_demo.py
```
Demo accounts created alongside course **`CS401`**:
- **Admin:** `admin@iiests.ac.in` / `admin123` (`System Admin`)
- **Teacher:** `teacher@iiests.ac.in` / `teacher123` (`Prof. Manas Hira`)
- **Student:** `student@iiests.ac.in` / `student123` (`Sarthak Singh`)

### 4. Run Backend (`FastAPI`) & Tests
```powershell
backend\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --reload --port 8000
```
Run the full automated backend test suite:
```powershell
backend\.venv\Scripts\python.exe -m pytest backend\tests -v
```

### 5. Run Frontend (`React + Vite`)
```powershell
npm --prefix frontend run dev
```
Open `http://localhost:5173`.
