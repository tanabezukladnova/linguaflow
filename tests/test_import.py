import pytest
from sqlalchemy import event, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.csv_import import MAX_CSV_ROWS, MAX_CSV_SIZE
from app.models import Word, WordProgress
from app.security import COOKIE_NAME


CSRF = {"X-CSRF-Protection": "1"}
EXAMPLE = "original,translation\nlernen,учиться\n".encode()


@pytest.fixture
def collection_url(context):
    client, _, languages, _, _ = context
    response = client.post(
        "/api/collections",
        headers=CSRF,
        json={"name": "Импорт слов", "language_id": languages[0]},
    )
    assert response.status_code == 201
    return f"/api/collections/{response.json()['id']}"


def upload(client, collection_url, content=EXAMPLE, filename="words.csv", headers=CSRF):
    return client.post(
        collection_url + "/import",
        files={"file": (filename, content, "text/csv")},
        headers=headers,
    )


def test_import_updates_words_and_preserves_existing_progress(context, collection_url):
    client, connection, _, _, _ = context
    words_url = collection_url + "/words"
    original = client.post(
        words_url,
        headers=CSRF,
        json={"original": "lernen", "translation": "учиться", "example": "Existing"},
    ).json()
    with Session(connection, join_transaction_mode="create_savepoint") as db:
        progress = db.scalar(select(WordProgress).where(WordProgress.word_id == original["id"]))
        progress.repetition_count = 3
        progress.interval_days = 7
        db.commit()

    content = (
        "translation;original;example\r\n"
        "учиться; lernen ;Ignored\r\n"
        'помогать;helfen;"Hallo; ich helfe dir.\r\nZweite Zeile."\r\n'
        "помогать;helfen;Duplicate\r\n"
        "искать;suchen; \r\n"
    ).encode("utf-8-sig")
    response = upload(client, collection_url, content, filename="words.CSV")
    assert response.status_code == 200
    assert response.json() == {"total": 4, "added": 2, "skipped": 2}
    assert upload(client, collection_url, content).json() == {"total": 4, "added": 0, "skipped": 4}
    assert client.get(collection_url).json()["word_count"] == 3
    words = {word["original"]: word for word in client.get(words_url).json()}
    assert words["lernen"] == original
    assert words["helfen"]["example"] == "Hallo; ich helfe dir.\r\nZweite Zeile."
    assert words["suchen"]["example"] is None

    with Session(connection, join_transaction_mode="create_savepoint") as db:
        progress_rows = db.scalars(
            select(WordProgress).where(WordProgress.word_id.in_(word["id"] for word in words.values()))
        ).all()
        progress = {row.word_id: row for row in progress_rows}
        assert len(progress) == 3
        assert progress[original["id"]].repetition_count == 3
        assert progress[original["id"]].interval_days == 7
        for name in ("helfen", "suchen"):
            new_progress = progress[words[name]["id"]]
            assert new_progress.repetition_count == new_progress.interval_days == 0
            assert new_progress.next_review and new_progress.last_review is None


@pytest.mark.parametrize(("filename", "content", "status", "reason"), [
    ("words.txt", EXAMPLE, 400, "CSV-файл"),
    ("words.csv", b"", 422, "Файл пуст"),
    ("words.csv", b"original,translation\n", 422, "нет слов"),
    ("words.csv", b"original,other\nword,translation\n", 422, "столбцы"),
    ("words.csv", b"original,translation,original\na,b,c\n", 422, "столбцы"),
    ("words.csv", b"original,translation\na,\xff\n", 422, "UTF-8"),
    ("words.csv", b"original,translation\na,b\x00\n", 422, "недопустимые"),
    ("words.csv", b'original,translation\na,b\n"unclosed', 422, "формата CSV"),
    ("words.csv", EXAMPLE + b"bad,row,extra\n", 422, "Строка 3"),
    ("words.csv", EXAMPLE + b"word,   \n", 422, "поле translation"),
    ("words.csv", EXAMPLE + b"x" * 256 + b",test\n", 422, "поле original"),
    ("words.csv", b"original,translation,example\na,b," + b"x" * 2001, 422, "поле example"),
    ("words.csv", EXAMPLE + b"a,b\n" * MAX_CSV_ROWS, 422, "1000"),
    ("words.csv", b" " * (MAX_CSV_SIZE + 1), 413, "1 МБ"),
])
def test_invalid_file_leaves_collection_empty(context, collection_url, filename, content, status, reason):
    client = context[0]
    response = upload(client, collection_url, content, filename)
    assert response.status_code == status
    assert reason in response.json()["detail"]
    assert client.get(collection_url).json()["word_count"] == 0


def test_import_requires_session_csrf_and_ownership(context, collection_url):
    client, _, _, tokens, _ = context
    assert upload(client, collection_url, headers={}).status_code == 403
    assert upload(client, collection_url, headers={"X-CSRF-Protection": "0"}).status_code == 403
    client.cookies.clear()
    assert upload(client, collection_url).status_code == 401
    client.cookies.set(COOKIE_NAME, tokens[1])
    assert upload(client, collection_url).status_code == 404
    client.cookies.clear()
    client.cookies.set(COOKIE_NAME, tokens[0])
    assert client.get(collection_url + "/words").json() == []


def test_import_rolls_back_words_if_progress_cannot_be_saved(context, collection_url):
    client = context[0]

    def fail_progress(session, flush_context, instances):
        if any(isinstance(item, WordProgress) for item in session.new):
            # The bulk insert has already run in this transaction.
            assert session.scalar(select(Word.id).where(Word.original == "lernen")) is not None
            raise SQLAlchemyError("Simulated progress write failure")

    event.listen(Session, "before_flush", fail_progress)
    try:
        assert upload(client, collection_url).status_code == 500
    finally:
        event.remove(Session, "before_flush", fail_progress)
    assert client.get(collection_url + "/words").json() == []
    assert upload(client, collection_url).json() == {"total": 1, "added": 1, "skipped": 0}


def test_dictionary_page_links_to_downloadable_csv(context, collection_url):
    client = context[0]
    page = client.get(collection_url.removeprefix("/api"))
    assert page.status_code == 200
    assert f'action="{collection_url}/import"' in page.text
    assert 'enctype="multipart/form-data"' in page.text
    assert 'href="/static/examples/words.csv"' in page.text
    example = client.get("/static/examples/words.csv")
    assert example.status_code == 200
    response = upload(client, collection_url, example.content)
    assert response.status_code == 200
    assert response.json()["added"] > 0
