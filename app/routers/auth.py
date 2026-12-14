from datetime import datetime, timedelta, timezone

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Request,
    Response
)

from sqlalchemy import delete, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User, UserSession

from app.schemas import (
    UserRegister,
    UserLogin,
    UserResponse
)

from app.security import (
    COOKIE_NAME,
    COOKIE_SECURE,
    SESSION_DURATION,
    DUMMY_HASH,
    hash_password,
    verify_password,
    generate_session_token,
    hash_token,
    get_current_user,
    require_admin,
    require_csrf_header
)


router = APIRouter(
    prefix="/api",
    tags=["Authentication"],
    responses={503: {"description": "Database unavailable"}}
)

@router.post(
    "/register",
    response_model=UserResponse,
    status_code=201,
    responses={
        403: {"description": "CSRF protection header required"},
        409: {"description": "Email or username already exists"}
    },
    dependencies=[Depends(require_csrf_header)]
)
def register(
    data: UserRegister,
    db: Session = Depends(get_db)
):

    email = str(data.email).lower()
    username = data.username.lower()

    existing_user = db.scalar(
        select(User).where(
            or_(
                User.email == email,
                User.username == username
            )
        )
    )

    if existing_user:
        raise HTTPException(
            status_code=409,
            detail="Email or username already exists"
        )

    user = User(
        username=username,
        email=email,
        password_hash=hash_password(data.password),
        role="user"
    )

    try:
        db.add(user)
        db.commit()

    except IntegrityError:
        db.rollback()

        raise HTTPException(
            status_code=409,
            detail="Email or username already exists"
        )

    db.refresh(user)

    return user

@router.post(
    "/login",
    response_model=UserResponse,
    responses={
        401: {"description": "Invalid email or password"},
        403: {"description": "CSRF protection header required"}
    },
    dependencies=[Depends(require_csrf_header)]
)
def login(
    data: UserLogin,
    request: Request,
    response: Response,
    db: Session = Depends(get_db)
):

    email = str(data.email).lower()

    user = db.scalar(
        select(User).where(
            User.email == email
        )
    )

    stored_hash = (
        user.password_hash if user else DUMMY_HASH
    )

    password_valid = verify_password(
        data.password,
        stored_hash
    )

    if not user or not password_valid:
        raise HTTPException(
            status_code=401,
            detail="Invalid email or password"
        )

    old_token = request.cookies.get(COOKIE_NAME)

    if old_token:
        db.execute(
            delete(UserSession).where(
                UserSession.token_hash == hash_token(old_token)
            )
        )

    token = generate_session_token()

    expires_at = (
        datetime.now(timezone.utc)
        + timedelta(seconds=SESSION_DURATION)
    )

    session = UserSession(
        user_id=user.id,
        token_hash=hash_token(token),
        expires_at=expires_at
    )

    db.add(session)
    db.commit()

    response.set_cookie(
        key=COOKIE_NAME,
        value=token,
        max_age=SESSION_DURATION,
        httponly=True,
        secure=COOKIE_SECURE,
        samesite="lax",
        path="/"
    )

    response.headers["Cache-Control"] = "no-store"

    return user


@router.get(
    "/me",
    response_model=UserResponse,
    responses={401: {"description": "Authentication required"}}
)
def get_me(
    response: Response,
    user: User = Depends(get_current_user)
):
    response.headers["Cache-Control"] = "no-store"

    return user


@router.post(
    "/logout",
    responses={403: {"description": "CSRF protection header required"}},
    dependencies=[Depends(require_csrf_header)]
)
def logout(
    request: Request,
    response: Response,
    db: Session = Depends(get_db)
):

    token = request.cookies.get(COOKIE_NAME)

    if token:
        db.execute(
            delete(UserSession).where(
                UserSession.token_hash == hash_token(token)
            )
        )

        db.commit()

    response.delete_cookie(
        key=COOKIE_NAME,
        path="/",
        httponly=True,
        secure=COOKIE_SECURE,
        samesite="lax"
    )

    return {
        "message": "Successfully logged out"
    }

#тестовый защищённый эндпоинт
@router.get(
    "/admin/check",
    responses={
        401: {"description": "Authentication required"},
        403: {"description": "Administrator access required"}
    }
)
def check_admin(
    user: User = Depends(require_admin)
):

    return {
        "message": "Administrator access granted",
        "username": user.username
    }

