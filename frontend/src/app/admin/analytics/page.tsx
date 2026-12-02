"use client";

import { useState, useEffect, useCallback, useRef } from "react";
import { useRouter } from "next/navigation";
import {
  BarChart3, MessageSquare, Star, Coins, Users, Gauge, AlertTriangle,
  FileText, RefreshCw, ArrowLeft, LogOut, TrendingUp, Languages, Server,
} from "lucide-react";
import clsx from "clsx";
import { getAnalytics, getMe, logout } from "@/lib/api";
import type { AnalyticsResponse, MeResponse, LabelCount, ModelUsage, TimePoint } from "@/lib/api";
import { LogoDgiFull } from "@/components/Logos";

// ── Formatting helpers ───────────────────────────────────────────────────────

const nf = new Intl.NumberFormat("fr-FR");
const fmt = (n: number) => nf.format(Math.round(n));

function fmtMs(ms: number): string {
  if (!ms) return "—";
  if (ms >= 1000) return `${(ms / 1000).toFixed(1)} s`;
  return `${Math.round(ms)} ms`;
}

function fmtDate(iso: string | null): string {
  if (!iso) return "—";
  try {
    return new Date(iso).toLocaleDateString("fr-FR", { day: "2-digit", month: "short", year: "numeric" });
  } catch { return "—"; }
}

// ─────────────────────────────────────────────────────────────────────────────

const WINDOWS = [7, 30, 90] as const;
type RangeDays = (typeof WINDOWS)[number];

