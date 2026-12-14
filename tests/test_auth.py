from datetime import datetime, timedelta, timezone
from unittest.mock import patch
from uuid import uuid4

import pytest

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, engine as postgres_engine, get_db
from app.main import app
from app.models import User, UserSession
from app.security import (
    COOKIE_NAME, COOKIE_SECURE, SESSION_DURATION, hash_token, verify_password
)


CSRF_HEADERS = {"X-CSRF-Protection": "1"}
ACCOUNT = {
    "username": "route_test_user",
    "email": "route_test@example.com",
    "password": "RouteTestPassword12345"
}


@pytest.fixture
def db_engine():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        execution_options={"schema_translate_map": {"linguaflow": None}}
    )
    Base.metadata.create_all(
        engine,
        tables=[User.__table__, UserSession.__table__]
    )

    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture
def client(db_engine):
    def override_get_db():
        with Session(db_engine) as db:
            yield db

    previous_overrides = app.dependency_overrides.copy()
    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous_overrides)


@pytest.fixture
def registered_user(client):
    response = client.post("/api/register", headers=CSRF_HEADERS, json=ACCOUNT)
    assert response.status_code == 201
    return response.json()


@pytest.fixture
def logged_in_user(client, registered_user):
    response = client.post(
        "/api/login", headers=CSRF_HEADERS,
        json={"email": ACCOUNT["email"], "password": ACCOUNT["password"]}
    )
    assert response.status_code == 200
    return registered_user


@pytest.mark.parametrize("endpoint", ["register", "login", "logout"])
def test_swagger_prefills_csrf_header(client, endpoint):
    operation = client.get("/openapi.json").json()["paths"][
        f"/api/{endpoint}"
    ]["post"]
    header = next(
        parameter for parameter in operation["parameters"]
        if parameter["in"] == "header"
        and parameter["name"] == "x-csrf-protection"
    )

    assert header["examples"]["csrf"]["value"] == "1"
    assert "default" not in header["schema"]


@pytest.mark.parametrize("endpoint", ["register", "login", "logout"])
@pytest.mark.parametrize("csrf_header", [None, "", "0"])
def test_auth_rejects_missing_or_invalid_csrf_header(
    client, endpoint, csrf_header
):
    headers = (
        {} if csrf_header is None
        else {"X-CSRF-Protection": csrf_header}
    )
    response = client.post(f"/api/{endpoint}", headers=headers, json={})

    assert response.status_code == 403
    assert response.json()["detail"] == "CSRF protection header required"


def test_register_login_and_logout_with_csrf_header(client):
    headers = {"X-CSRF-Protection": "1"}
    account = {
        "username": "csrf_test_user",
        "email": "csrf_test@example.com",
        "password": "TestPassword12345"
    }
    response = client.post("/api/register", headers=headers, json=account)

    assert response.status_code == 201
    assert response.json()["username"] == account["username"]
    assert "password" not in response.json()
    assert "password_hash" not in response.json()

    response = client.post(
        "/api/login",
        headers=headers,
        json={"email": account["email"], "password": account["password"]}
    )
    assert response.status_code == 200
    assert COOKIE_NAME in client.cookies
    assert client.get("/api/me").status_code == 200

    response = client.post("/api/logout", headers=headers)
    assert response.status_code == 200
    assert COOKIE_NAME not in client.cookies
    assert client.get("/api/me").status_code == 401


def test_registration_normalizes_account_and_hashes_password(client, db_engine):
    response = client.post(
        "/api/register", headers=CSRF_HEADERS,
        json={**ACCOUNT, "username": "Mixed_CASE", "email": "Mixed@EXAMPLE.COM",
              "role": "admin"}
    )

    assert response.status_code == 201
    assert response.json()["username"] == "mixed_case"
    assert response.json()["email"] == "mixed@example.com"
    assert response.json()["role"] == "user"
    with Session(db_engine) as db:
        user = db.scalar(select(User))
        assert user.password_hash != ACCOUNT["password"]
        assert verify_password(ACCOUNT["password"], user.password_hash)


@pytest.mark.parametrize("duplicate", [
    {"username": "ROUTE_TEST_USER", "email": "different@example.com"},
    {"username": "different_user", "email": "ROUTE_TEST@EXAMPLE.COM"}
])
def test_registration_rejects_duplicate_accounts(client, registered_user, duplicate):
    response = client.post(
        "/api/register", headers=CSRF_HEADERS, json={**ACCOUNT, **duplicate}
    )
    assert response.status_code == 409


@pytest.mark.parametrize("invalid_fields", [
    {"username": "ab"}, {"username": "invalid name"},
    {"username": "x" * 51}, {"email": "invalid-email"},
    {"password": "short"}, {"password": "x" * 129}
])
def test_registration_validates_input(client, invalid_fields):
    response = client.post(
        "/api/register", headers=CSRF_HEADERS, json={**ACCOUNT, **invalid_fields}
    )
    assert response.status_code == 422


