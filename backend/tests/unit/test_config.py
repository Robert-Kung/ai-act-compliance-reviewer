"""Unit tests for configuration management."""

import os
from unittest.mock import patch

from app.config import Settings


class TestSettings:
    def test_defaults(self):
        # Test the in-code defaults, isolated from any local .env file (a
        # deployment .env legitimately overrides e.g. vllm_default_model).
        settings = Settings(_env_file=None)
        assert settings.llm_provider == "local"
        assert settings.embedding_provider == "local"
        assert settings.vllm_default_model == "gpt-oss-20b"

    def test_override_via_env(self):
        with patch.dict(os.environ, {"LLM_PROVIDER": "gemini", "GEMINI_API_KEY": "test-key"}):
            settings = Settings()
            assert settings.llm_provider == "gemini"
            assert settings.gemini_api_key == "test-key"

    def test_cors_origins_default(self):
        settings = Settings()
        assert "http://localhost:3000" in settings.cors_origins
