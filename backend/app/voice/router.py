"""Voice cloning reference upload, preference assignment, and TTS synthesis routes."""

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.auth.security import get_current_user
from app.db.models import Course, User, VoiceProfile
from app.db.session import get_db
from app.storage.local import storage
from app.voice.providers import get_voice_provider

router = APIRouter(prefix="/api/voice", tags=["voice-cloning"])


class SynthesizeRequest(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    voice_profile_id: str | None = None
    course_id: str | None = None
    language: str = "en"


class AssignCourseVoiceRequest(BaseModel):
    voice_profile_id: str


@router.post("/profiles/{voice_id}/sample")
async def upload_voice_sample(
    voice_id: str,
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    vp = db.get(VoiceProfile, voice_id)
    if vp is None:
        raise HTTPException(status_code=404, detail="Voice profile not found")
    if current_user.role == "student" and vp.owner_id != current_user.id:
        raise HTTPException(status_code=403, detail="Cannot modify another user's voice profile")

    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="Uploaded audio sample is empty")
    key = storage.save_bytes(f"voices/{vp.id}", file.filename or "sample.wav", raw)
    vp.ref_audio_key = key
    db.commit()
    return {"voice_profile_id": vp.id, "ref_audio_key": key, "has_ref_audio": True}


@router.post("/courses/{course_id}/default-voice")
def set_course_default_voice(
    course_id: str,
    payload: AssignCourseVoiceRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    if current_user.role not in {"teacher", "admin"}:
        raise HTTPException(status_code=403, detail="Only teachers or admins can set the course default voice")
    course = db.get(Course, course_id)
    if course is None:
        raise HTTPException(status_code=404, detail="Course not found")
    vp = db.get(VoiceProfile, payload.voice_profile_id)
    if vp is None:
        raise HTTPException(status_code=404, detail="Voice profile not found")
    course.default_voice_id = vp.id
    db.commit()
    return {"course_id": course.id, "default_voice_id": vp.id}


@router.post("/synthesize")
def synthesize_speech(
    payload: SynthesizeRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    chosen_id = payload.voice_profile_id or current_user.preferred_voice_id
    if not chosen_id and payload.course_id:
        course = db.get(Course, payload.course_id)
        if course:
            chosen_id = course.default_voice_id

    vp = db.get(VoiceProfile, chosen_id) if chosen_id else None
    provider_name = vp.provider if vp else "browser"
    ref_bytes = storage.read_bytes(vp.ref_audio_key) if (vp and vp.ref_audio_key) else None

    provider = get_voice_provider(provider_name)
    audio_bytes, mime_type = provider.synthesize(
        text=payload.text,
        ref_audio_bytes=ref_bytes,
        external_voice_id=vp.external_voice_id if vp else None,
        language=payload.language or current_user.preferred_language,
    )
    return Response(
        content=audio_bytes,
        media_type=mime_type,
        headers={"X-Voice-Provider": provider.name},
    )
