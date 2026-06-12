from __future__ import annotations

import os

from celery import Celery

REDIS_URL_ENV = "REDIS_URL"


def create_celery_app(redis_url: str | None = None) -> Celery:
    app = Celery("news_scor")
    app.conf.update(
        task_serializer="json",
        accept_content=["json"],
        result_serializer="json",
        task_track_started=True,
        timezone="UTC",
        enable_utc=True,
        imports=("news_scor.workers.tasks",),
    )

    resolved_redis_url = redis_url or os.getenv(REDIS_URL_ENV)
    if resolved_redis_url is not None:
        app.conf.broker_url = resolved_redis_url
        app.conf.result_backend = None

    return app


celery_app = create_celery_app()
