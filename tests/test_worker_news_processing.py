from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

import pytest

from news_scor.db.repositories import AnalysisResultSave
from news_scor.domain.clustering import CompanyAliasMap
from news_scor.services.llm_ranking import (
    FakeRankingClient,
    NewsRankingPayload,
    SingleNewsRankingResult,
)
from news_scor.workers import processing


class FailingRankingClient:
    def __init__(self) -> None:
        self.calls: list[NewsRankingPayload] = []

    def rank_news(self, news_payload: NewsRankingPayload):
        self.calls.append(news_payload)
        raise RuntimeError("transient provider failure")


def test_process_single_news_item_saves_completed_result(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    news_item = make_news_item()
    storage = install_storage_fakes(monkeypatch, news_item)
    client = FakeRankingClient(
        responses=(
            {
                "sentiment_score": 42,
                "sentiment_label": "positive",
                "confidence": 0.84,
                "explanation": "Краткое объяснение.",
                "negative_factors": [],
                "positive_factors": ["рост прибыли"],
            },
        ),
    )

    result = processing.process_single_news_item(
        session=object(),
        news_item=news_item,
        company_alias_map=CompanyAliasMap(lookup={}),
        ranking_client=client,
        sleep=lambda _seconds: None,
    )

    saved_result = storage.saved_results[0]

    assert result.status == "completed"
    assert news_item.normalized_company_name == "сбербанк"
    assert news_item.normalized_location == "москва"
    assert news_item.normalized_industry == "банки"
    assert news_item.cluster_key == "сбербанк|москва|банки"
    assert news_item.clustering_reason == "new_cluster_created"
    assert storage.saved_clusters[0].cluster_id == news_item.cluster_id
    assert storage.saved_clusters[0].news_count == 1
    assert saved_result.status == "completed"
    assert saved_result.news_item_id == news_item.id
    assert saved_result.sentiment_label == "positive"
    assert saved_result.sentiment_score == 42
    assert saved_result.confidence == Decimal("0.84")
    assert saved_result.needs_review is False
    assert saved_result.negative_factors == []
    assert saved_result.positive_factors == ["рост прибыли"]
    assert saved_result.attempt_count == 1
    assert saved_result.error_message is None
    assert len(client.calls) == 1


def test_process_single_news_item_saves_clustering_failure_without_llm_call(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    news_item = make_news_item(company_name="ООО")
    storage = install_storage_fakes(monkeypatch, news_item)
    client = FakeRankingClient()

    result = processing.process_single_news_item(
        session=object(),
        news_item=news_item,
        company_alias_map=CompanyAliasMap(lookup={}),
        ranking_client=client,
        sleep=lambda _seconds: None,
    )

    saved_result = storage.saved_results[0]

    assert result.status == "failed"
    assert result.attempt_count == 0
    assert result.sentiment_label is None
    assert result.sentiment_score is None
    assert news_item.clustering_reason == "clustering_failed"
    assert storage.saved_clusters == []
    assert saved_result.status == "failed"
    assert saved_result.cluster_id is None
    assert saved_result.sentiment_label is None
    assert saved_result.sentiment_score is None
    assert saved_result.attempt_count == 0
    assert saved_result.negative_factors == []
    assert saved_result.positive_factors == []
    assert saved_result.error_message is not None
    assert client.calls == []


def test_process_single_news_item_saves_llm_failure_after_three_attempts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    news_item = make_news_item()
    storage = install_storage_fakes(monkeypatch, news_item)
    client = FailingRankingClient()
    sleeps: list[float] = []

    result = processing.process_single_news_item(
        session=object(),
        news_item=news_item,
        company_alias_map=CompanyAliasMap(lookup={}),
        ranking_client=client,
        sleep=sleeps.append,
    )

    saved_result = storage.saved_results[0]

    assert result.status == "failed"
    assert result.cluster_id == news_item.cluster_id
    assert result.sentiment_label is None
    assert result.sentiment_score is None
    assert result.attempt_count == 3
    assert saved_result.status == "failed"
    assert saved_result.cluster_id == news_item.cluster_id
    assert saved_result.sentiment_label is None
    assert saved_result.sentiment_score is None
    assert saved_result.attempt_count == 3
    assert saved_result.negative_factors == []
    assert saved_result.positive_factors == []
    assert saved_result.error_message == "LLM ranking failed after 3 attempts."
    assert len(client.calls) == 3
    assert sleeps == [1, 2]


def test_process_single_news_item_keeps_one_result_per_news_item(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    news_item = make_news_item()
    storage = install_storage_fakes(monkeypatch, news_item)
    client = FakeRankingClient()

    processing.process_single_news_item(
        session=object(),
        news_item=news_item,
        company_alias_map=CompanyAliasMap(lookup={}),
        ranking_client=client,
        sleep=lambda _seconds: None,
    )
    processing.process_single_news_item(
        session=object(),
        news_item=news_item,
        company_alias_map=CompanyAliasMap(lookup={}),
        ranking_client=client,
        sleep=lambda _seconds: None,
    )

    assert len(storage.results_by_news_item_id) == 1
    assert len(storage.saved_results) == 2
    assert storage.results_by_news_item_id[news_item.id].news_item_id == news_item.id


def test_process_analysis_batch_finalizes_successful_batch(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    analysis_run = make_analysis_run(total_news=2)
    news_items = [make_news_item(analysis_run_id=analysis_run.id) for _ in range(2)]
    status_updates = install_batch_fakes(monkeypatch, analysis_run, news_items)

    monkeypatch.setattr(
        processing,
        "process_single_news_item",
        lambda **kwargs: make_processing_result(kwargs["news_item"], status="completed"),
    )

    result = processing.process_analysis_batch(
        session=object(),
        analysis_run=analysis_run,
        company_alias_map=CompanyAliasMap(lookup={}),
        ranking_client=FakeRankingClient(),
        sleep=lambda _seconds: None,
    )

    assert result.status == "completed"
    assert result.processed_news == 2
    assert result.failed_news == 0
    assert analysis_run.status == "completed"
    assert analysis_run.finished_at == status_updates.finished_at
    assert result.processed_news + result.failed_news <= analysis_run.total_news


def test_process_analysis_batch_finalizes_partial_completed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    analysis_run = make_analysis_run(total_news=2)
    news_items = [make_news_item(analysis_run_id=analysis_run.id) for _ in range(2)]
    install_batch_fakes(monkeypatch, analysis_run, news_items)
    statuses = iter(("completed", "failed"))

    monkeypatch.setattr(
        processing,
        "process_single_news_item",
        lambda **kwargs: make_processing_result(kwargs["news_item"], status=next(statuses)),
    )

    result = processing.process_analysis_batch(
        session=object(),
        analysis_run=analysis_run,
        company_alias_map=CompanyAliasMap(lookup={}),
        ranking_client=FakeRankingClient(),
        sleep=lambda _seconds: None,
    )

    assert result.status == "partial_completed"
    assert result.processed_news == 1
    assert result.failed_news == 1
    assert result.processed_news + result.failed_news <= analysis_run.total_news


def test_process_analysis_batch_finalizes_failed_when_no_successful_results(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    analysis_run = make_analysis_run(total_news=2)
    news_items = [make_news_item(analysis_run_id=analysis_run.id) for _ in range(2)]
    install_batch_fakes(monkeypatch, analysis_run, news_items)

    monkeypatch.setattr(
        processing,
        "process_single_news_item",
        lambda **kwargs: make_processing_result(kwargs["news_item"], status="failed"),
    )

    result = processing.process_analysis_batch(
        session=object(),
        analysis_run=analysis_run,
        company_alias_map=CompanyAliasMap(lookup={}),
        ranking_client=FakeRankingClient(),
        sleep=lambda _seconds: None,
    )

    assert result.status == "failed"
    assert result.processed_news == 0
    assert result.failed_news == 2
    assert result.processed_news + result.failed_news <= analysis_run.total_news


def test_process_analysis_batch_continues_after_one_news_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    analysis_run = make_analysis_run(total_news=2)
    news_items = [make_news_item(analysis_run_id=analysis_run.id) for _ in range(2)]
    install_batch_fakes(monkeypatch, analysis_run, news_items)
    saved_failed_results: list[AnalysisResultSave] = []
    calls: list[object] = []

    def fake_process_single_news_item(**kwargs):
        news_item = kwargs["news_item"]
        calls.append(news_item)
        if len(calls) == 1:
            raise RuntimeError("unexpected ranking error")
        return make_processing_result(news_item, status="completed")

    monkeypatch.setattr(processing, "process_single_news_item", fake_process_single_news_item)
    monkeypatch.setattr(
        processing,
        "save_analysis_result",
        lambda _session, data: saved_failed_results.append(data),
    )

    result = processing.process_analysis_batch(
        session=object(),
        analysis_run=analysis_run,
        company_alias_map=CompanyAliasMap(lookup={}),
        ranking_client=FakeRankingClient(),
        sleep=lambda _seconds: None,
    )

    assert result.status == "partial_completed"
    assert result.processed_news == 1
    assert result.failed_news == 1
    assert len(calls) == 2
    assert saved_failed_results[0].news_item_id == news_items[0].id
    assert saved_failed_results[0].status == "failed"
    assert saved_failed_results[0].negative_factors == []
    assert saved_failed_results[0].positive_factors == []
    assert saved_failed_results[0].error_message == "News item processing failed."


def test_recalculate_analysis_run_cluster_aggregates_after_successful_batch(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    analysis_run = make_analysis_run()
    cluster = make_cluster(analysis_run)
    first_news_id = uuid4()
    second_news_id = uuid4()
    saved_clusters = install_aggregate_fakes(
        monkeypatch,
        analysis_run,
        cluster,
        [
            make_analysis_result(first_news_id, status="completed", sentiment_score=60),
            make_analysis_result(second_news_id, status="completed", sentiment_score=20),
        ],
    )

    recalculated = processing.recalculate_analysis_run_cluster_aggregates(
        session=object(),
        analysis_run=analysis_run,
    )

    saved_cluster = saved_clusters[0]

    assert recalculated == (saved_cluster,)
    assert saved_cluster.news_count == 2
    assert saved_cluster.scored_news_count == 2
    assert saved_cluster.failed_news_count == 0
    assert saved_cluster.avg_sentiment_score == Decimal("40.0")
    assert saved_cluster.cluster_sentiment_label == "positive"
    assert saved_cluster.negative_count == 0
    assert saved_cluster.neutral_count == 1
    assert saved_cluster.positive_count == 1


def test_recalculate_analysis_run_cluster_aggregates_with_failed_news(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    analysis_run = make_analysis_run()
    cluster = make_cluster(analysis_run)
    saved_clusters = install_aggregate_fakes(
        monkeypatch,
        analysis_run,
        cluster,
        [
            make_analysis_result(uuid4(), status="completed", sentiment_score=-50),
            make_analysis_result(uuid4(), status="failed", sentiment_score=None),
        ],
    )

    processing.recalculate_analysis_run_cluster_aggregates(
        session=object(),
        analysis_run=analysis_run,
    )

    saved_cluster = saved_clusters[0]

    assert saved_cluster.news_count == 2
    assert saved_cluster.scored_news_count == 1
    assert saved_cluster.failed_news_count == 1
    assert saved_cluster.avg_sentiment_score == Decimal("-50.0")
    assert saved_cluster.cluster_sentiment_label == "negative"
    assert saved_cluster.negative_count == 1
    assert saved_cluster.neutral_count == 0
    assert saved_cluster.positive_count == 0


def test_recalculate_analysis_run_cluster_aggregates_is_idempotent(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    analysis_run = make_analysis_run()
    cluster = make_cluster(analysis_run)
    saved_by_key = install_aggregate_upsert_fakes(
        monkeypatch,
        analysis_run,
        cluster,
        [
            make_analysis_result(uuid4(), status="completed", sentiment_score=10),
            make_analysis_result(uuid4(), status="failed", sentiment_score=None),
        ],
    )

    processing.recalculate_analysis_run_cluster_aggregates(
        session=object(),
        analysis_run=analysis_run,
    )
    processing.recalculate_analysis_run_cluster_aggregates(
        session=object(),
        analysis_run=analysis_run,
    )

    assert len(saved_by_key) == 1
    assert saved_by_key[(analysis_run.id, cluster.cluster_id)].news_count == 2


def make_news_item(**overrides):
    values = {
        "id": uuid4(),
        "analysis_run_id": uuid4(),
        "company_name": "ПАО Сбербанк",
        "location": "Москва",
        "industry": "Банки",
        "title": "Сбербанк сообщил о росте прибыли",
        "text": "Компания сообщила о росте прибыли по итогам квартала.",
        "source_url": "https://example.ru/news/1",
        "published_at": datetime(2026, 6, 12, 10, 30, tzinfo=UTC),
        "normalized_company_name": None,
        "normalized_location": None,
        "normalized_industry": None,
        "cluster_key": None,
        "cluster_id": None,
        "clustering_reason": None,
        "clustering_details": None,
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def make_cluster(analysis_run, **overrides):
    values = {
        "analysis_run_id": analysis_run.id,
        "cluster_id": "sha256:cluster",
        "cluster_key": "сбербанк|москва|банки",
        "normalized_company_name": "сбербанк",
        "normalized_location": "москва",
        "normalized_industry": "банки",
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def make_analysis_result(news_item_id, *, status: str, sentiment_score: int | None):
    return SimpleNamespace(
        news_item_id=news_item_id,
        status=status,
        sentiment_score=sentiment_score,
    )


def make_analysis_run(**overrides):
    values = {
        "id": uuid4(),
        "status": "processing",
        "total_news": 1,
        "processed_news": 0,
        "failed_news": 0,
        "finished_at": None,
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def make_processing_result(news_item, *, status: str) -> SingleNewsRankingResult:
    is_completed = status == "completed"
    return SingleNewsRankingResult(
        news_id=str(news_item.id),
        status="completed" if is_completed else "failed",
        cluster_id="sha256:cluster" if is_completed else None,
        sentiment_label="positive" if is_completed else None,
        sentiment_score=55 if is_completed else None,
        confidence=0.9 if is_completed else None,
        needs_review=False,
        explanation="Краткое объяснение." if is_completed else None,
        negative_factors=(),
        positive_factors=("рост прибыли",) if is_completed else (),
        attempt_count=1 if is_completed else 3,
        clustering_reason="new_cluster_created",
        clustering_details={"stage": "test"},
        error_message=None if is_completed else "LLM ranking failed after 3 attempts.",
    )


def install_batch_fakes(
    monkeypatch: pytest.MonkeyPatch,
    analysis_run,
    news_items: list,
):
    finished_at = datetime(2026, 6, 12, 13, 0, tzinfo=UTC)
    status_updates = SimpleNamespace(finished_at=finished_at)

    monkeypatch.setattr(processing, "list_news_items_for_analysis_run", lambda *_args: news_items)
    monkeypatch.setattr(processing, "utc_now", lambda: finished_at)
    monkeypatch.setattr(
        processing,
        "recalculate_analysis_run_cluster_aggregates",
        lambda **_kwargs: (),
    )

    def fake_update_analysis_run_status(
        _session,
        *,
        analysis_run_id,
        status,
        processed_news,
        failed_news,
        finished_at,
    ):
        assert analysis_run_id == analysis_run.id
        assert processed_news + failed_news <= analysis_run.total_news
        analysis_run.status = status
        analysis_run.processed_news = processed_news
        analysis_run.failed_news = failed_news
        analysis_run.finished_at = finished_at
        return analysis_run

    monkeypatch.setattr(
        processing,
        "update_analysis_run_status",
        fake_update_analysis_run_status,
    )

    return status_updates


def install_aggregate_fakes(
    monkeypatch: pytest.MonkeyPatch,
    analysis_run,
    cluster,
    analysis_results: list,
):
    saved_clusters = []

    monkeypatch.setattr(processing, "list_clusters_for_analysis_run", lambda *_args: [cluster])
    monkeypatch.setattr(
        processing,
        "list_analysis_results_for_cluster",
        lambda *_args, **_kwargs: analysis_results,
    )
    monkeypatch.setattr(
        processing,
        "save_cluster",
        lambda _session, data: saved_clusters.append(data),
    )

    return saved_clusters


def install_aggregate_upsert_fakes(
    monkeypatch: pytest.MonkeyPatch,
    analysis_run,
    cluster,
    analysis_results: list,
):
    saved_by_key = {}

    monkeypatch.setattr(processing, "list_clusters_for_analysis_run", lambda *_args: [cluster])
    monkeypatch.setattr(
        processing,
        "list_analysis_results_for_cluster",
        lambda *_args, **_kwargs: analysis_results,
    )

    def fake_save_cluster(_session, data):
        assert data.analysis_run_id == analysis_run.id
        saved_by_key[(data.analysis_run_id, data.cluster_id)] = data

    monkeypatch.setattr(processing, "save_cluster", fake_save_cluster)

    return saved_by_key


def install_storage_fakes(monkeypatch: pytest.MonkeyPatch, news_item):
    storage = SimpleNamespace(
        saved_clusters=[],
        saved_results=[],
        results_by_news_item_id={},
    )

    monkeypatch.setattr(processing, "list_clusters_for_analysis_run", lambda *_args: [])
    monkeypatch.setattr(
        processing,
        "count_news_items_in_cluster",
        lambda *_args, **_kwargs: 1,
    )

    def fake_update_news_item_clustering_fields(_session, *, news_item_id, **fields):
        assert news_item_id == news_item.id
        for field_name, field_value in fields.items():
            setattr(news_item, field_name, field_value)
        return news_item

    def fake_save_cluster(_session, data):
        storage.saved_clusters.append(data)
        return data

    def fake_save_analysis_result(_session, data: AnalysisResultSave):
        storage.saved_results.append(data)
        storage.results_by_news_item_id[data.news_item_id] = data
        return data

    monkeypatch.setattr(
        processing,
        "update_news_item_clustering_fields",
        fake_update_news_item_clustering_fields,
    )
    monkeypatch.setattr(processing, "save_cluster", fake_save_cluster)
    monkeypatch.setattr(processing, "save_analysis_result", fake_save_analysis_result)

    return storage
