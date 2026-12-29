"""Read configuration from process variables and the optional repository .env."""

import re
from pathlib import Path
from typing import Literal, Self

from pydantic import FilePath, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=REPO_ROOT / ".env",
        env_file_encoding="utf-8-sig",
        extra="forbid",
        frozen=True,
        hide_input_in_errors=True,
    )

    app_env: Literal["development", "test", "staging", "production"] = "development"
    supabase_db_host: str | None = None
    supabase_db_user: str | None = None
    supabase_db_password: SecretStr | None = None
    supabase_db_ca: FilePath | None = None
    supabase_publishable_key: SecretStr | None = None
    supabase_storage_key: SecretStr | None = None
    web_origin: str = "http://127.0.0.1:5173"

    @property
    def auth_url(self) -> str | None:
        if not self.supabase_db_host or not self.supabase_db_user:
            return None
        if self.supabase_db_host.endswith(".pooler.supabase.com"):
            ref = self.supabase_db_user.split(".")[-1]
        else:
            ref = self.supabase_db_host.split(".")[1]
        return f"https://{ref}.supabase.co/auth/v1"

    @model_validator(mode="after")
    def validate_auth(self) -> Self:
        server_key = self.supabase_storage_key
        if server_key is not None and not re.fullmatch(
            r"sb_secret_[A-Za-z0-9_-]{20,}", server_key.get_secret_value()
        ):
            raise ValueError("Expected a server-only Supabase secret key")
        key = self.supabase_publishable_key
        if key is not None and not re.fullmatch(
            r"sb_publishable_[a-zA-Z0-9_-]+", key.get_secret_value()
        ):
            raise ValueError("Only a Supabase publishable key may be used for Auth")
        if not re.fullmatch(
            r"https://[a-zA-Z0-9.-]+(:[0-9]+)?|http://(127\.0\.0\.1|localhost):[0-9]+",
            self.web_origin,
        ):
            raise ValueError("Set WEB_ORIGIN to a single trusted origin without a trailing slash")
        if (
            self.app_env in {"staging", "production"}
            and key
            and not self.web_origin.startswith("https://")
        ):
            raise ValueError("Configure an HTTPS web origin for hosted authentication")
        return self

    @model_validator(mode="after")
    def validate_database(self) -> Self:
        host, user = self.supabase_db_host, self.supabase_db_user
        password, ca = self.supabase_db_password, self.supabase_db_ca
        if all(value is None for value in (host, user, password, ca)):
            return self
        if not (host and user and password and ca and ca.is_absolute()):
            raise ValueError("Provide all database settings and an absolute CA certificate path")

        role = r"[a-z_][a-z0-9_]*"
        if re.fullmatch(r"[a-z0-9-]+\.pooler\.supabase\.com", host):
            if not re.fullmatch(rf"{role}\.[a-z0-9]+", user):
                raise ValueError("Session pooler user must include the project reference")
        elif re.fullmatch(r"db\.[a-z0-9]+\.supabase\.co", host):
            if not re.fullmatch(role, user):
                raise ValueError("Direct connection requires a role without a project suffix")
        else:
            raise ValueError("Use a Supabase Session pooler or direct database hostname")
        if self.app_env != "development" and user.partition(".")[0] == "postgres":
            raise ValueError("Use a dedicated database role outside local development")
        return self
