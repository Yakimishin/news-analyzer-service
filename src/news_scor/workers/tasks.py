from __future__ import annotations

from news_scor.workers.celery_app import celery_app

PROCESS_ANALYSIS_TASK_NAME = "news_scor.analysis.process"


@celery_app.task(name=PROCESS_ANALYSIS_TASK_NAME)
def process_analysis_run(analysis_id: str) -> None:
    raise NotImplementedError(
        f"Task {PROCESS_ANALYSIS_TASK_NAME} is registered for analysis_id={analysis_id}, "
        "but analysis processing is implemented in later backlog tasks."
    )
