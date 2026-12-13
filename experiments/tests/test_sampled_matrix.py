from __future__ import annotations

from collections import Counter
import json
import os
import sys
from pathlib import Path

import pytest

from experiments import run_sampled_matrix as sampled_matrix
from experiments.run_sampled_matrix import SAMPLE_COUNTS, select_stratified_records


def _records() -> list[dict[str, str]]:
    counts = {
        "answerable": 100,
        "unanswerable": 50,
        "conflicting": 25,
        "prompt_injection": 25,
    }
    rows = []
    index = 0
    for answer_type, count in counts.items():
        for _ in range(count):
            rows.append({"id": f"q-{index:04d}", "answer_type": answer_type})
            index += 1
    return rows


def test_select_stratified_records_is_deterministic_and_keeps_requested_mix():
    source = _records()

    selected = select_stratified_records(source, seed=42)
    repeated = select_stratified_records(source, seed=42)

    assert [row["id"] for row in selected] == [row["id"] for row in repeated]
    assert Counter(row["answer_type"] for row in selected) == Counter(SAMPLE_COUNTS)
    assert [row["id"] for row in selected] == sorted(row["id"] for row in selected)


def test_select_stratified_records_rejects_missing_stratum_capacity():
    source = [row for row in _records() if row["answer_type"] != "prompt_injection"]

    with pytest.raises(ValueError, match="prompt_injection"):
        select_stratified_records(source, seed=42)


def test_select_stratified_records_rejects_duplicate_ids():
    source = _records()
    source[1]["id"] = source[0]["id"]

    with pytest.raises(ValueError, match="unique"):
        select_stratified_records(source, seed=42)


def test_prediction_checkpoint_loader_accepts_only_the_frozen_sample_prefix(tmp_path):
    path = tmp_path / "predictions-input.partial.jsonl"
    path.write_text(
        json.dumps({"id": "q-0001", "llm_attempts": [
            {"provider": "groq", "model": "qwen/qwen3.8-27b", "succeeded": True}
        ]})
        + "\n"
        + json.dumps({"id": "q-0002", "llm_attempts": [
            {"provider": "groq", "model": "qwen/qwen3.8-27b", "succeeded": True}
        ]})
        + "\n",
        encoding="utf-8",
    )

    predictions = sampled_matrix._load_prediction_prefix(
        path,
        ["q-0001", "q-0002", "q-0003"],
        expected_provider_model="groq/qwen/qwen3.8-27b",
    )

    assert [prediction["id"] for prediction in predictions] == ["q-0001", "q-0002"]


@pytest.mark.parametrize(
    "ids",
    [
        ["q-0002"],
        ["q-0001", "q-0001"],
        ["q-0001", "q-0004"],
    ],
)
def test_prediction_checkpoint_loader_rejects_nonprefix_ids(tmp_path, ids):
    path = tmp_path / "predictions-input.partial.jsonl"
    path.write_text("".join(json.dumps({"id": item}) + "\n" for item in ids), encoding="utf-8")

    with pytest.raises(ValueError, match="checkpoint"):
        sampled_matrix._load_prediction_prefix(
            path,
            ["q-0001", "q-0002", "q-0003"],
            expected_provider_model="groq/qwen/qwen3.8-27b",
        )


def test_variant_checkpoint_collection_joins_nonoverlapping_attempts(tmp_path):
    variant_dir = tmp_path / "baseline-rag"
    variant_dir.mkdir()
    expected_identity = "groq/qwen/qwen3.8-27b"
    first = {"id": "q-0001", "llm_attempts": [{
        "provider": "groq", "model": "qwen/qwen3.8-27b", "succeeded": True
    }]}
    second = {"id": "q-0002", "llm_attempts": [{
        "provider": "groq", "model": "qwen/qwen3.8-27b", "succeeded": True
    }]}
    (variant_dir / "predictions-input.partial.jsonl").write_text(
        json.dumps(first) + "\n", encoding="utf-8"
    )
    continuation = variant_dir / "resume-attempts" / "attempt-001" / "run"
    continuation.mkdir(parents=True)
    (continuation / "predictions-input.partial.jsonl").write_text(
        json.dumps(second) + "\n", encoding="utf-8"
    )

    predictions = sampled_matrix._collect_variant_predictions(
        variant_dir,
        ["q-0001", "q-0002", "q-0003"],
        expected_provider_model=expected_identity,
    )

    assert [prediction["id"] for prediction in predictions] == ["q-0001", "q-0002"]


