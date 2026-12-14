import hashlib
import os
import secrets

from datetime import datetime, timezone

from fastapi import Depends, Header, HTTPException, Request
from pwdlib import PasswordHash
from pwdlib.exceptions import HashVerificationError, UnknownHashError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User, UserSession


password_hasher = PasswordHash.recommended()

DUMMY_HASH = password_hasher.hash(
    secrets.token_urlsafe(32)
)

COOKIE_NAME = "linguaflow_session"

SESSION_DURATION = 7 * 24 * 60 * 60

COOKIE_SECURE = (
    os.getenv("COOKIE_SECURE", "false").lower() == "true"
)


def hash_password(password: str) -> str:
    return password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return password_hasher.verify(password, password_hash)
    except (HashVerificationError, UnknownHashError):
        password_hasher.verify(password, DUMMY_HASH)
        return False


def generate_session_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    return hashlib.sha256(
        token.encode("utf-8")
    ).hexdigest()


def require_csrf_header(
    x_csrf_protection: str | None = Header(
        default=None,
        description="Для POST-запросов передайте X-CSRF-Protection: 1.",
        openapi_examples={
            "csrf": {
                "summary": "Обязательный заголовок CSRF-защиты",
                "value": "1"
            }
        }
    )
):
    if x_csrf_protection != "1":
        raise HTTPException(
            status_code=403,
            detail="CSRF protection header required"
        )


def get_optional_user(
    request: Request,
    db: Session = Depends(get_db)
) -> User | None:

    token = request.cookies.get(COOKIE_NAME)

    if not token:
        return None

    token_hash = hash_token(token)

    user = db.scalar(
        select(User)
        .join(
            UserSession,
            UserSession.user_id == User.id
        )
        .where(
            UserSession.token_hash == token_hash,
            UserSession.expires_at > datetime.now(timezone.utc)
        )
    )

    return user


def get_current_user(
    user: User | None = Depends(get_optional_user)
) -> User:

    if user is None:
        raise HTTPException(
            status_code=401,
            detail="Authentication required"
        )

    return user


def require_admin(
    user: User = Depends(get_current_user)
) -> User:

    if user.role != "admin":
        raise HTTPException(
            status_code=403,
            detail="Administrator access required"
        )

    return user
