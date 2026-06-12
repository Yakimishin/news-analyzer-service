import pytest

from news_scor.domain.clustering import (
    ClusteringNormalizationError,
    normalize_company_name,
    normalize_industry,
    normalize_location,
)


@pytest.mark.parametrize(
    ("raw_value", "expected_value"),
    [
        ('ПАО "Сбербанк"', "сбербанк"),
        ("ООО Ромашка", "ромашка"),
        ("Газпром-Нефть", "газпром нефть"),
        ("АО   Компания", "компания"),
        ("ЗАО «Ёлка_Тест»", "елка тест"),
        ("ОАО 'Север--Юг'", "север юг"),
    ],
)
def test_normalize_company_name(raw_value: str, expected_value: str) -> None:
    assert normalize_company_name(raw_value) == expected_value


@pytest.mark.parametrize(
    ("raw_value", "expected_value"),
    [
        (" Москва ", "москва"),
        ("г. Москва", "г москва"),
        ("Санкт-Петербург", "санкт петербург"),
        ("Нижний\tНовгород\nЦентр", "нижний новгород центр"),
    ],
)
def test_normalize_location(raw_value: str, expected_value: str) -> None:
    assert normalize_location(raw_value) == expected_value


@pytest.mark.parametrize(
    ("raw_value", "expected_value"),
    [
        ("Банки", "банки"),
        ("Нефть и газ", "нефть и газ"),
        ("IT-сектор", "it сектор"),
        ("Ритейл, FMCG!", "ритейл fmcg"),
    ],
)
def test_normalize_industry(raw_value: str, expected_value: str) -> None:
    assert normalize_industry(raw_value) == expected_value


@pytest.mark.parametrize(
    ("raw_value", "expected_value"),
    [
        ("ПАОРАДАР", "паорадар"),
        ("РАО Энергия", "рао энергия"),
        ("КомпанияАО", "компанияао"),
    ],
)
def test_normalize_company_name_keeps_legal_form_substrings(
    raw_value: str, expected_value: str
) -> None:
    assert normalize_company_name(raw_value) == expected_value


@pytest.mark.parametrize(
    ("normalizer", "raw_value"),
    [
        (normalize_company_name, "ООО"),
        (normalize_company_name, " ПАО, АО "),
        (normalize_location, " ... "),
        (normalize_industry, '""'),
    ],
)
def test_normalization_rejects_empty_result(normalizer, raw_value: str) -> None:
    with pytest.raises(ClusteringNormalizationError):
        normalizer(raw_value)
