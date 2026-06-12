import pytest

from news_scor.domain.aggregation import (
    ClusterAggregationError,
    ClusterAggregationItem,
    aggregate_cluster_results,
)


def completed(news_id: str, sentiment_score: int) -> ClusterAggregationItem:
    return ClusterAggregationItem(
        news_id=news_id,
        status="completed",
        sentiment_score=sentiment_score,
    )


def failed(news_id: str) -> ClusterAggregationItem:
    return ClusterAggregationItem(news_id=news_id, status="failed")


def test_aggregate_cluster_results_counts_successful_cluster() -> None:
    aggregate = aggregate_cluster_results(
        [
            completed("news-1", 50),
            completed("news-2", 10),
            completed("news-3", -30),
        ],
    )

    assert aggregate.news_ids == ("news-1", "news-2", "news-3")
    assert aggregate.news_count == 3
    assert aggregate.scored_news_count == 3
    assert aggregate.failed_news_count == 0
    assert aggregate.avg_sentiment_score == 10.0
    assert aggregate.cluster_sentiment_label == "neutral"


def test_aggregate_cluster_results_without_successful_score_returns_null_average() -> None:
    aggregate = aggregate_cluster_results([failed("news-1"), failed("news-2")])

    assert aggregate.news_count == 2
    assert aggregate.scored_news_count == 0
    assert aggregate.failed_news_count == 2
    assert aggregate.avg_sentiment_score is None
    assert aggregate.cluster_sentiment_label is None
    assert aggregate.negative_count == 0
    assert aggregate.neutral_count == 0
    assert aggregate.positive_count == 0


def test_aggregate_cluster_results_counts_sentiment_labels_by_successful_scores() -> None:
    aggregate = aggregate_cluster_results(
        [
            completed("news-1", -100),
            completed("news-2", -21),
            completed("news-3", -20),
            completed("news-4", 0),
            completed("news-5", 20),
            completed("news-6", 21),
            completed("news-7", 100),
            failed("news-8"),
        ],
    )

    assert aggregate.news_count == 8
    assert aggregate.scored_news_count == 7
    assert aggregate.failed_news_count == 1
    assert aggregate.negative_count == 2
    assert aggregate.neutral_count == 3
    assert aggregate.positive_count == 2


@pytest.mark.parametrize(
    ("scores", "expected_average", "expected_label"),
    [
        ([-50, -30], -40.0, "negative"),
        ([-20, 20], 0.0, "neutral"),
        ([30, 80], 55.0, "positive"),
        ([20, 21], 20.5, "positive"),
        ([-21, -20], -20.5, "negative"),
    ],
)
def test_aggregate_cluster_results_calculates_cluster_label_from_average_score(
    scores: list[int],
    expected_average: float,
    expected_label: str,
) -> None:
    aggregate = aggregate_cluster_results(
        [completed(f"news-{index}", score) for index, score in enumerate(scores, start=1)],
    )

    assert aggregate.avg_sentiment_score == expected_average
    assert aggregate.cluster_sentiment_label == expected_label


def test_aggregate_cluster_results_rounds_average_to_two_digits() -> None:
    aggregate = aggregate_cluster_results(
        [
            completed("news-1", 1),
            completed("news-2", 2),
            completed("news-3", 2),
        ],
    )

    assert aggregate.avg_sentiment_score == 1.67


def test_aggregate_cluster_results_rejects_empty_cluster() -> None:
    with pytest.raises(ClusterAggregationError):
        aggregate_cluster_results([])


def test_aggregate_cluster_results_rejects_completed_result_without_score() -> None:
    with pytest.raises(ClusterAggregationError):
        aggregate_cluster_results([ClusterAggregationItem(news_id="news-1", status="completed")])
