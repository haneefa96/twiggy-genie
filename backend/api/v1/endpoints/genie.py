"""Authenticated LangGraph Genie chat endpoints."""
import json
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse

from backend.dependencies import get_current_user_from_header
from backend.genie.agent import claim_conversation, run_agent_stream, run_agent_turn
from backend.rate_limiter import check_rate_limit
from backend.schemas import GenieChatRequest, GenieChatResponse

router = APIRouter(prefix="/api/genie", tags=["genie"])


@router.post("/chat", response_model=GenieChatResponse)
async def chat(
    payload: GenieChatRequest,
    current_user=Depends(get_current_user_from_header),
):
    """Run one authenticated, multi-turn agent interaction."""
    if not check_rate_limit(current_user.id, "genie"):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Genie request limit exceeded. Please try again later.",
        )

    conversation_id = payload.conversation_id or str(uuid4())
    if not claim_conversation(conversation_id, current_user.id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Conversation does not belong to this user.",
        )

    profile = current_user.profile
    if profile is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Profile not found")

    profile_data = {
        "diet": profile.diet,
        "allergens": profile.allergens or [],
        "city": profile.city,
        "budget_paise": profile.budget_paise,
    }
    try:
        result = await run_agent_turn(
            current_user.id,
            profile_data,
            conversation_id,
            payload.message,
        )
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    return GenieChatResponse.model_validate(result)


@router.post("/chat/stream")
async def chat_stream(
    payload: GenieChatRequest,
    current_user=Depends(get_current_user_from_header),
):
    """Stream real LangGraph status, tool and token events."""
    if not check_rate_limit(current_user.id, "genie"):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Genie request limit exceeded. Please try again later.",
        )

    conversation_id = payload.conversation_id or str(uuid4())
    if not claim_conversation(conversation_id, current_user.id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Conversation does not belong to this user.",
        )
    if current_user.profile is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Profile not found")

    profile = current_user.profile
    profile_data = {
        "diet": profile.diet,
        "allergens": profile.allergens or [],
        "city": profile.city,
        "budget_paise": profile.budget_paise,
    }

    async def event_stream():
        try:
            async for event in run_agent_stream(
                current_user.id,
                profile_data,
                conversation_id,
                payload.message,
            ):
                yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
        except RuntimeError as exc:
            yield f"data: {json.dumps({'type': 'error', 'message': str(exc)}, ensure_ascii=False)}\n\n"
        except ValueError as exc:
            yield f"data: {json.dumps({'type': 'error', 'message': str(exc)}, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
