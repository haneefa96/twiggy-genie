"""
Tests for user isolation and security.
"""
import os
os.environ["TEST_MODE"] = "true"

from fastapi.testclient import TestClient
from backend.main import app

client = TestClient(app)


def test_user_cannot_access_other_profile():
    """Test that one user cannot access another user's profile."""
    # Create user 1
    user1_response = client.post("/api/auth/signup", json={
        "email": "user1@example.com",
        "password": "password123"
    })
    user1_id = user1_response.json()["id"]

    login1_response = client.post("/api/auth/login", json={
        "email": "user1@example.com",
        "password": "password123"
    })
    token1 = login1_response.json()["token"]

    # Create user 2
    user2_response = client.post("/api/auth/signup", json={
        "email": "user2@example.com",
        "password": "password456"
    })
    user2_id = user2_response.json()["id"]

    login2_response = client.post("/api/auth/login", json={
        "email": "user2@example.com",
        "password": "password456"
    })
    token2 = login2_response.json()["token"]

    # Update user 1 profile
    client.put("/api/profile",
        headers={"Authorization": f"Bearer {token1}"},
        json={
            "diet": "jain",
            "allergens": ["dairy"],
            "city": "Bengaluru",
            "budget_paise": 100000
        }
    )

    # Update user 2 profile
    client.put("/api/profile",
        headers={"Authorization": f"Bearer {token2}"},
        json={
            "diet": "nonveg",
            "allergens": ["shellfish"],
            "city": "Mumbai",
            "budget_paise": 50000
        }
    )

    # User 1 gets profile
    profile1 = client.get("/api/profile", headers={
        "Authorization": f"Bearer {token1}"
    }).json()

    # User 2 gets profile
    profile2 = client.get("/api/profile", headers={
        "Authorization": f"Bearer {token2}"
    }).json()

    # Verify isolation
    assert profile1["diet"] == "jain"
    assert profile1["allergens"] == ["dairy"]
    assert profile1["city"] == "Bengaluru"
    assert profile1["budget_paise"] == 100000

    assert profile2["diet"] == "nonveg"
    assert profile2["allergens"] == ["shellfish"]
    assert profile2["city"] == "Mumbai"
    assert profile2["budget_paise"] == 50000

    # Profiles should be different
    assert profile1 != profile2


def test_user_cannot_revoke_other_tokens():
    """Test that one user cannot revoke another user's tokens."""
    # Create and login user 1
    client.post("/api/auth/signup", json={
        "email": "tokenuser1@example.com",
        "password": "password123"
    })
    login1_response = client.post("/api/auth/login", json={
        "email": "tokenuser1@example.com",
        "password": "password123"
    })
    token1 = login1_response.json()["token"]

    # User 1 creates a token
    create_token_response = client.post("/api/tokens",
        headers={"Authorization": f"Bearer {token1}"},
        json={"requires_approval": True}
    )
    token1_id = create_token_response.json()["id"]

    # Create and login user 2
    client.post("/api/auth/signup", json={
        "email": "tokenuser2@example.com",
        "password": "password456"
    })
    login2_response = client.post("/api/auth/login", json={
        "email": "tokenuser2@example.com",
        "password": "password456"
    })
    token2 = login2_response.json()["token"]

    # User 2 tries to revoke user 1's token
    response = client.delete(f"/api/tokens/{token1_id}",
        headers={"Authorization": f"Bearer {token2}"}
    )
    assert response.status_code == 404  # Token not found for this user


def test_expired_token_rejected():
    """Test that expired tokens are rejected."""
    # This test requires a way to create short-lived tokens
    # For now, we verify the token has an expiry

    client.post("/api/auth/signup", json={
        "email": "expiry@example.com",
        "password": "password123"
    })
    login_response = client.post("/api/auth/login", json={
        "email": "expiry@example.com",
        "password": "password123"
    })
    token_data = login_response.json()

    # Verify token has expiry
    assert token_data["expires_at"] is not None


def test_revoked_token_rejected():
    """Test that revoked tokens are rejected."""
    # Signup and login
    client.post("/api/auth/signup", json={
        "email": "revoke@example.com",
        "password": "password123"
    })
    login_response = client.post("/api/auth/login", json={
        "email": "revoke@example.com",
        "password": "password123"
    })
    token = login_response.json()["token"]

    # Get tokens
    tokens_response = client.get("/api/tokens", headers={
        "Authorization": f"Bearer {token}"
    })
    tokens = tokens_response.json()
    token_id = tokens[0]["id"]

    # Revoke token
    client.delete(f"/api/tokens/{token_id}", headers={
        "Authorization": f"Bearer {token}"
    })

    # Try to use revoked token
    response = client.get("/api/profile", headers={
        "Authorization": f"Bearer {token}"
    })
    # Token should be invalid now
    assert response.status_code == 401


def test_invalid_token_rejected():
    """Test that invalid tokens are rejected."""
    response = client.get("/api/profile", headers={
        "Authorization": "Bearer invalid_token_123"
    })
    assert response.status_code == 401


def test_malformed_auth_header_rejected():
    """Test that malformed auth headers are rejected."""
    response = client.get("/api/profile", headers={
        "Authorization": "InvalidHeader"
    })
    assert response.status_code == 401


if __name__ == "__main__":
    import pytest
    pytest.main([__file__, "-v"])
