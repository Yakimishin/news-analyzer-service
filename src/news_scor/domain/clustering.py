import hashlib
import json
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType

from rapidfuzz import fuzz


class ClusteringNormalizationError(ValueError):
    """Ошибка нормализации поля, из-за которой новость нельзя кластеризовать."""


class CompanyAliasConfigurationError(RuntimeError):
    """Ошибка конфигурации alias map компаний."""


DEFAULT_COMPANY_ALIASES_PATH = (
    Path(__file__).resolve().parents[1] / "config" / "company_aliases.json"
)
QUOTE_TRANSLATION = str.maketrans({char: " " for char in "\"'`«»„“”‘’"})
PUNCTUATION_TRANSLATION = str.maketrans({char: " " for char in ".,;:!?()[]{}<>/\\|+=*~#№^&_"})
LEGAL_FORM_TOKENS = frozenset({"ооо", "ао", "пао", "зао", "оао"})
WHITESPACE_RE = re.compile(r"\s+")
FUZZY_MATCH_THRESHOLD = 90.0


@dataclass(frozen=True)
class CompanyAliasMap:
    lookup: Mapping[str, str]

    def canonicalize(self, normalized_company_name: str) -> str:
        return self.lookup.get(normalized_company_name, normalized_company_name)


@dataclass(frozen=True)
class ClusterIdentity:
    cluster_key: str
    cluster_id: str


@dataclass(frozen=True)
class ExistingCluster:
    analysis_run_id: str
    cluster_id: str
    cluster_key: str
    normalized_company_name: str
    normalized_location: str
    normalized_industry: str


@dataclass(frozen=True)
class ExactClusterMatch:
    cluster_id: str
    cluster_key: str
    reason: str = "exact_cluster_key_match"


@dataclass(frozen=True)
class FuzzyClusterMatch:
    cluster_id: str
    cluster_key: str
    matched_cluster_id: str
    company_score: float
    location_score: float
    industry_score: float
    fuzzy_confidence: float
    threshold: float = FUZZY_MATCH_THRESHOLD
    reason: str = "fuzzy_match"


@dataclass(frozen=True)
class FuzzyClusterCandidate:
    cluster_id: str
    cluster_key: str
    company_score: float
    location_score: float
    industry_score: float
    fuzzy_confidence: float


def build_cluster_identity(
    *,
    normalized_company_name: str,
    normalized_location: str,
    normalized_industry: str,
    company_alias_map: CompanyAliasMap,
) -> ClusterIdentity:
    cluster_key = build_cluster_key(
        normalized_company_name=normalized_company_name,
        normalized_location=normalized_location,
        normalized_industry=normalized_industry,
        company_alias_map=company_alias_map,
    )
    return ClusterIdentity(
        cluster_key=cluster_key,
        cluster_id=build_cluster_id(cluster_key),
    )


def build_cluster_key(
    *,
    normalized_company_name: str,
    normalized_location: str,
    normalized_industry: str,
    company_alias_map: CompanyAliasMap,
) -> str:
    canonical_company_name = company_alias_map.canonicalize(normalized_company_name)
    return f"{canonical_company_name}|{normalized_location}|{normalized_industry}"


def build_cluster_id(cluster_key: str) -> str:
    digest = hashlib.sha256(cluster_key.encode("utf-8")).hexdigest()
    return f"sha256:{digest}"


def find_exact_cluster_match(
    *,
    analysis_run_id: str,
    candidate_cluster_key: str,
    existing_clusters: Iterable[ExistingCluster],
) -> ExactClusterMatch | None:
    for cluster in existing_clusters:
        if cluster.analysis_run_id != analysis_run_id:
            continue
        if cluster.cluster_key == candidate_cluster_key:
            return ExactClusterMatch(
                cluster_id=cluster.cluster_id,
                cluster_key=cluster.cluster_key,
            )

    return None


