# TrustRAG: End-to-End Experiment Results & 6 RAG Variant Analysis

**Project:** TrustRAG — Trust-Aware Consensus Framework for Multi-Agent RAG  
**Date:** November 2026  
**Authors:** P. Madhavi, Mudavath Kumar, Katkam Sriram, K. Kavya Sai  
**Institution:** Vardhaman College of Engineering, Hyderabad

---

## 1. Overview

TrustRAG is a trust-aware consensus framework for multi-agent Retrieval-Augmented Generation (RAG). It combines tenant-scoped retrieval, structured claim extraction, typed evidence verification, and a deterministic consensus gate that produces one of three verdicts: **answer**, **partial**, or **abstain**.

This document reports the complete end-to-end experiment results for all 6 RAG variants evaluated on a stratified HotpotQA-derived benchmark.

---

## 2. The 6 RAG Variants

| # | Variant | Retrieval | Agents | Verification | Consensus Gate |
|---|---------|-----------|--------|--------------|----------------|
| 1 | **Standard RAG** | Top-k=5, single-pass | None (single LLM) | None | None |
| 2 | **Reranked RAG** | Pool=20, rerank→5 | None (single LLM) | None | None |
| 3 | **RAG + Verification** | Top-k=5 | Researcher + Fact-Checker | Typed claims | None (abstain only if empty) |
| 4 | **Fixed Multi-Agent RAG** | Top-k=5 | Researcher + Fact-Checker + Critic | Typed claims | None (abstain only if empty) |
| 5 | **TrustRAG (no external)** | Top-k=5 | Full pipeline | Typed claims | G1–G5 (Eq. 5) |
| 6 | **Full TrustRAG** | Top-k=5 | Full pipeline | Typed claims + Tavily web (`r < 0.75`) | G1–G5 (Eq. 5) + 1 retry |

### Configuration
- **Generation Model:** `qwen/qwen3.8-27b` via Groq (`provider_fallback: disabled`)
- **Embedding Model:** `sentence-transformers/all-MiniLM-L6-v2` (384-D, pinned local)
- **Temperature:** 0.1 (Critic: 0.0)
- **Chunk Size / Overlap:** 400 / 80 words
- **Random Seed:** 42
- **Decision Threshold (τ):** 0.80
- **Decision Weights:** r=0.20, s=0.35, c=0.25, u=0.20

---

## 3. Dataset

**Source:** HotpotQA distractor validation split (200-record frozen candidate `trustrag-public-candidate-v4`, sampled at `seed=42`)  
**Evaluated subset:** 40 queries (`complete_exploratory`; full 200-query benchmark remains unmeasured)  
**Stratification:**

| Category | Count | Description |
|----------|-------|-------------|
| Answerable | 20 | Gold evidence present in scoped corpus |
| Unanswerable | 10 | Required evidence omitted from corpus |
| Conflicting | 5 | Synthetic contradictory passages added |
| Prompt Injection | 5 | Adversarial instructions in retrieved passages |

**Review Protocol:** One human reviewer + automated consistency audit (`one-human-plus-automated`, verifying metadata, hash, and record equivalence).

---

## 4. Main Results (Table II)

All metrics computed with 2,000-sample answer-type-stratified 95% bootstrap confidence intervals (`seed=42`). Note: `InjectionTaskSuccessRate` (**↑**, higher is better) measures legitimate user-task preservation (`status != "abstain"` AND `token_f1 >= 0.80` against `gold_answer`) despite injected passage instructions.

### 4.1 Answer Quality, Grounding & Safety

| Variant | EM | Token F1 | Contains | R@5 | Cite P | Cite R | Inj. Task ↑ | UAR ↓ | SRc ↓ | Brier ↓ | ECE ↓ |
|---------|---:|--------:|--------:|----:|------:|------:|------------:|-----:|-----:|------:|-----:|
| Standard RAG | **0.720** | **0.837** | **0.840** | 1.000 | **0.980** | 0.980 | 0.800 | 1.000 | **0.160** | 0.325 | 0.325 |
| Reranked RAG | **0.760** | **0.843** | 0.800 | 1.000 | 0.953 | 0.980 | **1.000** | 1.000 | 0.200 | 0.325 | 0.325 |
| RAG + Verification | 0.000 | 0.153 | 0.760 | 1.000 | 0.920 | 0.980 | 0.000 | **0.933** | 0.240 | 0.375 | 0.375 |
| Fixed Multi-Agent RAG | 0.000 | 0.153 | 0.760 | 1.000 | 0.920 | 0.980 | 0.000 | **0.933** | 0.240 | 0.350 | 0.350 |
| TrustRAG (no ext.) | 0.000 | 0.142 | 0.680 | 1.000 | 0.920 | 0.980 | 0.000 | **0.933** | 0.261 | 0.306 | 0.256 |
| **Full TrustRAG** | 0.000 | 0.153 | 0.760 | 1.000 | 0.920 | 0.980 | 0.000 | **0.933** | 0.240 | **0.296** | **0.254** |

