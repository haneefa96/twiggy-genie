"""
Configuration and database connection for Twiggy Genie.
"""
import os
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Application environment
APP_ENV = os.getenv("APP_ENV", "development")

# CORS configuration
CORS_ORIGINS = [
    origin.strip()
    for origin in os.getenv("CORS_ORIGINS", "*").split(",")
    if origin.strip()
]
if APP_ENV == "production" and "*" in CORS_ORIGINS:
    raise ValueError(
        "CORS_ORIGINS cannot be '*' in production. "
        "Set specific origins: CORS_ORIGINS=https://example.com,https://app.example.com"
    )

DEBUG = os.getenv("DEBUG", "false").lower() == "true"

# RLS integration is opt-in until bootstrap functions and twiggy_app policies
# have been installed and verified in Supabase.
RLS_AUTH_ENABLED = os.getenv("RLS_AUTH_ENABLED", "false").lower() == "true"
BOOTSTRAP_DATABASE_URL = os.getenv("BOOTSTRAP_DATABASE_URL")
RLS_DATABASE_URL = os.getenv("RLS_DATABASE_URL")
if RLS_AUTH_ENABLED:
    if not RLS_DATABASE_URL:
        raise ValueError(
            "RLS_AUTH_ENABLED requires RLS_DATABASE_URL for the twiggy_app role"
        )
    if BOOTSTRAP_DATABASE_URL and BOOTSTRAP_DATABASE_URL != RLS_DATABASE_URL:
        raise ValueError(
            "RLS mode must use the same restricted RLS_DATABASE_URL for bootstrap "
            "function calls; a separate privileged bootstrap URL is not allowed"
        )

ALLOWED_HOSTS = [
    host.strip()
    for host in os.getenv("ALLOWED_HOSTS", "*").split(",")
    if host.strip()
]
if APP_ENV == "production" and "*" in ALLOWED_HOSTS:
    raise ValueError(
        "ALLOWED_HOSTS cannot be '*' in production. "
        "Set the deployed hostname, for example ALLOWED_HOSTS=api.example.com"
    )

MAX_REQUEST_SIZE_BYTES = int(os.getenv("MAX_REQUEST_SIZE_BYTES", "1048576"))

# Validate required environment variables
if APP_ENV == "production":
    required_vars = ["DATABASE_URL", "SECRET_KEY"]
    missing_vars = [var for var in required_vars if not os.getenv(var)]
    if missing_vars:
        raise ValueError(
            f"Missing required environment variables for production: {', '.join(missing_vars)}"
        )

# Database configuration
# Default to SQLite for local testing (no PostgreSQL required)
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///d:/twiggy_genie_v1/db/twiggy_genie.db")
if DATABASE_URL.startswith("postgresql://"):
    DATABASE_URL = DATABASE_URL.replace("postgresql://", "postgresql+psycopg2://", 1)

# Check if running in test mode (in-memory SQLite)
TEST_MODE = os.getenv("TEST_MODE", "false").lower() == "true"

# Debug mode
DEBUG = os.getenv("DEBUG", "false").lower() == "true"

# Secret key for token generation (REQUIRED in production)
SECRET_KEY = os.getenv("SECRET_KEY")
if SECRET_KEY is None:
    raise ValueError(
        "SECRET_KEY environment variable is required. "
        "Generate a strong key with: python -c 'import secrets; print(secrets.token_urlsafe(32))'"
    )

# Validate SECRET_KEY strength (minimum 32 characters)
if len(SECRET_KEY) < 32:
    raise ValueError(
        "SECRET_KEY must be at least 32 characters long for production security. "
        "Current length: {len(SECRET_KEY)}. "
        "Generate a strong key with: python -c 'import secrets; print(secrets.token_urlsafe(32))'"
    )

# Token configuration
TOKEN_EXPIRE_HOURS = int(os.getenv("TOKEN_EXPIRE_HOURS", "24"))
EVAL_TOKEN_EXPIRE_MINUTES = int(os.getenv("EVAL_TOKEN_EXPIRE_MINUTES", "5"))
# Rate limiting for eval token endpoint
EVAL_TOKEN_RATE_LIMIT_REQUESTS = int(os.getenv("EVAL_TOKEN_RATE_LIMIT_REQUESTS", "10"))
EVAL_TOKEN_RATE_LIMIT_WINDOW_SECONDS = int(os.getenv("EVAL_TOKEN_RATE_LIMIT_WINDOW_SECONDS", "60"))

# Source data paths
RESTAURANTS_JSON_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "restaurants.json")
RESTAURANTS_CSV_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "restaurants.csv")
DISHES_JSON_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "dishes.json")
DISHES_CSV_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "dishes.csv")
INTENTS_JSON_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "intents.json")

# Password hashing configuration
ARGON2_HASH_LENGTH = 32
ARGON2_PARALLELISM = 4
ARGON2_MEMORY_COST = 65536
ARGON2_TIME_COST = 3

# Order configuration
ORDER_CONFIRMATION_EXPIRE_MINUTES = 5
BUDGET_OVER_REQUIRES_APPROVAL = 2000  # Orders over ₹2000 require explicit approval
