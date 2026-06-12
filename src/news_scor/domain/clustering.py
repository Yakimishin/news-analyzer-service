import re


class ClusteringNormalizationError(ValueError):
    """Ошибка нормализации поля, из-за которой новость нельзя кластеризовать."""


QUOTE_TRANSLATION = str.maketrans({char: " " for char in "\"'`«»„“”‘’"})
PUNCTUATION_TRANSLATION = str.maketrans({char: " " for char in ".,;:!?()[]{}<>/\\|+=*~#№^&_"})
LEGAL_FORM_TOKENS = frozenset({"ооо", "ао", "пао", "зао", "оао"})
WHITESPACE_RE = re.compile(r"\s+")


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