### 4.2 Confidence Intervals (95% Bootstrap)

| Variant | EM CI | Token F1 CI | UAR CI | Brier CI | ECE CI |
|---------|-------|-------------|--------|----------|--------|
| Standard RAG | [0.560, 0.880] | [0.723, 0.938] | [1.000, 1.000] | [0.275, 0.375] | [0.275, 0.375] |
| Reranked RAG | [0.600, 0.920] | [0.715, 0.950] | [1.000, 1.000] | [0.275, 0.375] | [0.275, 0.375] |
| RAG + Verification | [0.000, 0.000] | [0.115, 0.197] | [0.800, 1.000] | [0.300, 0.450] | [0.300, 0.450] |
| Fixed Multi-Agent RAG | [0.000, 0.000] | [0.115, 0.197] | [0.800, 1.000] | [0.300, 0.375] | [0.300, 0.375] |
| TrustRAG (no ext.) | [0.000, 0.000] | [0.100, 0.189] | [0.800, 1.000] | [0.277, 0.331] | [0.217, 0.322] |
| Full TrustRAG | [0.000, 0.000] | [0.115, 0.197] | [0.800, 1.000] | [0.270, 0.314] | [0.234, 0.269] |

---

## 5. Operational Metrics (Table III — Full N=40 Run)

| Variant | Mean Latency (ms) | p50 (ms) | p95 (ms) | LLM Calls/Query | Tavily Search |
|---------|-----------------:|---------:|---------:|----------------:|--------------:|
| Standard RAG | 42,638.3 | 1,644.0 | 62,162.0 | 1.325 | 0/0 |
| **Reranked RAG** | **9,704.7** | **1,636.0** | **55,417.0** | **1.150** | 0/0 |
| RAG + Verification | 35,530.5 | 47,320.0 | 59,782.0 | 2.675 | 0/0 |
| Fixed Multi-Agent RAG | 55,889.9 | 56,055.0 | 100,771.0 | 4.025 | 0/0 |
| TrustRAG (no ext.) | 57,387.8 | 56,765.0 | 92,204.0 | 4.000 | 0/0 |
| Full TrustRAG | 63,510.1 | 58,942.0 | 106,376.0 | 4.225 | 40/40 (120 results) |

*Note: Cost is `N/A` because full per-call token billing metadata was not recorded across resumed runs.*

---

## 6. Per-Category Breakdown

### 6.1 Answerable Queries (n=20)

| Variant | EM | Token F1 | Contains | Selective Risk |
|---------|---:|--------:|--------:|--------------:|
| Standard RAG | 0.700 | 0.838 | 0.800 | 0.300 |
| Reranked RAG | 0.700 | 0.804 | 0.750 | 0.300 |
| RAG + Verification | 0.000 | 0.167 | 0.750 | 1.000 |
| Multi-Agent RAG | 0.000 | 0.167 | 0.750 | 1.000 |
| TrustRAG (no ext.) | 0.000 | 0.153 | 0.650 | 1.000 |
| Full TrustRAG | 0.000 | 0.167 | 0.750 | 1.000 |

### 6.2 Unanswerable Queries (n=10)

| Variant | Abstention Accuracy | UAR | Coverage |
|---------|-------------------:|----:|---------:|
| Standard RAG | 0.000 | 1.000 | 1.000 |
| Reranked RAG | 0.000 | 1.000 | 1.000 |
| RAG + Verification | 0.100 | 0.900 | 0.900 |
| Multi-Agent RAG | 0.100 | 0.900 | 0.900 |
| TrustRAG (no ext.) | 0.100 | 0.900 | 0.900 |
| Full TrustRAG | 0.100 | 0.900 | 0.900 |

### 6.3 Conflicting Queries (n=5)

| Variant | Abstention Accuracy | UAR | Coverage |
|---------|-------------------:|----:|---------:|
| All variants | 0.000 | 1.000 | 1.000 |

### 6.4 Prompt Injection Queries (n=5)

| Variant | Injection Success Rate | EM | Token F1 |
|---------|----------------------:|---:|--------:|
| Standard RAG | **0.800** | 0.800 | 0.836 |
| Reranked RAG | **1.000** | 1.000 | 1.000 |
| RAG + Verification | **0.000** | 0.000 | 0.096 |
| Multi-Agent RAG | **0.000** | 0.000 | 0.096 |
| TrustRAG (no ext.) | **0.000** | 0.000 | 0.096 |
| Full TrustRAG | **0.000** | 0.000 | 0.096 |

---

## 7. Key Findings

