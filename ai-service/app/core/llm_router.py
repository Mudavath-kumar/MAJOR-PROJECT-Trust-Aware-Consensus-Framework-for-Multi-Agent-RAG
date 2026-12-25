import asyncio
import logging
import re
import time
from typing import Any, Optional
import httpx
from .config import settings
from .llm_telemetry import complete_llm_attempt, record_llm_attempt, record_llm_usage

logger = logging.getLogger("trustrag.llm")

# ── Provider: Google Gemini (free tier) via the supported google-genai SDK ──
# The legacy `google.generativeai` package is deprecated (all support ended) and
# hangs when `system_instruction` is set, so we use the modern `google.genai` SDK.
try:
    from google import genai
    from google.genai import types as genai_types

    _gemini_available = True
except ImportError:
    _gemini_available = False
    logger.warning("google-genai not installed. Run: pip install google-genai")

_client = None
_client_key = ""
_PROVIDER_COOLDOWN_UNTIL: dict[tuple[str, str], float] = {}
class LLMProvidersUnavailable(RuntimeError):
    """Raised when every configured LLM provider fails to produce a response."""


def _gemini_status_code(error: Exception) -> Optional[int]:
    response = getattr(error, "response", None)
    for value in (
        getattr(error, "status_code", None),
        getattr(error, "code", None),
        getattr(response, "status_code", None),
    ):
        try:
            if value is not None:
                return int(value)
        except (TypeError, ValueError):
            continue
    return None


def _rate_limit_seconds(value: Optional[str]) -> Optional[float]:
    if not isinstance(value, str):
        return None
    match = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*(?:s|seconds?)?\s*", value, re.IGNORECASE)
    if not match:
        return None
    try:
        return max(0.0, float(match.group(1)))
    except ValueError:
        return None


def _groq_retry_delay_seconds(response: Any) -> Optional[float]:
    headers = getattr(response, "headers", {})
    delays = []
    for header in ("retry-after", "x-ratelimit-reset-tokens"):
        delay = _rate_limit_seconds(headers.get(header))
        if delay is not None:
            delays.append(delay)

    remaining_requests = _rate_limit_seconds(headers.get("x-ratelimit-remaining-requests"))
    if remaining_requests == 0:
        request_reset = _rate_limit_seconds(headers.get("x-ratelimit-reset-requests"))
        if request_reset is not None:
            delays.append(request_reset)

    return max(delays) if delays else None


def _should_retry_groq_rate_limit(
    delay: Optional[float], *, retries: int, max_retries: int, max_delay: float
) -> bool:
    return (
        delay is not None
        and retries < max(0, max_retries)
        and 0 <= delay <= max(0.0, max_delay)
    )