def find_existing_cluster_match(
    *,
    analysis_run_id: str,
    candidate_cluster_key: str,
    normalized_company_name: str,
    normalized_location: str,
    normalized_industry: str,
    existing_clusters: Iterable[ExistingCluster],
    fuzzy_threshold: float = FUZZY_MATCH_THRESHOLD,
) -> ExactClusterMatch | FuzzyClusterMatch | None:
    clusters = list(existing_clusters)
    exact_match = find_exact_cluster_match(
        analysis_run_id=analysis_run_id,
        candidate_cluster_key=candidate_cluster_key,
        existing_clusters=clusters,
    )
    if exact_match is not None:
        return exact_match

    return find_fuzzy_cluster_match(
        analysis_run_id=analysis_run_id,
        normalized_company_name=normalized_company_name,
        normalized_location=normalized_location,
        normalized_industry=normalized_industry,
        existing_clusters=clusters,
        threshold=fuzzy_threshold,
    )


def find_fuzzy_cluster_match(
    *,
    analysis_run_id: str,
    normalized_company_name: str,
    normalized_location: str,
    normalized_industry: str,
    existing_clusters: Iterable[ExistingCluster],
    threshold: float = FUZZY_MATCH_THRESHOLD,
) -> FuzzyClusterMatch | None:
    best_candidate = find_best_fuzzy_cluster_candidate(
        analysis_run_id=analysis_run_id,
        normalized_company_name=normalized_company_name,
        normalized_location=normalized_location,
        normalized_industry=normalized_industry,
        existing_clusters=existing_clusters,
    )
    if best_candidate is None or best_candidate.fuzzy_confidence < threshold:
        return None

    return FuzzyClusterMatch(
        cluster_id=best_candidate.cluster_id,
        cluster_key=best_candidate.cluster_key,
        matched_cluster_id=best_candidate.cluster_id,
        company_score=best_candidate.company_score,
        location_score=best_candidate.location_score,
        industry_score=best_candidate.industry_score,
        fuzzy_confidence=best_candidate.fuzzy_confidence,
        threshold=threshold,
    )


def find_best_fuzzy_cluster_candidate(
    *,
    analysis_run_id: str,
    normalized_company_name: str,
    normalized_location: str,
    normalized_industry: str,
    existing_clusters: Iterable[ExistingCluster],
) -> FuzzyClusterCandidate | None:
    best_candidate: FuzzyClusterCandidate | None = None

    for cluster in existing_clusters:
        if cluster.analysis_run_id != analysis_run_id:
            continue

        candidate = _score_fuzzy_cluster_candidate(
            normalized_company_name=normalized_company_name,
            normalized_location=normalized_location,
            normalized_industry=normalized_industry,
            cluster=cluster,
        )
        if _is_better_fuzzy_candidate(candidate, best_candidate):
            best_candidate = candidate

    return best_candidate


def load_company_alias_map(
    path: str | Path = DEFAULT_COMPANY_ALIASES_PATH,
) -> CompanyAliasMap:
    alias_path = Path(path)
    raw_mapping = _read_alias_mapping(alias_path)
    lookup: dict[str, str] = {}

    for raw_canonical_name, raw_aliases in raw_mapping.items():
        canonical_name = _normalize_config_company_name(
            raw_canonical_name,
            item_description="canonical company name",
        )
        aliases = _validate_alias_list(raw_aliases, canonical_name=raw_canonical_name)

        _register_company_alias(
            lookup,
            alias=canonical_name,
            canonical_name=canonical_name,
        )
        for raw_alias in aliases:
            normalized_alias = _normalize_config_company_name(
                raw_alias,
                item_description=f"alias for '{raw_canonical_name}'",
            )
            _register_company_alias(
                lookup,
                alias=normalized_alias,
                canonical_name=canonical_name,
            )

    return CompanyAliasMap(lookup=MappingProxyType(lookup))


def normalize_company_name(value: str) -> str:
    normalized_value = _normalize_text(value)
    normalized_value = _remove_company_legal_forms(normalized_value)
    return _ensure_not_empty(normalized_value, field_name="company_name")


def normalize_location(value: str) -> str:
    normalized_value = _normalize_text(value)
    return _ensure_not_empty(normalized_value, field_name="location")


def normalize_industry(value: str) -> str:
    normalized_value = _normalize_text(value)
    return _ensure_not_empty(normalized_value, field_name="industry")


