import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import WordProgress
from app.security import COOKIE_NAME


CSRF = {"X-CSRF-Protection": "1"}
ENTRY = {"original": "lernen", "translation": "учиться", "example": "Wir lernen Deutsch."}


@pytest.fixture
def dictionary(context):
    client, _, languages, _, _ = context
    result = client.post("/api/collections", headers=CSRF,
                         json={"name": "Wörter", "language_id": languages[0]})
    assert result.status_code == 201
    return "/api/collections/" + str(result.json()["id"])


def test_word_lifecycle(context, dictionary):
    client, connection, languages, _, _ = context
    listing = dictionary + "/words"
    assert client.get(listing).json() == []
    assert client.get(dictionary.removeprefix("/api")).status_code == 200
    response = client.post(listing, headers=CSRF, json=ENTRY)
    assert response.status_code == 201
    word = response.json()
    url = f"/api/words/{word['id']}"
    assert client.get(url).json() == word
    assert client.get(dictionary).json()["word_count"] == 1
    assert client.post(listing, headers=CSRF, json=ENTRY).status_code == 409
    with Session(connection, join_transaction_mode="create_savepoint") as db:
        progress = db.scalar(select(WordProgress).where(WordProgress.word_id == word["id"]))
        assert progress.repetition_count == progress.interval_days == 0
        assert progress.next_review and not progress.last_review
        progress.repetition_count = 3
        db.commit()
    changed = {**ENTRY, "original": "  lernen_100%  "}
    assert client.put(url, headers=CSRF, json=changed).json()["original"] == "lernen_100%"
    language_change = {"name": "English", "language_id": languages[1]}
    assert client.put(dictionary, headers=CSRF, json=language_change).status_code == 409
    with Session(connection, join_transaction_mode="create_savepoint") as db:
        assert db.scalar(select(WordProgress.repetition_count).where(WordProgress.word_id == word["id"])) == 3
    assert client.delete(url, headers=CSRF).status_code == 204
    assert client.get(url).status_code == 404
    assert client.get(dictionary).json()["word_count"] == 0
    assert client.put(dictionary, headers=CSRF, json=language_change).status_code == 200
    with Session(connection, join_transaction_mode="create_savepoint") as db:
        assert db.scalar(select(WordProgress).where(WordProgress.word_id == word["id"])) is None


def test_word_search_validation_and_duplicate_update(context, dictionary):
    client = context[0]
    listing = dictionary + "/words"
    first = client.post(listing, headers=CSRF, json=ENTRY).json()
    second = client.post(listing, headers=CSRF, json={**ENTRY, "original": "100%_voll"}).json()
    for query in ("%", "_"):
        assert client.get(listing, params={"q": query}).json() == [second]
    assert client.get(listing, params={"q": " LERN "}).json() == [first]
    assert len(client.get(listing, params={"q": "учить"}).json()) == 2
    assert client.put(f"/api/words/{second['id']}", headers=CSRF, json=ENTRY).status_code == 409
    for bad in ({"original": " "}, {"translation": "x"*256}, {"example": "x"*2001}, {"collection_id": 1}):
        assert client.post(listing, headers=CSRF, json={**ENTRY, **bad}).status_code == 422


def test_word_access(context, dictionary):
    client, _, _, tokens, _ = context
    listing = dictionary + "/words"
    word = client.post(listing, headers=CSRF, json=ENTRY).json()
    url = f"/api/words/{word['id']}"
    writes = [("POST", listing), ("PUT", url), ("DELETE", url)]
    for method, path in writes:
        assert client.request(method, path, json=ENTRY).status_code == 403
    for token, status in ((tokens[1], 404), (None, 401)):
        client.cookies.clear()
        if token:
            client.cookies.set(COOKIE_NAME, token)
        for method, path in writes + [("GET", listing), ("GET", url)]:
            assert client.request(method, path, headers=CSRF, json=ENTRY).status_code == status
        page = client.get(dictionary.removeprefix("/api"), follow_redirects=False)
        assert page.status_code == (404 if token else 303)