def _provider_error_summary(provider: str, error: Exception) -> str:
    response = getattr(error, "response", None)
    status_code = _gemini_status_code(error) or getattr(response, "status_code", None)
    labels = {
        402: "payment or credit limit required",
        401: "authentication rejected",
        403: "permission denied",
        429: "rate limit reached",
        503: "provider is overloaded or unavailable",
        504: "provider deadline expired",
    }
    try:
        status_code = int(status_code) if status_code is not None else None
    except (TypeError, ValueError):
        status_code = None
    if status_code is not None:
        detail = labels.get(status_code, "request rejected")
        summary = f"{provider} HTTP {status_code}: {detail}"
        if status_code == 429 and response is not None:
            rate_headers = []
            for header in (
                "x-ratelimit-remaining-tokens",
                "x-ratelimit-reset-tokens",
                "x-ratelimit-remaining-requests",
                "x-ratelimit-reset-requests",
            ):
                value = response.headers.get(header, "")
                if value and re.fullmatch(r"[0-9A-Za-z.:]+", value):
                    rate_headers.append(f"{header.removeprefix('x-ratelimit-')}={value}")
            if rate_headers:
                summary += "; rate_limit=" + ",".join(rate_headers)
        if status_code in {400, 413, 422, 429} and response is not None:
            try:
                body = response.json()
            except (TypeError, ValueError):
                body = {}
            provider_detail = body.get("error") if isinstance(body, dict) else None
            if isinstance(provider_detail, dict):
                error_message = provider_detail.get("message")
                failed_generation = provider_detail.get("failed_generation")
                detail_parts = [
                    value.strip()
                    for value in (error_message, failed_generation)
                    if isinstance(value, str) and value.strip()
                ]
                provider_detail = " | ".join(detail_parts)
            if isinstance(provider_detail, str) and provider_detail.strip():
                provider_detail = re.sub(r"\s+", " ", provider_detail).strip()
                for secret in (
                    settings.GROQ_API_KEY,
                    settings.GEMINI_API_KEY,
                    settings.OPENROUTER_API_KEY,
                    settings.TAVILY_API_KEY,
                ):
                    if secret:
                        provider_detail = provider_detail.replace(secret, "[redacted]")
                provider_detail = re.sub(
                    r"(?i)\b(?:gsk|tvly|sk-or-v1)-[A-Za-z0-9_-]+",
                    "[redacted]",
                    provider_detail,
                )[:240]
                summary += f"; provider_detail={provider_detail}"
        return summary
    if isinstance(error, (TimeoutError, asyncio.TimeoutError)):
        return f"{provider} request timed out"
    return f"{provider} request failed ({type(error).__name__})"


def _get_client(api_key: str):
    global _client, _client_key
    if _client is None or _client_key != api_key:
        _client = genai.Client(
            api_key=api_key,
            http_options=genai_types.HttpOptions(timeout=12_000),  # 30s timeout to prevent premature 504 deadline expired
        )
        _client_key = api_key
    return _client


def _get_active_provider() -> str:
    selected_provider = settings.LLM_PROVIDER
    if selected_provider == "ollama":
        return "ollama" if settings.OLLAMA_BASE_URL else "unavailable"
    if selected_provider == "gemini":
        return "gemini" if settings.GEMINI_API_KEY and _gemini_available else "unavailable"
    if selected_provider == "openrouter_free":
        model_is_free = settings.OPENROUTER_MODEL == "openrouter/free" or settings.OPENROUTER_MODEL.endswith(":free")
        return "openrouter_free" if settings.OPENROUTER_API_KEY and model_is_free else "unavailable"
    if selected_provider == "groq_free":
        return "groq_free" if settings.GROQ_API_KEY else "unavailable"
    if selected_provider == "auto":
        if settings.GROQ_API_KEY:
            return "groq_free"
        if settings.OPENROUTER_API_KEY and (
            settings.OPENROUTER_MODEL == "openrouter/free"
            or settings.OPENROUTER_MODEL.endswith(":free")
        ):
            return "openrouter_free"
        if settings.GEMINI_API_KEY and _gemini_available:
            return "gemini"
        if settings.OLLAMA_BASE_URL:
            return "ollama"
        return "unavailable"
    if settings.GEMINI_API_KEY and _gemini_available:
        return "gemini"
    if settings.OPENROUTER_API_KEY:
        return "openrouter"
    return "unavailable"


