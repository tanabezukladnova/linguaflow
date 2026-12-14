


# class LanguageResponse(BaseModel):
#     model_config = ConfigDict(from_attributes=True)

#     id: int
#     name: str
#     code: str

from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field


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