/**
 * TrustRAG Frontend API Client
 * Connects to the configured Express backend.
 * Fails explicitly when the backend is unavailable so the UI never presents
 * local-only data as successfully persisted or indexed knowledge.
 */
import { fetchWithRetry } from "./retry";

const DEFAULT_PRODUCTION_API_URL = "https://trustrag-backend-j3oe.onrender.com/api/v1";
const DEFAULT_DEVELOPMENT_API_URL = "http://localhost:3001/api/v1";
const configuredApiUrl = import.meta.env.VITE_API_URL?.trim();
const isLocalApiUrl = (value: string) =>
  /^https?:\/\/(localhost|127\.0\.0\.1)(?::\d+)?(?:\/|$)/i.test(value);

// Vercel can occasionally build without the project variable, or with a stale
// local value. Never ship a browser bundle that points production users at a
// machine-local backend.
let rawBase = (
  import.meta.env.PROD && (!configuredApiUrl || isLocalApiUrl(configuredApiUrl))
    ? DEFAULT_PRODUCTION_API_URL
    : configuredApiUrl || DEFAULT_DEVELOPMENT_API_URL
)
  .trim()
  .replace(/\/+$/, "");
if (!rawBase.endsWith("/api/v1") && !rawBase.endsWith("/v1")) {
  rawBase += "/api/v1";
}
const API_BASE_URL = rawBase;
// Local CPU inference can take several minutes for sequential multi-agent
// requests. Keep production deadlines bounded while allowing local Ollama runs
// to complete instead of aborting the browser request midway.
const API_REQUEST_TIMEOUT_MS = isLocalApiUrl(API_BASE_URL) ? 600_000 : 130_000;
const DOCUMENT_UPLOAD_TIMEOUT_MS = 300_000;

type AuthTokenProvider = () => Promise<string | null>;

export type DecisionStatus = "answer" | "partial" | "abstain";

export type DecisionScoreComponents = {
  retrieval_quality?: number;
  claim_support?: number;
  citation_coverage?: number;
  critic_safety?: number;
};

export type AssistantDecision = {
  status?: "reached" | "partial" | "failed";
  decision_status?: DecisionStatus;
  decision_score?: number;
  abstention_reason?: string | null;
  score_components?: DecisionScoreComponents;
  consensus_score?: number;
  agreement_ratio?: number;
  synthesis?: string;
};

export type ChatEvidenceSource = {
  chunk_id?: string;
  document_id?: string;
  document_name?: string;
  page_number?: number;
  text?: string;
  similarity_score?: number;
};

export type ChatBackendMessage = {
  _id?: string;
  sender?: "user" | "assistant";
  content: string;
  created_at?: string;
  confidence_score?: number;
  evidence_sources?: ChatEvidenceSource[];
  source_scope?: string[];
  source_document_ids?: string[];
  consensus?: AssistantDecision;
  agent_executions?: unknown[];
  evaluation_matrix?: unknown;
};

export type ApiUser = {
  _id: string;
  email: string;
  name?: string;
  created_at?: string;
};

export type RemoteDocument = {
  _id: string;
  original_name?: string;
  filename?: string;
  chunks_count?: number;
  status?: "uploaded" | "chunking" | "embedding" | "ready" | "failed" | string;
  file_size?: number;
  created_at?: string;
  source_trust_score?: number | string | null;
  tags?: string[];
};

export type DocumentChunk = {
  chunk_id?: string;
  text?: string;
  metadata?: { page?: number | string; page_number?: number | string };
};

export type AuditEvaluationMatrix = {
  faithfulness?: number | null;
  context_precision?: number | null;
  answer_relevance?: number | null;
  hallucination_risk?: "low" | "medium" | "high";
  composite_confidence?: number | null;
  consensus_alignment?: number | null;
};

export type AuditTrailRecord = {
  id: string;
  conversation_id: string;
  query: string;
  answer: string;
  confidence_score: number;
  consensus_status: string;
  consensus_score: number;
  decision_status?: DecisionStatus;
  decision_score?: number;
  abstention_reason?: string | null;
  score_components?: Record<string, number>;
  evaluation_matrix: AuditEvaluationMatrix;
  sources_count: number;
  created_at: string;
};

