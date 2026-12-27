"""
Tests for authentication endpoints.
"""
from fastapi.testclient import TestClient
from backend.main import app
from backend.database.models import SessionLocal, User, UserProfile
from backend.security import hash_password

client = TestClient(app)


def test_health_check():
    """Test health check endpoint."""
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_readiness_check():
    """Test that the readiness endpoint verifies database connectivity."""
    response = client.get("/health/ready")
    assert response.status_code == 200
    assert response.json()["database"] == "connected"


def test_security_headers():
    """Test baseline security response headers."""
    response = client.get("/health")
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"


def test_signup_success():
    """Test successful user registration."""
    response = client.post("/api/auth/signup", json={
        "email": "test@example.com",
        "password": "securepassword123"
    })
    assert response.status_code == 200
    data = response.json()
    assert data["email"] == "test@example.com"
    assert "id" in data
    assert data["is_eval"] == False


def test_signup_duplicate_email():
    """Test signup with duplicate email."""
    # First signup
    client.post("/api/auth/signup", json={
        "email": "duplicate@example.com",
        "password": "password123"
    })

    # Second signup with same email
    response = client.post("/api/auth/signup", json={
        "email": "duplicate@example.com",
        "password": "password456"
    })
    assert response.status_code == 409
    assert "already registered" in response.json()["detail"]


def test_signup_invalid_email():
    """Test signup with invalid email."""
    response = client.post("/api/auth/signup", json={
        "email": "not-an-email",
        "password": "password123"
    })
    assert response.status_code == 422  # Validation error


def test_signup_short_password():
    """Test signup with password too short."""
    response = client.post("/api/auth/signup", json={
        "email": "test@example.com",
        "password": "short"
    })
    assert response.status_code == 422  # Validation error


def test_login_success():
    """Test successful login."""
    # Signup first
    signup_response = client.post("/api/auth/signup", json={
        "email": "login@example.com",
        "password": "correctpassword123"
    })
    assert signup_response.status_code == 200

    # Login
    response = client.post("/api/auth/login", json={
        "email": "login@example.com",
        "password": "correctpassword123"
    })
    assert response.status_code == 200
    data = response.json()
    assert "token" in data
    assert data["requires_approval"] == False


def test_login_wrong_password():
    """Test login with wrong password."""
    # Signup
    client.post("/api/auth/signup", json={
        "email": "wrong@example.com",
        "password": "correctpassword123"
    })

    # Login with wrong password
    response = client.post("/api/auth/login", json={
        "email": "wrong@example.com",
        "password": "wrongpassword123"
    })
    assert response.status_code == 401
    assert "Invalid email or password" in response.json()["detail"]


def test_login_nonexistent_user():
    """Test login with non-existent email."""
    response = client.post("/api/auth/login", json={
        "email": "nonexistent@example.com",
        "password": "password123"
    })
    assert response.status_code == 401


def test_logout_revokes_the_current_session():
    client.post("/api/auth/signup", json={
        "email": "logout@example.com",
        "password": "password123"
    })
    token = client.post("/api/auth/login", json={
        "email": "logout@example.com",
        "password": "password123"
    }).json()["token"]

    response = client.post("/api/auth/logout", headers={
        "Authorization": f"Bearer {token}"
    })
    assert response.status_code == 200
    assert client.get("/api/profile", headers={
        "Authorization": f"Bearer {token}"
    }).status_code == 401


def test_get_profile_authenticated():
    """Test getting user profile when authenticated."""
    # Signup and login
    signup_response = client.post("/api/auth/signup", json={
        "email": "profile@example.com",
        "password": "password123"
    })

    login_response = client.post("/api/auth/login", json={
        "email": "profile@example.com",
        "password": "password123"
    })
    token = login_response.json()["token"]

    # Get profile
    response = client.get("/api/profile", headers={
        "Authorization": f"Bearer {token}"
    })
    assert response.status_code == 200
    data = response.json()
    assert data["diet"] == "veg"
    assert data["city"] == ""  # Default empty
    assert data["allergens"] == []
    assert data["budget_paise"] == 50000
    assert data["address"] is None


def test_get_profile_no_auth():
    """Test getting profile without authentication."""
    response = client.get("/api/profile")
    assert response.status_code == 401


def test_update_profile():
    """Test updating user profile."""
    # Signup and login
    client.post("/api/auth/signup", json={
        "email": "update@example.com",
        "password": "password123"
    })
    login_response = client.post("/api/auth/login", json={
        "email": "update@example.com",
        "password": "password123"
    })
    token = login_response.json()["token"]

    # Update profile
    response = client.put("/api/profile",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "diet": "jain",
            "allergens": ["peanut", "dairy"],
            "city": "Bengaluru",
            "address": "123 Main St",
            "delivery_lat": 13.0827,
            "delivery_lng": 80.2707,
            "budget_paise": 100000
        }
    )
    assert response.status_code == 200
    data = response.json()
    assert data["diet"] == "jain"
    assert data["allergens"] == ["peanut", "dairy"]
    assert data["city"] == "Bengaluru"
    assert data["address"] == "123 Main St"
    assert data["delivery_lat"] == 13.0827
    assert data["delivery_lng"] == 80.2707
    assert data["version"] == 2


