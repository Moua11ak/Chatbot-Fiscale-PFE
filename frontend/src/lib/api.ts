const API_BASE = "/api";

// ── Auth types ─────────────────────────────────────────────────────────────

export interface UserResponse {
  id: number;
  email: string;
  name: string;
  role: string;
  status: string;
  created_at: string;
  approved_at: string | null;
  approved_by: string | null;
  admin_requested_at: string | null;
}

export interface MeResponse {
  id: number;
  email: string;
  name: string;
  role: string;
  admin_requested_at: string | null;
}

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

// ── Analytics types ──────────────────────────────────────────────────────────

export interface ModelUsage {
  model: string;
  provider: string | null;
  count: number;
}

export interface LabelCount {
  label: string;
  count: number;
}

export interface TimePoint {
  date: string;
  count: number;
}

export interface AlertItem {
  key: string;
  level: "warning" | "critical";
  title: string;
  message: string;
  value?: number | null;
  threshold?: number | null;
}

export interface AnalyticsResponse {
  total_questions: number;
  total_golden: number;
  total_annotated: number;
  annotation_rate: number;
  total_users: number;
  active_users: number;
  pending_users: number;
  abroge_exposed: number;
  avg_latency_retrieval_ms: number;
  avg_latency_generation_ms: number;
  tokens_est_total: number;
  tokens_est_prompt: number;
  tokens_est_completion: number;
  window_days: number;
  by_model: ModelUsage[];
  by_provider: LabelCount[];
  by_language: LabelCount[];
  by_day: TimePoint[];
  top_documents: LabelCount[];
  first_question_at: string | null;
  last_question_at: string | null;
  alerts: AlertItem[];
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
    credentials: "include",
    body: JSON.stringify(params),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `Erreur ${res.status}`);
  }
  return res.json();
}

// ── Puter/Kimi K2 experimental path ─────────────────────────────────────────
// Retrieval + prompt only — no LLM call. The client then sends the returned
// prompt to Puter's in-browser Kimi K2 model instead of the backend's Groq call.

export interface PrepareResponse {
  prompt: string;
  system_prompt: string;
  chunks: ChunkInfo[];
  n_chunks: number;
  latency_retrieval_ms: number;
}

export async function prepareChat(params: {
  question: string;
  langue?: string | null;
  theme?: string | null;
  top_k?: number;
  top_n?: number;
  history?: HistoryMessage[];
}): Promise<PrepareResponse> {
  const res = await fetch(`${API_BASE}/chat/prepare`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    credentials: "include",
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
  const res = await fetch(`${API_BASE}/stats`, { credentials: "include" });
  if (!res.ok) throw new Error("Stats inaccessibles");
  return res.json();
}

export async function getAnalytics(days = 30): Promise<AnalyticsResponse> {
  const res = await fetch(`${API_BASE}/analytics?days=${days}`, { credentials: "include" });
  if (!res.ok) throw new Error("Analytique inaccessible");
  return res.json();
}

export async function getAlerts(): Promise<AlertItem[]> {
  const res = await fetch(`${API_BASE}/alerts`, { credentials: "include" });
  if (!res.ok) throw new Error("Alertes inaccessibles");
  return res.json();
}

export async function getLogs(limit = 100, golden = false): Promise<LogEntry[]> {
  const res = await fetch(`${API_BASE}/logs?limit=${limit}&golden=${golden}`, { credentials: "include" });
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
    credentials: "include",
    body: JSON.stringify({ ground_truth: groundTruth, is_golden: isGolden }),
  });
  if (!res.ok) throw new Error("Annotation échouée");
}

export async function exportRAGAS(goldenOnly = true): Promise<unknown> {
  const res = await fetch(`${API_BASE}/export/ragas?golden_only=${goldenOnly}`, { credentials: "include" });
  if (!res.ok) throw new Error("Export échoué");
  return res.json();
}

export async function deleteDocument(sourceFile: string): Promise<{ deleted: string; n_chunks_removed: number }> {
  const res = await fetch(`${API_BASE}/documents/${encodeURIComponent(sourceFile)}`, {
    method: "DELETE",
    credentials: "include",
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `Erreur ${res.status}`);
  }
  return res.json();
}

export async function getThemes(): Promise<string[]> {
  const res = await fetch(`${API_BASE}/themes`, { credentials: "include" });
  if (!res.ok) throw new Error("Thèmes inaccessibles");
  const data = await res.json();
  return data.themes as string[];
}

// ── Auth API ───────────────────────────────────────────────────────────────

export async function getMe(): Promise<MeResponse> {
  const res = await fetch(`${API_BASE}/auth/me`, { credentials: "include" });
  if (!res.ok) throw new Error("Non authentifié");
  return res.json();
}

export async function logout(): Promise<void> {
  await fetch(`${API_BASE}/auth/logout`, { method: "POST", credentials: "include" });
}

export async function signup(params: { email: string; name: string; password: string }): Promise<{ ok: boolean; message: string }> {
  const res = await fetch(`${API_BASE}/auth/signup`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(params),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail ?? `Erreur ${res.status}`);
  return data;
}

export async function verifyEmail(token: string): Promise<{ ok: boolean; role: string; name: string }> {
  const res = await fetch(`${API_BASE}/auth/verify-email`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    credentials: "include",
    body: JSON.stringify({ token }),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail ?? `Erreur ${res.status}`);
  return data;
}

// ── User management API (super_admin) ─────────────────────────────────────

export async function listUsers(): Promise<UserResponse[]> {
  const res = await fetch(`${API_BASE}/admin/users`, { credentials: "include" });
  if (!res.ok) throw new Error("Accès refusé");
  return res.json();
}

export async function approveUser(userId: number): Promise<void> {
  const res = await fetch(`${API_BASE}/admin/users/${userId}/approve`, {
    method: "PATCH",
    credentials: "include",
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail ?? `Erreur ${res.status}`);
  }
}

export async function disableUser(userId: number): Promise<void> {
  const res = await fetch(`${API_BASE}/admin/users/${userId}/disable`, {
    method: "PATCH",
    credentials: "include",
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail ?? `Erreur ${res.status}`);
  }
}

export async function promoteUser(userId: number): Promise<void> {
  const res = await fetch(`${API_BASE}/admin/users/${userId}/promote`, {
    method: "PATCH",
    credentials: "include",
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail ?? `Erreur ${res.status}`);
  }
}

export async function requestAdminAccess(): Promise<{ ok: boolean; message: string }> {
  const res = await fetch(`${API_BASE}/auth/request-admin`, {
    method: "POST",
    credentials: "include",
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail ?? `Erreur ${res.status}`);
  return data;
}
