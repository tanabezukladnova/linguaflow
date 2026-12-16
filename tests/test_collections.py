from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import engine, get_db
from app.main import app
from app.models import Collection, Language, ReviewHistory, User, UserSession, Word, WordProgress
from app.security import COOKIE_NAME, DUMMY_HASH, hash_token


HEADERS = {"X-CSRF-Protection": "1"}
PAYLOAD = {"name": "Немецкий A1", "description": "Основная лексика"}


@pytest.fixture
def context():
    # Real PostgreSQL constraints and cascades; every test rolls back its data.
    with engine.connect() as connection:
        transaction = connection.begin()

        def override_db():
            with Session(bind=connection, join_transaction_mode="create_savepoint") as db:
                yield db

        previous = app.dependency_overrides.copy()
        app.dependency_overrides[get_db] = override_db
        try:
            with Session(bind=connection, join_transaction_mode="create_savepoint") as db:
                languages = db.scalars(select(Language).order_by(Language.id)).all()
                assert len(languages) >= 2, "Load sql/seed.sql before running integration tests"
                language_ids = [language.id for language in languages]
                tokens = []
                user_ids = []
                for _ in range(2):
                    suffix = uuid4().hex
                    user = User(username=f"col_{suffix}", email=f"col_{suffix}@example.com", password_hash=DUMMY_HASH)
                    db.add(user)
                    db.flush()
                    token = uuid4().hex
                    db.add(UserSession(user_id=user.id, token_hash=hash_token(token), expires_at=datetime.now(timezone.utc) + timedelta(days=1)))
                    tokens.append(token)
                    user_ids.append(user.id)
                db.commit()
            with TestClient(app) as client:
                client.cookies.set(COOKIE_NAME, tokens[0])
                yield client, connection, language_ids, tokens, user_ids
        finally:
            app.dependency_overrides.clear()
            app.dependency_overrides.update(previous)
            transaction.rollback()


def create(client, language_id, **fields):
    response = client.post("/api/collections", headers=HEADERS, json={**PAYLOAD, "language_id": language_id, **fields})
    assert response.status_code == 201, response.text
    return response.json()


def test_collection_crud_and_persistence(context):
    client, connection, languages, _, users = context
    collection = create(client, languages[0], name="  Немецкий A1  ")
    collection_id = collection["id"]
    assert collection["name"] == PAYLOAD["name"]
    assert collection["language"]["id"] == languages[0]
    assert "user_id" not in collection
    with Session(bind=connection, join_transaction_mode="create_savepoint") as db:
        assert db.get(Collection, collection_id).user_id == users[0]
    response = client.get("/api/collections")
    assert response.status_code == 200
    assert response.json() == [collection]
    assert response.headers["cache-control"] == "no-store"
    assert client.get(f"/api/collections/{collection_id}").json() == collection

    changed = {"name": "IT Vocabulary", "description": None, "language_id": languages[1]}
    response = client.put(f"/api/collections/{collection_id}", headers=HEADERS, json=changed)
    assert response.status_code == 200
    assert response.json()["language"]["id"] == languages[1]
    assert all(response.json()[key] == value for key, value in changed.items())
    with Session(bind=connection, join_transaction_mode="create_savepoint") as db:
        stored = db.get(Collection, collection_id)
        assert stored.name == changed["name"]
        assert stored.language_id == languages[1]

    response = client.delete(f"/api/collections/{collection_id}", headers=HEADERS)
    assert response.status_code == 204
    assert response.content == b""
    assert client.get(f"/api/collections/{collection_id}").status_code == 404
    assert client.get("/api/collections").json() == []


def test_collection_duplicate_and_update_conflict(context):
    client, _, languages, _, _ = context
    first = create(client, languages[0])
    duplicate = client.post("/api/collections", headers=HEADERS, json={**PAYLOAD, "language_id": languages[0]})
    assert duplicate.status_code == 409
    second = create(client, languages[0], name="Другая коллекция")
    response = client.put(f"/api/collections/{second['id']}", headers=HEADERS, json={**PAYLOAD, "language_id": languages[0]})
    assert response.status_code == 409
    assert client.get(f"/api/collections/{second['id']}").json()["name"] == second["name"]
    assert client.get(f"/api/collections/{first['id']}").status_code == 200
    create(client, languages[1])  # Same name is allowed for another language.


def test_collection_language_filter(context):
    client, _, languages, _, _ = context
    first = create(client, languages[0])
    second = create(client, languages[1])
    assert client.get(f"/api/collections?language_id={languages[0]}").json() == [first]
    assert client.get(f"/api/collections?language_id={languages[1]}").json() == [second]
    assert client.get("/api/collections?language_id=2147483647").json() == []


