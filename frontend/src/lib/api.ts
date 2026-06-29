const API_BASE = "/api";

// ── Types ──────────────────────────────────────────────────────────────────

export interface ChunkInfo {
  source_file: string;
  context: string;
  excerpt: string;
  rerank_score: number | null;
  rrf_score: number | null;
  score: number | null;
  est_abroge: boolean;
}

export interface ChatResponse {
  log_id: number;
  answer: string;
  chunks: ChunkInfo[];
  n_chunks: number;
  latency_retrieval_ms: number;
  latency_generation_ms: number;
  provider: string;
  model: string;
}

export interface HealthResponse {
  status: "ok" | "degraded";
  db_connected: boolean;
  corpus_size: number;
  reranker: string;
}

export interface StatsResponse {
  total_chunks: number;
  by_doc_type: Record<string, number>;
  by_source_file: Record<string, number>;
}

export interface LogEntry {
  id: number;
  question: string;
  answer: string;
  langue: string | null;
  top_k: number;
  top_n: number;
  latency_retrieval_ms: number;
  latency_generation_ms: number;
  provider: string;
  model: string;
  is_golden: boolean;
  ground_truth: string | null;
  created_at: string;
}

// ── API Calls ──────────────────────────────────────────────────────────────

export interface HistoryMessage {
  role: "user" | "assistant";
  content: string;
}

export async function postChat(params: {
  question: string;
  langue?: string | null;
  top_k?: number;
  top_n?: number;
  history?: HistoryMessage[];
}): Promise<ChatResponse> {
  const res = await fetch(`${API_BASE}/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(params),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `Erreur ${res.status}`);
  }
  return res.json();
}

export async function getHealth(): Promise<HealthResponse> {
  const res = await fetch(`${API_BASE}/health`);
  if (!res.ok) throw new Error("API inaccessible");
  return res.json();
}

export async function getStats(): Promise<StatsResponse> {
  const res = await fetch(`${API_BASE}/stats`);
  if (!res.ok) throw new Error("Stats inaccessibles");
  return res.json();
}

export async function getLogs(limit = 100, golden = false): Promise<LogEntry[]> {
  const res = await fetch(`${API_BASE}/logs?limit=${limit}&golden=${golden}`);
  if (!res.ok) throw new Error("Logs inaccessibles");
  return res.json();
}

export async function annotateLog(
  logId: number,
  groundTruth: string,
  isGolden: boolean
): Promise<void> {
  const res = await fetch(`${API_BASE}/logs/${logId}/annotate`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ ground_truth: groundTruth, is_golden: isGolden }),
  });
  if (!res.ok) throw new Error("Annotation échouée");
}

export async function exportRAGAS(goldenOnly = true): Promise<unknown> {
  const res = await fetch(`${API_BASE}/export/ragas?golden_only=${goldenOnly}`);
  if (!res.ok) throw new Error("Export échoué");
  return res.json();
}

export async function deleteDocument(sourceFile: string): Promise<{ deleted: string; n_chunks_removed: number }> {
  const res = await fetch(`${API_BASE}/documents/${encodeURIComponent(sourceFile)}`, {
    method: "DELETE",
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `Erreur ${res.status}`);
  }
  return res.json();
}

export async function getThemes(): Promise<string[]> {
  const res = await fetch(`${API_BASE}/themes`);
  if (!res.ok) throw new Error("Thèmes inaccessibles");
  const data = await res.json();
  return data.themes as string[];
}
