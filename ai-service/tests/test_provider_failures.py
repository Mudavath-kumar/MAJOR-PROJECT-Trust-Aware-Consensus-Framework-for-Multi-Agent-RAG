import asyncio
from types import SimpleNamespace

import httpx
import pytest

from app.core import llm_router
from app.core.config import settings


def _run_without_io(coroutine):
    return asyncio.run(coroutine)


def test_exhausted_provider_failures_have_a_specific_exception_type(monkeypatch):
    class Models:
        async def generate_content(self, **kwargs):
            error = RuntimeError("provider temporarily unavailable")
            error.code = 503 if kwargs["model"] == "gemini-test-model" else 401
            raise error

    monkeypatch.setattr(llm_router, "_gemini_available", True)
    monkeypatch.setattr(settings, "LLM_PROVIDER", "gemini")
    monkeypatch.setattr(
        llm_router,
        "_get_client",
        lambda _key: SimpleNamespace(aio=SimpleNamespace(models=Models())),
    )
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "unit-test-gemini-key")
    monkeypatch.setattr(settings, "OPENROUTER_API_KEY", "")
    monkeypatch.setattr(settings, "GROQ_API_KEY", "")

    with pytest.raises(RuntimeError) as raised:
        _run_without_io(llm_router.call_llm("prompt", model="gemini-test-model"))

    assert type(raised.value).__name__ == "LLMProvidersUnavailable"


def test_openrouter_free_mode_never_uses_paid_model_or_gemini(monkeypatch):
    calls = []

    class Response:
        status_code = 200

        def raise_for_status(self):
            return None

        def json(self):
            return {"choices": [{"message": {"content": "free response"}}]}

    class Client:
        def __init__(self, **_kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def post(self, _url, *, headers, json):
            calls.append(json["model"])
            return Response()

    monkeypatch.setattr(settings, "LLM_PROVIDER", "openrouter_free")
    monkeypatch.setattr(settings, "OPENROUTER_MODEL", "openrouter/free")
    monkeypatch.setattr(settings, "OPENROUTER_API_KEY", "test-key")
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "configured-but-must-not-run")
    monkeypatch.setattr(llm_router, "_gemini_available", True)
    monkeypatch.setattr(llm_router.httpx, "AsyncClient", Client)

    result = _run_without_io(llm_router.call_llm("prompt"))

    assert result == "free response"
    assert calls == ["openrouter/free"]


def test_openrouter_free_mode_rejects_paid_model_id(monkeypatch):
    monkeypatch.setattr(settings, "LLM_PROVIDER", "openrouter_free")
    monkeypatch.setattr(settings, "OPENROUTER_MODEL", "openai/gpt-4o-mini")
    monkeypatch.setattr(settings, "OPENROUTER_API_KEY", "test-key")

    with pytest.raises(RuntimeError, match="requires model"):
        _run_without_io(llm_router.call_llm("prompt"))


def test_groq_free_mode_uses_only_groq_and_returns_response(monkeypatch):
    calls = []

    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return {"choices": [{"message": {"content": "Groq answer"}}]}

    class Client:
        def __init__(self, **_kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def post(self, url, *, headers, json):
            calls.append((url, json["model"]))
            return Response()

    monkeypatch.setattr(settings, "LLM_PROVIDER", "groq_free")
    monkeypatch.setattr(settings, "GROQ_API_KEY", "unit-test-key")
    monkeypatch.setattr(settings, "GROQ_MODEL", "openai/gpt-oss-20b")
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "must-not-be-used")
    monkeypatch.setattr(settings, "OPENROUTER_API_KEY", "must-not-be-used")
    monkeypatch.setattr(llm_router.httpx, "AsyncClient", Client)

    result = _run_without_io(llm_router.call_llm("prompt"))

    assert result == "Groq answer"
    assert calls == [("https://api.groq.com/openai/v1/chat/completions", "openai/gpt-oss-20b")]


