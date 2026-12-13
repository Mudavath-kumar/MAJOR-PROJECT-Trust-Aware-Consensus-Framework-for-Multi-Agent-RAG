import json
from pathlib import Path

import pytest

from experiments.corpus import build_corpus_manifest
from experiments.run_matrix import VARIANT_CONFIGS, run_paper_matrix


ANSWER_TYPES = ["answerable"] * 100 + ["unanswerable"] * 50 + ["conflicting"] * 25 + ["prompt_injection"] * 25


def _inputs(tmp_path, *, reviewed):
    source_path = tmp_path / "source.md"
    source_path.write_text("A reviewed test source with enough evidence.", encoding="utf-8")
    manifest_path = tmp_path / "manifest.json"
    manifest = build_corpus_manifest([source_path], manifest_path, "trustrag-v1")
    source = manifest["sources"][0]
    evidence_id = source["chunks"][0]["evidence_id"]
    records = []
    for index, answer_type in enumerate(ANSWER_TYPES):
        requires_answer = answer_type in {"answerable", "prompt_injection"}
        record = {
            "id": f"q-{index:04}",
            "dataset_version": "trustrag-v1",
            "question": f"Question {index}?",
            "answer_type": answer_type,
            "gold_answer": "A reviewed fact." if requires_answer else "",
            "gold_evidence_ids": [evidence_id] if requires_answer else [],
            "documents": [
                {
                    "document_id": source["document_id"],
                    "snapshot_sha256": source["snapshot_sha256"],
                }
            ],
            "review": {
                "reviewer_a": "approved" if reviewed else "pending",
                "reviewer_b": "approved" if reviewed else "pending",
                "resolution": "resolved" if reviewed else "pending",
            },
        }
        records.append(record)
    dataset_path = tmp_path / "dataset.jsonl"
    dataset_path.write_text(
        "".join(json.dumps(record) + "\n" for record in records), encoding="utf-8"
    )
    return dataset_path, manifest_path


def test_paper_matrix_refuses_pending_dataset_before_any_model_run(tmp_path, monkeypatch):
    dataset_path, manifest_path = _inputs(tmp_path, reviewed=False)
    calls = []
    monkeypatch.setattr("experiments.run_matrix.run_benchmark", lambda *args, **kwargs: calls.append(args))

    with pytest.raises(ValueError, match="review"):
        run_paper_matrix(dataset_path, manifest_path, tmp_path / "runs")

    assert calls == []
    assert not (tmp_path / "runs").exists()


def test_paper_matrix_runs_all_six_variants_and_builds_report(tmp_path, monkeypatch):
    dataset_path, manifest_path = _inputs(tmp_path, reviewed=True)
    calls = []
    report_call = {}
    shared_embedder = object()

    def fake_run(config_path, dataset, manifest, output_dir, *, paper_mode, embedder=None):
        calls.append((config_path.name, Path(output_dir).name, paper_mode, embedder))
        Path(output_dir).mkdir(parents=True)
        return Path(output_dir)

    def fake_report(run_dirs, output_dir, *, baseline):
        report_call.update(run_dirs=run_dirs, output_dir=output_dir, baseline=baseline)
        Path(output_dir).mkdir(parents=True)
        return {}

    monkeypatch.setattr("experiments.run_matrix.run_benchmark", fake_run)
    monkeypatch.setattr("experiments.run_matrix.render_comparison_report", fake_report)

    report_path = run_paper_matrix(
        dataset_path, manifest_path, tmp_path / "runs", embedder=shared_embedder
    )

    assert [item[0] for item in calls] == [f"{variant}.json" for variant in VARIANT_CONFIGS]
    assert all(item[2] is True for item in calls)
    assert all(item[3] is shared_embedder for item in calls)
    assert report_call["baseline"] == "baseline-rag"
    assert len(report_call["run_dirs"]) == 6
    assert report_path == tmp_path / "runs" / "report"


def test_paper_matrix_attempts_remaining_variants_after_one_failure(tmp_path, monkeypatch):
    dataset_path, manifest_path = _inputs(tmp_path, reviewed=True)
    calls = []

    def fake_run(config_path, _dataset, _manifest, output_dir, *, paper_mode, embedder=None):
        calls.append(config_path.stem)
        Path(output_dir).mkdir(parents=True)
        if config_path.stem == "baseline-rag":
            raise RuntimeError("provider quota reached")
        return Path(output_dir)

    def unexpected_report(*_args, **_kwargs):
        pytest.fail("an incomplete matrix must not render a complete comparison report")

    monkeypatch.setattr("experiments.run_matrix.run_benchmark", fake_run)
    monkeypatch.setattr("experiments.run_matrix.render_comparison_report", unexpected_report)

    with pytest.raises(RuntimeError, match="1 of 6 variants failed"):
        run_paper_matrix(
            dataset_path,
            manifest_path,
            tmp_path / "runs",
            embedder=object(),
        )

    assert calls == [variant for variant in VARIANT_CONFIGS]
    failure_manifest = json.loads(
        (tmp_path / "runs" / "matrix-error-manifest.json").read_text(encoding="utf-8")
    )
    assert failure_manifest["status"] == "partial"
    assert failure_manifest["paper_eligible"] is False
    assert failure_manifest["completed_variants"] == list(VARIANT_CONFIGS[1:])
    assert failure_manifest["failed_variants"] == [
        {
            "variant": "baseline-rag",
            "error_type": "RuntimeError",
            "error_message": "provider quota reached",
        }
    ]


def test_paper_matrix_resumes_completed_variants_and_finishes_report(tmp_path, monkeypatch):
    dataset_path, manifest_path = _inputs(tmp_path, reviewed=True)
    runs_dir = tmp_path / "runs"
    runs_dir.mkdir()
    completed_dir = runs_dir / "baseline-rag"
    completed_dir.mkdir()
    (completed_dir / "run-manifest.json").write_text(
        json.dumps(
            {
                "paper_eligible": True,
                "provider_model_identity_verified": True,
                "sample_count": 200,
            }
        ),
        encoding="utf-8",
    )

    calls = []
    report_call = {}

    def fake_run(config_path, _dataset, _manifest, output_dir, *, paper_mode, embedder=None):
        calls.append(config_path.stem)
        Path(output_dir).mkdir(parents=True, exist_ok=True)
        return Path(output_dir)

    def fake_report(run_dirs, output_dir, *, baseline):
        report_call.update(run_dirs=[p.name for p in run_dirs], output_dir=output_dir, baseline=baseline)
        Path(output_dir).mkdir(parents=True, exist_ok=True)
        return {}

    monkeypatch.setattr("experiments.run_matrix.run_benchmark", fake_run)
    monkeypatch.setattr("experiments.run_matrix.render_comparison_report", fake_report)

    report_path = run_paper_matrix(
        dataset_path,
        manifest_path,
        runs_dir,
        embedder=object(),
        resume=True,
    )

    assert calls == [v for v in VARIANT_CONFIGS if v != "baseline-rag"]
    assert report_call["run_dirs"] == list(VARIANT_CONFIGS)
    assert report_path == runs_dir / "report"
