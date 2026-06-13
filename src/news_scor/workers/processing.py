from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal
from typing import cast

from sqlalchemy.orm import Session

from news_scor.db.models import Cluster, NewsItem
from news_scor.db.repositories import (
    AnalysisResultSave,
    ClusterSave,
    count_news_items_in_cluster,
    list_clusters_for_analysis_run,
    save_analysis_result,
    save_cluster,
    update_news_item_clustering_fields,
)
from news_scor.domain.clustering import (
    CompanyAliasMap,
    ExistingCluster,
    NewsClusteringResult,
    NewsClusterInput,
    cluster_news_batch,
)
from news_scor.services.llm_ranking import (
    NewsRankingInput,
    RankingClient,
    SingleNewsRankingResult,
    rank_single_news,
)


def process_single_news_item(
    *,
    session: Session,
    news_item: NewsItem,
    company_alias_map: CompanyAliasMap,
    ranking_client: RankingClient,
    sleep: Callable[[float], None],
) -> SingleNewsRankingResult:
    clustering_result = cluster_single_news_item(
        session=session,
        news_item=news_item,
        company_alias_map=company_alias_map,
    )
    update_news_item_from_clustering_result(
        session=session,
        news_item=news_item,
        clustering_result=clustering_result,
    )

    if clustering_result.status == "completed":
        persist_news_cluster_assignment(
            session=session,
            news_item=news_item,
            clustering_result=clustering_result,
        )

    ranking_result = rank_single_news(
        news=_build_ranking_input(news_item),
        clustering_result=clustering_result,
        ranking_client=ranking_client,
        sleep=sleep,
    )
    save_analysis_result(
        session,
        _build_analysis_result_save(news_item=news_item, ranking_result=ranking_result),
    )

    return ranking_result


def cluster_single_news_item(
    *,
    session: Session,
    news_item: NewsItem,
    company_alias_map: CompanyAliasMap,
) -> NewsClusteringResult:
    result = cluster_news_batch(
        analysis_run_id=str(news_item.analysis_run_id),
        news_items=(_build_cluster_input(news_item),),
        company_alias_map=company_alias_map,
        existing_clusters=_build_existing_clusters(
            list_clusters_for_analysis_run(session, news_item.analysis_run_id)
        ),
    )
    return result.results[0]


def update_news_item_from_clustering_result(
    *,
    session: Session,
    news_item: NewsItem,
    clustering_result: NewsClusteringResult,
) -> NewsItem:
    return update_news_item_clustering_fields(
        session,
        news_item_id=news_item.id,
        normalized_company_name=clustering_result.normalized_company_name,
        normalized_location=clustering_result.normalized_location,
        normalized_industry=clustering_result.normalized_industry,
        cluster_key=clustering_result.cluster_key,
        cluster_id=clustering_result.cluster_id,
        clustering_reason=clustering_result.clustering_reason,
        clustering_details=clustering_result.clustering_details,
    )


def persist_news_cluster_assignment(
    *,
    session: Session,
    news_item: NewsItem,
    clustering_result: NewsClusteringResult,
) -> None:
    cluster_id = _require_value(clustering_result.cluster_id, "cluster_id")
    save_cluster(
        session,
        ClusterSave(
            analysis_run_id=news_item.analysis_run_id,
            cluster_id=cluster_id,
            cluster_key=_require_value(clustering_result.cluster_key, "cluster_key"),
            normalized_company_name=_require_value(
                clustering_result.normalized_company_name,
                "normalized_company_name",
            ),
            normalized_location=_require_value(
                clustering_result.normalized_location,
                "normalized_location",
            ),
            normalized_industry=_require_value(
                clustering_result.normalized_industry,
                "normalized_industry",
            ),
            news_count=count_news_items_in_cluster(
                session,
                analysis_run_id=news_item.analysis_run_id,
                cluster_id=cluster_id,
            ),
        ),
    )


def _build_existing_clusters(clusters: list[Cluster]) -> tuple[ExistingCluster, ...]:
    return tuple(
        ExistingCluster(
            analysis_run_id=str(cluster.analysis_run_id),
            cluster_id=cluster.cluster_id,
            cluster_key=cluster.cluster_key,
            normalized_company_name=cluster.normalized_company_name,
            normalized_location=cluster.normalized_location,
            normalized_industry=cluster.normalized_industry,
        )
        for cluster in clusters
    )


def _build_cluster_input(news_item: NewsItem) -> NewsClusterInput:
    return NewsClusterInput(
        news_id=str(news_item.id),
        company_name=news_item.company_name,
        location=news_item.location,
        industry=news_item.industry,
    )


def _build_ranking_input(news_item: NewsItem) -> NewsRankingInput:
    return NewsRankingInput(
        news_id=str(news_item.id),
        company_name=news_item.company_name,
        location=news_item.location,
        industry=news_item.industry,
        title=news_item.title,
        text=news_item.text,
        source_url=news_item.source_url,
        published_at=news_item.published_at,
    )


def _build_analysis_result_save(
    *,
    news_item: NewsItem,
    ranking_result: SingleNewsRankingResult,
) -> AnalysisResultSave:
    return AnalysisResultSave(
        analysis_run_id=news_item.analysis_run_id,
        news_item_id=news_item.id,
        cluster_id=ranking_result.cluster_id,
        status=ranking_result.status,
        sentiment_label=ranking_result.sentiment_label,
        sentiment_score=ranking_result.sentiment_score,
        confidence=_decimal_or_none(ranking_result.confidence),
        needs_review=ranking_result.needs_review,
        explanation=ranking_result.explanation,
        negative_factors=list(ranking_result.negative_factors),
        positive_factors=list(ranking_result.positive_factors),
        error_message=ranking_result.error_message,
        attempt_count=ranking_result.attempt_count,
    )


def _decimal_or_none(value: float | None) -> Decimal | None:
    if value is None:
        return None
    return Decimal(str(value))


def _require_value(value: str | None, field_name: str) -> str:
    if value is None:
        raise ValueError(f"Clustering result field '{field_name}' is required.")
    return cast(str, value)
