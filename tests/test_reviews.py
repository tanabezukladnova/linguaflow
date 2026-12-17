from datetime import datetime, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ReviewHistory, WordProgress
from app.security import COOKIE_NAME


CSRF = {"X-CSRF-Protection": "1"}


def create_word(client, language_id, name):
    collection = client.post(
        "/api/collections", headers=CSRF, json={"name": name, "language_id": language_id}
    )
    assert collection.status_code == 201
    collection_id = collection.json()["id"]
    word = client.post(
        f"/api/collections/{collection_id}/words",
        headers=CSRF,
        json={"original": "lernen", "translation": "учиться"},
    )
    assert word.status_code == 201
    return collection_id, word.json()["id"]


@pytest.mark.parametrize("correct", [True, False])
def test_review_updates_progress_and_history(context, correct):
    client, connection, languages, _, _ = context
    collection_id, word_id = create_word(client, languages[0], "Мой словарь")
    _, other_word_id = create_word(client, languages[0], "Другой словарь")
    due = client.get("/api/review")
    assert due.status_code == 200 and due.headers["cache-control"] == "no-store"
    assert {card["word"]["id"] for card in due.json()} == {word_id, other_word_id}
    filtered = client.get("/api/review", params={"collection_id": collection_id})
    assert [card["word"]["id"] for card in filtered.json()] == [word_id]

    url = f"/api/review/{word_id}"
    assert client.post(url, json={"is_correct": correct}).status_code == 403
    response = client.post(url, headers=CSRF, json={"is_correct": correct})
    assert response.status_code == 200
    result = response.json()
    assert result["repetition_count"] == 1
    assert result["interval_days"] == (1 if correct else 0)
    delay = datetime.fromisoformat(result["next_review"]) - datetime.fromisoformat(result["last_review"])
    assert delay == (timedelta(days=1) if correct else timedelta(minutes=10))
    assert client.get("/api/review", params={"collection_id": collection_id}).json() == []
    assert client.post(url, headers=CSRF, json={"is_correct": correct}).status_code == 409

    with Session(connection, join_transaction_mode="create_savepoint") as db:
        progress = db.scalar(select(WordProgress).where(WordProgress.word_id == word_id))
        history = db.scalars(select(ReviewHistory).where(ReviewHistory.word_id == word_id)).all()
        assert progress.repetition_count == 1
        assert len(history) == 1 and history[0].is_correct is correct
        assert history[0].reviewed_at == progress.last_review


def test_review_pages_and_api_respect_collection_ownership(context):
    client, _, languages, tokens, _ = context
    collection_id, word_id = create_word(client, languages[0], "Мой словарь")
    dashboard = client.get("/dashboard")
    assert 'href="/review"' in dashboard.text
    assert client.get("/review").status_code == 200
    dictionary = client.get(f"/collections/{collection_id}")
    url = f"/review?collection_id={collection_id}"
    assert f'href="{url}"' in dictionary.text
    page = client.get(url)
    assert page.status_code == 200
    assert f'data-collection-id="{collection_id}"' in page.text
    assert 'src="/static/js/review.js"' in page.text

    client.cookies.clear()
    assert client.get(url, follow_redirects=False).headers["location"] == "/login"
    assert client.get("/api/review").status_code == 401
    client.cookies.set(COOKIE_NAME, tokens[1])
    assert client.get(url).status_code == 404
    assert client.get("/api/review", params={"collection_id": collection_id}).status_code == 404
    assert client.post(f"/api/review/{word_id}", headers=CSRF, json={"is_correct": True}).status_code == 404

from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.database import SessionLocal

from app.models import (
    WordProgress,
    ReviewHistory
)


HEADERS = {
    "X-CSRF-Protection": "1"
}


def create_word(client, collection_name="Review Test"):

    languages = client.get("/api/languages").json()

    language = next(
        item for item in languages
        if item["code"] == "de"
    )

    response = client.post(
        "/api/collections",
        json={
            "name": collection_name,
            "language_id": language["id"]
        },
        headers=HEADERS
    )

    assert response.status_code == 201

    collection_id = response.json()["id"]

    response = client.post(
        f"/api/collections/{collection_id}/words",
        json={
            "original": "lernen",
            "translation": "учиться"
        },
        headers=HEADERS
    )

    assert response.status_code == 201

    return response.json()["id"], collection_id


def test_correct_review(create_client):

    client = create_client()

    word_id, collection_id = create_word(client)

    response = client.get("/api/review")

    assert response.status_code == 200

    assert len(response.json()) == 1

    response = client.post(
        f"/api/review/{word_id}",
        json={"is_correct": True},
        headers=HEADERS
    )

    assert response.status_code == 200

    result = response.json()

    assert result["repetition_count"] == 1

    assert result["interval_days"] == 1

    assert client.get("/api/review").json() == []

    # повторный ответ должен быть отклонён
    response = client.post(
        f"/api/review/{word_id}",
        json={"is_correct": True},
        headers=HEADERS
    )

    assert response.status_code == 409

    with SessionLocal() as db:

        history = db.scalars(
            select(ReviewHistory).where(
                ReviewHistory.word_id == word_id
            )
        ).all()

        assert len(history) == 1

        assert history[0].is_correct is True


def test_wrong_review(create_client):

    client = create_client()

    word_id, collection_id = create_word(client)

    with SessionLocal() as db:

        progress = db.scalar(
            select(WordProgress).where(
                WordProgress.word_id == word_id
            )
        )

        progress.interval_days = 8

        progress.repetition_count = 3

        progress.next_review = (
            datetime.now(timezone.utc)
            - timedelta(minutes=1)
        )

        db.commit()

    response = client.post(
        f"/api/review/{word_id}",
        json={"is_correct": False},
        headers=HEADERS
    )

    assert response.status_code == 200

    result = response.json()

    assert result["interval_days"] == 0

    assert result["repetition_count"] == 4

    with SessionLocal() as db:

        progress = db.scalar(
            select(WordProgress).where(
                WordProgress.word_id == word_id
            )
        )

        assert (
            progress.next_review - progress.last_review
        ) == timedelta(minutes=10)


def test_review_owner(create_client):

    first_client = create_client()

    second_client = create_client()

    word_id, collection_id = create_word(
        first_client
    )

    response = second_client.get("/api/review")

    assert response.status_code == 200

    assert response.json() == []

    response = second_client.get(
        "/api/review",
        params={"collection_id": collection_id}
    )

    assert response.status_code == 404

    response = second_client.post(
        f"/api/review/{word_id}",
        json={"is_correct": True},
        headers=HEADERS
    )

    assert response.status_code == 404


def test_review_collection_filter(create_client):

    client = create_client()

    first_word_id, first_collection_id = create_word(
        client,
        "First collection"
    )

    second_word_id, second_collection_id = create_word(
        client,
        "Second collection"
    )

    response = client.get("/api/review")

    assert len(response.json()) == 2

    response = client.get(
        "/api/review",
        params={
            "collection_id": first_collection_id
        }
    )

    assert response.status_code == 200

    cards = response.json()

    assert len(cards) == 1

    assert cards[0]["word"]["id"] == first_word_id