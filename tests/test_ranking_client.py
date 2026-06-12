import inspect

from news_scor.services import llm_ranking
from news_scor.services.llm_ranking import (
    FakeRankingClient,
    LlmRankingResponse,
    NewsRankingPayload,
    RankingClient,
)


def news_payload(title: str = "Заголовок новости") -> NewsRankingPayload:
    return NewsRankingPayload(
        company_name="ПАО Сбербанк",
        location="Москва",
        industry="Банки",
        title=title,
        text="Текст новости",
        source_url="https://example.ru/news/1",
        published_at="2026-06-12T10:30:00Z",
    )


def test_fake_ranking_client_satisfies_ranking_client_contract() -> None:
    client: RankingClient = FakeRankingClient()

    assert isinstance(client, RankingClient)
    assert isinstance(client.rank_news(news_payload()), LlmRankingResponse)


def test_fake_ranking_client_returns_deterministic_default_response() -> None:
    client = FakeRankingClient()
    first_response = client.rank_news(news_payload("Первая новость"))
    second_response = client.rank_news(news_payload("Вторая новость"))

    assert first_response == second_response
    assert first_response.sentiment_score == 0
    assert first_response.sentiment_label == "neutral"
    assert first_response.confidence == 1.0
    assert first_response.negative_factors == []
    assert first_response.positive_factors == []


def test_fake_ranking_client_returns_predefined_responses_in_order() -> None:
    client = FakeRankingClient(
        responses=(
            {
                "sentiment_score": -60,
                "sentiment_label": "negative",
                "confidence": 0.9,
                "explanation": "Первый ответ.",
                "negative_factors": ["судебный риск"],
                "positive_factors": [],
            },
            {
                "sentiment_score": 45,
                "sentiment_label": "positive",
                "confidence": 0.8,
                "explanation": "Второй ответ.",
                "negative_factors": [],
                "positive_factors": ["рост прибыли"],
            },
        ),
    )

    first_response = client.rank_news(news_payload("Первая новость"))
    second_response = client.rank_news(news_payload("Вторая новость"))
    third_response = client.rank_news(news_payload("Третья новость"))

    assert first_response.sentiment_score == -60
    assert second_response.sentiment_score == 45
    assert third_response.sentiment_score == 45
    assert client.calls == [
        news_payload("Первая новость"),
        news_payload("Вторая новость"),
        news_payload("Третья новость"),
    ]


def test_fake_ranking_client_does_not_use_news_text_heuristics() -> None:
    client = FakeRankingClient()

    assert client.rank_news(news_payload("Плохая новость")) == client.rank_news(
        news_payload("Хорошая новость"),
    )


def test_ranking_client_module_does_not_import_openrouter_or_network_clients() -> None:
    source = inspect.getsource(llm_ranking)

    assert "openai" not in source
    assert "requests" not in source
    assert "httpx" not in source
    assert "socket" not in source
