import re
from pathlib import Path

PROMPT_PATH = Path("prompts/postgres_transaction_agent.md")


def read_prompt() -> str:
    return PROMPT_PATH.read_text(encoding="utf-8")


def test_postgres_transaction_agent_prompt_exists_and_is_readable() -> None:
    assert PROMPT_PATH.exists()
    assert read_prompt().strip()


def test_postgres_transaction_agent_prompt_describes_diagnostics_scope() -> None:
    prompt = read_prompt()

    for required_text in (
        "ошибки транзакций PostgreSQL",
        "SQL-запрос",
        "контекст транзакции",
        "deadlock",
        "constraint violation",
        "serialization failure",
        "connection issues",
    ):
        assert required_text in prompt


def test_postgres_transaction_agent_prompt_requires_safe_fix_plan() -> None:
    prompt = read_prompt()

    assert "предпочитай `ROLLBACK`" in prompt
    assert "backup" in prompt
    assert "rollback plan" in prompt
    assert "риск каждого варианта" in prompt
    assert "шаги проверки после исправления" in prompt


def test_postgres_transaction_agent_prompt_blocks_destructive_sql_without_human_approval() -> None:
    prompt = read_prompt()

    assert "Нельзя без подтверждения человека" in prompt
    for operation in (
        "`DROP`",
        "`TRUNCATE`",
        "массовый `DELETE`",
        "массовый `UPDATE`",
        "отключение constraint-ов",
        "отключение foreign keys",
    ):
        assert operation in prompt


def test_postgres_transaction_agent_prompt_does_not_contain_private_markers() -> None:
    prompt = read_prompt()
    marker_a = "pass" + "word="
    marker_b = "tok" + "en="
    marker_c = "sk" + "-"

    assert re.search(rf"{marker_c}[A-Za-z0-9_-]{{20,}}", prompt) is None
    assert marker_a not in prompt.lower()
    assert marker_b not in prompt.lower()


def test_postgres_transaction_agent_prompt_is_not_imported_by_runtime_code() -> None:
    runtime_sources = "\n".join(
        path.read_text(encoding="utf-8") for path in Path("src").rglob("*.py")
    )

    assert "postgres_transaction_agent.md" not in runtime_sources