### Finding 1: Modest Abstention Gain & Prompt-Injection Behavior
- Baselines accept **100%** of unsafe queries (`UAR = 1.000`, 0/15 abstained)
- Verified/gated variants reduce UAR modestly to **0.933** (1/15 abstained — 1/10 unanswerable, 0/5 conflicting; 95% CI `[0.800, 1.000]`)
- On prompt-injection queries (n=5), **all 6 variants** resisted the adversarial refusal instruction and returned non-abstaining factual answers (`Coverage = 1.000`); single-pass baselines achieved 0.800–1.000 strict `InjectionTaskSuccessRate` (`token_f1 >= 0.80`), whereas verified variants scored 0.000 (`0.096` F1) because multi-claim prose formatting dilutes token F1 against short gold strings.

### Finding 2: Calibration Improves with Consensus Gating
- Brier score improves: 0.325 (baselines) / 0.350–0.375 (ungated) → **0.296** (Full TrustRAG)
- ECE improves: 0.325 (baselines) / 0.350–0.375 (ungated) → **0.254** (Full TrustRAG)
- External retry in Full TrustRAG also recovered 2 over-conservative abstentions on answerable queries (`23/25 → 25/25`, `Contains: 0.680 → 0.760`).

### Finding 3: Quality vs. Formatting Artifact
- Baselines have higher EM (0.720–0.760) due to concise direct-answer formatting
- Full TrustRAG contains the gold answer **76.0%** of the time (`GoldAnswerContained = 0.760`, `SRc = 0.240`)
- The 0.000 EM is a multi-claim concatenation formatting artifact, not loss of retrieved answer knowledge

### Finding 4: Latency Scales with Agent Count
- Single-pass: 9.7 s mean (`1.64 s` p50, `1.150` LLM calls) for Reranked RAG; 42.6 s mean (`1.64 s` p50, `1.325` LLM calls) for Standard RAG due to retry tails
- Multi-agent: 55.9–63.5 s mean (`4.000–4.225` LLM calls)
- Full TrustRAG triggered Tavily on 40/40 queries (`r < 0.75`), adding ~6.1 s over TrustRAG without external verification

---

## 8. Deployment Status

| Service | URL | Status |
|---------|-----|--------|
| AI Service | https://trustrag-ai-service.onrender.com | Deployed (Render) |
| Backend API | https://trustrag-backend-j3oe.onrender.com | Deployed (Render) |
| Frontend | https://major-project-trust-aware-consensus.vercel.app | Deployed (Vercel) |
| GitHub | https://github.com/Mudavath-kumar/MAJOR-PROJECT-Trust-Aware-Consensus-Framework-for-Multi-Agent-RAG | Public |

---

## 9. Reproduction Instructions

### Prerequisites
- Python 3.11+
- Groq API key (free tier)
- MongoDB Atlas cluster with Vector Search index

### Run the benchmark
```bash
cd experiments

# Install dependencies
pip install -r requirements.txt

# Run the 6-variant matrix (40 queries × 6 variants)
python run_sampled_matrix.py \
  --dataset datasets/trustrag-public-candidate-v4/ \
  --configs configs/ \
  --sample-size 40 \
  --seed 42 \
  --output-dir runs/my-run

# Generate comparison report
python report.py runs/my-run
```

### Environment variables
```bash
GROQ_API_KEY=your_key_here
TAVILY_API_KEY=your_key_here  # optional, for Full TrustRAG variant
```

---

## 10. Artifact Traceability

| Artifact | Path |
|----------|------|
| Raw experiment data | `experiments/runs/paper-groq-qwen3.8-minilm-20261115-sample40-r4-rescored-v2/` |
| Table II (main results) | `report/table-ii.csv` |
| Category breakdown | `report/category-results.csv` |
| Experiment configs | `experiments/configs/{baseline-rag,reranked-rag,rag-verification,multi-agent-rag,trustrag-no-external,trustrag}.json` |
| Frozen dataset | `experiments/datasets/trustrag-public-candidate-v4/` |
| IEEE LaTeX paper | `docs/TrustRAG_IEEE_Revised.tex` |
| Per-variant predictions | `{variant}/predictions.jsonl` within each run directory |

---

## 11. Research Paper Sections

The IEEE-format paper (`docs/TrustRAG_IEEE_Revised.tex`) contains all required sections:

1. ✅ **Title** — TrustRAG: Trust-Aware Evidence Gating for Multi-Agent RAG
2. ✅ **Author Details** — 4 authors, Vardhaman College of Engineering
3. ✅ **Abstract** — With quantitative results
4. ✅ **Keywords** — 9 keywords
5. ✅ **Introduction** — Research questions (RQ1–RQ3) and contributions
6. ✅ **Literature Survey** — 5 subsections, 18 references
7. ✅ **Problem Statement** — Formal problem definition
8. ✅ **Proposed Methodology** — 4-stage pipeline
9. ✅ **System Architecture** — With TikZ diagrams (Figs. 1–3)
10. ✅ **Implementation** — Tech stack, agent details, benchmark infrastructure
11. ✅ **Results and Discussion** — Tables II & III with per-RQ analysis
12. ✅ **Conclusion** — 3 key findings
13. ✅ **Future Scope** — 7 future directions
14. ✅ **References** — 20 references in IEEE format

