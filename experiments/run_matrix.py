"""Run the six reviewed paper variants and render their comparison tables."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
from typing import Callable

from .corpus import load_corpus_manifest
from .report import render_comparison_report
from .run_benchmark import PAPER_COUNTS, run_benchmark
from .runner import load_and_validate_config, load_jsonl, validate_dataset_records


VARIANT_CONFIGS = (
    "baseline-rag",
    "reranked-rag",
    "rag-verification",
    "multi-agent-rag",
    "trustrag-no-external",
    "trustrag",
)
CONFIG_DIR = Path(__file__).parent / "configs"
SHARED_CONFIG_FIELDS = (
    "dataset_version",
    "generation_provider",
    "model",
    "embedding_model",
    "temperature",
    "seed",
)
LOCAL_MINILM_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
LOCAL_MINILM_REVISION = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"


def _load_local_minilm_embedder(cache_path: Path):
    model_path = (
        Path.home()
        / ".cache"
        / "huggingface"
        / "hub"
        / "models--sentence-transformers--all-MiniLM-L6-v2"
        / "snapshots"
        / LOCAL_MINILM_REVISION
    )
    if not model_path.is_dir():
        raise RuntimeError(
            f"the pinned local embedding model is not cached: {LOCAL_MINILM_REVISION}"
        )
    try:
        from sentence_transformers import SentenceTransformer
    except ImportError as exc:
        raise RuntimeError(
            "sentence-transformers is required for the configured local MiniLM embeddings"
        ) from exc

    from .run_exploratory_matrix import _MemoizedEmbedder

    model = SentenceTransformer(str(model_path), local_files_only=True)

    def encode(texts: list[str]) -> list[list[float]]:
        vectors = model.encode(
            texts,
            batch_size=64,
            normalize_embeddings=True,
            convert_to_numpy=True,
            show_progress_bar=False,
        )
        return vectors.tolist()

    return _MemoizedEmbedder(
        encode,
        cache_path=cache_path,
        model=f"{LOCAL_MINILM_MODEL}@{LOCAL_MINILM_REVISION}",
    )


def _persist_embedding_artifacts(output_path: Path, embedder, cache_path: Path | None, status: str) -> None:
    if cache_path is None or not cache_path.is_file() or not output_path.is_dir():
        return
    target = output_path / "embedding-cache.jsonl"
    if cache_path.resolve() != target.resolve():
        shutil.copy2(cache_path, target)
    metadata = {
        "embedding_model": LOCAL_MINILM_MODEL,
        "revision": LOCAL_MINILM_REVISION,
        "dimensions": 384,
        "normalized": True,
        "local_files_only": True,
        "status": status,
        "unique_vectors": len(getattr(embedder, "_cache", {})),
        "cache_sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
    }
    (output_path / "embedding-provenance.json").write_text(
        json.dumps(metadata, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )


def run_paper_matrix(
    dataset_path: str | Path,
    manifest_path: str | Path,
    output_dir: str | Path,
    *,
    benchmark_runner: Callable[..., Path] | None = None,
    report_renderer: Callable[..., dict] | None = None,
    embedder: Callable[[list[str]], list[list[float]]] | None = None,
    resume: bool = False,
) -> Path:
    """Preflight once, run every paper variant, then write report artifacts.

    When ``resume`` is True, completed ``paper_eligible`` variant directories
    are reused and incomplete partial checkpoints are resumed cleanly without
    overwriting completed results.
    """
    dataset_path = Path(dataset_path)
    manifest_path = Path(manifest_path)
    output_path = Path(output_dir)
    if output_path.exists():
        if not output_path.is_dir():
            raise FileExistsError(f"output path is not a directory: {output_path}")
        if not resume and any(output_path.iterdir()):
            raise FileExistsError(f"output path is not a new or empty directory: {output_path}")

    manifest = load_corpus_manifest(manifest_path)
    dataset = validate_dataset_records(
        load_jsonl(dataset_path),
        paper_mode=True,
        manifest=manifest,
        expected_counts=PAPER_COUNTS,
    )
    configs = [
        (variant, CONFIG_DIR / f"{variant}.json", load_and_validate_config(CONFIG_DIR / f"{variant}.json"))
        for variant in VARIANT_CONFIGS
    ]
    for variant, _path, config in configs:
        if config.get("name") != variant:
            raise ValueError(f"variant config name does not match filename: {variant}")
        if not config.get("generation_provider"):
            raise ValueError(f"paper variant {variant} must specify generation_provider")
        if config["dataset_version"] != manifest.get("dataset_version"):
            raise ValueError(f"variant {variant} dataset version does not match the corpus manifest")
    for field in SHARED_CONFIG_FIELDS:
        if len({config.get(field) for _variant, _path, config in configs}) != 1:
            raise ValueError(f"paper variants must share {field}")
    if len(dataset) != sum(PAPER_COUNTS.values()):
        raise ValueError("reviewed dataset size does not match the required paper composition")

    embedding_model = configs[0][2]["embedding_model"]
    cache_path = None
    if embedding_model == LOCAL_MINILM_MODEL and embedder is None:
        cache_path = output_path.with_name(f"{output_path.name}.embedding-cache.jsonl")
        embedder = _load_local_minilm_embedder(cache_path)

    output_path.mkdir(parents=True, exist_ok=True)
    execute = benchmark_runner or run_benchmark
    render = report_renderer or render_comparison_report
    run_dirs = []
    failed_variants = []
    for variant, config_path, config in configs:
        try:
            run_dir = output_path / variant
            manifest_file = run_dir / "run-manifest.json"
            if resume and manifest_file.is_file():
                existing = json.loads(manifest_file.read_text(encoding="utf-8"))
                if (
                    existing.get("paper_eligible") is True
                    and existing.get("provider_model_identity_verified") is True
                    and existing.get("sample_count") == len(dataset)
                ):
                    run_dirs.append(run_dir)
                    continue
            kwargs = {"paper_mode": True}
            if embedder is not None:
                kwargs["embedder"] = embedder
            if resume and run_dir.exists() and (run_dir / "predictions-input.partial.jsonl").is_file():
                from .run_sampled_matrix import (
                    _collect_variant_predictions,
                    _finalize_resumed_variant,
                    _load_prediction_prefix,
                )

                expected_ids = [str(row["id"]) for row in dataset]
                expected_identity = f"{config['generation_provider']}/{config['model']}"
                predictions = _collect_variant_predictions(
                    run_dir,
                    expected_ids,
                    expected_provider_model=expected_identity,
                )
                if len(predictions) < len(dataset):
                    remaining_records = dataset[len(predictions) :]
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
                    remaining_dataset = attempt_dir / "remaining-paper.jsonl"
                    remaining_dataset.write_text(
                        "".join(
                            json.dumps(row, sort_keys=True, ensure_ascii=False) + "\n"
                            for row in remaining_records
                        ),
                        encoding="utf-8",
                        newline="\n",
                    )
                    execute(
                        config_path,
                        remaining_dataset,
                        manifest_path,
                        attempt_dir / "run",
                        paper_mode=False,
                        **({"embedder": embedder} if embedder is not None else {}),
                    )
                    continued = _load_prediction_prefix(
                        attempt_dir / "run" / "predictions-input.jsonl",
                        expected_ids[len(predictions) :],
                        expected_provider_model=expected_identity,
                    )
                    if len(continued) != len(remaining_records):
                        raise RuntimeError(f"{variant} continuation did not complete remaining records")
                    predictions = _collect_variant_predictions(
                        run_dir,
                        expected_ids,
                        expected_provider_model=expected_identity,
                    )
                if len(predictions) != len(dataset):
                    raise RuntimeError(f"{variant} checkpoint is incomplete after continuation")
                _finalize_resumed_variant(run_dir, config_path, dataset_path, manifest_path, predictions)
                from .run_benchmark import _augment_manifest

                _augment_manifest(run_dir, manifest_path, paper_mode=True, raw_outputs_retained=True)
                run_dirs.append(run_dir)
                continue
            run_dirs.append(
                execute(
                    config_path,
                    dataset_path,
                    manifest_path,
                    run_dir,
                    **kwargs,
                )
            )
        except Exception as exc:
            failed_variants.append(
                {
                    "variant": variant,
                    "error_type": type(exc).__name__,
                    "error_message": str(exc),
                }
            )

    if failed_variants:
        _persist_embedding_artifacts(output_path, embedder, cache_path, "partial")
        failure_manifest = {
            "run_mode": "paper",
            "status": "partial",
            "paper_eligible": False,
            "requested_variant_count": len(configs),
            "completed_variants": [path.name for path in run_dirs],
            "failed_variants": failed_variants,
        }
        (output_path / "matrix-error-manifest.json").write_text(
            json.dumps(failure_manifest, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        raise RuntimeError(
            f"{len(failed_variants)} of {len(configs)} variants failed; "
            "see matrix-error-manifest.json"
        ) from None

    try:
        report_path = output_path / "report"
        render(run_dirs, report_path, baseline="baseline-rag")
    except Exception:
        _persist_embedding_artifacts(output_path, embedder, cache_path, "partial")
        raise
    _persist_embedding_artifacts(output_path, embedder, cache_path, "complete")
    return report_path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", required=True, type=Path)
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    print(run_paper_matrix(args.dataset, args.manifest, args.output_dir, resume=args.resume))


if __name__ == "__main__":
    main()
