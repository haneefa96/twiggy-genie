"""
Rate limiter for API endpoints.
Uses an in-memory sliding window approach.
Note: This is NOT suitable for multi-worker deployments.
For production with multiple workers, use Redis or similar distributed store.
"""
import time
import threading
from collections import deque
from typing import Optional, Dict, Tuple
from fastapi import Request, HTTPException, status
from backend.config import EVAL_TOKEN_RATE_LIMIT_REQUESTS, EVAL_TOKEN_RATE_LIMIT_WINDOW_SECONDS


# Rate limit configurations for different endpoint types
RATE_LIMITS = {
    "eval_token": (EVAL_TOKEN_RATE_LIMIT_REQUESTS, EVAL_TOKEN_RATE_LIMIT_WINDOW_SECONDS),
    "auth": (10, 60),  # 10 requests per minute for signup/login
    "genie": (20, 60),
    "voice": (10, 60),
    "default": (100, 60),  # 100 requests per minute for other endpoints
}

# In-memory rate limit storage (NOT suitable for multi-worker)
_rate_limit_data: Dict[Tuple[str, str], deque] = {}  # (client_ip, endpoint_type) -> deque of timestamps
_lock = threading.Lock()


def _get_current_time_ms() -> int:
    """Get current time in milliseconds."""
    return int(time.time() * 1000)


def check_rate_limit(client_ip: str, endpoint_type: str = "default") -> bool:
    """
    Check if the client IP has exceeded the rate limit for a specific endpoint type.

    Args:
        client_ip: Client IP address
        endpoint_type: Type of endpoint (eval_token, auth, default)

    Returns:
        True if allowed, False if rate limited
    """
    limit, window_seconds = RATE_LIMITS.get(endpoint_type, RATE_LIMITS["default"])
    current_time = _get_current_time_ms()
    window_start = current_time - (window_seconds * 1000)
    key = (client_ip, endpoint_type)

    with _lock:
        if key not in _rate_limit_data:
            _rate_limit_data[key] = deque()

        # Remove old entries outside the window
        while _rate_limit_data[key] and _rate_limit_data[key][0] < window_start:
            _rate_limit_data[key].popleft()

        # Check if limit exceeded
        if len(_rate_limit_data[key]) >= limit:
            return False

        # Add current request
        _rate_limit_data[key].append(current_time)
        return True


def get_rate_limit_info(client_ip: str, endpoint_type: str = "default") -> dict:
    """Get current rate limit status for a client and endpoint type."""
    limit, window_seconds = RATE_LIMITS.get(endpoint_type, RATE_LIMITS["default"])
    current_time = _get_current_time_ms()
    window_start = current_time - (window_seconds * 1000)
    key = (client_ip, endpoint_type)

    with _lock:
        if key not in _rate_limit_data:
            return {
                "limit": limit,
                "window_seconds": window_seconds,
                "remaining": limit,
                "reset_ms": current_time + (window_seconds * 1000),
            }

        # Clean old entries
        while _rate_limit_data[key] and _rate_limit_data[key][0] < window_start:
            _rate_limit_data[key].popleft()

        count = len(_rate_limit_data[key])
        return {
            "limit": limit,
            "window_seconds": window_seconds,
            "remaining": max(0, limit - count),
            "reset_ms": current_time + (window_seconds * 1000),
        }


def clear_rate_limit(client_ip: str, endpoint_type: Optional[str] = None) -> None:
    """Clear rate limit data for a client (for testing)."""
    with _lock:
        if endpoint_type:
            key = (client_ip, endpoint_type)
            if key in _rate_limit_data:
                _rate_limit_data[key].clear()
        else:
            # Clear all endpoint types for this IP
            keys_to_clear = [key for key in _rate_limit_data.keys() if key[0] == client_ip]
            for key in keys_to_clear:
                _rate_limit_data[key].clear()
