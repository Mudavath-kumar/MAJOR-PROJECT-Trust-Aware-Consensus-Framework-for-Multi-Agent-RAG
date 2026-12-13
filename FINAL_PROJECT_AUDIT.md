# TrustRAG Final Project Audit

Audit snapshot: 2026-11-06  
Repository: `trustarc-core` checkout  
Git remote: `Mudavath-kumar/MAJOR-PROJECT-Trust-Aware-Consensus-Framework-for-Multi-Agent-RAG`  
Revision: `31b1856eaf5bb923490fe4406b5cbe85f04aa1d9` (`origin/main`)

This report records a source review and baseline verification of the fetched revision, plus follow-up AI-service repairs and manuscript corrections. The fetched base revision remains unchanged; those local changes are uncommitted. Existing untracked research files and dataset artifacts were left in place.

> **Dated follow-up (2026-11-10):** This remains a Nov 6 source/test snapshot. The six configs were later corrected to Groq `qwen/qwen3.8-27b` plus pinned local MiniLM embeddings, and the runner gained provider/model identity checks. The 200-row export carries one-human-plus-automated review metadata; this audit did not independently verify the reviewer actions. A signed-in browser chat against `RAAG _4_-2.pdf` returned a page-2 citation and preserved its source scope after reload, but no fresh upload was submitted. Service probes returned HTTP 200 at that time. The approval status below describes the Nov 10 snapshot only. A later 40-record launch failed before any provider call because the local `sentence_transformers` dependency was missing; it did not produce a six-variant result. See `END_TO_END_TEST_REPORT.md`, `REPRODUCTION_INSTRUCTIONS.md`, and `FINAL_EXPERIMENT_REPORT.md` for the dated evidence.

> **Dated follow-up (2026-11-15):** The user authorized Groq Qwen3.8-27B and Tavily for a 40-record exploratory run. Attempt r2 completed baseline RAG and 34/40 reranked predictions, then failed with network `ConnectError`; it is excluded. Attempt r4 resumes only from the verified seed-42 sample and contains 16/40 baseline predictions across its checkpoint files. It has 0/6 completed variants; the other five variants have not started. The latest Groq 429 requested a 231-second reset interval. Full TrustRAG has not started, so Tavily was not called. No comparison metrics are available, and the 200-record benchmark remains unmeasured. Fresh checks: 102 experiment tests, 14 JavaScript tests, 21 TypeScript tests, `tsc --noEmit`, frontend build, and lint all passed; lint reported no warnings. Prior backend build/tests and service health probes were successful; this session had no attached browser-control session for a fresh authenticated upload-to-answer test.

> **Dated follow-up (2026-11-16):** Using the existing cached MiniLM model and Groq Qwen3.8-27B, r4 has 40/40 baseline, 10/40 reranked, and 25/40 RAG+Verification predictions; only baseline is complete. Groq reports its 200,000-token daily limit exhausted (199,999 used; next request estimated at 3,361 tokens) and requests a 1,452-second retry delay. The process exited with checkpoints intact. Multi-Agent RAG and both TrustRAG variants have not started; Tavily was not called. The 200-record benchmark remains unmeasured. The retry router now honors token reset headers and bounds in-process waits; the matrix retries once only for delays up to 60 seconds, then checkpoints. Fresh focused verification: sampled-matrix tests 12 passed and the complete mocked provider-failure tests 21 passed. A broader experiments-suite invocation did not return a final summary and is not counted as passing.

> **Dated follow-up (2026-11-22):** The existing r4 run later completed all six Groq Qwen3.8-27B variants on the same 40-record seed-42 sample. `matrix-manifest.json` records `complete_exploratory`, six completed variants, no failed or unstarted variants, and disabled provider fallback. Each per-variant manifest records 40 predictions, the same sample hash, and verified provider/model identity. The rescore report replays the saved prediction inputs and checks their hashes; it makes no provider calls. Full TrustRAG telemetry records 40/40 successful Tavily requests. Results and 95% intervals are in `FINAL_EXPERIMENT_REPORT.md` and the `r4-rescored-v2/report/` artifacts. All outputs remain `paper_eligible=false`; the full 200-record matrix, independent claim-level review, and cost telemetry remain unavailable. The complete experiment suite passed 108 tests with one environment warning. Tectonic compiled the revised source to an 8-page PDF, which was rendered and visually checked; the results tables fit without clipping. This follow-up did not re-run the application services or verify a fresh authenticated upload-to-answer workflow.

## Architecture and request flow