export default function AnalyticsPage() {
  const router = useRouter();
  const [me, setMe]           = useState<MeResponse | null>(null);
  const [data, setData]       = useState<AnalyticsResponse | null>(null);
  const [days, setDays]       = useState<RangeDays>(30);
  const [loading, setLoading] = useState(true);
  const [error, setError]     = useState("");

  const refresh = useCallback(async (d: RangeDays) => {
    setLoading(true);
    setError("");
    try {
      setData(await getAnalytics(d));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Erreur de chargement");
    }
    setLoading(false);
  }, []);

  useEffect(() => {
    getMe()
      .then((u) => {
        if (u.role === "user") { router.replace("/admin"); return; }
        setMe(u);
      })
      .catch(() => router.replace("/admin/login"));
  }, [router]);

  useEffect(() => { if (me) refresh(days); }, [me, days, refresh]);

  async function handleLogout() {
    await logout();
    router.push("/admin/login");
  }

  return (
    <div className="min-h-screen flex flex-col bg-paper">
      {/* Header */}
      <header className="bg-paper border-b border-navy-900/10">
        <div className="max-w-[1200px] mx-auto px-8 h-[72px] flex items-center justify-between">
          <a href="/" className="flex items-center" aria-label="DGI">
            <LogoDgiFull height={48} />
          </a>
          <div className="flex items-center gap-4">
            <a href="/admin" className="inline-flex items-center gap-2 text-[13px] font-semibold text-grey-700 hover:text-navy-800 transition-colors">
              <ArrowLeft size={14} />
              Gestion du corpus
            </a>
            {me?.role === "super_admin" && (
              <a href="/admin/users" className="inline-flex items-center gap-2 text-[13px] font-semibold text-grey-700 hover:text-navy-800 transition-colors">
                <Users size={14} />
                Gestion des accès
              </a>
            )}
            {me && <span className="text-[12px] text-grey-500 hidden md:block">{me.name}</span>}
            <button onClick={handleLogout} className="inline-flex items-center gap-2 text-[13px] font-semibold text-grey-700 hover:text-red-700 transition-colors">
              <LogOut size={14} />
              Déconnexion
            </button>
          </div>
        </div>
      </header>

      <main className="flex-1">
        <div className="max-w-[1200px] mx-auto w-full px-8 py-10 space-y-8">

          {/* Page header */}
          <div className="flex items-end justify-between flex-wrap gap-4">
            <div>
              <p className="eyebrow mb-1.5">Panneau d&apos;administration</p>
              <h1 className="text-[28px] md:text-[32px] font-bold text-navy-900 tracking-[-0.01em]">
                Tableau de bord analytique
              </h1>
              <p className="text-grey-700 text-sm mt-1.5 max-w-[680px]">
                Usage de l&apos;assistant fiscal : volume de questions, modèles sollicités,
                documents les plus cités et qualité des réponses (dataset doré).
              </p>
            </div>
            <button
              onClick={() => refresh(days)}
              className="inline-flex items-center gap-2 text-sm text-grey-700 hover:text-navy-800 border border-navy-900/15 hover:border-navy-700 bg-white px-4 py-2 rounded-lg transition-colors"
            >
              <RefreshCw size={13} className={loading ? "animate-spin" : ""} />
              Actualiser
            </button>
          </div>

          {error && (
            <div className="flex items-center gap-2.5 text-sm rounded-lg px-4 py-3 border bg-red-50 text-red-700 border-red-100">
              <AlertTriangle size={15} /> {error}
            </div>
          )}

          {/* KPI cards */}
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
            <Kpi icon={MessageSquare} label="Questions posées" value={data ? fmt(data.total_questions) : "—"}
                 sub={data ? `du ${fmtDate(data.first_question_at)} à aujourd'hui` : ""} loading={loading} accent />
            <Kpi icon={Star} label="Réponses dorées" value={data ? fmt(data.total_golden) : "—"}
                 sub={data ? `${data.annotation_rate}% des questions annotées` : ""} loading={loading} tone="success" />
            <Kpi icon={Coins} label="Tokens (estimés)" value={data ? fmt(data.tokens_est_total) : "—"}
                 sub={data ? `≈ ${fmt(data.tokens_est_prompt)} entrée · ${fmt(data.tokens_est_completion)} sortie` : ""}
                 loading={loading} hint="Estimation à partir de la longueur des textes (~4 caractères par token) — les tokens réels ne sont pas journalisés." />
            <Kpi icon={Users} label="Utilisateurs actifs" value={data ? fmt(data.active_users) : "—"}
                 sub={data ? `${fmt(data.total_users)} comptes · ${fmt(data.pending_users)} en attente` : ""} loading={loading} />
            <Kpi icon={Gauge} label="Latence génération" value={data ? fmtMs(data.avg_latency_generation_ms) : "—"}
                 sub={data ? `récupération ${fmtMs(data.avg_latency_retrieval_ms)}` : ""} loading={loading} />
            <Kpi icon={AlertTriangle} label="Réponses citant un texte abrogé" value={data ? fmt(data.abroge_exposed) : "—"}
                 sub={data && data.total_questions ? `${((100 * data.abroge_exposed) / data.total_questions).toFixed(1)}% des réponses` : ""}
                 loading={loading} tone={data && data.abroge_exposed > 0 ? "warning" : undefined} />
          </div>

          {/* Volume over time */}
          <Card>
            <div className="flex items-center justify-between flex-wrap gap-3 mb-5">
              <div className="flex items-center gap-2.5">
                <TrendingUp size={16} className="text-navy-700" />
                <h2 className="text-[15px] font-semibold text-navy-800">Volume de questions</h2>
              </div>
              <div className="flex gap-1.5">
                {WINDOWS.map((w) => (
                  <button
                    key={w}
                    onClick={() => setDays(w)}
                    className={clsx(
                      "px-3 py-1.5 rounded-full text-[12px] font-semibold border transition-all",
                      days === w ? "bg-navy-700 text-white border-navy-700 shadow-1"
                                 : "bg-white text-grey-700 border-navy-900/15 hover:border-navy-700"
                    )}
                  >
                    {w} jours
                  </button>
                ))}
              </div>
            </div>
            <AreaChart data={data?.by_day ?? []} loading={loading} />
          </Card>

          {/* Models + Languages */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <Card>
              <CardHead icon={BarChart3} title="Modèles les plus sollicités" />
              <ModelBars items={data?.by_model ?? []} loading={loading} />
            </Card>
            <Card>
              <CardHead icon={Languages} title="Répartition par langue" />
              <LabelBars items={data?.by_language ?? []} loading={loading} emptyLabelMap={{ "?": "Non précisé" }} />
            </Card>
          </div>

          {/* Documents + Providers */}
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            <div className="lg:col-span-2">
              <Card>
                <CardHead icon={FileText} title="Documents les plus cités" />
                <LabelBars items={data?.top_documents ?? []} loading={loading} rtlAware stripExt />
              </Card>
            </div>
            <Card>
              <CardHead icon={Server} title="Fournisseurs" />
              <LabelBars items={data?.by_provider ?? []} loading={loading} />
            </Card>
          </div>

          <p className="text-[11px] text-grey-400 text-center pt-2">
            Données en lecture seule depuis <span className="font-mono">qa_logs</span> ·
            dernière interaction : {data ? fmtDate(data.last_question_at) : "—"}
          </p>
        </div>
      </main>
    </div>
  );
}

// ── Card primitives ──────────────────────────────────────────────────────────

function Card({ children }: { children: React.ReactNode }) {
  return <div className="bg-white rounded-xl border border-navy-900/10 p-6 shadow-1">{children}</div>;
}

function CardHead({ icon: Icon, title }: { icon: React.ElementType; title: string }) {
  return (
    <div className="flex items-center gap-2.5 mb-5">
      <Icon size={16} className="text-navy-700" />
      <h2 className="text-[15px] font-semibold text-navy-800">{title}</h2>
    </div>
  );
}

// ── KPI card ─────────────────────────────────────────────────────────────────

type Tone = "success" | "warning" | undefined;

function Kpi({
  icon: Icon, label, value, sub, loading, accent, tone, hint,
}: {
  icon: React.ElementType; label: string; value: number | string; sub?: string;
  loading: boolean; accent?: boolean; tone?: Tone; hint?: string;
}) {
  const iconWrap = accent ? "bg-gold-100 text-gold-700"
    : tone === "success" ? "bg-emerald-50 text-emerald-700"
    : tone === "warning" ? "bg-amber-50 text-amber-700"
    : "bg-navy-050 text-navy-700";
  return (
    <div className={clsx(
      "bg-white rounded-xl border p-5 shadow-1 hover:shadow-2 transition-shadow",
      accent ? "border-gold-300/60" : "border-navy-900/10"
    )}>
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="text-xs text-grey-500 font-medium mb-1 flex items-center gap-1" title={hint}>
            {label}
            {hint && <span className="text-grey-300 cursor-help border border-grey-200 rounded-full w-3.5 h-3.5 inline-flex items-center justify-center text-[9px] leading-none">?</span>}
          </p>
          <p className="text-[26px] font-bold text-navy-900 leading-tight">
            {loading ? <span className="text-grey-200 animate-pulse">—</span> : value}
          </p>
          {sub && <p className="text-[11px] text-grey-500 mt-1 truncate" title={sub}>{sub}</p>}
        </div>
        <div className={clsx("w-10 h-10 rounded-lg flex items-center justify-center flex-shrink-0", iconWrap)}>
          <Icon size={18} strokeWidth={1.7} />
        </div>
      </div>
    </div>
  );
}

// ── Horizontal bar list (single hue — labels carry identity) ──────────────────

function Row({ label, sub, count, pct, rtlAware }: {
  label: string; sub?: string; count: number; pct: number; rtlAware?: boolean;
}) {
  const [hover, setHover] = useState(false);
  const isAr = rtlAware && /[؀-ۿ]/.test(label);
  return (
    <div
      className="group py-2"
      onMouseEnter={() => setHover(true)}
      onMouseLeave={() => setHover(false)}
      title={`${label} — ${fmt(count)}`}
    >
      <div className="flex items-baseline justify-between gap-3 mb-1">
        <span className="text-[12.5px] text-grey-800 truncate font-medium" dir={isAr ? "rtl" : "ltr"}>
          {label}
          {sub && <span className="text-grey-400 font-normal ml-1.5">· {sub}</span>}
        </span>
        <span className="text-[12px] font-semibold text-navy-800 tabular-nums flex-shrink-0">{fmt(count)}</span>
      </div>
      <div className="h-2 rounded-full bg-grey-100 overflow-hidden">
        <div
          className={clsx("h-full rounded-full transition-colors", hover ? "bg-navy-600" : "bg-navy-700")}
          style={{ width: `${Math.max(pct, count > 0 ? 3 : 0)}%` }}
        />
      </div>
    </div>
  );
}

function LabelBars({ items, loading, emptyLabelMap, rtlAware, stripExt }: {
  items: LabelCount[]; loading: boolean;
  emptyLabelMap?: Record<string, string>; rtlAware?: boolean; stripExt?: boolean;
}) {
  if (loading) return <BarsSkeleton />;
  if (!items.length) return <Empty />;
  const max = Math.max(...items.map((i) => i.count), 1);
  return (
    <div className="divide-y divide-navy-900/[0.05]">
      {items.map((it, idx) => {
        let label = emptyLabelMap?.[it.label] ?? it.label;
        if (stripExt) label = label.replace(/\.pdf$/i, "");
        return <Row key={`${it.label}-${idx}`} label={label} count={it.count} pct={(100 * it.count) / max} rtlAware={rtlAware} />;
      })}
    </div>
  );
}

function ModelBars({ items, loading }: { items: ModelUsage[]; loading: boolean }) {
  if (loading) return <BarsSkeleton />;
  if (!items.length) return <Empty />;
  const max = Math.max(...items.map((i) => i.count), 1);
  return (
    <div className="divide-y divide-navy-900/[0.05]">
      {items.map((it, idx) => (
        <Row
          key={`${it.model}-${idx}`}
          label={it.model}
          sub={it.provider && it.provider !== "—" ? it.provider : undefined}
          count={it.count}
          pct={(100 * it.count) / max}
        />
      ))}
    </div>
  );
}

function BarsSkeleton() {
  return (
    <div className="space-y-4 py-1">
      {[0, 1, 2, 3].map((i) => (
        <div key={i} className="space-y-1.5">
          <div className="h-3 w-1/3 bg-grey-100 rounded animate-pulse" />
          <div className="h-2 bg-grey-100 rounded-full animate-pulse" style={{ width: `${80 - i * 18}%` }} />
        </div>
      ))}
    </div>
  );
}

function Empty() {
  return <div className="py-10 text-center text-grey-400 text-sm">Aucune donnée pour l&apos;instant</div>;
}

// ── Area chart (responsive, measured — no viewBox distortion) ─────────────────

function AreaChart({ data, loading }: { data: TimePoint[]; loading: boolean }) {
  const wrapRef = useRef<HTMLDivElement>(null);
  const [w, setW] = useState(840);
  const [hover, setHover] = useState<number | null>(null);
  const H = 240;
  const pad = { t: 16, r: 16, b: 28, l: 40 };

  useEffect(() => {
    const el = wrapRef.current;
    if (!el || typeof ResizeObserver === "undefined") return;
    const ro = new ResizeObserver((entries) => {
      const cw = entries[0]?.contentRect.width;
      if (cw) setW(Math.max(320, Math.floor(cw)));
    });
    ro.observe(el);
    setW(Math.max(320, Math.floor(el.clientWidth || 840)));
    return () => ro.disconnect();
  }, []);

  if (loading) return <div className="h-[240px] bg-grey-050 rounded-lg animate-pulse" />;
  if (!data.length) return <div className="h-[240px] flex items-center justify-center"><Empty /></div>;

  const innerW = Math.max(w - pad.l - pad.r, 10);
  const innerH = H - pad.t - pad.b;
  const n = data.length;
  const maxCount = Math.max(...data.map((d) => d.count), 1);

  const x = (i: number) => pad.l + (n === 1 ? innerW / 2 : (i * innerW) / (n - 1));
  const y = (c: number) => pad.t + innerH * (1 - c / maxCount);

  const linePts = data.map((d, i) => `${x(i)},${y(d.count)}`).join(" ");
  const areaPath = `M ${pad.l},${pad.t + innerH} L ${data.map((d, i) => `${x(i)},${y(d.count)}`).join(" L ")} L ${x(n - 1)},${pad.t + innerH} Z`;

  // Y gridlines at 0 / mid / max
  const ticks = [0, Math.round(maxCount / 2), maxCount].filter((v, i, a) => a.indexOf(v) === i);
  // X labels: first, middle, last
  const xLabelIdx = n <= 1 ? [0] : [0, Math.floor((n - 1) / 2), n - 1];

  function onMove(e: React.MouseEvent) {
    const el = wrapRef.current;
    if (!el) return;
    const rect = el.getBoundingClientRect();
    const px = e.clientX - rect.left;
    if (n === 1) { setHover(0); return; }
    const frac = (px - pad.l) / innerW;
    const idx = Math.round(frac * (n - 1));
    setHover(Math.max(0, Math.min(n - 1, idx)));
  }

  const hv = hover != null ? data[hover] : null;

  return (
    <div ref={wrapRef} className="relative w-full" style={{ height: H }}>
      <svg width={w} height={H} onMouseMove={onMove} onMouseLeave={() => setHover(null)} className="block">
        <defs>
          <linearGradient id="areaFill" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#17365A" stopOpacity="0.18" />
            <stop offset="100%" stopColor="#17365A" stopOpacity="0.01" />
          </linearGradient>
        </defs>

        {/* gridlines + y labels */}
        {ticks.map((t) => (
          <g key={t}>
            <line x1={pad.l} x2={w - pad.r} y1={y(t)} y2={y(t)} stroke="#E5E8EE" strokeWidth={1} />
            <text x={pad.l - 8} y={y(t) + 3} textAnchor="end" className="fill-grey-400" fontSize={10}>{fmt(t)}</text>
          </g>
        ))}

        {/* area + line */}
        <path d={areaPath} fill="url(#areaFill)" />
        <polyline points={linePts} fill="none" stroke="#17365A" strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" />

        {/* x labels */}
        {xLabelIdx.map((i) => (
          <text key={i} x={x(i)} y={H - 8} textAnchor={i === 0 ? "start" : i === n - 1 ? "end" : "middle"} className="fill-grey-400" fontSize={10}>
            {new Date(data[i].date).toLocaleDateString("fr-FR", { day: "2-digit", month: "short" })}
          </text>
        ))}

        {/* hover crosshair + dot */}
        {hv && (
          <g>
            <line x1={x(hover as number)} x2={x(hover as number)} y1={pad.t} y2={pad.t + innerH} stroke="#B8964E" strokeWidth={1} strokeDasharray="3 3" />
            <circle cx={x(hover as number)} cy={y(hv.count)} r={4} fill="#17365A" stroke="#fff" strokeWidth={2} />
          </g>
        )}
      </svg>

      {/* tooltip */}
      {hv && (
        <div
          className="absolute pointer-events-none bg-navy-900 text-white text-[11px] rounded-lg px-2.5 py-1.5 shadow-2 whitespace-nowrap -translate-x-1/2"
          style={{ left: Math.min(Math.max(x(hover as number), 48), w - 48), top: 2 }}
        >
          <span className="font-semibold">{fmt(hv.count)}</span> question{hv.count > 1 ? "s" : ""}
          <span className="text-navy-200 ml-1.5">{new Date(hv.date).toLocaleDateString("fr-FR", { day: "2-digit", month: "short" })}</span>
        </div>
      )}
    </div>
  );
}
