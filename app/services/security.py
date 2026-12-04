"""Password hashing, signed session tokens, and authentication dependencies."""

import logging
from typing import Optional

import bcrypt
from fastapi import Cookie, Depends, HTTPException, Response, status
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models.user import User

logger = logging.getLogger("namaha.security")

SESSION_COOKIE_NAME = "namaha_session"
_TOKEN_SALT = "namaha-session-v1"


def hash_password(password: str) -> str:
    """Hash a plaintext password with bcrypt."""
    salt = bcrypt.gensalt(rounds=12)
    return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    """Verify a plaintext password against a stored bcrypt hash."""
    if not password or not password_hash:
        return False
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        return False


def _get_serializer() -> URLSafeTimedSerializer:
    settings = get_settings()
    return URLSafeTimedSerializer(settings.secret_key, salt=_TOKEN_SALT)


def create_session_token(user_id: int) -> str:
    """Create a signed session token for the given user ID."""
    serializer = _get_serializer()
    return serializer.dumps({"uid": user_id})


def decode_session_token(token: str) -> Optional[int]:
    """Decode and validate a signed session token, returning user ID or None."""
    if not token:
        return None
    settings = get_settings()
    serializer = _get_serializer()
    try:
        data = serializer.loads(token, max_age=settings.session_max_age_seconds)
        uid = data.get("uid")
        return int(uid) if uid is not None else None
    except (BadSignature, SignatureExpired, TypeError, ValueError):
        return None


def set_session_cookie(response: Response, token: str) -> None:
    """Attach HTTP-only session cookie to response."""
    settings = get_settings()
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        max_age=settings.session_max_age_seconds,
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure or settings.is_production,
        path="/",
    )


def clear_session_cookie(response: Response) -> None:
    """Remove session cookie from response."""
    settings = get_settings()
    response.delete_cookie(
        key=SESSION_COOKIE_NAME,
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure or settings.is_production,
        path="/",
    )


def authenticate_user(db: Session, identifier: str, password: str) -> Optional[User]:
    """Authenticate a seller by username or email and password."""
    clean_id = (identifier or "").strip().lower()
    if not clean_id or not password:
        return None
    stmt = select(User).where(
        or_(func.lower(User.username) == clean_id, func.lower(User.email) == clean_id)
    )
    user = db.scalar(stmt)
    if not user or not user.is_active:
        return None
    if not verify_password(password, user.password_hash):
        return None
    return user


def get_optional_user(
    session_token: Optional[str] = Cookie(default=None, alias=SESSION_COOKIE_NAME),
    db: Session = Depends(get_db),
) -> Optional[User]:
    """Return authenticated User if valid session cookie exists, else None."""
    if not session_token:
        return None
    user_id = decode_session_token(session_token)
    if user_id is None:
        return None
    user = db.get(User, user_id)
    if not user or not user.is_active:
        return None
    return user


def get_current_user(
    user: Optional[User] = Depends(get_optional_user),
) -> User:
    """Require an authenticated seller user for protected API routes."""
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Please log in.",
        )
    return user


def ensure_default_seller(db: Session) -> User:
    """Seed the initial single seller account if the users table is empty."""
    import os

    settings = get_settings()
    existing = db.scalar(select(User).order_by(User.id.asc()).limit(1))
    if existing is not None:
        sync_flag = os.getenv("SYNC_SELLER_FROM_ENV", "").strip().lower() in ("1", "true", "yes")
        if sync_flag:
            existing.username = settings.seller_username.strip()
            existing.email = settings.seller_email.strip().lower()
            existing.store_name = settings.seller_store_name.strip()
            existing.password_hash = hash_password(settings.seller_password)
            db.commit()
            db.refresh(existing)
            logger.info("Synced seller account from environment (username=%s)", existing.username)
        return existing

    seller = User(
        username=settings.seller_username.strip(),
        email=settings.seller_email.strip().lower(),
        store_name=settings.seller_store_name.strip(),
        password_hash=hash_password(settings.seller_password),
        is_active=True,
    )
    db.add(seller)
    db.commit()
    db.refresh(seller)
    logger.info("Initialized default seller account (username=%s)", seller.username)
    return seller
