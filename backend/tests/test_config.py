import pytest
from pydantic import ValidationError

from app.core.config import REPO_ROOT, Settings
from app.main import create_app


def test_default_is_development(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("APP_ENV", raising=False)
    assert Settings(_env_file=None).app_env == "development"


def test_process_overrides_example_file(monkeypatch: pytest.MonkeyPatch) -> None:
    env_file = REPO_ROOT / ".env.example"
    assert env_file.is_file()
    monkeypatch.delenv("APP_ENV", raising=False)
    example = Settings(_env_file=env_file)
    assert "app_env" in example.model_fields_set
    assert example.app_env == "development"
    monkeypatch.setenv("APP_ENV", "test")
    assert Settings(_env_file=env_file).app_env == "test"


def test_invalid_environment_fails_startup_without_echo(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "invalid-value")
    with pytest.raises(ValidationError) as error:
        create_app()
    assert "invalid-value" not in str(error.value)
