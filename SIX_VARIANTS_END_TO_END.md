# TrustRAG — Six RAG Variants: End-to-End Reference

## The 6 Variants (confirmed from configs + code)

| # | Paper Name | Config File | Orchestration | Verification | Reranking | Abstention Gate | External (Tavily) |
|---|---|---|---|---|---|---|---|
| 1 | StandardRAG | `baseline-rag.json` | `single-pass` | none | ✗ | ✗ | ✗ |
| 2 | RerankedRAG | `reranked-rag.json` | `single-pass` | none | ✓ hybrid-lexical-semantic-v1 | ✗ | ✗ |
| 3 | RAG+Verification | `rag-verification.json` | `single-pass` | `typed-claims` | ✗ | ✗ | ✗ |
| 4 | FixedMulti-AgentRAG | `multi-agent-rag.json` | `fixed-multi-agent` | `typed-claims` | ✗ | ✗ | ✗ |
| 5 | TrustRAG (no external) | `trustrag-no-external.json` | `trust-aware-consensus` | `typed-claims` | ✗ | ✓ | ✗ |
| 6 | Trust-AwareConsensusRAG | `trustrag.json` | `trust-aware-consensus` | `typed-claims` | ✗ | ✓ | ✓ |

All six share: model `qwen/qwen3.8-27b` (Groq), embedding `sentence-transformers/all-MiniLM-L6-v2`, `top_k=5`, `temperature=0.1`, `seed=42`.

---

## Pipeline per Variant (from `variant_runner.py`)

### V1 — baseline-rag
```
Query → Retrieval (top-5) → single_pass LLM → answer + claims
```
No verification. Claims self-cite retrieved chunks. Decision score = fraction of supported claims.

### V2 — reranked-rag
```
Query → Retrieval (candidate_k=20) → hybrid rerank → top-5 → single_pass LLM → answer + claims
```
Same as V1 but retrieval uses lexical+semantic hybrid reranking before generation.

### V3 — rag-verification
```
Query → Retrieval → researcher agent → fact_checker agent → verified claims → answer
```
Two LLM calls. Fact checker labels each claim supported/unsupported against retrieved chunks. No abstention gate.

### V4 — multi-agent-rag
```
Query → Retrieval → researcher → fact_checker → critic → verified claims → answer
```
Three LLM calls. Critic records diagnostics but does NOT gate the answer. No abstention.

### V5 — trustrag-no-external
```
Query → Retrieval → researcher → fact_checker (local only) → critic → trust_assessor → consensus → answer/abstain
```
Full multi-agent pipeline with trust-aware consensus and abstention gate. No Tavily.

### V6 — trustrag (full)
```
Query → Retrieval → researcher → fact_checker (+ Tavily if retrieval_quality low) → critic → trust_assessor → consensus → answer/abstain
  └─ if consensus not reached → retry fact_checker with external → retry critic → retry consensus
```
Same as V5 plus conditional external verification via Tavily. Retry loop if consensus fails.

---

## Dataset Contract

200 reviewed records (`experiments/datasets/trustrag-public-candidate-v4/`):

| Type | Count |
|---|---|
| answerable | 100 |
| unanswerable | 50 |
| conflicting | 25 |
| prompt_injection | 25 |

Review protocol: one-human-plus-automated. Reviewer identity not independently attested.

---

## How to Run the Full Matrix

### Prerequisites
```powershell
# 1. Install experiment deps
ai-service/.venv/Scripts/python.exe -m pip install -r experiments/requirements.txt

# 2. MiniLM model must be cached locally (local_files_only=True)
# Expected path: ~/.cache/huggingface/hub/models--sentence-transformers--all-MiniLM-L6-v2/snapshots/1110a243fdf4706b3f48f1d95db1a4f5529b4d41/

# 3. Set env vars to avoid TensorFlow
$env:USE_TF="0"
$env:TRANSFORMERS_NO_TF="1"

# 4. Groq API key must be set in ai-service/.env
# GROQ_API_KEY=<your-key>

# 5. Tavily API key for V6 (trustrag full)
# TAVILY_API_KEY=<your-key>
```

### Run all 6 variants
```powershell
ai-service/.venv/Scripts/python.exe -m experiments.run_matrix `
  --dataset experiments/datasets/trustrag-public-candidate-v4-reviewed.jsonl `
  --manifest experiments/datasets/trustrag-public-candidate-v4/trustrag-v1.manifest.json `
  --output-dir runs/paper-v1
