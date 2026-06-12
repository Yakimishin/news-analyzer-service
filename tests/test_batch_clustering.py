from news_scor.domain import clustering
from news_scor.domain.clustering import (
    CompanyAliasMap,
    NewsClusterInput,
    cluster_news_batch,
)


def make_news(
    news_id: str,
    *,
    company_name: str = "ПАО Сбербанк",
    location: str = "Москва",
    industry: str = "Банки",
) -> NewsClusterInput:
    return NewsClusterInput(
        news_id=news_id,
        company_name=company_name,
        location=location,
        industry=industry,
    )


def test_cluster_news_batch_creates_new_cluster() -> None:
    result = cluster_news_batch(
        analysis_run_id="analysis-1",
        news_items=[make_news("news-1")],
        company_alias_map=CompanyAliasMap(lookup={}),
    )

    news_result = result.results[0]

    assert len(result.clusters) == 1
    assert news_result.status == "completed"
    assert news_result.cluster_id == result.clusters[0].cluster_id
    assert news_result.clustering_reason == "new_cluster_created"
    assert news_result.normalized_company_name == "сбербанк"
    assert news_result.normalized_location == "москва"
    assert news_result.normalized_industry == "банки"
    assert isinstance(news_result.clustering_details, dict)
    assert news_result.clustering_details["candidate_cluster_key"] == news_result.cluster_key
    assert news_result.clustering_details["candidate_cluster_id"] == news_result.cluster_id
    assert news_result.clustering_details["exact_match"] == "not_found"
    assert news_result.clustering_details["best_fuzzy_candidate"] is None
    assert news_result.clustering_details["best_fuzzy_confidence"] is None


def test_cluster_news_batch_attaches_news_by_exact_match() -> None:
    result = cluster_news_batch(
        analysis_run_id="analysis-1",
        news_items=[make_news("news-1"), make_news("news-2")],
        company_alias_map=CompanyAliasMap(lookup={}),
    )

    first_result, second_result = result.results

    assert len(result.clusters) == 1
    assert second_result.status == "completed"
    assert second_result.cluster_id == first_result.cluster_id
    assert second_result.clustering_reason == "exact_cluster_key_match"
    assert second_result.clustering_details["matched_cluster_id"] == first_result.cluster_id
    assert isinstance(second_result.clustering_details, dict)


def test_cluster_news_batch_attaches_news_by_fuzzy_match(monkeypatch) -> None:
    monkeypatch.setattr(clustering.fuzz, "WRatio", lambda _left, _right: 95.0)

    result = cluster_news_batch(
        analysis_run_id="analysis-1",
        news_items=[
            make_news("news-1", company_name="Сбербанк"),
            make_news("news-2", company_name="Сбербан"),
        ],
        company_alias_map=CompanyAliasMap(lookup={}),
    )

    first_result, second_result = result.results

    assert len(result.clusters) == 1
    assert second_result.status == "completed"
    assert second_result.cluster_id == first_result.cluster_id
    assert second_result.clustering_reason == "fuzzy_match"
    assert second_result.clustering_details == {
        "matched_cluster_id": first_result.cluster_id,
        "company_score": 95.0,
        "location_score": 95.0,
        "industry_score": 95.0,
        "fuzzy_confidence": 95.0,
        "threshold": 90.0,
    }


def test_cluster_news_batch_creates_new_cluster_when_fuzzy_match_is_below_threshold(
    monkeypatch,
) -> None:
    monkeypatch.setattr(clustering.fuzz, "WRatio", lambda _left, _right: 80.0)

    result = cluster_news_batch(
        analysis_run_id="analysis-1",
        news_items=[
            make_news("news-1", company_name="Сбербанк"),
            make_news("news-2", company_name="Ромашка"),
        ],
        company_alias_map=CompanyAliasMap(lookup={}),
    )

    first_result, second_result = result.results

    assert len(result.clusters) == 2
    assert second_result.cluster_id != first_result.cluster_id
    assert second_result.clustering_reason == "new_cluster_created"
    assert second_result.clustering_details["best_fuzzy_confidence"] == 80.0
    assert second_result.clustering_details["best_fuzzy_candidate"] == {
        "cluster_id": first_result.cluster_id,
        "cluster_key": first_result.cluster_key,
        "company_score": 80.0,
        "location_score": 80.0,
        "industry_score": 80.0,
        "fuzzy_confidence": 80.0,
    }


def test_cluster_news_batch_returns_failed_result_and_continues_batch() -> None:
    result = cluster_news_batch(
        analysis_run_id="analysis-1",
        news_items=[
            make_news("news-1", company_name="ООО"),
            make_news("news-2", company_name="Ромашка"),
        ],
        company_alias_map=CompanyAliasMap(lookup={}),
    )

    failed_result, successful_result = result.results

    assert len(result.clusters) == 1
    assert failed_result.news_id == "news-1"
    assert failed_result.status == "failed"
    assert failed_result.cluster_id is None
    assert failed_result.cluster_key is None
    assert failed_result.clustering_reason == "clustering_failed"
    assert failed_result.error_message is not None
    assert failed_result.clustering_details["stage"] == "clustering"
    assert isinstance(failed_result.clustering_details, dict)
    assert successful_result.status == "completed"
    assert successful_result.clustering_reason == "new_cluster_created"


def test_cluster_news_batch_uses_alias_map_before_building_cluster_key() -> None:
    result = cluster_news_batch(
        analysis_run_id="analysis-1",
        news_items=[make_news("news-1", company_name="Сбер")],
        company_alias_map=CompanyAliasMap(lookup={"сбер": "сбербанк"}),
    )

    news_result = result.results[0]

    assert news_result.normalized_company_name == "сбербанк"
    assert news_result.cluster_key == "сбербанк|москва|банки"
