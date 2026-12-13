"""Run the six configured variants on a fixed, stratified 40-record sample.

This is an exploratory comparison, not a replacement for the 200-record paper
matrix. It uses the configured Groq model and Tavily only when the caller has
explicitly set the runtime provider to ``groq_free``.
"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import hashlib
import json
import os
from pathlib import Path
import random
import shutil
import sys
from typing import Any, Iterable

from .corpus import load_corpus_manifest
from .report import render_comparison_report
from .run_benchmark import _augment_manifest, run_benchmark
from .run_matrix import (
    CONFIG_DIR,
    LOCAL_MINILM_MODEL,
    LOCAL_MINILM_REVISION,
    VARIANT_CONFIGS,
    _load_local_minilm_embedder,
)
from .runner import (
    load_and_validate_config,
    load_jsonl,
    review_protocol_metadata,
    run_experiment,
    validate_dataset_records,
)

SAMPLE_COUNTS = {
    "answerable": 20,
    "unanswerable": 10,
    "conflicting": 5,
    "prompt_injection": 5,
}
SAMPLE_SEED = 42
EXPECTED_PROVIDER = "groq"
DEFAULT_DATASET = Path("experiments/datasets/trustrag-v4-reviewed-paper.jsonl")
DEFAULT_CORPUS_MANIFEST = Path(
    "experiments/datasets/trustrag-public-candidate-v4/trustrag-v1.manifest.json"
)


def select_stratified_records(
    records: Iterable[dict[str, Any]], *, seed: int = SAMPLE_SEED
) -> list[dict[str, Any]]:
    """Select a reproducible sample with the source dataset's stratum ratios."""
    rows = list(records)
    identifiers = [str(row.get("id", "")).strip() for row in rows]
    if any(not identifier for identifier in identifiers):
        raise ValueError("every dataset record must have a non-empty id")
    if len(set(identifiers)) != len(identifiers):
        raise ValueError("dataset record ids must be unique")

    by_type: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        answer_type = str(row.get("answer_type", ""))
        if answer_type not in SAMPLE_COUNTS:
            raise ValueError(f"unknown answer_type in sample source: {answer_type!r}")
        by_type[answer_type].append(row)

    rng = random.Random(seed)
    selected_ids: set[str] = set()
    for answer_type, needed in SAMPLE_COUNTS.items():
        available = by_type.get(answer_type, [])
        if len(available) < needed:
            raise ValueError(
                f"not enough {answer_type} records: need {needed}, found {len(available)}"
            )
        selected_ids.update(str(row["id"]) for row in rng.sample(available, needed))

    # Preserve the frozen source order for stable JSONL and review diffs.
    selected = [row for row in rows if str(row["id"]) in selected_ids]
    if Counter(str(row["answer_type"]) for row in selected) != Counter(SAMPLE_COUNTS):
        raise RuntimeError("stratified sample did not preserve the requested composition")
    return selected


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _load_prediction_prefix(
    path: str | Path,
    expected_ids: list[str],
    *,
    expected_provider_model: str,
) -> list[dict[str, Any]]:
    """Load a checkpoint only when it is an exact prefix of the frozen sample."""
    path = Path(path)
    predictions: list[dict[str, Any]] = []
    if not path.is_file():
        return predictions
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            prediction = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(f"checkpoint {path} has invalid JSON on line {line_number}") from exc
        if not isinstance(prediction, dict):
            raise ValueError(f"checkpoint {path} has a non-object on line {line_number}")
        predictions.append(prediction)

    actual_ids = [str(prediction.get("id", "")) for prediction in predictions]
    if actual_ids != expected_ids[: len(actual_ids)]:
        raise ValueError(f"checkpoint {path} is not an ordered prefix of the frozen sample")
    for prediction in predictions:
        attempts = prediction.get("llm_attempts", [])
        if not isinstance(attempts, list):
            raise ValueError(f"checkpoint {path} has invalid LLM-attempt telemetry")
        for attempt in attempts:
            if not isinstance(attempt, dict):
                raise ValueError(f"checkpoint {path} has invalid LLM-attempt telemetry")
            if attempt.get("succeeded") is True:
                identity = f"{attempt.get('provider', '')}/{attempt.get('model', '')}"
                if identity != expected_provider_model:
                    raise ValueError(
                        f"checkpoint {path} contains a successful call from unexpected {identity}"
                    )
    return predictions