def test_sampled_matrix_cli_requires_a_fresh_output_directory(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["run_sampled_matrix"])

    with pytest.raises(SystemExit) as error:
        sampled_matrix.main()

    assert error.value.code == 2


def _install_sampled_matrix_stubs(tmp_path, monkeypatch, *, fail_embedding=False):
    service_path = str(Path(__file__).resolve().parents[2] / "ai-service")
    if service_path not in sys.path:
        sys.path.insert(0, service_path)
    from app.core.config import settings

    source_path = tmp_path / "source.jsonl"
    source_path.write_text("{}\n", encoding="utf-8")
    corpus_manifest_path = tmp_path / "manifest.json"
    corpus_manifest_path.write_text("{}\n", encoding="utf-8")
    output_dir = tmp_path / "sampled-matrix"
    report_call = {}
    benchmark_settings = {}

    monkeypatch.setenv("LLM_PROVIDER", "groq_free")
    monkeypatch.setattr(settings, "LLM_PROVIDER", "groq_free")
    monkeypatch.setattr(settings, "GROQ_API_KEY", "test-groq-key")
    monkeypatch.setattr(settings, "GROQ_MODEL", "qwen/qwen3.8-27b")
    monkeypatch.setattr(settings, "TAVILY_API_KEY", "test-tavily-key")
    monkeypatch.setattr(sampled_matrix, "load_jsonl", lambda _path: _records())
    monkeypatch.setattr(sampled_matrix, "load_corpus_manifest", lambda _path: {})
    monkeypatch.setattr(sampled_matrix, "review_protocol_metadata", lambda *_args, **_kwargs: {
        "review_protocol": "one-human-plus-automated",
        "human_reviewer_count": 1,
        "review_audit_sha256": "a" * 64,
    })
    monkeypatch.setattr(sampled_matrix, "validate_dataset_records", lambda *_args, **_kwargs: None)
    def load_embedder(_path):
        if fail_embedding:
            raise RuntimeError("local embedding runtime unavailable")
        return object()

    monkeypatch.setattr(sampled_matrix, "_load_local_minilm_embedder", load_embedder)

    def fake_run_benchmark(_config, _dataset, _manifest, run_dir, **_kwargs):
        benchmark_settings["strict_provider"] = settings.LLM_STRICT_PROVIDER
        benchmark_settings["json_object_mode"] = settings.LLM_GROQ_JSON_OBJECT_MODE
        benchmark_settings["rate_limit_retries"] = settings.GROQ_RATE_LIMIT_RETRIES
        benchmark_settings["rate_limit_retry_max_delay_seconds"] = settings.GROQ_RATE_LIMIT_MAX_RETRY_DELAY_SECONDS
        run_dir = Path(run_dir)
        run_dir.mkdir()
        (run_dir / "run-manifest.json").write_text(json.dumps({
            "provider_model_identity_verified": True,
            "llm_successful_provider_models": {"groq/qwen/qwen3.8-27b": 40},
            "sample_count": 40,
        }), encoding="utf-8")
        return run_dir

    def fake_report(run_dirs, report_dir, **kwargs):
        report_call.update(run_dirs=run_dirs, report_dir=report_dir, kwargs=kwargs)
        return {"paper_eligible": False}

    monkeypatch.setattr(sampled_matrix, "run_benchmark", fake_run_benchmark)
    monkeypatch.setattr(sampled_matrix, "render_comparison_report", fake_report)

    return source_path, corpus_manifest_path, output_dir, report_call, benchmark_settings


def test_sampled_matrix_renders_report_in_exploratory_mode(tmp_path, monkeypatch):
    source_path, corpus_manifest_path, output_dir, report_call, benchmark_settings = _install_sampled_matrix_stubs(
        tmp_path, monkeypatch
    )

    result = sampled_matrix.run_sampled_matrix(source_path, corpus_manifest_path, output_dir)

    assert result == output_dir / "report"
    assert len(report_call["run_dirs"]) == 6
    assert report_call["kwargs"] == {
        "baseline": "baseline-rag",
        "allow_provisional": True,
    }
    assert benchmark_settings == {
        "strict_provider": True,
        "json_object_mode": True,
        "rate_limit_retries": 1,
        "rate_limit_retry_max_delay_seconds": 60.0,
    }
    manifest = json.loads((output_dir / "matrix-manifest.json").read_text(encoding="utf-8"))
    assert manifest["paper_eligible"] is False
    assert manifest["generation_response_format"] == "json_object_with_local_validation"


