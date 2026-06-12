from collections.abc import Iterable

from news_scor.services.llm_ranking import (
    LlmRankingResponse,
    NewsRankingPayload,
    rank_news_with_retry,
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


def ranking_response(score: int = 10) -> LlmRankingResponse:
    return LlmRankingResponse(
        sentiment_score=score,
        sentiment_label="neutral",
        confidence=0.8,
        explanation="Краткое объяснение.",
        negative_factors=[],
        positive_factors=[],
    )


class ScriptedRankingClient:
    def __init__(self, outcomes: Iterable[LlmRankingResponse | Exception]) -> None:
        self._outcomes = tuple(outcomes)
        self.calls: list[NewsRankingPayload] = []

    def rank_news(self, payload: NewsRankingPayload) -> LlmRankingResponse:
        self.calls.append(payload)
        outcome = self._outcomes[min(len(self.calls) - 1, len(self._outcomes) - 1)]
        if isinstance(outcome, Exception):
            raise outcome

        return outcome


def test_rank_news_with_retry_returns_success_without_retry() -> None:
    client = ScriptedRankingClient([ranking_response()])
    sleep_calls: list[float] = []

    result = rank_news_with_retry(
        ranking_client=client,
        news_payload=news_payload(),
        sleep=sleep_calls.append,
    )

    assert result.status == "completed"
    assert result.attempt_count == 1
    assert result.response == ranking_response()
    assert result.error_message is None
    assert len(client.calls) == 1
    assert sleep_calls == []


def test_rank_news_with_retry_retries_after_transient_error() -> None:
    client = ScriptedRankingClient([TimeoutError("provider timeout"), ranking_response(20)])
    sleep_calls: list[float] = []

    result = rank_news_with_retry(
        ranking_client=client,
        news_payload=news_payload(),
        sleep=sleep_calls.append,
    )

    assert result.status == "completed"
    assert result.attempt_count == 2
    assert result.response == ranking_response(20)
    assert len(client.calls) == 2
    assert sleep_calls == [1]


def test_rank_news_with_retry_returns_failed_result_after_three_errors() -> None:
    client = ScriptedRankingClient(
        [
            TimeoutError("first timeout"),
            ConnectionError("network error"),
            ValueError("schema validation failed"),
        ],
    )
    sleep_calls: list[float] = []

    result = rank_news_with_retry(
        ranking_client=client,
        news_payload=news_payload(),
        sleep=sleep_calls.append,
    )

    assert result.status == "failed"
    assert result.attempt_count == 3
    assert result.response is None
    assert result.error_message == "LLM ranking failed after 3 attempts."
    assert len(client.calls) == 3
    assert sleep_calls == [1, 2]


def test_rank_news_with_retry_does_not_invent_score_or_label_after_failure() -> None:
    client = ScriptedRankingClient([TimeoutError("timeout")])

    result = rank_news_with_retry(
        ranking_client=client,
        news_payload=news_payload(),
        sleep=lambda _seconds: None,
    )

    assert result.status == "failed"
    assert result.response is None
