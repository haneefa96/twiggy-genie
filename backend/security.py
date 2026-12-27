"""
Security utilities for password hashing, token generation, and validation.
"""
import secrets
import hashlib
from datetime import datetime, timedelta, timezone
from typing import Optional

from passlib.context import CryptContext
from .config import SECRET_KEY, ARGON2_TIME_COST, ARGON2_MEMORY_COST, ARGON2_PARALLELISM, ARGON2_HASH_LENGTH

# Password hashing configuration
pwd_context = CryptContext(
    schemes=["argon2"],
    deprecated="auto",
    argon2__time_cost=ARGON2_TIME_COST,
    argon2__memory_cost=ARGON2_MEMORY_COST,
    argon2__parallelism=ARGON2_PARALLELISM,
    argon2__hash_len=ARGON2_HASH_LENGTH,
)


def hash_password(password: str) -> str:
    """
    Hash a plaintext password using Argon2id.

    Args:
        password: Plaintext password

    Returns:
        Argon2id hash string
    """
    return pwd_context.hash(password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    """
    Verify a plaintext password against an Argon2id hash.

    Args:
        plain_password: Plaintext password to verify
        password_hash: Argon2id hash to check against

    Returns:
        True if password matches, False otherwise
    """
    return pwd_context.verify(plain_password, password_hash)


def generate_token() -> str:
    """
    Generate a cryptographically secure random token.

    Returns:
        Opaque token string (256 bits = 64 hex characters)
    """
    return secrets.token_hex(32)  # 32 bytes = 256 bits


def hash_token(token: str) -> str:
    """
    Hash a token for storage in database.

    Args:
        token: Plaintext token

    Returns:
        SHA-256 hash of token (hex string)
    """
    return hashlib.sha256(token.encode()).hexdigest()


def verify_token_hash(token: str, token_hash: str) -> bool:
    """
    Verify a plaintext token against its hash.

    Args:
        token: Plaintext token
        token_hash: SHA-256 hash to check against

    Returns:
        True if token matches hash, False otherwise
    """
    return hash_token(token) == token_hash


def get_utc_now() -> datetime:
    """Get current UTC time with timezone info."""
    return datetime.now(timezone.utc)


def get_token_expiry(minutes: int = 60) -> datetime:
    """
    Calculate token expiry time.

    Args:
        minutes: Number of minutes from now

    Returns:
        Expiry datetime in UTC
    """
    return get_utc_now() + timedelta(minutes=minutes)


def is_token_expired(expires_at: Optional[datetime]) -> bool:
    """
    Check if a token has expired.

    Args:
        expires_at: Token expiry datetime (None means never expires)

    Returns:
        True if expired, False if still valid
    """
    if expires_at is None:
        return False  # No expiry means never expires
    return get_utc_now() > expires_at