export type AuditTrailSummary = {
  total_evaluations: number;
  avg_faithfulness: number;
  avg_context_precision: number;
  avg_answer_relevance: number | null;
  hallucination_free_rate: number;
};

export type ConversationSummary = {
  _id: string;
  title: string;
  updated_at?: string;
};

export type EvidenceResponse = {
  message_id: string;
  evidence_sources: ChatEvidenceSource[];
  consensus: AssistantDecision | null;
  agent_executions: unknown[];
};

export type AnalyticsResponse = {
  metrics: {
    total_queries: number;
    avg_confidence_score: number;
    consensus_rate: number;
    avg_consensus_score: number;
    avg_latency_ms: number;
    total_documents_indexed: number;
    total_documents: number;
    total_chunks: number;
  };
  agent_performance: Array<{ agent: string; avg_confidence: number; avg_latency: number }>;
  recent_trends: Array<{ date: string; queries: number; avg_score: number }>;
  range: "7d" | "30d" | "all";
};

export type ApiSettings = {
  gemini_api_key?: string | null;
  tavily_api_key?: string | null;
  gemini_api_key_configured: boolean;
  tavily_api_key_configured: boolean;
  preferred_model?: string;
  similarity_top_k?: number;
  consensus_threshold?: number;
  enable_external_search?: boolean;
};

export type ApiSettingsUpdate = {
  gemini_api_key?: string;
  tavily_api_key?: string;
  preferred_model?: string;
  similarity_top_k?: number;
  consensus_threshold?: number;
  enable_external_search?: boolean;
};

export type HealthResponse = {
  status: "healthy" | "degraded" | "offline";
  backend: string;
  database?: "connected" | "offline";
  ready?: boolean;
  timestamp?: string;
  ai_service?: { status: "healthy" | "offline"; service: string };
};

export type ResearchReviewDecision = "approved" | "needs_correction";
export type ResearchAnswerType = "answerable" | "unanswerable" | "conflicting" | "prompt_injection";
export type ResearchReviewStatus = ResearchReviewDecision | "unreviewed";

export type ResearchBenchmarkList = {
  dataset: { version: string; sourceDatasetVersion: string; total: number };
  audit: { status: "passed" | "failed"; version: string; auditSha256: string; findings: string[] };
  progress: { unreviewed: number; approved: number; needs_correction: number; total: number };
  page: { number: number; size: number; total: number; pages: number };
  records: Array<{
    id: string;
    question: string;
    answerType: ResearchAnswerType;
    status: ResearchReviewStatus;
    notes: string;
    updatedAt: string | null;
  }>;
};

export type ResearchBenchmarkDetail = {
  record: {
    id: string;
    dataset_version: string;
    question: string;
    answer_type: ResearchAnswerType;
    gold_answer: string;
    gold_evidence_ids: string[];
    challenge: { intervention: string; synthetic: true } | null;
    source_dataset: { license: string; name: string; record_id: string; split: string };
  };
  source: {
    question: string;
    answer: string;
    supportingFacts: string[];
    supportingFactTitles: string[];
  } | null;
  documents: Array<{
    documentId: string;
    path: string;
    text: string;
    synthetic: boolean;
    evidenceIds: string[];
  }>;
  reviewBlockers: string[];
  audit: { status: "passed" | "failed"; version: string; auditSha256: string; findings: string[] };
  review: { decision: ResearchReviewDecision; notes: string; updatedAt: string } | null;
};

export class ApiClient {
  private static tokenProvider: AuthTokenProvider | null = null;

  static setTokenProvider(provider: AuthTokenProvider | null) {
    this.tokenProvider = provider;
  }

  private static readStoredToken(): string | null {
    if (typeof window === "undefined") return null;
    return localStorage.getItem("trustrag_token");
  }

  private static async getToken(): Promise<string | null> {
    if (this.tokenProvider) {
      const token = await this.tokenProvider();
      // Clerk tokens are refreshed on demand. Persisting each fresh token here
      // emits cross-tab storage events on every API request.
      if (token) return token;
    }
    return this.readStoredToken();
  }

  static setToken(token: string) {
    if (typeof window !== "undefined") {
      localStorage.setItem("trustrag_token", token);
    }
  }

