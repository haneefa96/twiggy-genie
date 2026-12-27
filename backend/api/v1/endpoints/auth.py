"""
Authentication and user management endpoints.
"""
from fastapi import APIRouter, Depends, HTTPException, status, Request
from sqlalchemy.orm import Session
import uuid

from backend.schemas import (
    UserSignupRequest, UserLoginRequest, UserResponse,
    UserProfileRequest, UserProfileResponse,
    APITokenCreateRequest, APITokenResponse, APITokenListResponse,
    EvalTokenRequest, EvalTokenResponse
)
from backend.services.user_service import UserService, TokenService
from backend.dependencies import get_db, get_current_user_from_header
from backend.security import generate_token, hash_token, get_token_expiry, get_utc_now
from backend.config import EVAL_TOKEN_EXPIRE_MINUTES, EVAL_TOKEN_RATE_LIMIT_REQUESTS, EVAL_TOKEN_RATE_LIMIT_WINDOW_SECONDS
from backend.rate_limiter import check_rate_limit, get_rate_limit_info
from backend.database.models import APIToken, PreferenceMemory

router = APIRouter(prefix="/api", tags=["auth"])


# ============================================================================
# Authentication Endpoints
# ============================================================================

@router.post("/auth/signup", response_model=UserResponse)
def signup(request: UserSignupRequest, http_request: Request, db: Session = Depends(get_db)):
    """Register a new user."""
    # Rate limiting
    client_ip = http_request.client.host
    if not check_rate_limit(client_ip, "auth"):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many signup attempts. Please try again later."
        )

    try:
        user = UserService.create_user(db, request)
        return UserResponse.model_validate(user)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e))
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Registration failed")


@router.post("/auth/login", response_model=APITokenResponse)
def login(request: UserLoginRequest, http_request: Request, db: Session = Depends(get_db)):
    """Login and get API token."""
    # Rate limiting
    client_ip = http_request.client.host
    if not check_rate_limit(client_ip, "auth"):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many login attempts. Please try again later."
        )

    user = UserService.authenticate_user(db, request.email, request.password)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password"
        )

    # Create token
    plaintext_token, db_token = TokenService.create_token(
        db,
        user.id,
        APITokenCreateRequest(requires_approval=False)
    )

    return APITokenResponse(
        id=db_token.id,
        token=plaintext_token,
        requires_approval=db_token.requires_approval,
        expires_at=db_token.expires_at,
        created_at=db_token.created_at
    )


@router.post("/auth/logout")
def logout(
    current_user = Depends(get_current_user_from_header),
    db: Session = Depends(get_db)
):
    """
    Logout by revoking all user tokens.
    Note: This is optional - tokens expire automatically.
    """
    tokens = TokenService.list_user_tokens(db, current_user.id)
    for token in tokens:
        if token.revoked_at is None:
            token.revoked_at = get_utc_now()
    db.commit()
    return {"message": "Logged out successfully"}


# ============================================================================
# Profile Endpoints
# ============================================================================

@router.get("/profile", response_model=UserProfileResponse)
def get_profile(
    current_user = Depends(get_current_user_from_header),
    db: Session = Depends(get_db)
):
    """Get user profile."""
    profile = UserService.get_user_profile(db, current_user.id)
    if not profile:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Profile not found")
    return UserProfileResponse.model_validate(profile)


@router.put("/profile", response_model=UserProfileResponse)
def update_profile(
    request: UserProfileRequest,
    current_user = Depends(get_current_user_from_header),
    db: Session = Depends(get_db)
):
    """Update user profile."""
    try:
        profile = UserService.update_user_profile(db, current_user.id, request)
        return UserProfileResponse.model_validate(profile)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


# ============================================================================
# API Token Endpoints
# ============================================================================

