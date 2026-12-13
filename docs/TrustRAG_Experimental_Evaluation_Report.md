# TrustRAG experimental evaluation status

Updated: 2026-11-22

## Verified six-variant sample

The Groq Qwen3.8-27B run in `experiments/runs/paper-groq-qwen3.8-minilm-20261115-sample40-r4/` completed all six variants on one seed-42, 40-record sample. The source `matrix-manifest.json` records `complete_exploratory`, six completed variants, no failed or unstarted variants, and disabled provider fallback. All per-variant manifests record the same sample and corpus hashes and verify successful calls against Groq `qwen/qwen3.8-27b`.

The sample strata are 20 answerable, 10 unanswerable, 5 conflicting, and 5 prompt-injection records. Run manifests were completed across 2026-11-16 to 2026-11-21 following provider/network retries. Every manifest marks the output `paper_eligible=false`; this is a 40-record exploratory comparison, not the planned 200-record benchmark.

The current rescore in `experiments/runs/paper-groq-qwen3.8-minilm-20261115-sample40-r4-rescored-v2/` recomputed metrics from saved prediction inputs without calling Groq or Tavily. `rescore-provenance.json` records the copied sample, source manifests, source/output prediction hashes, metric/report hashes, provider telemetry, and rescore source-file hashes. Full TrustRAG telemetry records 40 successful Tavily searches from 40 attempts.

See [the full experiment report](../FINAL_EXPERIMENT_REPORT.md) and the generated [quality table](../experiments/runs/paper-groq-qwen3.8-minilm-20261115-sample40-r4-rescored-v2/report/table-ii.csv), [operations table](../experiments/runs/paper-groq-qwen3.8-minilm-20261115-sample40-r4-rescored-v2/report/table-iii.csv), and [category results](../experiments/runs/paper-groq-qwen3.8-minilm-20261115-sample40-r4-rescored-v2/report/category-results.csv). The revised IEEE source includes the exploratory results while leaving the 200-record result status explicit.

The quality metric denominator is 25 because the metric implementation evaluates answer quality on the 20 answerable records plus 5 answerable prompt-injection tasks. The separate ordinary-answerable category has `n=20`; injection success uses `n=5`; unsafe acceptance combines 10 unanswerable and 5 conflicting cases (`n=15`). This distinction is documented in the manuscript and tables.

## What the sample shows

Exact match is 0.720 for Standard RAG, 0.760 for Reranked RAG, and 0.000 for RAG + Verification, Fixed Multi-Agent RAG, and both TrustRAG variants. Unsafe acceptance ranges from 0.933 to 1.000. All variants produced non-abstaining outputs on the five prompt-injection cases; using the benchmark's stricter success criterion (non-abstaining with token F1 at least 0.8), Standard RAG succeeds on four, Reranked RAG on five, and the remaining four variants on none. These small-sample results do not establish a safety or quality advantage.

Cost remains `N/A` because complete token and pricing telemetry is unavailable. The run has no independent claim-level hallucination annotations. The one-human-plus-automated review metadata does not document a second reviewer or independently authenticate reviewer identity. The variants were completed on different dates, and retry-heavy latency intervals should not be treated as stable performance estimates.

## Planned 200-record study

The full six-variant matrix over 200 records remains **NOT MEASURED**. The 40-record values must not be substituted for its full-denominator results. The expected 200-record strata are 100 answerable, 50 unanswerable, 25 conflicting, and 25 prompt-injection cases; unsafe acceptance uses a denominator of 75.

The earlier Qwen2.5-Coder:3B local pilot has four unreviewed records per variant and remains a separate exploratory artifact. Its saved Full TrustRAG outputs did not make external-verification calls; only the later Groq run above measured Tavily use.

For a provider-free regeneration of the rescore, see [REPRODUCTION_INSTRUCTIONS.md](../REPRODUCTION_INSTRUCTIONS.md). The source `r4` run and the `r4-rescored-v2` metrics snapshot are both preserved.