```mermaid
flowchart LR
  U[Browser: React and TanStack Start] -->|Clerk session token| B[Express API]
  B -->|file object| S[Backblaze B2]
  B -->|document, conversation, messages| M[(MongoDB Atlas)]
  B -->|service token and user scope| A[FastAPI AI service]
  A -->|chunks and vectors| V[(MongoDB Atlas Vector Search)]
  A -->|generation| L[Configured LLM provider chain]
  A -->|optional cross-check| T[Tavily]
  A --> B
  B --> U
```

1. The browser authenticates with Clerk. `src/routes/__root.tsx` supplies the session token to `src/lib/api-client.ts`.
2. The document store in `src/lib/doc-store.ts` sends a multipart upload to the Express API. The backend validates file metadata and ownership, stores the original in B2, creates the document record, and calls the AI service with the service token and authenticated user ID.
3. The AI service extracts and chunks supported files, creates embeddings, and stores chunk records under `user_id` and `document_id` scope. The backend marks the document ready only after ingestion returns a non-zero chunk count.
4. Chat requests pass through the backend conversation controller. It checks conversation ownership and that selected documents belong to the user and are ready, then calls `/rag/query` with the same user and document scope.
5. The AI service retrieves scoped chunks, runs the single-pass path or the researcher followed by fact-checker and critic, computes deterministic trust signals and consensus, and returns synthesis and evidence data.
6. The backend persists the user/assistant messages and execution/evidence records. The browser renders the returned message, citations, and decision information.

The source implements an upload-to-index flow and authenticated API path. The Nov 6 audit did not complete a signed-in browser workflow; the Nov 10 follow-up later observed signed-in chat against an already indexed document. That follow-up did not exercise a fresh upload-to-index transition.

## Implemented, conditional, and inactive functionality

| Area | Observed implementation | Status or limitation |
| --- | --- | --- |
| Authentication | Clerk browser flow; backend validates Clerk session tokens. REST `/auth/register` and `/auth/login` also exist. | Implemented; sign-in was pending in the Nov 6 baseline and completed for the limited Nov 10 chat follow-up. |
| Document storage | Multipart single/batch upload, type/size checks, B2 object storage, Mongo metadata, AI indexing, deletion. | Implemented. Nov 15 now rolls back the B2 object and temp directory when upload staging fails; backend tests cover both filesystem and database failure paths. |
| Retrieval | Atlas vector search with user and optional document filters; scoped lexical/hybrid fallback. | Implemented. The Nov 10 report records the AI-service suite passing after relevance/provider/citation fixes; paraphrase recall remains an evaluation question. |
| Chat | User-owned conversations/messages, selected-document scope, AI query, persisted response and execution evidence. | Implemented; Nov 10 follow-up observed an answer with a page-2 citation and scope retained after reload. Fresh upload-to-answer and cross-tenant flows remain unverified. |
| Agents | Researcher creates claims; Fact Checker verifies; Critic reports risk; deterministic Trust Assessor computes retrieval/provenance heuristics; consensus applies weighted score and status. | Researcher runs first; Fact Checker and Critic are invoked after it; Trust Assessor and consensus follow. |
| Reasoner | A Reasoner module exists in the repository. | Not invoked by the production `/rag/query` flow; do not describe it as an active stage. |
| External verification | Tavily can be called conditionally. | At this snapshot, configuration alone did not prove a search occurred. The code sends the query to Tavily; selected-document context is sent separately to the verifier LLM. Report actual Tavily attempts and outcomes from run telemetry. |
| Research review | Authenticated review UI/API stores decisions and exports only after review gates. | Implemented. One-human-plus-automated review is not equivalent to independent double review. |
| Header search and Verified Alerts | UI controls/components are present. | Presentation-only in the inspected path; no corresponding backend search/alert workflow was found. |

At this snapshot, consensus weights in `ai-service/app/consensus/decision.py` are `claim_support=0.35`, `citation_coverage=0.25`, `retrieval_quality=0.20`, and `critic_safety=0.20`. The Trust Assessor is separate from this weighted formula.

## Backend API inventory and callers

The Express routers are mounted under both `/api/v1` and `/v1`. The root health handler is additionally available at `/health`.

