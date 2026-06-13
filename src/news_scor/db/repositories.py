from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from news_scor.db.models import (
    ANALYSIS_RESULT_STATUSES,
    ANALYSIS_RUN_STATUSES,
    SENTIMENT_LABELS,
    AnalysisResult,
    AnalysisRun,
    Cluster,
    NewsItem,
)


class RepositoryError(Exception):
    pass


class AnalysisRunNotFoundError(RepositoryError):
    pass


@dataclass(frozen=True)
class NewsItemCreate:
    company_name: str
    location: str
    industry: str
    title: str
    text: str
    source_url: str
    published_at: datetime


@dataclass(frozen=True)
class ClusterSave:
    analysis_run_id: UUID
    cluster_id: str
    cluster_key: str
    normalized_company_name: str
    normalized_location: str
    normalized_industry: str
    news_count: int
    scored_news_count: int = 0
    failed_news_count: int = 0
    avg_sentiment_score: Decimal | None = None
    cluster_sentiment_label: str | None = None
    negative_count: int = 0
    neutral_count: int = 0
    positive_count: int = 0


@dataclass(frozen=True)
class AnalysisResultSave:
    analysis_run_id: UUID
    news_item_id: UUID
    status: str
    cluster_id: str | None = None
    sentiment_label: str | None = None
    sentiment_score: int | None = None
    confidence: Decimal | None = None
    needs_review: bool = False
    explanation: str | None = None
    negative_factors: list[str] | None = None
    positive_factors: list[str] | None = None
    error_message: str | None = None
    attempt_count: int = 0


def validate_allowed_value(value: str, allowed_values: tuple[str, ...], field_name: str) -> None:
    if value not in allowed_values:
        allowed = ", ".join(allowed_values)
        raise ValueError(f"{field_name} must be one of: {allowed}.")


def create_analysis_run(session: Session, *, total_news: int) -> AnalysisRun:
    analysis_run = AnalysisRun(
        status="queued",
        total_news=total_news,
        processed_news=0,
        failed_news=0,
    )
    session.add(analysis_run)
    session.flush()
    return analysis_run


def get_analysis_run(session: Session, analysis_run_id: UUID) -> AnalysisRun | None:
    return session.get(AnalysisRun, analysis_run_id)


def require_analysis_run(session: Session, analysis_run_id: UUID) -> AnalysisRun:
    analysis_run = get_analysis_run(session, analysis_run_id)
    if analysis_run is None:
        raise AnalysisRunNotFoundError(f"Analysis run {analysis_run_id} was not found.")
    return analysis_run


def save_news_items(
    session: Session,
    *,
    analysis_run_id: UUID,
    news_items: list[NewsItemCreate],
) -> list[NewsItem]:
    require_analysis_run(session, analysis_run_id)
    db_news_items = [
        NewsItem(
            analysis_run_id=analysis_run_id,
            company_name=item.company_name,
            location=item.location,
            industry=item.industry,
            title=item.title,
            text=item.text,
            source_url=item.source_url,
            published_at=item.published_at,
        )
        for item in news_items
    ]
    session.add_all(db_news_items)
    session.flush()
    return db_news_items


def list_clusters_for_analysis_run(session: Session, analysis_run_id: UUID) -> list[Cluster]:
    return list(
        session.scalars(
            select(Cluster)
            .where(Cluster.analysis_run_id == analysis_run_id)
            .order_by(Cluster.cluster_id)
        )
    )


def list_news_items_for_analysis_run(session: Session, analysis_run_id: UUID) -> list[NewsItem]:
    return list(
        session.scalars(
            select(NewsItem)
            .where(NewsItem.analysis_run_id == analysis_run_id)
            .order_by(NewsItem.created_at, NewsItem.id)
        )
    )


def list_analysis_results_for_cluster(
    session: Session,
    *,
    analysis_run_id: UUID,
    cluster_id: str,
) -> list[AnalysisResult]:
    return list(
        session.scalars(
            select(AnalysisResult)
            .where(
                AnalysisResult.analysis_run_id == analysis_run_id,
                AnalysisResult.cluster_id == cluster_id,
            )
            .order_by(AnalysisResult.news_item_id)
        )
    )


