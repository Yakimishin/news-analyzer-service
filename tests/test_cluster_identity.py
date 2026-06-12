from news_scor.domain.clustering import (
    CompanyAliasMap,
    build_cluster_id,
    build_cluster_identity,
    build_cluster_key,
)


def test_build_cluster_key_uses_canonical_company_name_from_alias_map() -> None:
    alias_map = CompanyAliasMap(lookup={"сбер": "сбербанк"})

    cluster_key = build_cluster_key(
        normalized_company_name="сбер",
        normalized_location="москва",
        normalized_industry="банки",
        company_alias_map=alias_map,
    )

    assert cluster_key == "сбербанк|москва|банки"


def test_build_cluster_key_keeps_normalized_location_and_industry() -> None:
    alias_map = CompanyAliasMap(lookup={})

    cluster_key = build_cluster_key(
        normalized_company_name="газпром нефть",
        normalized_location="санкт петербург",
        normalized_industry="нефть и газ",
        company_alias_map=alias_map,
    )

    assert cluster_key == "газпром нефть|санкт петербург|нефть и газ"


def test_build_cluster_id_is_stable_sha256_digest() -> None:
    cluster_key = "сбербанк|москва|банки"

    assert (
        build_cluster_id(cluster_key)
        == "sha256:998314ad06b997048cd6cb5898e7091a88af200e26a40e66bf7337f05cc2ccdb"
    )
    assert build_cluster_id(cluster_key) == build_cluster_id(cluster_key)


def test_different_cluster_keys_are_not_merged_without_fuzzy_matching() -> None:
    first_cluster_id = build_cluster_id("сбербанк|москва|банки")
    second_cluster_id = build_cluster_id("сбербанк|казань|банки")

    assert first_cluster_id != second_cluster_id


def test_build_cluster_identity_returns_key_and_id_together() -> None:
    alias_map = CompanyAliasMap(lookup={"сбер": "сбербанк"})

    identity = build_cluster_identity(
        normalized_company_name="сбер",
        normalized_location="москва",
        normalized_industry="банки",
        company_alias_map=alias_map,
    )

    assert identity.cluster_key == "сбербанк|москва|банки"
    assert identity.cluster_id == build_cluster_id(identity.cluster_key)
