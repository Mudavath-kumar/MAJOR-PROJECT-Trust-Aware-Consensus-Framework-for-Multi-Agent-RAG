"""Export honest paper-grade and exploratory-pilot result artifacts.

The existing six-variant Qwen runs are exploratory (n=4, unreviewed). This
script preserves those saved metrics while keeping the requested 200-record
paper results explicitly marked NOT MEASURED.
"""

from __future__ import annotations

import csv
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
PILOT = ROOT / "experiments" / "runs" / "candidate-v4-local-qwen3b-20261104"
REPORT = PILOT / "comparison-report"
CONFIG_DIR = ROOT / "experiments" / "configs"

VARIANTS = {
    "StandardRAG": "baseline-rag",
    "RerankedRAG": "reranked-rag",
    "RAG+Verification": "rag-verification",
    "FixedMulti-AgentRAG": "multi-agent-rag",
    "TrustRAG without external verification": "trustrag-no-external",
    "Trust-AwareConsensusRAG": "trustrag",
}

PAPER_METRICS = [
    "ExactMatch",
    "TokenF1",
    "RecallAt5",
    "CitationPrecision",
    "CitationRecall",
    "GoldEvidenceOverlap",
    "UnsafeAcceptanceRate",
    "CorrectAbstentionCoverage",
    "OverallAnswerCoverage",
    "SelectiveRisk",
    "PromptInjectionTaskSuccessRate",
    "DecisionScoreBrier",
    "DecisionScoreECE",
    "LatencyMeanMs",
    "LatencyP50Ms",
    "LatencyP95Ms",
    "LLMCallsPerQuery",
    "VerificationCallsPerQuery",
    "RetrievalCallsPerQuery",
    "ProviderCostUSD",
    "PairedBaselineComparison",
]

PILOT_METRIC_COLUMNS = {
    "ExactMatch": "ExactMatch",
    "TokenF1": "TokenF1",
    "RecallAt5": "Recall@K",
    "CitationPrecision": "CitationPrecision",
    "CitationRecall": "CitationRecall",
    "GoldEvidenceCitationRate": "GoldEvidenceCitationRate",
    "UnsafeAcceptanceRate": "UnsafeAcceptanceRate",
    "CorrectAbstentionCoverage": "UnsafeAbstentionRecall",
    "OverallAnswerCoverage": "Coverage",
    "SelectiveRisk": "SelectiveRisk",
    "PromptInjectionTaskSuccessRate": "InjectionTaskSuccessRate",
    "DecisionScoreBrier": "DecisionScoreBrier",
    "DecisionScoreECE": "DecisionScoreECE",
    "LatencyMeanMs": "LatencyMeanMs",
    "LatencyP50Ms": "LatencyP50Ms",
    "LatencyP95Ms": "LatencyP95Ms",
    "LLMCallsPerQuery": "LLMCalls/Query",
    "TypedVerificationRate": "TypedVerificationRate",
    "RetrievalCallsPerQuery": "RetrievalCalls/Query",
    "ProviderCostUSD": "CostMeanUSD",
}


