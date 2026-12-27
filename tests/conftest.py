"""
Pytest configuration - must be loaded before any test module imports backend.
"""
import os
import sys
import tempfile

# Create a temporary database file for testing
test_db_fd, test_db_path = tempfile.mkstemp(suffix=".db")
os.close(test_db_fd)

# Set the test database path BEFORE any backend imports
os.environ["DATABASE_URL"] = f"sqlite:///{test_db_path}"
os.environ["TEST_MODE"] = "false"  # Don't use in-memory, use the temp file
# Set SECRET_KEY for testing
os.environ["SECRET_KEY"] = "test-secret-key-for-pytest-only-at-least-32-chars-long"
# Set rate limits for testing (higher to avoid test interference)
os.environ["EVAL_TOKEN_RATE_LIMIT_REQUESTS"] = "100"
os.environ["EVAL_TOKEN_RATE_LIMIT_WINDOW_SECONDS"] = "60"

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
from fastapi.testclient import TestClient

# Import backend AFTER database URL is set
from backend.database.models import Base, engine
from backend.main import app

print(f"Using test database: {test_db_path}")
print(f"Engine URL: {engine.url}")

# Create all tables
Base.metadata.create_all(bind=engine)


@pytest.fixture(autouse=True)
def setup_database():
    """Clear database before each test."""
    Base.metadata.create_all(bind=engine)
    yield

    # Clear all tables after test
    with engine.begin() as connection:
        for table in reversed(Base.metadata.sorted_tables):
            try:
                connection.execute(table.delete())
            except Exception:
                pass

    # Clear rate limiter state for test isolation
    try:
        from backend.rate_limiter import _rate_limit_data
        _rate_limit_data.clear()
    except Exception:
        pass


@pytest.fixture
def client():
    """Provide test client."""
    return TestClient(app)


@pytest.fixture(scope="session", autouse=True)
def cleanup():
    """Clean up temp database after all tests."""
    yield
    try:
        os.unlink(test_db_path)
    except Exception:
        pass