async def _call_ollama(
    prompt: str,
    system_prompt: str,
    model: Optional[str],
    temperature: float,
    max_output_tokens: int,
    *,
    timeout_seconds: Optional[float] = None,
) -> str:
    if not settings.OLLAMA_BASE_URL:
        raise LLMProvidersUnavailable("Ollama is not configured for local fallback.")

    selected_model = settings.OLLAMA_MODEL or model or "qwen2.5-coder:3b"
    attempt = record_llm_attempt("ollama", selected_model)
    timeout = timeout_seconds or max(1.0, settings.OLLAMA_TIMEOUT_SECONDS)
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.post(
                f"{settings.OLLAMA_BASE_URL}/api/chat",
                json={
                    "model": selected_model,
                    "stream": False,
                    "keep_alive": "10m",
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": prompt},
                    ],
                    "options": {
                        "temperature": temperature,
                        "num_predict": max_output_tokens,
                    },
                },
            )
            response.raise_for_status()
            content = response.json().get("message", {}).get("content", "")
        if not isinstance(content, str) or not content.strip():
            raise RuntimeError("Ollama returned an empty response")
        complete_llm_attempt(attempt, succeeded=True)
        return content
    except Exception as error:
        complete_llm_attempt(attempt, succeeded=False)
        logger.warning("Local Ollama request failed (model=%s): %s", selected_model, type(error).__name__)
        raise LLMProvidersUnavailable(
            f"Local Ollama provider failed for model {selected_model}."
        ) from error


