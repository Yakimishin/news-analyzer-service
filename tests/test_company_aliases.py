import json
from pathlib import Path

import pytest

from news_scor.domain.clustering import (
    CompanyAliasConfigurationError,
    load_company_alias_map,
)


def write_aliases(path: Path, aliases: object) -> None:
    path.write_text(json.dumps(aliases, ensure_ascii=False), encoding="utf-8")


def test_load_company_alias_map_normalizes_lookup(tmp_path: Path) -> None:
    aliases_path = tmp_path / "company_aliases.json"
    write_aliases(
        aliases_path,
        {
            "ПАО Сбербанк": ["Сбер", "СБЕРБАНК", "ПАО «Сбербанк»"],
            "Газпром-Нефть": ["ПАО Газпром Нефть"],
        },
    )

    alias_map = load_company_alias_map(aliases_path)

    assert alias_map.canonicalize("сбер") == "сбербанк"
    assert alias_map.canonicalize("сбербанк") == "сбербанк"
    assert alias_map.canonicalize("газпром нефть") == "газпром нефть"
    assert alias_map.canonicalize("ромашка") == "ромашка"


def test_load_company_alias_map_requires_existing_file(tmp_path: Path) -> None:
    with pytest.raises(CompanyAliasConfigurationError):
        load_company_alias_map(tmp_path / "missing.json")


def test_load_company_alias_map_requires_valid_json(tmp_path: Path) -> None:
    aliases_path = tmp_path / "company_aliases.json"
    aliases_path.write_text("{", encoding="utf-8")

    with pytest.raises(CompanyAliasConfigurationError):
        load_company_alias_map(aliases_path)


@pytest.mark.parametrize(
    "aliases",
    [
        [],
        {"": ["alias"]},
        {"!!!": ["alias"]},
        {"company": []},
        {"company": [123]},
        {"company": [""]},
    ],
)
def test_load_company_alias_map_rejects_invalid_structure(
    tmp_path: Path,
    aliases: object,
) -> None:
    aliases_path = tmp_path / "company_aliases.json"
    write_aliases(aliases_path, aliases)

    with pytest.raises(CompanyAliasConfigurationError):
        load_company_alias_map(aliases_path)


def test_load_company_alias_map_rejects_alias_conflict(tmp_path: Path) -> None:
    aliases_path = tmp_path / "company_aliases.json"
    write_aliases(
        aliases_path,
        {
            "Первая Компания": ["Общий Алиас"],
            "Вторая Компания": ["общий-алиас"],
        },
    )

    with pytest.raises(CompanyAliasConfigurationError):
        load_company_alias_map(aliases_path)
