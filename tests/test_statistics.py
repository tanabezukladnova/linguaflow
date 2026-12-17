from app.security import COOKIE_NAME


def test_statistics_page_and_personal_summary(context):
    client, _, languages, tokens, _ = context
    headers = {"X-CSRF-Protection": "1"}
    collection = client.post(
        "/api/collections",
        headers=headers,
        json={"name": "Statistics Test", "language_id": languages[0]},
    )
    assert collection.status_code == 201
    collection_id = collection.json()["id"]
    word = client.post(
        f"/api/collections/{collection_id}/words",
        headers=headers,
        json={"original": "lernen", "translation": "учиться"},
    )
    assert word.status_code == 201
    assert 'href="/statistics"' in client.get("/dashboard").text
    page = client.get("/statistics")
    assert page.status_code == 200 and 'src="/static/js/statistics.js"' in page.text

    before = client.get("/api/statistics").json()
    assert before["summary"]["new_words"] == before["summary"]["due_words"] == 1
    assert before["summary"]["accuracy_percent"] is None

    review = client.post(
        f"/api/review/{word.json()['id']}", headers=headers, json={"is_correct": True}
    )
    assert review.status_code == 200
    response = client.get("/api/statistics", params={"days": 14})
    assert response.status_code == 200
    data = response.json()
    assert data["summary"]["learning_words"] == data["summary"]["correct_reviews"] == 1
    assert data["summary"]["due_words"] == 0
    assert data["summary"]["accuracy_percent"] == 100
    assert len(data["activity"]) == 14 and data["activity"][-1]["correct"] == 1
    assert data["collections"][0]["collection_id"] == collection_id

    client.cookies.clear()
    assert client.get("/api/statistics").status_code == 401
    assert client.get("/statistics", follow_redirects=False).headers["location"] == "/login"
    client.cookies.set(COOKIE_NAME, tokens[1])
    other = client.get("/api/statistics").json()
    assert other["collections"] == []
    assert other["summary"]["total_reviews"] == 0
