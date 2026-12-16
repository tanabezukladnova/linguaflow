from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import engine, get_db
from app.main import app
from app.models import Language, User, UserSession
from app.security import COOKIE_NAME, DUMMY_HASH, hash_token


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


