from pathlib import Path

import pytest

from news_scor.config.settings import SettingsLoadError, load_settings

REQUIRED_ENV = {
    "APP_ENV": "test",
    "LOG_LEVEL": "INFO",
    "DATABASE_URL": "postgresql+psycopg://example_user:example_pass@postgres:5432/example_db",
    "REDIS_URL": "redis://redis:6379/0",
    "OPENROUTER_API_KEY": "test_openrouter_value",
    "OPENROUTER_BASE_URL": "https://openrouter.example/api/v1",
    "OPENROUTER_MODEL": "test-model",
}


def test_load_settings_reads_required_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    _set_required_env(monkeypatch)

    settings = load_settings()

    assert settings.app_env == "test"
    assert settings.log_level == "INFO"
    assert settings.database_url == REQUIRED_ENV["DATABASE_URL"]
    assert settings.redis_url == REQUIRED_ENV["REDIS_URL"]
    assert settings.openrouter_api_key.get_secret_value() == REQUIRED_ENV["OPENROUTER_API_KEY"]
    assert str(settings.openrouter_api_key) != REQUIRED_ENV["OPENROUTER_API_KEY"]
    assert settings.openrouter_base_url == REQUIRED_ENV["OPENROUTER_BASE_URL"]
    assert settings.openrouter_model == REQUIRED_ENV["OPENROUTER_MODEL"]


def test_load_settings_reports_missing_variables_without_values(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    _clear_required_env(monkeypatch)
    monkeypatch.chdir(tmp_path)

    with pytest.raises(SettingsLoadError) as error:
        load_settings()

    message = str(error.value)

    for variable in REQUIRED_ENV:
        assert variable in message

    for value in REQUIRED_ENV.values():
        assert value not in message


def test_env_example_contains_only_required_placeholder_values() -> None:
    values = _read_env_example_values()

    assert set(values) == set(REQUIRED_ENV)
    assert values["APP_ENV"] == "local"
    assert values["LOG_LEVEL"] == "INFO"
    assert values["DATABASE_URL"] == "replace_with_postgresql_connection_url"
    assert values["REDIS_URL"] == "replace_with_redis_url"
    assert values["OPENROUTER_API_KEY"] == "replace_with_openrouter_api_key"
    assert values["OPENROUTER_BASE_URL"] == "replace_with_openrouter_base_url"
    assert values["OPENROUTER_MODEL"] == "replace_with_openrouter_model"


def _set_required_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for variable, value in REQUIRED_ENV.items():
        monkeypatch.setenv(variable, value)


def _clear_required_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for variable in REQUIRED_ENV:
        monkeypatch.delenv(variable, raising=False)


def _read_env_example_values() -> dict[str, str]:
    lines = Path(".env.example").read_text(encoding="utf-8").splitlines()
    values: dict[str, str] = {}

    for line in lines:
        if not line or line.startswith("#"):
            continue
        variable, value = line.split("=", maxsplit=1)
        values[variable] = value

    return values
