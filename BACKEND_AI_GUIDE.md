# TrustRAG backend and AI service

This document describes the runtime that is actually deployed by this repository.

## Runtime architecture

```text
Browser (TanStack Start / React)
        │ authenticated REST calls
        ▼
Express backend (Node.js / TypeScript)
  ├─ Clerk or local JWT authentication
  ├─ MongoDB metadata, conversations, audits
  ├─ Backblaze B2 object storage
  └─ authenticated internal calls
        ▼
FastAPI AI service (Python)
  ├─ document extraction and chunking
  ├─ Gemini Embedding 2 vectors
  ├─ MongoDB Atlas Vector Search
  ├─ configured LLM provider calls (Groq, Gemini, OpenRouter; optional Ollama fallback)
  ├─ optional Tavily verification
  └─ fail-closed consensus/evidence response
```

The current vector path uses MongoDB Atlas Vector Search and Gemini API
embeddings. ChromaDB and Hugging Face BGE are not used by that path. Ollama is
an optional generation fallback in automatic provider mode; paper benchmark
runs pin Groq and must fail closed if the recorded provider or model differs.

## Local prerequisites

- Node.js 20+
- pnpm (or npm for the backend)
- Python 3.11+
- MongoDB Atlas with an Atlas Vector Search index, or a compatible local MongoDB
- Clerk credentials for browser authentication
- At least one configured generation provider: Groq, Gemini, or OpenRouter
- Gemini credentials for document and query embeddings
- Optional Ollama installation for local generation fallback
- Backblaze B2 S3 credentials for document storage

The Vite frontend defaults to `http://localhost:5173`, the backend on
`http://localhost:3001`, and the AI service on `http://localhost:8000`.

## Configuration

Copy the examples and fill values locally:

```text
backend/.env.example    -> backend/.env
ai-service/.env.example -> ai-service/.env
frontend values         -> .env.local
```

The backend and AI service must share the same long random `AI_SERVICE_TOKEN`.
Production also requires a separate `SETTINGS_ENCRYPTION_KEY`; it is used to
encrypt provider keys saved through the Settings screen. Never commit any
`.env` file or API key.

Important AI values:

```env
GEMINI_MODEL=gemini-3.8-flash
EMBEDDING_MODEL_NAME=gemini-embedding-2
MONGODB_URI=mongodb+srv://...
```

The Atlas vector index is named `embedding_index`, uses the `embedding` field,
cosine similarity, and 384 dimensions. If the embedding dimension is changed,
the index and all stored vectors must be rebuilt together.

## Start locally

Terminal 1 — AI service:

```powershell
cd ai-service
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

Terminal 2 — backend:

```powershell
cd backend
npm install
npm run dev
```

Terminal 3 — frontend:

```powershell
pnpm install
pnpm run dev
```

Before using upload or chat, verify:

```text
GET http://localhost:8000/health        -> status healthy, ready true
GET http://localhost:3001/api/v1/health -> status healthy, ready true
```

The backend deliberately reports `ready: false` when MongoDB or the AI service
is unavailable. Uploads, retrieval, and answers do not silently fall back to
local demo data.

## End-to-end data flow

1. The authenticated browser uploads a file to the backend.
2. The backend validates ownership, stores the object in Backblaze B2, and
   creates a MongoDB document with `chunking` status.
3. The backend sends the file bytes over the authenticated internal channel to
   the AI service.
4. The AI service extracts text, chunks it, computes 384-dimensional Gemini
   embeddings, and writes tenant-scoped chunks to MongoDB Atlas.
5. Only after ingestion succeeds does the backend mark the document `ready`.
   If ingestion fails after the document record is created, cleanup attempts to
   remove its vectors and B2 object and marks the document `failed`; cleanup
   failures are logged and recorded. A failure in the earlier B2/temp-file or
   database setup steps can still leave an orphaned B2 object or temporary
   directory because those steps are outside that rollback block.
6. Chat verifies every selected document belongs to the authenticated user
   before the AI service receives the query.
7. Retrieval applies both `user_id` and selected document filters.
8. The researcher runs first, then the fact-checker and critic run in parallel.
   A deterministic trust assessor and consensus engine process their results;
   the `Reasoner` module is not called by the production `/rag/query` path.
   Consensus returns evidence and operational scores only when the required
   data exists; otherwise the response is failed or evidence-free.
9. The backend persists the conversation and audit records, and the frontend
   renders only those server responses.

## Production deployment

## Research decision semantics

The current AI service uses word-window chunking (400 words with 80 words of
overlap), MongoDB Atlas Vector Search with a tenant-scoped keyword fallback,
and a deterministic provenance heuristic derived from retrieval signals. The
heuristic is not proof of factual truth and must not be described as an
independent fact-checking agent.

The research decision vocabulary is:

- `answer`: evidence and verification satisfy the configured heuristic
  threshold. The threshold is not established as statistically calibrated.
- `partial`: only part of the requested answer is supported.
- `abstain`: evidence is absent, contradictory, malformed, or below threshold.

An abstention is fail-closed: it must not include an unsupported synthesized
answer. External Tavily material remains separate from selected-document
evidence. When external verification is enabled, the query is sent to Tavily;
retrieved document passages are not sent to Tavily. The query, selected
document context, and any returned web snippets are sent to the configured LLM
for verification.

`render.yaml` provisions the backend and AI services. Deploy the frontend on
Vercel using `vercel.json`. Set these values in the platform secret manager:

- `MONGODB_URI`
- `GROQ_API_KEY`, `GEMINI_API_KEY`, and/or `OPENROUTER_API_KEY`
- the same `AI_SERVICE_TOKEN` in both services
- `SETTINGS_ENCRYPTION_KEY` in the backend
- `B2_ENDPOINT`, `B2_REGION`, `B2_KEY_ID`, `B2_APPLICATION_KEY`, and
  `B2_BUCKET_NAME`
- `CLERK_PUBLISHABLE_KEY`, `CLERK_SECRET_KEY`, `FRONTEND_URL`, and
  `CORS_ALLOWED_ORIGINS`
- Vercel `VITE_API_URL` pointing to the HTTPS backend API

Rotate any credential that was ever pasted into chat, a terminal transcript, or
source control before production deployment.
