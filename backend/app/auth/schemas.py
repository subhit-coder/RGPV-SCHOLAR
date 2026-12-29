"""Strict external contracts. Role assignments never come from the client."""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, SecretStr, model_validator


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


class Email(Input):
    email: EmailStr


class Login(Email):
    password: SecretStr = Field(min_length=1, max_length=256)


class Register(Login):
    password: SecretStr = Field(min_length=12, max_length=256)


class Proof(Input):
    # Either the token_hash in an email confirmation link or the email and its OTP.
    token_hash: SecretStr | None = Field(default=None, min_length=20, max_length=512)
    email: EmailStr | None = None
    token: SecretStr | None = Field(default=None, min_length=6, max_length=10)

    @model_validator(mode="after")
    def check_proof(self):
        if self.token_hash and not self.email and not self.token:
            return self
        if (
            self.email
            and self.token
            and self.token.get_secret_value().isascii()
            and self.token.get_secret_value().isdigit()
            and not self.token_hash
        ):
            return self
        raise ValueError("Provide a confirmation hash or the email and its code")

    def payload(self, purpose: str) -> dict:
        if self.token_hash:
            return {"type": purpose, "token_hash": self.token_hash.get_secret_value()}
        return {"type": purpose, "email": str(self.email), "token": self.token.get_secret_value()}


class Reset(Proof):
    new_password: SecretStr = Field(min_length=12, max_length=256)


class Tokens(BaseModel):
    access_token: str = Field(min_length=1, max_length=8192, repr=False)
    expires_in: int = Field(gt=0)
    token_type: Literal["bearer"] = "bearer"


class Session(Tokens):
    refresh_token: SecretStr = Field(min_length=1, max_length=4096)


class ProfileUpdate(Input):
    display_name: str | None = Field(default=None, min_length=1, max_length=120)
    language: Literal["en", "hi", "hinglish"] | None = None

    @model_validator(mode="after")
    def validate_update(self):
        if not self.model_fields_set or ("language" in self.model_fields_set and not self.language):
            raise ValueError("Provide a valid profile update")
        if self.display_name is not None and not self.display_name.strip():
            raise ValueError("Name cannot be blank")
        return self


class Account(BaseModel):
    id: UUID
    display_name: str | None
    language: str
    roles: list[Literal["student", "reviewer", "admin", "uploader"]]