def test_collection_owner(context):
    client, _, languages, tokens, _ = context
    owned = create(client, languages[0])
    client.cookies.clear()
    client.cookies.set(COOKIE_NAME, tokens[1])
    assert client.get("/api/collections").json() == []
    assert client.get(f"/api/collections?language_id={languages[0]}").json() == []
    url = f"/api/collections/{owned['id']}"
    for method in ("GET", "PUT", "DELETE"):
        response = client.request(method, url, headers=HEADERS, json={**PAYLOAD, "language_id": languages[0]})
        assert response.status_code == 404
    other = create(client, languages[0])  # Same name is allowed for another owner.
    client.cookies.clear()
    client.cookies.set(COOKIE_NAME, tokens[0])
    assert client.get("/api/collections").json() == [owned]
    assert client.get(url).json() == owned
    assert client.get(f"/api/collections/{other['id']}").status_code == 404


@pytest.mark.parametrize("method,path", [
    ("GET", ""), ("GET", "/1"), ("POST", ""), ("PUT", "/1"), ("DELETE", "/1")
])
def test_collections_require_authentication(context, method, path):
    client, _, languages, _, _ = context
    client.cookies.clear()
    response = client.request(method, f"/api/collections{path}", headers=HEADERS, json={**PAYLOAD, "language_id": languages[0]})
    assert response.status_code == 401


@pytest.mark.parametrize("method", ["POST", "PUT", "DELETE"])
@pytest.mark.parametrize("header", [None, "0"])
def test_collection_writes_require_csrf(context, method, header):
    client, _, languages, _, _ = context
    owned = create(client, languages[0])
    response = client.request(method, "/api/collections" + ("" if method == "POST" else f"/{owned['id']}"), headers={} if header is None else {"X-CSRF-Protection": header}, json={**PAYLOAD, "language_id": languages[0]})
    assert response.status_code == 403
    assert client.get(f"/api/collections/{owned['id']}").json() == owned


@pytest.mark.parametrize("fields", [
    {"name": ""}, {"name": "   "}, {"name": "x" * 101},
    {"language_id": 0}, {"language_id": -1},
    {"description": "x" * 2001}, {"user_id": 999}, {"language": {"id": 1}}
])
def test_collection_validation(context, fields):
    client, _, languages, _, _ = context
    response = client.post("/api/collections", headers=HEADERS, json={**PAYLOAD, "language_id": languages[0], **fields})
    assert response.status_code == 422
    assert client.get("/api/collections").json() == []


def test_collection_unknown_language_and_missing_id(context):
    client, _, languages, _, _ = context
    response = client.post("/api/collections", headers=HEADERS, json={**PAYLOAD, "language_id": 2147483647})
    assert response.status_code == 404
    owned = create(client, languages[0])
    response = client.put(f"/api/collections/{owned['id']}", headers=HEADERS, json={**PAYLOAD, "language_id": 2147483647})
    assert response.status_code == 404
    assert client.get(f"/api/collections/{owned['id']}").json() == owned
    for method in ("GET", "PUT", "DELETE"):
        response = client.request(method, "/api/collections/2147483647", headers=HEADERS, json={**PAYLOAD, "language_id": languages[0]})
        assert response.status_code == 404


def test_delete_collection_cascades_in_postgres(context):
    client, connection, languages, _, _ = context
    owned = create(client, languages[0])
    with Session(bind=connection, join_transaction_mode="create_savepoint") as db:
        word = Word(collection_id=owned["id"], original="Hallo", translation="Привет")
        db.add(word)
        db.flush()
        word_id = word.id
        db.add(WordProgress(word_id=word_id))
        db.add(ReviewHistory(word_id=word_id, is_correct=True))
        db.commit()
    assert client.delete(f"/api/collections/{owned['id']}", headers=HEADERS).status_code == 204
    with Session(bind=connection, join_transaction_mode="create_savepoint") as db:
        assert db.get(Word, word_id) is None
        for model in (WordProgress, ReviewHistory):
            assert db.scalar(select(func.count()).select_from(model).where(model.word_id == word_id)) == 0


def test_collections_html_and_swagger(context):
    client, _, _, _, _ = context
    page = client.get("/collections")
    assert page.status_code == 200
    assert "Мои коллекции" in page.text
    assert '/static/js/collections.js' in page.text
    assert page.headers["cache-control"] == "no-store"
    assert 'href="/collections"' in client.get("/dashboard").text
    paths = client.get("/openapi.json").json()["paths"]
    assert {"get", "post"} <= paths["/api/collections"].keys()
    assert {"get", "put", "delete"} <= paths["/api/collections/{collection_id}"].keys()
    for path, method in (("/api/collections", "post"), ("/api/collections/{collection_id}", "put"), ("/api/collections/{collection_id}", "delete")):
        operation = paths[path][method]
        header = next(p for p in operation["parameters"] if p["name"] == "x-csrf-protection")
        assert header["examples"]["csrf"]["value"] == "1"
    client.cookies.clear()
    response = client.get("/collections", follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"] == "/login"
