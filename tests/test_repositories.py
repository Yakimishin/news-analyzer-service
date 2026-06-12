from __future__ import annotations

import os
from collections.abc import Iterator
from datetime import UTC, datetime
from decimal import Decimal

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from news_scor.db.models import AnalysisResult, AnalysisRun, Cluster, NewsItem
from news_scor.db.repositories import (
    AnalysisResultSave,
    ClusterSave,
    NewsItemCreate,
    create_analysis_run,
    save_analysis_result,
    save_cluster,
    save_news_items,
    update_analysis_run_status,
)
from news_scor.db.session import create_db_engine, create_session_factory, session_scope

pytestmark = pytest.mark.skipif(
    not os.getenv("TEST_DATABASE_URL") or os.getenv("ALLOW_DESTRUCTIVE_DB_TESTS") != "1",
    reason=(
        "Repository integration tests require TEST_DATABASE_URL "
        "and ALLOW_DESTRUCTIVE_DB_TESTS=1."
    ),
)


@pytest.fixture()
def session_factory() -> Iterator[sessionmaker[Session]]:
    database_url = os.environ["TEST_DATABASE_URL"]
    engine = create_db_engine(database_url)
    config = Config("alembic.ini")
    config.set_main_option("sqlalchemy.url", database_url)

    with engine.begin() as connection:
        connection.execute(sa.text("DROP SCHEMA IF EXISTS public CASCADE"))
        connection.execute(sa.text("CREATE SCHEMA public"))

    command.upgrade(config, "head")

    try:
        yield create_session_factory(engine)
    finally:
        command.downgrade(config, "base")
        engine.dispose()


def test_repositories_save_analysis_run_news_cluster_and_result(
    session_factory: sessionmaker[Session],
) -> None:
    with session_scope(session_factory) as session:
        analysis_run = create_analysis_run(session, total_news=1)
        news_items = save_news_items(
            session,
            analysis_run_id=analysis_run.id,
            news_items=[sample_news_item()],
        )
        cluster = save_cluster(session, sample_cluster(analysis_run.id))
        result = save_analysis_result(
            session,
            AnalysisResultSave(
                analysis_run_id=analysis_run.id,
                news_item_id=news_items[0].id,
                cluster_id=cluster.cluster_id,
                status="completed",
                sentiment_label="positive",
                sentiment_score=70,
                confidence=Decimal("0.91"),
                needs_review=False,
                explanation="Positive business context.",
                positive_factors=["contract"],
                negative_factors=[],
                attempt_count=1,
            ),
        )

        assert analysis_run.status == "queued"
        assert news_items[0].analysis_run_id == analysis_run.id
        assert cluster.news_count == 1
        assert result.news_item_id == news_items[0].id

    with session_factory() as session:
        assert count_rows(session, AnalysisRun) == 1
        assert count_rows(session, NewsItem) == 1
        assert count_rows(session, Cluster) == 1
        assert count_rows(session, AnalysisResult) == 1


def test_repositories_update_status_cluster_and_existing_result(
    session_factory: sessionmaker[Session],
) -> None:
    with session_scope(session_factory) as session:
        analysis_run = create_analysis_run(session, total_news=1)
        news_item = save_news_items(
            session,
            analysis_run_id=analysis_run.id,
            news_items=[sample_news_item()],
        )[0]
        save_cluster(session, sample_cluster(analysis_run.id))
        save_cluster(
            session,
            sample_cluster(
                analysis_run.id,
                scored_news_count=1,
                avg_sentiment_score=Decimal("20"),
                cluster_sentiment_label="neutral",
                neutral_count=1,
            ),
        )
        save_analysis_result(
            session,
            AnalysisResultSave(
                analysis_run_id=analysis_run.id,
                news_item_id=news_item.id,
                cluster_id="cluster-1",
                status="completed",
                sentiment_label="neutral",
                sentiment_score=0,
                confidence=Decimal("0.8"),
                explanation="Initial result.",
                attempt_count=1,
            ),
        )
        save_analysis_result(
            session,
            AnalysisResultSave(
                analysis_run_id=analysis_run.id,
                news_item_id=news_item.id,
                cluster_id="cluster-1",
                status="completed",
                sentiment_label="positive",
                sentiment_score=55,
                confidence=Decimal("0.9"),
                explanation="Updated result.",
                positive_factors=["growth"],
                attempt_count=2,
            ),
        )
        update_analysis_run_status(
            session,
            analysis_run_id=analysis_run.id,
            status="completed",
            processed_news=1,
            failed_news=0,
            finished_at=datetime.now(UTC),
        )

    with session_factory() as session:
        cluster = session.scalar(select(Cluster).where(Cluster.cluster_id == "cluster-1"))
        result = session.scalar(
            select(AnalysisResult).where(AnalysisResult.news_item_id == news_item.id)
        )
        analysis_run = session.get(AnalysisRun, analysis_run.id)

        assert count_rows(session, Cluster) == 1
        assert count_rows(session, AnalysisResult) == 1
        assert cluster is not None
        assert cluster.scored_news_count == 1
        assert cluster.cluster_sentiment_label == "neutral"
        assert result is not None
        assert result.sentiment_label == "positive"
        assert result.attempt_count == 2
        assert analysis_run is not None
        assert analysis_run.status == "completed"


def test_session_scope_rolls_back_transaction_on_save_error(
    session_factory: sessionmaker[Session],
) -> None:
    with pytest.raises(IntegrityError):
        with session_scope(session_factory) as session:
            analysis_run = create_analysis_run(session, total_news=1)
            save_news_items(
                session,
                analysis_run_id=analysis_run.id,
                news_items=[sample_news_item()],
            )
            save_cluster(session, sample_cluster(analysis_run.id, news_count=0))

    with session_factory() as session:
        assert count_rows(session, AnalysisRun) == 0
        assert count_rows(session, NewsItem) == 0
        assert count_rows(session, Cluster) == 0


def sample_news_item() -> NewsItemCreate:
    return NewsItemCreate(
        company_name="PAO Severstal",
        location="Cherepovets",
        industry="Metallurgy",
        title="Company signed a major contract",
        text="Company reported a new contract and production program growth.",
        source_url="https://example.ru/news/1",
        published_at=datetime(2026, 6, 1, 9, 0, tzinfo=UTC),
    )


def sample_cluster(
    analysis_run_id,
    *,
    news_count: int = 1,
    scored_news_count: int = 0,
    avg_sentiment_score: Decimal | None = None,
    cluster_sentiment_label: str | None = None,
    negative_count: int = 0,
    neutral_count: int = 0,
    positive_count: int = 0,
) -> ClusterSave:
    return ClusterSave(
        analysis_run_id=analysis_run_id,
        cluster_id="cluster-1",
        cluster_key="severstal|cherepovets|metallurgy",
        normalized_company_name="severstal",
        normalized_location="cherepovets",
        normalized_industry="metallurgy",
        news_count=news_count,
        scored_news_count=scored_news_count,
        avg_sentiment_score=avg_sentiment_score,
        cluster_sentiment_label=cluster_sentiment_label,
        negative_count=negative_count,
        neutral_count=neutral_count,
        positive_count=positive_count,
    )


def count_rows(session: Session, model) -> int:
    return session.scalar(select(func.count()).select_from(model)) or 0