def _collect_variant_predictions(
    variant_dir: Path,
    expected_ids: list[str],
    *,
    expected_provider_model: str,
) -> list[dict[str, Any]]:
    """Join the original checkpoint and non-overlapping continuation attempts."""
    predictions: list[dict[str, Any]] = []
    final_path = variant_dir / "predictions-input.jsonl"
    partial_path = variant_dir / "predictions-input.partial.jsonl"
    if final_path.is_file():
        predictions = _load_prediction_prefix(
            final_path,
            expected_ids,
            expected_provider_model=expected_provider_model,
        )
        if partial_path.is_file():
            partial = _load_prediction_prefix(
                partial_path,
                expected_ids,
                expected_provider_model=expected_provider_model,
            )
            if predictions[: len(partial)] != partial:
                raise ValueError(f"checkpoint {variant_dir} final output conflicts with its partial output")
        return predictions

    base_paths = [partial_path] if partial_path.is_file() else []
    paths = list(base_paths)
    resume_root = variant_dir / "resume-attempts"
    if resume_root.is_dir():
        for attempt_dir in sorted(path for path in resume_root.iterdir() if path.is_dir()):
            attempt_run_dir = attempt_dir / "run" if (attempt_dir / "run").is_dir() else attempt_dir
            attempt_paths = [
                path
                for path in (
                    attempt_run_dir / "predictions-input.jsonl",
                    attempt_run_dir / "predictions-input.partial.jsonl",
                )
                if path.is_file()
            ]
            if len(attempt_paths) > 1:
                raise ValueError(f"checkpoint {attempt_dir} has both complete and partial predictions")
            paths.extend(attempt_paths)

    for path in paths:
        remaining_ids = expected_ids[len(predictions) :]
        segment = _load_prediction_prefix(
            path,
            remaining_ids,
            expected_provider_model=expected_provider_model,
        )
        predictions.extend(segment)
    if len(predictions) > len(expected_ids):
        raise ValueError(f"checkpoint {variant_dir} exceeds the frozen sample size")
    return predictions


def _finalize_resumed_variant(
    variant_dir: Path,
    config_path: Path,
    dataset_path: Path,
    manifest_path: Path,
    predictions: list[dict[str, Any]],
) -> None:
    predictions_path = variant_dir / "predictions-input.jsonl"
    predictions_path.write_text(
        "".join(json.dumps(row, sort_keys=True, ensure_ascii=False) + "\n" for row in predictions),
        encoding="utf-8",
        newline="\n",
    )
    run_experiment(config_path, dataset_path, predictions_path, variant_dir)
    _augment_manifest(
        variant_dir,
        manifest_path,
        paper_mode=False,
        raw_outputs_retained=True,
    )


