from __future__ import annotations

from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

import pytest

from news_scor.services import analysis_read_model


def test_analysis_read_model_contains_successful_item_and_empty_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    analysis_run = make_analysis_run(status="completed")
    news_item = make_news_item(analysis_run, clustering_reason="exact_cluster_key_match")
    result = make_analysis_result(
        analysis_run,
        news_item,
        status="completed",
        sentiment_label="positive",
        sentiment_score=42,
        confidence=Decimal("0.84"),
        needs_review=False,
        explanation="Краткое объяснение.",
        positive_factors=["рост прибыли"],
        attempt_count=1,
    )
    cluster = make_cluster(
        analysis_run,
        news_item.cluster_id,
        scored_news_count=1,
        avg_sentiment_score=Decimal("42.00"),
        cluster_sentiment_label="positive",
        positive_count=1,
    )
    install_read_model_fakes(monkeypatch, analysis_run, [news_item], [result], [cluster])

    response = analysis_read_model.build_analysis_result_read_model(
        session=object(),
        analysis_run_id=analysis_run.id,
    )

    item = response["items"][0]

    assert response["analysis_id"] == str(analysis_run.id)
    assert response["status"] == "completed"
    assert response["errors"] == []
    assert item["news_id"] == str(news_item.id)
    assert item["status"] == "completed"
    assert item["cluster_id"] == news_item.cluster_id
    assert item["sentiment_label"] == "positive"
    assert item["sentiment_score"] == 42
    assert item["confidence"] == 0.84
    assert item["needs_review"] is False
    assert item["explanation"] == "Краткое объяснение."
    assert item["negative_factors"] == []
    assert item["positive_factors"] == ["рост прибыли"]
    assert item["clustering_reason"] == "exact_cluster_key_match"
    assert item["clustering_details"] == {"matched_cluster_id": news_item.cluster_id}
    assert "error_message" not in item


def test_analysis_read_model_contains_failed_item_and_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    analysis_run = make_analysis_run(status="partial_completed")
    news_item = make_news_item(
        analysis_run,
        cluster_id=None,
        clustering_reason="clustering_failed",
        clustering_details={"message": "Normalized company name is empty."},
    )
    result = make_analysis_result(
        analysis_run,
        news_item,
        status="failed",
        cluster_id=None,
        sentiment_label=None,
        sentiment_score=None,
        confidence=None,
        needs_review=False,
        explanation=None,
        negative_factors=[],
        positive_factors=[],
        error_message="Normalized company name is empty.",
        attempt_count=0,
    )
    install_read_model_fakes(monkeypatch, analysis_run, [news_item], [result], [])

    response = analysis_read_model.build_analysis_result_read_model(
        session=object(),
        analysis_run_id=analysis_run.id,
    )

    item = response["items"][0]
    error = response["errors"][0]

    assert item["status"] == "failed"
    assert item["cluster_id"] is None
    assert item["sentiment_label"] is None
    assert item["sentiment_score"] is None
    assert item["confidence"] is None
    assert item["needs_review"] is False
    assert item["negative_factors"] == []
    assert item["positive_factors"] == []
    assert item["clustering_reason"] == "clustering_failed"
    assert item["clustering_details"] == {"message": "Normalized company name is empty."}
    assert item["error_message"] == "Normalized company name is empty."
    assert error == {
        "news_id": str(news_item.id),
        "stage": "clustering",
        "message": "Normalized company name is empty.",
    }


def test_analysis_read_model_contains_clusters_with_news_ids_and_counts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    analysis_run = make_analysis_run(status="completed")
    first_news_item = make_news_item(analysis_run)
    second_news_item = make_news_item(analysis_run, cluster_id=first_news_item.cluster_id)
    cluster = make_cluster(
        analysis_run,
        first_news_item.cluster_id,
        news_count=99,
        scored_news_count=2,
        avg_sentiment_score=Decimal("10.25"),
        cluster_sentiment_label="neutral",
        neutral_count=2,
    )
    install_read_model_fakes(
        monkeypatch,
        analysis_run,
        [second_news_item, first_news_item],
        [],
        [cluster],
    )

    response = analysis_read_model.build_analysis_result_read_model(
        session=object(),
        analysis_run_id=analysis_run.id,
    )

    response_cluster = response["clusters"][0]

    assert response_cluster["cluster_id"] == first_news_item.cluster_id
    assert response_cluster["news_ids"] == sorted(
        [str(first_news_item.id), str(second_news_item.id)]
    )
    assert response_cluster["news_count"] == len(response_cluster["news_ids"])
    assert response_cluster["scored_news_count"] == 2
    assert response_cluster["failed_news_count"] == 0
    assert response_cluster["avg_sentiment_score"] == 10.25
    assert response_cluster["cluster_sentiment_label"] == "neutral"
    assert response_cluster["negative_count"] == 0
    assert response_cluster["neutral_count"] == 2
    assert response_cluster["positive_count"] == 0