  static clearToken() {
    if (typeof window !== "undefined") {
      localStorage.removeItem("trustrag_token");
    }
  }

  static getUserEmail(): string | null {
    if (typeof window === "undefined") return null;
    return localStorage.getItem("trustrag_user_email");
  }

  static setUserEmail(email: string) {
    if (typeof window !== "undefined") {
      localStorage.setItem("trustrag_user_email", email);
    }
  }

  static getUserName(): string | null {
    if (typeof window === "undefined") return null;
    return localStorage.getItem("trustrag_user_name");
  }

  static setUserName(name: string) {
    if (typeof window !== "undefined") {
      localStorage.setItem("trustrag_user_name", name);
    }
  }

  private static async request<T>(endpoint: string, options: RequestInit = {}): Promise<T> {
    const token = await this.getToken();
    const userEmail = this.getUserEmail();
    const userName = this.getUserName();

    const headers: Record<string, string> = {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(userEmail ? { "x-user-email": userEmail } : {}),
      ...(userName ? { "x-user-name": userName } : {}),
      ...((options.headers as Record<string, string>) || {}),
    };

    const url = `${API_BASE_URL}${endpoint}`;
    const response = await fetchWithRetry(
      url,
      {
        ...options,
        headers,
      },
      { timeoutMs: API_REQUEST_TIMEOUT_MS },
    );

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      throw new Error(errorData.message || errorData.error || `HTTP error ${response.status}`);
    }

