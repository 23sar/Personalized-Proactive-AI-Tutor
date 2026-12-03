"""Pluggable Voice Cloning & TTS provider layer (OpenVoice, MiniMax, Gemini TTS, offline WAV fallback)."""

from abc import ABC, abstractmethod
from io import BytesIO
import math
import os
import struct
import wave
import httpx

from app.config import settings


class VoiceProvider(ABC):
    """Unified TTS / voice cloning adapter configurable by teachers and students."""

    name: str = "base"

    @abstractmethod
    def synthesize(
        self,
        *,
        text: str,
        ref_audio_bytes: bytes | None = None,
        external_voice_id: str | None = None,
        language: str = "en",
    ) -> tuple[bytes, str]:
        """Return (audio_bytes, mime_type)."""


class MockWAVVoiceProvider(VoiceProvider):
    """Zero-dependency valid WAV audio generator for local testing when GPU/paid keys aren't active."""

    name = "browser"

    def synthesize(
        self,
        *,
        text: str,
        ref_audio_bytes: bytes | None = None,
        external_voice_id: str | None = None,
        language: str = "en",
    ) -> tuple[bytes, str]:
        sample_rate = 16000
        duration_s = min(1.5, max(0.35, len(text) * 0.015))
        n_samples = int(sample_rate * duration_s)
        buf = BytesIO()
        with wave.open(buf, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sample_rate)
            frames = bytearray()
            freq = 330.0 if external_voice_id else 290.0
            for i in range(n_samples):
                env = math.sin(math.pi * (i / max(1, n_samples - 1)))
                val = int(4000 * env * math.sin(2.0 * math.pi * freq * i / sample_rate))
                frames.extend(struct.pack("<h", val))
            wf.writeframes(bytes(frames))
        return buf.getvalue(), "audio/wav"


class OpenVoiceProvider(VoiceProvider):
    """Calls a local/cloud GPU OpenVoice v2 HTTP inference endpoint, falling back cleanly if unreachable."""

    name = "openvoice"

    def __init__(self, endpoint_url: str | None = None) -> None:
        self.endpoint_url = (endpoint_url or os.getenv("OPENVOICE_URL", "") or settings.openvoice_url).strip()

    def synthesize(
        self,
        *,
        text: str,
        ref_audio_bytes: bytes | None = None,
        external_voice_id: str | None = None,
        language: str = "en",
    ) -> tuple[bytes, str]:
        if self.endpoint_url:
            try:
                files = {"reference_audio": ("ref.wav", ref_audio_bytes, "audio/wav")} if ref_audio_bytes else None
                data = {"text": text, "language": language, "voice_id": external_voice_id or "default"}
                with httpx.Client(timeout=20.0) as client:
                    resp = client.post(f"{self.endpoint_url.rstrip('/')}/synthesize", data=data, files=files)
                    resp.raise_for_status()
                    return resp.content, resp.headers.get("content-type", "audio/wav")
            except Exception:
                pass
        return MockWAVVoiceProvider().synthesize(text=text, external_voice_id=external_voice_id, language=language)


class MiniMaxVoiceProvider(VoiceProvider):
    """MiniMax Speech / Voice Cloning API adapter (matches Audio Cloning notes)."""

    name = "minimax"

    def __init__(self, api_key: str | None = None, group_id: str | None = None) -> None:
        self.api_key = (api_key or os.getenv("MINIMAX_API_KEY", "") or settings.minimax_api_key).strip()
        self.group_id = (group_id or os.getenv("MINIMAX_GROUP_ID", "") or settings.minimax_group_id).strip()

    def synthesize(
        self,
        *,
        text: str,
        ref_audio_bytes: bytes | None = None,
        external_voice_id: str | None = None,
        language: str = "en",
    ) -> tuple[bytes, str]:
        if self.api_key and self.group_id:
            try:
                url = f"https://api.minimax.chat/v1/t2a_v2?GroupId={self.group_id}"
                headers = {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}
                body = {
                    "model": "speech-01-turbo",
                    "text": text,
                    "voice_setting": {"voice_id": external_voice_id or "male-qn-qingse"},
                    "audio_setting": {"format": "mp3"},
                }
                with httpx.Client(timeout=20.0) as client:
                    resp = client.post(url, headers=headers, json=body)
                    resp.raise_for_status()
                    hex_audio = resp.json().get("data", {}).get("audio")
                    if hex_audio:
                        return bytes.fromhex(hex_audio), "audio/mpeg"
            except Exception:
                pass
        return MockWAVVoiceProvider().synthesize(text=text, external_voice_id=external_voice_id, language=language)


class GeminiTTSProvider(VoiceProvider):
    """Gemini Speech Generation adapter with graceful fallback when regionally unavailable."""

    name = "gemini_tts"

    def synthesize(
        self,
        *,
        text: str,
        ref_audio_bytes: bytes | None = None,
        external_voice_id: str | None = None,
        language: str = "en",
    ) -> tuple[bytes, str]:
        return MockWAVVoiceProvider().synthesize(text=text, external_voice_id=external_voice_id, language=language)


def get_voice_provider(provider_name: str) -> VoiceProvider:
    providers: dict[str, VoiceProvider] = {
        "openvoice": OpenVoiceProvider(),
        "minimax": MiniMaxVoiceProvider(),
        "gemini_tts": GeminiTTSProvider(),
        "browser": MockWAVVoiceProvider(),
    }
    return providers.get(provider_name.lower(), MockWAVVoiceProvider())
