from __future__ import annotations

import time
from dataclasses import asdict, dataclass
from functools import lru_cache
from typing import Any, Literal
from uuid import UUID

from sqlalchemy.orm import Session, sessionmaker

from news_scor.config.settings import get_settings
from news_scor.db.models import AnalysisRun, utc_now
from news_scor.db.repositories import get_analysis_run, update_analysis_run_status
from news_scor.db.session import create_db_engine, create_session_factory, session_scope
from news_scor.domain.clustering import CompanyAliasMap, load_company_alias_map
from news_scor.infrastructure.openrouter import OpenRouterRankingClient
from news_scor.services.llm_ranking import RankingClient
from news_scor.workers.celery_app import celery_app
from news_scor.workers.processing import process_analysis_batch

PROCESS_ANALYSIS_TASK_NAME = "news_scor.analysis.process"
FINAL_ANALYSIS_RUN_STATUSES = {"completed", "partial_completed", "failed"}


class AnalysisProcessingStartError(RuntimeError):
    pass


@dataclass(frozen=True)
class AnalysisProcessingStartResult:
    analysis_id: str
    status: str
    action: Literal["started", "already_processing", "skipped_final"]


@celery_app.task(name=PROCESS_ANALYSIS_TASK_NAME)
def process_analysis_run(analysis_id: str) -> dict[str, Any]:
    try:
        analysis_run_id = UUID(analysis_id)
    except ValueError as error:
        msg = "Invalid analysis_id for analysis processing task."
        raise AnalysisProcessingStartError(msg) from error

    session_factory = get_worker_session_factory()
    try:
        with session_scope(session_factory) as session:
            start_result = start_analysis_processing(session, analysis_run_id)
        if start_result.action == "skipped_final":
            return asdict(start_result)

        with session_scope(session_factory) as session:
            analysis_run = get_analysis_run(session, analysis_run_id)
            if analysis_run is None:
                msg = "Analysis run was not found."
                raise AnalysisProcessingStartError(msg)
            batch_result = process_analysis_batch(
                session=session,
                analysis_run=analysis_run,
                company_alias_map=get_worker_company_alias_map(),
                ranking_client=get_worker_ranking_client(),
                sleep=time.sleep,
            )
    except AnalysisProcessingStartError:
        raise
    except Exception as error:
        mark_analysis_run_failed_to_start(session_factory, analysis_run_id)
        msg = "Analysis run processing failed."
        raise AnalysisProcessingStartError(msg) from error

    return asdict(batch_result)


@lru_cache
def get_worker_session_factory() -> sessionmaker[Session]:
    settings = get_settings()
    engine = create_db_engine(settings.database_url)
    return create_session_factory(engine)


@lru_cache
def get_worker_company_alias_map() -> CompanyAliasMap:
    return load_company_alias_map()


@lru_cache
def get_worker_ranking_client() -> RankingClient:
    return OpenRouterRankingClient(settings=get_settings())


def start_analysis_processing(
    session: Session,
    analysis_run_id: UUID,
) -> AnalysisProcessingStartResult:
    analysis_run = get_analysis_run(session, analysis_run_id)
    if analysis_run is None:
        msg = "Analysis run was not found."
        raise AnalysisProcessingStartError(msg)

    if analysis_run.status in FINAL_ANALYSIS_RUN_STATUSES:
        return _start_result(analysis_run, "skipped_final")

    if analysis_run.status == "processing":
        return _start_result(analysis_run, "already_processing")

    if analysis_run.status != "queued":
        msg = "Analysis run status transition is not allowed."
        raise AnalysisProcessingStartError(msg)

    updated_analysis_run = update_analysis_run_status(
        session,
        analysis_run_id=analysis_run_id,
        status="processing",
        started_at=utc_now(),
    )
    return _start_result(updated_analysis_run, "started")


def mark_analysis_run_failed_to_start(
    session_factory: sessionmaker[Session],
    analysis_run_id: UUID,
) -> None:
    try:
        with session_scope(session_factory) as session:
            analysis_run = get_analysis_run(session, analysis_run_id)
            if analysis_run is None or analysis_run.status != "queued":
                return
            update_analysis_run_status(
                session,
                analysis_run_id=analysis_run_id,
                status="failed",
                error_message="Analysis run failed to start.",
            )
    except Exception:
        return


def _start_result(
    analysis_run: AnalysisRun,
    action: Literal["started", "already_processing", "skipped_final"],
) -> AnalysisProcessingStartResult:
    return AnalysisProcessingStartResult(
        analysis_id=str(analysis_run.id),
        status=analysis_run.status,
        action=action,
    )