@router.post("/tokens", response_model=APITokenResponse)
def create_token(
    request: APITokenCreateRequest,
    current_user = Depends(get_current_user_from_header),
    db: Session = Depends(get_db)
):
    """Create a new API token for MCP access."""
    plaintext_token, db_token = TokenService.create_token(db, current_user.id, request)
    return APITokenResponse(
        id=db_token.id,
        token=plaintext_token,
        requires_approval=db_token.requires_approval,
        expires_at=db_token.expires_at,
        created_at=db_token.created_at
    )


@router.get("/tokens", response_model=list[APITokenListResponse])
def list_tokens(
    current_user = Depends(get_current_user_from_header),
    db: Session = Depends(get_db)
):
    """List all API tokens for the current user."""
    tokens = TokenService.list_user_tokens(db, current_user.id)
    return [APITokenListResponse.model_validate(t) for t in tokens]


@router.delete("/tokens/{token_id}")
def revoke_token(
    token_id: str,
    current_user = Depends(get_current_user_from_header),
    db: Session = Depends(get_db)
):
    """Revoke an API token."""
    try:
        token = TokenService.revoke_token(db, token_id, current_user.id)
        return {"message": "Token revoked"}
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


# ============================================================================
# Preference Memory Endpoints
# ============================================================================

@router.get("/profile/preferences/memory")
def get_preference_memory(
    current_user=Depends(get_current_user_from_header),
    db: Session = Depends(get_db),
):
    """Return only the authenticated user's learned preference memory."""
    memories = db.query(PreferenceMemory).filter(
        PreferenceMemory.user_id == current_user.id
    ).all()
    return {
        "memory": [
            {"key": memory.key, "value": memory.value, "source_order_id": memory.source_order_id}
            for memory in memories
        ]
    }


@router.delete("/profile/preferences/memory")
def delete_preference_memory(
    current_user=Depends(get_current_user_from_header),
    db: Session = Depends(get_db),
):
    """Clear the authenticated user's preference memory."""
    deleted = db.query(PreferenceMemory).filter(
        PreferenceMemory.user_id == current_user.id
    ).delete(synchronize_session=False)
    db.commit()
    return {"deleted": deleted}


# ============================================================================
# Evaluation Token Endpoint
# ============================================================================

def get_client_ip(request: Request) -> str:
    """Extract client IP from request."""
    return request.client.host if request.client else "unknown"


@router.post("/eval/token", response_model=EvalTokenResponse)
def create_eval_token(
    request: EvalTokenRequest,
    db: Session = Depends(get_db),
    client_ip: str = Depends(get_client_ip)
):
    """
    Create a temporary evaluation token with a fresh user.

    This endpoint creates a new user with the specified profile
    and returns an API token valid for EVAL_TOKEN_EXPIRE_MINUTES.

    Rate limiting is applied to prevent abuse.
    """
    # Rate limiting check
    if not check_rate_limit(client_ip, "eval_token"):
        rate_info = get_rate_limit_info(client_ip, "eval_token")
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail={
                "message": "Rate limit exceeded",
                "retry_after_seconds": EVAL_TOKEN_RATE_LIMIT_WINDOW_SECONDS,
                "limit": EVAL_TOKEN_RATE_LIMIT_REQUESTS,
                "window_seconds": EVAL_TOKEN_RATE_LIMIT_WINDOW_SECONDS
            }
        )

    try:
        # Create temporary eval user
        user = UserService.create_eval_user(
            db,
            diet=request.diet.value,
            allergens=request.allergens,
            city=request.city,
            budget_paise=request.budget
        )

        # Create token with short expiry
        plaintext_token = generate_token()
        token_hash = hash_token(plaintext_token)

        db_token = APIToken(
            id=str(uuid.uuid4()),
            user_id=user.id,
            token_hash=token_hash,
            requires_approval=False,
            expires_at=get_token_expiry(minutes=EVAL_TOKEN_EXPIRE_MINUTES)
        )
        db.add(db_token)
        db.commit()

        return EvalTokenResponse(
            token=plaintext_token,
            user_id=user.id,
            expires_at=db_token.expires_at
        )
    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create evaluation token"
        )
