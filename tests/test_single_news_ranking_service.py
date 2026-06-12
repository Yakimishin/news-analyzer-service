from collections.abc import Iterable

from news_scor.domain.clustering import NewsClusteringResult
from news_scor.services.llm_ranking import (
    FakeRankingClient,
    LlmRankingValidationError,
    NewsRankingInput,
    NewsRankingPayload,
    rank_single_news,
)


def news_input() -> NewsRankingInput:
    return NewsRankingInput(
        news_id="news-1",
        company_name="ПАО Сбербанк",
        location="Москва",
        industry="Банки",
        title="Заголовок новости",
        text="Текст новости",
        source_url="https://example.ru/news/1",
        published_at="2026-06-12T10:30:00Z",
    )


def completed_clustering() -> NewsClusteringResult:
    return NewsClusteringResult(
        news_id="news-1",
        status="completed",
        cluster_id="sha256:cluster",
        cluster_key="сбербанк|москва|банки",
        normalized_company_name="сбербанк",
        normalized_location="москва",
        normalized_industry="банки",
        clustering_reason="new_cluster_created",
        clustering_details={"cluster_key": "сбербанк|москва|банки"},
    )


def failed_clustering() -> NewsClusteringResult:
    return NewsClusteringResult(
        news_id="news-1",
        status="failed",
        cluster_id=None,
        cluster_key=None,
        normalized_company_name=None,
        normalized_location=None,
        normalized_industry=None,
        clustering_reason="clustering_failed",
        clustering_details={"stage": "clustering"},
        error_message="Normalized company name is empty.",
    )


class FailingRankingClient:
    def __init__(self, errors: Iterable[Exception]) -> None:
        self._errors = tuple(errors)
        self.calls: list[NewsRankingPayload] = []

    def rank_news(self, news_payload: NewsRankingPayload):
        self.calls.append(news_payload)
        raise self._errors[min(len(self.calls) - 1, len(self._errors) - 1)]


def test_rank_single_news_returns_completed_result() -> None:
    client = FakeRankingClient(
        responses=(
            {
                "sentiment_score": 42,
                "sentiment_label": "positive",
                "confidence": 0.84,
                "explanation": "Краткое объяснение.",
                "negative_factors": [],
                "positive_factors": ["рост прибыли"],
            },
        ),
    )

    result = rank_single_news(
        news=news_input(),
        clustering_result=completed_clustering(),
        ranking_client=client,
        sleep=lambda _seconds: None,
    )

    assert result.status == "completed"
    assert result.news_id == "news-1"
    assert result.cluster_id == "sha256:cluster"
    assert result.sentiment_score == 42
    assert result.sentiment_label == "positive"
    assert result.confidence == 0.84
    assert result.needs_review is False
    assert result.positive_factors == ("рост прибыли",)
    assert result.negative_factors == ()
    assert result.attempt_count == 1
    assert result.error_message is None


def test_rank_single_news_recalculates_conflicting_llm_label_by_score() -> None:
    client = FakeRankingClient(
        responses=(
            {
                "sentiment_score": -80,
                "sentiment_label": "positive",
                "confidence": 0.9,
                "explanation": "Краткое объяснение.",
                "negative_factors": ["судебный риск"],
                "positive_factors": [],
            },
        ),
    )

    result = rank_single_news(
        news=news_input(),
        clustering_result=completed_clustering(),
        ranking_client=client,
        sleep=lambda _seconds: None,
    )

    assert result.status == "completed"
    assert result.sentiment_score == -80
    assert result.sentiment_label == "negative"


def test_rank_single_news_sets_needs_review_for_low_confidence() -> None:
    client = FakeRankingClient(
        responses=(
            {
                "sentiment_score": 5,
                "sentiment_label": "neutral",
                "confidence": 0.5,
                "explanation": "Краткое объяснение.",
                "negative_factors": [],
                "positive_factors": [],
            },
        ),
    )

    result = rank_single_news(
        news=news_input(),
        clustering_result=completed_clustering(),
        ranking_client=client,
        sleep=lambda _seconds: None,
    )

    assert result.status == "completed"
    assert result.needs_review is True
    assert result.sentiment_score == 5
    assert result.sentiment_label == "neutral"


def test_rank_single_news_returns_failed_result_after_llm_errors() -> None:
    client = FailingRankingClient([LlmRankingValidationError("invalid json")])

    result = rank_single_news(
        news=news_input(),
        clustering_result=completed_clustering(),
        ranking_client=client,
        sleep=lambda _seconds: None,
    )

    assert result.status == "failed"
    assert result.cluster_id == "sha256:cluster"
    assert result.sentiment_score is None
    assert result.sentiment_label is None
    assert result.confidence is None
    assert result.needs_review is False
    assert result.attempt_count == 3
    assert result.error_message == "LLM ranking failed after 3 attempts."
    assert len(client.calls) == 3


def test_rank_single_news_does_not_call_llm_after_clustering_failure() -> None:
    client = FakeRankingClient()

    result = rank_single_news(
        news=news_input(),
        clustering_result=failed_clustering(),
        ranking_client=client,
        sleep=lambda _seconds: None,
    )

    assert result.status == "failed"
    assert result.sentiment_score is None
    assert result.sentiment_label is None
    assert result.attempt_count == 0
    assert result.error_message == "Normalized company name is empty."
    assert client.calls == []
