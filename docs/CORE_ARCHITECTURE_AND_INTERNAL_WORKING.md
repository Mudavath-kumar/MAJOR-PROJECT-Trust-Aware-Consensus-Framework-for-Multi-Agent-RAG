# TrustRAG: Core Architecture & Internal Working Guide

> **In one sentence:** TrustRAG is a document Q&A system that does **not** blindly trust the AI's first draft—it checks retrieved passages, runs three specialized AI agents (**Researcher**, **Fact-Checker**, **Critic**), calculates a mathematical trust score, and either **answers**, **partially answers**, or **abstains** (*"I cannot answer reliably"*).

---

## 1. Why Standard RAG Fails vs. How TrustRAG Solves It

| Problem in Standard RAG | How TrustRAG Handles It |
| :--- | :--- |
| **Hallucination on missing info:** Standard RAG guesses an answer even when the uploaded files don't contain it. | **Guard G1 + Abstention:** If no chunks are retrieved or no claims are verified, TrustRAG stops and returns `abstain`. |
| **Contradictory sources:** Conflicting passages get blended into a confident-sounding wrong answer. | **Typed Verification (`contradicted`):** Fact-Checker flags contradictions and Guard G1 immediately forces `abstain`. |
| **Prompt Injection in documents:** Malicious text inside a PDF tries to hijack the AI. | **Claim-level grounding + Critic audit:** Every claim must map to retrieved chunk IDs and pass Critic risk checks. |
| **Data leaks across users:** Vector search might return another user's chunks. | **Strict Tenant Scoping:** Every query filters by authenticated `user_id` and owned `ready` `document_ids`. |

---

## 2. High-Level System Architecture (3 Services)

TrustRAG runs as three separate services that talk to each other over authenticated APIs:

```mermaid
flowchart LR
    U["User Browser\n(React 18 + TanStack Start\n+ Clerk Auth)"] -->|HTTPS + Clerk JWT| B["Express Backend API\n(Node.js + TypeScript\nPort 3001)"]
    B -->|Encrypted Keys & Metadata| M[("MongoDB Atlas\nUsers, Chats, Messages,\nConsensus, Settings")]
    B -->|Private File Storage| B2[("Backblaze B2\nOriginal PDF / DOCX / TXT")]
    B -->|Internal Service Token\nX-TrustRAG-Service-Token| AI["FastAPI AI Service\n(Python\nPort 8000)"]
    AI -->|384-D Vector Search\nScoped by user_id| VS[("MongoDB Atlas\nchunks collection\nembedding_index")]
    AI -->|Auto Failover + Cooldown| LLM["LLM Router\n1. Groq\n2. OpenRouter Free\n3. Gemini\n4. Local Ollama"]
    AI -.->|"Optional cross-check\nonly if r < 0.75"| TAV["Tavily Web Search\n(Not cited as user doc)"]
```

### The 3 Services at a Glance
1. **Frontend (`src/`):** Built with React 18, TypeScript, and TanStack Start (deployed on Vercel). Handles Clerk login, document uploads, AI chat with evidence/score cards, `/app/analytics`, `/app/evaluations`, and `/app/architecture`.
2. **Backend API (`backend/`):** Express + TypeScript (deployed on Render). Verifies Clerk JWTs via JWKS, enforces document ownership, encrypts user API keys (`SETTINGS_ENCRYPTION_KEY`), stores files in Backblaze B2, and saves messages, consensus results, and agent logs in MongoDB.
3. **AI Service (`ai-service/`):** Python FastAPI (deployed on Render via Docker). Handles text extraction, chunking, embeddings, vector retrieval, multi-agent verification, consensus gating, and LLM failover routing.

---

## 3. Document Ingestion Pipeline (How Files Are Stored & Indexed)

When you upload a PDF, DOCX, TXT, MD, CSV, or JSON file, here is what happens internally step by step:

```mermaid
flowchart TD
    A["1. User uploads file in /app/upload"] --> B["2. Express Backend checks auth & file type"]
    B --> C["3. Upload original file to Backblaze B2\n+ create Document record (status: processing)"]
    C --> D["4. Backend sends file bytes (base64)\nto FastAPI /rag/ingest"]
    D --> E["5. Extract text (page-aware for PDFs)"]
    E --> F["6. Word-window chunking\n400 words per chunk, 80-word overlap"]
    F --> G["7. Generate 384-D embeddings\n(gemini-embedding-2 in prod;\nall-MiniLM-L6-v2 in offline benchmark)"]
    G --> H["8. Save chunks + vectors + user_id\ninto MongoDB Atlas 'chunks' collection"]
    H --> I["9. Mark Document status = 'ready'\n(Rollback B2 & vectors if any step fails)"]
```