def test_groq_free_mode_exposes_rate_limit_status_without_fallback(monkeypatch):
    response = httpx.Response(
        429,
        request=httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions"),
        headers={"retry-after": "0"},
    )
    calls = []

    class Client:
        def __init__(self, **_kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def post(self, url, *, headers, json):
            calls.append(url)
            return response

    monkeypatch.setattr(settings, "LLM_PROVIDER", "groq_free")
    monkeypatch.setattr(settings, "GROQ_API_KEY", "unit-test-key")
    monkeypatch.setattr(settings, "GROQ_MODEL", "qwen/qwen3.8-27b")
    monkeypatch.setattr(settings, "OLLAMA_BASE_URL", "")
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "must-not-be-used")
    monkeypatch.setattr(settings, "OPENROUTER_API_KEY", "must-not-be-used")
    monkeypatch.setattr(llm_router.httpx, "AsyncClient", Client)

    with pytest.raises(RuntimeError, match="Groq HTTP 429: rate limit reached") as raised:
        _run_without_io(llm_router.call_llm("prompt"))

    assert "retry after 0 seconds" in str(raised.value)
    assert "no paid provider was tried" in str(raised.value)
    assert calls == ["https://api.groq.com/openai/v1/chat/completions"] * 6


def test_groq_rate_limit_falls_back_to_local_ollama_only(monkeypatch):
    groq_response = httpx.Response(
        429,
        request=httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions"),
    )
    ollama_response = httpx.Response(
        200,
        request=httpx.Request("POST", "http://127.0.0.1:11434/api/chat"),
        json={"message": {"content": "Local grounded draft"}},
    )
    responses = [groq_response, ollama_response]
    calls = []

    class Client:
        def __init__(self, **_kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def post(self, url, *, headers=None, json):
            calls.append((url, json))
            return responses.pop(0)

    monkeypatch.setattr(settings, "LLM_PROVIDER", "groq_free")
    monkeypatch.setattr(settings, "GROQ_API_KEY", "unit-test-key")
    monkeypatch.setattr(settings, "GROQ_MODEL", "qwen/qwen3.8-27b")
    monkeypatch.setattr(settings, "OLLAMA_BASE_URL", "http://127.0.0.1:11434")
    monkeypatch.setattr(settings, "OLLAMA_MODEL", "qwen2.5-coder:3b")
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "must-not-be-used")
    monkeypatch.setattr(settings, "OPENROUTER_API_KEY", "must-not-be-used")
    monkeypatch.setattr(llm_router.httpx, "AsyncClient", Client)

    result = _run_without_io(llm_router.call_llm("Evidence-backed question"))

    assert result == "Local grounded draft"
    assert [url for url, _ in calls] == [
        "https://api.groq.com/openai/v1/chat/completions",
        "http://127.0.0.1:11434/api/chat",
    ]
    assert calls[0][1]["reasoning_effort"] == "none"
    assert calls[1][1]["model"] == "qwen2.5-coder:3b"
    assert calls[1][1]["keep_alive"] == "10m"


