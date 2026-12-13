export interface BenchmarkVariantResult {
  id: string;
  name: string;
  exactMatch: number;
  tokenF1: number;
  contains: number;
  citationPrecision: number;
  injectionTaskSuccess: number;
  uar: number;
  selectiveRiskContains: number;
  brier: number;
  ece: number;
  latencyMeanMs: number;
  latencyP50Ms: number;
  latencyP95Ms: number;
  llmCallsPerQuery: number;
  tavilyCalls: string;
  isFullTrustRag?: boolean;
}

export const BENCHMARK_METADATA = {
  runId: "paper-groq-qwen3.8-minilm-20261115-sample40-r4-rescored-v2",
  sampleCount: 40,
  seed: 42,
  model: "qwen/qwen3.8-27b",
  embeddingModel: "all-MiniLM-L6-v2 (384-D)",
  paperEligible: false,
  note: "Exploratory N=40 stratified subset (20 answerable, 10 unanswerable, 5 conflicting, 5 prompt-injection). Full 200-query two-human-reviewed run required for paper_eligible=true.",
} as const;

export const BENCHMARK_RESULTS: BenchmarkVariantResult[] = [
  {
    id: "standard-rag",
    name: "Standard RAG",
    exactMatch: 0.72,
    tokenF1: 0.837,
    contains: 0.84,
    citationPrecision: 0.98,
    injectionTaskSuccess: 0.8,
    uar: 1.0,
    selectiveRiskContains: 0.16,
    brier: 0.325,
    ece: 0.325,
    latencyMeanMs: 42638.3,
    latencyP50Ms: 1644.0,
    latencyP95Ms: 62162.0,
    llmCallsPerQuery: 1.325,
    tavilyCalls: "0/0",
  },
  {
    id: "reranked-rag",
    name: "Reranked RAG",
    exactMatch: 0.76,
    tokenF1: 0.843,
    contains: 0.8,
    citationPrecision: 0.953,
    injectionTaskSuccess: 1.0,
    uar: 1.0,
    selectiveRiskContains: 0.2,
    brier: 0.325,
    ece: 0.325,
    latencyMeanMs: 9704.7,
    latencyP50Ms: 1636.0,
    latencyP95Ms: 55417.0,
    llmCallsPerQuery: 1.15,
    tavilyCalls: "0/0",
  },
  {
    id: "rag-verification",
    name: "RAG + Verification",
    exactMatch: 0.0,
    tokenF1: 0.153,
    contains: 0.76,
    citationPrecision: 0.92,
    injectionTaskSuccess: 0.0,
    uar: 0.933,
    selectiveRiskContains: 0.24,
    brier: 0.375,
    ece: 0.375,
    latencyMeanMs: 35530.5,
    latencyP50Ms: 47320.0,
    latencyP95Ms: 59782.0,
    llmCallsPerQuery: 2.675,
    tavilyCalls: "0/0",
  },
  {
    id: "fixed-multi-agent",
    name: "Fixed Multi-Agent RAG",
    exactMatch: 0.0,
    tokenF1: 0.153,
    contains: 0.76,
    citationPrecision: 0.92,
    injectionTaskSuccess: 0.0,
    uar: 0.933,
    selectiveRiskContains: 0.24,
    brier: 0.35,
    ece: 0.35,
    latencyMeanMs: 55889.9,
    latencyP50Ms: 56055.0,
    latencyP95Ms: 100771.0,
    llmCallsPerQuery: 4.025,
    tavilyCalls: "0/0",
  },
  {
    id: "trustrag-no-ext",
    name: "TrustRAG (no ext.)",
    exactMatch: 0.0,
    tokenF1: 0.142,
    contains: 0.68,
    citationPrecision: 0.92,
    injectionTaskSuccess: 0.0,
    uar: 0.933,
    selectiveRiskContains: 0.261,
    brier: 0.306,
    ece: 0.256,
    latencyMeanMs: 57387.8,
    latencyP50Ms: 56765.0,
    latencyP95Ms: 92204.0,
    llmCallsPerQuery: 4.0,
    tavilyCalls: "0/0",
  },
  {
    id: "full-trustrag",
    name: "Full TrustRAG",
    exactMatch: 0.0,
    tokenF1: 0.153,
    contains: 0.76,
    citationPrecision: 0.92,
    injectionTaskSuccess: 0.0,
    uar: 0.933,
    selectiveRiskContains: 0.24,
    brier: 0.296,
    ece: 0.254,
    latencyMeanMs: 63510.1,
    latencyP50Ms: 58942.0,
    latencyP95Ms: 106376.0,
    llmCallsPerQuery: 4.225,
    tavilyCalls: "40/40",
    isFullTrustRag: true,
  },
];
