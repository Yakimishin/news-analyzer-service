from __future__ import annotations

from typing import Annotated
from uuid import UUID

from celery import Celery
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from news_scor.api.dependencies import get_db_session, get_task_queue
from news_scor.api.dto import (
    AnalysisRunCreateRequest,
    AnalysisRunCreateResponse,
    AnalysisRunStatusResponse,
)
from news_scor.db.repositories import (
    NewsItemCreate,
    create_analysis_run,
    get_analysis_run,
    save_news_items,
    update_analysis_run_status,
)
from news_scor.services.analysis_read_model import build_analysis_result_read_model
from news_scor.workers.tasks import PROCESS_ANALYSIS_TASK_NAME

router = APIRouter(tags=["analysis"])
UNFINISHED_ANALYSIS_STATUSES = {"queued", "processing"}


class AnalysisTaskEnqueueError(RuntimeError):
    pass


@router.post(
    "/analysis-runs",
    response_model=AnalysisRunCreateResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def create_analysis_run_endpoint(
    request: AnalysisRunCreateRequest,
    db_session: Annotated[Session, Depends(get_db_session)],
    task_queue: Annotated[Celery, Depends(get_task_queue)],
) -> AnalysisRunCreateResponse:
    analysis_id = save_analysis_request(db_session, request)
    enqueue_analysis_task(db_session, task_queue, analysis_id)
    return AnalysisRunCreateResponse(analysis_id=analysis_id, status="queued")


@router.get("/analysis-runs/{analysis_id}", response_model=AnalysisRunStatusResponse)
def get_analysis_run_endpoint(
    analysis_id: UUID,
    db_session: Annotated[Session, Depends(get_db_session)],
) -> AnalysisRunStatusResponse:
    analysis_run = get_analysis_run(db_session, analysis_id)
    if analysis_run is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Analysis run was not found.",
        )

    return AnalysisRunStatusResponse(
        analysis_id=analysis_run.id,
        status=analysis_run.status,
        total_news=analysis_run.total_news,
        processed_news=analysis_run.processed_news,
        failed_news=analysis_run.failed_news,
        created_at=analysis_run.created_at,
        started_at=analysis_run.started_at,
        finished_at=analysis_run.finished_at,
        error_message=analysis_run.error_message,
    )


@router.get("/analysis-runs/{analysis_id}/result")
def get_analysis_run_result_endpoint(
    analysis_id: UUID,
    db_session: Annotated[Session, Depends(get_db_session)],
):
    analysis_run = get_analysis_run(db_session, analysis_id)
    if analysis_run is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Analysis run was not found.",
        )

    if analysis_run.status in UNFINISHED_ANALYSIS_STATUSES:
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content={
                "analysis_id": str(analysis_run.id),
                "status": analysis_run.status,
                "message": "Analysis is not finished yet.",
            },
        )

    return build_analysis_result_read_model(
        session=db_session,
        analysis_run_id=analysis_id,
    )


def save_analysis_request(db_session: Session, request: AnalysisRunCreateRequest) -> UUID:
    try:
        analysis_run = create_analysis_run(db_session, total_news=len(request.news))
        save_news_items(
            db_session,
            analysis_run_id=analysis_run.id,
            news_items=[
                NewsItemCreate(
                    company_name=item.company_name,
                    location=item.location,
                    industry=item.industry,
                    title=item.title,
                    text=item.text,
                    source_url=item.source_url,
                    published_at=item.published_at,
                )
                for item in request.news
            ],
        )
        db_session.commit()
        return analysis_run.id
    except Exception:
        db_session.rollback()
        raise


def enqueue_analysis_task(db_session: Session, task_queue: Celery, analysis_id: UUID) -> None:
    try:
        task_queue.send_task(PROCESS_ANALYSIS_TASK_NAME, args=[str(analysis_id)])
    except Exception as error:
        mark_analysis_run_failed_after_enqueue_error(db_session, analysis_id)
        raise AnalysisTaskEnqueueError("Failed to enqueue analysis task.") from error


def mark_analysis_run_failed_after_enqueue_error(db_session: Session, analysis_id: UUID) -> None:
    try:
        update_analysis_run_status(
            db_session,
            analysis_run_id=analysis_id,
            status="failed",
            error_message="Failed to enqueue analysis task.",
        )
        db_session.commit()
    except Exception:
        db_session.rollback()
