# TrustRAG Architecture Map Design

## Goal

Add an interactive graphical map inside the TrustRAG console that helps a user
understand how this application's own frontend, API, RAG service, and data
storage fit together. The map is inspired by the navigable, explanatory
knowledge graph concept in Understand Anything, but is a curated TrustRAG
architecture view rather than a codebase scanner.

## Scope and non-goals

- Add a dedicated authenticated `/app/architecture` page and a corresponding
  app-navigation item.
- Show the primary upload and question-answering flows across the frontend,
  Express API, FastAPI RAG/consensus service, and MongoDB/vector storage.
- Include external identity and optional verification boundaries only where
  relevant to the actual code paths.
- Let users search and filter map components, select a node, inspect its
  explanation and source paths, and see its directly connected components.
- Do not accept arbitrary repositories, scan source files at runtime, call an
  LLM, add API/database behavior, or introduce a graph-rendering dependency.

## Architecture

The page is implemented with existing TanStack Router, React, Tailwind, and
Lucide patterns. A typed, local graph definition in
`src/lib/architecture-map.ts` is the single source for nodes, categories,
relationships, descriptions, and source paths. A dedicated route at
`src/routes/app.architecture.tsx` renders this definition as a responsive,
accessible SVG diagram. The existing navigation in `src/routes/app.tsx` gains
the new item; TanStack's Vite plugin should regenerate `src/routeTree.gen.ts`
from the file route.

The curated nodes represent the actual app boundaries: React console pages;
Express routes/controllers/services; FastAPI request handling; retrieval,
agent, and deterministic consensus stages; MongoDB document/vector storage;
and external auth or verification where the code confirms those connections.
Edges are labeled by flow (for example upload, query, evidence, or auth) and
show direction. Each node's source paths point to existing files or folders
that substantiate its role.

The graph is static application metadata, not content derived from a user's
uploaded documents. Consequently, the page has no loading, network-error, or
empty-data state; defects in the curated graph should be caught by tests.

## Interaction and accessibility

- Search narrows/highlights matching components; category filters distinguish
  frontend, API, AI/RAG, storage, and external boundaries.
- Selecting a node visually emphasizes it and its direct relationships, and
  opens a detail panel with a concise explanation and source paths.
- The selected-node details sit beside the graph on wide screens and below it
  on narrow screens.
- Nodes are keyboard reachable and have accessible names; selection and
  highlighting are not conveyed by color alone.
- The graph remains readable at mobile widths without requiring pan/zoom
  behavior or additional libraries.

## Testing and verification

Add focused Node built-in test coverage for graph-data integrity (unique node
IDs, valid relationship endpoints, and usable source paths) and search/filter
or selection behavior. Follow the existing `test/*.test.ts` conventions.
Verify the focused test, `pnpm lint`, and `pnpm build` from `trustarc-core`.

## Files expected to change

- `src/lib/architecture-map.ts` — typed curated graph and small pure helpers.
- `src/routes/app.architecture.tsx` — map page and interactive SVG.
- `src/routes/app.tsx` — app navigation entry and route typing.
- `src/routeTree.gen.ts` — generated route metadata only if updated by the
  TanStack Router plugin.
- `test/architecture-map.test.ts` — graph integrity and interaction-helper
  tests.

No existing user changes are to be overwritten or reverted.
