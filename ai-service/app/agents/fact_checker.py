import time
import logging
from typing import List, Dict, Any
import httpx
from ..core.llm_router import call_llm
from .schemas import Claim, ClaimVerification, parse_verifications, validate_verification_ids

logger = logging.getLogger("trustrag.agent.fact_checker")

SYSTEM_PROMPT = """You are Agent B (Independent Fact-Checker & Verifier) in TrustRAG.
Your job:
1. Examine each claim provided by Agent A against ALL supplied document passages.
2. Label every claim as supported, contradicted, or insufficient.
3. If any passage contradicts the claim (conflicting dates, numbers, names, or outcomes), label it contradicted even if another passage supports it.
4. Cite only the chunk IDs that actually support or contradict the claim.
5. Do not use general model knowledge as evidence. External search results are a
   separately labelled cross-check and never replace selected-document evidence.

CRITICAL: You must return valid raw JSON only. Do not output reasoning, explanation, or conversational text.
Start your response with '{' and end with '}'.

Exact JSON shape:
{"verifications":[{"claim_id":"claim-1","label":"supported","evidence_ids":["chunk-id"],"confidence":0.9}]}
"""

VERIFICATIONS_RESPONSE_FORMAT = {
    "type": "json_schema",
    "json_schema": {
        "name": "claim_verifications",
        "strict": True,
        "schema": {
            "type": "object",
            "properties": {
                "verifications": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "claim_id": {"type": "string"},
                            "label": {
                                "type": "string",
                                "enum": ["supported", "contradicted", "insufficient"],
                            },
                            "evidence_ids": {"type": "array", "items": {"type": "string"}},
                            "confidence": {"type": "number"},
                        },
                        "required": ["claim_id", "label", "evidence_ids", "confidence"],
                        "additionalProperties": False,
                    },
                }
            },
            "required": ["verifications"],
            "additionalProperties": False,
        },
    },
}

async def _verify_externally(
    query: str, tavily_key: str
) -> tuple[List[Dict[str, str]], Dict[str, Any]]:
    telemetry = {
        "requested": bool(tavily_key),
        "attempted": False,
        "succeeded": False,
        "result_count": 0,
        "latency_ms": 0,
    }
    if not tavily_key:
        return [], telemetry

    telemetry["attempted"] = True
    started = time.perf_counter()
    try:
        async with httpx.AsyncClient(timeout=6.0) as client:
            response = await client.post(
                "https://api.tavily.com/search",
                json={
                    "api_key": tavily_key,
                    "query": query,
                    "max_results": 3,
                    "include_answer": False,
                },
            )
            response.raise_for_status()
            payload = response.json()
            sources = [
                {
                    "title": item.get("title", ""),
                    "url": item.get("url", ""),
                    "content": item.get("content", ""),
                }
                for item in payload.get("results", [])
                if item.get("url")
            ]
            telemetry["succeeded"] = True
            telemetry["result_count"] = len(sources)
            return sources, telemetry
    except (httpx.HTTPError, ValueError) as exc:
        logger.warning("External verification unavailable: %s", exc)
        return [], telemetry
    finally:
        telemetry["latency_ms"] = max(0, round((time.perf_counter() - started) * 1000))

async def run_fact_checker(
    query: str,
    researcher_output: Dict[str, Any],
    model: str = "gemini-3.5-flash",
    api_key: str = "",
    tavily_key: str = "",
    context_chunks: List[Dict[str, Any]] | None = None,
) -> Dict[str, Any]:
    start_time = time.time()

    claims = researcher_output.get("claim_propositions", [])
    raw_text = researcher_output.get("raw_output", "")
    external_sources, external_search = await _verify_externally(query, tavily_key)
    external_context = "\n".join(
        f"- {source['title']} ({source['url']}): {source['content']}"
        for source in external_sources
    ) or "No external sources were requested."
    document_context = "\n\n".join(
        f"[{chunk.get('chunk_id', 'unknown')}]: {chunk.get('text', '')}"
        for chunk in (context_chunks or [])
    ) or "No selected-document evidence was retrieved."

    user_prompt = f"""Query: {query}
Researcher Claims: {claims}
Researcher Synthesis:
{raw_text}

Selected-document evidence:
{document_context}

Verify every claim using its claim ID and the retrieved evidence references provided by Agent A."""
    user_prompt += f"\n\nExternal verification context (use only as a cross-check; do not treat it as user-document evidence):\n{external_context}"

    llm_output = await call_llm(
        prompt=user_prompt,
        system_prompt=SYSTEM_PROMPT,
        model=model,
        api_key_override=api_key,
        temperature=0.1,
        max_output_tokens=1024,
        response_format=VERIFICATIONS_RESPONSE_FORMAT,
    )

    latency_ms = int((time.time() - start_time) * 1000)

    verifications: List[ClaimVerification] = []
    parse_error = ""
    known_claims = [Claim.model_validate(claim) for claim in researcher_output.get("claims", [])]
    retrieved_evidence_ids = {
        str(chunk["chunk_id"])
        for chunk in (context_chunks or [])
        if chunk.get("chunk_id")
    }
    try:
        verifications = parse_verifications(llm_output)
        validate_verification_ids(known_claims, verifications, retrieved_evidence_ids)
    except (TypeError, ValueError) as exc:
        parse_error = str(exc)
        verifications = []
        logger.warning("Fact-checker parsing failed (%s); leaving claims insufficient", exc)

    # A malformed or incomplete verifier response is not evidence. Keep every
    # omitted claim explicitly insufficient and never invent a citation.
    verification_by_claim = {item.claim_id: item for item in verifications}
    for claim in known_claims:
        verification_by_claim.setdefault(
            claim.claim_id,
            ClaimVerification(
                claim_id=claim.claim_id,
                label="insufficient",
                evidence_ids=[],
                confidence=0.0,
            ),
        )
    verifications = list(verification_by_claim.values())

    verification_confidence = (
        sum(item.confidence for item in verifications) / len(verifications)
        if verifications
        else 0.0
    )

    return {
        "agent_name": "fact_checker",
        "agent_role": "External Knowledge & Ground Truth Verifier",
        "model_used": model,
        "claim_propositions": [],
        "verifications": [item.model_dump() for item in verifications],
        "raw_output": llm_output,
        "confidence": verification_confidence,
        "parse_error": parse_error or None,
        "latency_ms": latency_ms,
        "external_search": external_search,
        "sources_cited": researcher_output.get("sources_cited", []) + [
            {"source_type": "tavily", **source} for source in external_sources
        ]
    }
