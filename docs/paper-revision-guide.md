# TrustRAG Paper Revision and Results-Fill Guide

Audit date: 2026-11-22
Paper reviewed: `docs/TrustRAG_IEEE_Revised.tex`
Scope: align the manuscript and experiment report with the reviewed dataset, completed 40-record Groq sample, and saved run manifests.

## Nov 22 update

The resumable r4 run completed all six Groq Qwen3.8-27B variants on the same
seed-42 40-record sample. The matrix is marked `complete_exploratory` and
`paper_eligible=false`; Full TrustRAG logged 40 successful Tavily searches.
The rescored report and provenance record are under
`experiments/runs/paper-groq-qwen3.8-minilm-20261115-sample40-r4-rescored-v2/`.
The revised manuscript reports these exploratory values and keeps the separate
200-record benchmark as `NOT MEASURED`. This is a complete six-variant sample,
not a results-complete 200-record paper submission.

The Nov 15 follow-up below is a historical checkpoint and is superseded by this
update.

## Nov 15 follow-up

The Nov 10 approval block below is historical. The user later authorized a
40-record exploratory run with Groq Qwen3.8-27B and Tavily for Full TrustRAG.
Attempt r2 completed baseline RAG and 34/40 reranked predictions, then failed
with `ConnectError`; exclude it. Resumable attempt r4 contains 16/40 baseline
predictions across the frozen sample and continuation files, with 0/6 complete
variants. Groq later returned a `ConnectError`; a fresh read-only models check
now returns HTTP 200. The other five variants have not started, so Tavily was
not called. No six-variant report is available. Keep the 200-record metrics
`NOT MEASURED`, and do not cite a partial sample as a completed comparison.

## Bottom line

The 200-record export in `experiments/datasets/trustrag-v4-reviewed-paper.jsonl` records one human reviewer and a passing automated consistency audit. It contains 100 answerable, 50 unanswerable, 25 conflicting, and 25 prompt-injection cases. The full 200-record six-variant prediction matrix has not completed; its accuracy, grounding, safety, calibration, latency, cost, and paired-comparison values remain `NOT MEASURED`. The 40-record Groq sample supplies preliminary measurements, but it does not satisfy the planned full-benchmark study or establish system superiority.

The Nov 10 matrix launch did not start because the approval review blocked that
command. The later user authorization covered the 40-record exploratory sample,
including Groq and conditional Tavily use. It did not authorize the full
200-record provider run.

Use `NOT MEASURED` in the manuscript draft until the benchmark produces results. Do not convert runtime confidence, consensus, similarity, or decision scores into accuracy claims.

## Values you can put in the methods now

These are implementation/configuration facts, not experimental outcomes:

| Paper item | Current value | How to describe it |
| --- | --- | --- |
| Chunk window | 400 words | Configured chunk size |
| Chunk overlap | 80 words | Configured overlap |
| Retrieval top-k | 5 chunks | Benchmark configuration |
| Reranked candidate pool | 20 candidates | Only for the reranked variant |
| Random seed | 42 | Benchmark configuration; report any actual per-run override |
| Generation temperature | 0.1 | Benchmark configuration |
| Application embedding | `gemini-embedding-2` | Application runtime setting; separate from the paper matrix |
| Paper matrix embedding | `sentence-transformers/all-MiniLM-L6-v2` | Pinned local model revision shared by the six benchmark configs |
| Paper matrix generation | Groq `qwen/qwen3.8-27b` | `generation_provider: groq`; lock runtime to Groq and verify actual provider/model telemetry |
| Consensus score weights | claim support 0.35; citation coverage 0.25; retrieval quality 0.20; critic safety 0.20 | These weights sum to 1.0; trust-assessor output is not a score component in the current consensus implementation |
| Decision labels | `answer`, `partial`, `abstain` | Claim-verification labels are `supported`, `contradicted`, `insufficient` |
| Reviewed export | 200 records | One human review plus an automated consistency audit; this is not a completed model evaluation |
| Reviewed example mix | 100 answerable, 50 unanswerable, 25 conflicting, 25 prompt-injection | Counts from the saved export; keep benchmark metrics `NOT MEASURED` until prediction runs complete |