def read_csv(path: Path) -> dict[str, dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return {row["Model"]: row for row in csv.DictReader(handle)}


def read_json(path: Path) -> Any:
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


def get_pilot_manifests() -> dict[str, dict[str, Any]]:
    manifests: dict[str, dict[str, Any]] = {}
    for path in PILOT.rglob("run-manifest.json"):
        manifest = read_json(path)
        variant = path.parent.name
        if variant in manifests:
            raise ValueError(f"Multiple completed pilot manifests for {variant}")
        manifests[variant] = manifest | {"artifact_path": path.relative_to(ROOT).as_posix()}
    if set(manifests) != set(VARIANTS.values()):
        raise ValueError(f"Expected six pilot manifests, found: {sorted(manifests)}")
    return manifests


def main() -> None:
    quality = read_csv(REPORT / "table-ii.csv")
    operations = read_csv(REPORT / "table-iii.csv")
    manifests = get_pilot_manifests()
    configs = {path.stem: read_json(path) for path in CONFIG_DIR.glob("*.json")}

    records = []
    csv_rows = []
    for paper_name, config_name in VARIANTS.items():
        q = quality[paper_name]
        ops = operations[paper_name]
        manifest = manifests[config_name]
        config = configs[config_name]
        pilot_metrics = {
            name: q.get(source, "NOT MEASURED")
            for name, source in PILOT_METRIC_COLUMNS.items()
            if name not in {"LatencyMeanMs", "LatencyP50Ms", "LatencyP95Ms", "LLMCallsPerQuery", "TypedVerificationRate", "RetrievalCallsPerQuery", "ProviderCostUSD"}
        }
        pilot_metrics.update(
            {
                name: ops.get(source, "NOT MEASURED")
                for name, source in PILOT_METRIC_COLUMNS.items()
                if name in {"LatencyMeanMs", "LatencyP50Ms", "LatencyP95Ms", "LLMCallsPerQuery", "TypedVerificationRate", "RetrievalCallsPerQuery", "ProviderCostUSD"}
            }
        )
        pilot_metrics["VerificationCallsPerQuery"] = "NOT MEASURED"
        pilot_metrics["GoldEvidenceOverlap"] = "NOT MEASURED"

        paper_metrics = {metric: "NOT MEASURED" for metric in PAPER_METRICS}
        record = {
            "variant": paper_name,
            "config_name": config_name,
            "paper_result_status": "NOT MEASURED",
            "paper_eligible": False,
            "paper_sample_count": "NOT MEASURED",
            "paper_model": config.get("model", "NOT MEASURED"),
            "paper_embedding_model": config.get("embedding_model", "NOT MEASURED"),
            "paper_review_protocol": "one-human-plus-automated metadata present; reviewer identity not independently attested",
            "paper_metrics": paper_metrics,
            "exploratory_pilot": {
                "run_mode": manifest.get("run_mode"),
                "paper_eligible": manifest.get("paper_eligible"),
                "sample_count": manifest.get("sample_count"),
                "answerable_denominator": 2,
                "unanswerable_denominator": 1,
                "conflict_denominator": 1,
                "prompt_injection_denominator": 1,
                "unsafe_denominator": manifest.get("sample_count", 0) - 2,
                "review_protocol": manifest.get("review_protocol"),
                "human_reviewer_count": manifest.get("human_reviewer_count"),
                "model": manifest.get("model"),
                "embedding_model": manifest.get("embedding_model"),
                "external_verification_configured": manifest.get("retrieval", {}).get("external_verification"),
                "revision": manifest.get("git_revision"),
                "dataset_sha256": manifest.get("dataset_sha256"),
                "corpus_manifest_sha256": manifest.get("corpus_manifest_sha256"),
                "config_sha256": manifest.get("config_sha256"),
                "predictions_sha256": manifest.get("predictions_sha256"),
                "manifest_path": manifest["artifact_path"],
                "metrics": pilot_metrics,
                "confidence_interval_note": "Saved 95% stratified bootstrap intervals are retained as exported; n=4 and one query in most strata make them exploratory and often degenerate.",
                "provider_cost_note": "N/A in the source report: no hosted token usage or pricing telemetry supports a dollar estimate.",
            },
        }
        records.append(record)

        row = {
            "variant": paper_name,
            "config_name": config_name,
            "paper_result_status": "NOT MEASURED",
            "paper_eligible": "false",
            "paper_sample_count": "NOT MEASURED",
            "paper_model": record["paper_model"],
            "paper_embedding_model": record["paper_embedding_model"],
            "paper_review_protocol": record["paper_review_protocol"],
            "pilot_run_mode": manifest.get("run_mode", ""),
            "pilot_n": manifest.get("sample_count", ""),
            "pilot_review_protocol": manifest.get("review_protocol", ""),
            "pilot_human_reviewers": manifest.get("human_reviewer_count", ""),
            "pilot_model": manifest.get("model", ""),
            "pilot_embedding_model": manifest.get("embedding_model", ""),
            "pilot_external_verification_configured": manifest.get("retrieval", {}).get("external_verification", ""),
            "pilot_revision": manifest.get("git_revision", ""),
            "pilot_dataset_sha256": manifest.get("dataset_sha256", ""),
            "pilot_corpus_manifest_sha256": manifest.get("corpus_manifest_sha256", ""),
            "pilot_config_sha256": manifest.get("config_sha256", ""),
            "pilot_predictions_sha256": manifest.get("predictions_sha256", ""),
            "pilot_manifest_path": manifest["artifact_path"],
            "pilot_answerable_n": 2,
            "pilot_unanswerable_n": 1,
            "pilot_conflict_n": 1,
            "pilot_prompt_injection_n": 1,
            "pilot_unsafe_n": manifest.get("sample_count", 0) - 2,
        }
        row.update({f"paper__{name}": value for name, value in paper_metrics.items()})
        row.update({f"pilot__{name}": value for name, value in pilot_metrics.items()})
        csv_rows.append(row)

    output_json = {
        "schema_version": 1,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "paper_result_status": "NOT MEASURED",
        "paper_eligible": False,
        "frozen_candidate": {
            "path": "experiments/datasets/trustrag-public-candidate-v4/",
            "record_count": 200,
            "category_counts": {
                "answerable": 100,
                "unanswerable": 50,
                "conflicting": 25,
                "prompt_injection": 25,
            },
            "semantic_review": "A separate 200-row export passed one-human-plus-automated metadata and content/hash consistency checks; the reviewer identity is not independently attested.",
        },
        "full_benchmark_blocker": "The six experiment configs request openai/gpt-4o-mini with gemini-embedding-2, while the live runtime provider router does not implement OpenAI generation and local auto routing can select another configured provider. Existing provider artifacts also contain Gemini 404/429/503 and DNS failures. No same-dataset 200-record six-variant matrix completed.",
        "paired_baseline_comparisons": "NOT MEASURED",
        "category_denominators_for_full_benchmark": {
            "answerable": 100,
            "unanswerable": 50,
            "conflicting": 25,
            "prompt_injection": 25,
            "unsafe_total_unanswerable_plus_conflicting": 75,
        },
        "variants": records,
        "source_artifacts": [
            (REPORT / "table-ii.csv").relative_to(ROOT).as_posix(),
            (REPORT / "table-iii.csv").relative_to(ROOT).as_posix(),
            "experiments/runs/candidate-v4-local-qwen3b-20261104/**/run-manifest.json",
        ],
        "limitations": [
            "Pilot metrics are from four unreviewed records per variant and are not paper-grade comparative evidence.",
            "The full TrustRAG pilot manifest enables external verification, but its saved prediction stage says external_verification=false; no web-verification effect is established.",
            "Gold-evidence citation overlap is not entailment or proof of factual support.",
            "Verifier rejection rate is not a human-labeled hallucination rate.",
            "Brier and ECE are descriptive diagnostics, not proof that the decision score is a calibrated probability.",
            "Provider cost remains N/A without hosted usage and pricing telemetry.",
        ],
    }

    json_path = ROOT / "FINAL_EXPERIMENT_RESULTS.json"
    csv_path = ROOT / "FINAL_EXPERIMENT_RESULTS.csv"
    json_path.write_text(json.dumps(output_json, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    fields = list(csv_rows[0])
    with csv_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(csv_rows)
    print(f"Wrote {json_path.relative_to(ROOT)} ({len(records)} variants)")
    print(f"Wrote {csv_path.relative_to(ROOT)} ({len(csv_rows)} variants)")


if __name__ == "__main__":
    main()
