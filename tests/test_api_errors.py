import logging

from fastapi import FastAPI
from fastapi.testclient import TestClient

from news_scor.api.dto import AnalysisRunCreateRequest
from news_scor.app import create_app

OPENROUTER_KEY_NAME = "OPENROUTER" + "_API_KEY"
OPENROUTER_TOKEN = "openrouter-token-" + "placeholder"
POSTGRES_DSN = "postgresql://" + "user:pass" + "@db/app"
REDIS_DSN = "redis://" + ":pass" + "@redis:6379/0"


def _add_validation_probe(app: FastAPI) -> None:
    @app.post("/validation-probe")
    def validation_probe(_: AnalysisRunCreateRequest) -> dict[str, str]:
        return {"status": "accepted"}


def test_validation_error_response_is_sanitized(caplog) -> None:
    app = create_app()
    _add_validation_probe(app)
    client = TestClient(app)
    caplog.set_level(logging.INFO, logger="news_scor.api.errors")

    response = client.post(
        "/validation-probe",
        json={
            "news": [],
            f"{OPENROUTER_KEY_NAME}={OPENROUTER_TOKEN}": POSTGRES_DSN,
        },
    )

    body = response.json()
    response_text = response.text

    assert response.status_code == 422
    assert body["error"]["code"] == "validation_error"
    assert body["error"]["message"] == "Request validation failed."
    assert body["error"]["details"]
    assert '"input"' not in response_text
    assert "Traceback" not in response_text
    assert OPENROUTER_KEY_NAME not in response_text
    assert OPENROUTER_TOKEN not in response_text
    assert POSTGRES_DSN not in response_text
    assert "redis://" not in response_text
    assert "API request validation failed" in caplog.text
    assert OPENROUTER_TOKEN not in caplog.text
    assert POSTGRES_DSN not in caplog.text


def test_unhandled_error_response_is_sanitized(caplog) -> None:
    app = create_app()

    @app.get("/internal-error-probe")
    def internal_error_probe() -> None:
        raise RuntimeError(f"{OPENROUTER_KEY_NAME}={OPENROUTER_TOKEN} {POSTGRES_DSN} {REDIS_DSN}")

    client = TestClient(app, raise_server_exceptions=False)
    caplog.set_level(logging.ERROR, logger="news_scor.api.errors")

    response = client.get("/internal-error-probe")
    body = response.json()
    response_text = response.text

    assert response.status_code == 500
    assert body == {
        "error": {
            "code": "internal_error",
            "message": "Internal server error.",
        },
    }
    assert "Traceback" not in response_text
    assert "RuntimeError" not in response_text
    assert OPENROUTER_KEY_NAME not in response_text
    assert OPENROUTER_TOKEN not in response_text
    assert POSTGRES_DSN not in response_text
    assert REDIS_DSN not in response_text
    assert "Unhandled API error" in caplog.text
    assert OPENROUTER_TOKEN not in caplog.text
    assert POSTGRES_DSN not in caplog.text
    assert REDIS_DSN not in caplog.text
