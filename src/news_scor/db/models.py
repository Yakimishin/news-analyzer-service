from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    Numeric,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy import (
    text as sa_text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

ANALYSIS_RUN_STATUSES = ("queued", "processing", "completed", "partial_completed", "failed")
ANALYSIS_RESULT_STATUSES = ("completed", "failed")
SENTIMENT_LABELS = ("negative", "neutral", "positive")

NAMING_CONVENTION = {
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_N_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


def utc_now() -> datetime:
    return datetime.now(UTC)


def sql_values(values: tuple[str, ...]) -> str:
    return ", ".join(f"'{value}'" for value in values)


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


class AnalysisRun(Base):
    __tablename__ = "analysis_runs"
    __table_args__ = (
        CheckConstraint(
            f"status IN ({sql_values(ANALYSIS_RUN_STATUSES)})",
            name="analysis_runs_status",
        ),
        CheckConstraint("total_news BETWEEN 1 AND 100", name="analysis_runs_total_news_range"),
        CheckConstraint("processed_news >= 0", name="analysis_runs_processed_news_non_negative"),
        CheckConstraint("failed_news >= 0", name="analysis_runs_failed_news_non_negative"),
        CheckConstraint(
            "processed_news + failed_news <= total_news",
            name="analysis_runs_processed_failed_within_total",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    status: Mapped[str] = mapped_column(Text, nullable=False, default="queued")
    total_news: Mapped[int] = mapped_column(Integer, nullable=False)
    processed_news: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    failed_news: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    news_items: Mapped[list[NewsItem]] = relationship(
        back_populates="analysis_run",
        cascade="all, delete-orphan",
    )
    clusters: Mapped[list[Cluster]] = relationship(
        back_populates="analysis_run",
        cascade="all, delete-orphan",
    )
    analysis_results: Mapped[list[AnalysisResult]] = relationship(
        back_populates="analysis_run",
        cascade="all, delete-orphan",
    )


class NewsItem(Base):
    __tablename__ = "news_items"
    __table_args__ = (Index("ix_news_items_analysis_run_id", "analysis_run_id"),)

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    analysis_run_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("analysis_runs.id"),
        nullable=False,
    )
    company_name: Mapped[str] = mapped_column(Text, nullable=False)
    location: Mapped[str] = mapped_column(Text, nullable=False)
    industry: Mapped[str] = mapped_column(Text, nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    source_url: Mapped[str] = mapped_column(Text, nullable=False)
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    normalized_company_name: Mapped[str | None] = mapped_column(Text, nullable=True)
    normalized_location: Mapped[str | None] = mapped_column(Text, nullable=True)
    normalized_industry: Mapped[str | None] = mapped_column(Text, nullable=True)
    cluster_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    cluster_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    clustering_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    clustering_details: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )

    analysis_run: Mapped[AnalysisRun] = relationship(back_populates="news_items")
    analysis_result: Mapped[AnalysisResult | None] = relationship(
        back_populates="news_item",
        cascade="all, delete-orphan",
    )


class Cluster(Base):
    __tablename__ = "clusters"
    __table_args__ = (
        UniqueConstraint("analysis_run_id", "cluster_id", name="uq_clusters_analysis_run_cluster"),
        CheckConstraint("news_count > 0", name="clusters_news_count_positive"),
        CheckConstraint("scored_news_count >= 0", name="clusters_scored_news_count_non_negative"),
        CheckConstraint("failed_news_count >= 0", name="clusters_failed_news_count_non_negative"),
        CheckConstraint("negative_count >= 0", name="clusters_negative_count_non_negative"),
        CheckConstraint("neutral_count >= 0", name="clusters_neutral_count_non_negative"),
        CheckConstraint("positive_count >= 0", name="clusters_positive_count_non_negative"),
        CheckConstraint(
            "scored_news_count + failed_news_count <= news_count",
            name="clusters_scored_failed_within_news_count",
        ),
        CheckConstraint(
            "negative_count + neutral_count + positive_count = scored_news_count",
            name="clusters_sentiment_counts_match_scored",
        ),
        CheckConstraint(
            f"cluster_sentiment_label IS NULL OR cluster_sentiment_label IN "
            f"({sql_values(SENTIMENT_LABELS)})",
            name="clusters_sentiment_label",
        ),
        Index("ix_clusters_analysis_run_id", "analysis_run_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    analysis_run_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("analysis_runs.id"),
        nullable=False,
    )
    cluster_id: Mapped[str] = mapped_column(Text, nullable=False)
    cluster_key: Mapped[str] = mapped_column(Text, nullable=False)
    normalized_company_name: Mapped[str] = mapped_column(Text, nullable=False)
    normalized_location: Mapped[str] = mapped_column(Text, nullable=False)
    normalized_industry: Mapped[str] = mapped_column(Text, nullable=False)
    news_count: Mapped[int] = mapped_column(Integer, nullable=False)
    scored_news_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    failed_news_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    avg_sentiment_score: Mapped[Decimal | None] = mapped_column(Numeric, nullable=True)
    cluster_sentiment_label: Mapped[str | None] = mapped_column(Text, nullable=True)
    negative_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    neutral_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    positive_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
        onupdate=utc_now,
    )

    analysis_run: Mapped[AnalysisRun] = relationship(back_populates="clusters")


class AnalysisResult(Base):
    __tablename__ = "analysis_results"
    __table_args__ = (
        UniqueConstraint("news_item_id", name="uq_analysis_results_news_item_id"),
        CheckConstraint(
            f"status IN ({sql_values(ANALYSIS_RESULT_STATUSES)})",
            name="analysis_results_status",
        ),
        CheckConstraint(
            f"sentiment_label IS NULL OR sentiment_label IN ({sql_values(SENTIMENT_LABELS)})",
            name="analysis_results_sentiment_label",
        ),
        CheckConstraint(
            "sentiment_score IS NULL OR sentiment_score BETWEEN -100 AND 100",
            name="analysis_results_sentiment_score_range",
        ),
        CheckConstraint(
            "confidence IS NULL OR confidence BETWEEN 0 AND 1",
            name="analysis_results_confidence_range",
        ),
        CheckConstraint(
            "attempt_count BETWEEN 0 AND 3",
            name="analysis_results_attempt_count_range",
        ),
        CheckConstraint(
            "status != 'completed' OR "
            "(sentiment_label IS NOT NULL AND sentiment_score IS NOT NULL "
            "AND confidence IS NOT NULL AND explanation IS NOT NULL)",
            name="analysis_results_completed_fields_present",
        ),
        CheckConstraint(
            "status != 'completed' OR cluster_id IS NOT NULL",
            name="analysis_results_completed_cluster_id_present",
        ),
        CheckConstraint(
            "status != 'failed' OR error_message IS NOT NULL",
            name="analysis_results_failed_error_message_present",
        ),
        CheckConstraint(
            "status != 'failed' OR needs_review = false",
            name="analysis_results_failed_needs_review_false",
        ),
        CheckConstraint(
            "status != 'failed' OR "
            "(jsonb_array_length(negative_factors) = 0 "
            "AND jsonb_array_length(positive_factors) = 0)",
            name="analysis_results_failed_factors_empty",
        ),
        Index("ix_analysis_results_analysis_run_id", "analysis_run_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    analysis_run_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("analysis_runs.id"),
        nullable=False,
    )
    news_item_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("news_items.id"),
        nullable=False,
    )
    cluster_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    sentiment_label: Mapped[str | None] = mapped_column(Text, nullable=True)
    sentiment_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    confidence: Mapped[Decimal | None] = mapped_column(Numeric, nullable=True)
    needs_review: Mapped[bool] = mapped_column(nullable=False, default=False)
    explanation: Mapped[str | None] = mapped_column(Text, nullable=True)
    negative_factors: Mapped[list[str]] = mapped_column(
        JSONB,
        nullable=False,
        default=list,
        server_default=sa_text("'[]'::jsonb"),
    )
    positive_factors: Mapped[list[str]] = mapped_column(
        JSONB,
        nullable=False,
        default=list,
        server_default=sa_text("'[]'::jsonb"),
    )
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
        onupdate=utc_now,
    )

    analysis_run: Mapped[AnalysisRun] = relationship(back_populates="analysis_results")
    news_item: Mapped[NewsItem] = relationship(back_populates="analysis_result")
