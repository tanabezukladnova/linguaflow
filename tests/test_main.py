
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)

def test_health():
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "app": "LinguaFlow"}

def test_home():
    response = client.get("/")
    assert response.status_code == 200
    assert "LinguaFlow" in response.text

def test_db_health():
    response = client.get("/api/db-health")

    assert response.status_code == 200
    assert response.json()["database"] == "connected"


def test_languages():
    response = client.get("/api/languages")

    assert response.status_code == 200

    languages = response.json()

    assert isinstance(languages, list)
    assert len(languages) > 0

    assert any(
        language["code"] == "de"
        for language in languages
    )