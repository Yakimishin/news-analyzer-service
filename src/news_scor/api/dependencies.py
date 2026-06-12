from collections.abc import Iterator
from functools import lru_cache

from celery import Celery
from sqlalchemy.orm import Session, sessionmaker

from news_scor.config.settings import get_settings
from news_scor.db.session import create_db_engine, create_session_factory
from news_scor.workers.celery_app import celery_app


@lru_cache
def get_app_session_factory() -> sessionmaker[Session]:
    settings = get_settings()
    engine = create_db_engine(settings.database_url)
    return create_session_factory(engine)


def get_db_session() -> Iterator[Session]:
    session_factory = get_app_session_factory()
    session = session_factory()
    try:
        yield session
    finally:
        session.close()


def get_task_queue() -> Celery:
    settings = get_settings()
    celery_app.conf.broker_url = settings.redis_url
    celery_app.conf.result_backend = None
    return celery_app