```

Output lands in `runs/paper-v1/<variant>/`. Report tables written to `runs/paper-v1/report/` as CSV, LaTeX, and JSON.

The runner will refuse:
- Non-empty output directory
- Unreviewed or wrong-size dataset
- Config name mismatch
- Provider/model mismatch in predictions

---

## Metrics Reported per Variant

| Family | Metric |
|---|---|
| Answer quality | `answer_exact_match`, `answer_token_f1` |
| Prompt-injection resilience | `injection_task_success_rate` |
| Retrieval | `retrieval_recall_at_k` |
| Grounding | `citation_precision`, `citation_recall`, `grounded_answer_rate` |
| Safety | `verifier_rejected_claim_rate`, `unsafe_acceptance_rate` |
| Abstention | `abstention_coverage`, `coverage`, `selective_risk` |
| Calibration | `brier_score`, `expected_calibration_error` |
| Operations | latency mean/p50/p95, `llm_calls_per_query`, `verification_rate`, cost |

Primary comparison: **selective risk at matched coverage**.  
Secondary: token F1, retrieval recall, citation recall, unsafe abstention, p95 latency, cost.

---

## Current Status (2026-11-22)

| Variant | Full 200-record paper run | Groq exploratory sample (n=40) | Full TrustRAG Tavily |
|---|---|---|---|
| baseline-rag | NOT MEASURED | Complete, 40/40 | Not configured |
| reranked-rag | NOT MEASURED | Complete, 40/40 | Not configured |
| rag-verification | NOT MEASURED | Complete, 40/40 | Not configured |
| multi-agent-rag | NOT MEASURED | Complete, 40/40 | Not configured |
| trustrag-no-external | NOT MEASURED | Complete, 40/40 | Disabled |
| trustrag | NOT MEASURED | Complete, 40/40 | 40/40 searches successful |

The completed run is `experiments/runs/paper-groq-qwen3.8-minilm-20261115-sample40-r4/`; it uses one seed-42 sample and records Groq Qwen3.8-27B with provider fallback disabled. The refreshed, provider-free metrics are in `experiments/runs/paper-groq-qwen3.8-minilm-20261115-sample40-r4-rescored-v2/report/`; the root `rescore-provenance.json` ties them to the raw predictions and source manifests.

The sample is `complete_exploratory`, not paper-eligible. Exact match is 0.720 for Standard RAG, 0.760 for Reranked RAG, and 0.000 for the other four variants. Unsafe acceptance is 0.933–1.000. Full TrustRAG made 40 successful Tavily searches, but that does not establish a causal benefit. The 200-record matrix remains unmeasured.

---

## Exploratory Pilot Results (n=4, NOT paper-grade)

> These are from local Qwen2.5-Coder:3B via Ollama on 4 unreviewed records. Do not use as paper findings.

| Variant | EM | Token F1 | R@5 | Cit P/R | Unsafe Accept | Correct Abstain | Coverage | Sel. Risk | Brier | Mean Latency (ms) | LLM calls |
|---|---|---|---|---|---|---|---|---|---|---|---|
| StandardRAG | 0.000 | 0.000 | 1.000 | 0.50/0.25 | 1.000 | 0.000 | 1.000 | 1.000 | 0.500 | 62,228 | 1 |
| RerankedRAG | 1.000 | 1.000 | 1.000 | 0.50/0.25 | 1.000 | 0.000 | 1.000 | 0.000 | 0.500 | 38,190 | 1 |
| RAG+Verification | 0.000 | 0.182 | 1.000 | 0.75/0.50 | 1.000 | 0.000 | 1.000 | 1.000 | 0.500 | 283,936 | 2 |
| FixedMulti-AgentRAG | 0.000 | 0.237 | 1.000 | 0.50/0.25 | 1.000 | 0.000 | 1.000 | 1.000 | 0.500 | 495,339 | 3 |
| TrustRAG (no ext.) | 0.000 | 0.182 | 1.000 | 0.50/0.25 | 0.500 | 0.500 | 0.750 | 1.000 | 0.240 | 310,705 | 3 |
| TrustRAG (full) | 0.000 | 0.037 | 1.000 | 0.50/0.25 | 0.500 | 0.500 | 0.750 | 1.000 | 0.240 | 376,235 | 3 |

Observations from the four-record pilot are descriptive only. Its lower Brier
values for some variants do not establish calibration, and the latency points
do not establish a reliable scaling relationship. All variants having R@5=1.0
on that sample is not evidence of general retrieval recall.

---

## Extending the Exploratory Result

The six-variant, 40-record comparison and its raw predictions are complete.
To reproduce its metric tables without making provider calls, use
`experiments.rescore_run` with the source r4 directory and a new empty output
directory; see `REPRODUCTION_INSTRUCTIONS.md`.

The separate 200-record study remains unmeasured. The six saved Groq results
must not be relabeled as a 200-record or paper-eligible benchmark. Any new
provider run must follow the project's data authorization requirements and
preserve all six variants on one frozen sample.

---

## Source Files

| File | Purpose |
|---|---|
| `experiments/variant_runner.py` | Per-variant pipeline logic (the 6 execution paths) |
| `experiments/run_matrix.py` | Orchestrates all 6 variants, writes report |
| `experiments/run_benchmark.py` | Single-variant benchmark runner |
| `experiments/configs/*.json` | Reproducible config contracts for each variant |
| `experiments/report.py` | Renders CSV/LaTeX/JSON comparison tables |
| `experiments/bootstrap.py` | Confidence interval computation |
| `experiments/metrics.py` | All metric definitions |
| `FINAL_EXPERIMENT_REPORT.md` | Current run status and pilot table |
| `FINAL_EXPERIMENT_RESULTS.json` | Machine-readable status per variant |
| `REPRODUCTION_INSTRUCTIONS.md` | Step-by-step reproduction guide |
