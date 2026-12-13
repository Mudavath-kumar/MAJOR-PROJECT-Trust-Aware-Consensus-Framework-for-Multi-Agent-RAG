# TrustRAG Reproduction Instructions

## Confirm the source revision

Run these commands from the repository checkout root in PowerShell:

```powershell
git remote -v
git fetch origin
git rev-parse HEAD
git rev-parse origin/main
```

The audit snapshot was fetched at `31b1856eaf5bb923490fe4406b5cbe85f04aa1d9`. Preserve local research artifacts and inspect `git status --short` before changing or resetting anything.

## Start local services

Run each command in a separate PowerShell window from the repository root. Configure local environment files first; do not paste credentials into reports.

```powershell
npm run dev
```

```powershell
npm run backend:dev
```

```powershell
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --app-dir ai-service
```

The AI server was run without `--reload` because reload startup failed in this Windows environment. Verify `http://localhost:5173/`, `http://localhost:3001/api/v1/health`, and `http://localhost:8000/health`. A health response does not prove successful generation, indexing, or authenticated application behavior.

## Run verified tests and builds

```powershell
npm run build
npm run build --prefix backend
Set-Location ai-service
python -m pytest -p no:cacheprovider --basetemp ..\.pytest-tmp-ai-final-20261106-r2 -q
Set-Location ..
```

Run the backend, root JavaScript/TypeScript, and experiment suites using the commands recorded in their package/test configuration. The completed snapshot results are listed in `FINAL_IMPLEMENTATION_REPORT.md`.

## Re-export saved experimental results

```powershell
python experiments\export_final_results.py
```

This only transforms existing saved pilot tables/manifests. It does not call a model or claim a full benchmark. It writes `FINAL_EXPERIMENT_RESULTS.csv` and `.json`, leaving the frozen dataset and pilot predictions unchanged.

## Full benchmark status

**External-data boundary:** Groq receives benchmark questions and retrieved
passages for generation and verification. When enabled, Tavily receives the
query only; retrieved passages are not sent to Tavily. The verifier LLM may
receive the query, selected-document context, and returned web snippets.
Obtain authorization for the specific dataset size and destinations before a
run. Authorization for a sample does not automatically authorize the full
dataset. The benchmark must use the explicit Groq-only provider mode so
provider errors fail the run instead of falling back to another model.

The six paper configs request `qwen/qwen3.8-27b` and the pinned local MiniLM embedding model. The saved paper-mode full-matrix attempts r2 and r3 both ended partial with zero completed variants: r2 recorded one HTTP 400 and five HTTP 429 errors; r3 recorded six HTTP 429 errors. A separate baseline-only probe recorded a successful Groq call followed by an output-schema failure; it is not a completed matrix. No paid-provider attempt is recorded.

Those Nov 6 paper-mode failures are historical. Later, the user authorized a
40-record exploratory sample. Attempts through Nov 15 are preserved separately;
r4 was subsequently resumed to completion:

| Attempt | Recorded progress | Outcome |
| --- | --- | --- |
| `paper-groq-qwen3.8-minilm-20261114-sample40-r5` | 4 baseline predictions | Stopped on Groq HTTP 429; no variant completed |
| `paper-groq-qwen3.8-minilm-20261115-sample40-r1` | 27 baseline predictions | Baseline read timeout; interrupted; no comparison report |
| `paper-groq-qwen3.8-minilm-20261115-sample40-r2` | baseline 40/40; reranked 34/40 | Failed with network `ConnectError` on remaining variants; exclude, no comparison report |
| `paper-groq-qwen3.8-minilm-20261115-sample40-r3` | baseline 7/40 | Failed after Groq rate-limit/network errors; exclude |
| `paper-groq-qwen3.8-minilm-20261115-sample40-r4` | 40/40 for all six variants; Full TrustRAG Tavily 40/40 successful | `complete_exploratory`; provider/model verified; fallback disabled; `paper_eligible=false` |

Do not combine predictions across r1-r3. The completed r4 matrix manifest
records all six variants on the same seed-42 sample hash, and the per-variant
manifests verify successful provider/model identity. The run completed across
2026-11-16 to 2026-11-21 after provider/network retries. Its refreshed metrics
are in `experiments/runs/paper-groq-qwen3.8-minilm-20261115-sample40-r4-rescored-v2/`;
`rescore-provenance.json` ties each table to its source predictions and
manifests. The exploratory report is separate from the 200-record benchmark.

