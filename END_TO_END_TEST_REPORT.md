# TrustRAG End-to-End Test Report

Snapshot: 2026-11-06  
Revision: `31b1856eaf5bb923490fe4406b5cbe85f04aa1d9`

## Service and UI follow-up (2026-11-15)

The three local services were relaunched after the user asked to keep them
running. The frontend returned HTTP 200, the backend health endpoint returned
`ready=true` with its database connected, and the AI-service health endpoint
returned `ready=true`. The AI health result still does not establish a live
generation call. The upload page now reports one indeterminate
“Uploading and indexing” state and shows backend/indexing errors; it no longer
shows a fabricated percentage or unobserved chunking/embedding phases.

This session has no attached browser-control session, so the previously
authenticated page could not be driven to submit a fresh file. No new
upload-to-index-to-answer evidence was recorded. Current verification after
the code and report fixes: 193 Python tests passed with one third-party
deprecation warning, 14 JavaScript tests passed, 21 TypeScript tests passed,
44 backend tests passed, and frontend/backend builds passed. ESLint has zero
errors and 34 remaining warnings. The six-variant sample and paper status are
tracked separately below and in `FINAL_EXPERIMENT_REPORT.md`.

## Authenticated chat follow-up (2026-11-10)

The user signed in to the dedicated test account. The existing `RAAG _4_-2.pdf` document appears ready with 25 chunks. An authenticated chat asked about the AI-writing percentage shown on page 2; the answer cited page 2, displayed that document as the source scope, and retained the scope after a page reload. Historical messages created before the scope field was persisted still display `Scope not recorded`; their missing value is not reconstructed.

| Current check | Result |
| --- | --- |
| Frontend `http://localhost:5173/` | HTTP 200 |
| Backend `/api/v1/health` | HTTP 200; database connected and `ready=true` |
| AI `/health` | HTTP 200; `generation_preflight=not_performed`, so this is not proof of a live generation call |
| Ollama `/api/tags` | HTTP 200; local `qwen2.5-coder:3b` is available |
| Fresh synthetic fixture upload in this follow-up | Not completed; browser control detached before the file picker opened. No new upload was submitted. |

The app workflow therefore has authenticated chat, citation, and scope-persistence evidence, but this follow-up did not establish a fresh upload-to-index transition. Cross-tenant authorization and upload failure cases remain untested live. The fixed upload workflow still needs the separate fixture upload and indexing confirmation.

Verification recorded during this follow-up: backend tests 42/42; frontend TypeScript tests 19/19; frontend JavaScript tests 14/14; AI-service tests 90/90; experiment tests 88/88. Frontend and backend builds passed. Scoped ESLint reported 0 errors and 34 warnings. The LaTeX source passed structural checks (balanced braces/environments, unique labels, resolved citations and references), but no TeX compiler was installed, so no fresh PDF was built or visually reviewed. These are dated results, not verification rerun for later code changes.

## Follow-up evidence and remaining coverage

| Service/check | Result |
| --- | --- |
| Frontend `http://localhost:5173/` | HTTP 200 during the recorded follow-up. |
| Backend `http://localhost:3001/api/v1/health` | HTTP 200; response reported `database=connected` and `ready=true`. |
| AI `http://127.0.0.1:8000/health` | HTTP 200; health reported `generation_preflight=not_performed`. This endpoint does not prove a generation request succeeded. |
| Ollama `/api/tags` | HTTP 200; local `qwen2.5-coder:3b` was available at that time. |
| Signed-in session | Sign-in completed for the dedicated test account. No credentials were recorded in this report. |

| Acceptance step | Status in the 2026-11-10 follow-up | Evidence or limit |
| --- | --- | --- |
| Existing document state | OBSERVED | `RAAG _4_-2.pdf` appeared ready with 25 chunks. It was not uploaded during this follow-up. |
| Custom question about page 2 | OBSERVED | The chat UI returned an answer citing page 2 of that document. |
| Selected document scope | OBSERVED | The source scope was shown and remained after a page reload. Historical messages without saved scope still show `Scope not recorded`. |
| Fresh supported-file upload and indexing | NOT RUN | The browser file picker detached before submission; this follow-up provides no new upload-to-index evidence. |
| B2 persistence for a fresh upload | NOT VERIFIED | No fresh upload was submitted. |
| Cross-tenant authorization | NOT LIVE-TESTED | No two-account browser test was recorded. |
| Malformed/unsupported upload failures | NOT LIVE-TESTED | No live upload failure matrix was executed. |
| Provider outage behavior | NOT LIVE-TESTED | Unit/source checks do not establish live outage behavior. |

The follow-up establishes signed-in chat against an already indexed document, a visible page-2 citation, and source-scope persistence. It does **not** establish a fresh authenticated upload-to-index-to-answer flow. The older 2026-11-06 baseline report said sign-in was pending; that status was superseded by this limited follow-up, while the fresh-upload and two-account gaps remain open.
