"""
Twiggy Genie FastAPI Application.
"""
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.middleware.httpsredirect import HTTPSRedirectMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
import logging
import os
from sqlalchemy import text

from .database.models import Base, engine
from .api.v1.endpoints import auth, carts, orders, discovery, genie, voice, groups, weather
from .config import (
    CORS_ORIGINS,
    ALLOWED_HOSTS,
    MAX_REQUEST_SIZE_BYTES,
    APP_ENV,
    DEBUG,
    RLS_AUTH_ENABLED,
)

# Configure logging
logging.basicConfig(
    level=logging.INFO if not DEBUG else logging.DEBUG,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Do not create or alter tables during production startup. Local/development
# startup may retain SQLAlchemy table creation for the existing prototype.
if APP_ENV != "production" and not RLS_AUTH_ENABLED:
    Base.metadata.create_all(bind=engine)

# Create FastAPI app
app = FastAPI(
    title="Twiggy Genie API",
    description="AI-powered food ordering system",
    version="0.1.0",
    docs_url="/docs" if APP_ENV != "production" else None,  # Disable docs in production
    redoc_url="/redoc" if APP_ENV != "production" else None,
)

if APP_ENV == "production":
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=ALLOWED_HOSTS)
    if os.getenv("FORCE_HTTPS", "true").lower() == "true":
        app.add_middleware(HTTPSRedirectMiddleware)


# Security Headers Middleware
class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        content_length = request.headers.get("content-length")
        if content_length and int(content_length) > MAX_REQUEST_SIZE_BYTES:
            return JSONResponse(
                status_code=413,
                content={"detail": "Request body exceeds the maximum allowed size"},
            )
        response = await call_next(request)
        # Security headers
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        if request.url.scheme == "https" or APP_ENV == "production":
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        response.headers["Content-Security-Policy"] = "default-src 'self'"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(self), geolocation=()"
        return response


app.add_middleware(SecurityHeadersMiddleware)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["*"],
)

# Error handler to prevent leaking sensitive information
@app.exception_handler(Exception)
async def generic_exception_handler(request: Request, exc: Exception):
    logger.error(f"Unhandled exception: {exc}", exc_info=True)
    # Don't expose internal errors in production
    if APP_ENV == "production":
        return JSONResponse(
            status_code=500,
            content={"detail": "Internal server error"}
        )
    return JSONResponse(
        status_code=500,
        content={"detail": str(exc)}
    )

# Include routers
app.include_router(auth.router)
app.include_router(carts.router)
app.include_router(orders.router)
app.include_router(discovery.router)
app.include_router(genie.router)
app.include_router(voice.router)
app.include_router(groups.router)
app.include_router(weather.router)


@app.get("/health")
def health():
    """Health check endpoint."""
    return {"status": "ok", "environment": APP_ENV}


@app.get("/health/ready")
def readiness():
    """Readiness check including a database round trip."""
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return {"status": "ready", "database": "connected", "environment": APP_ENV}
    except Exception:
        logger.exception("Database readiness check failed")
        if APP_ENV == "production":
            return JSONResponse(
                status_code=503,
                content={"status": "unready", "database": "unavailable"},
            )
        return JSONResponse(
            status_code=503,
            content={"status": "unready", "database": "unavailable", "environment": APP_ENV},
        )