Each of the six configs declares `generation_provider: groq`. Paper mode records the configured provider/model and fails closed when a successful generation call came from another provider or model. Set `$env:LLM_PROVIDER='groq_free'` in that PowerShell process; this prevents automatic fallback to another model. Use the reviewed export and its matching v4 corpus manifest, preserve provider errors, and choose a new output directory:

```powershell
$env:LLM_PROVIDER = 'groq_free'
ai-service\.venv\Scripts\python.exe -m experiments.run_matrix `
  --dataset experiments/datasets/trustrag-v4-reviewed-paper.jsonl `
  --manifest experiments/datasets/trustrag-public-candidate-v4/trustrag-v1.manifest.json `
  --output-dir experiments/runs/paper-groq-qwen3.8-minilm-20261110-r1
```

This command runs the full 200-record matrix; it is distinct from the approved
40-record exploratory sample. Do not describe four-record Ollama pilots as a
full benchmark.

For a new fixed 40-record exploratory sample, run the dedicated sampler with a
new output directory. Use that same output path with `--resume` to continue a
partial run:

```powershell
$env:LLM_PROVIDER = 'groq_free'
$env:USE_TF = '0'
$env:TRANSFORMERS_NO_TF = '1'
ai-service\.venv\Scripts\python.exe -m experiments.run_sampled_matrix `
  --dataset experiments/datasets/trustrag-v4-reviewed-paper.jsonl `
  --manifest experiments/datasets/trustrag-public-candidate-v4/trustrag-v1.manifest.json `
  --output-dir "experiments/runs/paper-groq-qwen3.8-minilm-$((Get-Date).ToString('yyyyMMdd-HHmmss'))-sample40"
```

The sample contains 20 answerable, 10 unanswerable, 5 conflicting, and 5
prompt-injection records (seed 42). Treat its estimates as exploratory; the
conflict and injection strata are too small for stable category-level claims.
The sampler pins one Groq model and seed, disables provider fallback, requests
JSON-object output, and validates each response locally against agent schemas
before recording a prediction. Install
`ai-service/requirements.txt` and `experiments/requirements.txt` into the Python
environment used by the sampler, and ensure the pinned MiniLM model revision is
cached locally. Set `USE_TF=0` and `TRANSFORMERS_NO_TF=1` to use the verified
PyTorch embedding path without loading TensorFlow. On HTTP 429, the sampler
retries the same model once when the longest applicable provider reset delay is at most 60 seconds.
For longer reset windows, it saves a per-query checkpoint and exits that
variant instead of holding a Windows command session open. Rerun the same
output path with `--resume` after the provider reset interval to continue
without repeating completed records. Read timeouts retry once. Provider-attempt
telemetry remains with each prediction and failed-attempt details are recorded
in the run's error manifests.

Regenerate the exploratory report from saved predictions, without provider
calls, using a new empty destination:

```powershell
$env:USE_TF = '0'
$env:TRANSFORMERS_NO_TF = '1'
ai-service\.venv\Scripts\python.exe -m experiments.rescore_run `
  --source-dir experiments/runs/paper-groq-qwen3.8-minilm-20261115-sample40-r4 `
  --output-dir experiments/runs/paper-groq-qwen3.8-minilm-20261115-sample40-r4-rescored-reproduction `
  --manifest experiments/datasets/trustrag-public-candidate-v4/trustrag-v1.manifest.json
```

The command replays the six saved `predictions-input.jsonl` files and writes
updated metric and report artifacts. It checks that rescoring preserves each
source prediction hash. Do not point it at the existing non-empty `r4-rescored-v2`
directory; the program refuses to overwrite it.

To resume a future incomplete sample run, use its exact original output path
with `experiments.run_sampled_matrix --resume`; do not resume the completed r4
matrix or combine partial attempts from other directories.
Groq documents JSON-object support for [Qwen 3.8 27B](https://console.groq.com/docs/model/qwen/qwen3.8-27b)
and its rate-limit headers and retry semantics in the [rate-limits guide](https://console.groq.com/docs/rate-limits).
Initial runs require a new or empty output directory. Resume reuses the same
directory only after validating its frozen sample and config copies.

## Paper PDF

`docs/TrustRAG_IEEE_Revised.tex` is the source. With Tectonic installed, compile it from the repository root:

```powershell
tectonic --outdir output/pdf docs/TrustRAG_IEEE_Revised.tex
```

The verified 8-page output is [TrustRAG_IEEE_Revised.pdf](output/pdf/TrustRAG_IEEE_Revised.pdf). It was rendered and visually checked; the result tables fit within the page and no text is clipped. Recheck the PDF after changing the manuscript.
