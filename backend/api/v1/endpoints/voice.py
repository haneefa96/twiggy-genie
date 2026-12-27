"""Authenticated backend endpoints for Sarvam voice services."""
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status

from backend.dependencies import get_current_user_from_header
from backend.rate_limiter import check_rate_limit
from backend.services.sarvam_voice_service import SarvamVoiceService
from backend.schemas import VoiceSynthesisRequest


router = APIRouter(prefix="/api/voice", tags=["voice"])


@router.post("/transcribe")
async def transcribe_voice(
    file: UploadFile = File(...),
    mode: str = Form("codemix"),
    current_user=Depends(get_current_user_from_header),
):
    if not check_rate_limit(current_user.id, "voice"):
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="Voice request limit exceeded")
    if mode not in {"transcribe", "translate", "verbatim", "translit", "codemix"}:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid transcription mode")
    try:
        audio = await file.read()
        return SarvamVoiceService.transcribe(
            audio,
            file.filename or "voice.webm",
            file.content_type,
            mode,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))


@router.post("/synthesize")
def synthesize_voice(
    payload: VoiceSynthesisRequest,
    current_user=Depends(get_current_user_from_header),
):
    if not check_rate_limit(current_user.id, "voice"):
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="Voice request limit exceeded")
    try:
        return SarvamVoiceService.synthesize(
            payload.text,
            payload.language_code,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))
