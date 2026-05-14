"""LLM client abstraction — supports local vLLM, Gemini, and OpenAI."""

from typing import Optional

from openai import AsyncOpenAI

from app.config import get_settings


def get_llm_client(provider: Optional[str] = None) -> AsyncOpenAI:
    """
    Get an OpenAI-compatible async client for the configured LLM provider.

    All providers (local vLLM, OpenAI, Gemini) expose OpenAI-compatible APIs.

    Args:
        provider: Override the default provider ("local", "gemini", "openai").
                  If None, uses settings.llm_provider.

    Returns:
        AsyncOpenAI client configured for the selected provider.
    """
    settings = get_settings()
    provider = provider or settings.llm_provider

    if provider == "local":
        return AsyncOpenAI(
            base_url=settings.vllm_base_url,
            api_key=settings.vllm_api_key,
        )
    elif provider == "gemini":
        # Gemini via OpenAI-compatible endpoint
        return AsyncOpenAI(
            base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
            api_key=settings.gemini_api_key,
        )
    elif provider == "openai":
        return AsyncOpenAI(
            api_key=settings.openai_api_key,
        )
    else:
        raise ValueError(f"Unknown LLM provider: {provider}")


def get_default_model(provider: Optional[str] = None) -> str:
    """Get the default model name for the configured provider."""
    settings = get_settings()
    provider = provider or settings.llm_provider

    if provider == "local":
        return settings.vllm_default_model
    elif provider == "gemini":
        return settings.gemini_model
    elif provider == "openai":
        return settings.openai_model
    else:
        raise ValueError(f"Unknown LLM provider: {provider}")
