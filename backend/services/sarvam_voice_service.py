"""Backend-only Sarvam speech-to-text and text-to-speech integration."""
import os
from io import BytesIO
from typing import Optional

from sarvamai import SarvamAI


class SarvamVoiceService:
    @staticmethod
    def _client() -> SarvamAI:
        api_key = os.getenv("SARVAM_API_KEY")
        if not api_key:
            raise RuntimeError("SARVAM_API_KEY is not configured")
        return SarvamAI(api_subscription_key=api_key)

    @staticmethod
    def transcribe(
        audio: bytes,
        filename: str,
        content_type: Optional[str] = None,
        mode: str = "codemix",
        keyterms: Optional[list[str]] = None,
    ) -> dict:
        if not audio:
            raise ValueError("Audio recording is empty")
        if len(audio) > 2_000_000:
            raise ValueError("Audio recording exceeds the 2 MB local limit")

        response = SarvamVoiceService._client().speech_to_text.transcribe(
            file=(filename or "voice.webm", BytesIO(audio), content_type or "audio/webm"),
            model="saaras:v4",
            mode=mode,
            keyterms=keyterms or [
                "paneer", "dosa", "biryani", "Masala Dosa", "Meghana",
                "Jain", "vegetarian", "non-vegetarian", "allergen", "peanut",
            ],
        )
        transcript = getattr(response, "transcript", None)
        if transcript is None and isinstance(response, dict):
            transcript = response.get("transcript")
        if not isinstance(transcript, str):
            raise RuntimeError("Sarvam STT did not return a transcript")
        return {
            "transcript": transcript,
            "request_id": getattr(response, "request_id", None),
            "mode": mode,
            "model": "saaras:v4",
        }

    @staticmethod
    def synthesize(text: str, language_code: str = "hi-IN") -> dict:
        if not text.strip():
            raise ValueError("Text for speech synthesis is required")
        if len(text) > 2500:
            raise ValueError("Text exceeds the 2,500 character voice limit")
        if language_code not in {"hi-IN", "en-IN", "bn-IN", "kn-IN", "ml-IN", "mr-IN", "od-IN", "pa-IN", "ta-IN", "te-IN", "gu-IN"}:
            raise ValueError("Unsupported voice language")

        response = SarvamVoiceService._client().text_to_speech.convert(
            text=text,
            language_code=language_code,
            model="bulbul:v4-flash",
            speaker="shubh_hi_ecomm" if language_code == "hi-IN" else "ishita_en_customer",
            output_audio_codec="wav",
            speech_sample_rate=22050,
        )
        audios = getattr(response, "audios", None)
        if not audios:
            raise RuntimeError("Sarvam TTS did not return audio")
        return {
            "audio_base64": audios[0],
            "mime_type": "audio/wav",
            "request_id": getattr(response, "request_id", None),
            "model": "bulbul:v4-flash",
        }