def list_analysis_results_for_analysis_run(
    session: Session,
    analysis_run_id: UUID,
) -> list[AnalysisResult]:
    return list(
        session.scalars(
            select(AnalysisResult)
            .join(NewsItem, NewsItem.id == AnalysisResult.news_item_id)
            .where(AnalysisResult.analysis_run_id == analysis_run_id)
            .order_by(NewsItem.created_at, NewsItem.id)
        )
    )


def count_news_items_in_cluster(
    session: Session,
    *,
    analysis_run_id: UUID,
    cluster_id: str,
) -> int:
    return (
        session.scalar(
            select(func.count())
            .select_from(NewsItem)
            .where(
                NewsItem.analysis_run_id == analysis_run_id,
                NewsItem.cluster_id == cluster_id,
            )
        )
        or 0
    )


def update_news_item_clustering_fields(
    session: Session,
    *,
    news_item_id: UUID,
    normalized_company_name: str | None,
    normalized_location: str | None,
    normalized_industry: str | None,
    cluster_key: str | None,
    cluster_id: str | None,
    clustering_reason: str,
    clustering_details: dict[str, Any],
) -> NewsItem:
    news_item = session.get(NewsItem, news_item_id)
    if news_item is None:
        raise ValueError(f"News item {news_item_id} was not found.")

    news_item.normalized_company_name = normalized_company_name
    news_item.normalized_location = normalized_location
    news_item.normalized_industry = normalized_industry
    news_item.cluster_key = cluster_key
    news_item.cluster_id = cluster_id
    news_item.clustering_reason = clustering_reason
    news_item.clustering_details = clustering_details

    session.flush()
    return news_item


def update_analysis_run_status(
    session: Session,
    *,
    analysis_run_id: UUID,
    status: str,
    processed_news: int | None = None,
    failed_news: int | None = None,
    started_at: datetime | None = None,
    finished_at: datetime | None = None,
    error_message: str | None = None,
) -> AnalysisRun:
    validate_allowed_value(status, ANALYSIS_RUN_STATUSES, "status")
    analysis_run = require_analysis_run(session, analysis_run_id)

    analysis_run.status = status
    if processed_news is not None:
        analysis_run.processed_news = processed_news
    if failed_news is not None:
        analysis_run.failed_news = failed_news
    if started_at is not None:
        analysis_run.started_at = started_at
    if finished_at is not None:
        analysis_run.finished_at = finished_at
    if error_message is not None:
        analysis_run.error_message = error_message

    session.flush()
    return analysis_run


def save_cluster(session: Session, data: ClusterSave) -> Cluster:
    existing_cluster = session.scalar(
        select(Cluster).where(
            Cluster.analysis_run_id == data.analysis_run_id,
            Cluster.cluster_id == data.cluster_id,
        )
    )
    cluster_values = data.__dict__

    if existing_cluster is None:
        cluster = Cluster(**cluster_values)
        session.add(cluster)
    else:
        cluster = existing_cluster
        update_model_fields(cluster, cluster_values)

    session.flush()
    return cluster


def save_analysis_result(session: Session, data: AnalysisResultSave) -> AnalysisResult:
    validate_allowed_value(data.status, ANALYSIS_RESULT_STATUSES, "status")
    if data.sentiment_label is not None:
        validate_allowed_value(data.sentiment_label, SENTIMENT_LABELS, "sentiment_label")

    existing_result = session.scalar(
        select(AnalysisResult).where(AnalysisResult.news_item_id == data.news_item_id)
    )
    result_values = {
        **data.__dict__,
        "negative_factors": data.negative_factors or [],
        "positive_factors": data.positive_factors or [],
    }

    if existing_result is None:
        result = AnalysisResult(**result_values)
        session.add(result)
    else:
        result = existing_result
        update_model_fields(result, result_values)

    session.flush()
    return result


def update_model_fields(model: Any, values: dict[str, Any]) -> None:
    for field_name, field_value in values.items():
        setattr(model, field_name, field_value)
