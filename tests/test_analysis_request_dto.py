import socket
from datetime import UTC, datetime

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
    assert item.published_at == datetime(2026, 6, 12, 10, 30, tzinfo=UTC)


@pytest.mark.parametrize(
    "source_url",
    [
        "https://www.rbc.ru/news",
        "https://tass.ru/news",
        "https://sub.example.ru/news",
        "https://WWW.RBC.RU./news",
    ],
)
def test_ru_source_url_is_accepted_and_normalized(source_url: str) -> None:
    item = _valid_news_item()
    item["source_url"] = source_url

    request = AnalysisRunCreateRequest.model_validate({"news": [item]})

    assert request.news[0].source_url.startswith("https://")
    assert request.news[0].source_url.split("/", maxsplit=3)[2].endswith(".ru")


@pytest.mark.parametrize(
    "source_url",
    [
        "https://example.com/news",
        "ftp://example.ru/news",
        "https://example.ru.com/news",
        "https:///news",
        "https://ru/news",
    ],
)
def test_non_ru_or_invalid_source_url_is_rejected(source_url: str) -> None:
    item = _valid_news_item()
    item["source_url"] = source_url

    with pytest.raises(ValidationError):
        AnalysisRunCreateRequest.model_validate({"news": [item]})


@pytest.mark.parametrize(
    ("published_at", "expected"),
    [
        ("2026-06-12T10:30:00Z", datetime(2026, 6, 12, 10, 30, tzinfo=UTC)),
        ("2026-06-12T13:30:00+03:00", datetime(2026, 6, 12, 10, 30, tzinfo=UTC)),
    ],
)
def test_published_at_with_timezone_is_accepted_and_normalized_to_utc(
    published_at: str,
    expected: datetime,
) -> None:
    item = _valid_news_item()
    item["published_at"] = published_at

    request = AnalysisRunCreateRequest.model_validate({"news": [item]})

    assert request.news[0].published_at == expected


@pytest.mark.parametrize(
    "published_at",
    [
        "2026-06-12 10:30:00",
        "2026-06-12",
        "2026-06-12T10:30:00",
    ],
)
def test_published_at_without_timezone_or_rfc3339_separator_is_rejected(
    published_at: str,
) -> None:
    item = _valid_news_item()
    item["published_at"] = published_at

    with pytest.raises(ValidationError):
        AnalysisRunCreateRequest.model_validate({"news": [item]})


def test_source_url_validation_does_not_perform_dns_lookup(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fail_getaddrinfo(*args: object, **kwargs: object) -> None:
        raise AssertionError("source_url validation must not perform DNS lookup")

    monkeypatch.setattr(socket, "getaddrinfo", fail_getaddrinfo)

    AnalysisRunCreateRequest.model_validate({"news": [_valid_news_item()]})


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
