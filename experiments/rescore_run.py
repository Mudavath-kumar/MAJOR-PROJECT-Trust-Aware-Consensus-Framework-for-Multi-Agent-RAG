"""Rescore a finished sampled-matrix run with the current metric definitions.

No provider is called. Each variant's saved ``predictions-input.jsonl`` (the raw
model outputs) is replayed through ``run_experiment`` into a new directory, so
metric additions never overwrite the original artifacts and the report's
metrics-versus-predictions integrity check stays meaningful.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .report import render_comparison_report
from .run_benchmark import _augment_manifest
from .run_matrix import VARIANT_CONFIGS
from .runner import run_experiment


def rescore_run(source_dir: str | Path, output_dir: str | Path, corpus_manifest: str | Path) -> Path:
    source = Path(source_dir)
    output = Path(output_dir)
    manifest_path = Path(corpus_manifest)
    if output.exists() and any(output.iterdir()):
        raise FileExistsError(f"output path is not a new or empty directory: {output}")
    sample = source / "sample40.jsonl"
    if not sample.is_file():
        raise FileNotFoundError(f"missing frozen sample: {sample}")

    rescored: list[Path] = []
    for variant in VARIANT_CONFIGS:
        variant_source = source / variant
        predictions = variant_source / "predictions-input.jsonl"
        if not predictions.is_file() or not (variant_source / "run-manifest.json").is_file():
            raise FileNotFoundError(f"{variant} is not a completed variant in {source}")
        variant_output = output / variant
        run_experiment(source / "configs" / f"{variant}.json", sample, predictions, variant_output)
        # Carry over the provider/model/token telemetry recorded at generation time.
        original = json.loads((variant_source / "run-manifest.json").read_text(encoding="utf-8"))
        (variant_output / "predictions-input.jsonl").write_bytes(predictions.read_bytes())
        _augment_manifest(variant_output, manifest_path, paper_mode=False, raw_outputs_retained=True)
        rescored_manifest = json.loads((variant_output / "run-manifest.json").read_text(encoding="utf-8"))
        if rescored_manifest.get("predictions_sha256") != original.get("predictions_sha256"):
            raise RuntimeError(f"{variant} rescoring did not use the original predictions")
        rescored.append(variant_output)

    render_comparison_report(rescored, output / "report", baseline="baseline-rag", allow_provisional=True)
    return output / "report"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-dir", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument(
        "--manifest",
        type=Path,
        default=Path("experiments/datasets/trustrag-public-candidate-v4/trustrag-v1.manifest.json"),
    )
    args = parser.parse_args()
    print(rescore_run(args.source_dir, args.output_dir, args.manifest))


if __name__ == "__main__":
    main()
