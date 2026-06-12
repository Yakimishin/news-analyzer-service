from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict


class SettingsLoadError(RuntimeError):
    """Ошибка загрузки обязательной конфигурации приложения."""


class AppSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="forbid",
    )

    app_env: Literal["local", "test", "production"] = Field(validation_alias="APP_ENV")
    log_level: str = Field(min_length=1, validation_alias="LOG_LEVEL")
    database_url: str = Field(min_length=1, validation_alias="DATABASE_URL")
    redis_url: str = Field(min_length=1, validation_alias="REDIS_URL")
    openrouter_api_key: SecretStr = Field(min_length=1, validation_alias="OPENROUTER_API_KEY")
    openrouter_base_url: str = Field(min_length=1, validation_alias="OPENROUTER_BASE_URL")
    openrouter_model: str = Field(min_length=1, validation_alias="OPENROUTER_MODEL")


def load_settings() -> AppSettings:
    try:
        return AppSettings()
    except ValidationError as error:
        missing_variables = _collect_missing_variables(error)
        if missing_variables:
            message = (
                "Не удалось загрузить настройки приложения. "
                "Отсутствуют обязательные переменные окружения: "
                f"{', '.join(missing_variables)}."
            )
        else:
            message = (
                "Не удалось загрузить настройки приложения. "
                "Проверьте обязательные переменные окружения."
            )
        raise SettingsLoadError(message) from None


@lru_cache
def get_settings() -> AppSettings:
    return load_settings()


def _collect_missing_variables(error: ValidationError) -> list[str]:
    missing_variables: list[str] = []

    for item in error.errors(include_url=False, include_context=False, include_input=False):
        location = item.get("loc", ())
        if item.get("type") == "missing" and location:
            missing_variables.append(str(location[0]))

    return sorted(set(missing_variables))