def run_sampled_matrix(
    dataset_path: str | Path,
    corpus_manifest_path: str | Path,
    output_dir: str | Path,
    *,
    resume: bool = False,
) -> Path | None:
    """Run all six variants and render a paired report only for six valid runs."""
    output = Path(output_dir)
    if output.exists() and not output.is_dir():
        raise FileExistsError(f"output path is not a directory: {output}")
    output_has_state = output.exists() and any(output.iterdir())
    if output_has_state and not resume:
        raise FileExistsError(f"output path is not a new or empty directory: {output}")

    # Prevent automatic mode from routing benchmark text to another provider.
    if os.environ.get("LLM_PROVIDER", "").strip().lower() != "groq_free":
        raise RuntimeError("set LLM_PROVIDER=groq_free before running; provider fallback is disabled")

    service_path = str(Path(__file__).resolve().parents[1] / "ai-service")
    if service_path not in sys.path:
        sys.path.insert(0, service_path)
    from app.core.config import settings

    # This matrix must stop on Groq failures instead of silently changing models.
    settings.LLM_STRICT_PROVIDER = True
    # Avoid intermittent Groq strict-schema 400s; each agent still validates
    # the returned object against its local Pydantic or shape contract.
    settings.LLM_GROQ_JSON_OBJECT_MODE = True
    # Retry short token windows once, but checkpoint instead of holding a
    # Windows command session open through longer provider reset windows.
    settings.GROQ_RATE_LIMIT_RETRIES = 1
    settings.GROQ_RATE_LIMIT_MAX_RETRY_DELAY_SECONDS = 60.0

    if settings.LLM_PROVIDER != "groq_free" or not settings.GROQ_API_KEY:
        raise RuntimeError("Groq free mode is not configured in this process")

    source_path = Path(dataset_path)
    source_bytes = source_path.read_bytes()
    source_rows = load_jsonl(source_path)
    selected = select_stratified_records(source_rows)
    source_manifest_path = Path(corpus_manifest_path)
    corpus_manifest = load_corpus_manifest(source_manifest_path)
    review = review_protocol_metadata(selected, require_approved=True)
    if review["review_protocol"] != "one-human-plus-automated":
        raise ValueError("sample must retain the recorded one-human-plus-automated review protocol")
    validate_dataset_records(selected, paper_mode=False, manifest=corpus_manifest)

    configs: list[tuple[str, Path, dict[str, Any]]] = []
    for variant in VARIANT_CONFIGS:
        config_path = CONFIG_DIR / f"{variant}.json"
        config = load_and_validate_config(config_path)
        if config.get("name") != variant:
            raise ValueError(f"variant config name does not match its filename: {variant}")
        if config.get("generation_provider") != EXPECTED_PROVIDER:
            raise ValueError(f"variant {variant} does not declare Groq as its provider")
        configs.append((variant, config_path, config))

    shared_fields = ("dataset_version", "generation_provider", "model", "embedding_model", "temperature", "seed")
    for field in shared_fields:
        if len({config.get(field) for _, _, config in configs}) != 1:
            raise ValueError(f"sampled variants must share {field}")
    if configs[0][2].get("embedding_model") != LOCAL_MINILM_MODEL:
        raise ValueError("the sampled matrix expects the pinned local MiniLM embedding model")
    if settings.GROQ_MODEL != configs[0][2].get("model"):
        raise ValueError("runtime Groq model does not match the six variant configs")
    settings.LLM_SEED = int(configs[0][2]["seed"])
    if not settings.TAVILY_API_KEY:
        raise RuntimeError("the full TrustRAG variant requires its configured Tavily key")
    if not any(config["retrieval"].get("external_verification") is True for _, _, config in configs):
        raise ValueError("the six-variant matrix must include conditional external verification")

    output.mkdir(parents=True, exist_ok=True)
    sample_path = output / "sample40.jsonl"
    sample_text = "".join(
        json.dumps(row, sort_keys=True, ensure_ascii=False) + "\n" for row in selected
    )
    sample_sha256 = _sha256(sample_text.encode("utf-8"))
    sample_manifest = {
        "sample_version": "trustrag-v4-stratified-40-v1",
        "sample_size": len(selected),
        "sampling_method": "seeded random selection within each answer_type stratum",
        "seed": SAMPLE_SEED,
        "stratum_counts": dict(SAMPLE_COUNTS),
        "source_dataset": str(source_path),
        "source_dataset_sha256": _sha256(source_bytes),
        "sample_sha256": sample_sha256,
        "corpus_manifest": str(source_manifest_path),
        "corpus_manifest_sha256": _sha256(source_manifest_path.read_bytes()),
        "selected_ids": [str(row["id"]) for row in selected],
        **review,
        "paper_eligible": False,
        "interpretation": "exploratory 40-record subset; do not present as the 200-record benchmark",
    }
    sample_manifest_path = output / "sample-manifest.json"
    config_copy_dir = output / "configs"
    if output_has_state:
        if not resume:
            raise FileExistsError(f"output path is not a new or empty directory: {output}")
        if not sample_path.is_file() or sample_path.read_text(encoding="utf-8") != sample_text:
            raise ValueError("resume output does not contain the same frozen sample")
        if not sample_manifest_path.is_file() or json.loads(sample_manifest_path.read_text(encoding="utf-8")) != sample_manifest:
            raise ValueError("resume output sample manifest does not match the frozen sample and review audit")
        for _variant, config_path, _config in configs:
            saved_config = config_copy_dir / config_path.name
            if not saved_config.is_file() or saved_config.read_bytes() != config_path.read_bytes():
                raise ValueError(f"resume output config does not match {config_path.name}")
        prior_matrix_path = output / "matrix-manifest.json"
        if prior_matrix_path.is_file():
            prior_matrix = json.loads(prior_matrix_path.read_text(encoding="utf-8"))
            if (
                prior_matrix.get("sample_sha256") != sample_sha256
                or prior_matrix.get("expected_provider") != EXPECTED_PROVIDER
                or prior_matrix.get("expected_model") != configs[0][2]["model"]
            ):
                raise ValueError("resume output matrix manifest does not match the frozen run contract")
    else:
        sample_path.write_text(sample_text, encoding="utf-8", newline="\n")
        _write_json(sample_manifest_path, sample_manifest)
        config_copy_dir.mkdir(exist_ok=True)
        for variant, config_path, _ in configs:
            shutil.copy2(config_path, config_copy_dir / config_path.name)

    cache_path = output / "embedding-cache.jsonl"
    completed: list[Path] = []
    if resume:
        expected_ids = [str(record["id"]) for record in selected]
        expected_identity = f"{EXPECTED_PROVIDER}/{configs[0][2]['model']}"
        for variant, _config_path, _config in configs:
            run_dir = output / variant
            manifest_path = run_dir / "run-manifest.json"
            if not manifest_path.is_file():
                continue
            try:
                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
                predictions = _collect_variant_predictions(
                    run_dir,
                    expected_ids,
                    expected_provider_model=expected_identity,
                )
                if (
                    len(predictions) == len(selected)
                    and manifest.get("sample_count") == len(selected)
                    and manifest.get("provider_model_identity_verified") is True
                    and set(manifest.get("llm_successful_provider_models") or {}) == {expected_identity}
                ):
                    completed.append(run_dir)
            except (OSError, ValueError, json.JSONDecodeError):
                # The main loop will reject or repair the specific checkpoint with context.
                continue
    failed: list[dict[str, str]] = []
    not_started: list[str] = []

    def matrix_payload(status: str) -> dict[str, Any]:
        return {
            "status": status,
            "paper_eligible": False,
            "requested_variant_count": len(configs),
            "sample_count_per_variant": len(selected),
            "sample_sha256": sample_sha256,
            "sample_manifest": "sample-manifest.json",
            "expected_provider": EXPECTED_PROVIDER,
            "expected_model": configs[0][2]["model"],
            "generation_seed": settings.LLM_SEED,
            "generation_response_format": "json_object_with_local_validation",
            "groq_timeout_seconds": settings.GROQ_TIMEOUT_SECONDS,
            "groq_timeout_retries": settings.GROQ_TIMEOUT_RETRIES,
            "groq_rate_limit_retries": settings.GROQ_RATE_LIMIT_RETRIES,
            "groq_rate_limit_retry_max_delay_seconds": settings.GROQ_RATE_LIMIT_MAX_RETRY_DELAY_SECONDS,
            "embedding_model": LOCAL_MINILM_MODEL,
            "embedding_revision": LOCAL_MINILM_REVISION,
            "provider_fallback": "disabled",
            "resumable_checkpoints": True,
            "completed_variants": [path.name for path in completed],
            "failed_variants": failed,
            "not_started_variants": not_started,
            "report_error": None,
            "report_path": None,
        }

    matrix_manifest_path = output / "matrix-manifest.json"
    _write_json(matrix_manifest_path, matrix_payload("running_exploratory"))

    try:
        embedder = _load_local_minilm_embedder(cache_path)
    except Exception as exc:
        setup_error = {
            "phase": "embedding_model_initialization",
            "error_type": type(exc).__name__,
            "error_message": str(exc),
        }
        not_started = [variant for variant, _, _ in configs if output / variant not in completed]
        preflight_manifest = matrix_payload("preflight_failed")
        preflight_manifest["setup_error"] = setup_error
        _write_json(matrix_manifest_path, preflight_manifest)
        print(f"MATRIX_STATUS=preflight_failed; see {output / 'matrix-manifest.json'}", flush=True)
        return None

    for index, (variant, config_path, _) in enumerate(configs):
        print(f"START {variant}: n={len(selected)}", flush=True)
        try:
            run_dir = output / variant
            if run_dir.exists() and resume:
                expected_ids = [str(record["id"]) for record in selected]
                expected_identity = f"{EXPECTED_PROVIDER}/{configs[0][2]['model']}"
                predictions = _collect_variant_predictions(
                    run_dir,
                    expected_ids,
                    expected_provider_model=expected_identity,
                )
                if len(predictions) < len(selected):
                    remaining_records = selected[len(predictions) :]
                    attempts_root = run_dir / "resume-attempts"
                    attempts_root.mkdir(parents=True, exist_ok=True)
                    attempt_numbers = [
                        int(path.name.removeprefix("attempt-"))
                        for path in attempts_root.iterdir()
                        if path.is_dir()
                        and path.name.startswith("attempt-")
                        and path.name.removeprefix("attempt-").isdigit()
                    ]
                    attempt_dir = attempts_root / f"attempt-{max(attempt_numbers, default=0) + 1:03d}"
                    attempt_dir.mkdir()
                    remaining_dataset = attempt_dir / "remaining-sample.jsonl"
                    remaining_dataset.write_text(
                        "".join(
                            json.dumps(row, sort_keys=True, ensure_ascii=False) + "\n"
                            for row in remaining_records
                        ),
                        encoding="utf-8",
                        newline="\n",
                    )
                    run_benchmark(
                        config_path,
                        remaining_dataset,
                        source_manifest_path,
                        attempt_dir / "run",
                        paper_mode=False,
                        embedder=embedder,
                        retain_raw_outputs=True,
                    )
                    continued_path = attempt_dir / "run" / "predictions-input.jsonl"
                    continued = _load_prediction_prefix(
                        continued_path,
                        expected_ids[len(predictions) :],
                        expected_provider_model=expected_identity,
                    )
                    if len(continued) != len(remaining_records):
                        raise RuntimeError(f"{variant} continuation did not complete its remaining sample")
                    predictions = _collect_variant_predictions(
                        run_dir,
                        expected_ids,
                        expected_provider_model=expected_identity,
                    )
                if len(predictions) != len(selected):
                    raise RuntimeError(f"{variant} checkpoint is incomplete after continuation")
                if not (run_dir / "run-manifest.json").is_file():
                    _finalize_resumed_variant(
                        run_dir,
                        config_path,
                        sample_path,
                        source_manifest_path,
                        predictions,
                    )
            elif not run_dir.exists():
                run_benchmark(
                    config_path,
                    sample_path,
                    source_manifest_path,
                    run_dir,
                    paper_mode=False,
                    embedder=embedder,
                    retain_raw_outputs=True,
                )
            else:
                raise FileExistsError(
                    f"variant output already exists; pass --resume to validate and continue: {run_dir}"
                )
            run_manifest = json.loads((run_dir / "run-manifest.json").read_text(encoding="utf-8"))
            if not run_manifest.get("provider_model_identity_verified"):
                raise RuntimeError(f"{variant} did not verify successful Groq/model identity")
            actual = run_manifest.get("llm_successful_provider_models") or {}
            if not actual or set(actual) != {f"groq/{configs[0][2]['model']}"}:
                raise RuntimeError(f"{variant} used an unexpected successful provider/model")
            if run_manifest.get("sample_count") != len(selected):
                raise RuntimeError(f"{variant} produced an incomplete sample")
            if run_dir not in completed:
                completed.append(run_dir)
            print(f"DONE {variant}: n={run_manifest['sample_count']} actual={','.join(actual)}", flush=True)
            _write_json(matrix_manifest_path, matrix_payload("running_exploratory"))
        except Exception as exc:
            failed.append(
                {
                    "variant": variant,
                    "error_type": type(exc).__name__,
                    "error_message": str(exc),
                }
            )
            print(f"FAILED {variant}: {type(exc).__name__}: {exc}", flush=True)
            # A provider error/quota response is shared by all variants; do not
            # issue five redundant requests against the same blocked account.
            message = str(exc).lower()
            if any(marker in message for marker in ("http 400", "http 401", "http 403", "http 429", "provider is unavailable", "llmprovidersunavailable")):
                not_started = [item[0] for item in configs[index + 1 :]]
                break

    report_path: Path | None = None
    report_error: dict[str, str] | None = None
    if not failed and len(completed) == len(configs):
        report_path = output / "report"
        try:
            render_comparison_report(
                completed,
                report_path,
                baseline="baseline-rag",
                allow_provisional=True,
            )
        except Exception as exc:
            report_path = None
            report_error = {"error_type": type(exc).__name__, "error_message": str(exc)}

    matrix_manifest = matrix_payload(
        "complete_exploratory"
        if not failed and len(completed) == len(configs)
        else "partial_exploratory"
    )
    matrix_manifest["report_error"] = report_error
    matrix_manifest["report_path"] = str(report_path.relative_to(output)) if report_path else None
    _write_json(output / "matrix-manifest.json", matrix_manifest)
    if report_path:
        print(f"REPORT={report_path}", flush=True)
    else:
        print(f"MATRIX_STATUS=partial; see {output / 'matrix-manifest.json'}", flush=True)
    return report_path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
    parser.add_argument("--manifest", type=Path, default=DEFAULT_CORPUS_MANIFEST)
    parser.add_argument(
        "--output-dir",
        type=Path,
        required=True,
        help="new or empty output directory for this attempt",
    )
    parser.add_argument(
        "--resume",
        action="store_true",
        help="validate the frozen sample/configs and continue from saved prediction checkpoints",
    )
    args = parser.parse_args()
    run_sampled_matrix(args.dataset, args.manifest, args.output_dir, resume=args.resume)


if __name__ == "__main__":
    main()
