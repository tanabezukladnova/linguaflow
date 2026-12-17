


# class LanguageResponse(BaseModel):
#     model_config = ConfigDict(from_attributes=True)

#     id: int
#     name: str
#     code: str

from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, StringConstraints

from typing import Annotated


class LanguageResponse(BaseModel):
    id: int
    name: str
    code: str

    model_config = ConfigDict(from_attributes=True)


class UserRegister(BaseModel):
    username: str = Field(
        min_length=3,
        max_length=50,
        pattern=r"^[a-zA-Z0-9_]+$"
    )

    email: EmailStr = Field(max_length=255)

    password: str = Field(
        min_length=12,
        max_length=128
    )


class UserLogin(BaseModel):
    email: EmailStr = Field(max_length=255)

    password: str = Field(
        min_length=1,
        max_length=128
    )


class UserResponse(BaseModel):
    id: int
    username: str
    email: EmailStr
    role: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)

class CollectionCreate(BaseModel):
    name: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True,
            min_length=1,
            max_length=100
        )
    ]

    language_id: int = Field(gt=0)

    description: str | None = Field(
        default=None,
        max_length=2000
    )

    model_config = ConfigDict(extra="forbid")


class CollectionUpdate(CollectionCreate):
    pass


class CollectionResponse(BaseModel):
    word_count: int
    id: int
    name: str
    description: str | None
    language_id: int
    language: LanguageResponse
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


WordText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]


class WordCreate(BaseModel):
    original: WordText
    translation: WordText
    example: str | None = Field(default=None, max_length=2000)

    model_config = ConfigDict(extra="forbid")


class WordUpdate(WordCreate):
    pass


class WordResponse(BaseModel):
    id: int
    collection_id: int
    original: str
    translation: str
    example: str | None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class WordImportResponse(BaseModel):
    total: int
    added: int
    skipped: int


class ReviewCardResponse(BaseModel):
    word: WordResponse
    collection_name: str
    language_name: str
    next_review: datetime


class ReviewAnswer(BaseModel):
    is_correct: bool = Field(strict=True)

    model_config = ConfigDict(extra="forbid")


class ReviewResult(BaseModel):
    word_id: int
    is_correct: bool
    repetition_count: int
    interval_days: int
    next_review: datetime
    last_review: datetime
