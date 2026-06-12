from __future__ import annotations

import importlib
import sys

import pytest


def test_celery_app_uses_redis_url_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("REDIS_URL", "redis://redis:6379/0")
    celery_app_module, _ = reload_worker_modules()

    assert celery_app_module.celery_app.conf.broker_url == "redis://redis:6379/0"


def test_process_analysis_task_is_registered(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("REDIS_URL", "redis://redis:6379/0")
    celery_app_module, tasks_module = reload_worker_modules()

    assert tasks_module.PROCESS_ANALYSIS_TASK_NAME in celery_app_module.celery_app.tasks


def test_placeholder_task_does_not_imitate_completed_analysis(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.delenv("OPENROUTER_BASE_URL", raising=False)
    monkeypatch.delenv("OPENROUTER_MODEL", raising=False)
    monkeypatch.setenv("REDIS_URL", "redis://redis:6379/0")
    _, tasks_module = reload_worker_modules()

    with pytest.raises(NotImplementedError):
        tasks_module.process_analysis_run.run("analysis-id")


def test_worker_modules_import_without_openrouter_settings(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.delenv("OPENROUTER_BASE_URL", raising=False)
    monkeypatch.delenv("OPENROUTER_MODEL", raising=False)
    monkeypatch.setenv("REDIS_URL", "redis://redis:6379/0")

    reload_worker_modules()


def reload_worker_modules():
    sys.modules.pop("news_scor.workers", None)
    sys.modules.pop("news_scor.workers.tasks", None)
    sys.modules.pop("news_scor.workers.celery_app", None)
    celery_app_module = importlib.import_module("news_scor.workers.celery_app")
    tasks_module = importlib.import_module("news_scor.workers.tasks")
    return celery_app_module, tasks_module
