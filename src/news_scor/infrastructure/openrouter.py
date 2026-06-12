from collections.abc import Callable
from typing import Any

from openai import OpenAI

from news_scor.config.settings import AppSettings
from news_scor.services.llm_ranking import (
    LLM_REQUEST_TIMEOUT_SECONDS,
    LlmRankingResponse,
    LlmRankingValidationError,
    NewsRankingPayload,
    build_news_ranking_messages,
    load_news_ranking_prompt,
    parse_llm_ranking_response,
)


class OpenRouterRankingClient:
    def __init__(
        self,
        *,
        settings: AppSettings,
        prompt_text: str | None = None,
        client: Any | None = None,
        client_factory: Callable[..., Any] = OpenAI,
    ) -> None:
        self._model = settings.openrouter_model
        self._prompt_text = prompt_text or load_news_ranking_prompt()
        self._client = client or client_factory(
            api_key=settings.openrouter_api_key.get_secret_value(),
            base_url=settings.openrouter_base_url,
        )

    def rank_news(self, news_payload: NewsRankingPayload) -> LlmRankingResponse:
        raw_response = self.request_raw_ranking_json(news_payload)
        return parse_llm_ranking_response(raw_response)

    def request_raw_ranking_json(self, news_payload: NewsRankingPayload) -> str:
        messages = list(
            build_news_ranking_messages(
                prompt_text=self._prompt_text,
                news_payload=news_payload,
            ),
        )
        response = self._client.chat.completions.create(
            model=self._model,
            messages=messages,
            response_format={"type": "json_object"},
            temperature=0,
            timeout=LLM_REQUEST_TIMEOUT_SECONDS,
        )

        return _extract_response_content(response)


def _extract_response_content(response: Any) -> str:
    try:
        content = response.choices[0].message.content
    except (AttributeError, IndexError) as error:
        msg = "OpenRouter response does not contain message content."
        raise LlmRankingValidationError(msg) from error

    if not isinstance(content, str) or not content.strip():
        msg = "OpenRouter response message content is empty."
        raise LlmRankingValidationError(msg)

    return content
