import asyncio
from types import SimpleNamespace
import pytest

from app.core.llm_telemetry import (
    capture_llm_telemetry,
    complete_llm_attempt,
    record_llm_attempt,
    record_llm_usage,
)
from app.core import llm_router
from app.core.config import settings


def _run_without_io(coroutine):
    return asyncio.run(coroutine)


def test_capture_tracks_provider_attempts_and_success_state():
    with capture_llm_telemetry() as capture:
        gemini_attempt = record_llm_attempt("gemini", "gemini-test")
        complete_llm_attempt(gemini_attempt, succeeded=False)
        openrouter_attempt = record_llm_attempt("openrouter", "openrouter/test")
        complete_llm_attempt(openrouter_attempt, succeeded=True)

    assert capture.attempts == [
        {"provider": "gemini", "model": "gemini-test", "succeeded": False},
        {"provider": "openrouter", "model": "openrouter/test", "succeeded": True},
    ]


def test_usage_tokens_are_recorded_only_when_reported():
    with capture_llm_telemetry() as capture:
        reported = record_llm_attempt("groq", "m")
        record_llm_usage(reported, {"prompt_tokens": 10, "completion_tokens": 4, "total_tokens": 14})
        complete_llm_attempt(reported, succeeded=True)
        missing = record_llm_attempt("groq", "m")
        record_llm_usage(missing, None)
        record_llm_usage(missing, {"total_tokens": "not-a-number"})
        complete_llm_attempt(missing, succeeded=True)

    assert capture.attempts[0] == {
        "provider": "groq",
        "model": "m",
        "succeeded": True,
        "prompt_tokens": 10,
        "completion_tokens": 4,
        "total_tokens": 14,
    }
    assert capture.attempts[1] == {"provider": "groq", "model": "m", "succeeded": True}


def test_groq_success_records_reported_token_usage(monkeypatch):
    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return {
                "choices": [{"message": {"content": "answer"}}],
                "usage": {"prompt_tokens": 120, "completion_tokens": 30, "total_tokens": 150},
            }

    class Client:
        def __init__(self, **_kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def post(self, *_args, **_kwargs):
            return Response()

    monkeypatch.setattr(settings, "LLM_PROVIDER", "groq_free")
    monkeypatch.setattr(settings, "GROQ_API_KEY", "unit-test-key")
    monkeypatch.setattr(settings, "GROQ_MODEL", "qwen/qwen3.8-27b")
    monkeypatch.setattr(llm_router.httpx, "AsyncClient", Client)

    with capture_llm_telemetry() as capture:
        assert _run_without_io(llm_router.call_llm("prompt")) == "answer"

    assert capture.attempts == [
        {
            "provider": "groq",
            "model": "qwen/qwen3.8-27b",
            "succeeded": True,
            "prompt_tokens": 120,
            "completion_tokens": 30,
            "total_tokens": 150,
        }
    ]


def test_attempts_outside_capture_are_ignored():
    assert record_llm_attempt("gemini", "gemini-test") is None


def test_llm_router_records_the_actual_successful_gemini_request(monkeypatch):
    class Models:
        async def generate_content(self, **_kwargs):
            return SimpleNamespace(text="verified response")

    client = SimpleNamespace(aio=SimpleNamespace(models=Models()))
    monkeypatch.setattr(llm_router, "_gemini_available", True)
    monkeypatch.setattr(settings, "LLM_PROVIDER", "gemini")
    monkeypatch.setattr(llm_router, "_get_client", lambda _key: client)
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "AIza-unit-test-secret")
    monkeypatch.setattr(settings, "OPENROUTER_API_KEY", "")
    monkeypatch.setattr(settings, "GROQ_API_KEY", "")

    with capture_llm_telemetry() as capture:
        result = _run_without_io(llm_router.call_llm("prompt", model="gemini-test-model"))

    assert result == "verified response"
    assert capture.attempts == [
        {"provider": "gemini", "model": "gemini-test-model", "succeeded": True}
    ]
    assert "unit-test-secret" not in repr(capture.attempts)


