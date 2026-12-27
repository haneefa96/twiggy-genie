"""
FastAPI dependencies for authentication and database.
"""
from typing import NamedTuple

from fastapi import Depends, HTTPException, status
from sqlalchemy.orm import Session
from sqlalchemy import text

from .database.models import (
    APIToken,
    BootstrapSessionLocal,
    SessionLocal,
    User,
    set_rls_user,
    clear_rls_user,
)
from .config import RLS_AUTH_ENABLED
from .security import verify_token_hash, is_token_expired, hash_token, get_utc_now
from datetime import timezone
from .services.user_service import TokenService


def get_db() -> Session:
    """Get database session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        try:
            clear_rls_user(db)
        finally:
            db.close()


def get_current_user(
    authorization: str = None,
    db: Session = Depends(get_db)
) -> User:
    """
    Get current authenticated user from bearer token.

    Expected header format: Authorization: Bearer <token>
    """
    if not authorization:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing authorization header"
        )

    # Parse bearer token
    parts = authorization.split()
    if len(parts) != 2 or parts[0].lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authorization header format"
        )

    token = parts[1]

    # Verify token
    user, db_token, is_valid = TokenService.verify_token(db, token)

    if not is_valid or not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token"
        )

    return user


# Note: For web endpoints, we'll use FastAPI's HTTPBearer
from fastapi.security import HTTPBearer
from fastapi.security.http import HTTPAuthorizationCredentials

security = HTTPBearer()


class AuthenticatedUser(NamedTuple):
    user: User
    api_token: APIToken


async def get_current_auth_from_header(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db)
) -> AuthenticatedUser:
    """Get the authenticated user and the bearer token that authenticated them."""
    token = credentials.credentials
    if RLS_AUTH_ENABLED:
        token_hash = hash_token(token)
        bootstrap = BootstrapSessionLocal()
        try:
            row = bootstrap.execute(
                text(
                    "SELECT * FROM public.auth_bearer_lookup("
                    ":token_hash"
                    ")"
                ),
                {"token_hash": token_hash},
            ).mappings().first()
        finally:
            bootstrap.close()

        if not row:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired token",
            )

        if row["revoked_at"] is not None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired token",
            )

        expires_at = row["expires_at"]
        if expires_at is not None:
            if getattr(expires_at, "tzinfo", None) is None:
                expires_at = expires_at.replace(tzinfo=timezone.utc)
            if get_utc_now() > expires_at:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Invalid or expired token",
                )

        set_rls_user(db, row["user_id"])
        user = db.query(User).filter(User.id == row["user_id"]).first()
        db_token = db.query(APIToken).filter(
            APIToken.id == row["api_token_id"]
        ).first()
        if not user or not db_token:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired token",
            )
        return AuthenticatedUser(user, db_token)

    user, db_token, is_valid = TokenService.verify_token(db, token)

    if not is_valid or not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token"
        )

    return AuthenticatedUser(user, db_token)


async def get_current_user_from_header(
    authenticated: AuthenticatedUser = Depends(get_current_auth_from_header),
) -> User:
    """Get current user from HTTP bearer token header."""
    return authenticated.user