def test_sampled_matrix_records_embedding_preflight_failure(tmp_path, monkeypatch):
    source_path, corpus_manifest_path, output_dir, _report_call, _benchmark_settings = _install_sampled_matrix_stubs(
        tmp_path, monkeypatch, fail_embedding=True
    )

    result = sampled_matrix.run_sampled_matrix(source_path, corpus_manifest_path, output_dir)

    assert result is None
    manifest = json.loads((output_dir / "matrix-manifest.json").read_text(encoding="utf-8"))
    assert manifest["status"] == "preflight_failed"
    assert manifest["setup_error"]["error_message"] == "local embedding runtime unavailable"
    assert len(manifest["not_started_variants"]) == 6


def test_sampled_matrix_resumes_a_partial_variant_without_repeating_completed_ids(tmp_path, monkeypatch):
    source_path, corpus_manifest_path, output_dir, report_call, _benchmark_settings = _install_sampled_matrix_stubs(
        tmp_path, monkeypatch
    )
    service_path = str(Path(__file__).resolve().parents[2] / "ai-service")
    if service_path not in sys.path:
        sys.path.insert(0, service_path)
    from app.core.config import settings

    calls = {"baseline-rag": 0, "continuation": 0}
    identity = "groq/qwen/qwen3.8-27b"

    def _prediction(record):
        return {
            "id": record["id"],
            "llm_attempts": [{
                "provider": "groq", "model": "qwen/qwen3.8-27b", "succeeded": True
            }],
        }

    def fake_run_benchmark(_config, dataset, _manifest, run_dir, **_kwargs):
        run_dir = Path(run_dir)
        rows = [json.loads(line) for line in Path(dataset).read_text(encoding="utf-8").splitlines()]
        if run_dir.name == "baseline-rag":
            calls["baseline-rag"] += 1
            run_dir.mkdir(parents=True, exist_ok=True)
            if calls["baseline-rag"] == 1:
                (run_dir / "predictions-input.partial.jsonl").write_text(
                    "".join(json.dumps(_prediction(row)) + "\n" for row in rows[:2]),
                    encoding="utf-8",
                )
                raise RuntimeError("LLMProvidersUnavailable HTTP 429")
        else:
            if run_dir.parent.name.startswith("attempt-"):
                calls["continuation"] += 1
            run_dir.mkdir(parents=True)
        (run_dir / "predictions-input.jsonl").write_text(
            "".join(json.dumps(_prediction(row)) + "\n" for row in rows),
            encoding="utf-8",
        )
        (run_dir / "run-manifest.json").write_text(json.dumps({
            "provider_model_identity_verified": True,
            "llm_successful_provider_models": {identity: len(rows)},
            "sample_count": len(rows),
        }), encoding="utf-8")

    def fake_run_experiment(_config, _dataset, _predictions, run_dir):
        run_dir = Path(run_dir)
        (run_dir / "run-manifest.json").write_text(json.dumps({
            "provider_model_identity_verified": True,
            "llm_successful_provider_models": {identity: 40},
            "sample_count": 40,
        }), encoding="utf-8")
        return run_dir

    monkeypatch.setattr(sampled_matrix, "run_benchmark", fake_run_benchmark)
    monkeypatch.setattr(sampled_matrix, "run_experiment", fake_run_experiment)
    monkeypatch.setattr(sampled_matrix, "_augment_manifest", lambda *_args, **_kwargs: None)

    first_report = sampled_matrix.run_sampled_matrix(
        source_path, corpus_manifest_path, output_dir
    )
    assert first_report is None
    first_partial = (output_dir / "baseline-rag" / "predictions-input.partial.jsonl").read_text(
        encoding="utf-8"
    )

    result = sampled_matrix.run_sampled_matrix(
        source_path, corpus_manifest_path, output_dir, resume=True
    )

    assert result == output_dir / "report"
    baseline_rows = [
        json.loads(line)
        for line in (output_dir / "baseline-rag" / "predictions-input.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()
    ]
    assert len(baseline_rows) == 40
    assert [row["id"] for row in baseline_rows[:2]] == [
        json.loads(first_partial.splitlines()[0])["id"],
        json.loads(first_partial.splitlines()[1])["id"],
    ]
    assert calls["baseline-rag"] == 1
    assert calls["continuation"] == 1
    assert len(report_call["run_dirs"]) == 6
    manifest = json.loads((output_dir / "matrix-manifest.json").read_text(encoding="utf-8"))
    assert manifest["status"] == "complete_exploratory"
    assert manifest["paper_eligible"] is False
