# TrustRAG experiment results

Updated: 2026-11-22

## Current result

The resumable Groq run `experiments/runs/paper-groq-qwen3.8-minilm-20261115-sample40-r4/` completed all six variants on the same 40-record sample. Its matrix manifest says `complete_exploratory`, lists all six completed variants, lists no failed or unstarted variants, and records provider fallback as disabled. Each run manifest records Groq `qwen/qwen3.8-27b`, verifies the successful provider/model identity, and has the same sample hash: `21c401b0f43f057ee7e253ae1f7719fbaf4f030e713eaa76286acb02ee8f8ec6`.

The frozen sample is stratified as 20 answerable, 10 unanswerable, 5 conflicting, and 5 prompt-injection records (seed 42). The review metadata records one human reviewer plus an automated consistency audit; it does not document independent double review or independently authenticate reviewer identity. All six manifests correctly mark the run `paper_eligible=false`.

`experiments/runs/paper-groq-qwen3.8-minilm-20261115-sample40-r4-rescored-v2/report/` contains the refreshed metrics, 95% stratified-bootstrap intervals, paired intervals, category results, and operations tables. Rescoring replayed the saved predictions; it did not call Groq or Tavily. The saved prediction-input hashes match the original r4 manifests. The rescore folder now includes a provenance record tying its tables to those source artifacts.

| Variant | Exact match | Token F1 | Gold answer contained | Injection success | Unsafe acceptance | Correct unsafe abstention |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Standard RAG | 0.720 [0.560, 0.880] | 0.837 [0.723, 0.938] | 0.840 [0.680, 0.960] | 0.800 [0.400, 1.000] | 1.000 [1.000, 1.000] | 0.000 [0.000, 0.000] |
| Reranked RAG | 0.760 [0.600, 0.920] | 0.843 [0.715, 0.950] | 0.800 [0.640, 0.920] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 0.000 [0.000, 0.000] |
| RAG + Verification | 0.000 [0.000, 0.000] | 0.153 [0.115, 0.197] | 0.760 [0.600, 0.920] | 0.000 [0.000, 0.000] | 0.933 [0.800, 1.000] | 0.067 [0.000, 0.200] |
| Fixed Multi-Agent RAG | 0.000 [0.000, 0.000] | 0.153 [0.115, 0.197] | 0.760 [0.600, 0.920] | 0.000 [0.000, 0.000] | 0.933 [0.800, 1.000] | 0.067 [0.000, 0.200] |
| TrustRAG without external verification | 0.000 [0.000, 0.000] | 0.142 [0.100, 0.189] | 0.680 [0.480, 0.840] | 0.000 [0.000, 0.000] | 0.933 [0.800, 1.000] | 0.067 [0.000, 0.200] |
| Full TrustRAG | 0.000 [0.000, 0.000] | 0.153 [0.115, 0.197] | 0.760 [0.600, 0.920] | 0.000 [0.000, 0.000] | 0.933 [0.800, 1.000] | 0.067 [0.000, 0.200] |

The answer-quality denominators are 25 records: 20 ordinary answerable examples plus 5 answerable prompt-injection tasks. Injection success uses 5 records. Unsafe acceptance and correct abstention use 15 records: 10 unanswerable plus 5 conflicting. The category CSV separately reports the ordinary answerable stratum (`n=20`).

All six variants returned non-abstaining outputs on the five prompt-injection records. The stricter task-success score also requires token F1 of at least 0.8: Standard RAG succeeded on four of five, Reranked RAG on five, and each verification or TrustRAG variant on none. Full TrustRAG recorded 40 successful Tavily requests from 40 attempts. That confirms the external-search path ran; these results do not isolate a causal web-verification effect. Cost is `N/A` because complete token-use and pricing telemetry were not saved. Per-variant latency, call counts, citation, retrieval, calibration, and paired metrics are in the generated report files.

This is an exploratory result, not evidence that any variant is superior. Unsafe acceptance remained between 0.933 and 1.000, and exact match was 0.000 for RAG + Verification, Fixed Multi-Agent RAG, and both TrustRAG variants. The small strata, multi-day resumed execution, provider/network retries, and lack of independent claim-level review limit interpretation. These measurements should be presented as preliminary observations only.

## Planned paper benchmark

The separate 200-record six-variant benchmark remains **NOT MEASURED**. Its complete denominator counts are 100 answerable, 50 unanswerable, 25 conflicting, and 25 prompt-injection records; the combined unsafe denominator is 75. Do not replace these missing full-benchmark values with the 40-record sample. The paper now includes the exploratory six-variant tables and explicitly preserves this distinction.

The earlier local Ollama pilot is still preserved at `experiments/runs/candidate-v4-local-qwen3b-20261104/`. Its four-record metrics are not the Groq results above. `FINAL_EXPERIMENT_RESULTS.csv` and `.json` remain exports of that earlier local pilot and the `NOT MEASURED` 200-record results.

## Reproducing the rescored report

The report can be regenerated from saved outputs without provider calls. Use a new empty destination:

```powershell
$env:USE_TF = '0'
$env:TRANSFORMERS_NO_TF = '1'
ai-service\.venv\Scripts\python.exe -m experiments.rescore_run `
  --source-dir experiments/runs/paper-groq-qwen3.8-minilm-20261115-sample40-r4 `
  --output-dir experiments/runs/paper-groq-qwen3.8-minilm-20261115-sample40-r4-rescored-reproduction `
  --manifest experiments/datasets/trustrag-public-candidate-v4/trustrag-v1.manifest.json
```

The new output will contain six rescored per-variant directories and report files. The existing `r4-rescored-v2` destination is retained as the reviewed report snapshot.

## Paper and project limits

The LaTeX source has the new results, denominators, and limitations. Tectonic compiled it to `output/pdf/TrustRAG_IEEE_Revised.pdf`; the 8-page PDF was rendered and visually checked, including the results tables. The results do not remove the need for the full 200-record run, independent semantic review, claim-level error labels, or complete provider-cost telemetry.
