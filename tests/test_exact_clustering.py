from news_scor.domain.clustering import (
    ExistingCluster,
    find_exact_cluster_match,
)


def make_cluster(
    *,
    analysis_run_id: str = "analysis-1",
    cluster_id: str = "sha256:cluster-1",
    cluster_key: str = "сбербанк|москва|банки",
) -> ExistingCluster:
    company_name, location, industry = cluster_key.split("|")
    return ExistingCluster(
        analysis_run_id=analysis_run_id,
        cluster_id=cluster_id,
        cluster_key=cluster_key,
        normalized_company_name=company_name,
        normalized_location=location,
        normalized_industry=industry,
    )


def test_find_exact_cluster_match_returns_existing_cluster() -> None:
    match = find_exact_cluster_match(
        analysis_run_id="analysis-1",
        candidate_cluster_key="сбербанк|москва|банки",
        existing_clusters=[make_cluster()],
    )

    assert match is not None
    assert match.cluster_id == "sha256:cluster-1"
    assert match.cluster_key == "сбербанк|москва|банки"
    assert match.reason == "exact_cluster_key_match"


def test_find_exact_cluster_match_requires_full_cluster_key_equality() -> None:
    match = find_exact_cluster_match(
        analysis_run_id="analysis-1",
        candidate_cluster_key="сбербанк|казань|банки",
        existing_clusters=[make_cluster()],
    )

    assert match is None


def test_find_exact_cluster_match_does_not_mix_analysis_runs() -> None:
    same_key_from_other_run = make_cluster(
        analysis_run_id="analysis-2",
        cluster_id="sha256:cluster-from-other-run",
    )

    match = find_exact_cluster_match(
        analysis_run_id="analysis-1",
        candidate_cluster_key="сбербанк|москва|банки",
        existing_clusters=[same_key_from_other_run],
    )

    assert match is None


def test_find_exact_cluster_match_uses_exact_match_before_fuzzy_matching() -> None:
    exact_match_cluster = make_cluster(
        cluster_id="sha256:exact",
        cluster_key="сбербанк|москва|банки",
    )
    fuzzy_like_cluster = make_cluster(
        cluster_id="sha256:fuzzy-like",
        cluster_key="сбер|москва|банки",
    )

    match = find_exact_cluster_match(
        analysis_run_id="analysis-1",
        candidate_cluster_key="сбербанк|москва|банки",
        existing_clusters=[fuzzy_like_cluster, exact_match_cluster],
    )

    assert match is not None
    assert match.cluster_id == "sha256:exact"