@pytest.mark.parametrize("credentials", [
    {"email": ACCOUNT["email"], "password": "IncorrectPassword123"},
    {"email": "missing@example.com", "password": ACCOUNT["password"]}
])
def test_login_rejects_invalid_credentials(client, registered_user, credentials):
    response = client.post("/api/login", headers=CSRF_HEADERS, json=credentials)
    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid email or password"
    assert COOKIE_NAME not in client.cookies


@pytest.mark.parametrize("invalid_hash", ["invalid-hash", "$argon2id$broken"])
def test_login_rejects_malformed_password_hash(
    client, db_engine, registered_user, invalid_hash
):
    with Session(db_engine) as db:
        db.get(User, registered_user["id"]).password_hash = invalid_hash
        db.commit()
    response = client.post(
        "/api/login", headers=CSRF_HEADERS,
        json={"email": ACCOUNT["email"], "password": ACCOUNT["password"]}
    )
    assert response.status_code == 401
    assert COOKIE_NAME not in client.cookies


def test_login_normalizes_email_and_sets_session_cookie(client, registered_user):
    response = client.post(
        "/api/login", headers=CSRF_HEADERS,
        json={"email": ACCOUNT["email"].upper(), "password": ACCOUNT["password"]}
    )
    assert response.status_code == 200
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie
    assert "samesite=lax" in cookie
    assert "path=/" in cookie
    assert f"max-age={SESSION_DURATION}" in cookie
    assert ("; secure" in cookie) == COOKIE_SECURE
    assert response.headers["cache-control"] == "no-store"


def test_session_contains_only_hash_and_expires_in_seven_days(
    client, db_engine, logged_in_user
):
    token = client.cookies.get(COOKIE_NAME)
    with Session(db_engine) as db:
        session = db.scalar(select(UserSession))
        assert session.user_id == logged_in_user["id"]
        assert session.token_hash == hash_token(token)
        assert session.token_hash != token
        expires_at = session.expires_at.replace(tzinfo=timezone.utc)
        seconds_left = (expires_at - datetime.now(timezone.utc)).total_seconds()
        assert SESSION_DURATION - 60 < seconds_left <= SESSION_DURATION


@pytest.mark.parametrize("endpoint", ["/api/me", "/api/admin/check"])
@pytest.mark.parametrize("token", [None, "invalid-session-token"])
def test_protected_routes_reject_missing_or_invalid_sessions(client, endpoint, token):
    if token is not None:
        client.cookies.set(COOKIE_NAME, token)
    response = client.get(endpoint)
    assert response.status_code == 401
    assert response.json()["detail"] == "Authentication required"


@pytest.mark.parametrize("endpoint", ["/api/me", "/api/admin/check"])
def test_protected_routes_reject_expired_sessions(
    client, db_engine, logged_in_user, endpoint
):
    with Session(db_engine) as db:
        session = db.scalar(select(UserSession))
        session.created_at = datetime.now(timezone.utc) - timedelta(days=8)
        session.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        db.commit()
    assert client.get(endpoint).status_code == 401


def test_me_returns_current_user_without_secrets(client, logged_in_user):
    response = client.get("/api/me")
    assert response.status_code == 200
    assert response.json() == logged_in_user
    assert response.headers["cache-control"] == "no-store"


def test_login_rotates_session_and_invalidates_previous_token(
    client, logged_in_user
):
    old_token = client.cookies.get(COOKIE_NAME)
    response = client.post(
        "/api/login", headers=CSRF_HEADERS,
        json={"email": ACCOUNT["email"], "password": ACCOUNT["password"]}
    )
    assert response.status_code == 200
    assert client.cookies.get(COOKIE_NAME) != old_token
    assert client.get("/api/me").status_code == 200
    client.cookies.clear()
    client.cookies.set(COOKIE_NAME, old_token)
    assert client.get("/api/me").status_code == 401


def test_logout_invalidates_session_even_if_old_cookie_is_reused(
    client, db_engine, logged_in_user
):
    old_token = client.cookies.get(COOKIE_NAME)
    response = client.post("/api/logout", headers=CSRF_HEADERS)
    assert response.status_code == 200
    assert COOKIE_NAME not in client.cookies
    with Session(db_engine) as db:
        assert db.scalar(select(UserSession)) is None
    client.cookies.set(COOKIE_NAME, old_token)
    assert client.get("/api/me").status_code == 401


def test_logout_is_idempotent_without_session(client):
    for _ in range(2):
        response = client.post("/api/logout", headers=CSRF_HEADERS)
        assert response.status_code == 200


def test_admin_check_rejects_regular_user(client, logged_in_user):
    response = client.get("/api/admin/check")
    assert response.status_code == 403
    assert response.json()["detail"] == "Administrator access required"


def test_admin_check_accepts_admin(client, db_engine, logged_in_user):
    with Session(db_engine) as db:
        db.get(User, logged_in_user["id"]).role = "admin"
        db.commit()
    response = client.get("/api/admin/check")
    assert response.status_code == 200
    assert response.json()["username"] == ACCOUNT["username"]