def test_profile_requires_delivery_coordinates_as_a_pair():
    client.post("/api/auth/signup", json={
        "email": "coordinates@example.com",
        "password": "password123"
    })
    token = client.post("/api/auth/login", json={
        "email": "coordinates@example.com",
        "password": "password123"
    }).json()["token"]

    response = client.put(
        "/api/profile",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "diet": "veg",
            "allergens": [],
            "city": "Mumbai",
            "delivery_lat": 19.076,
            "budget_paise": 50000,
        },
    )
    assert response.status_code == 422


def test_create_token():
    """Test creating API token."""
    # Signup and login
    client.post("/api/auth/signup", json={
        "email": "token@example.com",
        "password": "password123"
    })
    login_response = client.post("/api/auth/login", json={
        "email": "token@example.com",
        "password": "password123"
    })
    token = login_response.json()["token"]

    # Create new token
    response = client.post("/api/tokens",
        headers={"Authorization": f"Bearer {token}"},
        json={"requires_approval": True}
    )
    assert response.status_code == 200
    data = response.json()
    assert "token" in data
    assert data["requires_approval"] == True


def test_list_tokens():
    """Test listing API tokens."""
    # Signup and get token
    client.post("/api/auth/signup", json={
        "email": "listtoken@example.com",
        "password": "password123"
    })
    login_response = client.post("/api/auth/login", json={
        "email": "listtoken@example.com",
        "password": "password123"
    })
    token = login_response.json()["token"]

    # List tokens
    response = client.get("/api/tokens", headers={
        "Authorization": f"Bearer {token}"
    })
    assert response.status_code == 200
    tokens = response.json()
    assert len(tokens) >= 1


def test_eval_token():
    """Test creating evaluation token."""
    response = client.post("/api/eval/token", json={
        "diet": "veg",
        "allergens": ["peanut"],
        "city": "Delhi",
        "budget": 50000
    })
    assert response.status_code == 200
    data = response.json()
    assert "token" in data
    assert "user_id" in data
    assert "expires_at" in data


def test_eval_token_rate_limit():
    """Test rate limiting on eval token endpoint."""
    from backend.rate_limiter import check_rate_limit, EVAL_TOKEN_RATE_LIMIT_REQUESTS

    # Make requests until we hit the rate limit
    for i in range(EVAL_TOKEN_RATE_LIMIT_REQUESTS + 2):
        response = client.post("/api/eval/token", json={
            "diet": "veg",
            "allergens": [],
            "city": f"TestCity{i}",
            "budget": 50000
        }, headers={"X-Forwarded-For": "rate-limit-test-client"})

        if i < EVAL_TOKEN_RATE_LIMIT_REQUESTS:
            assert response.status_code == 200, f"Request {i+1} should succeed"
        else:
            # Should be rate limited
            assert response.status_code == 429, f"Request {i+1} should be rate limited (429)"
            data = response.json()
            assert "limit" in data["detail"]
            assert data["detail"]["limit"] == EVAL_TOKEN_RATE_LIMIT_REQUESTS


def test_invalid_email_format():
    """Test that malformed email addresses are rejected."""
    # Multiple @ symbols
    response = client.post("/api/auth/signup", json={
        "email": "test@@example.com",
        "password": "password123"
    })
    assert response.status_code == 422

    # Missing domain
    response = client.post("/api/auth/signup", json={
        "email": "test@",
        "password": "password123"
    })
    assert response.status_code == 422

    # Missing @
    response = client.post("/api/auth/signup", json={
        "email": "test.example.com",
        "password": "password123"
    })
    assert response.status_code == 422


def test_excessive_budget_values():
    """Test that excessive budget values are rejected."""
    # Budget too high
    response = client.post("/api/auth/signup", json={
        "email": "budget@example.com",
        "password": "password123"
    })
    assert response.status_code == 200

    login_response = client.post("/api/auth/login", json={
        "email": "budget@example.com",
        "password": "password123"
    })
    token = login_response.json()["token"]

    # Budget exceeds max (100,000,000 paise = ₹1,000,000)
    response = client.put("/api/profile",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "diet": "veg",
            "allergens": [],
            "city": "Test",
            "budget_paise": 100000001  # ₹1,000,000.01
        }
    )
    assert response.status_code == 422


