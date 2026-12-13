from __future__ import annotations

import json
from pathlib import Path

from experiments.run_status import format_status, summarize_run

IDENTITY = "groq/qwen/qwen3.8-27b"


def _prediction(record_id: str, tokens: int | None) -> dict:
    attempt = {"provider": "groq", "model": "qwen/qwen3.8-27b", "succeeded": True}
    if tokens is not None:
        attempt.update(prompt_tokens=tokens - 10, completion_tokens=10, total_tokens=tokens)
    return {"id": record_id, "llm_attempts": [attempt]}


def _write_rows(path: Path, rows: list[dict]) -> None:
    path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")


def _make_run(tmp_path: Path) -> Path:
    run = tmp_path / "run"
    (run / "baseline-rag").mkdir(parents=True)
    (run / "multi-agent-rag" / "resume-attempts" / "attempt-001" / "run").mkdir(parents=True)
    (run / "trustrag").mkdir()
    ids = ["q-1", "q-2", "q-3"]
    (run / "sample-manifest.json").write_text(json.dumps({"selected_ids": ids}), encoding="utf-8")
    (run / "matrix-manifest.json").write_text(
        json.dumps({"expected_provider": "groq", "expected_model": "qwen/qwen3.8-27b"}),
        encoding="utf-8",
    )
    _write_rows(
        run / "baseline-rag" / "predictions-input.jsonl",
        [_prediction(item, 100) for item in ids],
    )
    (run / "baseline-rag" / "run-manifest.json").write_text("{}", encoding="utf-8")
    _write_rows(
        run / "multi-agent-rag" / "predictions-input.partial.jsonl",
        [_prediction("q-1", 300)],
    )
    _write_rows(
        run / "multi-agent-rag" / "resume-attempts" / "attempt-001" / "run" / "predictions-input.partial.jsonl",
        [_prediction("q-2", None)],
    )
    (run / "multi-agent-rag" / "error-manifest.json").write_text(
        json.dumps({"error_message": "Groq HTTP 429: tokens per day (TPD): Limit 200000"}),
        encoding="utf-8",
    )
    return run


def test_summarize_run_reports_progress_tokens_and_blockers(tmp_path):
    summary = summarize_run(_make_run(tmp_path))

    by_name = {item["variant"]: item for item in summary["variants"]}
    assert by_name["baseline-rag"]["done"] == 3
    assert by_name["baseline-rag"]["complete"] is True
    assert by_name["baseline-rag"]["total_tokens"] == 300
    assert by_name["multi-agent-rag"]["done"] == 2
    assert by_name["multi-agent-rag"]["complete"] is False
    assert by_name["multi-agent-rag"]["total_tokens"] == 300
    assert "TPD" in by_name["multi-agent-rag"]["last_error"]
    assert by_name["trustrag"]["done"] == 0
    assert summary["sample_size"] == 3
    assert summary["remaining_queries"] == 13
    assert summary["all_complete"] is False


def test_format_status_lists_every_variant_and_overall_completion(tmp_path):
    text = format_status(summarize_run(_make_run(tmp_path)))

    assert "baseline-rag" in text and "3/3" in text
    assert "multi-agent-rag" in text and "2/3" in text
    assert "NOT COMPLETE" in text
