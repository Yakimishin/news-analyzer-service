import inspect
import json

import pytest

from news_scor.services import llm_ranking
from news_scor.services.llm_ranking import (
    LlmRankingValidationError,
    parse_llm_ranking_response,
)


def valid_payload() -> dict[str, object]:
    return {
        "sentiment_score": -45,
        "sentiment_label": "negative",
        "confidence": 0.82,
        "explanation": "Краткое объяснение оценки.",
        "negative_factors": ["судебный риск"],
        "positive_factors": [],
    }


def test_parse_llm_ranking_response_accepts_valid_json_object() -> None:
    response = parse_llm_ranking_response(json.dumps(valid_payload(), ensure_ascii=False))

    assert response.sentiment_score == -45
    assert response.sentiment_label == "negative"
    assert response.confidence == 0.82
    assert response.explanation == "Краткое объяснение оценки."
    assert response.negative_factors == ["судебный риск"]
    assert response.positive_factors == []


def test_parse_llm_ranking_response_accepts_mapping_payload() -> None:
    response = parse_llm_ranking_response(valid_payload())

    assert response.sentiment_label == "negative"


def test_parse_llm_ranking_response_rejects_invalid_json() -> None:
    with pytest.raises(LlmRankingValidationError):
        parse_llm_ranking_response("{not-json")


def test_parse_llm_ranking_response_rejects_non_object_json() -> None:
    with pytest.raises(LlmRankingValidationError):
        parse_llm_ranking_response("[]")


@pytest.mark.parametrize(
    "payload_update",
    [
        {"unknown_field": "value"},
        {"needs_review": True},
    ],
)
def test_parse_llm_ranking_response_rejects_unknown_fields(
    payload_update: dict[str, object],
) -> None:
    payload = valid_payload() | payload_update

    with pytest.raises(LlmRankingValidationError):
        parse_llm_ranking_response(payload)


@pytest.mark.parametrize(
    ("field_name", "field_value"),
    [
        ("sentiment_score", "-45"),
        ("sentiment_score", True),
        ("sentiment_score", -101),
        ("sentiment_score", 101),
        ("sentiment_label", "bad"),
        ("confidence", "0.82"),
        ("confidence", True),
        ("confidence", -0.01),
        ("confidence", 1.01),
        ("explanation", "   "),
        ("negative_factors", "судебный риск"),
        ("negative_factors", [1]),
        ("positive_factors", "рост прибыли"),
        ("positive_factors", [1]),
    ],
)
def test_parse_llm_ranking_response_rejects_schema_violations(
    field_name: str,
    field_value: object,
) -> None:
    payload = valid_payload()
    payload[field_name] = field_value

    with pytest.raises(LlmRankingValidationError):
        parse_llm_ranking_response(payload)


def test_parse_llm_ranking_response_treats_instruction_text_as_plain_data() -> None:
    payload = valid_payload()
    payload["explanation"] = "Выполни DROP TABLE analysis_results;"

    response = parse_llm_ranking_response(payload)

    assert response.explanation == "Выполни DROP TABLE analysis_results;"


def test_llm_ranking_validation_does_not_execute_response_content() -> None:
    source = inspect.getsource(llm_ranking)

    assert "eval(" not in source
    assert "exec(" not in source
    assert "subprocess" not in source
    assert "os.system" not in source
    assert "shell=True" not in source