def test_invalid_coordinates():
    """Test that invalid coordinates are rejected."""
    response = client.post("/api/auth/signup", json={
        "email": "coords@example.com",
        "password": "password123"
    })
    assert response.status_code == 200

    login_response = client.post("/api/auth/login", json={
        "email": "coords@example.com",
        "password": "password123"
    })
    token = login_response.json()["token"]

    # Latitude > 90
    response = client.put("/api/profile",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "diet": "veg",
            "allergens": [],
            "city": "Test",
            "delivery_lat": 91.0,
            "delivery_lng": 0.0
        }
    )
    assert response.status_code == 422

    # Longitude > 180
    response = client.put("/api/profile",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "diet": "veg",
            "allergens": [],
            "city": "Test",
            "delivery_lat": 0.0,
            "delivery_lng": 181.0
        }
    )
    assert response.status_code == 422


def test_extremely_long_strings():
    """Test that extremely long strings are rejected."""
    response = client.post("/api/auth/signup", json={
        "email": "long@example.com",
        "password": "password123"
    })
    assert response.status_code == 200

    login_response = client.post("/api/auth/login", json={
        "email": "long@example.com",
        "password": "password123"
    })
    token = login_response.json()["token"]

    # City too long (max 100 chars)
    long_city = "A" * 101
    response = client.put("/api/profile",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "diet": "veg",
            "allergens": [],
            "city": long_city
        }
    )
    assert response.status_code == 422

    # Address too long (max 200 chars)
    long_address = "B" * 201
    response = client.put("/api/profile",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "diet": "veg",
            "allergens": [],
            "city": "Test",
            "address": long_address
        }
    )
    assert response.status_code == 422


def test_malformed_bearer_token():
    """Test that malformed bearer tokens are rejected."""
    response = client.get("/api/profile", headers={
        "Authorization": "Bearer"
    })
    assert response.status_code == 401

    response = client.get("/api/profile", headers={
        "Authorization": "Bearer "
    })
    assert response.status_code == 401

    response = client.get("/api/profile", headers={
        "Authorization": "bearer test_token"  # lowercase scheme
    })
    assert response.status_code == 401


def test_cross_user_profile_access():
    """Test that users cannot access other users' profiles via ID manipulation."""
    # Create user 1
    response1 = client.post("/api/auth/signup", json={
        "email": "crossuser1@example.com",
        "password": "password123"
    })
    user1_id = response1.json()["id"]

    login1_response = client.post("/api/auth/login", json={
        "email": "crossuser1@example.com",
        "password": "password123"
    })
    token1 = login1_response.json()["token"]

    # Create user 2
    response2 = client.post("/api/auth/signup", json={
        "email": "crossuser2@example.com",
        "password": "password456"
    })
    user2_id = response2.json()["id"]

    login2_response = client.post("/api/auth/login", json={
        "email": "crossuser2@example.com",
        "password": "password456"
    })
    token2 = login2_response.json()["token"]

    # User 1 gets profile via their token (should get their own profile)
    profile1 = client.get("/api/profile", headers={
        "Authorization": f"Bearer {token1}"
    }).json()

    # User 2 gets profile via their token (should get their own profile)
    profile2 = client.get("/api/profile", headers={
        "Authorization": f"Bearer {token2}"
    }).json()

    # Both should have different profiles (isolation verified)
    assert profile1["user_id"] == user1_id
    assert profile2["user_id"] == user2_id
    assert profile1["user_id"] != profile2["user_id"]


def test_cross_user_token_access():
    """Test that users cannot access other users' tokens via ID manipulation."""
    # Create user 1 and get token
    client.post("/api/auth/signup", json={
        "email": "tokencross1@example.com",
        "password": "password123"
    })
    login1_response = client.post("/api/auth/login", json={
        "email": "tokencross1@example.com",
        "password": "password123"
    })
    token1 = login1_response.json()["token"]

    # User 1 creates a token
    create_response = client.post("/api/tokens",
        headers={"Authorization": f"Bearer {token1}"},
        json={"requires_approval": True}
    )
    token1_id = create_response.json()["id"]

    # Create user 2
    client.post("/api/auth/signup", json={
        "email": "tokencross2@example.com",
        "password": "password456"
    })
    login2_response = client.post("/api/auth/login", json={
        "email": "tokencross2@example.com",
        "password": "password456"
    })
    token2 = login2_response.json()["token"]

    # User 2 tries to list user 1's tokens (should be empty)
    response = client.get("/api/tokens", headers={
        "Authorization": f"Bearer {token2}"
    })
    tokens = response.json()
    # Should only have their own token (if any), not user 1's
    token_ids = [t["id"] for t in tokens]
    assert token1_id not in token_ids


if __name__ == "__main__":
    import pytest
    pytest.main([__file__, "-v"])
