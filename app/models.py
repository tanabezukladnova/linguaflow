
from datetime import datetime

from sqlalchemy import (
    String,
    Text,
    Boolean,
    DateTime,
    ForeignKey,
    Identity,
    CheckConstraint,
    UniqueConstraint,
    Index,
    func, select
)
from sqlalchemy.orm import Mapped, column_property, mapped_column, relationship

from app.database import Base


# пользователи
class User(Base):
    __tablename__ = "users"

    __table_args__ = (
        CheckConstraint("role in ('user', 'admin')"),
        {"schema": "linguaflow"}
    )

    id: Mapped[int] = mapped_column(
        Identity(always=True),
        primary_key=True
    )

    username: Mapped[str] = mapped_column(
        String(50), unique=True, nullable=False
    )

    email: Mapped[str] = mapped_column(
        String(255), unique=True, nullable=False
    )

    password_hash: Mapped[str] = mapped_column(
        Text, nullable=False
    )

    role: Mapped[str] = mapped_column(
        String(20), server_default="user"
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now()
    )


# иностранные языки
class Language(Base):
    __tablename__ = "languages"
    __table_args__ = {"schema": "linguaflow"}

    id: Mapped[int] = mapped_column(
        Identity(always=True),
        primary_key=True
    )

    name: Mapped[str] = mapped_column(
        String(100), unique=True, nullable=False
    )

    code: Mapped[str] = mapped_column(
        String(10), unique=True, nullable=False
    )


# коллекции слов
class Collection(Base):
    __tablename__ = "collections"

    __table_args__ = (
        UniqueConstraint("user_id", "language_id", "name"),
        Index("idx_collections_language_id", "language_id"),
        {"schema": "linguaflow"}
    )

    id: Mapped[int] = mapped_column(
        Identity(always=True),
        primary_key=True
    )

    user_id: Mapped[int] = mapped_column(
        ForeignKey(
            "linguaflow.users.id",
            ondelete="CASCADE"
        )
    )

    language_id: Mapped[int] = mapped_column(
        ForeignKey(
            "linguaflow.languages.id",
            ondelete="RESTRICT"
        )
    )

    name: Mapped[str] = mapped_column(String(100))

    description: Mapped[str | None] = mapped_column(Text)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now()
    )


    language: Mapped["Language"] = relationship(lazy="selectin")
    user: Mapped["User"] = relationship()


# иностранные слова
class Word(Base):
    __tablename__ = "words"

    __table_args__ = (
        UniqueConstraint(
            "collection_id",
            "original",
            "translation"
        ),
        {"schema": "linguaflow"}
    )

    id: Mapped[int] = mapped_column(
        Identity(always=True),
        primary_key=True
    )

    collection_id: Mapped[int] = mapped_column(
        ForeignKey(
            "linguaflow.collections.id",
            ondelete="CASCADE"
        )
    )

    original: Mapped[str] = mapped_column(String(255))

    collection: Mapped["Collection"] = relationship()
    progress: Mapped["WordProgress | None"] = relationship(
        cascade="all, delete-orphan", passive_deletes=True
    )

    translation: Mapped[str] = mapped_column(String(255))

    example: Mapped[str | None] = mapped_column(Text)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now()
    )


# прогресс изучения
class WordProgress(Base):
    __tablename__ = "word_progress"

    __table_args__ = (
        CheckConstraint("repetition_count >= 0"),
        CheckConstraint("interval_days >= 0"),
        Index("idx_progress_next_review", "next_review"),
        {"schema": "linguaflow"}
    )

    id: Mapped[int] = mapped_column(
        Identity(always=True),
        primary_key=True
    )

    word_id: Mapped[int] = mapped_column(
        ForeignKey(
            "linguaflow.words.id",
            ondelete="CASCADE"
        ),
        unique=True
    )

    repetition_count: Mapped[int] = mapped_column(
        server_default="0"
    )

    interval_days: Mapped[int] = mapped_column(
        server_default="0"
    )

    next_review: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now()
    )

    last_review: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )


# история повторений
Collection.word_count = column_property(
    select(func.count(Word.id))
    .where(Word.collection_id == Collection.id)
    .correlate_except(Word)
    .scalar_subquery()
)


class ReviewHistory(Base):
    __tablename__ = "review_history"

    __table_args__ = (
        Index("idx_history_word_id", "word_id"),
        {"schema": "linguaflow"}
    )

    id: Mapped[int] = mapped_column(
        Identity(always=True),
        primary_key=True
    )

    word_id: Mapped[int] = mapped_column(
        ForeignKey(
            "linguaflow.words.id",
            ondelete="CASCADE"
        )
    )

    is_correct: Mapped[bool] = mapped_column(Boolean)

    reviewed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now()
    )


# сессии авторизации
class UserSession(Base):
    __tablename__ = "sessions"

    __table_args__ = (
        CheckConstraint("expires_at > created_at"),
        Index("idx_sessions_user_id", "user_id"),
        {"schema": "linguaflow"}
    )

    id: Mapped[int] = mapped_column(
        Identity(always=True),
        primary_key=True
    )

    user_id: Mapped[int] = mapped_column(
        ForeignKey(
            "linguaflow.users.id",
            ondelete="CASCADE"
        )
    )

    token_hash: Mapped[str] = mapped_column(
        Text, unique=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now()
    )

    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True)
    )