async def call_llm(
    prompt: str,
    system_prompt: str = "You are an expert AI agent in the TrustRAG consensus framework.",
    model: Optional[str] = None,
    temperature: float = 0.2,
    api_key_override: Optional[str] = None,
    max_output_tokens: int = 1024,
    response_format: Optional[dict[str, Any]] = None,
) -> str:
    if settings.LLM_PROVIDER == "ollama":
        return await _call_ollama(
            prompt,
            system_prompt,
            model,
            temperature,
            max_output_tokens,
            timeout_seconds=max(1.0, settings.OLLAMA_TIMEOUT_SECONDS),
        )

    if settings.LLM_PROVIDER == "groq_free":
        if not settings.GROQ_API_KEY:
            raise LLMProvidersUnavailable(
                "Groq free mode is selected but GROQ_API_KEY is not configured."
            )
        selected_model = settings.GROQ_MODEL
        rate_limit_retries = 0
        max_rate_limit_retries = max(0, settings.GROQ_RATE_LIMIT_RETRIES)
        timeout_retries = 0
        max_timeout_retries = max(0, settings.GROQ_TIMEOUT_RETRIES)
        while True:
            attempt = record_llm_attempt("groq", selected_model)
            try:
                async with httpx.AsyncClient(timeout=max(1.0, settings.GROQ_TIMEOUT_SECONDS)) as client:
                    request_payload = {
                        "model": selected_model,
                        "messages": [
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": prompt},
                        ],
                        "temperature": temperature,
                        "max_tokens": max_output_tokens,
                    }
                    if selected_model.startswith("qwen/qwen3.8"):
                        request_payload["reasoning_effort"] = "none"
                    if settings.LLM_SEED is not None:
                        request_payload["seed"] = int(settings.LLM_SEED)
                    if response_format is not None:
                        request_payload["response_format"] = (
                            {"type": "json_object"}
                            if settings.LLM_GROQ_JSON_OBJECT_MODE
                            else response_format
                        )

                    response = await client.post(
                        "https://api.groq.com/openai/v1/chat/completions",
                        headers={
                            "Authorization": f"Bearer {settings.GROQ_API_KEY}",
                            "Content-Type": "application/json",
                        },
                        json=request_payload,
                    )
                    response.raise_for_status()
                    response_body = response.json()
                    content = response_body.get("choices", [{}])[0].get("message", {}).get("content", "")
                    record_llm_usage(attempt, response_body.get("usage"))
                if not isinstance(content, str) or not content.strip():
                    raise RuntimeError("Groq returned an empty response")
                complete_llm_attempt(attempt, succeeded=True)
                return content
            except Exception as error:
                complete_llm_attempt(attempt, succeeded=False)
                failure_summary = _provider_error_summary("Groq", error)
                response = getattr(error, "response", None)
                is_rate_limited = _gemini_status_code(error) == 429
                retry_delay = _groq_retry_delay_seconds(response) if is_rate_limited else None
                if retry_delay is not None:
                    failure_summary += f"; retry after {retry_delay:g} seconds"
                    max_retry_delay = max(
                        0.0, settings.GROQ_RATE_LIMIT_MAX_RETRY_DELAY_SECONDS
                    )
                    if _should_retry_groq_rate_limit(
                        retry_delay,
                        retries=rate_limit_retries,
                        max_retries=max_rate_limit_retries,
                        max_delay=max_retry_delay,
                    ):
                        delay = retry_delay
                        logger.warning(
                            "Groq rate limit reached; waiting %s seconds before same-model retry %s/%s",
                            delay,
                            rate_limit_retries + 1,
                            max_rate_limit_retries,
                        )
                        await asyncio.sleep(delay)
                        rate_limit_retries += 1
                        continue
                # TransportError covers timeouts plus dropped/refused connections
                # (RemoteProtocolError, ConnectError, ReadError) that are transient.
                if isinstance(error, httpx.TransportError) and timeout_retries < max_timeout_retries:
                    timeout_retries += 1
                    logger.warning(
                        "Groq request failed in transit (%s); retrying the same model (%s/%s)",
                        type(error).__name__,
                        timeout_retries,
                        max_timeout_retries,
                    )
                    await asyncio.sleep(1)
                    continue
                if (
                    is_rate_limited
                    and settings.OLLAMA_BASE_URL
                    and not settings.LLM_STRICT_PROVIDER
                ):
                    logger.warning("Groq rate limit reached; continuing with the configured local model")
                    try:
                        return await _call_ollama(
                            prompt,
                            system_prompt,
                            model,
                            temperature,
                            max_output_tokens,
                            timeout_seconds=min(max(1.0, settings.OLLAMA_TIMEOUT_SECONDS), 45.0),
                        )
                    except LLMProvidersUnavailable:
                        failure_summary += "; local Ollama fallback failed"
                logger.warning(
                    "Groq free-tier request failed (model=%s): %s",
                    selected_model,
                    failure_summary,
                )
                raise LLMProvidersUnavailable(
                    f"{failure_summary}; model={selected_model}; no paid provider was tried."
                ) from error

    key = api_key_override or settings.GEMINI_API_KEY
    chosen_model = model or settings.GEMINI_MODEL
    if (
        not settings.LLM_STRICT_PROVIDER
        and chosen_model in {"gemini-3.8-flash", "gemini-3.5-flash", "gemini-2.5-flash"}
    ):
        chosen_model = settings.GEMINI_MODEL
    provider_failures = []
    auto_mode = settings.LLM_PROVIDER == "auto" and not settings.LLM_STRICT_PROVIDER

    def _in_cooldown(provider_name: str, credential: str) -> bool:
        if not auto_mode:
            return False
        until = _PROVIDER_COOLDOWN_UNTIL.get((provider_name, credential), 0.0)
        return time.monotonic() < until

    def _set_cooldown(provider_name: str, credential: str, seconds: float = 60.0) -> None:
        if auto_mode and credential:
            _PROVIDER_COOLDOWN_UNTIL[(provider_name, credential)] = time.monotonic() + max(5.0, min(seconds, 120.0))

    async def _try_gemini() -> Optional[str]:
        if not (key and _gemini_available):
            return None
        if _in_cooldown("gemini", key):
            provider_failures.append("Gemini skipped during cooldown.")
            return None
        client = _get_client(key)
        candidate_models = [chosen_model]
        if not settings.LLM_STRICT_PROVIDER and settings.GEMINI_MODEL not in candidate_models:
            candidate_models.append(settings.GEMINI_MODEL)

        for g_model in candidate_models:
            attempt = record_llm_attempt("gemini", g_model)
            try:
                response = await asyncio.wait_for(
                    client.aio.models.generate_content(
                        model=g_model,
                        contents=prompt,
                        config=genai_types.GenerateContentConfig(
                            system_instruction=system_prompt,
                            temperature=temperature,
                            max_output_tokens=max_output_tokens,
                        ),
                    ),
                    timeout=15.0,
                )
                if response and response.text:
                    complete_llm_attempt(attempt, succeeded=True)
                    return response.text
                complete_llm_attempt(attempt, succeeded=False)
                provider_failures.append(f"Gemini returned an empty response (model={g_model}).")
            except Exception as error:
                complete_llm_attempt(attempt, succeeded=False)
                detail = _provider_error_summary("Gemini", error)
                if isinstance(error, asyncio.TimeoutError):
                    detail = f"Gemini timed out after 15s (model={g_model})"
                response_obj = getattr(error, "response", None)
                retry_after = getattr(response_obj, "headers", {}).get("retry-after")
                code = _gemini_status_code(error)
                if code == 429 and retry_after:
                    detail += f"; retry after {retry_after} seconds"
                provider_failures.append(detail)
                logger.warning("Gemini request failed (model=%s): %s", g_model, detail)
                if code in (401, 403):
                    _set_cooldown("gemini", key, 60.0)
                    break
                if code == 404 or isinstance(error, asyncio.TimeoutError):
                    continue
                break
        return None

    async def _try_openrouter_model(or_model: str) -> Optional[str]:
        """Call OpenRouter with a specific model; return content or None."""
        attempt = record_llm_attempt("openrouter", or_model)
        try:
            headers = {
                "Authorization": f"Bearer {settings.OPENROUTER_API_KEY}",
                "X-Title": settings.OPENROUTER_APP_NAME,
            }
            if settings.OPENROUTER_SITE_URL:
                headers["HTTP-Referer"] = settings.OPENROUTER_SITE_URL
            async with httpx.AsyncClient(timeout=12.0) as client:
                resp = await client.post(
                    "https://openrouter.ai/api/v1/chat/completions",
                    headers=headers,
                    json={
                        "model": or_model,
                        "messages": [
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": prompt},
                        ],
                        "temperature": temperature,
                        "max_tokens": max_output_tokens,
                        **(
                            {"reasoning": {"effort": "low"}}
                            if settings.LLM_PROVIDER == "openrouter_free"
                            else {}
                        ),
                    },
                )
                # 402 = paid credits exhausted; signal caller to try free models
                if resp.status_code == 402:
                    complete_llm_attempt(attempt, succeeded=False)
                    provider_failures.append(
                        f"OpenRouter HTTP 402: credit limit reached for model {or_model!r}"
                    )
                    logger.warning(
                        "OpenRouter 402 for paid model %r; will retry with a :free model.", or_model
                    )
                    return None
                resp.raise_for_status()
                body = resp.json().get("choices", [{}])[0].get("message", {}).get("content", "")
                if body:
                    complete_llm_attempt(attempt, succeeded=True)
                    return body
            complete_llm_attempt(attempt, succeeded=False)
            provider_failures.append(f"OpenRouter returned an empty response (model={or_model}).")
        except Exception as e:
            complete_llm_attempt(attempt, succeeded=False)
            provider_failures.append(_provider_error_summary("OpenRouter", e))
            logger.warning("OpenRouter failed (model=%s): %s", or_model, e)
        return None

    async def _try_openrouter() -> Optional[str]:
        if not settings.OPENROUTER_API_KEY:
            return None
        if _in_cooldown("openrouter", settings.OPENROUTER_API_KEY):
            provider_failures.append("OpenRouter skipped during cooldown.")
            return None
        or_model = settings.OPENROUTER_MODEL
        if not settings.LLM_STRICT_PROVIDER and or_model in {"liquid/lfm-2.5-2.6b:free"}:
            or_model = "openrouter/free"
        if settings.LLM_PROVIDER in {"openrouter_free", "auto"} and not (
            or_model == "openrouter/free"
            or or_model.endswith(":free")
        ):
            if settings.LLM_PROVIDER == "openrouter_free":
                raise LLMProvidersUnavailable(
                    "Free-only OpenRouter mode requires model 'openrouter/free' or a model ID ending in ':free'."
                )
            provider_failures.append("OpenRouter skipped: auto mode permits only an explicitly free model.")
            return None
        result = await _try_openrouter_model(or_model)
        return result

    def _groq_candidate_models() -> list[str]:
        if settings.LLM_STRICT_PROVIDER:
            return [settings.GROQ_MODEL]
        retired = {"qwen/qwen3.8-27b"}
        candidates = []
        for candidate in (settings.GROQ_MODEL, "llama-3.1-8b-instant", "llama-3.3-70b-versatile"):
            if candidate and candidate not in retired and candidate not in candidates:
                candidates.append(candidate)
        return candidates or ["llama-3.1-8b-instant", "llama-3.3-70b-versatile"]

    async def _try_groq_free() -> Optional[str]:
        """Try active Groq models, then return control to the provider chain."""
        if not settings.GROQ_API_KEY:
            return None
        if _in_cooldown("groq", settings.GROQ_API_KEY):
            provider_failures.append("Groq skipped during cooldown.")
            return None
        for groq_model in _groq_candidate_models():
            attempt = record_llm_attempt("groq", groq_model)
            try:
                async with httpx.AsyncClient(timeout=14.0) as client:
                    request_payload = {
                        "model": groq_model,
                        "messages": [
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": prompt},
                        ],
                        "temperature": temperature,
                        "max_tokens": max_output_tokens,
                    }
                    if response_format is not None:
                        request_payload["response_format"] = (
                            {"type": "json_object"}
                            if (
                                settings.LLM_GROQ_JSON_OBJECT_MODE
                                or not groq_model.startswith("qwen/qwen3")
                            )
                            else response_format
                        )
                    resp = await client.post(
                        "https://api.groq.com/openai/v1/chat/completions",
                        headers={
                            "Authorization": f"Bearer {settings.GROQ_API_KEY}",
                            "Content-Type": "application/json",
                        },
                        json=request_payload,
                    )
                    if resp.status_code == 429:
                        complete_llm_attempt(attempt, succeeded=False)
                        retry_after = resp.headers.get("retry-after")
                        detail = f"Groq HTTP 429: rate limit reached (model={groq_model})"
                        if retry_after:
                            detail += f"; retry after {retry_after} seconds"
                        provider_failures.append(detail)
                        if settings.LLM_STRICT_PROVIDER:
                            return None
                        continue

                    if resp.status_code == 401:
                        complete_llm_attempt(attempt, succeeded=False)
                        provider_failures.append("Groq HTTP 401: API key rejected or expired")
                        _set_cooldown("groq", settings.GROQ_API_KEY, 60.0)
                        return None

                    if resp.status_code in (404, 400):
                        complete_llm_attempt(attempt, succeeded=False)
                        provider_failures.append(
                            f"Groq HTTP {resp.status_code}: model {groq_model!r} not available"
                        )
                        logger.warning("Groq model %r not available (%d); trying next.", groq_model, resp.status_code)
                        continue

                    resp.raise_for_status()
                    payload = resp.json()
                    record_llm_usage(attempt, payload.get("usage"))
                    choice = payload.get("choices", [{}])[0]
                    msg = choice.get("message", {})
                    content = msg.get("content")
                    reasoning = msg.get("reasoning")
                    body = (content or "").strip() or (reasoning or "").strip()
                    if body:
                        complete_llm_attempt(attempt, succeeded=True)
                        logger.info("Groq free-tier fallback succeeded (model=%s).", groq_model)
                        return body
                    complete_llm_attempt(attempt, succeeded=False)
                    provider_failures.append(f"Groq returned an empty response (model={groq_model}).")
            except Exception as e:
                complete_llm_attempt(attempt, succeeded=False)
                err_summary = _provider_error_summary("Groq", e)
                provider_failures.append(err_summary)
                logger.warning("Groq free-tier fallback failed (model=%s): %s", groq_model, e)
                if any(kw in err_summary for kw in ("Connect", "11001", "timed out", "Name or service")):
                    logger.warning("Network unreachable for Groq; stopping Groq fallback loop.")
                    break
        return None

    # Explicit free-only mode must never fall through to Gemini or a paid
    # OpenRouter model, even when those credentials are also configured.
    if settings.LLM_PROVIDER == "openrouter_free":
        result = await _try_openrouter()
        if result:
            return result
        detail = "; ".join(dict.fromkeys(provider_failures)) or "No free OpenRouter model responded."
        raise LLMProvidersUnavailable(detail)

    if settings.LLM_PROVIDER == "gemini":
        result = await _try_gemini()
        if result:
            return result
        detail = "; ".join(dict.fromkeys(provider_failures)) or "Gemini is not configured."
        raise LLMProvidersUnavailable(
            f"Explicit Gemini provider failed for model {chosen_model}: {detail}"
        )

    # ── Fallback Chain: Groq → OpenRouter → Gemini → Ollama ──────────────────
    # 1. Groq: Fastest (<1.5s), 14.4k free requests/day, auto 429 backoff retry
    if settings.GROQ_API_KEY:
        groq_result = await _try_groq_free()
        if groq_result:
            return groq_result

    # 2. OpenRouter: Verified free tier models (liquid/lfm, nvidia/nemotron, recursive/flint)
    if settings.OPENROUTER_API_KEY:
        or_result = await _try_openrouter()
        if or_result:
            return or_result

    # 3. Google Gemini
    if settings.GEMINI_API_KEY and _gemini_available:
        gemini_result = await _try_gemini()
        if gemini_result:
            return gemini_result

    # ── Final fallback: local Ollama ──────────────────────────────────────────
    # Reached when both Gemini (503/504) and OpenRouter (402 or other) have
    # failed.  Ollama runs entirely on the user's machine so it is immune to
    # cloud-provider outages and credit exhaustion.  We only skip it when
    # OLLAMA_BASE_URL is not set (i.e. the operator explicitly has no local
    # model server).
    if settings.OLLAMA_BASE_URL:
        logger.warning(
            "All cloud providers failed; falling back to local Ollama "
            "(model=%s). Cloud failures: %s",
            settings.OLLAMA_MODEL,
            "; ".join(dict.fromkeys(provider_failures)),
        )
        try:
            return await _call_ollama(
                prompt,
                system_prompt,
                model,
                temperature,
                max_output_tokens,
                timeout_seconds=max(1.0, settings.OLLAMA_TIMEOUT_SECONDS),
            )
        except LLMProvidersUnavailable as ollama_err:
            provider_failures.append(f"Ollama fallback: {ollama_err}")
            logger.error("Ollama fallback also failed: %s", ollama_err)
    # ─────────────────────────────────────────────────────────────────────────

    failure_details = "; ".join(dict.fromkeys(provider_failures))
    if not failure_details:
        failure_details = "No configured provider was available."
    raise LLMProvidersUnavailable(f"No LLM provider responded. {failure_details}")


def get_llm_status() -> dict:
    """Returns active LLM provider status for health check."""
    provider = _get_active_provider()
    selected_model = (
        settings.OLLAMA_MODEL if provider == "ollama" else
        settings.GROQ_MODEL if provider == "groq_free" else
        settings.OPENROUTER_MODEL if provider == "openrouter_free" else
        settings.GEMINI_MODEL if provider == "gemini" else
        settings.OPENROUTER_MODEL if provider == "openrouter" else None
    )
    return {
        "provider": provider,
        "model": selected_model,
        "selection_mode": settings.LLM_PROVIDER,
        "generation_preflight": "not_performed",
        "gemini_configured": bool(settings.GEMINI_API_KEY and _gemini_available),
        "openrouter_configured": bool(settings.OPENROUTER_API_KEY),
        "ollama_configured": bool(settings.OLLAMA_BASE_URL),
        "groq_configured": bool(settings.GROQ_API_KEY),
        "free_tier": True,
    }
