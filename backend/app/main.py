"""FastAPI application entrypoint for the Personalized Proactive AI Tutor."""

from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.auth.router import router as auth_router
from app.config import settings
from app.courses.router import router as courses_router
from app.db.session import init_db, is_postgres
from app.evaluation.router import router as evaluation_router
from app.pedagogy.router import router as pedagogy_router
from app.teacher.router import router as teacher_router
from app.voice.router import router as voice_router


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(courses_router)
app.include_router(pedagogy_router)
app.include_router(teacher_router)
app.include_router(voice_router)
app.include_router(evaluation_router)


@app.get("/api/health")
def health_check() -> dict:
    return {
        "status": "ok",
        "version": settings.app_version,
        "database_dialect": "postgresql+pgvector" if is_postgres() else "sqlite-dev",
    }
