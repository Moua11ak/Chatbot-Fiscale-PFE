"use client";

import { useState, useEffect, useCallback, useRef } from "react";
import { Upload, FileText, RefreshCw, CheckCircle, AlertCircle, Clock, Database, BookOpen, Star } from "lucide-react";
import clsx from "clsx";
import { getStats, getLogs, annotateLog, exportRAGAS } from "@/lib/api";
import type { LogEntry, StatsResponse } from "@/lib/api";

type Tab = "corpus" | "logs";

export default function AdminPage() {
  const [tab, setTab]           = useState<Tab>("corpus");
  const [stats, setStats]       = useState<StatsResponse | null>(null);
  const [logs, setLogs]         = useState<LogEntry[]>([]);
  const [loadingStats, setLoadingStats] = useState(true);
  const [loadingLogs, setLoadingLogs]   = useState(false);

  const refreshStats = useCallback(async () => {
    setLoadingStats(true);
    try { setStats(await getStats()); } catch { setStats(null); }
    setLoadingStats(false);
  }, []);

  const refreshLogs = useCallback(async () => {
    setLoadingLogs(true);
    try { setLogs(await getLogs(50)); } catch { setLogs([]); }
    setLoadingLogs(false);
  }, []);

  useEffect(() => { refreshStats(); }, [refreshStats]);
  useEffect(() => { if (tab === "logs") refreshLogs(); }, [tab, refreshLogs]);

  return (
    <div className="max-w-5xl mx-auto w-full px-6 py-10 space-y-8">

      {/* Page header */}
      <div className="flex items-end justify-between">
        <div>
          <p className="text-[11px] font-semibold text-gold-500 uppercase tracking-widest mb-1">
            Panneau d'administration
          </p>
          <h2 className="text-2xl font-bold text-jibaya-800" style={{ fontFamily: "Georgia, serif" }}>
            Gestion du corpus
          </h2>
          <p className="text-gray-400 text-sm mt-1">
            Ajoutez des documents, consultez les interactions et exportez le dataset d'évaluation.
          </p>
        </div>
        <button
          onClick={refreshStats}
          className="flex items-center gap-2 text-sm text-gray-400 hover:text-jibaya-600 border border-gray-200 hover:border-jibaya-300 bg-white px-4 py-2 rounded-xl transition-all"
        >
          <RefreshCw size={13} className={loadingStats ? "animate-spin" : ""} />
          Actualiser
        </button>
      </div>

      {/* Stat cards */}
      <div className="grid grid-cols-3 gap-4">
        <StatCard icon={Database}  label="Chunks indexés"       value={stats?.total_chunks ?? "—"}                           loading={loadingStats} accent />
        <StatCard icon={FileText}  label="Documents"            value={stats ? Object.keys(stats.by_source_file).length : "—"} loading={loadingStats} />
        <StatCard icon={BookOpen}  label="Types de documents"   value={stats ? Object.keys(stats.by_doc_type).length : "—"}   loading={loadingStats} />
      </div>

      {/* Tabs */}
      <div className="border-b border-gray-200">
        <div className="flex gap-0">
          {(["corpus", "logs"] as Tab[]).map((t) => (
            <button
              key={t}
              onClick={() => setTab(t)}
              className={clsx(
                "px-5 py-3 text-sm font-medium border-b-2 -mb-px transition-all",
                tab === t
                  ? "border-jibaya-600 text-jibaya-700"
                  : "border-transparent text-gray-400 hover:text-gray-600 hover:border-gray-300"
              )}
            >
              {t === "corpus" ? "Corpus documentaire" : "Historique Q&A"}
            </button>
          ))}
        </div>
      </div>

      {tab === "corpus" && <CorpusTab stats={stats} loading={loadingStats} onRefreshStats={refreshStats} />}
      {tab === "logs"   && <LogsTab logs={logs} loading={loadingLogs} onRefresh={refreshLogs} />}
    </div>
  );
}

// ── Stat Card ──────────────────────────────────────────────────────────────

function StatCard({
  icon: Icon, label, value, loading, accent,
}: {
  icon: React.ElementType; label: string; value: number | string; loading: boolean; accent?: boolean;
}) {
  return (
    <div className={clsx(
      "bg-white rounded-2xl border p-5 flex items-center gap-4 transition-shadow hover:shadow-md",
      accent ? "border-gold-300/60" : "border-gray-100"
    )}>
      <div className={clsx(
        "w-11 h-11 rounded-xl flex items-center justify-center flex-shrink-0",
        accent ? "bg-gold-50" : "bg-jibaya-50"
      )}>
        <Icon size={20} className={accent ? "text-gold-500" : "text-jibaya-500"} />
      </div>
      <div>
        <p className="text-xs text-gray-400 font-medium mb-0.5">{label}</p>
        <p className="text-2xl font-bold text-jibaya-800">
          {loading ? <span className="text-gray-200 animate-pulse">—</span> : value}
        </p>
      </div>
    </div>
  );
}

