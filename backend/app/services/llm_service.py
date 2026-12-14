from __future__ import annotations

import logging
from typing import Any, Optional, Type, TypeVar

from langchain_core.language_models.chat_models import BaseChatModel
from pydantic import BaseModel

from app.config import get_settings

logger = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)


def get_chat_model() -> Optional[BaseChatModel]:
    """Instantiate the configured LangChain ChatModel (Groq, Gemini, or OpenAI), or None if unconfigured."""
    settings = get_settings()
    provider = settings.llm_provider.lower()

    if provider == "groq":
        if not settings.groq_api_key:
            return None
        from langchain_groq import ChatGroq

        return ChatGroq(
            model=settings.groq_model,
            api_key=settings.groq_api_key,
            temperature=settings.llm_temperature,
            timeout=30,
            max_retries=2,
        )

    if provider == "openai":
        if not settings.openai_api_key:
            return None
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(
            model=settings.openai_model,
            api_key=settings.openai_api_key,
            temperature=settings.llm_temperature,
            timeout=30,
            max_retries=2,
        )

    # Default: Gemini
    gemini_key = settings.effective_gemini_key
    if not gemini_key:
        return None
    from langchain_google_genai import ChatGoogleGenerativeAI

    return ChatGoogleGenerativeAI(
        model=settings.llm_model,
        google_api_key=gemini_key,
        temperature=settings.llm_temperature,
        timeout=30,
        max_retries=2,
    )


def invoke_structured_with_retry(
    schema: Type[T],
    messages: list[Any],
    max_attempts: int = 2,
) -> tuple[Optional[T], Optional[str]]:
    """
    Invoke the configured LLM with Pydantic structured output, retrying once on malformed output.
    Returns (parsed_model, error_message).
    """
    llm = get_chat_model()
    if llm is None:
        return None, "LLM provider credentials are not configured."

    last_error: Optional[str] = None
    for attempt in range(1, max_attempts + 1):
        try:
            structured_llm = llm.with_structured_output(schema)
            result = structured_llm.invoke(messages)
            if isinstance(result, schema):
                return result, None
            if isinstance(result, dict):
                return schema.model_validate(result), None
            last_error = f"Unexpected structured output type: {type(result).__name__}"
        except Exception as exc:
            last_error = f"LLM structured call failed (attempt {attempt}/{max_attempts}): {exc}"
            logger.warning(last_error)

    return None, last_error
