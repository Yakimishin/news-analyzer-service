import json
import time
from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal, Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from news_scor.domain.ranking import SentimentLabel

DEFAULT_NEWS_RANKING_PROMPT_PATH = (
    Path(__file__).resolve().parents[3] / "prompts" / "news_ranking.md"
)
MAX_LLM_RANKING_ATTEMPTS = 3
LLM_RETRY_BACKOFF_SECONDS = (1, 2)
LLM_REQUEST_TIMEOUT_SECONDS = 60


class LlmRankingValidationError(ValueError):
    pass


class PromptConfigurationError(RuntimeError):
    pass


@runtime_checkable
class RankingClient(Protocol):
    def rank_news(self, news_payload: "NewsRankingPayload") -> "LlmRankingResponse":
        pass


@dataclass(frozen=True)
class NewsRankingPayload:
    company_name: str
    location: str
    industry: str
    title: str
    text: str
    source_url: str
    published_at: str


@dataclass(frozen=True)
class LlmRankingOperationResult:
    status: Literal["completed", "failed"]
    attempt_count: int
    response: "LlmRankingResponse | None"
    error_message: str | None


class LlmRankingResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    sentiment_score: int = Field(ge=-100, le=100)
    sentiment_label: SentimentLabel
    confidence: float = Field(ge=0, le=1)
    explanation: str = Field(min_length=1)
    negative_factors: list[str]
    positive_factors: list[str]

    @field_validator("sentiment_score", mode="before")
    @classmethod
    def validate_sentiment_score_is_integer(cls, value: object) -> object:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError("sentiment_score must be an integer")

        return value

    @field_validator("confidence", mode="before")
    @classmethod
    def validate_confidence_is_number(cls, value: object) -> object:
        if isinstance(value, bool) or not isinstance(value, int | float):
            raise ValueError("confidence must be a number")

        return value

    @field_validator("explanation")
    @classmethod
    def validate_explanation_is_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("explanation must not be blank")

        return value.strip()

    @field_validator("negative_factors", "positive_factors", mode="before")
    @classmethod
    def validate_factors_are_string_arrays(cls, value: object) -> object:
        if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
            raise ValueError("factors must be arrays of strings")

        return value


def rank_news_with_retry(
    *,
    ranking_client: RankingClient,
    news_payload: NewsRankingPayload,
    sleep: Callable[[float], None] = time.sleep,
) -> LlmRankingOperationResult:
    for attempt_number in range(1, MAX_LLM_RANKING_ATTEMPTS + 1):
        if attempt_number > 1:
            sleep(LLM_RETRY_BACKOFF_SECONDS[attempt_number - 2])

        try:
            response = ranking_client.rank_news(news_payload)
        except Exception:
            continue

        return LlmRankingOperationResult(
            status="completed",
            attempt_count=attempt_number,
            response=response,
            error_message=None,
        )

    return LlmRankingOperationResult(
        status="failed",
        attempt_count=MAX_LLM_RANKING_ATTEMPTS,
        response=None,
        error_message="LLM ranking failed after 3 attempts.",
    )


class FakeRankingClient:
    def __init__(
        self,
        responses: tuple[LlmRankingResponse | Mapping[str, Any] | str, ...] | None = None,
    ) -> None:
        configured_responses = responses or (_default_fake_response(),)
        self._responses = tuple(
            _coerce_ranking_response(response) for response in configured_responses
        )
        self.calls: list[NewsRankingPayload] = []

    def rank_news(self, news_payload: NewsRankingPayload) -> LlmRankingResponse:
        self.calls.append(news_payload)
        response_index = min(len(self.calls) - 1, len(self._responses) - 1)
        return self._responses[response_index]


def load_news_ranking_prompt(
    path: Path = DEFAULT_NEWS_RANKING_PROMPT_PATH,
) -> str:
    try:
        prompt_text = path.read_text(encoding="utf-8")
    except FileNotFoundError as error:
        msg = "News ranking prompt file is missing."
        raise PromptConfigurationError(msg) from error

    if not prompt_text.strip():
        msg = "News ranking prompt file is empty."
        raise PromptConfigurationError(msg)

    return prompt_text


def build_news_ranking_payload(
    *,
    company_name: str,
    location: str,
    industry: str,
    title: str,
    text: str,
    source_url: str,
    published_at: datetime | str,
) -> NewsRankingPayload:
    return NewsRankingPayload(
        company_name=company_name,
        location=location,
        industry=industry,
        title=title,
        text=text,
        source_url=source_url,
        published_at=_serialize_published_at(published_at),
    )


def build_news_ranking_messages(
    *,
    prompt_text: str,
    news_payload: NewsRankingPayload,
) -> tuple[dict[str, str], dict[str, str]]:
    user_payload = {
        "news": asdict(news_payload),
        "untrusted_fields": ["title", "text"],
    }

    return (
        {"role": "system", "content": prompt_text},
        {
            "role": "user",
            "content": json.dumps(user_payload, ensure_ascii=False, separators=(",", ":")),
        },
    )


def parse_llm_ranking_response(raw_response: str | Mapping[str, Any]) -> LlmRankingResponse:
    payload = _load_json_object(raw_response)
    try:
        return LlmRankingResponse.model_validate(payload)
    except ValidationError as error:
        msg = "LLM ranking response does not match the required schema."
        raise LlmRankingValidationError(msg) from error


def _load_json_object(raw_response: str | Mapping[str, Any]) -> dict[str, Any]:
    if isinstance(raw_response, str):
        try:
            loaded_payload = json.loads(raw_response)
        except json.JSONDecodeError as error:
            msg = "LLM ranking response must be valid JSON."
            raise LlmRankingValidationError(msg) from error
    elif isinstance(raw_response, Mapping):
        loaded_payload = dict(raw_response)
    else:
        msg = "LLM ranking response must be a JSON object."
        raise LlmRankingValidationError(msg)

    if not isinstance(loaded_payload, dict):
        msg = "LLM ranking response must be a JSON object."
        raise LlmRankingValidationError(msg)

    return loaded_payload


def _coerce_ranking_response(
    response: LlmRankingResponse | Mapping[str, Any] | str,
) -> LlmRankingResponse:
    if isinstance(response, LlmRankingResponse):
        return response

    return parse_llm_ranking_response(response)


def _default_fake_response() -> LlmRankingResponse:
    return LlmRankingResponse(
        sentiment_score=0,
        sentiment_label="neutral",
        confidence=1.0,
        explanation="Детерминированный ответ fake ranking client.",
        negative_factors=[],
        positive_factors=[],
    )


def _serialize_published_at(value: datetime | str) -> str:
    if isinstance(value, str):
        return value

    return value.astimezone(UTC).isoformat().replace("+00:00", "Z")
