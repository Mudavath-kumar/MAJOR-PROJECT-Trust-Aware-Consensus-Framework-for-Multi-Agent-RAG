export type ArchitectureCategory = "frontend" | "backend" | "ai" | "storage" | "external";

export interface ArchitectureNode {
  readonly id: string;
  readonly label: string;
  readonly category: ArchitectureCategory;
  readonly summary: string;
  readonly sourcePaths: readonly string[];
  readonly position: Readonly<{ x: number; y: number }>;
}

export interface ArchitectureEdge {
  readonly id: string;
  readonly from: string;
  readonly to: string;
  readonly label: string;
  readonly curveOffset?: number;
}

export const ARCHITECTURE_NODES: readonly ArchitectureNode[] = [
  {
    id: "console",
    label: "TrustRAG Console",
    category: "frontend",
    summary: "React workspace for uploading documents and asking evidence-grounded questions.",
    sourcePaths: ["src/routes/app.tsx", "src/routes/app.chat.tsx", "src/routes/app.upload.tsx"],
    position: { x: 130, y: 170 },
  },
  {
    id: "express-api",
    label: "Express API",
    category: "backend",
    summary: "Authenticates requests and routes document and chat operations to backend services.",
    sourcePaths: [
      "backend/src/server.ts",
      "backend/src/routes/chat.routes.ts",
      "backend/src/routes/document.routes.ts",
    ],
    position: { x: 390, y: 170 },
  },
  {
    id: "document-ingestion",
    label: "Document Ingestion",
    category: "backend",
    summary: "Prepares uploaded documents and coordinates their storage for retrieval.",
    sourcePaths: [
      "backend/src/services/document-upload-preparation.ts",
      "backend/src/services/storage.service.ts",
    ],
    position: { x: 390, y: 365 },
  },
  {
    id: "rag-service",
    label: "FastAPI RAG Service",
    category: "ai",
    summary: "Runs the retrieval-augmented answer pipeline for backend chat requests.",
    sourcePaths: ["ai-service/app/main.py", "ai-service/app/api/rag.py"],
    position: { x: 650, y: 170 },
  },
  {
    id: "retrieval",
    label: "Retrieval & Vector Search",
    category: "ai",
    summary: "Chunks and embeds content, then retrieves relevant document evidence.",
    sourcePaths: [
      "ai-service/app/rag/chunker.py",
      "ai-service/app/rag/embeddings.py",
      "ai-service/app/rag/vectorstore.py",
    ],
    position: { x: 650, y: 365 },
  },
  {
    id: "agent-review",
    label: "Research & Claim Review",
    category: "ai",
    summary: "Researcher proposes claims, fact checker verifies evidence, and critic flags risks.",
    sourcePaths: [
      "ai-service/app/agents/researcher.py",
      "ai-service/app/agents/fact_checker.py",
      "ai-service/app/agents/critic.py",
    ],
    position: { x: 860, y: 365 },
  },
  {
    id: "consensus",
    label: "Deterministic Decision",
    category: "ai",
    summary:
      "Applies the decision policy to verified claims and returns answer, partial answer, or abstention.",
    sourcePaths: ["ai-service/app/consensus/engine.py", "ai-service/app/consensus/decision.py"],
    position: { x: 860, y: 555 },
  },
  {
    id: "mongo-data",
    label: "MongoDB Document Data",
    category: "storage",
    summary: "Stores document and chunk records used by the application and vector retrieval.",
    sourcePaths: [
      "backend/src/config/database.ts",
      "backend/src/models/Document.ts",
      "backend/src/models/Chunk.ts",
    ],
    position: { x: 390, y: 565 },
  },
  {
    id: "auth",
    label: "Clerk & API Auth",
    category: "external",
    summary:
      "Clerk supplies the frontend session token that the backend authentication middleware verifies.",
    sourcePaths: ["src/routes/app.tsx", "backend/src/middleware/auth.ts"],
    position: { x: 130, y: 555 },
  },
];

export const ARCHITECTURE_EDGES: readonly ArchitectureEdge[] = [
  {
    id: "console-upload",
    from: "console",
    to: "express-api",
    label: "upload / query",
    curveOffset: -34,
  },
  { id: "api-ingestion", from: "express-api", to: "document-ingestion", label: "prepare upload" },
  { id: "ingestion-mongo", from: "document-ingestion", to: "mongo-data", label: "store documents" },
  { id: "api-rag", from: "express-api", to: "rag-service", label: "chat request" },
  { id: "rag-retrieval", from: "rag-service", to: "retrieval", label: "retrieve evidence" },
  { id: "retrieval-mongo", from: "retrieval", to: "mongo-data", label: "vector search" },
  { id: "retrieval-review", from: "retrieval", to: "agent-review", label: "grounded context" },
  { id: "review-consensus", from: "agent-review", to: "consensus", label: "claim verdicts" },
  { id: "consensus-api", from: "consensus", to: "express-api", label: "decision + answer" },
  {
    id: "api-console",
    from: "express-api",
    to: "console",
    label: "response",
    curveOffset: 34,
  },
  { id: "auth-api", from: "auth", to: "express-api", label: "session verification" },
];

export function filterArchitectureNodes(
  query: string,
  category?: ArchitectureCategory,
): readonly ArchitectureNode[] {
  const normalizedQuery = query.trim().toLowerCase();

  return ARCHITECTURE_NODES.filter((node) => {
    if (category && node.category !== category) return false;
    if (!normalizedQuery) return true;

    return [node.label, node.summary, ...node.sourcePaths].some((value) =>
      value.toLowerCase().includes(normalizedQuery),
    );
  });
}

export function getRelatedNodeIds(nodeId: string): ReadonlySet<string> {
  const relatedNodeIds = new Set<string>();

  for (const edge of ARCHITECTURE_EDGES) {
    if (edge.from === nodeId) relatedNodeIds.add(edge.to);
    if (edge.to === nodeId) relatedNodeIds.add(edge.from);
  }

  return relatedNodeIds;
}

export function isArchitectureEdgeRelated(
  edge: ArchitectureEdge,
  selectedNodeId: string | null,
): boolean {
  return selectedNodeId === null || edge.from === selectedNodeId || edge.to === selectedNodeId;
}
