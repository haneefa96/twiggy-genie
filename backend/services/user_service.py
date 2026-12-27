"""
User service - business logic for user and profile operations.
"""
from sqlalchemy.orm import Session
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from datetime import datetime, timezone
import uuid
import secrets

from ..database.models import (
    User,
    UserProfile,
    APIToken,
    BootstrapSessionLocal,
    set_rls_user,
)
from ..security import hash_password, verify_password, generate_token, hash_token, get_token_expiry, get_utc_now
from ..schemas import UserSignupRequest, UserProfileRequest, APITokenCreateRequest
from ..config import EVAL_TOKEN_EXPIRE_MINUTES, TOKEN_EXPIRE_HOURS, RLS_AUTH_ENABLED


class UserService:
    """Service for user operations."""

    @staticmethod
    def create_user(db: Session, signup_request: UserSignupRequest) -> User:
        """Create a new user with profile."""
        if RLS_AUTH_ENABLED:
            user_id = str(uuid.uuid4())
            password_hash = hash_password(signup_request.password)
            bootstrap = BootstrapSessionLocal()
            try:
                row = bootstrap.execute(
                    text(
                        "SELECT * FROM public.auth_signup("
                        ":user_id, :email, :password_hash, false"
                        ")"
                    ),
                    {
                        "user_id": user_id,
                        "email": signup_request.email,
                        "password_hash": password_hash,
                    },
                ).mappings().first()
                bootstrap.commit()
            except IntegrityError:
                bootstrap.rollback()
                raise ValueError("Email already registered")
            finally:
                bootstrap.close()
            if not row:
                raise ValueError("Registration failed")
            set_rls_user(db, row["user_id"])
            user = db.query(User).filter(User.id == row["user_id"]).first()
            if not user:
                raise ValueError("Registration failed")
            return user
        try:
            user = User(
                id=str(uuid.uuid4()),
                email=signup_request.email,
                password_hash=hash_password(signup_request.password),
                is_eval=False
            )
            db.add(user)
            db.flush()

            # Create default profile
            profile = UserProfile(
                user_id=user.id,
                diet="veg",  # Default diet
                allergens=[],
                city="",  # Required field, should be filled in profile update
                budget_paise=50000  # Default ₹500
            )
            db.add(profile)
            db.commit()
            db.refresh(user)
            return user
        except IntegrityError:
            db.rollback()
            raise ValueError("Email already registered")

    @staticmethod
    def authenticate_user(db: Session, email: str, password: str) -> User:
        """Authenticate user with email and password."""
        if RLS_AUTH_ENABLED:
            bootstrap = BootstrapSessionLocal()
            try:
                row = bootstrap.execute(
                    text(
                        "SELECT * FROM public.auth_login_lookup("
                        ":email"
                        ")"
                    ),
                    {"email": email},
                ).mappings().first()
            finally:
                bootstrap.close()
            if not row or not verify_password(password, row["password_hash"]):
                return None
            set_rls_user(db, row["user_id"])
            return db.query(User).filter(User.id == row["user_id"]).first()
        user = db.query(User).filter(User.email == email).first()
        if not user:
            return None
        if not verify_password(password, user.password_hash):
            return None
        return user

    @staticmethod
    def create_eval_user(db: Session, diet: str, allergens: list, city: str, budget_paise: int) -> User:
        """Create a temporary evaluation user."""
        if RLS_AUTH_ENABLED:
            user_id = str(uuid.uuid4())
            email = f"eval_{uuid.uuid4().hex[:8]}@eval.local"
            password_hash = hash_password(secrets.token_urlsafe())
            bootstrap = BootstrapSessionLocal()
            try:
                row = bootstrap.execute(
                    text(
                        "SELECT * FROM public.auth_signup("
                        ":user_id, :email, :password_hash, true"
                        ")"
                    ),
                    {
                        "user_id": user_id,
                        "email": email,
                        "password_hash": password_hash,
                    },
                ).mappings().first()
                bootstrap.commit()
            finally:
                bootstrap.close()
            set_rls_user(db, row["user_id"])
            profile = db.query(UserProfile).filter(
                UserProfile.user_id == row["user_id"]
            ).first()
            if profile:
                profile.diet = diet
                profile.allergens = allergens
                profile.city = city
                profile.budget_paise = budget_paise
                db.commit()
            return db.query(User).filter(User.id == row["user_id"]).first()
        user = User(
            id=str(uuid.uuid4()),
            email=f"eval_{uuid.uuid4().hex[:8]}@eval.local",  # Unique eval email
            password_hash=hash_password(secrets.token_urlsafe()),  # Random password
            is_eval=True
        )
        db.add(user)
        db.flush()

        profile = UserProfile(
            user_id=user.id,
            diet=diet,
            allergens=allergens,
            city=city,
            budget_paise=budget_paise
        )
        db.add(profile)
        db.commit()
        db.refresh(user)
        return user

    @staticmethod
    def get_user_profile(db: Session, user_id: str) -> UserProfile:
        """Get user profile."""
        return db.query(UserProfile).filter(UserProfile.user_id == user_id).first()

    @staticmethod
    def update_user_profile(db: Session, user_id: str, profile_request: UserProfileRequest) -> UserProfile:
        """Update user profile."""
        profile = db.query(UserProfile).filter(UserProfile.user_id == user_id).first()
        if not profile:
            raise ValueError("Profile not found")

        profile.diet = profile_request.diet
        profile.allergens = profile_request.allergens
        profile.city = profile_request.city
        profile.address = profile_request.address
        profile.delivery_lat = profile_request.delivery_lat
        profile.delivery_lng = profile_request.delivery_lng
        profile.budget_paise = profile_request.budget_paise
        profile.version += 1

        db.commit()
        db.refresh(profile)
        return profile


