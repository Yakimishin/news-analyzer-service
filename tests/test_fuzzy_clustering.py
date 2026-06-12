import inspect

from news_scor.domain import clustering
from news_scor.domain.clustering import (
    ExistingCluster,
    FuzzyClusterCandidate,
    find_best_fuzzy_cluster_candidate,
    find_existing_cluster_match,
    find_fuzzy_cluster_match,
)


def make_cluster(
    *,
    analysis_run_id: str = "analysis-1",
    cluster_id: str = "sha256:cluster-1",
    cluster_key: str = "сбербанк|москва|банки",
    normalized_company_name: str = "сбербанк",
    normalized_location: str = "москва",
    normalized_industry: str = "банки",
) -> ExistingCluster:
    return ExistingCluster(
        analysis_run_id=analysis_run_id,
        cluster_id=cluster_id,
        cluster_key=cluster_key,
        normalized_company_name=normalized_company_name,
        normalized_location=normalized_location,
        normalized_industry=normalized_industry,
    )


def test_find_fuzzy_cluster_match_accepts_threshold_equal_90(monkeypatch) -> None:
    scores = iter([99.0, 90.0, 95.0])
    monkeypatch.setattr(clustering.fuzz, "WRatio", lambda _left, _right: next(scores))

    match = find_fuzzy_cluster_match(
        analysis_run_id="analysis-1",
        normalized_company_name="сбербанк",
        normalized_location="москва",
        normalized_industry="банковский сектор",
        existing_clusters=[make_cluster()],
    )

    assert match is not None
    assert match.cluster_id == "sha256:cluster-1"
    assert match.reason == "fuzzy_match"
    assert match.matched_cluster_id == "sha256:cluster-1"
    assert match.company_score == 99.0
    assert match.location_score == 90.0
    assert match.industry_score == 95.0
    assert match.fuzzy_confidence == 90.0
    assert match.threshold == 90.0


def test_find_fuzzy_cluster_match_rejects_confidence_below_90(monkeypatch) -> None:
    scores = iter([100.0, 89.9, 100.0])
    monkeypatch.setattr(clustering.fuzz, "WRatio", lambda _left, _right: next(scores))

    match = find_fuzzy_cluster_match(
        analysis_run_id="analysis-1",
        normalized_company_name="сбербанк",
        normalized_location="москва",
        normalized_industry="банковский сектор",
        existing_clusters=[make_cluster()],
    )

    assert match is None


def test_find_best_fuzzy_cluster_candidate_chooses_highest_confidence(monkeypatch) -> None:
    candidates = {
        "sha256:cluster-1": FuzzyClusterCandidate(
            cluster_id="sha256:cluster-1",
            cluster_key="сбербанк|москва|банки",
            company_score=95.0,
            location_score=91.0,
            industry_score=94.0,
            fuzzy_confidence=91.0,
        ),
        "sha256:cluster-2": FuzzyClusterCandidate(
            cluster_id="sha256:cluster-2",
            cluster_key="сбербанк|москва|финансы",
            company_score=94.0,
            location_score=94.0,
            industry_score=94.0,
            fuzzy_confidence=94.0,
        ),
    }
    monkeypatch.setattr(
        clustering,
        "_score_fuzzy_cluster_candidate",
        lambda **kwargs: candidates[kwargs["cluster"].cluster_id],
    )

    best_candidate = find_best_fuzzy_cluster_candidate(
        analysis_run_id="analysis-1",
        normalized_company_name="сбер",
        normalized_location="москва",
        normalized_industry="банк",
        existing_clusters=[
            make_cluster(cluster_id="sha256:cluster-1"),
            make_cluster(cluster_id="sha256:cluster-2"),
        ],
    )

    assert best_candidate is not None
    assert best_candidate.cluster_id == "sha256:cluster-2"


def test_find_best_fuzzy_cluster_candidate_tie_breaks_by_min_cluster_id(monkeypatch) -> None:
    candidates = {
        "sha256:b": FuzzyClusterCandidate(
            cluster_id="sha256:b",
            cluster_key="сбербанк|москва|банки",
            company_score=95.0,
            location_score=95.0,
            industry_score=95.0,
            fuzzy_confidence=95.0,
        ),
        "sha256:a": FuzzyClusterCandidate(
            cluster_id="sha256:a",
            cluster_key="сбербанк|москва|финансы",
            company_score=95.0,
            location_score=95.0,
            industry_score=95.0,
            fuzzy_confidence=95.0,
        ),
    }
    monkeypatch.setattr(
        clustering,
        "_score_fuzzy_cluster_candidate",
        lambda **kwargs: candidates[kwargs["cluster"].cluster_id],
    )

    best_candidate = find_best_fuzzy_cluster_candidate(
        analysis_run_id="analysis-1",
        normalized_company_name="сбер",
        normalized_location="москва",
        normalized_industry="банк",
        existing_clusters=[
            make_cluster(cluster_id="sha256:b"),
            make_cluster(cluster_id="sha256:a"),
        ],
    )

    assert best_candidate is not None
    assert best_candidate.cluster_id == "sha256:a"


def test_find_fuzzy_cluster_match_uses_only_current_analysis_run(monkeypatch) -> None:
    scores = iter([100.0, 100.0, 100.0])
    monkeypatch.setattr(clustering.fuzz, "WRatio", lambda _left, _right: next(scores))

    match = find_fuzzy_cluster_match(
        analysis_run_id="analysis-1",
        normalized_company_name="сбербанк",
        normalized_location="москва",
        normalized_industry="банки",
        existing_clusters=[
            make_cluster(
                analysis_run_id="analysis-2",
                cluster_id="sha256:other-run",
            )
        ],
    )

    assert match is None


def test_find_existing_cluster_match_does_not_call_fuzzy_when_exact_match_found(
    monkeypatch,
) -> None:
    def fail_on_fuzzy_call(_left: str, _right: str) -> float:
        raise AssertionError("Fuzzy matching must not run after exact match.")

    monkeypatch.setattr(clustering.fuzz, "WRatio", fail_on_fuzzy_call)

    match = find_existing_cluster_match(
        analysis_run_id="analysis-1",
        candidate_cluster_key="сбербанк|москва|банки",
        normalized_company_name="сбербанк",
        normalized_location="москва",
        normalized_industry="банки",
        existing_clusters=[make_cluster()],
    )

    assert match is not None
    assert match.reason == "exact_cluster_key_match"


def test_fuzzy_clustering_does_not_import_llm_or_network_clients() -> None:
    source = inspect.getsource(clustering)

    assert "openai" not in source
    assert "requests" not in source
    assert "httpx" not in source
    assert "socket" not in source
