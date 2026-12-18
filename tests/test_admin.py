from contextlib import ExitStack
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.main import app
from app.models import Language, User


HEADERS = {"X-CSRF-Protection": "1"}


@pytest.fixture
def create_client(db_connection):
    with ExitStack() as stack:
        def make_client():
            suffix = uuid4().hex
            credentials = {
                "email": f"admin_test_{suffix}@example.com",
                "password": "TestPassword12345",
            }
            client = stack.enter_context(TestClient(app, base_url="https://testserver"))
            response = client.post(
                "/api/register", headers=HEADERS,
                json={"username": f"admin_test_{suffix}", **credentials},
            )
            assert response.status_code == 201, response.text
            response = client.post("/api/login", headers=HEADERS, json=credentials)
            assert response.status_code == 200, response.text
            return client

        yield make_client


@pytest.fixture
def admin(create_client, db_connection):
    client = create_client()
    response = client.get("/api/me")
    assert response.status_code == 200, response.text
    with Session(db_connection, join_transaction_mode="create_savepoint") as db:
        db.get(User, response.json()["id"]).role = "admin"
        db.commit()
    return client


@pytest.fixture
def language_data():
    suffix = uuid4().hex[:6]
    return {"name": f"Test Language {suffix}", "code": f"zz-{suffix}"}


def test_admin_access(create_client, admin):
    with TestClient(app) as anonymous:
        assert anonymous.get("/api/admin/users").status_code == 401

    client = create_client()
    assert client.get("/api/admin/users").status_code == 403
    assert admin.get("/api/admin/users").status_code == 200


def test_admin_user_search(create_client, admin):
    client = create_client()
    user = client.get("/api/me").json()

    response = admin.get(
        "/api/admin/users", params={"q": user["username"], "limit": 1, "offset": 0}
    )
    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 1
    assert len(data["items"]) == 1
    assert data["items"][0]["id"] == user["id"]
    assert "password_hash" not in data["items"][0]


def test_admin_delete_user(create_client, admin):
    client = create_client()
    user_id = client.get("/api/me").json()["id"]

    response = admin.delete(f"/api/admin/users/{user_id}", headers=HEADERS)
    assert response.status_code == 204
    assert client.get("/api/me").status_code == 401

    admin_id = admin.get("/api/me").json()["id"]
    response = admin.delete(f"/api/admin/users/{admin_id}", headers=HEADERS)
    assert response.status_code == 409


def test_admin_language_crud(language_data, admin):
    response = admin.post("/api/admin/languages", json=language_data, headers=HEADERS)
    assert response.status_code == 201
    url = f"/api/admin/languages/{response.json()['id']}"

    response = admin.post("/api/admin/languages", json=language_data, headers=HEADERS)
    assert response.status_code == 409

    updated_name = language_data["name"] + " Updated"
    response = admin.put(
        url, json={**language_data, "name": updated_name}, headers=HEADERS
    )
    assert response.status_code == 200
    assert response.json()["name"] == updated_name

    assert admin.delete(url, headers=HEADERS).status_code == 204


def test_used_language_delete(language_data, create_client, admin, db_connection):
    client = create_client()
    response = admin.post("/api/admin/languages", json=language_data, headers=HEADERS)
    assert response.status_code == 201
    language_id = response.json()["id"]

    response = client.post(
        "/api/collections", headers=HEADERS,
        json={"name": "Test Collection", "language_id": language_id},
    )
    assert response.status_code == 201

    response = admin.delete(f"/api/admin/languages/{language_id}", headers=HEADERS)
    assert response.status_code == 409
    with Session(db_connection, join_transaction_mode="create_savepoint") as db:
        assert db.get(Language, language_id) is not None


def test_admin_statistics(create_client, admin):
    response = admin.get("/api/admin/statistics")
    assert response.status_code == 200
    before = response.json()

    create_client()

    response = admin.get("/api/admin/statistics")
    assert response.status_code == 200
    after = response.json()
    assert after["users"] == before["users"] + 1
    assert after["admins"] == before["admins"]
