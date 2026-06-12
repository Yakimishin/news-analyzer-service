from collections.abc import Iterable
from dataclasses import dataclass
from typing import Literal

from news_scor.domain.ranking import SentimentLabel, calculate_sentiment_label

AnalysisResultStatus = Literal["completed", "failed"]


class ClusterAggregationError(ValueError):
    pass


@dataclass(frozen=True)
class ClusterAggregationItem:
    news_id: str
    status: AnalysisResultStatus
    sentiment_score: int | None = None


@dataclass(frozen=True)
class ClusterAggregate:
    news_ids: tuple[str, ...]
    news_count: int
    scored_news_count: int
    failed_news_count: int
    avg_sentiment_score: float | None
    cluster_sentiment_label: SentimentLabel | None
    negative_count: int
    neutral_count: int
    positive_count: int


def aggregate_cluster_results(items: Iterable[ClusterAggregationItem]) -> ClusterAggregate:
    cluster_items = tuple(items)
    if not cluster_items:
        msg = "cluster must contain at least one news item."
        raise ClusterAggregationError(msg)

    news_ids = tuple(item.news_id for item in cluster_items)
    completed_items = tuple(item for item in cluster_items if item.status == "completed")
    failed_news_count = sum(1 for item in cluster_items if item.status == "failed")

    sentiment_scores = tuple(_require_completed_score(item) for item in completed_items)
    label_counts = _count_sentiment_labels(sentiment_scores)
    avg_sentiment_score = _calculate_average_score(sentiment_scores)

    return ClusterAggregate(
        news_ids=news_ids,
        news_count=len(cluster_items),
        scored_news_count=len(sentiment_scores),
        failed_news_count=failed_news_count,
        avg_sentiment_score=avg_sentiment_score,
        cluster_sentiment_label=(
            calculate_sentiment_label(avg_sentiment_score)
            if avg_sentiment_score is not None
            else None
        ),
        negative_count=label_counts["negative"],
        neutral_count=label_counts["neutral"],
        positive_count=label_counts["positive"],
    )


def _require_completed_score(item: ClusterAggregationItem) -> int:
    if item.sentiment_score is None:
        msg = "completed analysis result must contain sentiment_score."
        raise ClusterAggregationError(msg)

    return item.sentiment_score


def _count_sentiment_labels(sentiment_scores: tuple[int, ...]) -> dict[SentimentLabel, int]:
    label_counts: dict[SentimentLabel, int] = {
        "negative": 0,
        "neutral": 0,
        "positive": 0,
    }
    for sentiment_score in sentiment_scores:
        label_counts[calculate_sentiment_label(sentiment_score)] += 1

    return label_counts


def _calculate_average_score(sentiment_scores: tuple[int, ...]) -> float | None:
    if not sentiment_scores:
        return None

    return round(sum(sentiment_scores) / len(sentiment_scores), 2)