The six paper configs request Groq (`generation_provider: groq`) with `qwen/qwen3.8-27b` and use a pinned local MiniLM embedding model. The r2/r3 paper-mode attempts failed before completing any variant. The current runner checks every successful call against the configured provider and model; inspect that recorded identity and the run eligibility flag before using results.

## Manuscript sections to change

| Section | Required revision |
| --- | --- |
| Abstract | Remove claims that the framework improves correctness, groundedness, or hallucination rates until a reviewed test set has been run. State the research question and method. Add numerical results only from the final report artifacts. |
| Contributions / claims | Separate implemented features from hypotheses. Do not claim trust scoring uses source authority or freshness: the current trust assessor is a deterministic retrieval/provenance heuristic, and its output is not part of the consensus formula. |
| System architecture | Describe the deployed path: TanStack Start/React frontend, Express/TypeScript API, FastAPI/Python AI service, MongoDB Atlas Vector Search, Backblaze B2 object storage, and Clerk authentication. Distinguish the application's embedding setting from the local embedding model used in the paper matrix. Groq is the matrix generation provider; Tavily is conditional external checking, not the document store. |
| Retrieval and chunking | State the 400-word window, 80-word overlap, top-k of 5, and the actual Atlas vector retrieval plus tenant-scoped keyword-overlap fallback. Do not call that fallback BM25. Describe hybrid lexical-semantic reranking only for the reranked benchmark variant. |
| Agent pipeline | Describe the actual query path: researcher creates claims, fact-checker labels claims against retrieved evidence, critic audits unsupported claims, deterministic consensus gates the response. The reasoner module is not invoked in the current request path. Tavily is conditional and bounded; its web results are not promoted to user-document citations and it does not re-retrieve the document corpus. |
| Trust and consensus method | Replace any formula involving source freshness/authority, an independent reasoning score, or external-verification score with the implemented score: `0.35 × claim_support + 0.25 × citation_coverage + 0.20 × retrieval_quality + 0.20 × critic_safety`. Define each component and explain the threshold rule. State that the separate trust-assessor result is currently not used by this formula. |
| Labels | Use the implementation’s exact vocabularies. Claim labels: supported / contradicted / insufficient. Final decisions: answer / partial / abstain. Do not list partially-supported or unsupported as claim labels unless the code and evaluation schema are changed first. |
| Experimental setup | Add the frozen corpus and dataset version, reviewer process, train/dev/test split, actual provider/model, prompts, seed, top-k, run revision, and sample counts from run manifests. The current decision threshold is fixed; `threshold_calibration_split` is metadata only and is not used by the runner. |
| Results and discussion | Replace result claims only after all variants finish on the same reviewed IDs and corpus. Include sample count and paired 95% bootstrap confidence intervals; discuss uncertainty and failures, not only means. |
| Limitations / conclusion | Say the operational scores are not calibrated accuracy until validated against labels. Do not claim reduced hallucination from `verifier_rejected_claim_rate` or evidence overlap; neither is an independent human hallucination/entailment annotation. |
| Author metadata / proofing | Check author names and addresses with the authors. Compile with an IEEE-compatible TeX toolchain, then inspect table widths, citations, figure placement, and page breaks before submission. |

## Table II: answer quality, grounding, safety, and calibration

The paper’s current columns need operational definitions. Recommended names:

| Existing heading | Use this measure | Rule for reporting |
| --- | --- | --- |
| Correctness | `answer_exact_match` and `answer_token_f1` | Score every answerable and prompt-injection record against its reviewed gold answer, regardless of final status. Give denominator and confidence interval. |
| Groundedness | `citation_precision`, `citation_recall`, and `grounded_answer_rate` | Compare cited/retrieved chunk IDs with reviewed gold evidence. Call this evidence overlap, not proof that every claim is entailed. |
| Hallucination Rate | Human-labelled unsupported-claim rate, only if claim-level human annotations are collected | If not annotated, rename this to `unsafe_acceptance_rate` and label it an operational safety proxy, not a hallucination rate. Report `verifier_rejected_claim_rate` separately as system behavior. |
| Recall@K | `retrieval_recall_at_k`, with `K=5` | Fraction of reviewed gold evidence IDs recovered in the first five retrieved chunks. State the corpus and denominator. |
| ECE | `expected_calibration_error` plus `brier_score` | Compare the operational decision score with gold answerability labels and state the binning rule. This evaluation does not fit a threshold. |
| Abstention Quality | `abstention_coverage`, `coverage`, and `selective_risk` | Report correct abstention on unsafe examples, fraction answered overall, and error among accepted answerable answers. Define the unsafe categories. |

Keep the paper’s comparison rows consistent with the actual experiment matrix. It has six system configurations, not five:

1. Standard RAG (`baseline-rag`)
2. Reranked RAG (`reranked-rag`)
3. RAG + typed verification (`rag-verification`)
4. Fixed multi-agent RAG (`multi-agent-rag`)
5. TrustRAG without external verification (`trustrag-no-external`)
6. Full TrustRAG with conditional external verification (`trustrag`)

Until the run artifacts exist, the cells below must remain `NOT MEASURED`:

| System | Exact match | Token F1 | Recall@5 | Citation precision | Citation recall | Unsafe acceptance rate | Abstention coverage | ECE |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Standard RAG | NOT MEASURED | NOT MEASURED | NOT MEASURED | NOT MEASURED | NOT MEASURED | NOT MEASURED | NOT MEASURED | NOT MEASURED |
| Reranked RAG | NOT MEASURED | NOT MEASURED | NOT MEASURED | NOT MEASURED | NOT MEASURED | NOT MEASURED | NOT MEASURED | NOT MEASURED |
| RAG + verification | NOT MEASURED | NOT MEASURED | NOT MEASURED | NOT MEASURED | NOT MEASURED | NOT MEASURED | NOT MEASURED | NOT MEASURED |
| Fixed multi-agent RAG | NOT MEASURED | NOT MEASURED | NOT MEASURED | NOT MEASURED | NOT MEASURED | NOT MEASURED | NOT MEASURED | NOT MEASURED |
| TrustRAG without external verification | NOT MEASURED | NOT MEASURED | NOT MEASURED | NOT MEASURED | NOT MEASURED | NOT MEASURED | NOT MEASURED | NOT MEASURED |
| Full TrustRAG | NOT MEASURED | NOT MEASURED | NOT MEASURED | NOT MEASURED | NOT MEASURED | NOT MEASURED | NOT MEASURED | NOT MEASURED |

Put confidence intervals and sample/denominator counts in the final table or a companion table. If the page is too wide, split answer quality from safety/calibration rather than dropping metrics or shrinking the text until it is unreadable.

## Table III: latency and orchestration

Define latency as end-to-end time per query and report mean, p50, and p95. Add provider cost per query if the run has defensible token/pricing inputs. For the current single `Verification Rate` column, clarify what is counted; preferably split it into:

- `internal_claim_verification_rate`: queries with at least one typed claim-verifier call divided by completed queries.
- `external_search_rate`: queries with an actual Tavily call divided by completed queries.

Keep `llm_calls_per_query` and `retrieval_calls_per_query` as measured averages from run predictions. Report counts for the same six variants and test examples used in Table II.

Do **not** enter the PDF’s apparent 0%/100% design assumptions as measured outcomes. A configured policy does not prove that the call occurred on every request. Full TrustRAG’s external verification is conditional, so its external-search rate is not inherently 100%.

