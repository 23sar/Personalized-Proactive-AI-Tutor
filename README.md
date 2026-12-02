# Personalized Proactive AI Tutor (`MP/1`)

**Team:** Sarthak Singh (`2023CSB055`) & Mohit (`2023CSB096`)  
**Supervisor:** Prof. MH (`manas.cs@faculty.iiests.ac.in`), Dept. of CST, IIEST Shibpur  

---

## Project Documents
- [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md) — End-to-end 5-tier architecture & 6-phase engineering roadmap
- [MAJOR_PROJECT_REPORT.md](MAJOR_PROJECT_REPORT.md) & [MAJOR_PROJECT_REPORT.tex](MAJOR_PROJECT_REPORT.tex) — Research-style MP/1 report

---

## Quick Start (Hybrid Local Demo)

### 1. Database (`PostgreSQL + pgvector` via Docker, or built-in SQLite dev fallback)
If Docker Desktop is installed:
```powershell
docker compose up -d postgres
```
Then uncomment `DATABASE_URL=postgresql+psycopg://tutor:tutor_dev_pass@localhost:5432/ai_tutor` in `backend/.env`.
*(If Docker isn't installed yet, the backend defaults automatically to `backend/storage/tutor_dev.db`.)*

### 2. Seed Demo Data (Optional 1-Command Setup)
```powershell
backend\.venv\Scripts\python.exe backend\scripts\seed_demo.py
```
Demo accounts created:
- **Admin:** `admin@iiests.ac.in` / `admin123`
- **Teacher:** `teacher@iiests.ac.in` / `teacher123`
- **Student:** `student@iiests.ac.in` / `student123`

### 3. Run Backend (`FastAPI` in native Python `.venv`)
```powershell
backend\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --reload --port 8000
```
Run full test suite:
```powershell
backend\.venv\Scripts\python.exe -m pytest backend\tests -v
```

### 4. Run Frontend (`React + Vite`)
```powershell
npm --prefix frontend run dev
```
Open `http://localhost:5173`.
