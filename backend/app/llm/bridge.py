"""Swappable LLM pedagogical bridge: strictly grounded in retrieved RAG chunks."""

from abc import ABC, abstractmethod
import httpx

from app.config import settings


class LLMBridge(ABC):
    """Abstract interface ensuring LLMs act purely as a grounded bridge over RAG chunks."""

    @abstractmethod
    def generate_socratic_reply(
        self,
        *,
        student_message: str,
        policy_action: str,
        rag_hits: list[dict],
        preferred_language: str = "en",
        explanation_style: str = "standard",
        avoid_answer: str | None = None,
    ) -> str:
        """Produce a grounded Socratic response citing only `rag_hits`."""


class MockGroundedLLM(LLMBridge):
    """Deterministic zero-cost grounded responder for local demos and automated tests."""

    def generate_socratic_reply(
        self,
        *,
        student_message: str,
        policy_action: str,
        rag_hits: list[dict],
        preferred_language: str = "en",
        explanation_style: str = "standard",
        avoid_answer: str | None = None,
    ) -> str:
        if not rag_hits:
            return (
                "I could not find evidence for that in your approved course PDFs or allowlisted URLs. "
                "Could you point me to the specific topic or ask your instructor to add a reference?"
            )

        top = rag_hits[0]
        cite = f"[{top['source_title']}" + (f", p. {top['page_number']}]" if top.get("page_number") else "]")
        snippet = top["content"][:220].strip()

        if policy_action == "PROACTIVE_VOICE_CHECKIN":
            return (
                f"Hey, I noticed you paused on {top['source_title']}. "
                f"Look at this key idea from {cite}: \"{snippet}\" — what part feels tricky right now?"
            )
        if policy_action == "SMART_RECAP":
            return (
                f"Quick refresher from {cite}: {snippet}. "
                "With that reminder in mind, how would you apply it to your current question?"
            )
        if policy_action == "GENTLE_NUDGE":
            return (
                f"Double-check the exact wording of the problem against {cite}. "
                "Did you overlook a condition or boundary case?"
            )
        if policy_action == "STEP_DOWN_DIFFICULTY":
            return (
                f"Let's break this into a smaller step using {cite}: \"{snippet}\". "
                "Start by identifying the main input or base condition—what do you think comes first?"
            )

        return (
            f"Based on {cite} (\"{snippet}\"), let's reason step-by-step instead of jumping to the answer: "
            "which concept from this excerpt connects directly to what you just asked?"
        )


class GeminiGroundedLLM(LLMBridge):
    """Google Gemini API bridge enforcing strict course-chunk grounding and Socratic rules."""

    def __init__(self, api_key: str, model: str) -> None:
        self.api_key = api_key
        self.model = model

    def generate_socratic_reply(
        self,
        *,
        student_message: str,
        policy_action: str,
        rag_hits: list[dict],
        preferred_language: str = "en",
        explanation_style: str = "standard",
        avoid_answer: str | None = None,
    ) -> str:
        if not rag_hits:
            return (
                "This topic is not covered in the approved course PDFs or allowlisted reference URLs. "
                "Please review the available Micro-Lessons or ask your teacher to add source material."
            )

        context_lines = []
        for idx, hit in enumerate(rag_hits, start=1):
            loc = f"p. {hit['page_number']}" if hit.get("page_number") else (hit.get("source_url") or "approved URL")
            context_lines.append(f"[{idx}] {hit['source_title']} ({loc}): {hit['content']}")
        context_block = "\n".join(context_lines)

        system_instruction = (
            "You are a Personalized Proactive AI Tutor acting STRICTLY as a pedagogical bridge over the provided "
            "course sources. Rules:\n"
            "1. Use ONLY facts present in the CONTEXT SOURCES below. If insufficient, state that clearly.\n"
            "2. NEVER state the final answer or full solution directly; guide the student with Socratic questions.\n"
            f"3. Apply pedagogical policy: {policy_action}. Style: {explanation_style}. Language: {preferred_language}.\n"
            "4. Cite source titles/pages inline."
        )
        if avoid_answer:
            system_instruction += f"\n5. Do NOT reveal or repeat the exact answer key: '{avoid_answer}'."

        prompt = f"CONTEXT SOURCES:\n{context_block}\n\nSTUDENT INPUT:\n{student_message}"
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent?key={self.api_key}"
        payload = {
            "systemInstruction": {"parts": [{"text": system_instruction}]},
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0.3, "maxOutputTokens": 320},
        }
        with httpx.Client(timeout=15.0) as client:
            resp = client.post(url, json=payload)
            resp.raise_for_status()
            data = resp.json()
        candidates = data.get("candidates", [])
        if not candidates:
            return MockGroundedLLM().generate_socratic_reply(
                student_message=student_message,
                policy_action=policy_action,
                rag_hits=rag_hits,
            )
        parts = candidates[0].get("content", {}).get("parts", [])
        return "".join(p.get("text", "") for p in parts).strip()


def get_llm_bridge() -> LLMBridge:
    """Return configured LLM bridge, falling back safely to MockGroundedLLM if key is absent."""
    if settings.llm_provider.lower() == "gemini" and settings.gemini_api_key.strip():
        return GeminiGroundedLLM(api_key=settings.gemini_api_key.strip(), model=settings.gemini_model)
    return MockGroundedLLM()