| Method and path suffix | Backend handler | Frontend/API caller |
| --- | --- | --- |
| `GET /health` | Backend readiness handler; checks Mongo connectivity and AI health. | `ApiClient.checkHealth()`; backend self-ping and AI health check. |
| `POST /auth/register`, `POST /auth/login`, `GET /auth/me` | Auth controller; `/me` uses authentication middleware. | `ApiClient.register/login/getMe`; browser’s normal sign-in is Clerk. |
| `GET /documents`, `POST /documents/upload`, `POST /documents/upload-batch` | Document controller; Multer limits uploads and checks supported inputs. | `ApiClient.getDocuments/uploadDocument/uploadMultipleDocuments`; `doc-store.ts`, upload and knowledge pages. |
| `GET /documents/:id`, `GET /documents/:id/chunks`, `DELETE /documents/:id` | Document controller; detail/chunk/delete paths apply user scope. | `ApiClient.getDocumentChunks/deleteDocument`; the list/detail wrappers are not all used by the normal chat flow. |
| `GET /chat/conversations`, `POST /chat/conversations`, `DELETE /chat/conversations/:conversationId` | Chat controller. | `ApiClient` conversation methods; `src/routes/app.chat.tsx`. |
| `GET /chat/conversations/:conversationId/messages`, `POST /chat/conversations/:conversationId/messages` | Chat controller; POST invokes the AI pipeline and persists messages. | `ApiClient.getMessages/sendMessage`; `src/routes/app.chat.tsx`. |
| `GET /evidence/audit-trail`, `GET /evidence/messages/:messageId` | Evidence controller. | `ApiClient.getAuditTrail/getEvidence`; evaluations/evidence UI. |
| `GET /evidence/messages/:messageId/export` | Evidence export controller. | No frontend export wrapper/caller was found in the inspected API client. |
| `GET /analytics/summary` | Analytics controller. | `ApiClient.getAnalytics`; `src/routes/app.analytics.tsx`. |
| `GET /settings`, `PUT /settings` | Settings controller. | `ApiClient.getSettings/updateSettings`; `src/routes/app.settings.tsx`. |
| `GET /research/benchmark`, `GET /research/benchmark/export`, `GET /research/benchmark/:recordId`, `PUT /research/benchmark/:recordId/review` | Research benchmark controller. | `ApiClient` research benchmark methods; `src/routes/app.research-review.tsx`. |

## AI service API inventory

The FastAPI service exposes `/health` and `/` for health/discovery. The backend service adapter calls the following internal routes with `X-TrustRAG-Service-Token`:

| Method and path | Purpose | Caller |
| --- | --- | --- |
| `POST /rag/ingest` | Extract, chunk, embed, and index an uploaded document. | `backend/src/services/ai.service.ts`, invoked by document upload. |
| `DELETE /rag/documents/{document_id}` | Delete a user’s indexed document. | `AIService.deleteDocument`, invoked by backend document deletion. |
| `GET /rag/documents/{document_id}/chunks` | Return a document’s chunks for inspection. | `AIService.getDocumentChunks`, invoked by backend document chunk route. |
| `POST /rag/query` | Scoped retrieval, agent orchestration, consensus, and evidence response. | `AIService.queryPipeline`, invoked by backend chat controller. |

## Data models and tenant boundaries

Backend Mongoose models include `User`, `Document`, `Chunk`, `Conversation`, `Message`, `AgentExecution`, `ConsensusResult`, `Feedback`, `Settings`, and `ResearchBenchmarkReview`.

The inspected upload/chat boundaries use the authenticated user ID. The AI vector-store query requires a non-empty `user_id`, builds a user filter, and intersects optional `document_ids`; document chunk inspection and deletion also require user scope. Backend chat verifies conversation ownership and validates requested documents against the current user. No cross-tenant access defect was confirmed in those inspected paths. Cross-tenant behavior has not been exercised with two authenticated accounts in a live browser.

## Environment variables

Only names are listed; values are intentionally omitted.

| Service | Required in a production configuration | Optional or conditional configuration |
| --- | --- | --- |
| Frontend | `VITE_CLERK_PUBLISHABLE_KEY`, `VITE_API_URL` | Build/runtime-specific Vite variables. |
| Backend | `MONGODB_URI`, `JWT_SECRET` (at least 32 characters in production), `AI_SERVICE_TOKEN`, B2 endpoint/key/bucket fields, and Clerk verification configuration (`CLERK_ISSUER` or `CLERK_JWKS_URL`, or a `CLERK_PUBLISHABLE_KEY` from which JWKS can be derived). | `PORT`, `NODE_ENV`, `FRONTEND_URL`, `JWT_EXPIRES_IN`, `AI_SERVICE_URL`, `AI_SERVICE_TIMEOUT_MS`, `SETTINGS_ENCRYPTION_KEY`, rate-limit fields, `B2_REGION`, `GEMINI_API_KEY`/`GOOGLE_API_KEY`, `OPENROUTER_API_KEY`, `TAVILY_API_KEY`, CORS/preview fields, and `CLERK_AUTHORIZED_PARTIES`. |
| AI service | `MONGODB_URI`, `AI_SERVICE_TOKEN`, a working embedding configuration, and at least one explicitly configured generation provider. | `PORT`, `HOST`, `LLM_PROVIDER`, `GEMINI_API_KEY`, `GEMINI_MODEL`, `EMBEDDING_MODEL_NAME`, Groq/OpenRouter/Ollama credentials and model fields, `OLLAMA_BASE_URL`, `OLLAMA_TIMEOUT_SECONDS`, `TAVILY_API_KEY`, `EXTERNAL_VERIFICATION_ENABLED`, `BACKEND_URL`, and `CHROMA_PERSIST_DIR` (compatibility-only; unused in the inspected vector path). |

