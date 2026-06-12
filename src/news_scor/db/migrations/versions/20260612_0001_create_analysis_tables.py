"""create analysis tables

Revision ID: 20260612_0001
Revises:
Create Date: 2026-06-12 00:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20260612_0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "analysis_runs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("total_news", sa.Integer(), nullable=False),
        sa.Column("processed_news", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("failed_news", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.CheckConstraint(
            "status IN ('queued', 'processing', 'completed', 'partial_completed', 'failed')",
            name="ck_analysis_runs_status",
        ),
        sa.CheckConstraint(
            "total_news BETWEEN 1 AND 100",
            name="ck_analysis_runs_total_news_range",
        ),
        sa.CheckConstraint(
            "processed_news >= 0",
            name="ck_analysis_runs_processed_news_non_negative",
        ),
        sa.CheckConstraint(
            "failed_news >= 0",
            name="ck_analysis_runs_failed_news_non_negative",
        ),
        sa.CheckConstraint(
            "processed_news + failed_news <= total_news",
            name="ck_analysis_runs_processed_failed_within_total",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_analysis_runs"),
    )

    op.create_table(
        "news_items",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("analysis_run_id", sa.Uuid(), nullable=False),
        sa.Column("company_name", sa.Text(), nullable=False),
        sa.Column("location", sa.Text(), nullable=False),
        sa.Column("industry", sa.Text(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("source_url", sa.Text(), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("normalized_company_name", sa.Text(), nullable=True),
        sa.Column("normalized_location", sa.Text(), nullable=True),
        sa.Column("normalized_industry", sa.Text(), nullable=True),
        sa.Column("cluster_key", sa.Text(), nullable=True),
        sa.Column("cluster_id", sa.Text(), nullable=True),
        sa.Column("clustering_reason", sa.Text(), nullable=True),
        sa.Column("clustering_details", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.ForeignKeyConstraint(
            ["analysis_run_id"],
            ["analysis_runs.id"],
            name="fk_news_items_analysis_run_id_analysis_runs",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_news_items"),
    )
    op.create_index("ix_news_items_analysis_run_id", "news_items", ["analysis_run_id"])

    op.create_table(
        "clusters",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("analysis_run_id", sa.Uuid(), nullable=False),
        sa.Column("cluster_id", sa.Text(), nullable=False),
        sa.Column("cluster_key", sa.Text(), nullable=False),
        sa.Column("normalized_company_name", sa.Text(), nullable=False),
        sa.Column("normalized_location", sa.Text(), nullable=False),
        sa.Column("normalized_industry", sa.Text(), nullable=False),
        sa.Column("news_count", sa.Integer(), nullable=False),
        sa.Column("scored_news_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("failed_news_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("avg_sentiment_score", sa.Numeric(), nullable=True),
        sa.Column("cluster_sentiment_label", sa.Text(), nullable=True),
        sa.Column("negative_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("neutral_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("positive_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.CheckConstraint("news_count > 0", name="ck_clusters_news_count_positive"),
        sa.CheckConstraint(
            "scored_news_count >= 0",
            name="ck_clusters_scored_news_count_non_negative",
        ),
        sa.CheckConstraint(
            "failed_news_count >= 0",
            name="ck_clusters_failed_news_count_non_negative",
        ),
        sa.CheckConstraint(
            "negative_count >= 0",
            name="ck_clusters_negative_count_non_negative",
        ),
        sa.CheckConstraint(
            "neutral_count >= 0",
            name="ck_clusters_neutral_count_non_negative",
        ),
        sa.CheckConstraint(
            "positive_count >= 0",
            name="ck_clusters_positive_count_non_negative",
        ),
        sa.CheckConstraint(
            "scored_news_count + failed_news_count <= news_count",
            name="ck_clusters_scored_failed_within_news_count",
        ),
        sa.CheckConstraint(
            "negative_count + neutral_count + positive_count = scored_news_count",
            name="ck_clusters_sentiment_counts_match_scored",
        ),
        sa.CheckConstraint(
            "cluster_sentiment_label IS NULL "
            "OR cluster_sentiment_label IN ('negative', 'neutral', 'positive')",
            name="ck_clusters_sentiment_label",
        ),
        sa.ForeignKeyConstraint(
            ["analysis_run_id"],
            ["analysis_runs.id"],
            name="fk_clusters_analysis_run_id_analysis_runs",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_clusters"),
        sa.UniqueConstraint(
            "analysis_run_id",
            "cluster_id",
            name="uq_clusters_analysis_run_cluster",
        ),
    )
    op.create_index("ix_clusters_analysis_run_id", "clusters", ["analysis_run_id"])

    op.create_table(
        "analysis_results",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("analysis_run_id", sa.Uuid(), nullable=False),
        sa.Column("news_item_id", sa.Uuid(), nullable=False),
        sa.Column("cluster_id", sa.Text(), nullable=True),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("sentiment_label", sa.Text(), nullable=True),
        sa.Column("sentiment_score", sa.Integer(), nullable=True),
        sa.Column("confidence", sa.Numeric(), nullable=True),
        sa.Column("needs_review", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("explanation", sa.Text(), nullable=True),
        sa.Column(
            "negative_factors",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column(
            "positive_factors",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("attempt_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.CheckConstraint(
            "status IN ('completed', 'failed')",
            name="ck_analysis_results_status",
        ),
        sa.CheckConstraint(
            "sentiment_label IS NULL OR sentiment_label IN ('negative', 'neutral', 'positive')",
            name="ck_analysis_results_sentiment_label",
        ),
        sa.CheckConstraint(
            "sentiment_score IS NULL OR sentiment_score BETWEEN -100 AND 100",
            name="ck_analysis_results_sentiment_score_range",
        ),
        sa.CheckConstraint(
            "confidence IS NULL OR confidence BETWEEN 0 AND 1",
            name="ck_analysis_results_confidence_range",
        ),
        sa.CheckConstraint(
            "attempt_count BETWEEN 0 AND 3",
            name="ck_analysis_results_attempt_count_range",
        ),
        sa.CheckConstraint(
            "status != 'completed' OR "
            "(sentiment_label IS NOT NULL AND sentiment_score IS NOT NULL "
            "AND confidence IS NOT NULL AND explanation IS NOT NULL)",
            name="ck_analysis_results_completed_fields_present",
        ),
        sa.CheckConstraint(
            "status != 'completed' OR cluster_id IS NOT NULL",
            name="ck_analysis_results_completed_cluster_id_present",
        ),
        sa.CheckConstraint(
            "status != 'failed' OR error_message IS NOT NULL",
            name="ck_analysis_results_failed_error_message_present",
        ),
        sa.CheckConstraint(
            "status != 'failed' OR needs_review = false",
            name="ck_analysis_results_failed_needs_review_false",
        ),
        sa.CheckConstraint(
            "status != 'failed' OR "
            "(jsonb_array_length(negative_factors) = 0 "
            "AND jsonb_array_length(positive_factors) = 0)",
            name="ck_analysis_results_failed_factors_empty",
        ),
        sa.ForeignKeyConstraint(
            ["analysis_run_id"],
            ["analysis_runs.id"],
            name="fk_analysis_results_analysis_run_id_analysis_runs",
        ),
        sa.ForeignKeyConstraint(
            ["news_item_id"],
            ["news_items.id"],
            name="fk_analysis_results_news_item_id_news_items",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_analysis_results"),
        sa.UniqueConstraint("news_item_id", name="uq_analysis_results_news_item_id"),
    )
    op.create_index("ix_analysis_results_analysis_run_id", "analysis_results", ["analysis_run_id"])


def downgrade() -> None:
    op.drop_index("ix_analysis_results_analysis_run_id", table_name="analysis_results")
    op.drop_table("analysis_results")
    op.drop_index("ix_clusters_analysis_run_id", table_name="clusters")
    op.drop_table("clusters")
    op.drop_index("ix_news_items_analysis_run_id", table_name="news_items")
    op.drop_table("news_items")
    op.drop_table("analysis_runs")
