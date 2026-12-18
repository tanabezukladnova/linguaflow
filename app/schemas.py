


# class LanguageResponse(BaseModel):
#     model_config = ConfigDict(from_attributes=True)

#     id: int
#     name: str
#     code: str

from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, StringConstraints

from typing import Annotated

from pydantic import StrictBool

from datetime import date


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
    is_correct: StrictBool
    model_config = ConfigDict(
        extra="forbid"
    )


class ReviewResult(BaseModel):
    word_id: int
    is_correct: bool
    repetition_count: int

    interval_days: int
    next_review: datetime
    last_review: datetime



class StatisticsSummary(BaseModel):
    collection_count: int

    total_words: int
    new_words: int
    learning_words: int

    mastered_words: int
    due_words: int

    total_reviews: int
    correct_reviews: int

    incorrect_reviews: int
    accuracy_percent: float | None


class CollectionStatistics(BaseModel):
    collection_id: int

    name: str
    language_name: str
    total_words: int
    new_words: int
    learning_words: int
    mastered_words: int
    due_words: int
    mastered_percent: float


class DailyStatistics(BaseModel):
    day: date
    total: int
    correct: int
    incorrect: int


class StatisticsResponse(BaseModel):
    summary: StatisticsSummary
    collections: list[CollectionStatistics]
    activity: list[DailyStatistics]
    days: int
    timezone: str = "UTC"


class LanguageCreate(BaseModel):

    name: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True,
            min_length=1,
            max_length=100
        )
    ]

    code: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True,
            min_length=2,
            max_length=10,
            pattern=r"^[a-z]{2,3}(-[a-z0-9]{2,6})?$"
        )
    ]

    model_config = ConfigDict(
        extra="forbid"
    )


class LanguageUpdate(LanguageCreate):
    pass


class AdminUsersResponse(BaseModel):

    items: list[UserResponse]

    total: int

    limit: int

    offset: int


class AdminStatisticsResponse(BaseModel):

    users: int

    admins: int

    languages: int

    collections: int

    words: int

    reviews: int