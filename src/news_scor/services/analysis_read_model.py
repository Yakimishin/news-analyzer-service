from __future__ import annotations

import re
from collections.abc import Iterable
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session

from news_scor.db.models import AnalysisResult, AnalysisRun, Cluster, NewsItem
from news_scor.db.repositories import (
    list_analysis_results_for_analysis_run,
    list_clusters_for_analysis_run,
    list_news_items_for_analysis_run,
    require_analysis_run,
)

SECRET_VALUE_PATTERNS = (
    re.compile(r"sk-[A-Za-z0-9_-]+"),
    re.compile(r"(?i)\b(openrouter_api_key|api[_-]?key|token|secret|password)\b"),
    re.compile(r"(?i)\b(database_url|redis_url)\b"),
    re.compile(r"(?i)\b(?:postgresql(?:\+\w+)?|redis)://[^\s]+"),
)
REDACTED_ERROR_MESSAGE = "Processing error details were redacted."


def build_analysis_result_read_model(
    *,
    session: Session,
    analysis_run_id: UUID,
) -> dict[str, Any]:
    analysis_run = require_analysis_run(session, analysis_run_id)
    news_items = list_news_items_for_analysis_run(session, analysis_run_id)
    analysis_results = list_analysis_results_for_analysis_run(session, analysis_run_id)
    clusters = list_clusters_for_analysis_run(session, analysis_run_id)

    results_by_news_id = {result.news_item_id: result for result in analysis_results}
    news_ids_by_cluster_id = _group_news_ids_by_cluster_id(news_items)
    items = [
        _build_item(news_item, results_by_news_id.get(news_item.id)) for news_item in news_items
    ]
    errors = _build_errors(
        analysis_run=analysis_run,
        news_items=news_items,
        results_by_news_id=results_by_news_id,
    )

    return {
        "analysis_id": str(analysis_run.id),
        "status": analysis_run.status,
        "items": items,
        "clusters": [
            _build_cluster(cluster, news_ids_by_cluster_id.get(cluster.cluster_id, ()))
            for cluster in clusters
        ],
        "errors": errors,
    }


def sanitize_error_message(message: str | None) -> str:
    if message is None or not message.strip():
        return "Processing error."

    stripped_message = message.strip()
    if any(pattern.search(stripped_message) for pattern in SECRET_VALUE_PATTERNS):
        return REDACTED_ERROR_MESSAGE

    return stripped_message


def _build_item(news_item: NewsItem, result: AnalysisResult | None) -> dict[str, Any]:
    if result is None:
        return _build_missing_result_item(news_item)

    item = {
        "news_id": str(news_item.id),
        "status": result.status,
        "cluster_id": result.cluster_id,
        "sentiment_label": result.sentiment_label,
        "sentiment_score": result.sentiment_score,
        "confidence": _float_or_none(result.confidence),
        "needs_review": result.needs_review,
        "explanation": result.explanation,
        "negative_factors": list(result.negative_factors or []),
        "positive_factors": list(result.positive_factors or []),
        "clustering_reason": news_item.clustering_reason or "unknown",
        "clustering_details": _json_object_or_empty(news_item.clustering_details),
    }
    if result.status == "failed":
        item["error_message"] = sanitize_error_message(result.error_message)

    return item


def _build_missing_result_item(news_item: NewsItem) -> dict[str, Any]:
    return {
        "news_id": str(news_item.id),
        "status": "failed",
        "cluster_id": news_item.cluster_id,
        "sentiment_label": None,
        "sentiment_score": None,
        "confidence": None,
        "needs_review": False,
        "explanation": None,
        "negative_factors": [],
        "positive_factors": [],
        "clustering_reason": news_item.clustering_reason or "unknown",
        "clustering_details": _json_object_or_empty(news_item.clustering_details),
        "error_message": "News item result was not found.",
    }


def _build_cluster(cluster: Cluster, news_ids: tuple[str, ...]) -> dict[str, Any]:
    return {
        "cluster_id": cluster.cluster_id,
        "normalized_company_name": cluster.normalized_company_name,
        "normalized_location": cluster.normalized_location,
        "normalized_industry": cluster.normalized_industry,
        "news_ids": list(news_ids),
        "news_count": len(news_ids),
        "scored_news_count": cluster.scored_news_count,
        "failed_news_count": cluster.failed_news_count,
        "avg_sentiment_score": _float_or_none(cluster.avg_sentiment_score),
        "cluster_sentiment_label": cluster.cluster_sentiment_label,
        "negative_count": cluster.negative_count,
        "neutral_count": cluster.neutral_count,
        "positive_count": cluster.positive_count,
    }


def _build_errors(
    *,
    analysis_run: AnalysisRun,
    news_items: list[NewsItem],
    results_by_news_id: dict[UUID, AnalysisResult],
) -> list[dict[str, str]]:
    errors: list[dict[str, str]] = []
    news_items_by_id = {news_item.id: news_item for news_item in news_items}

    for news_id, result in results_by_news_id.items():
        if result.status != "failed":
            continue

        news_item = news_items_by_id.get(news_id)
        errors.append(
            {
                "news_id": str(news_id),
                "stage": _detect_item_error_stage(news_item, result),
                "message": sanitize_error_message(result.error_message),
            }
        )

    processed_news_ids = set(results_by_news_id)
    for news_item in news_items:
        if news_item.id not in processed_news_ids:
            errors.append(
                {
                    "news_id": str(news_item.id),
                    "stage": "unknown",
                    "message": "News item result was not found.",
                }
            )

    if analysis_run.error_message:
        errors.append(
            {
                "stage": "unknown",
                "message": sanitize_error_message(analysis_run.error_message),
            }
        )

    return errors


def _detect_item_error_stage(
    news_item: NewsItem | None,
    result: AnalysisResult,
) -> str:
    if result.attempt_count == 0 or (
        news_item is not None and news_item.clustering_reason == "clustering_failed"
    ):
        return "clustering"
    if result.attempt_count > 0:
        return "ranking"
    return "unknown"


def _group_news_ids_by_cluster_id(news_items: Iterable[NewsItem]) -> dict[str, tuple[str, ...]]:
    grouped: dict[str, list[str]] = {}
    for news_item in news_items:
        if news_item.cluster_id is None:
            continue
        grouped.setdefault(news_item.cluster_id, []).append(str(news_item.id))

    return {cluster_id: tuple(sorted(news_ids)) for cluster_id, news_ids in grouped.items()}


def _json_object_or_empty(value: object) -> dict[str, Any]:
    if isinstance(value, dict):
        return dict(value)
    return {}


def _float_or_none(value: Decimal | None) -> float | None:
    if value is None:
        return None
    return float(round(value, 2))