@pytest.mark.parametrize("method,endpoint,payload", [
    ("POST", "/api/register", ACCOUNT),
    ("POST", "/api/login", {
        "email": ACCOUNT["email"], "password": ACCOUNT["password"]
    }),
    ("GET", "/api/me", None),
    ("POST", "/api/logout", None),
    ("GET", "/api/admin/check", None)
])
def test_auth_routes_return_503_when_database_is_unavailable(
    client, logged_in_user, method, endpoint, payload
):
    override_get_db = app.dependency_overrides.pop(get_db)
    try:
        with patch("app.database.SessionLocal") as session_factory:
            failed_db = session_factory.return_value.__enter__.return_value
            error = OperationalError("query", {}, Exception("unavailable"))
            failed_db.scalar.side_effect = error
            failed_db.execute.side_effect = error
            response = client.request(
                method, endpoint, headers=CSRF_HEADERS, json=payload
            )
        assert response.status_code == 503
        assert response.json()["detail"] == "Database unavailable"
    finally:
        app.dependency_overrides[get_db] = override_get_db


@pytest.mark.parametrize("endpoint,payload", [
    ("/api/register", {
        **ACCOUNT, "username": "another_user", "email": "another@example.com"
    }),
    ("/api/login", {
        "email": ACCOUNT["email"], "password": ACCOUNT["password"]
    }),
    ("/api/logout", None)
])
def test_auth_routes_return_503_when_commit_fails(
    client, db_engine, logged_in_user, endpoint, payload
):
    override_get_db = app.dependency_overrides.pop(get_db)
    try:
        with (
            patch("app.database.SessionLocal", sessionmaker(bind=db_engine)),
            patch.object(
                Session, "commit",
                side_effect=OperationalError("commit", {}, Exception("unavailable"))
            )
        ):
            response = client.post(endpoint, headers=CSRF_HEADERS, json=payload)
        assert response.status_code == 503
        assert response.json()["detail"] == "Database unavailable"
    finally:
        app.dependency_overrides[get_db] = override_get_db
    # A failed transaction must leave the existing account and session intact.
    assert client.get("/api/me").status_code == 200


@pytest.mark.parametrize("method,endpoint,statuses", [
    ("post", "/api/register", {"201", "403", "409", "422", "503"}),
    ("post", "/api/login", {"200", "401", "403", "422", "503"}),
    ("get", "/api/me", {"200", "401", "503"}),
    ("post", "/api/logout", {"200", "403", "422", "503"}),
    ("get", "/api/admin/check", {"200", "401", "403", "503"})
])
def test_swagger_documents_auth_responses(client, method, endpoint, statuses):
    responses = client.get("/openapi.json").json()["paths"][endpoint][method][
        "responses"
    ]
    assert statuses <= responses.keys()


def test_registration_handles_duplicate_created_after_precheck(
    client, registered_user
):
    with patch.object(Session, "scalar", return_value=None):
        response = client.post("/api/register", headers=CSRF_HEADERS, json=ACCOUNT)
    assert response.status_code == 409


def test_failed_csrf_check_does_not_log_out_user(client, logged_in_user):
    response = client.post("/api/logout")
    assert response.status_code == 403
    assert client.get("/api/me").status_code == 200


def test_all_auth_routes_with_postgresql(client):
    suffix = uuid4().hex
    account = {
        **ACCOUNT, "username": f"route_{suffix}",
        "email": f"route_{suffix}@example.com"
    }
    previous_override = app.dependency_overrides[get_db]
    # Endpoint commits use savepoints; all test data is rolled back at the end.
    with postgres_engine.connect() as connection:
        transaction = connection.begin()

        def override_get_db():
            with Session(
                bind=connection, join_transaction_mode="create_savepoint"
            ) as db:
                yield db

        app.dependency_overrides[get_db] = override_get_db
        try:
            response = client.post(
                "/api/register", headers=CSRF_HEADERS, json=account
            )
            assert response.status_code == 201
            user_id = response.json()["id"]
            response = client.post(
                "/api/login", headers=CSRF_HEADERS,
                json={"email": account["email"], "password": account["password"]}
            )
            assert response.status_code == 200
            response = client.get("/api/me")
            assert response.status_code == 200
            assert response.json()["id"] == user_id
            assert client.get("/api/admin/check").status_code == 403

            with Session(
                bind=connection, join_transaction_mode="create_savepoint"
            ) as db:
                db.get(User, user_id).role = "admin"
                db.commit()
            assert client.get("/api/admin/check").status_code == 200
            assert client.post("/api/logout", headers=CSRF_HEADERS).status_code == 200
            assert client.get("/api/me").status_code == 401
        finally:
            app.dependency_overrides[get_db] = previous_override
            transaction.rollback()

    with Session(postgres_engine) as db:
        assert db.scalar(select(User).where(User.username == account["username"])) is None
