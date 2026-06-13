from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

import pytest

from news_scor.db.repositories import AnalysisResultSave
from news_scor.domain.clustering import CompanyAliasMap
from news_scor.services.llm_ranking import FakeRankingClient, NewsRankingPayload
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
