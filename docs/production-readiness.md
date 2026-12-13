# TrustRAG production readiness

This document records the checks that must be true before calling the deployed
system production-ready.

## Verification status

The test counts in earlier copies of this guide describe an older workspace
snapshot; they are not evidence that the current revision or deployment passes
the release gate. This documentation update did not run application tests or
verify a live deployment. Before release, record the tested Git revision,
commands, full outputs, and any remaining failures for backend tests and
typecheck, frontend tests and build, AI-service tests, and the deployment
contract checks.

The local AI-service environment is available at
`ai-service/.venv/Scripts/python.exe` and reports Python 3.12.14. Use the
repository's configured environment rather than assuming Python is absent or
requiring an unpinned interpreter from elsewhere.

## Deployment contract

Vercel must build from the repository root with pnpm and set:

```text
VITE_API_URL=https://trustrag-backend-j3oe.onrender.com/api/v1
VITE_CLERK_PUBLISHABLE_KEY=<frontend publishable key>
```

Render must run these two services from the same repository revision:

```text
trustrag-backend-j3oe  -> backend/ -> npm install --include=dev && npm run build
trustrag-ai-service   -> Dockerfile.ai-service -> FastAPI on port 8000
```

Both services must receive the same `AI_SERVICE_TOKEN`.

## Required secret names

Do not put values in this file or in chat. Set the values in Render/Vercel
secret managers:

```text
MONGODB_URI
GEMINI_API_KEY
OPENROUTER_API_KEY
GROQ_API_KEY
TAVILY_API_KEY
AI_SERVICE_TOKEN
SETTINGS_ENCRYPTION_KEY
B2_ENDPOINT
B2_REGION
B2_KEY_ID
B2_APPLICATION_KEY
B2_BUCKET_NAME
CLERK_PUBLISHABLE_KEY
CLERK_SECRET_KEY
FRONTEND_URL
CORS_ALLOWED_ORIGINS
VITE_API_URL
VITE_CLERK_PUBLISHABLE_KEY
```

`GEMINI_API_KEY` is required for the configured Gemini document embeddings.
The Render blueprint declares Groq, OpenRouter, and Gemini generation
credentials and sets `LLM_PROVIDER=auto`; the router's provider selection is
controlled by that setting and the available credentials. Do not describe
OpenRouter as the sole LLM fallback. The production `auto` setting does not
pin a benchmark provider. For reproducible research, use the variant configs'
explicit provider/model, disable fallback to any other provider, and verify
the recorded provider/model for every successful prediction. Tavily is needed
only when external verification is enabled; its request receives the search
query, while retrieved corpus context and returned search results are sent to
the verifier LLM.

## Live verification gate

After both Render services and Vercel deploy the same revision:

1. `GET https://trustrag-ai-service.onrender.com/health` reports `ready: true`.
2. `GET https://trustrag-backend-j3oe.onrender.com/api/v1/health` reports
   `ready: true`, with connected MongoDB and healthy AI service.
3. Unauthenticated `GET /api/v1/auth/me`, `/documents`, and `/settings`
   return `401`, never a demo user or settings record.
4. A logged-in user uploads a non-sensitive TXT test document.
5. The document reaches `ready` with a positive chunk count and exists in B2.
6. A question scoped to that document returns evidence from that document.
7. A second user cannot retrieve the first user's document, chunks, or answer.
8. Deleting the document removes its B2 object, MongoDB metadata, and vectors.

The live deployment previously failed this gate because Vercel and Render were
serving the old revision. A 200 health response alone is not proof of the
upload-to-answer path.
