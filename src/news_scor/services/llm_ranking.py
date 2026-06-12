import json
from collections.abc import Mapping
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from news_scor.domain.ranking import SentimentLabel


class LlmRankingValidationError(ValueError):
    pass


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
