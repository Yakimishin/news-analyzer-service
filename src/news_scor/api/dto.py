import re
from datetime import UTC, datetime
from typing import Literal
from urllib.parse import urlsplit, urlunsplit
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_serializer, field_validator

AnalysisRunStatus = Literal["queued", "processing", "completed", "partial_completed", "failed"]

RFC3339_DATETIME_PATTERN = re.compile(
    r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})$"
)


class InputNewsItem(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    company_name: str = Field(min_length=1, max_length=255)
    location: str = Field(min_length=1, max_length=255)
    industry: str = Field(min_length=1, max_length=255)
    title: str = Field(min_length=1, max_length=500)
    text: str = Field(min_length=1, max_length=20000)
    source_url: str = Field(min_length=1)
    published_at: datetime

    @field_validator("source_url")
    @classmethod
    def validate_ru_source_url(cls, value: str) -> str:
        parts = urlsplit(value)

        if parts.scheme not in {"http", "https"}:
            raise ValueError("source_url must use http or https scheme")

        try:
            hostname = parts.hostname
            port = parts.port
        except ValueError as error:
            raise ValueError("source_url must contain a valid hostname and port") from error

        if hostname is None:
            raise ValueError("source_url must contain a hostname")

        normalized_hostname = hostname.rstrip(".").lower()
        labels = normalized_hostname.split(".")

        if len(labels) < 2 or any(label == "" for label in labels):
            raise ValueError("source_url hostname must contain at least two DNS labels")

        if labels[-1] != "ru":
            raise ValueError("source_url hostname must belong to .ru domain")

        netloc = normalized_hostname
        if port is not None:
            netloc = f"{netloc}:{port}"

        return urlunsplit((parts.scheme, netloc, parts.path, parts.query, parts.fragment))

    @field_validator("published_at", mode="before")
    @classmethod
    def validate_published_at(cls, value: object) -> object:
        if not isinstance(value, str):
            return value

        trimmed_value = value.strip()
        if not RFC3339_DATETIME_PATTERN.fullmatch(trimmed_value):
            raise ValueError("published_at must be RFC 3339 datetime with explicit timezone")

        normalized_value = trimmed_value.replace("Z", "+00:00")
        parsed_value = datetime.fromisoformat(normalized_value)

        if parsed_value.tzinfo is None:
            raise ValueError("published_at must contain timezone")

        return parsed_value.astimezone(UTC)

    @field_validator("published_at")
    @classmethod
    def normalize_published_at_to_utc(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            raise ValueError("published_at must contain timezone")

        return value.astimezone(UTC)


class AnalysisRunCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    news: list[InputNewsItem] = Field(min_length=1, max_length=100)


class AnalysisRunCreateResponse(BaseModel):
    analysis_id: UUID
    status: Literal["queued"]


class AnalysisRunStatusResponse(BaseModel):
    analysis_id: UUID
    status: AnalysisRunStatus
    total_news: int
    processed_news: int
    failed_news: int
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    error_message: str | None

    @field_serializer("created_at", "started_at", "finished_at")
    def serialize_datetime(self, value: datetime | None) -> str | None:
        if value is None:
            return None

        return value.astimezone(UTC).isoformat().replace("+00:00", "Z")