def test_strict_groq_mode_does_not_fall_back_after_rate_limit(monkeypatch):
    groq_response = httpx.Response(
        429,
        request=httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions"),
    )
    calls = []

    class Client:
        def __init__(self, **_kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def post(self, url, *, headers=None, json):
            calls.append(url)
            return groq_response

    monkeypatch.setattr(settings, "LLM_PROVIDER", "groq_free")
    monkeypatch.setattr(settings, "LLM_STRICT_PROVIDER", True, raising=False)
    monkeypatch.setattr(settings, "GROQ_API_KEY", "unit-test-key")
    monkeypatch.setattr(settings, "GROQ_MODEL", "qwen/qwen3.8-27b")
    monkeypatch.setattr(settings, "OLLAMA_BASE_URL", "http://127.0.0.1:11434")
    monkeypatch.setattr(llm_router.httpx, "AsyncClient", Client)

    with pytest.raises(llm_router.LLMProvidersUnavailable, match="Groq HTTP 429"):
        _run_without_io(llm_router.call_llm("Evidence-backed question"))

    assert calls == ["https://api.groq.com/openai/v1/chat/completions"]


def test_groq_retries_after_each_retry_after_without_switching_provider(monkeypatch):
    groq_url = "https://api.groq.com/openai/v1/chat/completions"
    responses = [
        httpx.Response(429, request=httpx.Request("POST", groq_url), headers={"retry-after": "0"}),
        httpx.Response(429, request=httpx.Request("POST", groq_url), headers={"retry-after": "0"}),
        httpx.Response(200, request=httpx.Request("POST", groq_url), json={
            "choices": [{"message": {"content": "grounded result"}}]
        }),
    ]
    calls = []

    class Client:
        def __init__(self, **_kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def post(self, url, *, headers=None, json):
            calls.append(url)
            return responses.pop(0)

    monkeypatch.setattr(settings, "LLM_PROVIDER", "groq_free")
    monkeypatch.setattr(settings, "LLM_STRICT_PROVIDER", True, raising=False)
    monkeypatch.setattr(settings, "GROQ_API_KEY", "unit-test-key")
    monkeypatch.setattr(settings, "GROQ_MODEL", "qwen/qwen3.8-27b")
    monkeypatch.setattr(settings, "OLLAMA_BASE_URL", "http://127.0.0.1:11434")
    monkeypatch.setattr(llm_router.httpx, "AsyncClient", Client)

    result = _run_without_io(llm_router.call_llm("Evidence-backed question"))

    assert result == "grounded result"
    assert calls == [groq_url, groq_url, groq_url]


def test_groq_rate_limit_retry_waits_for_token_reset_when_it_exceeds_retry_after(monkeypatch):
    groq_url = "https://api.groq.com/openai/v1/chat/completions"
    responses = [
        httpx.Response(
            429,
            request=httpx.Request("POST", groq_url),
            headers={"retry-after": "4", "x-ratelimit-reset-tokens": "43.5s"},
        ),
        httpx.Response(200, request=httpx.Request("POST", groq_url), json={
            "choices": [{"message": {"content": "grounded result"}}]
        }),
    ]
    calls = []
    sleeps = []

    class Client:
        def __init__(self, **_kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def post(self, url, *, headers=None, json):
            calls.append((url, json["model"]))
            return responses.pop(0)

    async def capture_sleep(delay):
        sleeps.append(delay)

    monkeypatch.setattr(settings, "LLM_PROVIDER", "groq_free")
    monkeypatch.setattr(settings, "LLM_STRICT_PROVIDER", True, raising=False)
    monkeypatch.setattr(settings, "GROQ_API_KEY", "unit-test-key")
    monkeypatch.setattr(settings, "GROQ_MODEL", "qwen/qwen3.8-27b")
    monkeypatch.setattr(settings, "GROQ_RATE_LIMIT_RETRIES", 1, raising=False)
    monkeypatch.setattr(llm_router.asyncio, "sleep", capture_sleep)
    monkeypatch.setattr(llm_router.httpx, "AsyncClient", Client)

    result = _run_without_io(llm_router.call_llm("Evidence-backed question"))

    assert result == "grounded result"
    assert calls == [(groq_url, "qwen/qwen3.8-27b"), (groq_url, "qwen/qwen3.8-27b")]
    assert sleeps == [43.5]


@pytest.mark.parametrize(
    ("headers", "expected_delay"),
    [
        ({"retry-after": "4", "x-ratelimit-reset-tokens": "43.5s"}, 43.5),
        ({"x-ratelimit-reset-tokens": "43.5s"}, 43.5),
        ({"retry-after": "4", "x-ratelimit-remaining-requests": "0", "x-ratelimit-reset-requests": "60s"}, 60.0),
    ],
)
def test_groq_retry_delay_respects_the_longest_exhausted_rate_limit_window(headers, expected_delay):
    response = httpx.Response(
        429,
        request=httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions"),
        headers=headers,
    )

    assert llm_router._groq_retry_delay_seconds(response) == expected_delay


@pytest.mark.parametrize(
    ("delay", "retries", "max_retries", "max_delay", "expected"),
    [
        (55.32, 0, 1, 60.0, True),
        (1515.0, 0, 1, 60.0, False),
        (55.32, 1, 1, 60.0, False),
        (None, 0, 1, 60.0, False),
    ],
)
def test_groq_rate_limit_retry_obeys_retry_count_and_delay_cap(
    delay, retries, max_retries, max_delay, expected
):
    assert llm_router._should_retry_groq_rate_limit(
        delay,
        retries=retries,
        max_retries=max_retries,
        max_delay=max_delay,
    ) is expected


def test_groq_retries_once_after_read_timeout_with_longer_request_timeout(monkeypatch):
    groq_url = "https://api.groq.com/openai/v1/chat/completions"
    requests = []

    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return {"choices": [{"message": {"content": "grounded result"}}]}

    class Client:
        def __init__(self, *, timeout):
            requests.append({"timeout": timeout})

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def post(self, url, *, headers=None, json):
            requests[-1]["url"] = url
            if len(requests) == 1:
                raise httpx.ReadTimeout("temporary read timeout", request=httpx.Request("POST", url))
            return Response()

    async def no_wait(_delay):
        return None

    monkeypatch.setattr(settings, "LLM_PROVIDER", "groq_free")
    monkeypatch.setattr(settings, "GROQ_API_KEY", "unit-test-key")
    monkeypatch.setattr(settings, "GROQ_MODEL", "qwen/qwen3.8-27b")
    monkeypatch.setattr(settings, "GROQ_TIMEOUT_SECONDS", 60, raising=False)
    monkeypatch.setattr(llm_router.asyncio, "sleep", no_wait)
    monkeypatch.setattr(llm_router.httpx, "AsyncClient", Client)

    result = _run_without_io(llm_router.call_llm("Evidence-backed question"))

    assert result == "grounded result"
    assert requests == [
        {"timeout": 60.0, "url": groq_url},
        {"timeout": 60.0, "url": groq_url},
    ]


@pytest.mark.parametrize(
    "transient_error",
    [httpx.RemoteProtocolError, httpx.ConnectError, httpx.ReadError],
)
def test_groq_retries_transient_connection_drops(monkeypatch, transient_error):
    attempts = []

    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return {"choices": [{"message": {"content": "grounded result"}}]}

    class Client:
        def __init__(self, *, timeout):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def post(self, url, *, headers=None, json):
            attempts.append(url)
            if len(attempts) == 1:
                raise transient_error("connection dropped", request=httpx.Request("POST", url))
            return Response()

    async def no_wait(_delay):
        return None

    monkeypatch.setattr(settings, "LLM_PROVIDER", "groq_free")
    monkeypatch.setattr(settings, "GROQ_API_KEY", "unit-test-key")
    monkeypatch.setattr(settings, "GROQ_MODEL", "qwen/qwen3.8-27b")
    monkeypatch.setattr(settings, "GROQ_TIMEOUT_RETRIES", 1, raising=False)
    monkeypatch.setattr(llm_router.asyncio, "sleep", no_wait)
    monkeypatch.setattr(llm_router.httpx, "AsyncClient", Client)

    assert _run_without_io(llm_router.call_llm("Evidence-backed question")) == "grounded result"
    assert len(attempts) == 2


def test_groq_connection_drop_gives_up_after_retry_budget(monkeypatch):
    attempts = []

    class Client:
        def __init__(self, *, timeout):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def post(self, url, *, headers=None, json):
            attempts.append(url)
            raise httpx.RemoteProtocolError("dropped", request=httpx.Request("POST", url))

    async def no_wait(_delay):
        return None

    monkeypatch.setattr(settings, "LLM_PROVIDER", "groq_free")
    monkeypatch.setattr(settings, "GROQ_API_KEY", "unit-test-key")
    monkeypatch.setattr(settings, "GROQ_TIMEOUT_RETRIES", 1, raising=False)
    monkeypatch.setattr(llm_router.asyncio, "sleep", no_wait)
    monkeypatch.setattr(llm_router.httpx, "AsyncClient", Client)

    with pytest.raises(llm_router.LLMProvidersUnavailable):
        _run_without_io(llm_router.call_llm("Evidence-backed question"))
    assert len(attempts) == 2


def test_provider_error_summary_includes_bounded_redacted_provider_detail(monkeypatch):
    secret = "gsk-test-secret-value"
    response = httpx.Response(
        400,
        request=httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions"),
        json={"error": {
            "message": f"Unsupported field response_format; key={secret}",
            "failed_generation": "{\"answer\": broken}",
        }},
    )
    error = httpx.HTTPStatusError("bad request", request=response.request, response=response)
    monkeypatch.setattr(settings, "GROQ_API_KEY", secret)

    summary = llm_router._provider_error_summary("Groq", error)

    assert "Unsupported field response_format" in summary
    assert "answer" in summary and "broken" in summary
    assert secret not in summary


def test_groq_rate_limit_summary_includes_bounded_redacted_provider_detail(monkeypatch):
    secret = "gsk-rate-limit-secret"
    response = httpx.Response(
        429,
        request=httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions"),
        headers={"retry-after": "842", "x-ratelimit-reset-tokens": "16.26s"},
        json={"error": {"message": f"Rate limit exceeded for this request; key={secret}"}},
    )
    error = httpx.HTTPStatusError("rate limited", request=response.request, response=response)
    monkeypatch.setattr(settings, "GROQ_API_KEY", secret)

    summary = llm_router._provider_error_summary("Groq", error)

    assert "Rate limit exceeded for this request" in summary
    assert "provider_detail=" in summary
    assert secret not in summary
    assert len(summary) < 500


def test_qwen_groq_request_disables_hidden_reasoning_for_short_rag_tasks(monkeypatch):
    payloads = []
    response_format = {
        "type": "json_schema",
        "json_schema": {
            "name": "baseline_answer",
            "strict": True,
            "schema": {
                "type": "object",
                "properties": {"answer": {"type": "string"}},
                "required": ["answer"],
                "additionalProperties": False,
            },
        },
    }

    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return {"choices": [{"message": {"content": "claims"}}]}

    class Client:
        def __init__(self, **_kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def post(self, _url, *, headers, json):
            payloads.append(json)
            return Response()

    monkeypatch.setattr(settings, "LLM_PROVIDER", "groq_free")
    monkeypatch.setattr(settings, "GROQ_API_KEY", "unit-test-key")
    monkeypatch.setattr(settings, "GROQ_MODEL", "qwen/qwen3.8-27b")
    monkeypatch.setattr(settings, "LLM_SEED", 42, raising=False)
    monkeypatch.setattr(settings, "OLLAMA_BASE_URL", "")
    monkeypatch.setattr(llm_router.httpx, "AsyncClient", Client)

    assert _run_without_io(
        llm_router.call_llm("prompt", response_format=response_format)
    ) == "claims"
    assert payloads[0]["reasoning_effort"] == "none"
    assert payloads[0]["seed"] == 42
    assert payloads[0]["response_format"] == response_format


def test_benchmark_json_object_mode_replaces_groq_schema_format(monkeypatch):
    payloads = []
    schema = {
        "type": "json_schema",
        "json_schema": {"name": "sample", "strict": True, "schema": {"type": "object"}},
    }

    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return {"choices": [{"message": {"content": "{\"answer\":\"ok\"}"}}]}

    class Client:
        def __init__(self, **_kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def post(self, _url, *, headers, json):
            payloads.append(json)
            return Response()

    monkeypatch.setattr(settings, "LLM_PROVIDER", "groq_free")
    monkeypatch.setattr(settings, "LLM_GROQ_JSON_OBJECT_MODE", True, raising=False)
    monkeypatch.setattr(settings, "GROQ_API_KEY", "unit-test-key")
    monkeypatch.setattr(settings, "GROQ_MODEL", "qwen/qwen3.8-27b")
    monkeypatch.setattr(llm_router.httpx, "AsyncClient", Client)

    assert _run_without_io(
        llm_router.call_llm("Return a JSON object", response_format=schema)
    ) == '{"answer":"ok"}'

    assert payloads[0]["response_format"] == {"type": "json_object"}


def test_auto_mode_skips_retired_groq_model_and_uses_active_fallback(monkeypatch):
    llm_router._PROVIDER_COOLDOWN_UNTIL.clear()
    models_called = []

    class Response:
        status_code = 200

        def raise_for_status(self):
            return None

        def json(self):
            return {"choices": [{"message": {"content": "fast answer"}}]}

    class Client:
        def __init__(self, **_kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def post(self, _url, *, headers, json):
            models_called.append(json["model"])
            return Response()

    monkeypatch.setattr(settings, "LLM_PROVIDER", "auto")
    monkeypatch.setattr(settings, "LLM_STRICT_PROVIDER", False)
    monkeypatch.setattr(settings, "GROQ_API_KEY", "test-auto-groq-key")
    monkeypatch.setattr(settings, "GROQ_MODEL", "qwen/qwen3.8-27b")
    monkeypatch.setattr(settings, "OPENROUTER_API_KEY", "")
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "")
    monkeypatch.setattr(llm_router.httpx, "AsyncClient", Client)

    result = _run_without_io(llm_router.call_llm("prompt"))

    assert result == "fast answer"
    assert models_called == ["llama-3.1-8b-instant"]


def test_auto_mode_cooldown_skips_expired_groq_on_subsequent_calls(monkeypatch):
    llm_router._PROVIDER_COOLDOWN_UNTIL.clear()
    groq_calls = 0
    openrouter_calls = 0

    class Groq401:
        status_code = 401
        headers = {}

    class OpenRouter200:
        status_code = 200

        def raise_for_status(self):
            return None

        def json(self):
            return {"choices": [{"message": {"content": "openrouter ok"}}]}

    class Client:
        def __init__(self, **_kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def post(self, url, *, headers, json):
            nonlocal groq_calls, openrouter_calls
            if "groq.com" in url:
                groq_calls += 1
                return Groq401()
            openrouter_calls += 1
            return OpenRouter200()

    monkeypatch.setattr(settings, "LLM_PROVIDER", "auto")
    monkeypatch.setattr(settings, "LLM_STRICT_PROVIDER", False)
    monkeypatch.setattr(settings, "GROQ_API_KEY", "expired-key-123")
    monkeypatch.setattr(settings, "GROQ_MODEL", "llama-3.1-8b-instant")
    monkeypatch.setattr(settings, "OPENROUTER_API_KEY", "valid-or-key")
    monkeypatch.setattr(settings, "OPENROUTER_MODEL", "openrouter/free")
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "")
    monkeypatch.setattr(llm_router.httpx, "AsyncClient", Client)

    assert _run_without_io(llm_router.call_llm("first")) == "openrouter ok"
    assert _run_without_io(llm_router.call_llm("second")) == "openrouter ok"
    assert groq_calls == 1
    assert openrouter_calls == 2
    llm_router._PROVIDER_COOLDOWN_UNTIL.clear()


def test_auto_mode_converts_json_schema_to_json_object_for_groq_llama(monkeypatch):
    llm_router._PROVIDER_COOLDOWN_UNTIL.clear()
    payloads = []

    class Response:
        status_code = 200

        def raise_for_status(self):
            return None

        def json(self):
            return {"choices": [{"message": {"content": '{"claims":[]}'}}]}

    class Client:
        def __init__(self, **_kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def post(self, _url, *, headers, json):
            payloads.append(json)
            return Response()

    monkeypatch.setattr(settings, "LLM_PROVIDER", "auto")
    monkeypatch.setattr(settings, "LLM_STRICT_PROVIDER", False)
    monkeypatch.setattr(settings, "LLM_GROQ_JSON_OBJECT_MODE", False, raising=False)
    monkeypatch.setattr(settings, "GROQ_API_KEY", "test-key")
    monkeypatch.setattr(settings, "GROQ_MODEL", "llama-3.1-8b-instant")
    monkeypatch.setattr(settings, "OPENROUTER_API_KEY", "")
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "")
    monkeypatch.setattr(llm_router.httpx, "AsyncClient", Client)

    schema = {"type": "json_schema", "json_schema": {"name": "claims", "strict": True, "schema": {"type": "object"}}}
    assert _run_without_io(llm_router.call_llm("prompt", response_format=schema)) == '{"claims":[]}'
    assert payloads[0]["response_format"] == {"type": "json_object"}


def test_transient_openrouter_failure_does_not_lock_out_followup_query(monkeypatch):
    llm_router._PROVIDER_COOLDOWN_UNTIL.clear()
    calls = 0

    class Response503:
        status_code = 503

        def raise_for_status(self):
            raise httpx.HTTPStatusError("rate", request=None, response=self)

    class Response200:
        status_code = 200

        def raise_for_status(self):
            return None

        def json(self):
            return {"choices": [{"message": {"content": "recovered"}}]}

    class Client:
        def __init__(self, **_kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def post(self, _url, *, headers, json):
            nonlocal calls
            calls += 1
            return Response503() if calls == 1 else Response200()

    monkeypatch.setattr(settings, "LLM_PROVIDER", "auto")
    monkeypatch.setattr(settings, "LLM_STRICT_PROVIDER", False)
    monkeypatch.setattr(settings, "GROQ_API_KEY", "")
    monkeypatch.setattr(settings, "OPENROUTER_API_KEY", "test-or-key")
    monkeypatch.setattr(settings, "OPENROUTER_MODEL", "openrouter/free")
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "")
    monkeypatch.setattr(llm_router.httpx, "AsyncClient", Client)

    with pytest.raises(llm_router.LLMProvidersUnavailable):
        _run_without_io(llm_router.call_llm("first"))

    assert _run_without_io(llm_router.call_llm("second")) == "recovered"
    assert calls == 2
