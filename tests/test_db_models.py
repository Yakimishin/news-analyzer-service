from sqlalchemy import CheckConstraint, ForeignKeyConstraint, UniqueConstraint
from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateTable

from news_scor.db.models import (
    ANALYSIS_RESULT_STATUSES,
    ANALYSIS_RUN_STATUSES,
    SENTIMENT_LABELS,
    AnalysisResult,
    AnalysisRun,
    Base,
    Cluster,
    NewsItem,
)


def constraint_names(table_name: str, constraint_type: type) -> set[str]:
    return {
        constraint.name
        for constraint in Base.metadata.tables[table_name].constraints
        if isinstance(constraint, constraint_type)
    }


def column_names(table_name: str) -> set[str]:
    return set(Base.metadata.tables[table_name].columns.keys())


def test_db_metadata_contains_only_mvp_tables() -> None:
    assert set(Base.metadata.tables) == {
        "analysis_runs",
        "news_items",
        "clusters",
        "analysis_results",
    }


def test_analysis_runs_model_matches_specification() -> None:
    table = Base.metadata.tables["analysis_runs"]

    assert column_names("analysis_runs") == {
        "id",
        "status",
        "total_news",
        "processed_news",
        "failed_news",
        "created_at",
        "started_at",
        "finished_at",
        "error_message",
    }
    assert table.primary_key.columns.keys() == ["id"]
    assert table.c.created_at.type.timezone is True
    assert table.c.started_at.type.timezone is True
    assert table.c.finished_at.type.timezone is True
    assert constraint_names("analysis_runs", CheckConstraint) == {
        "ck_analysis_runs_analysis_runs_status",
        "ck_analysis_runs_analysis_runs_total_news_range",
        "ck_analysis_runs_analysis_runs_processed_news_non_negative",
        "ck_analysis_runs_analysis_runs_failed_news_non_negative",
        "ck_analysis_runs_analysis_runs_processed_failed_within_total",
    }


def test_news_items_model_matches_specification() -> None:
    table = Base.metadata.tables["news_items"]

    assert column_names("news_items") == {
        "id",
        "analysis_run_id",
        "company_name",
        "location",
        "industry",
        "title",
        "text",
        "source_url",
        "published_at",
        "normalized_company_name",
        "normalized_location",
        "normalized_industry",
        "cluster_key",
        "cluster_id",
        "clustering_reason",
        "clustering_details",
        "created_at",
    }
    assert table.primary_key.columns.keys() == ["id"]
    assert table.c.published_at.type.timezone is True
    assert table.c.created_at.type.timezone is True
    assert "ix_news_items_analysis_run_id" in {index.name for index in table.indexes}
    assert any(
        isinstance(constraint, ForeignKeyConstraint)
        and constraint.elements[0].target_fullname == "analysis_runs.id"
        for constraint in table.constraints
    )


def test_clusters_model_matches_specification() -> None:
    table = Base.metadata.tables["clusters"]

    assert column_names("clusters") == {
        "id",
        "analysis_run_id",
        "cluster_id",
        "cluster_key",
        "normalized_company_name",
        "normalized_location",
        "normalized_industry",
        "news_count",
        "scored_news_count",
        "failed_news_count",
        "avg_sentiment_score",
        "cluster_sentiment_label",
        "negative_count",
        "neutral_count",
        "positive_count",
        "created_at",
        "updated_at",
    }
    assert table.primary_key.columns.keys() == ["id"]
    assert table.c.created_at.type.timezone is True
    assert table.c.updated_at.type.timezone is True
    assert "ix_clusters_analysis_run_id" in {index.name for index in table.indexes}
    assert "uq_clusters_analysis_run_cluster" in constraint_names("clusters", UniqueConstraint)
    assert {
        "ck_clusters_clusters_news_count_positive",
        "ck_clusters_clusters_scored_failed_within_news_count",
        "ck_clusters_clusters_sentiment_counts_match_scored",
        "ck_clusters_clusters_sentiment_label",
    }.issubset(constraint_names("clusters", CheckConstraint))


def test_analysis_results_model_matches_specification() -> None:
    table = Base.metadata.tables["analysis_results"]

    assert column_names("analysis_results") == {
        "id",
        "analysis_run_id",
        "news_item_id",
        "cluster_id",
        "status",
        "sentiment_label",
        "sentiment_score",
        "confidence",
        "needs_review",
        "explanation",
        "negative_factors",
        "positive_factors",
        "error_message",
        "attempt_count",
        "created_at",
        "updated_at",
    }
    assert table.primary_key.columns.keys() == ["id"]
    assert table.c.created_at.type.timezone is True
    assert table.c.updated_at.type.timezone is True
    assert "ix_analysis_results_analysis_run_id" in {index.name for index in table.indexes}
    assert "uq_analysis_results_news_item_id" in constraint_names(
        "analysis_results",
        UniqueConstraint,
    )
    assert {
        "ck_analysis_results_analysis_results_status",
        "ck_analysis_results_analysis_results_sentiment_label",
        "ck_analysis_results_analysis_results_sentiment_score_range",
        "ck_analysis_results_analysis_results_confidence_range",
        "ck_analysis_results_analysis_results_attempt_count_range",
        "ck_analysis_results_analysis_results_completed_fields_present",
        "ck_analysis_results_analysis_results_failed_error_message_present",
        "ck_analysis_results_analysis_results_failed_needs_review_false",
    }.issubset(constraint_names("analysis_results", CheckConstraint))


def test_models_expose_allowed_status_and_sentiment_values() -> None:
    assert ANALYSIS_RUN_STATUSES == (
        "queued",
        "processing",
        "completed",
        "partial_completed",
        "failed",
    )
    assert ANALYSIS_RESULT_STATUSES == ("completed", "failed")
    assert SENTIMENT_LABELS == ("negative", "neutral", "positive")


def test_models_compile_to_postgresql_ddl() -> None:
    dialect = postgresql.dialect()

    for model in (AnalysisRun, NewsItem, Cluster, AnalysisResult):
        ddl = str(CreateTable(model.__table__).compile(dialect=dialect))

        assert "CREATE TABLE" in ddl
