"""Print per-variant progress for a sampled-matrix output directory.

Read-only: it never calls a provider. Use it before and after each daily
``run_sampled_matrix --resume`` to see how far the six variants have progressed
and how many provider tokens the saved predictions consumed.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from .run_matrix import VARIANT_CONFIGS
from .run_sampled_matrix import _collect_variant_predictions


def _read_json(path: Path) -> dict[str, Any]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return payload if isinstance(payload, dict) else {}


def summarize_run(output_dir: str | Path) -> dict[str, Any]:
    output = Path(output_dir)
    sample_ids = [str(item) for item in _read_json(output / "sample-manifest.json").get("selected_ids", [])]
    matrix = _read_json(output / "matrix-manifest.json")
    identity = f"{matrix.get('expected_provider', '')}/{matrix.get('expected_model', '')}"

    variants: list[dict[str, Any]] = []
    for variant in VARIANT_CONFIGS:
        run_dir = output / variant
        entry: dict[str, Any] = {
            "variant": variant,
            "done": 0,
            "complete": False,
            "total_tokens": 0,
            "last_error": None,
            "checkpoint_error": None,
        }
        if run_dir.is_dir():
            try:
                predictions = _collect_variant_predictions(
                    run_dir, sample_ids, expected_provider_model=identity
                )
            except ValueError as exc:
                predictions = []
                entry["checkpoint_error"] = str(exc)
            entry["done"] = len(predictions)
            entry["total_tokens"] = sum(
                attempt["total_tokens"]
                for prediction in predictions
                for attempt in prediction.get("llm_attempts", [])
                if isinstance(attempt.get("total_tokens"), int)
            )
            entry["complete"] = (
                bool(sample_ids)
                and len(predictions) == len(sample_ids)
                and (run_dir / "run-manifest.json").is_file()
            )
            if not entry["complete"]:
                message = _read_json(run_dir / "error-manifest.json").get("error_message")
                entry["last_error"] = str(message)[:300] if message else None
        variants.append(entry)

    remaining = sum(max(0, len(sample_ids) - item["done"]) for item in variants)
    return {
        "output_dir": str(output),
        "sample_size": len(sample_ids),
        "variants": variants,
        "remaining_queries": remaining,
        "all_complete": bool(sample_ids) and all(item["complete"] for item in variants),
        "report_present": (output / "report").is_dir(),
    }


def format_status(summary: dict[str, Any]) -> str:
    size = summary["sample_size"]
    lines = [f"Run: {summary['output_dir']}", f"Sample size per variant: {size}", ""]
    for item in summary["variants"]:
        state = "complete" if item["complete"] else "in progress" if item["done"] else "not started"
        lines.append(
            f"  {item['variant']:<22} {item['done']:>3}/{size}  {state:<12} "
            f"tokens={item['total_tokens']}"
        )
        if item["last_error"]:
            lines.append(f"      last error: {item['last_error']}")
        if item["checkpoint_error"]:
            lines.append(f"      CHECKPOINT PROBLEM: {item['checkpoint_error']}")
    lines.append("")
    lines.append(f"Remaining queries: {summary['remaining_queries']}")
    if summary["all_complete"]:
        suffix = " - report generated." if summary["report_present"] else " - report not generated yet."
        lines.append("ALL SIX VARIANTS COMPLETE" + suffix)
    else:
        lines.append("NOT COMPLETE - run the daily resume script again after the Groq quota resets.")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    print(format_status(summarize_run(args.output_dir)))


if __name__ == "__main__":
    main()