    return response.json();
  }

  // Auth endpoints
  static async login(email: string, password: string) {
    return this.request<{ user: ApiUser; token: string }>("/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    });
  }

  static async register(name: string, email: string, password: string) {
    return this.request<{ user: ApiUser; token: string }>("/auth/register", {
      method: "POST",
      body: JSON.stringify({ name, email, password }),
    });
  }

  static async getMe() {
    return this.request<{ user: ApiUser }>("/auth/me");
  }

  // Document endpoints
  static async getDocuments() {
    return this.request<{ documents: RemoteDocument[] }>("/documents");
  }

  static async uploadDocument(formData: FormData) {
    const token = await this.getToken();
    const userEmail = this.getUserEmail();
    const userName = this.getUserName();

    const headers: Record<string, string> = {
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(userEmail ? { "x-user-email": userEmail } : {}),
      ...(userName ? { "x-user-name": userName } : {}),
    };

    const response = await fetchWithRetry(
      `${API_BASE_URL}/documents/upload`,
      {
        method: "POST",
        headers,
        body: formData,
      },
      { timeoutMs: DOCUMENT_UPLOAD_TIMEOUT_MS },
    );

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      throw new Error(errorData.message || errorData.error || `Upload failed (${response.status})`);
    }

    return response.json() as Promise<{
      document: { _id: string; status: string; chunks_count: number; original_name: string };
      message: string;
    }>;
  }

  static async uploadMultipleDocuments(formData: FormData) {
    const token = await this.getToken();
    const userEmail = this.getUserEmail();
    const userName = this.getUserName();

    const headers: Record<string, string> = {
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(userEmail ? { "x-user-email": userEmail } : {}),
      ...(userName ? { "x-user-name": userName } : {}),
    };

    const response = await fetchWithRetry(
      `${API_BASE_URL}/documents/upload-batch`,
      {
        method: "POST",
        headers,
        body: formData,
      },
      { timeoutMs: DOCUMENT_UPLOAD_TIMEOUT_MS },
    );

    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      throw new Error(
        errorData.message || errorData.error || `Batch upload failed (${response.status})`,
      );
    }

    return response.json() as Promise<{
      documents: Array<{
        _id: string;
        status: string;
        chunks_count: number;
        original_name: string;
      }>;
      total_uploaded: number;
      message: string;
    }>;
  }

  static async deleteDocument(id: string) {
    return this.request<{ success: boolean }>(`/documents/${id}`, {
      method: "DELETE",
    });
  }

  static async getDocumentChunks(id: string) {
    return this.request<{ chunks: DocumentChunk[] }>(`/documents/${id}/chunks`);
  }

  static async getAuditTrail() {
    return this.request<{
      records: AuditTrailRecord[];
      summary: AuditTrailSummary;
    }>("/evidence/audit-trail");
  }

  static async getResearchBenchmark(
    params: {
      page?: number;
      type?: ResearchAnswerType | "all";
      status?: ResearchReviewStatus | "all";
      search?: string;
    } = {},
  ) {
    const query = new URLSearchParams();
    if (params.page) query.set("page", String(params.page));
    if (params.type && params.type !== "all") query.set("type", params.type);
    if (params.status && params.status !== "all") query.set("status", params.status);
    if (params.search?.trim()) query.set("search", params.search.trim());
    const suffix = query.size ? `?${query.toString()}` : "";
    return this.request<ResearchBenchmarkList>(`/research/benchmark${suffix}`);
  }

  static async getResearchBenchmarkRecord(recordId: string) {
    return this.request<ResearchBenchmarkDetail>(
      `/research/benchmark/${encodeURIComponent(recordId)}`,
    );
  }

  static async saveResearchBenchmarkReview(
    recordId: string,
    review: { decision: ResearchReviewDecision; notes: string; expectedUpdatedAt: string | null },
  ) {
    return this.request<{
      review: { decision: ResearchReviewDecision; notes: string; updatedAt: string };
    }>(`/research/benchmark/${encodeURIComponent(recordId)}/review`, {
      method: "PUT",
      body: JSON.stringify(review),
    });
  }

  static async downloadResearchBenchmarkExport() {
    const token = await this.getToken();
    const response = await fetchWithRetry(
      `${API_BASE_URL}/research/benchmark/export`,
      {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      },
      { timeoutMs: API_REQUEST_TIMEOUT_MS },
    );
    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      throw new Error(errorData.error || errorData.message || `Export failed (${response.status})`);
    }
    return response.blob();
  }

  // Chat & Pipeline endpoints
  static async getConversations() {
    return this.request<{ conversations: ConversationSummary[] }>("/chat/conversations");
  }

  static async createConversation(title?: string) {
    return this.request<{ conversation: ConversationSummary }>("/chat/conversations", {
      method: "POST",
      body: JSON.stringify({ title }),
    });
  }

  static async deleteConversation(conversationId: string) {
    return this.request<{ success: boolean; message: string }>(
      `/chat/conversations/${conversationId}`,
      {
        method: "DELETE",
      },
    );
  }

  static async getMessages(conversationId: string) {
    return this.request<{ messages: ChatBackendMessage[] }>(
      `/chat/conversations/${conversationId}/messages`,
    );
  }

  static async sendMessage(conversationId: string, content: string, documentIds?: string[]) {
    return this.request<{
      user_message: ChatBackendMessage;
      assistant_message: {
        content: string;
        confidence_score?: number;
        evidence_sources?: ChatEvidenceSource[];
        consensus?: AssistantDecision;
        agent_executions?: unknown[];
        evaluation_matrix?: unknown;
      };
    }>(`/chat/conversations/${conversationId}/messages`, {
      method: "POST",
      body: JSON.stringify({ content, document_ids: documentIds }),
    });
  }

  // Evidence endpoints
  static async getEvidence(messageId: string) {
    return this.request<EvidenceResponse>(`/evidence/messages/${messageId}`);
  }

  // Analytics endpoints
  static async getAnalytics(range: "7d" | "30d" | "all" = "7d") {
    return this.request<AnalyticsResponse>(`/analytics/summary?range=${range}`);
  }

  // Settings endpoints
  static async getSettings() {
    return this.request<{ settings: ApiSettings }>("/settings");
  }

  static async updateSettings(settings: ApiSettingsUpdate) {
    return this.request<{ settings: ApiSettings }>("/settings", {
      method: "PUT",
      body: JSON.stringify(settings),
    });
  }

  // Health check — hits /health directly, not under /api/v1
  static async checkHealth() {
    const baseWithoutV1 = API_BASE_URL.replace(/\/api\/v1$/, "").replace(/\/v1$/, "");
    const response = await fetchWithRetry(`${baseWithoutV1}/health`, {}, { timeoutMs: 15_000 });
    if (!response.ok) throw new Error(`Health check failed (${response.status})`);
    return response.json() as Promise<HealthResponse>;
  }
}
