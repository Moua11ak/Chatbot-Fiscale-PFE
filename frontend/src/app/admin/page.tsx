"use client";

import { useState, useEffect, useCallback, useRef } from "react";
import { useRouter } from "next/navigation";
import {
  Upload, FileText, RefreshCw, CheckCircle, AlertCircle, Clock,
  Database, BookOpen, Star, ArrowLeft, Trash2, LogOut, Users, ShieldAlert,
  BarChart3,
} from "lucide-react";
import clsx from "clsx";
import {
  getStats, getLogs, annotateLog, exportRAGAS, deleteDocument, getThemes, getMe, logout,
  requestAdminAccess,
} from "@/lib/api";
import type { LogEntry, StatsResponse, MeResponse } from "@/lib/api";
import { LogoDgiFull } from "@/components/Logos";

type Tab = "corpus" | "logs";

const ALLOWED_DOMAINS = ["finances.gov.tn", "impots.gov.tn", "douane.gov.tn", "giz.de"];

export default function AdminPage() {
  const router = useRouter();
  const [tab, setTab]                   = useState<Tab>("corpus");
  const [stats, setStats]               = useState<StatsResponse | null>(null);
  const [logs, setLogs]                 = useState<LogEntry[]>([]);
  const [me, setMe]                     = useState<MeResponse | null>(null);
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
  useEffect(() => {
    getMe().then(setMe).catch(() => router.replace("/admin/login"));
  }, [router]);

  async function handleLogout() {
    await logout();
    router.push("/admin/login");
  }

  if (me && me.role === "user") {
    return (
      <div className="min-h-screen flex flex-col bg-paper">
        <AdminHeader me={me} onLogout={handleLogout} />
        <main className="flex-1 flex items-center justify-center px-8 py-16">
          <AccessRequestPanel me={me} />
        </main>
      </div>
    );
  }

  return (
    <div className="min-h-screen flex flex-col bg-paper">
      <AdminHeader me={me} onLogout={handleLogout} />

      <main className="flex-1">
        <div className="max-w-[1100px] mx-auto w-full px-8 py-10 space-y-8">

          {/* Page header */}
          <div className="flex items-end justify-between flex-wrap gap-4">
            <div>
              <p className="eyebrow mb-1.5">Panneau d'administration</p>
              <h1 className="text-[28px] md:text-[32px] font-bold text-navy-900 tracking-[-0.01em]">
                Gestion du corpus
              </h1>
              <p className="text-grey-700 text-sm mt-1.5 max-w-[640px]">
                Ajoutez des documents, consultez les interactions et exportez le dataset d'évaluation.
              </p>
            </div>
            <button
              onClick={refreshStats}
              className="inline-flex items-center gap-2 text-sm text-grey-700 hover:text-navy-800 border border-navy-900/15 hover:border-navy-700 bg-white px-4 py-2 rounded-lg transition-colors"
            >
              <RefreshCw size={13} className={loadingStats ? "animate-spin" : ""} />
              Actualiser
            </button>
          </div>

          {/* Stat cards */}
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <StatCard icon={Database}  label="Chunks indexés"       value={stats?.total_chunks ?? "—"}                                 loading={loadingStats} accent />
            <StatCard icon={FileText}  label="Documents"            value={stats ? Object.keys(stats.by_source_file).length : "—"}     loading={loadingStats} />
            <StatCard icon={BookOpen}  label="Types de documents"   value={stats ? Object.keys(stats.by_doc_type).length : "—"}        loading={loadingStats} />
          </div>

          {/* Tabs */}
          <div className="border-b border-navy-900/10">
            <div className="flex gap-0">
              {(["corpus", "logs"] as Tab[]).map((t) => (
                <button
                  key={t}
                  onClick={() => setTab(t)}
                  className={clsx(
                    "px-5 py-3 text-sm font-semibold border-b-2 -mb-px transition-all",
                    tab === t
                      ? "border-navy-700 text-navy-800"
                      : "border-transparent text-grey-500 hover:text-grey-700 hover:border-navy-200"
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
      </main>
    </div>
  );
}

// ── Admin header ───────────────────────────────────────────────────────────

function AdminHeader({ me, onLogout }: { me: MeResponse | null; onLogout: () => Promise<void> }) {
  return (
    <header className="bg-paper border-b border-navy-900/10">
      <div className="max-w-[1200px] mx-auto px-8 h-[72px] flex items-center justify-between">
        <a href="/" className="flex items-center" aria-label="DGI">
          <LogoDgiFull height={48} />
        </a>
        <div className="flex items-center gap-3">
          <a
            href="/admin/analytics"
            className="inline-flex items-center gap-2 text-[13px] font-semibold text-grey-700 hover:text-navy-800 transition-colors"
          >
            <BarChart3 size={14} />
            Tableau de bord
          </a>
          {me?.role === "super_admin" && (
            <a
              href="/admin/users"
              className="inline-flex items-center gap-2 text-[13px] font-semibold text-grey-700 hover:text-navy-800 transition-colors"
            >
              <Users size={14} />
              Gestion des accès
            </a>
          )}
          {me && (
            <span className="text-[12px] text-grey-500 hidden md:block">
              {me.name}
            </span>
          )}
          <button
            onClick={onLogout}
            className="inline-flex items-center gap-2 text-[13px] font-semibold text-grey-700 hover:text-red-700 transition-colors"
          >
            <LogOut size={14} />
            Déconnexion
          </button>
          <a
            href="/"
            className="inline-flex items-center gap-2 text-[13px] font-semibold text-grey-700 hover:text-navy-800 transition-colors"
          >
            <ArrowLeft size={14} />
            Accueil
          </a>
        </div>
      </div>
    </header>
  );
}

// ── Access request panel (role=user visiting /admin) ────────────────────────

function AccessRequestPanel({ me }: { me: MeResponse }) {
  const [requestedAt, setRequestedAt] = useState(me.admin_requested_at);
  const [loading, setLoading]         = useState(false);
  const [error, setError]             = useState("");

  const domain = me.email.split("@")[1]?.toLowerCase() ?? "";
  const eligible = ALLOWED_DOMAINS.includes(domain);

  async function handleRequest() {
    setLoading(true);
    setError("");
    try {
      await requestAdminAccess();
      setRequestedAt(new Date().toISOString());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Erreur lors de la demande");
    }
    setLoading(false);
  }

  return (
    <div className="w-full max-w-[460px] bg-white rounded-2xl border border-navy-900/10 shadow-2 p-8 text-center space-y-4">
      <div className="w-14 h-14 rounded-full bg-navy-050 flex items-center justify-center mx-auto">
        <ShieldAlert size={26} className="text-navy-700" />
      </div>
      <h1 className="text-[20px] font-bold text-navy-900">Accès administrateur requis</h1>
      <p className="text-[14px] text-grey-600 leading-relaxed">
        Votre compte (<strong>{me.email}</strong>) dispose de l&apos;accès à l&apos;assistant fiscal,
        mais pas au panneau d&apos;administration.
      </p>

      {requestedAt ? (
        <div className="flex items-center gap-2.5 text-sm text-emerald-700 bg-emerald-50 border border-emerald-100 rounded-lg px-4 py-3 text-left">
          <CheckCircle size={16} className="flex-shrink-0" />
          Demande envoyée le {new Date(requestedAt).toLocaleDateString("fr-TN")} — vous serez notifié par email dès validation.
        </div>
      ) : eligible ? (
        <>
          <button
            onClick={handleRequest}
            disabled={loading}
            className="w-full inline-flex items-center justify-center gap-2 text-[14px] font-semibold text-white bg-navy-700 hover:bg-navy-600 disabled:opacity-50 px-5 py-3 rounded-lg transition-colors shadow-1"
          >
            {loading ? "Envoi…" : "Demander l'accès administrateur"}
          </button>
          {error && (
            <div className="flex items-center gap-2 text-sm text-red-700 bg-red-50 border border-red-100 rounded-lg px-4 py-3 text-left">
              <AlertCircle size={14} className="flex-shrink-0" />
              {error}
            </div>
          )}
        </>
      ) : (
        <p className="text-[13px] text-grey-500 bg-grey-050 border border-navy-900/10 rounded-lg px-4 py-3">
          L&apos;accès administrateur est réservé aux domaines institutionnels. Contactez votre responsable si vous pensez devoir y avoir accès.
        </p>
      )}
    </div>
  );
}

// ── Stat card ──────────────────────────────────────────────────────────────

function StatCard({
  icon: Icon, label, value, loading, accent,
}: {
  icon: React.ElementType; label: string; value: number | string; loading: boolean; accent?: boolean;
}) {
  return (
    <div className={clsx(
      "bg-white rounded-xl border p-5 flex items-center gap-4 transition-shadow shadow-1 hover:shadow-2",
      accent ? "border-gold-300/60" : "border-navy-900/10"
    )}>
      <div className={clsx(
        "w-11 h-11 rounded-lg flex items-center justify-center flex-shrink-0",
        accent ? "bg-gold-100" : "bg-navy-050"
      )}>
        <Icon size={20} className={accent ? "text-gold-700" : "text-navy-700"} strokeWidth={1.6} />
      </div>
      <div>
        <p className="text-xs text-grey-500 font-medium mb-0.5">{label}</p>
        <p className="text-[26px] font-bold text-navy-900">
          {loading ? <span className="text-grey-200 animate-pulse">—</span> : value}
        </p>
      </div>
    </div>
  );
}

// ── Corpus tab ─────────────────────────────────────────────────────────────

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
  const [confirmDelete, setConfirmDelete] = useState<string | null>(null);
  const [deleting, setDeleting]           = useState(false);

  // ── Theme modal state ──────────────────────────────────────────────────────
  const [modalOpen, setModalOpen]             = useState(false);
  const [pendingFile, setPendingFile]         = useState<File | null>(null);
  const [availableThemes, setAvailableThemes] = useState<string[]>([]);
  const [selectedTheme, setSelectedTheme]     = useState("");
  const [newThemeName, setNewThemeName]       = useState("");
  const [themeMode, setThemeMode]             = useState<"existing" | "new">("existing");
  const [loadingThemes, setLoadingThemes]     = useState(false);
  const [themeLoadError, setThemeLoadError]   = useState("");
  const confirmedThemeRef = useRef("");
  const fileInputRef      = useRef<HTMLInputElement>(null);

  const baselineRef = useRef(0);
  const pollRef     = useRef<ReturnType<typeof setInterval> | null>(null);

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

  // ── Open theme modal (click or drag) ──────────────────────────────────────
  async function openThemeModal(file?: File) {
    setPendingFile(file ?? null);
    setSelectedTheme("");
    setNewThemeName("");
    setThemeLoadError("");
    setLoadingThemes(true);
    setModalOpen(true);
    try {
      const themes = await getThemes();
      console.log("[themes]", themes);
      setAvailableThemes(themes);
      setThemeMode(themes.length > 0 ? "existing" : "new");
    } catch (err) {
      console.error("[themes error]", err);
      setThemeLoadError(err instanceof Error ? err.message : "Erreur inconnue");
      setAvailableThemes([]);
      setThemeMode("new");
    }
    setLoadingThemes(false);
  }

  // ── Confirm theme → trigger file picker or upload pending file ─────────────
  function handleConfirmTheme() {
    const theme = themeMode === "new" ? newThemeName.trim() : selectedTheme;
    confirmedThemeRef.current = theme;
    setModalOpen(false);
    if (pendingFile) {
      uploadFile(pendingFile, theme);
      setPendingFile(null);
    } else {
      fileInputRef.current?.click();
    }
  }

  function handleFileInputChange(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (file) uploadFile(file, confirmedThemeRef.current);
    if (e.target) e.target.value = "";
  }

  // ── Upload ────────────────────────────────────────────────────────────────
  async function uploadFile(file: File, theme: string) {
    if (!file.name.toLowerCase().endsWith(".pdf")) {
      setUploadStatus("error"); setUploadMessage("Seuls les fichiers PDF sont acceptés."); return;
    }
    setUploading(true); setUploadStatus("idle");
    baselineRef.current = stats?.total_chunks ?? 0;

    const fd = new FormData();
    fd.append("file", file);
    fd.append("langue", lang);
    if (theme) fd.append("theme", theme);

    try {
      const res = await fetch("/api/ingest", { method: "POST", body: fd });
      if (!res.ok) { const e = await res.json().catch(() => ({})); throw new Error(e.detail || `Erreur ${res.status}`); }
      const data = await res.json();
      setUploadStatus("success");
      const themeLabel = theme ? ` [${theme}]` : "";
      if (data.n_chunks != null) {
        setUploadMessage(`${file.name}${themeLabel} ingéré — ${data.n_chunks} chunks créés.`);
        onRefreshStats();
      } else {
        setUploadMessage(`${file.name}${themeLabel} sauvegardé — indexation en cours…`);
        setProcessing(true);
        startPolling(baselineRef.current);
      }
    } catch (err: unknown) {
      setUploadStatus("error");
      setUploadMessage(`Échec : ${err instanceof Error ? err.message : "Erreur inconnue"}`);
    }
    setUploading(false);
  }

  // ── Delete ────────────────────────────────────────────────────────────────
  async function handleDelete(sourceFile: string) {
    setDeleting(true);
    try {
      const result = await deleteDocument(sourceFile);
      setConfirmDelete(null);
      setUploadStatus("success");
      setUploadMessage(`${sourceFile} supprimé — ${result.n_chunks_removed} chunks retirés, index BM25 reconstruit.`);
      onRefreshStats();
    } catch (err: unknown) {
      setConfirmDelete(null);
      setUploadStatus("error");
      setUploadMessage(`Échec suppression : ${err instanceof Error ? err.message : "Erreur inconnue"}`);
    }
    setDeleting(false);
  }

  return (
    <div className="space-y-6">
      {/* Upload card */}
      <div className="bg-white rounded-xl border border-navy-900/10 p-6 space-y-4 shadow-1">
        <div>
          <p className="text-sm font-semibold text-navy-800 mb-0.5">Ajouter un document</p>
          <p className="text-xs text-grey-500">Fiches DGI, Notes Communes, Circulaires, Code fiscal</p>
        </div>

        {/* Lang pills */}
        <div className="flex gap-2">
          {(["fr", "ar", "others"] as const).map((l) => (
            <button
              key={l}
              onClick={() => setLang(l)}
              className={clsx(
                "px-4 py-1.5 rounded-full text-[13px] font-semibold border transition-all",
                lang === l
                  ? "bg-navy-700 text-white border-navy-700 shadow-1"
                  : "bg-white text-grey-700 border-navy-900/15 hover:border-navy-700"
              )}
            >
              {l === "fr" ? "Français" : l === "ar" ? "Arabe · عربي" : "Autre"}
            </button>
          ))}
        </div>

        {/* Hidden file input — triggered programmatically after theme selection */}
        <input ref={fileInputRef} type="file" accept=".pdf" className="hidden" onChange={handleFileInputChange} />

        {/* Drop zone — click/drag opens theme modal first */}
        <div
          role="button"
          tabIndex={0}
          className={clsx(
            "flex flex-col items-center justify-center w-full h-36 border-2 border-dashed rounded-xl cursor-pointer transition-all select-none",
            dragOver
              ? "border-navy-400 bg-navy-050"
              : "border-navy-900/15 bg-grey-050 hover:border-navy-700 hover:bg-navy-050/60"
          )}
          onClick={() => !uploading && openThemeModal()}
          onKeyDown={(e) => e.key === "Enter" && !uploading && openThemeModal()}
          onDragOver={(e) => { e.preventDefault(); setDragOver(true); }}
          onDragLeave={() => setDragOver(false)}
          onDrop={(e) => {
            e.preventDefault(); setDragOver(false);
            const file = e.dataTransfer.files?.[0];
            if (file && !uploading) openThemeModal(file);
          }}
        >
          {uploading ? (
            <div className="flex flex-col items-center gap-2">
              <RefreshCw size={22} className="text-navy-700 animate-spin" />
              <p className="text-sm text-navy-800 font-semibold">Ingestion en cours…</p>
            </div>
          ) : (
            <div className="flex flex-col items-center gap-2 pointer-events-none">
              <Upload size={22} className="text-grey-400" strokeWidth={1.6} />
              <p className="text-sm text-grey-700">
                Glissez un PDF ou <span className="text-navy-700 font-semibold underline underline-offset-2">parcourez</span>
              </p>
            </div>
          )}
        </div>

        {processing && (
          <div className="space-y-2">
            <div className="flex items-center gap-2 text-[13px] text-navy-800 font-semibold">
              <RefreshCw size={13} className="animate-spin flex-shrink-0" />
              <span>Indexation en cours — parse · embed · pgvector…</span>
            </div>
            <div className="h-1.5 bg-navy-100 rounded-full overflow-hidden">
              <div className="h-full w-full bg-navy-500 rounded-full animate-pulse" />
            </div>
          </div>
        )}

        {uploadStatus !== "idle" && (
          <div className={clsx(
            "flex items-center gap-2.5 text-sm rounded-lg px-4 py-3 border",
            uploadStatus === "success"
              ? "bg-emerald-50 text-emerald-700 border-emerald-100"
              : "bg-red-50 text-red-700 border-red-100"
          )}>
            {uploadStatus === "success" ? <CheckCircle size={15} /> : <AlertCircle size={15} />}
            {uploadMessage}
          </div>
        )}
      </div>

      {/* Document list */}
      <div className="bg-white rounded-xl border border-navy-900/10 overflow-hidden shadow-1">
        <div className="px-6 py-4 border-b border-navy-900/[0.06] flex items-center justify-between">
          <p className="text-sm font-semibold text-navy-800">Documents indexés</p>
          <span className="text-xs text-grey-500">
            {stats ? Object.keys(stats.by_source_file).length : "—"} documents
          </span>
        </div>

        {loading ? (
          <div className="px-6 py-10 text-center text-grey-400 text-sm animate-pulse">Chargement…</div>
        ) : !stats || Object.keys(stats.by_source_file).length === 0 ? (
          <div className="px-6 py-10 text-center text-grey-500 text-sm">Aucun document indexé</div>
        ) : (
          <div className="divide-y divide-navy-900/[0.06]">
            {Object.entries(stats.by_source_file).sort((a, b) => b[1] - a[1]).map(([file, count]) => {
              const isAr = /[؀-ۿ]/.test(file);
              return (
                <div key={file} className="flex items-center justify-between px-6 py-3.5 hover:bg-grey-050 transition-colors group">
                  <div className="flex items-center gap-3 min-w-0">
                    <FileText size={14} className="text-grey-400 flex-shrink-0" strokeWidth={1.6} />
                    <span className="text-[13px] font-medium text-grey-800 truncate" dir={isAr ? "rtl" : "ltr"}>
                      {file.replace(".pdf", "")}
                    </span>
                  </div>
                  <div className="flex items-center gap-3 flex-shrink-0 ml-4">
                    <span className="text-xs text-grey-500">{count} chunks</span>
                    <span className="flex items-center gap-1 text-[11px] bg-emerald-50 text-emerald-700 border border-emerald-100 rounded-full px-2 py-0.5 font-semibold">
                      <CheckCircle size={9} />
                      Indexé
                    </span>
                    <button
                      onClick={() => setConfirmDelete(file)}
                      title="Supprimer ce document"
                      className="opacity-0 group-hover:opacity-100 transition-opacity w-7 h-7 rounded-md flex items-center justify-center text-grey-400 hover:text-red-600 hover:bg-red-50"
                    >
                      <Trash2 size={13} strokeWidth={1.8} />
                    </button>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* ── Theme selection modal ─────────────────────────────────────────── */}
      {modalOpen && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center px-4"
          style={{ background: "rgba(18,37,72,0.55)", backdropFilter: "blur(6px)" }}
          onClick={() => { setModalOpen(false); setPendingFile(null); }}
        >
          <div
            className="w-full max-w-[500px] bg-white rounded-2xl shadow-4 p-7 space-y-5"
            onClick={(e) => e.stopPropagation()}
          >
            {/* Header */}
            <div>
              <p className="text-[16px] font-bold text-navy-900">Choisir un thème</p>
              <p className="text-[12px] text-grey-500 mt-0.5">
                Le thème organise vos documents par domaine fiscal (enregistrement, TVA, IS…)
              </p>
            </div>

            {loadingThemes ? (
              <div className="py-8 text-center text-grey-400 text-sm animate-pulse">Chargement des thèmes…</div>
            ) : themeLoadError ? (
              <div className="text-[12px] text-red-600 bg-red-50 border border-red-100 rounded-lg px-3 py-2">
                Erreur chargement thèmes : {themeLoadError}
              </div>
            ) : (
              <>
                {/* Existing themes */}
                {availableThemes.length > 0 && (
                  <div className="space-y-2">
                    <p className="text-[11px] font-semibold text-grey-500 uppercase tracking-wide">Thèmes existants</p>
                    <div className="flex flex-wrap gap-2">
                      {availableThemes.map((t) => (
                        <button
                          key={t}
                          onClick={() => { setSelectedTheme(t); setThemeMode("existing"); }}
                          className={clsx(
                            "px-3.5 py-1.5 rounded-full text-[13px] font-semibold border transition-all",
                            selectedTheme === t && themeMode === "existing"
                              ? "bg-navy-700 text-white border-navy-700 shadow-1"
                              : "bg-white text-grey-700 border-navy-900/15 hover:border-navy-700"
                          )}
                        >
                          {t}
                        </button>
                      ))}
                      {/* General corpus option */}
                      <button
                        onClick={() => { setSelectedTheme(""); setThemeMode("existing"); }}
                        className={clsx(
                          "px-3.5 py-1.5 rounded-full text-[13px] font-semibold border transition-all",
                          themeMode === "existing" && selectedTheme === ""
                            ? "bg-grey-600 text-white border-grey-600"
                            : "bg-white text-grey-500 border-navy-900/15 hover:border-grey-400"
                        )}
                      >
                        Corpus général
                      </button>
                    </div>
                  </div>
                )}

                {/* Divider */}
                {availableThemes.length > 0 && (
                  <div className="relative">
                    <div className="absolute inset-0 flex items-center">
                      <div className="w-full border-t border-navy-900/10" />
                    </div>
                    <div className="relative flex justify-center">
                      <span className="bg-white px-3 text-[11px] text-grey-400 font-medium">ou créer un nouveau</span>
                    </div>
                  </div>
                )}

                {/* New theme input */}
                <div className="space-y-1.5">
                  <p className="text-[11px] font-semibold text-grey-500 uppercase tracking-wide">Nouveau thème</p>
                  <input
                    type="text"
                    value={newThemeName}
                    onChange={(e) => { setNewThemeName(e.target.value); setThemeMode("new"); }}
                    onFocus={() => setThemeMode("new")}
                    placeholder="ex : impot_societes, tva, irpp…"
                    className={clsx(
                      "w-full text-[13px] border rounded-lg px-4 py-2.5 focus:outline-none transition-all text-navy-900 placeholder:text-grey-400",
                      themeMode === "new" ? "border-navy-700 ring-1 ring-navy-200" : "border-navy-900/15 focus:border-navy-700"
                    )}
                  />
                  {themeMode === "new" && !newThemeName.trim() && (
                    <p className="text-[11px] text-grey-400">Laisser vide pour ajouter au corpus général sans thème</p>
                  )}
                </div>
              </>
            )}

            {/* Actions */}
            <div className="flex gap-2 justify-end pt-1 border-t border-navy-900/[0.06]">
              <button
                onClick={() => { setModalOpen(false); setPendingFile(null); }}
                className="text-[13px] font-semibold text-grey-700 hover:text-navy-800 px-4 py-2.5 rounded-lg hover:bg-grey-100 transition-colors"
              >
                Annuler
              </button>
              <button
                onClick={handleConfirmTheme}
                disabled={loadingThemes}
                className="inline-flex items-center gap-2 text-[13px] font-semibold text-white bg-navy-700 hover:bg-navy-600 disabled:opacity-40 px-5 py-2.5 rounded-lg transition-colors shadow-1"
              >
                <Upload size={13} />
                {pendingFile ? "Confirmer" : "Confirmer et choisir le PDF"}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* ── Delete confirm modal ──────────────────────────────────────────── */}
      {confirmDelete && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center px-4"
          style={{ background: "rgba(18,37,72,0.55)", backdropFilter: "blur(6px)" }}
          onClick={() => !deleting && setConfirmDelete(null)}
        >
          <div
            className="w-full max-w-[420px] bg-white rounded-2xl shadow-4 p-7 space-y-4"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center gap-3">
              <div className="w-10 h-10 rounded-full bg-red-50 flex items-center justify-center flex-shrink-0">
                <Trash2 size={18} className="text-red-600" />
              </div>
              <div>
                <p className="text-[15px] font-bold text-navy-900">Supprimer le document</p>
                <p className="text-[12px] text-grey-500 mt-0.5">Cette action est irréversible.</p>
              </div>
            </div>
            <p className="text-[13px] text-grey-700 leading-relaxed">
              Tous les chunks de <span className="font-semibold text-navy-900">« {confirmDelete.replace(".pdf", "")} »</span> seront supprimés de la base vectorielle et l&apos;index BM25 sera reconstruit.
            </p>
            <div className="flex gap-2 justify-end pt-1">
              <button
                onClick={() => setConfirmDelete(null)}
                disabled={deleting}
                className="text-[13px] font-semibold text-grey-700 hover:text-navy-800 px-4 py-2.5 rounded-lg hover:bg-grey-100 transition-colors disabled:opacity-50"
              >
                Annuler
              </button>
              <button
                onClick={() => handleDelete(confirmDelete)}
                disabled={deleting}
                className="inline-flex items-center gap-2 text-[13px] font-semibold text-white bg-red-600 hover:bg-red-700 px-4 py-2.5 rounded-lg transition-colors disabled:opacity-50"
              >
                {deleting ? <RefreshCw size={13} className="animate-spin" /> : <Trash2 size={13} />}
                {deleting ? "Suppression…" : "Supprimer définitivement"}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

// ── Logs tab ───────────────────────────────────────────────────────────────

function LogsTab({ logs, loading, onRefresh }: { logs: LogEntry[]; loading: boolean; onRefresh: () => void }) {
  const [annotating, setAnnotating]   = useState<number | null>(null);
  const [groundTruth, setGroundTruth] = useState("");
  const [expandedId, setExpandedId]   = useState<number | null>(null);

  async function submit(logId: number) {
    if (!groundTruth.trim()) return;
    try {
      await annotateLog(logId, groundTruth.trim(), true);
      setAnnotating(null); setGroundTruth(""); onRefresh();
    } catch { alert("Annotation échouée"); }
  }

  async function submitWithVerdict(logId: number, tag: "VALID" | "PARTIAL" | "INVALID") {
    const note = groundTruth.trim();
    const text = note ? `[${tag}] ${note}` : `[${tag}]`;
    try {
      await annotateLog(logId, text, tag === "VALID");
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
      <div className="flex items-center justify-between flex-wrap gap-3">
        <p className="text-sm text-grey-700">
          <span className="font-semibold text-navy-800">{goldenCount}</span> entrée{goldenCount > 1 ? "s" : ""} dorée{goldenCount > 1 ? "s" : ""}
          &nbsp;sur&nbsp;
          <span className="font-semibold text-navy-800">{logs.length}</span>
        </p>
        <div className="flex gap-2">
          <button
            onClick={onRefresh}
            className="inline-flex items-center gap-1.5 text-sm border border-navy-900/15 bg-white hover:bg-grey-050 px-4 py-2 rounded-lg transition-colors text-grey-700"
          >
            <RefreshCw size={13} className={loading ? "animate-spin" : ""} />
            Actualiser
          </button>
          <button
            onClick={handleExport}
            className="inline-flex items-center gap-1.5 text-sm bg-gold-600 hover:bg-gold-700 text-white px-4 py-2 rounded-lg transition-colors font-semibold shadow-1"
          >
            <Star size={13} />
            Exporter dataset doré
          </button>
        </div>
      </div>

      {loading ? (
        <div className="text-center py-16 text-grey-400 text-sm animate-pulse">Chargement…</div>
      ) : logs.length === 0 ? (
        <div className="text-center py-16 text-grey-500 text-sm">Aucune interaction enregistrée</div>
      ) : (
        <div className="bg-white rounded-xl border border-navy-900/10 divide-y divide-navy-900/[0.06] overflow-hidden shadow-1">
          {logs.map((log) => (
            <div key={log.id} className="px-6 py-4 hover:bg-grey-050 transition-colors">
              <div className="flex items-start gap-4">
                <div
                  className="flex-1 min-w-0 space-y-1 cursor-pointer select-none"
                  onClick={() => {
                    if (expandedId === log.id) {
                      setExpandedId(null);
                      setAnnotating(null);
                    } else {
                      setExpandedId(log.id);
                      if (!log.is_golden) { setAnnotating(log.id); setGroundTruth(""); }
                    }
                  }}
                  title={expandedId === log.id ? "Cliquer pour réduire" : "Cliquer pour lire la réponse complète"}
                >
                  <div className="flex items-center gap-2 flex-wrap">
                    {log.is_golden && (
                      <span className="flex items-center gap-1 text-[11px] bg-gold-100 text-gold-900 border border-gold-300 rounded-full px-2 py-0.5 font-bold">
                        <Star size={9} />
                        Doré
                      </span>
                    )}
                    <span className="flex items-center gap-1 text-[11px] text-grey-500">
                      <Clock size={10} />
                      {new Date(log.created_at).toLocaleString("fr-TN")}
                    </span>
                    <span className="text-[11px] text-grey-400 font-mono">
                      {log.latency_retrieval_ms?.toFixed(0)}ms + {log.latency_generation_ms?.toFixed(0)}ms
                    </span>
                  </div>
                  <p className="text-[13px] font-semibold text-navy-900" dir="auto">{log.question}</p>
                  <p className={clsx("text-[13px] text-grey-700 leading-relaxed", expandedId !== log.id && "line-clamp-2")}>
                    {log.answer}
                  </p>
                  {expandedId !== log.id && (
                    <p className="text-[11px] text-navy-600 font-semibold mt-0.5">Lire la suite →</p>
                  )}
                  {log.ground_truth && (
                    <div className="bg-emerald-50 border border-emerald-100 rounded-lg px-3 py-2 mt-1">
                      <p className="text-[12px] text-emerald-800 leading-relaxed">
                        <span className="font-semibold">Référence :</span> {log.ground_truth}
                      </p>
                    </div>
                  )}
                </div>
              </div>

              {annotating === log.id && (
                <div className="mt-3 pt-3 border-t border-navy-900/[0.06] space-y-2">
                  <p className="text-[12px] font-semibold text-grey-700">Réponse de référence (validée par l'expert)</p>
                  <textarea
                    value={groundTruth}
                    onChange={(e) => setGroundTruth(e.target.value)}
                    rows={3}
                    placeholder="Saisir la réponse correcte…"
                    className="w-full text-sm border border-navy-900/15 rounded-lg px-4 py-3 focus:outline-none focus:border-navy-700 resize-none transition-all"
                  />
                  <div className="flex gap-2 flex-wrap">
                    <button
                      onClick={() => submit(log.id)}
                      disabled={!groundTruth.trim()}
                      className="text-sm bg-navy-700 hover:bg-navy-600 disabled:bg-grey-200 disabled:text-grey-500 text-white px-4 py-2 rounded-lg font-semibold transition-colors"
                    >
                      Valider comme doré
                    </button>
                    <button
                      onClick={() => submitWithVerdict(log.id, "VALID")}
                      className="text-sm bg-emerald-600 hover:bg-emerald-700 text-white px-4 py-2 rounded-lg font-semibold transition-colors"
                    >
                      Valide
                    </button>
                    <button
                      onClick={() => submitWithVerdict(log.id, "PARTIAL")}
                      className="text-sm bg-amber-500 hover:bg-amber-600 text-white px-4 py-2 rounded-lg font-semibold transition-colors"
                    >
                      Partiel
                    </button>
                    <button
                      onClick={() => submitWithVerdict(log.id, "INVALID")}
                      className="text-sm bg-red-600 hover:bg-red-700 text-white px-4 py-2 rounded-lg font-semibold transition-colors"
                    >
                      Invalide
                    </button>
                    <button
                      onClick={() => setAnnotating(null)}
                      className="text-sm border border-navy-900/15 hover:bg-grey-050 px-4 py-2 rounded-lg transition-colors text-grey-700"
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
