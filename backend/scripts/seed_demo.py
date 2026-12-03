"""One-command demo seed script creating Admin, Teacher, Student, Course, Micro-Lessons, Questions, and Voice Profile."""

from pathlib import Path
import sys

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from sqlalchemy import select

from app.auth.security import hash_password
from app.db.models import Concept, Course, Enrollment, Question, User, VoiceProfile
from app.db.session import SessionLocal, init_db
from app.kb.ingest import ingest_approved_url


def seed() -> None:
    init_db()
    with SessionLocal() as db:
        if db.scalar(select(User.id).limit(1)) is not None:
            print("Database already contains users; skipping seed.")
            return

        admin = User(
            name="System Admin",
            email="admin@iiests.ac.in",
            password_hash=hash_password("admin123"),
            role="admin",
        )
        teacher = User(
            name="Prof. Manas Hira",
            email="teacher@iiests.ac.in",
            password_hash=hash_password("teacher123"),
            role="teacher",
        )
        student = User(
            name="Sarthak Singh",
            email="student@iiests.ac.in",
            password_hash=hash_password("student123"),
            role="student",
        )
        db.add_all([admin, teacher, student])
        db.flush()

        vp = VoiceProfile(
            owner_id=teacher.id,
            owner_role="teacher",
            name="Prof. Manas Hira Cloned Voice (OpenVoice)",
            provider="openvoice",
        )
        db.add(vp)
        db.flush()

        course = Course(
            code="CS401",
            title="Artificial Intelligence & Cognitive Tutoring",
            description="Demo course grounded in Knowledge-Based AI & Dynamic Programming materials.",
            teacher_id=teacher.id,
            default_voice_id=vp.id,
        )
        db.add(course)
        db.flush()

        db.add(Enrollment(course_id=course.id, student_id=student.id))

        c1 = Concept(course_id=course.id, name="Dynamic Programming & Memoization", description="Overlapping subproblems and caching.")
        c2 = Concept(course_id=course.id, name="Bayesian Knowledge Tracing", description="Mastery probability estimation.")
        db.add_all([c1, c2])
        db.flush()

        ingest_approved_url(
            db,
            course_id=course.id,
            url="https://www.geeksforgeeks.org/dynamic-programming/",
            added_by=teacher.id,
            title_override="Dynamic Programming & Memoization",
            raw_text_override=(
                "Dynamic Programming solves complex problems by breaking them into simpler overlapping subproblems "
                "and storing their results so each subproblem is solved only once. Top-down caching is called Memoization, "
                "whereas bottom-up iterative filling is called Tabulation."
            ),
        )
        ingest_approved_url(
            db,
            course_id=course.id,
            url="https://en.wikipedia.org/wiki/Bayesian_knowledge_tracing",
            added_by=teacher.id,
            title_override="Bayesian Knowledge Tracing (BKT)",
            raw_text_override=(
                "Bayesian Knowledge Tracing is a Hidden Markov Model used in Intelligent Tutoring Systems to estimate "
                "a student's latent mastery probability P(Lt) across concepts using guess, slip, and learning transition rates."
            ),
        )

        questions = [
            Question(
                course_id=course.id,
                concept_id=c1.id,
                source_type="prof_bank",
                format="one_word",
                difficulty=2,
                prompt="What is the top-down caching technique in Dynamic Programming called?",
                options=[],
                answer_key="Memoization",
                explanation="Memoization caches recursive subproblem results top-down.",
                created_by=teacher.id,
            ),
            Question(
                course_id=course.id,
                concept_id=c1.id,
                source_type="prof_bank",
                format="mcq",
                difficulty=2,
                prompt="Which two properties signal that a problem fits Dynamic Programming?",
                options=[
                    "Overlapping subproblems & Optimal substructure",
                    "Randomness & Greedy choice only",
                    "Fixed array size & Single recursion",
                    "Unsorted input & Linear scan",
                ],
                answer_key="Overlapping subproblems & Optimal substructure",
                explanation="DP requires both overlapping subproblems and optimal substructure.",
                created_by=teacher.id,
            ),
            Question(
                course_id=course.id,
                concept_id=c2.id,
                source_type="prof_bank",
                format="yes_no",
                difficulty=1,
                prompt="True or False (Yes/No): Does BKT account for the possibility that a student guesses correctly by luck?",
                options=["Yes", "No"],
                answer_key="Yes",
                explanation="BKT explicitly models guess probability P(G) and slip probability P(S).",
                created_by=teacher.id,
            ),
        ]
        db.add_all(questions)
        db.commit()
        print("Seeded demo accounts (admin@iiests.ac.in / teacher@iiests.ac.in / student@iiests.ac.in) and CS401!")


if __name__ == "__main__":
    seed()