def _normalize_text(value: str) -> str:
    normalized_value = value.strip().lower()
    normalized_value = normalized_value.replace("ё", "е")
    normalized_value = normalized_value.translate(QUOTE_TRANSLATION)
    normalized_value = normalized_value.translate(PUNCTUATION_TRANSLATION)
    normalized_value = normalized_value.replace("-", " ")
    normalized_value = WHITESPACE_RE.sub(" ", normalized_value)
    return normalized_value.strip()


def _remove_company_legal_forms(value: str) -> str:
    tokens = [token for token in value.split(" ") if token not in LEGAL_FORM_TOKENS]
    return " ".join(tokens).strip()


def _ensure_not_empty(value: str, *, field_name: str) -> str:
    if value:
        return value

    raise ClusteringNormalizationError(
        f"Cluster field '{field_name}' is empty after normalization."
    )


def _score_fuzzy_cluster_candidate(
    *,
    normalized_company_name: str,
    normalized_location: str,
    normalized_industry: str,
    cluster: ExistingCluster,
) -> FuzzyClusterCandidate:
    company_score = float(fuzz.WRatio(normalized_company_name, cluster.normalized_company_name))
    location_score = float(fuzz.WRatio(normalized_location, cluster.normalized_location))
    industry_score = float(fuzz.WRatio(normalized_industry, cluster.normalized_industry))
    fuzzy_confidence = min(company_score, location_score, industry_score)

    return FuzzyClusterCandidate(
        cluster_id=cluster.cluster_id,
        cluster_key=cluster.cluster_key,
        company_score=company_score,
        location_score=location_score,
        industry_score=industry_score,
        fuzzy_confidence=fuzzy_confidence,
    )


def _is_better_fuzzy_candidate(
    candidate: FuzzyClusterCandidate,
    current_best: FuzzyClusterCandidate | None,
) -> bool:
    if current_best is None:
        return True
    if candidate.fuzzy_confidence > current_best.fuzzy_confidence:
        return True
    if candidate.fuzzy_confidence < current_best.fuzzy_confidence:
        return False
    return candidate.cluster_id < current_best.cluster_id


def _read_alias_mapping(path: Path) -> Mapping[str, object]:
    try:
        raw_content = path.read_text(encoding="utf-8")
    except FileNotFoundError as error:
        raise CompanyAliasConfigurationError(
            f"Company alias map file was not found: {path}."
        ) from error

    try:
        raw_mapping = json.loads(raw_content)
    except json.JSONDecodeError as error:
        raise CompanyAliasConfigurationError(
            f"Company alias map file contains invalid JSON: {path}."
        ) from error

    if not isinstance(raw_mapping, dict):
        raise CompanyAliasConfigurationError(
            "Company alias map top-level value must be a JSON object."
        )

    return raw_mapping


def _validate_alias_list(raw_aliases: object, *, canonical_name: str) -> list[str]:
    if not isinstance(raw_aliases, list) or not raw_aliases:
        raise CompanyAliasConfigurationError(
            f"Company alias list for '{canonical_name}' must be a non-empty array."
        )

    aliases: list[str] = []
    for raw_alias in raw_aliases:
        if not isinstance(raw_alias, str) or not raw_alias.strip():
            raise CompanyAliasConfigurationError(
                f"Company alias for '{canonical_name}' must be a non-empty string."
            )
        aliases.append(raw_alias)

    return aliases


def _normalize_config_company_name(value: object, *, item_description: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise CompanyAliasConfigurationError(
            f"Company alias map {item_description} must be a non-empty string."
        )

    try:
        return normalize_company_name(value)
    except ClusteringNormalizationError as error:
        raise CompanyAliasConfigurationError(
            f"Company alias map {item_description} is empty after normalization."
        ) from error


def _register_company_alias(
    lookup: dict[str, str],
    *,
    alias: str,
    canonical_name: str,
) -> None:
    existing_canonical_name = lookup.get(alias)
    if existing_canonical_name is None or existing_canonical_name == canonical_name:
        lookup[alias] = canonical_name
        return

    raise CompanyAliasConfigurationError(
        "Company alias map contains conflicting aliases: "
        f"'{alias}' points to both '{existing_canonical_name}' and '{canonical_name}'."
    )
