import pytest

from news_scor.domain.ranking import (
    RankingRulesError,
    apply_backend_ranking_rules,
    calculate_needs_review,
    calculate_sentiment_label,
)


@pytest.mark.parametrize(
    ("sentiment_score", "expected_label"),
    [
        (-100, "negative"),
        (-21, "negative"),
        (-20, "neutral"),
        (0, "neutral"),
        (20, "neutral"),
        (21, "positive"),
        (100, "positive"),
    ],
)
def test_calculate_sentiment_label_uses_backend_score_boundaries(
    sentiment_score: int,
    expected_label: str,
) -> None:
    assert calculate_sentiment_label(sentiment_score) == expected_label


@pytest.mark.parametrize("sentiment_score", [-101, 101])
def test_calculate_sentiment_label_rejects_score_outside_scale(
    sentiment_score: int,
) -> None:
    with pytest.raises(RankingRulesError):
        calculate_sentiment_label(sentiment_score)


def test_backend_score_overrides_conflicting_llm_label() -> None:
    result = apply_backend_ranking_rules(
        sentiment_score=-80,
        confidence=0.9,
        llm_sentiment_label="positive",
    )

    assert result.sentiment_label == "negative"
    assert result.sentiment_score == -80


def test_needs_review_is_false_at_confidence_threshold() -> None:
    assert calculate_needs_review(0.6) is False


def test_needs_review_is_true_below_confidence_threshold() -> None:
    assert calculate_needs_review(0.59) is True


@pytest.mark.parametrize("confidence", [-0.01, 1.01])
def test_calculate_needs_review_rejects_confidence_outside_scale(confidence: float) -> None:
    with pytest.raises(RankingRulesError):
        calculate_needs_review(confidence)


def test_low_confidence_result_is_not_failed_by_backend_rules() -> None:
    result = apply_backend_ranking_rules(
        sentiment_score=15,
        confidence=0.2,
        llm_sentiment_label="neutral",
    )

    assert result.sentiment_label == "neutral"
    assert result.needs_review is True