### Key Internal Details
- **Word-window chunking (`ai-service/app/rag/chunker.py`):** Splits text into **400-word** windows with **80-word overlap** so sentences split across boundaries appear in two neighboring chunks.
- **384-Dimensional Vectors (`ai-service/app/rag/vectorstore.py`):** Stored in MongoDB Atlas `chunks` collection with an `embedding_index` (`cosine` similarity) and filter fields `user_id` and `document_id`.
- **Fail-safe cleanup:** If ingestion fails midway, the backend rolls back the Backblaze B2 object and any partial vectors so no broken "ghost" document remains.

---

## 4. Query & Multi-Agent Verification Pipeline (Step by Step)

When you send a question in **AI Chat**, the system executes this exact flow (`ai-service/app/api/rag.py`):

```mermaid
sequenceDiagram
    actor User
    participant FE as React Frontend
    participant BE as Express Backend
    participant AI as FastAPI AI Service
    participant DB as Atlas Vector Search
    participant R as Researcher Agent
    participant FC as Fact-Checker Agent
    participant CR as Critic Agent
    participant GATE as Consensus Engine

    User->>FE: Ask question (+ optional doc filter)
    FE->>BE: POST /api/v1/chat/:id/messages (Clerk JWT)
    BE->>BE: Verify JWT, conversation ownership, & ready document_ids
    BE->>AI: POST /rag/query (query, user_id, scoped document_ids, settings)
    AI->>DB: Embed query -> $vectorSearch (user_id + document_ids, top_k=5)
    alt No chunks retrieved (Rq = empty)
        AI-->>BE: Immediate ABSTAIN (0 LLM calls)
    else Chunks retrieved (Rq != empty)
        AI->>R: Extract up to 4 claims + chunk citations + short_answer
        par Concurrent Review (max 3 selected chunks)
            AI->>FC: Label each claim (supported / contradicted / insufficient)
        and
            AI->>CR: Audit unsupported_claim_ids & risk (low/medium/high)
        end
        AI->>GATE: Trust Assessor (deterministic) + Consensus Formula S + Guards G1-G5
        opt status != "reached" and Tavily enabled
            AI->>FC: 1 bounded external verification retry
            AI->>GATE: Re-run Consensus Gate
        end
        AI-->>BE: synthesis, decision_status, decision_score, citations, agent_executions
    end
    BE->>BE: Save Message, ConsensusResult, AgentExecutions in MongoDB
    BE-->>FE: Render answer + Trust/Consensus badges + Evidence Panel
```

---

### Stage 1: Tenant-Scoped Retrieval (`vectorstore.py` & `relevance.py`)
1. **Query Embedding:** Encodes the user's question into a 384-D vector (falls back to lexical search if the embedding API is unavailable).
2. **MongoDB Atlas `$vectorSearch`:** Requests `numCandidates = 10 * top_k` (`top_k = 5` by default) strictly filtered by `user_id` and allowed `document_ids`.
3. **Lexical Relevance Gate (`filter_vector_results`):** On specific queries, chunks with zero non-stopword keyword overlap are dropped; survivors are ranked by:
   $$\text{rank\_score} = \text{semantic} + \min(0.10,\; 0.10 \times \text{lexical})$$
4. **Hybrid Fallback (`rank_rows`):** If Atlas `$vectorSearch` is unavailable (e.g., local MongoDB), the service loads tenant-scoped chunks and scores them with:
   $$\text{score}(d) = \max\bigl(\cos(\mathbf{v}_q, \mathbf{v}_d),\; \text{lexical}(q, d)\bigr)$$
5. **Fast Abstain:** If zero chunks survive (`R_q = ∅`), the AI service immediately returns `decision_status = "abstain"` with **0 LLM calls**.

---

### Stage 2: The 4 Verification Agents (Under `asyncio.Semaphore(2)`)

| Agent | File | Model / Token Budget | What It Does |
| :--- | :--- | :--- | :--- |
| **1. Researcher** | `app/agents/researcher.py` | LLM (`temp=0.1`, `max_tokens=384`) | Reads the query and retrieved chunks, extracts up to **4 atomic claims** with cited `evidence_ids`, plus a concise `short_answer`. |
| **2. Fact-Checker** | `app/agents/fact_checker.py` | LLM (`temp=0.1`, `max_tokens=1024`) | Checks each claim against up to **3 selected chunks** (`select_review_context_chunks`) and assigns `supported`, `contradicted`, or `insufficient`. Uses Tavily snippets only if `r < 0.75` and enabled. |
| **3. Critic** | `app/agents/critic.py` | LLM (`temp=0.0`, `max_tokens=512`) | Runs concurrently with Fact-Checker (`asyncio.gather`). Flags `unsupported_claim_ids`, cross-passage contradictions, or off-topic claims, and assigns `risk` (`low`, `medium`, `high`). |
| **4. Trust Assessor** | `app/agents/trust_assessor.py` | **Deterministic** (no LLM) | Computes the mean similarity score of retrieved chunks as a provenance heuristic for the UI. **Excluded from `S`** so retrieval score isn't double-counted. |

---

### Stage 3: The Consensus Engine & Decision Guards (`engine.py` & `decision.py`)