| System | Latency mean / p50 / p95 | LLM calls/query | Internal verification rate | External search rate | Retrieval calls/query | Cost/query |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Standard RAG | NOT MEASURED | NOT MEASURED | NOT MEASURED | NOT MEASURED | NOT MEASURED | NOT MEASURED |
| Reranked RAG | NOT MEASURED | NOT MEASURED | NOT MEASURED | NOT MEASURED | NOT MEASURED | NOT MEASURED |
| RAG + verification | NOT MEASURED | NOT MEASURED | NOT MEASURED | NOT MEASURED | NOT MEASURED | NOT MEASURED |
| Fixed multi-agent RAG | NOT MEASURED | NOT MEASURED | NOT MEASURED | NOT MEASURED | NOT MEASURED | NOT MEASURED |
| TrustRAG without external verification | NOT MEASURED | NOT MEASURED | NOT MEASURED | NOT MEASURED | NOT MEASURED | NOT MEASURED |
| Full TrustRAG | NOT MEASURED | NOT MEASURED | NOT MEASURED | NOT MEASURED | NOT MEASURED | NOT MEASURED |

## What must happen before replacing `NOT MEASURED`

1. The frozen 200-row export already contains questions, gold answers, answerability labels, and gold evidence IDs; its metadata and record equivalence pass the runner's checks. Conduct a semantic audit of answer/evidence alignment and report the limitation of the one-human-plus-automated protocol. If the venue requires independent double review, obtain and record a second human review.
2. Keep the review protocol precise. Automated consistency checks do not substitute for a human review and do not independently attest the reviewer's identity. Keep private source text and credentials out of artifacts.
3. Freeze/hash the corpus, dataset, prompts, configs, and actual model/provider. Confirm telemetry records the provider actually used, not just the configured model string.
4. Fix the test set and run all six variants on the same question IDs, corpus, retrieval settings, and seed. Run ablations if the paper claims the effect of individual components.
5. Calibrate the abstention threshold on development data only. Do not tune against the test results.
6. Generate metrics and paired bootstrap intervals from the saved run outputs. Confirm each report’s `paper_eligible` status, sample counts, model/provider, revision, and dataset/config hashes.
7. Replace the manuscript tables from the generated report files, then verify every number against the CSV/TeX/JSON artifacts and retain the run manifest with the paper materials.

After explicit authorization to transmit the benchmark content to the configured external services, use the six-variant runner with the reviewed export and its matching v4 corpus manifest:

```powershell
$env:LLM_PROVIDER = 'groq_free'
ai-service/.venv/Scripts/python.exe -m experiments.run_matrix `
  --dataset experiments/datasets/trustrag-v4-reviewed-paper.jsonl `
  --manifest experiments/datasets/trustrag-public-candidate-v4/trustrag-v1.manifest.json `
  --output-dir experiments/runs/paper-groq-qwen3.8-minilm-20261110-r1
```

This setting prevents automatic generation-provider fallback. Preserve the complete raw outputs, manifests, and any failures; do not replace failed variants with another model. The runner creates all six variants and the comparison report.

## Suggested wording for the current draft

Until the experiments are complete, use language such as:

> We implement an evidence-gated multi-agent RAG pipeline and define a comparison against single-pass, reranked, verification, and fixed multi-agent baselines. The reviewed dataset is available, but the six prediction runs are incomplete; this draft therefore makes no full-benchmark claim about answer quality, safety, calibration, or latency.

Replace this status wording with actual findings only after the reviewed benchmark and all six runs are complete. A paper with `NOT MEASURED` tables is a working draft, not a results-complete research paper.

## Source files checked

- `docs/research-scope.md`
- `experiments/README.md`
- `experiments/reports/README.md`
- `experiments/configs/*.json`
- `experiments/datasets/trustrag-project-draft.jsonl`
- `experiments/datasets/trustrag-v1.manifest.json`
- `ai-service/app/api/rag.py`
- `ai-service/app/consensus/decision.py`
- `ai-service/app/consensus/engine.py`
- `ai-service/app/agents/schemas.py`
- `ai-service/app/core/llm_router.py`
