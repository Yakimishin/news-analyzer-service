from dataclasses import dataclass
from typing import Literal

SentimentLabel = Literal["negative", "neutral", "positive"]

MIN_SENTIMENT_SCORE = -100
MAX_SENTIMENT_SCORE = 100
NEGATIVE_MAX_SCORE = -21
NEUTRAL_MIN_SCORE = -20
NEUTRAL_MAX_SCORE = 20
POSITIVE_MIN_SCORE = 21
NEEDS_REVIEW_CONFIDENCE_THRESHOLD = 0.6


class RankingRulesError(ValueError):
    pass


@dataclass(frozen=True)
class RankingRuleResult:
    sentiment_score: int
    sentiment_label: SentimentLabel
    confidence: float
    needs_review: bool


def calculate_sentiment_label(sentiment_score: int) -> SentimentLabel:
    if sentiment_score < MIN_SENTIMENT_SCORE or sentiment_score > MAX_SENTIMENT_SCORE:
        msg = "sentiment_score must be between -100 and 100."
        raise RankingRulesError(msg)

    if sentiment_score <= NEGATIVE_MAX_SCORE:
        return "negative"

    if NEUTRAL_MIN_SCORE <= sentiment_score <= NEUTRAL_MAX_SCORE:
        return "neutral"

    return "positive"


def calculate_needs_review(confidence: float) -> bool:
    if confidence < 0 or confidence > 1:
        msg = "confidence must be between 0 and 1."
        raise RankingRulesError(msg)

    return confidence < NEEDS_REVIEW_CONFIDENCE_THRESHOLD


def apply_backend_ranking_rules(
    *,
    sentiment_score: int,
    confidence: float,
    llm_sentiment_label: SentimentLabel | None = None,
) -> RankingRuleResult:
    _ = llm_sentiment_label
    return RankingRuleResult(
        sentiment_score=sentiment_score,
        sentiment_label=calculate_sentiment_label(sentiment_score),
        confidence=confidence,
        needs_review=calculate_needs_review(confidence),
    )
