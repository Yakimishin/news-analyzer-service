import pytest
from pydantic import ValidationError

from news_scor.api.dto import AnalysisRunCreateRequest


def test_valid_request_body_passes_and_trims_strings() -> None:
    request = AnalysisRunCreateRequest.model_validate(
        {
            "news": [
                {
                    "company_name": "  ПАО Сбербанк  ",
                    "location": "  Москва  ",
                    "industry": "  Банки  ",
                    "title": "  Сбербанк сообщил о росте прибыли  ",
                    "text": "  Текст новости  ",
                    "source_url": "  https://www.rbc.ru/example  ",
                    "published_at": "  2026-06-12T10:30:00Z  ",
                }
            ]
        }
    )

    item = request.news[0]

    assert item.company_name == "ПАО Сбербанк"
    assert item.location == "Москва"
    assert item.industry == "Банки"
    assert item.title == "Сбербанк сообщил о росте прибыли"
    assert item.text == "Текст новости"
    assert item.source_url == "https://www.rbc.ru/example"
    assert item.published_at == "2026-06-12T10:30:00Z"


def test_raw_json_array_is_rejected() -> None:
    with pytest.raises(ValidationError):
        AnalysisRunCreateRequest.model_validate([_valid_news_item()])


def test_empty_news_list_is_rejected() -> None:
    with pytest.raises(ValidationError):
        AnalysisRunCreateRequest.model_validate({"news": []})


def test_batch_with_more_than_100_news_is_rejected() -> None:
    with pytest.raises(ValidationError):
        AnalysisRunCreateRequest.model_validate({"news": [_valid_news_item() for _ in range(101)]})


def test_unknown_top_level_field_is_rejected() -> None:
    with pytest.raises(ValidationError):
        AnalysisRunCreateRequest.model_validate({"news": [_valid_news_item()], "unexpected": True})


def test_unknown_news_field_and_client_news_id_are_rejected() -> None:
    item = _valid_news_item()
    item["news_id"] = "client-id"

    with pytest.raises(ValidationError):
        AnalysisRunCreateRequest.model_validate({"news": [item]})


def test_missing_required_news_field_is_rejected() -> None:
    item = _valid_news_item()
    del item["title"]

    with pytest.raises(ValidationError):
        AnalysisRunCreateRequest.model_validate({"news": [item]})


@pytest.mark.parametrize(
    ("field_name", "value"),
    [
        ("company_name", ""),
        ("location", "   "),
        ("industry", "   "),
        ("title", ""),
        ("text", "   "),
        ("source_url", ""),
        ("published_at", "   "),
        ("company_name", "а" * 256),
        ("location", "а" * 256),
        ("industry", "а" * 256),
        ("title", "а" * 501),
        ("text", "а" * 20001),
    ],
    ids=[
        "empty-company-name",
        "blank-location",
        "blank-industry",
        "empty-title",
        "blank-text",
        "empty-source-url",
        "blank-published-at",
        "too-long-company-name",
        "too-long-location",
        "too-long-industry",
        "too-long-title",
        "too-long-text",
    ],
)
def test_empty_and_too_long_string_fields_are_rejected(field_name: str, value: str) -> None:
    item = _valid_news_item()
    item[field_name] = value

    with pytest.raises(ValidationError):
        AnalysisRunCreateRequest.model_validate({"news": [item]})


def _valid_news_item() -> dict[str, str]:
    return {
        "company_name": "ПАО Сбербанк",
        "location": "Москва",
        "industry": "Банки",
        "title": "Сбербанк сообщил о росте прибыли",
        "text": "Текст новости",
        "source_url": "https://www.rbc.ru/example",
        "published_at": "2026-06-12T10:30:00Z",
    }
