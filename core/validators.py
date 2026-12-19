"""Input validation with Pydantic."""
from __future__ import annotations

import re

from pydantic import BaseModel, EmailStr, ValidationError, field_validator, model_validator

MAX_PASSWORD_BYTES = 72  # bcrypt's hard limit


def _clean_email(value):
    return value.strip().lower() if isinstance(value, str) else value


class RegisterInput(BaseModel):
    full_name: str
    email: EmailStr
    password: str
    confirm_password: str

    _email = field_validator("email", mode="before")(_clean_email)

    @field_validator("full_name")
    @classmethod
    def _check_name(cls, v: str) -> str:
        v = " ".join(v.split())
        if not 2 <= len(v) <= 100:
            raise ValueError("Please enter your full name (2 to 100 characters).")
        return v

    @field_validator("password")
    @classmethod
    def _check_password(cls, v: str) -> str:
        if len(v.encode("utf-8")) > MAX_PASSWORD_BYTES:
            raise ValueError("Password is too long (maximum 72 characters).")
        if len(v) < 8 or not re.search(r"[A-Za-z]", v) or not re.search(r"\d", v):
            raise ValueError("Password must be at least 8 characters and include letters and numbers.")
        return v

    @model_validator(mode="after")
    def _passwords_match(self):
        if self.password != self.confirm_password:
            raise ValueError("Passwords do not match.")
        return self


class LoginInput(BaseModel):
    email: EmailStr
    password: str

    _email = field_validator("email", mode="before")(_clean_email)

    @field_validator("password")
    @classmethod
    def _check_password(cls, v: str) -> str:
        if not v:
            raise ValueError("Please enter your password.")
        if len(v.encode("utf-8")) > MAX_PASSWORD_BYTES:
            raise ValueError("Incorrect email or password.")
        return v


def friendly_errors(exc: ValidationError) -> list[str]:
    """Turn Pydantic errors into short messages for non-technical users."""
    messages: list[str] = []
    for err in exc.errors():
        field = err["loc"][0] if err["loc"] else ""
        msg = "Please enter a valid email address." if field == "email" else err["msg"].removeprefix("Value error, ")
        if msg not in messages:
            messages.append(msg)
    return messages