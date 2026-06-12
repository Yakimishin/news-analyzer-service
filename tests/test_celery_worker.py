from __future__ import annotations

import importlib
import sys
from contextlib import contextmanager
from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import uuid4

import pytest


def test_celery_app_uses_redis_url_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("REDIS_URL", "redis://redis:6379/0")
    celery_app_module, _ = reload_worker_modules()

    assert celery_app_module.celery_app.conf.broker_url == "redis://redis:6379/0"


def test_process_analysis_task_is_registered(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("REDIS_URL", "redis://redis:6379/0")
    celery_app_module, tasks_module = reload_worker_modules()

    assert tasks_module.PROCESS_ANALYSIS_TASK_NAME in celery_app_module.celery_app.tasks


def test_process_analysis_task_rejects_invalid_analysis_id_without_private_values(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("OPENROUTER" + "_API_KEY", raising=False)
    monkeypatch.delenv("OPENROUTER_BASE_URL", raising=False)
    monkeypatch.delenv("OPENROUTER_MODEL", raising=False)
    monkeypatch.setenv("REDIS_URL", "redis://redis:6379/0")
    _, tasks_module = reload_worker_modules()

    with pytest.raises(tasks_module.AnalysisProcessingStartError) as error:
        tasks_module.process_analysis_run.run("not-a-uuid")

    message = str(error.value)

    assert "Invalid analysis_id" in message
    assert "OPENROUTER" not in message
    assert "postgresql+" not in message


def test_start_analysis_processing_moves_queued_run_to_processing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("REDIS_URL", "redis://redis:6379/0")
    _, tasks_module = reload_worker_modules()
    analysis_id = uuid4()
    started_at = datetime(2026, 6, 12, 10, 0, tzinfo=UTC)
    analysis_run = SimpleNamespace(id=analysis_id, status="queued", started_at=None)

    def fake_update_analysis_run_status(
        _session,
        *,
        analysis_run_id,
        status,
        started_at,
    ):
        assert analysis_run_id == analysis_id
        analysis_run.status = status
        analysis_run.started_at = started_at
        return analysis_run

    monkeypatch.setattr(tasks_module, "get_analysis_run", lambda _session, _id: analysis_run)
    monkeypatch.setattr(tasks_module, "utc_now", lambda: started_at)
    monkeypatch.setattr(
        tasks_module,
        "update_analysis_run_status",
        fake_update_analysis_run_status,
    )

    result = tasks_module.start_analysis_processing(object(), analysis_id)

    assert result.action == "started"
    assert result.status == "processing"
    assert result.analysis_id == str(analysis_id)
    assert analysis_run.started_at == started_at


def test_start_analysis_processing_rejects_disallowed_status_transition(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("REDIS_URL", "redis://redis:6379/0")
    _, tasks_module = reload_worker_modules()
    analysis_id = uuid4()
    analysis_run = SimpleNamespace(id=analysis_id, status="unknown")

    monkeypatch.setattr(tasks_module, "get_analysis_run", lambda _session, _id: analysis_run)

    with pytest.raises(tasks_module.AnalysisProcessingStartError) as error:
        tasks_module.start_analysis_processing(object(), analysis_id)

    assert str(error.value) == "Analysis run status transition is not allowed."


def test_start_analysis_processing_skips_final_status_without_duplicate_work(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("REDIS_URL", "redis://redis:6379/0")
    _, tasks_module = reload_worker_modules()
    analysis_id = uuid4()
    analysis_run = SimpleNamespace(id=analysis_id, status="completed")

    monkeypatch.setattr(tasks_module, "get_analysis_run", lambda _session, _id: analysis_run)

    def fail_if_update_is_called(*_args, **_kwargs):
        raise AssertionError("Final analysis run must not be updated")

    monkeypatch.setattr(tasks_module, "update_analysis_run_status", fail_if_update_is_called)

    result = tasks_module.start_analysis_processing(object(), analysis_id)

    assert result.action == "skipped_final"
    assert result.status == "completed"


def test_start_analysis_processing_reports_missing_run_without_private_values(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("REDIS_URL", "redis://redis:6379/0")
    _, tasks_module = reload_worker_modules()

    monkeypatch.setattr(tasks_module, "get_analysis_run", lambda _session, _id: None)

    with pytest.raises(tasks_module.AnalysisProcessingStartError) as error:
        tasks_module.start_analysis_processing(object(), uuid4())

    message = str(error.value)

    assert message == "Analysis run was not found."
    assert "OPENROUTER" not in message
    assert "postgresql+" not in message


def test_mark_analysis_run_failed_to_start_uses_queued_to_failed_transition(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("REDIS_URL", "redis://redis:6379/0")
    _, tasks_module = reload_worker_modules()
    analysis_id = uuid4()
    analysis_run = SimpleNamespace(id=analysis_id, status="queued", error_message=None)

    @contextmanager
    def fake_session_scope(_session_factory):
        yield object()

    def fake_update_analysis_run_status(
        _session,
        *,
        analysis_run_id,
        status,
        error_message,
    ):
        assert analysis_run_id == analysis_id
        analysis_run.status = status
        analysis_run.error_message = error_message
        return analysis_run

    monkeypatch.setattr(tasks_module, "session_scope", fake_session_scope)
    monkeypatch.setattr(tasks_module, "get_analysis_run", lambda _session, _id: analysis_run)
    monkeypatch.setattr(
        tasks_module,
        "update_analysis_run_status",
        fake_update_analysis_run_status,
    )

    tasks_module.mark_analysis_run_failed_to_start(object(), analysis_id)

    assert analysis_run.status == "failed"
    assert analysis_run.error_message == "Analysis run failed to start."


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