The local configuration uses `LLM_PROVIDER=auto`, `GEMINI_MODEL=gemini-3.8-flash`, `EMBEDDING_MODEL_NAME=gemini-embedding-2`, Groq/OpenRouter/Ollama settings, and external verification disabled. The stale Gemini generation ID was replaced in the local configuration, runtime default, and examples. A configured ID still does not prove live generation works; the health response explicitly leaves generation preflight unperformed. The Gemini embedding ID is current; the code requests 384 dimensions and the Atlas index is configured for 384, so dimensions match, but Google recommends larger output dimensions for general use. See [Google model IDs](https://ai.google.dev/gemini-api/docs/models) and [Gemini Embeddings](https://ai.google.dev/gemini-api/docs/embeddings).

## Baseline verification results

| Check | Result |
| --- | --- |
| Fetched repository | `HEAD` equals `origin/main` at `31b1856eaf5bb923490fe4406b5cbe85f04aa1d9`. |
| Frontend dev server | `http://localhost:5173/` returned HTTP 200. This host resolves to IPv6 here; `127.0.0.1:5173` refused connections. |
| Backend | `http://localhost:3001/api/v1/health` returned HTTP 200; backend log reported MongoDB connected. |
| AI service | `http://localhost:8000/health` returned HTTP 200 with `ready=true`. Health currently validates provider/key presence and embedding readiness; it does not prove a generation request with the configured model will succeed. |
| Frontend build | `npm run build` passed. |
| Backend build | `npm run build --prefix backend` passed. |
| Root JavaScript tests | `node --test test/*.test.mjs`: 14/14 passed. |
| Root TypeScript tests | 18/18 passed using the project `tsx` loader. |
| Backend tests | 41/41 passed. |
| AI service tests before fixes | 72 passed, 13 failed. Failures covered abstention, claim/evidence IDs, retrieval filtering, and provider test isolation. |
| AI service tests after fixes | 90/90 passed with `python -m pytest -p no:cacheprovider --basetemp ..\.pytest-tmp-ai-final-20261106-r3 -q` from `ai-service`. The focused changed-path suite passed 49/49. |
| Experiment tests | 84/84 passed when run with writable repository-local pytest temp storage. |
| Root ESLint command | `npm run lint` could not traverse a pre-existing `.pytest_cache` directory due an access-denied error. `npx eslint src` completed with 0 errors and 34 warnings. |
| LaTeX compiler | No `latexmk`, `pdflatex`, `xelatex`, `lualatex`, or `tectonic` was found on PATH. A structural scan found balanced braces and environments; no compiled IEEE PDF was found under `docs`, so compile and visual inspection remain blocked. |
| Authenticated browser workflow | Not run in the Nov 6 baseline; the Nov 10 follow-up observed existing-document chat only. See the dated E2E report. |

## Final local server restart

The host-visible development services are running. `http://localhost:5173/` returned HTTP 200; `http://localhost:3001/api/v1/health` returned HTTP 200 with `database=connected`, `ready=true`, and nested AI status healthy; `http://127.0.0.1:8000/health` returned HTTP 200 with `ready=true` and `generation_preflight=not_performed`. The backend startup log also confirmed MongoDB Atlas connected. These checks establish service and database health, not a successful generation or authenticated upload-to-answer workflow.

The pre-fix provider tests used a helper that advanced coroutines outside an event loop and inherited `.env` credentials. Two Gemini-named tests consequently reached the configured Groq service. The fixtures now use `asyncio.run` and explicit mocked provider settings; they have not been rerun against a live provider. The earlier two external requests are disclosed here because they may have consumed free-tier quota. No credential value was exposed in logs or reports. Windows sandbox socketpair and temp-directory ACL restrictions required running the completed suite outside the sandbox with a repository-local pytest temp directory.

## Confirmed defects and research risks

1. **Fixed:** `ai-service/app/agents/schemas.py` now rejects unknown claim/evidence IDs, only canonicalizes a unique evidence-ID suffix, and rejects supported judgments without evidence.
2. **Fixed:** `ai-service/app/agents/fact_checker.py` now converts malformed or incomplete verifier output to `insufficient` with no citations; it no longer infers support from researcher claims or picks an arbitrary chunk.
3. **Fixed:** `ai-service/app/consensus/engine.py` now requires verified claims as evidence of support, rejects ambiguous ID matching, and returns only abstention text when abstaining.
4. **Fixed:** `decide_answer_status` now uses a minimum score of `threshold - 0.20` before abstaining; the configured threshold still separates `partial` from `answer`.
5. **Fixed with a conservative lexical gate:** specific queries now drop vector/fallback chunks with no lexical support and never restore a rejected top-K list. This can reduce recall for paraphrases; semantic recall needs reviewed calibration before relaxing the gate.
6. **Updated after this baseline:** `auto` reports Groq as the first provider, permits only an explicitly free OpenRouter model, uses configured provider models, and records actual provider/model attempts. Explicit Gemini no longer rewrites or silently replaces an unavailable model. The six paper configs were later changed to Groq and the runner gained provider/model identity checks. The saved full-matrix attempts and 40-record attempt did not complete; see the dated run evidence above.
7. **Fixed for the changed router paths:** 429 handling does not retry before the supplied reset interval; `Retry-After` is surfaced and automatic mode may proceed to its next configured provider. Automatic mode no longer tests paid OpenRouter models. The exact account/model quota remains external state.
8. **Fixed configuration; live generation remains unverified:** the local Gemini model setting and default now use `gemini-3.8-flash`, which Google currently lists as stable. Health identifies the selected provider/model but does not run a generation preflight.
9. **Fixed:** single and batch staging failures attempt B2 object and temporary-directory cleanup, and ingestion failures retain vector/object rollback. Backend tests cover the staging failures. The upload page now shows an indeterminate “Uploading and indexing” state, removes the misleading 100% bar, and displays backend or indexing failure details. The API does not expose per-stage progress, so the UI does not claim chunking or embedding milestones.
10. **Corrected in the manuscript:** six four-record exploratory runs remain descriptive only; all full 200-record paper metrics are marked `NOT MEASURED`.

## Research dataset and saved run audit

The checked-in candidate under `experiments/datasets/trustrag-public-candidate-v4/` has 200 records with counts 100 answerable, 50 unanswerable, 25 conflicting, and 25 prompt-injection. Its structural report finds no duplicate IDs or missing evidence references, but marks all rows pending and explicitly does not establish semantic support automatically.

The separate `experiments/datasets/trustrag-v4-reviewed-paper.jsonl` export contains 200 rows. The experiment runner accepted its one-human-plus-automated review metadata, matching source/candidate/manifest hashes, full record set, and record-by-record content comparison against the frozen candidate. That verifies dataset identity and review metadata consistency; it cannot independently attest who performed the human semantic review. The review metadata states one reviewer, not two. AI review flags requiring human adjudication must be resolved with per-record decisions and rationale before treating these labels as paper ground truth.

All six saved local Qwen pilot runs use four unreviewed records, `qwen2.5-coder:3b`, and `sentence-transformers/all-MiniLM-L6-v2`; every manifest says exploratory and not paper-eligible. They are preserved as descriptive pilots only. They are not the requested 200-record benchmark and are not used as final paper results.

Recorded free-Gemini runs include HTTP 404 model failures, HTTP 429 `RESOURCE_EXHAUSTED` quota failures, HTTP 503 `UNAVAILABLE`, and DNS failures. The current paper configs instead specify Groq `qwen/qwen3.8-27b` with pinned local MiniLM embeddings. Earlier full-matrix Groq attempts did not complete; the later 40-record attempt stopped before provider calls because `sentence_transformers` was unavailable. These artifacts establish attempted runs and provider/dependency failures, not a completed comparative benchmark. No full 1,200-query run is established here. A pilot's external-verification configuration does not prove Tavily was called; record actual attempts and outcomes.

## External provider documentation checked

- [Google Gemini model IDs and lifecycle](https://ai.google.dev/gemini-api/docs/models)
- [Google Gemini Embeddings and output dimensions](https://ai.google.dev/gemini-api/docs/embeddings)
- [Groq API rate limits](https://console.groq.com/docs/rate-limits)
- [OpenRouter free models and limits](https://openrouter.ai/collections/free-models)