class TokenService:
    """Service for API token operations."""

    @staticmethod
    def create_token(db: Session, user_id: str, token_request: APITokenCreateRequest) -> tuple[str, APIToken]:
        """Create a new API token. Returns (plaintext_token, token_object)."""
        plaintext_token = generate_token()
        token_hash = hash_token(plaintext_token)

        db_token = APIToken(
            id=str(uuid.uuid4()),
            user_id=user_id,
            token_hash=token_hash,
            requires_approval=token_request.requires_approval,
            expires_at=get_token_expiry(minutes=TOKEN_EXPIRE_HOURS * 60)  # Convert hours to minutes
        )
        db.add(db_token)
        db.commit()
        db.refresh(db_token)

        return plaintext_token, db_token

    @staticmethod
    def verify_token(db: Session, token: str) -> tuple[User, APIToken, bool]:
        """
        Verify an API token.

        Returns:
            (user, token_obj, is_valid) tuple
            is_valid is False if token is expired or revoked
        """
        token_hash = hash_token(token)
        db_token = db.query(APIToken).filter(APIToken.token_hash == token_hash).first()

        if not db_token:
            return None, None, False

        # Check if revoked
        if db_token.revoked_at is not None:
            return None, db_token, False

        # Check if expired
        expires_at = db_token.expires_at
        if expires_at and expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        if expires_at and get_utc_now() > expires_at:
            return None, db_token, False

        user = db.query(User).filter(User.id == db_token.user_id).first()
        return user, db_token, True

    @staticmethod
    def revoke_token(db: Session, token_id: str, user_id: str) -> APIToken:
        """Revoke an API token (verify ownership first)."""
        db_token = db.query(APIToken).filter(
            APIToken.id == token_id,
            APIToken.user_id == user_id
        ).first()

        if not db_token:
            raise ValueError("Token not found")

        db_token.revoked_at = get_utc_now()
        db.commit()
        db.refresh(db_token)
        return db_token

    @staticmethod
    def list_user_tokens(db: Session, user_id: str) -> list[APIToken]:
        """List all tokens for a user."""
        return db.query(APIToken).filter(APIToken.user_id == user_id).all()
