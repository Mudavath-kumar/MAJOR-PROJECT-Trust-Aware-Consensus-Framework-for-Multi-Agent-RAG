import json
import re
from typing import Any, Literal, Sequence

from pydantic import BaseModel, ConfigDict, Field, field_validator


DecisionStatus = Literal["answer", "partial", "abstain"]
ClaimLabel = Literal["supported", "contradicted", "insufficient"]
RiskLevel = Literal["low", "medium", "high"]


def _clean_ids(value: Sequence[str]) -> list[str]:
    cleaned = [item.strip() for item in value if isinstance(item, str) and item.strip()]
    return list(dict.fromkeys(cleaned))


class Claim(BaseModel):
    model_config = ConfigDict(extra="forbid")

    claim_id: str = Field(min_length=1)
    text: str = Field(min_length=1)
    evidence_ids: list[str] = Field(default_factory=list)

    @field_validator("claim_id", "text", mode="before")
    @classmethod
    def strip_required_text(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value

    @field_validator("evidence_ids", mode="before")
    @classmethod
    def normalize_evidence_ids(cls, value: object) -> list[str]:
        if not isinstance(value, (list, tuple)):
            raise ValueError("evidence_ids must be a list")
        return _clean_ids(value)


class ClaimVerification(BaseModel):
    model_config = ConfigDict(extra="forbid")

    claim_id: str = Field(min_length=1)
    label: ClaimLabel
    evidence_ids: list[str] = Field(default_factory=list)
    confidence: float = Field(ge=0.0, le=1.0)

    @field_validator("claim_id", mode="before")
    @classmethod
    def strip_claim_id(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value

    @field_validator("evidence_ids", mode="before")
    @classmethod
    def normalize_evidence_ids(cls, value: object) -> list[str]:
        if not isinstance(value, (list, tuple)):
            raise ValueError("evidence_ids must be a list")
        return _clean_ids(value)


class CriticResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    risk: RiskLevel
    unsupported_claim_ids: list[str] = Field(default_factory=list)
    confidence: float = Field(ge=0.0, le=1.0)

    @field_validator("unsupported_claim_ids", mode="before")
    @classmethod
    def normalize_claim_ids(cls, value: object) -> list[str]:
        if not isinstance(value, (list, tuple)):
            raise ValueError("unsupported_claim_ids must be a list")
        return _clean_ids(value)


class DecisionResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: DecisionStatus
    decision_score: float = Field(ge=0.0, le=1.0)
    abstention_reason: str | None = None


def validate_verification_ids(
    claims: Sequence[Claim],
    verifications: Sequence[ClaimVerification],
    allowed_evidence_ids: set[str] | None = None,
) -> None:
    """Validate claim and evidence references, allowing only unique ID suffixes.

    Some models omit the document prefix from a chunk ID. A suffix is safe to
    canonicalize only when it identifies exactly one retrieved chunk. Unknown,
    ambiguous, or unsupported references fail closed instead of being dropped
    or replaced with an arbitrary citation.
    """
    claim_ids = {claim.claim_id for claim in claims}
    for verification in verifications:
        if verification.claim_id not in claim_ids:
            raise ValueError(f"Unknown claim ID: {verification.claim_id}")

    if allowed_evidence_ids is None:
        if any(item.label == "supported" and not item.evidence_ids for item in verifications):
            raise ValueError("Supported verifications require evidence IDs")
        return

    def normalize(value: str) -> str:
        return re.sub(r"[^a-z0-9]", "", value.lower())

    for verification in verifications:
        canonical_ids: list[str] = []
        for evidence_id in verification.evidence_ids:
            if evidence_id in allowed_evidence_ids:
                canonical_ids.append(evidence_id)
                continue
            normalized = normalize(evidence_id)
            matches = [
                allowed_id
                for allowed_id in allowed_evidence_ids
                if normalized and normalize(allowed_id).endswith(normalized)
            ]
            if len(matches) != 1:
                raise ValueError(f"Unknown or ambiguous evidence ID: {evidence_id}")
            canonical_ids.append(matches[0])

        verification.evidence_ids = list(dict.fromkeys(canonical_ids))
        if verification.label == "supported" and not verification.evidence_ids:
            raise ValueError(
                f"Supported verifications require evidence IDs: {verification.claim_id}"
            )


def _decode_json_object(raw_output: str) -> dict[str, Any]:
    if not isinstance(raw_output, str) or not raw_output.strip():
        raise ValueError("Agent output must contain JSON")

    candidate = raw_output.strip()
    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", candidate, flags=re.IGNORECASE | re.DOTALL)
    if fenced:
        candidate = fenced.group(1)
    else:
        start = candidate.find("{")
        end = candidate.rfind("}")
        if start < 0 or end <= start:
            raise ValueError("Agent output must contain JSON")
        candidate = candidate[start : end + 1]

    try:
        payload = json.loads(candidate)
    except json.JSONDecodeError as exc:
        raise ValueError("Agent output contains invalid JSON") from exc
    if not isinstance(payload, dict):
        raise ValueError("Agent output JSON must be an object")
    return payload


def parse_claims(raw_output: str) -> list[Claim]:
    payload = _decode_json_object(raw_output)
    raw_claims = payload.get("claims")
    if not isinstance(raw_claims, list):
        raise ValueError("Agent output JSON must contain a claims list")
    return [Claim.model_validate(item) for item in raw_claims]


def parse_verifications(raw_output: str) -> list[ClaimVerification]:
    payload = _decode_json_object(raw_output)
    raw_verifications = payload.get("verifications")
    if not isinstance(raw_verifications, list):
        raise ValueError("Agent output JSON must contain a verifications list")
    return [ClaimVerification.model_validate(item) for item in raw_verifications]


def parse_critic_result(raw_output: str) -> CriticResult:
    payload = _decode_json_object(raw_output)
    raw_critic = payload.get("critic")
    if isinstance(raw_critic, dict):
        payload = raw_critic
    return CriticResult.model_validate(payload)
