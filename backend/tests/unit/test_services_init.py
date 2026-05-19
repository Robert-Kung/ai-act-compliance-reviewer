"""Unit tests for services/__init__.py — LLM client factory."""

import os
from unittest.mock import patch

import pytest
from openai import AsyncOpenAI

from app.services import get_default_model, get_llm_client


class TestGetLlmClient:
    def test_local_provider(self):
        client = get_llm_client("local")
        assert isinstance(client, AsyncOpenAI)

    def test_openai_provider(self):
        with patch.dict(os.environ, {"OPENAI_API_KEY": "sk-test"}):
            from app.config import Settings
            with patch("app.services.get_settings", return_value=Settings(openai_api_key="sk-test")):
                client = get_llm_client("openai")
                assert isinstance(client, AsyncOpenAI)

    def test_gemini_provider(self):
        with patch("app.services.get_settings") as mock_settings:
            from app.config import Settings
            mock_settings.return_value = Settings(gemini_api_key="gk-test")
            client = get_llm_client("gemini")
            assert isinstance(client, AsyncOpenAI)

    def test_invalid_provider_raises(self):
        with pytest.raises(ValueError, match="Unknown LLM provider"):
            get_llm_client("invalid")


class TestGetDefaultModel:
    def test_local_returns_vllm_model(self):
        from app.config import Settings
        with patch("app.services.get_settings", return_value=Settings(vllm_default_model="my-model")):
            model = get_default_model("local")
            assert model == "my-model"

    def test_openai_returns_openai_model(self):
        from app.config import Settings
        with patch("app.services.get_settings", return_value=Settings(openai_model="gpt-4o")):
            model = get_default_model("openai")
            assert model == "gpt-4o"

    def test_gemini_returns_gemini_model(self):
        from app.config import Settings
        with patch("app.services.get_settings", return_value=Settings(gemini_model="gemini-2.0-pro")):
            model = get_default_model("gemini")
            assert model == "gemini-2.0-pro"

    def test_invalid_provider_raises(self):
        with pytest.raises(ValueError, match="Unknown LLM provider"):
            get_default_model("invalid")
