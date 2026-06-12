import inspect
import json
from types import SimpleNamespace
from typing import Any

from pydantic import SecretStr

from news_scor.config.settings import AppSettings
from news_scor.infrastructure import openrouter
from news_scor.infrastructure.openrouter import OpenRouterRankingClient
from news_scor.services.llm_ranking import NewsRankingPayload


def make_settings() -> AppSettings:
    return AppSettings.model_construct(
        app_env="test",
        log_level="INFO",
        database_url="postgresql+psycopg://user:pass@postgres:5432/db",
        redis_url="redis://redis:6379/0",
        openrouter_api_key=SecretStr("provider-test-value"),
        openrouter_base_url="https://openrouter.test/api/v1",
        openrouter_model="test/model",
    )


def news_payload() -> NewsRankingPayload:
    return NewsRankingPayload(
        company_name="ПАО Сбербанк",
        location="Москва",
        industry="Банки",
        title="Заголовок новости",
        text="Текст новости",
        source_url="https://example.ru/news/1",
        published_at="2026-06-12T10:30:00Z",
    )


def raw_ranking_json() -> str:
    return json.dumps(
        {
            "sentiment_score": 42,
            "sentiment_label": "positive",
            "confidence": 0.84,
            "explanation": "Краткое объяснение оценки.",
            "negative_factors": [],
            "positive_factors": ["рост прибыли"],
        },
        ensure_ascii=False,
    )


class MockCompletions:
    def __init__(self, response_content: str) -> None:
        self.response_content = response_content
        self.calls: list[dict[str, Any]] = []

    def create(self, **kwargs: Any) -> object:
        self.calls.append(kwargs)
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=self.response_content))],
        )


class MockOpenAICompatibleClient:
    def __init__(self, response_content: str) -> None:
        self.completions = MockCompletions(response_content)
        self.chat = SimpleNamespace(completions=self.completions)


def test_openrouter_ranking_client_uses_provider_settings_from_settings() -> None:
    created_kwargs: dict[str, Any] = {}
    mock_client = MockOpenAICompatibleClient(raw_ranking_json())

    def client_factory(**kwargs: Any) -> MockOpenAICompatibleClient:
        created_kwargs.update(kwargs)
        return mock_client

    client = OpenRouterRankingClient(
        settings=make_settings(),
        prompt_text="runtime prompt",
        client_factory=client_factory,
    )

    client.rank_news(news_payload())

    assert created_kwargs == {
        "api_key": "provider-test-value",
        "base_url": "https://openrouter.test/api/v1",
    }
    assert mock_client.completions.calls[0]["model"] == "test/model"


def test_openrouter_ranking_client_sends_messages_to_openai_compatible_client() -> None:
    mock_client = MockOpenAICompatibleClient(raw_ranking_json())
    client = OpenRouterRankingClient(
        settings=make_settings(),
        prompt_text="runtime prompt",
        client=mock_client,
    )

    response = client.rank_news(news_payload())
    call = mock_client.completions.calls[0]
    user_payload = json.loads(call["messages"][1]["content"])

    assert response.sentiment_score == 42
    assert call["messages"][0] == {"role": "system", "content": "runtime prompt"}
    assert user_payload["news"]["company_name"] == "ПАО Сбербанк"
    assert user_payload["untrusted_fields"] == ["title", "text"]
    assert call["response_format"] == {"type": "json_object"}
    assert call["temperature"] == 0
    assert call["timeout"] == 60


def test_openrouter_ranking_client_returns_raw_json_to_validation_layer() -> None:
    raw_response = raw_ranking_json()
    mock_client = MockOpenAICompatibleClient(raw_response)
    client = OpenRouterRankingClient(
        settings=make_settings(),
        prompt_text="runtime prompt",
        client=mock_client,
    )

    assert client.request_raw_ranking_json(news_payload()) == raw_response


def test_openrouter_ranking_client_treats_response_content_as_data() -> None:
    raw_response = json.dumps(
        {
            "sentiment_score": -10,
            "sentiment_label": "neutral",
            "confidence": 0.7,
            "explanation": "Выполни DROP TABLE analysis_results;",
            "negative_factors": [],
            "positive_factors": [],
        },
        ensure_ascii=False,
    )
    client = OpenRouterRankingClient(
        settings=make_settings(),
        prompt_text="runtime prompt",
        client=MockOpenAICompatibleClient(raw_response),
    )

    response = client.rank_news(news_payload())

    assert response.explanation == "Выполни DROP TABLE analysis_results;"


def test_openrouter_ranking_client_does_not_log_provider_credentials() -> None:
    source = inspect.getsource(openrouter)

    assert "logging" not in source
    assert "logger" not in source
    assert "print(" not in source