The consensus engine first computes four normalized signals in `[0, 1]`:
- **$r$ (Retrieval Quality):** Mean similarity of retrieved chunks.
- **$s$ (Claim Support):** Fraction of Researcher claims that are `supported` by Fact-Checker, have a valid retrieved `evidence_id`, and are **not** flagged by Critic ($|V_q| / |C_q|$).
- **$c$ (Citation Coverage):** Fraction of claims linked to at least one retrieved chunk ID.
- **$u$ (Critic Safety):** `1.0` if `risk == "low"` and no unsupported claims, `0.5` if `risk == "medium"`, and `0.0` otherwise.

Then it calculates the **Composite Decision Score $S$**:
$$S = 0.20\,r + 0.35\,s + 0.25\,c + 0.20\,u$$

Finally, it evaluates **5 deterministic guards** (default threshold $\tau = 0.80$):

```mermaid
flowchart TD
    S["Compute S = 0.20r + 0.35s + 0.25c + 0.20u"] --> G1{"Guard G1:\nAny contradiction,\n|Vq| = 0, or off-topic?"}
    G1 -- Yes --> AB1["ABSTAIN\n(Show abstention reason)"]
    G1 -- No --> G2{"Guard G2:\nS >= 0.80?"}
    G2 -- Yes --> S1{"Is s = 1.0\n(all claims supported)?"}
    S1 -- Yes --> ANS["ANSWER\n(Emit grounded short_answer\nor verified claims + citations)"]
    S1 -- No --> PAR1["PARTIAL (Guard G3)\n(Verified claims only + caveat)"]
    G2 -- No --> G4{"Guard G4:\nS >= 0.60 (tau - 0.20)?"}
    G4 -- Yes --> PAR2["PARTIAL\n(Verified claims only + caveat)"]
    G4 -- No --> AB2["ABSTAIN (Guard G5)\n(Score below minimum floor)"]
```

### Answer Synthesis Rules (`engine.py` & `relevance.py`)
- **Concise Short Answer:** If the Researcher's `short_answer` passes `is_grounded_short_answer()`, it is returned as `synthesis` while full verified claim sentences are preserved in `detailed_synthesis`.
- **Query Relevance (`off_topic` check):** `answer_relevance(query, claims)` checks whether verified claims actually answer the user's specific question—if `relevance == 0.0`, `has_evidence` is treated as `False` so Guard G1 abstains instead of outputting unrelated true facts.

---

## 5. Multi-Provider LLM Router & Speed Optimization (`llm_router.py`)

To stay reliable on free-tier APIs without hanging, `call_llm()` uses an automatic failover chain in `LLM_PROVIDER=auto` mode:

```mermaid
flowchart LR
    REQ["Agent LLM Request"] --> G["1. Groq\nllama-3.1-8b-instant\n-> llama-3.3-70b-versatile"]
    G -- "401 / 429 / 404 / timeout\n(sets 30-60s cooldown)" --> OR["2. OpenRouter Free\nopenrouter/free"]
    OR -- "Fails\n(sets 45s cooldown)" --> GEM["3. Google Gemini\ngemini-3.5-flash-lite\n(15s timeout)"]
    GEM -- "Fails" --> OL["4. Local Ollama\n(if OLLAMA_BASE_URL set)"]
    OL -- "Fails" --> ERR["HTTP 503:\nLLMProvidersUnavailable"]
```

- **Why Provider Cooldown Matters:** Each query runs 3+ agents. If Groq is expired or rate-limited (`401`/`429`), `auto` mode puts that provider in a **30–60s in-memory cooldown**, so Fact-Checker and Critic skip it instantly (`0 ms`) instead of waiting on repeated timeouts.

---

## 6. Codebase Quick Map (Where Everything Lives)

| Component | File Path |
| :--- | :--- |
| **API Entry & Query Pipeline** | `ai-service/app/api/rag.py` |
| **Chunking (400 / 80 words)** | `ai-service/app/rag/chunker.py` |
| **MongoDB Atlas Vector Search & Scope** | `ai-service/app/rag/vectorstore.py` |
| **Relevance & Short-Answer Grounding** | `ai-service/app/rag/relevance.py` |
| **Researcher / Fact-Checker / Critic / Trust** | `ai-service/app/agents/{researcher,fact_checker,critic,trust_assessor}.py` |
| **Consensus Score & Guards G1–G5** | `ai-service/app/consensus/{engine,decision}.py` |
| **LLM Failover & Cooldown Router** | `ai-service/app/core/llm_router.py` |
| **Express Chat & Auth Controller** | `backend/src/controllers/chat.controller.ts` |
| **Frontend Evaluations & Benchmark UI** | `src/routes/app.evaluations.tsx`, `src/lib/benchmark-results.ts` |
| **Frontend Analytics & Architecture Map** | `src/routes/app.analytics.tsx`, `src/routes/app.architecture.tsx` |
| **IEEE Research Paper** | `docs/TrustRAG_IEEE_Revised.tex` |