def test_llm_router_records_provider_fallback_attempts(monkeypatch):
    class OpenRouterResponse:
        status_code = 200

        def raise_for_status(self):
            return None

        def json(self):
            return {"choices": [{"message": {"content": "fallback response"}}]}

    class OpenRouterClient:
        def __init__(self, **_kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def post(self, url, **_kwargs):
            if "groq.com" in url:
                return SimpleNamespace(
                    status_code=503,
                    headers={},
                    raise_for_status=lambda: (_ for _ in ()).throw(RuntimeError("503")),
                )
            return OpenRouterResponse()

    monkeypatch.setattr(settings, "LLM_PROVIDER", "auto")
    monkeypatch.setattr(settings, "GROQ_API_KEY", "unit-test-groq-secret")
    monkeypatch.setattr(settings, "GROQ_MODEL", "unit-test-groq-model")
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "")
    monkeypatch.setattr(settings, "OLLAMA_BASE_URL", "")
    monkeypatch.setattr(settings, "OPENROUTER_API_KEY", "unit-test-openrouter-secret")
    monkeypatch.setattr(settings, "OPENROUTER_MODEL", "openrouter/free")
    monkeypatch.setattr("httpx.AsyncClient", lambda **_kwargs: OpenRouterClient())

    with capture_llm_telemetry() as capture:
        result = _run_without_io(llm_router.call_llm("prompt", model="gemini-test-model"))

    assert result == "fallback response"
    assert capture.attempts == [
        {"provider": "groq", "model": "unit-test-groq-model", "succeeded": False},
        {"provider": "openrouter", "model": "openrouter/free", "succeeded": True},
    ]
    assert "secret" not in repr(capture.attempts)


def test_explicit_gemini_does_not_retry_rate_limits_or_substitute_models(monkeypatch):
    class Models:
        attempts = 0

        async def generate_content(self, **_kwargs):
            self.attempts += 1
            if self.attempts == 1:
                error = RuntimeError("gateway timeout")
                error.code = 429
                raise error
            return SimpleNamespace(text="recovered response")

    models = Models()
    client = SimpleNamespace(aio=SimpleNamespace(models=models))

    monkeypatch.setattr(llm_router, "_gemini_available", True)
    monkeypatch.setattr(settings, "LLM_PROVIDER", "gemini")
    monkeypatch.setattr(llm_router, "_get_client", lambda _key: client)
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "AIza-unit-test-secret")
    monkeypatch.setattr(settings, "OPENROUTER_API_KEY", "")
    monkeypatch.setattr(settings, "GROQ_API_KEY", "")

    with pytest.raises(llm_router.LLMProvidersUnavailable, match="HTTP 429"):
        asyncio.run(llm_router.call_llm("prompt", model="gemini-test-model"))

    assert models.attempts == 1


@pytest.mark.parametrize("status_code", [503, 504])
def test_explicit_gemini_does_not_replace_an_unavailable_model(monkeypatch, status_code):
    class Models:
        requested_models = []

        async def generate_content(self, *, model, **_kwargs):
            self.requested_models.append(model)
            if model == "gemini-3.8-flash":
                error = RuntimeError("model currently unavailable")
                error.code = status_code
                raise error
            return SimpleNamespace(text="unexpected substituted response")

    models = Models()
    client = SimpleNamespace(aio=SimpleNamespace(models=models))
    monkeypatch.setattr(llm_router, "_gemini_available", True)
    monkeypatch.setattr(settings, "LLM_PROVIDER", "gemini")
    monkeypatch.setattr(llm_router, "_get_client", lambda _key: client)
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "AIza-unit-test-secret")
    monkeypatch.setattr(settings, "OPENROUTER_API_KEY", "")
    monkeypatch.setattr(settings, "GROQ_API_KEY", "")

    with pytest.raises(llm_router.LLMProvidersUnavailable, match="HTTP 503|HTTP 504"):
        asyncio.run(llm_router.call_llm("prompt", model="gemini-3.8-flash"))

    assert models.requested_models == ["gemini-3.8-flash"]


def test_active_provider_prefers_configured_gemini_without_key_prefix_guess(monkeypatch):
    monkeypatch.setattr(settings, "LLM_PROVIDER", "gemini")
    monkeypatch.setattr(llm_router, "_gemini_available", True)
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "configured-google-key")
    monkeypatch.setattr(settings, "OPENROUTER_API_KEY", "configured-openrouter-key")

    assert llm_router._get_active_provider() == "gemini"


def test_auto_health_reports_primary_groq_provider(monkeypatch):
    monkeypatch.setattr(settings, "LLM_PROVIDER", "auto")
    monkeypatch.setattr(settings, "GROQ_API_KEY", "unit-test-groq-key")
    monkeypatch.setattr(settings, "OPENROUTER_API_KEY", "unit-test-openrouter-key")
    monkeypatch.setattr(settings, "OPENROUTER_MODEL", "openrouter/free")
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "unit-test-gemini-key")
    monkeypatch.setattr(llm_router, "_gemini_available", True)

    assert llm_router._get_active_provider() == "groq_free"