// ── Corpus Tab ─────────────────────────────────────────────────────────────

function CorpusTab({ stats, loading, onRefreshStats }: {
  stats: StatsResponse | null;
  loading: boolean;
  onRefreshStats: () => void;
}) {
  const [uploading, setUploading]         = useState(false);
  const [processing, setProcessing]       = useState(false);
  const [uploadStatus, setUploadStatus]   = useState<"idle" | "success" | "error">("idle");
  const [uploadMessage, setUploadMessage] = useState("");
  const [dragOver, setDragOver]           = useState(false);
  const [lang, setLang]                   = useState<"fr" | "ar" | "others">("fr");

  const baselineRef  = useRef(0);
  const pollRef      = useRef<ReturnType<typeof setInterval> | null>(null);

  function stopPolling() {
    if (pollRef.current) { clearInterval(pollRef.current); pollRef.current = null; }
  }

  function startPolling(baseline: number) {
    stopPolling();
    pollRef.current = setInterval(async () => {
      try {
        const s = await getStats();
        if (s.total_chunks > baseline) {
          stopPolling();
          setProcessing(false);
          setUploadMessage(`Ingestion terminée — ${s.total_chunks - baseline} nouveaux chunks indexés.`);
          onRefreshStats();
        }
      } catch { /* keep polling */ }
    }, 4000);
  }

  useEffect(() => () => stopPolling(), []);

  async function handleUpload(files: FileList | null) {
    if (!files || files.length === 0) return;
    const file = files[0];
    if (!file.name.endsWith(".pdf")) {
      setUploadStatus("error"); setUploadMessage("Seuls les fichiers PDF sont acceptés."); return;
    }
    setUploading(true); setUploadStatus("idle");
    baselineRef.current = stats?.total_chunks ?? 0;

    const fd = new FormData();
    fd.append("file", file); fd.append("langue", lang);
    try {
      const res = await fetch("/api/ingest", { method: "POST", body: fd });
      if (!res.ok) { const e = await res.json().catch(() => ({})); throw new Error(e.detail || `Erreur ${res.status}`); }
      const data = await res.json();
      setUploadStatus("success");
      if (data.n_chunks != null) {
        setUploadMessage(`${file.name} ingéré — ${data.n_chunks} chunks créés.`);
        onRefreshStats();
      } else {
        setUploadMessage(`${file.name} sauvegardé — indexation en cours…`);
        setProcessing(true);
        startPolling(baselineRef.current);
      }
    } catch (err: unknown) {
      setUploadStatus("error");
      setUploadMessage(`Échec : ${err instanceof Error ? err.message : "Erreur inconnue"}`);
    }
    setUploading(false);
  }

  return (
    <div className="space-y-6">
      {/* Upload card */}
      <div className="bg-white rounded-2xl border border-gray-100 p-6 space-y-4">
        <div>
          <p className="text-sm font-semibold text-jibaya-700 mb-0.5">Ajouter un document</p>
          <p className="text-xs text-gray-400">Fiches DGI, Notes Communes, Circulaires, Code fiscal</p>
        </div>

        {/* Lang pills */}
        <div className="flex gap-2">
          {(["fr", "ar", "others"] as const).map((l) => (
            <button
              key={l}
              onClick={() => setLang(l)}
              className={clsx(
                "px-4 py-1.5 rounded-xl text-[13px] font-medium border transition-all",
                lang === l ? "bg-jibaya-600 text-white border-jibaya-600 shadow-sm" : "bg-white text-gray-500 border-gray-200 hover:border-jibaya-300"
              )}
            >
              {l === "fr" ? "Français" : l === "ar" ? "Arabe · عربي" : "Autre"}
            </button>
          ))}
        </div>

        {/* Drop zone */}
        <label
          className={clsx(
            "flex flex-col items-center justify-center w-full h-36 border-2 border-dashed rounded-2xl cursor-pointer transition-all",
            dragOver ? "border-jibaya-400 bg-jibaya-50/60" : "border-gray-200 bg-gray-50/50 hover:border-jibaya-300 hover:bg-jibaya-50/40"
          )}
          onDragOver={(e) => { e.preventDefault(); setDragOver(true); }}
          onDragLeave={() => setDragOver(false)}
          onDrop={(e) => { e.preventDefault(); setDragOver(false); handleUpload(e.dataTransfer.files); }}
        >
          <input type="file" accept=".pdf" className="hidden" onChange={(e) => handleUpload(e.target.files)} />
          {uploading ? (
            <div className="flex flex-col items-center gap-2">
              <RefreshCw size={22} className="text-jibaya-500 animate-spin" />
              <p className="text-sm text-jibaya-600 font-medium">Ingestion en cours…</p>
            </div>
          ) : (
            <div className="flex flex-col items-center gap-2">
              <Upload size={22} className="text-gray-300" />
              <p className="text-sm text-gray-500">
                Glissez un PDF ou <span className="text-jibaya-600 underline underline-offset-2">parcourez</span>
              </p>
            </div>
          )}
        </label>

        {processing && (
          <div className="space-y-2">
            <div className="flex items-center gap-2 text-[13px] text-jibaya-600 font-medium">
              <RefreshCw size={13} className="animate-spin flex-shrink-0" />
              <span>Indexation en cours — parse · embed · pgvector…</span>
            </div>
            <div className="h-1.5 bg-jibaya-100 rounded-full overflow-hidden">
              <div className="h-full w-full bg-jibaya-400 rounded-full animate-pulse" />
            </div>
          </div>
        )}

        {uploadStatus !== "idle" && (
          <div className={clsx(
            "flex items-center gap-2.5 text-sm rounded-xl px-4 py-3 border",
            uploadStatus === "success" ? "bg-green-50 text-green-700 border-green-100" : "bg-red-50 text-red-600 border-red-100"
          )}>
            {uploadStatus === "success" ? <CheckCircle size={15} /> : <AlertCircle size={15} />}
            {uploadMessage}
          </div>
        )}
      </div>

      {/* Document list */}
      <div className="bg-white rounded-2xl border border-gray-100 overflow-hidden">
        <div className="px-6 py-4 border-b border-gray-50 flex items-center justify-between">
          <p className="text-sm font-semibold text-jibaya-700">Documents indexés</p>
          <span className="text-xs text-gray-400">
            {stats ? Object.keys(stats.by_source_file).length : "—"} documents
          </span>
        </div>

        {loading ? (
          <div className="px-6 py-10 text-center text-gray-300 text-sm animate-pulse">Chargement…</div>
        ) : !stats || Object.keys(stats.by_source_file).length === 0 ? (
          <div className="px-6 py-10 text-center text-gray-400 text-sm">Aucun document indexé</div>
        ) : (
          <div className="divide-y divide-gray-50">
            {Object.entries(stats.by_source_file).sort((a, b) => b[1] - a[1]).map(([file, count]) => {
              const isAr = /[\u0600-\u06FF]/.test(file);
              return (
                <div key={file} className="flex items-center justify-between px-6 py-3.5 hover:bg-gray-50/60 transition-colors">
                  <div className="flex items-center gap-3 min-w-0">
                    <FileText size={14} className="text-gray-300 flex-shrink-0" />
                    <span
                      className="text-[13px] font-medium text-gray-700 truncate"
                      dir={isAr ? "rtl" : "ltr"}
                    >
                      {file.replace(".pdf", "")}
                    </span>
                  </div>
                  <div className="flex items-center gap-3 flex-shrink-0 ml-4">
                    <span className="text-xs text-gray-400">{count} chunks</span>
                    <span className="flex items-center gap-1 text-[11px] bg-emerald-50 text-emerald-600 border border-emerald-100 rounded-full px-2 py-0.5 font-medium">
                      <CheckCircle size={9} />
                      Indexé
                    </span>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}

// ── Logs Tab ───────────────────────────────────────────────────────────────

function LogsTab({ logs, loading, onRefresh }: { logs: LogEntry[]; loading: boolean; onRefresh: () => void }) {
  const [annotating, setAnnotating]   = useState<number | null>(null);
  const [groundTruth, setGroundTruth] = useState("");

  async function submit(logId: number) {
    if (!groundTruth.trim()) return;
    try {
      await annotateLog(logId, groundTruth.trim(), true);
      setAnnotating(null); setGroundTruth(""); onRefresh();
    } catch { alert("Annotation échouée"); }
  }

  async function handleExport() {
    try {
      const data = await exportRAGAS(true);
      const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = `ragas_golden_${new Date().toISOString().slice(0, 10)}.json`;
      a.click();
    } catch { alert("Export échoué"); }
  }

  const goldenCount = logs.filter((l) => l.is_golden).length;

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <p className="text-sm text-gray-400">
          <span className="font-semibold text-jibaya-700">{goldenCount}</span> entrée{goldenCount > 1 ? "s" : ""} dorée{goldenCount > 1 ? "s" : ""}
          &nbsp;sur&nbsp;
          <span className="font-semibold text-jibaya-700">{logs.length}</span>
        </p>
        <div className="flex gap-2">
          <button
            onClick={onRefresh}
            className="flex items-center gap-1.5 text-sm border border-gray-200 bg-white hover:bg-gray-50 px-4 py-2 rounded-xl transition-colors text-gray-500"
          >
            <RefreshCw size={13} className={loading ? "animate-spin" : ""} />
            Actualiser
          </button>
          <button
            onClick={handleExport}
            className="flex items-center gap-1.5 text-sm bg-gold-400 hover:bg-gold-500 text-white px-4 py-2 rounded-xl transition-colors font-medium shadow-sm"
          >
            <Star size={13} />
            Exporter dataset doré
          </button>
        </div>
      </div>

      {loading ? (
        <div className="text-center py-16 text-gray-300 text-sm animate-pulse">Chargement…</div>
      ) : logs.length === 0 ? (
        <div className="text-center py-16 text-gray-400 text-sm">Aucune interaction enregistrée</div>
      ) : (
        <div className="bg-white rounded-2xl border border-gray-100 divide-y divide-gray-50 overflow-hidden">
          {logs.map((log) => (
            <div key={log.id} className="px-6 py-4 hover:bg-gray-50/50 transition-colors">
              <div className="flex items-start gap-4">
                <div className="flex-1 min-w-0 space-y-1">
                  <div className="flex items-center gap-2 flex-wrap">
                    {log.is_golden && (
                      <span className="flex items-center gap-1 text-[11px] bg-gold-50 text-gold-500 border border-gold-200 rounded-full px-2 py-0.5 font-semibold">
                        <Star size={9} />
                        Doré
                      </span>
                    )}
                    <span className="flex items-center gap-1 text-[11px] text-gray-400">
                      <Clock size={10} />
                      {new Date(log.created_at).toLocaleString("fr-TN")}
                    </span>
                    <span className="text-[11px] text-gray-300">
                      {log.latency_retrieval_ms?.toFixed(0)}ms + {log.latency_generation_ms?.toFixed(0)}ms
                    </span>
                  </div>
                  <p className="text-[13px] font-semibold text-gray-800" dir="auto">{log.question}</p>
                  <p className="text-[13px] text-gray-500 line-clamp-2 leading-relaxed">{log.answer}</p>
                  {log.ground_truth && (
                    <div className="bg-green-50 border border-green-100 rounded-xl px-3 py-2 mt-1">
                      <p className="text-[12px] text-green-700 leading-relaxed">
                        <span className="font-semibold">Référence :</span> {log.ground_truth}
                      </p>
                    </div>
                  )}
                </div>
                {!log.is_golden && annotating !== log.id && (
                  <button
                    onClick={() => { setAnnotating(log.id); setGroundTruth(""); }}
                    className="text-[12px] text-jibaya-500 hover:text-jibaya-700 border border-jibaya-200 hover:bg-jibaya-50 px-3 py-1.5 rounded-lg flex-shrink-0 transition-colors font-medium"
                  >
                    Annoter
                  </button>
                )}
              </div>

              {annotating === log.id && (
                <div className="mt-3 pt-3 border-t border-gray-100 space-y-2">
                  <p className="text-[12px] font-semibold text-gray-500">Réponse de référence (validée par l'expert)</p>
                  <textarea
                    value={groundTruth}
                    onChange={(e) => setGroundTruth(e.target.value)}
                    rows={3}
                    placeholder="Saisir la réponse correcte…"
                    className="w-full text-sm border border-gray-200 rounded-xl px-4 py-3 focus:outline-none focus:ring-2 focus:ring-jibaya-500/20 focus:border-jibaya-400 resize-none transition-all"
                  />
                  <div className="flex gap-2">
                    <button
                      onClick={() => submit(log.id)}
                      disabled={!groundTruth.trim()}
                      className="text-sm bg-jibaya-600 hover:bg-jibaya-500 disabled:bg-gray-100 disabled:text-gray-400 text-white px-4 py-2 rounded-xl font-medium transition-colors"
                    >
                      Valider comme doré
                    </button>
                    <button
                      onClick={() => setAnnotating(null)}
                      className="text-sm border border-gray-200 hover:bg-gray-50 px-4 py-2 rounded-xl transition-colors text-gray-500"
                    >
                      Annuler
                    </button>
                  </div>
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