def test_analysis_read_model_redacts_secrets_from_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    secret_message = (
        "OPENROUTER_API_KEY=sk-real-secret password=qwerty " "postgresql://user:pass@localhost/db"
    )
    analysis_run = make_analysis_run(status="failed", error_message=secret_message)
    news_item = make_news_item(analysis_run, clustering_reason="exact_cluster_key_match")
    result = make_analysis_result(
        analysis_run,
        news_item,
        status="failed",
        error_message=secret_message,
        attempt_count=3,
    )
    install_read_model_fakes(monkeypatch, analysis_run, [news_item], [result], [])

    response = analysis_read_model.build_analysis_result_read_model(
        session=object(),
        analysis_run_id=analysis_run.id,
    )
    serialized_response = str(response)

    assert response["items"][0]["error_message"] == "Processing error details were redacted."
    assert response["errors"][0]["message"] == "Processing error details were redacted."
    assert response["errors"][1]["message"] == "Processing error details were redacted."
    assert "sk-real-secret" not in serialized_response
    assert "password=qwerty" not in serialized_response
    assert "postgresql://user:pass" not in serialized_response
    assert "OPENROUTER_API_KEY" not in serialized_response


def make_analysis_run(**overrides):
    values = {
        "id": uuid4(),
        "status": "completed",
        "error_message": None,
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def make_news_item(analysis_run, **overrides):
    cluster_id = overrides.pop("cluster_id", "sha256:cluster")
    values = {
        "id": uuid4(),
        "analysis_run_id": analysis_run.id,
        "cluster_id": cluster_id,
        "clustering_reason": "new_cluster_created",
        "clustering_details": {"matched_cluster_id": cluster_id},
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def make_analysis_result(analysis_run, news_item, **overrides):
    values = {
        "analysis_run_id": analysis_run.id,
        "news_item_id": news_item.id,
        "cluster_id": news_item.cluster_id,
        "status": "completed",
        "sentiment_label": "neutral",
        "sentiment_score": 0,
        "confidence": Decimal("0.9"),
        "needs_review": False,
        "explanation": "Краткое объяснение.",
        "negative_factors": [],
        "positive_factors": [],
        "error_message": None,
        "attempt_count": 1,
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def make_cluster(analysis_run, cluster_id: str, **overrides):
    values = {
        "analysis_run_id": analysis_run.id,
        "cluster_id": cluster_id,
        "normalized_company_name": "сбербанк",
        "normalized_location": "москва",
        "normalized_industry": "банки",
        "news_count": 1,
        "scored_news_count": 0,
        "failed_news_count": 0,
        "avg_sentiment_score": None,
        "cluster_sentiment_label": None,
        "negative_count": 0,
        "neutral_count": 0,
        "positive_count": 0,
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def install_read_model_fakes(
    monkeypatch: pytest.MonkeyPatch,
    analysis_run,
    news_items: list,
    analysis_results: list,
    clusters: list,
) -> None:
    monkeypatch.setattr(
        analysis_read_model,
        "require_analysis_run",
        lambda *_args: analysis_run,
    )
    monkeypatch.setattr(
        analysis_read_model,
        "list_news_items_for_analysis_run",
        lambda *_args: news_items,
    )
    monkeypatch.setattr(
        analysis_read_model,
        "list_analysis_results_for_analysis_run",
        lambda *_args: analysis_results,
    )
    monkeypatch.setattr(
        analysis_read_model,
        "list_clusters_for_analysis_run",
        lambda *_args: clusters,
    )
