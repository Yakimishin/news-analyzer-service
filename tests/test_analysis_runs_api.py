from __future__ import annotations

from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from news_scor.api import analysis_runs
from news_scor.api.dependencies import get_db_session, get_task_queue
from news_scor.app import create_app

ANALYSIS_ID = UUID("3f00c655-c9d7-45b1-9d56-71ecb04a0de5")


class FakeAnalysisRun:
    id = ANALYSIS_ID
    status = "queued"


class FakeDbSession:
    def __init__(self) -> None:
        self.events: list[str] = []

    def commit(self) -> None:
        self.events.append("commit")

    def rollback(self) -> None:
        self.events.append("rollback")


class FakeTaskQueue:
    def __init__(self, events: list[str], *, should_fail: bool = False) -> None:
        self.events = events
        self.should_fail = should_fail
        self.task_name: str | None = None
        self.task_args: list[str] | None = None

    def send_task(self, name: str, args: list[str]):
        self.events.append("send_task")
        self.task_name = name
        self.task_args = args
        if self.should_fail:
            raise RuntimeError("queue is unavailable")


def test_post_analysis_runs_accepts_valid_request_and_enqueues_task(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db_session = FakeDbSession()
    task_queue = FakeTaskQueue(db_session.events)
    client = create_test_client(db_session, task_queue)
    install_repository_fakes(monkeypatch, db_session.events)

    response = client.post("/analysis-runs", json=valid_payload())

    assert response.status_code == 202
    assert response.json() == {"analysis_id": str(ANALYSIS_ID), "status": "queued"}
    assert db_session.events == ["create_run", "save_news_items", "commit", "send_task"]
    assert task_queue.task_name == analysis_runs.PROCESS_ANALYSIS_TASK_NAME
    assert task_queue.task_args == [str(ANALYSIS_ID)]


def test_post_analysis_runs_marks_run_failed_when_enqueue_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db_session = FakeDbSession()
    task_queue = FakeTaskQueue(db_session.events, should_fail=True)
    client = create_test_client(db_session, task_queue, raise_server_exceptions=False)
    install_repository_fakes(monkeypatch, db_session.events)

    response = client.post("/analysis-runs", json=valid_payload())

    assert response.status_code == 500
    assert response.json() == {
        "error": {
            "code": "internal_error",
            "message": "Internal server error.",
        },
    }
    assert db_session.events == [
        "create_run",
        "save_news_items",
        "commit",
        "send_task",
        "mark_failed",
        "commit",
    ]


def test_post_analysis_runs_rejects_empty_news() -> None:
    client = create_test_client(FakeDbSession(), FakeTaskQueue([]))

    response = client.post("/analysis-runs", json={"news": []})

    assert response.status_code == 422


def test_post_analysis_runs_rejects_more_than_100_news() -> None:
    client = create_test_client(FakeDbSession(), FakeTaskQueue([]))

    response = client.post("/analysis-runs", json={"news": [valid_news_item()] * 101})

    assert response.status_code == 422


def test_post_analysis_runs_rejects_non_ru_source_url() -> None:
    client = create_test_client(FakeDbSession(), FakeTaskQueue([]))
    payload = valid_payload()
    payload["news"][0]["source_url"] = "https://example.com/news/1"

    response = client.post("/analysis-runs", json=payload)

    assert response.status_code == 422


def create_test_client(
    db_session: FakeDbSession,
    task_queue: FakeTaskQueue,
    *,
    raise_server_exceptions: bool = True,
) -> TestClient:
    app = create_app()

    def override_db_session():
        yield db_session

    app.dependency_overrides[get_db_session] = override_db_session
    app.dependency_overrides[get_task_queue] = lambda: task_queue
    return TestClient(app, raise_server_exceptions=raise_server_exceptions)


def install_repository_fakes(monkeypatch: pytest.MonkeyPatch, events: list[str]) -> None:
    def fake_create_analysis_run(db_session, *, total_news: int):
        assert total_news == 1
        events.append("create_run")
        return FakeAnalysisRun()

    def fake_save_news_items(db_session, *, analysis_run_id, news_items):
        assert analysis_run_id == ANALYSIS_ID
        assert len(news_items) == 1
        events.append("save_news_items")
        return []

    def fake_update_analysis_run_status(db_session, *, analysis_run_id, status, error_message):
        assert analysis_run_id == ANALYSIS_ID
        assert status == "failed"
        assert error_message == "Failed to enqueue analysis task."
        events.append("mark_failed")
        return FakeAnalysisRun()

    monkeypatch.setattr(analysis_runs, "create_analysis_run", fake_create_analysis_run)
    monkeypatch.setattr(analysis_runs, "save_news_items", fake_save_news_items)
    monkeypatch.setattr(
        analysis_runs,
        "update_analysis_run_status",
        fake_update_analysis_run_status,
    )


def valid_payload() -> dict:
    return {"news": [valid_news_item()]}


def valid_news_item() -> dict:
    return {
        "company_name": "Company",
        "location": "Moscow",
        "industry": "Finance",
        "title": "Company announced a new project",
        "text": "Company announced a new project with local partners.",
        "source_url": "https://example.ru/news/1",
        "published_at": "2026-06-01T09:00:00Z",
    }
