"use client";

import { Suspense, useEffect, useMemo, useRef, useState } from "react";
import { useSearchParams, useRouter } from "next/navigation";
import { useChat, type UIMessage } from "@ai-sdk/react";
import ReactMarkdown from "react-markdown";
import {
  ArrowUp, Plus, ChevronLeft, ChevronRight, HelpCircle,
  FileText, Copy, ThumbsUp, ThumbsDown, RotateCw, ArrowLeft, Trash2,
  Download, X, SlidersHorizontal, ChevronDown, Check,
} from "lucide-react";
import clsx from "clsx";
import { getHealth, getMe, getThemes, prepareChat, type ChunkInfo } from "@/lib/api";
import { askPuterStream } from "@/lib/puter";
import { ColumnWhite, ColumnNavy } from "@/components/Logos";
import { AxisSeam } from "@/components/Motifs";

type Lang = "fr" | "ar";
type Provider = "groq" | "puter";

type ChunksData = { chunks: ChunkInfo[]; latency_retrieval_ms: number };
type MetaData   = { log_id: number; latency_generation_ms: number; provider: string; model: string };

function getTextContent(msg: UIMessage): string {
  return msg.parts
    .filter((p): p is { type: "text"; text: string } => p.type === "text")
    .map((p) => p.text)
    .join("");
}

function getDataPart<T>(msg: UIMessage, typeName: string): T | undefined {
  return (msg.parts as Array<{ type: string; data?: unknown }>)
    .find((p) => p.type === typeName)?.data as T | undefined;
}

// ── Local history (localStorage, no backend) ───────────────────────────────

type StoredConversation = {
  id: string;
  title: string;
  lang: Lang;
  createdAt: number;
  updatedAt: number;
  messages: UIMessage[];
};

const STORAGE_KEY = "dgi-chat-history-v1";
const PROVIDER_KEY = "dgi-chat-provider-v1";
const THEME_KEY = "dgi-chat-theme-v1";
const MAX_CONVERSATIONS = 50;

function loadHistory(): { conversations: StoredConversation[]; activeId: string | null } {
  if (typeof window === "undefined") return { conversations: [], activeId: null };
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return { conversations: [], activeId: null };
    const parsed = JSON.parse(raw);
    return {
      conversations: Array.isArray(parsed.conversations) ? parsed.conversations : [],
      activeId: typeof parsed.activeId === "string" ? parsed.activeId : null,
    };
  } catch {
    return { conversations: [], activeId: null };
  }
}

function saveHistory(data: { conversations: StoredConversation[]; activeId: string | null }) {
  if (typeof window === "undefined") return;
  try { localStorage.setItem(STORAGE_KEY, JSON.stringify(data)); } catch { /* quota — silent */ }
}

function generateId(): string {
  if (typeof crypto !== "undefined" && crypto.randomUUID) return crypto.randomUUID();
  return `c-${Date.now()}-${Math.random().toString(36).slice(2, 9)}`;
}

function formatRelative(ts: number, lang: Lang): string {
  const diff = Date.now() - ts;
  const min  = Math.floor(diff / 60_000);
  if (min < 1)  return lang === "ar" ? "الآن"         : "à l'instant";
  if (min < 60) return lang === "ar" ? `منذ ${min} د` : `il y a ${min} min`;
  const hr = Math.floor(min / 60);
  if (hr < 24)  return lang === "ar" ? `منذ ${hr} س`  : `il y a ${hr} h`;
  const d = Math.floor(hr / 24);
  if (d < 7)    return lang === "ar" ? `منذ ${d} ي`   : `il y a ${d} j`;
  return new Date(ts).toLocaleDateString(lang === "ar" ? "ar-TN" : "fr-TN", { day: "numeric", month: "short" });
}

// ── Page ───────────────────────────────────────────────────────────────────

export default function ChatPage() {
  return (
    <Suspense fallback={<div className="min-h-screen dgi-hero-bg" />}>
      <ChatPageInner />
    </Suspense>
  );
}

function ChatPageInner() {
  const search   = useSearchParams();
  const router   = useRouter();
  const initialLang: Lang = search.get("lang") === "ar" ? "ar" : "fr";
  const userName = (search.get("name") || "").trim();

  const [lang, setLang]           = useState<Lang>(initialLang);
  const [collapsed, setCollapsed] = useState(false);
  const [online, setOnline]       = useState<boolean | null>(null);
  const [streamingStatus, setStreamingStatus] = useState("");
  const [input, setInput]         = useState("");
  const [pdfPanel, setPdfPanel]   = useState<{ url: string; name: string } | null>(null);
  const [provider, setProvider]   = useState<Provider>("groq");
  const [puterLoading, setPuterLoading] = useState(false);
  const [themes, setThemes]             = useState<string[]>([]);
  const [selectedTheme, setSelectedTheme] = useState<string | null>(null);

  useEffect(() => {
    const stored = typeof window !== "undefined" ? localStorage.getItem(PROVIDER_KEY) : null;
    if (stored === "puter" || stored === "groq") setProvider(stored);
  }, []);

  useEffect(() => {
    localStorage.setItem(PROVIDER_KEY, provider);
  }, [provider]);

  useEffect(() => {
    const stored = typeof window !== "undefined" ? localStorage.getItem(THEME_KEY) : null;
    if (stored) setSelectedTheme(stored);
  }, []);

  useEffect(() => {
    if (selectedTheme) localStorage.setItem(THEME_KEY, selectedTheme);
    else localStorage.removeItem(THEME_KEY);
  }, [selectedTheme]);

  // Fetched fresh on every page load — always reflects whatever themes
  // currently exist in the corpus, no stale/hardcoded list to maintain.
  useEffect(() => {
    getThemes().then(setThemes).catch(() => setThemes([]));
  }, []);

  const [history, setHistory]               = useState<StoredConversation[]>([]);
  const [activeId, setActiveIdState]        = useState<string | null>(null);
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);
  const restoredRef                         = useRef(false);
  const activeIdRef                         = useRef<string | null>(null);

  // Synchronous activeId update: ref is updated immediately so effects that
  // run before React applies the batched state update still see the right id.
  // Without this, restoring a conversation creates a duplicate because the
  // sync effect fires with activeId=null and generates a fresh id.
  const setActiveId = (id: string | null) => {
    activeIdRef.current = id;
    setActiveIdState(id);
  };

  const bottomRef   = useRef<HTMLDivElement>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const isAr        = lang === "ar";

  const { messages, status, sendMessage, setMessages, stop } = useChat({
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    onData: (dataPart: any) => {
      if (dataPart.type === "data-status" && dataPart.data?.text) {
        setStreamingStatus(dataPart.data.text);
      }
    },
    onFinish:  () => setStreamingStatus(""),
    onError:   (e: Error) => console.error("Chat error:", e),
  });

  const isLoading = status === "submitted" || status === "streaming" || puterLoading;
  const isEmpty   = messages.length === 0;

  useEffect(() => {
    document.documentElement.lang = lang;
    document.documentElement.dir  = isAr ? "rtl" : "ltr";
  }, [lang, isAr]);

  useEffect(() => {
    getHealth().then((h) => setOnline(h.status === "ok")).catch(() => setOnline(false));
  }, []);

  // Cookie can be present but expired/invalid — middleware only checks presence,
  // so the backend's response is the real authority here.
  useEffect(() => {
    getMe().catch(() => router.replace(`/login?next=${encodeURIComponent(window.location.pathname + window.location.search)}`));
  }, [router]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  // ── Restore history on mount ─────────────────────────────────────────────
  useEffect(() => {
    const data = loadHistory();
    setHistory(data.conversations);
    if (data.activeId) {
      const c = data.conversations.find((x) => x.id === data.activeId);
      if (c) {
        setActiveId(c.id);
        setMessages(c.messages);
      }
    }
    restoredRef.current = true;
  }, [setMessages]);

  // ── Sync messages → active conversation in state ────────────────────────
  // Only persist when a turn is fully settled. Writing during streaming
  // triggers a re-render cascade with the AI SDK's internal store and
  // crashes React 19 with "Maximum update depth exceeded".
  useEffect(() => {
    if (!restoredRef.current) return;
    if (messages.length === 0) return;
    if (status === "submitted" || status === "streaming" || puterLoading) return;

    const now = Date.now();
    const firstUserMsg = messages.find((m) => m.role === "user");
    const titleFromMsg = firstUserMsg ? getTextContent(firstUserMsg).slice(0, 60).trim() : "";

    // Read from ref (synchronous) — activeId state may be stale during
    // restore-induced re-renders triggered by useChat.setMessages.
    let id = activeIdRef.current;
    if (!id) {
      id = generateId();
      setActiveId(id);
    }

    const snapshot = messages.map((m) => ({ ...m }));

    setHistory((prev) => {
      const exists = prev.some((c) => c.id === id);
      if (!exists) {
        const convo: StoredConversation = {
          id: id!,
          title: titleFromMsg || (lang === "ar" ? "محادثة جديدة" : "Nouvelle conversation"),
          lang,
          createdAt: now,
          updatedAt: now,
          messages: snapshot,
        };
        return [convo, ...prev].slice(0, MAX_CONVERSATIONS);
      }
      return prev.map((c) =>
        c.id === id
          ? { ...c, messages: snapshot, title: c.title || titleFromMsg, updatedAt: now }
          : c
      );
    });
  }, [messages, activeId, lang, status, puterLoading]);

  // ── Persist state → localStorage ─────────────────────────────────────────
  useEffect(() => {
    if (!restoredRef.current) return;
    saveHistory({ conversations: history, activeId });
  }, [history, activeId]);

  function send(question?: string) {
    const q = (question ?? input).trim();
    if (!q || isLoading) return;
    setInput("");
    if (textareaRef.current) textareaRef.current.style.height = "auto";
    if (provider === "puter") {
      sendPuter(q);
    } else {
      sendMessage({ text: q }, { body: { theme: selectedTheme } });
    }
  }

  // ── Puter/Kimi K2 experimental send path ─────────────────────────────────
  // Mirrors the shape the Groq streaming path produces (text + data-chunks +
  // data-meta parts) so MessageBubble renders it identically, but retrieval
  // comes from /api/chat/prepare and generation runs client-side via Puter.
  async function sendPuter(question: string) {
    const priorMessages = messages;
    const userId = generateId();
    const assistantId = generateId();

    setMessages((prev) => [
      ...prev,
      { id: userId, role: "user", parts: [{ type: "text", text: question }] } as unknown as UIMessage,
      { id: assistantId, role: "assistant", parts: [] } as unknown as UIMessage,
    ]);
    setPuterLoading(true);
    setStreamingStatus(isAr ? "جارٍ البحث في مدونة الضرائب…" : "Recherche dans le corpus DGI...");

    const apiHistory = priorMessages.slice(-6).map((m) => ({
      role: m.role as "user" | "assistant",
      content: getTextContent(m),
    }));

    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    const setAssistantParts = (parts: any[]) => {
      setMessages((prev) =>
        prev.map((m) => (m.id === assistantId ? ({ ...m, parts } as unknown as UIMessage) : m))
      );
    };

    try {
      const prep = await prepareChat({ question, history: apiHistory, theme: selectedTheme, top_k: 20, top_n: 15 });

      setStreamingStatus(isAr ? "توليد الإجابة (Kimi K2 · Puter)…" : "Génération de la réponse (Kimi K2 · Puter)...");

      let text = "";
      const t1 = performance.now();
      for await (const delta of askPuterStream(prep.prompt, prep.system_prompt)) {
        text += delta;
        setAssistantParts([{ type: "text", text }]);
      }
      const latencyGeneration = performance.now() - t1;

      setAssistantParts([
        { type: "text", text },
        { type: "data-chunks", data: { chunks: prep.chunks, latency_retrieval_ms: prep.latency_retrieval_ms } },
        {
          type: "data-meta",
          data: { log_id: -1, latency_generation_ms: latencyGeneration, provider: "puter", model: "moonshotai/kimi-k2" },
        },
      ]);
    } catch (e) {
      console.error("Puter chat error:", e);
      setAssistantParts([
        {
          type: "text",
          text: isAr
            ? "تعذر الحصول على إجابة عبر Puter. جرّب مجدداً أو بدّل إلى Groq."
            : "Impossible d'obtenir une réponse via Puter. Réessayez ou repassez sur Groq.",
        },
      ]);
    } finally {
      setPuterLoading(false);
      setStreamingStatus("");
    }
  }

  function onKey(e: React.KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(); }
  }

  function onInput(e: React.ChangeEvent<HTMLTextAreaElement>) {
    setInput(e.target.value);
    const t = e.target;
    t.style.height = "auto";
    t.style.height = Math.min(t.scrollHeight, 160) + "px";
  }

  function newConversation() {
    if (isLoading) stop();
    setActiveId(null);
    setMessages([]);
    setInput("");
    setStreamingStatus("");
    if (textareaRef.current) textareaRef.current.style.height = "auto";
  }

  function selectConversation(id: string) {
    if (id === activeId) return;
    const c = history.find((x) => x.id === id);
    if (!c) return;
    if (isLoading) stop();
    setActiveId(id);
    setMessages(c.messages);
    setInput("");
    setStreamingStatus("");
  }

  function deleteConversation(id: string) {
    const remaining = history.filter((c) => c.id !== id);
    setHistory(remaining);
    if (activeId === id) {
      if (isLoading) stop();
      setActiveId(null);
      setMessages([]);
      setStreamingStatus("");
    }
  }

  return (
    <div
      className={clsx(
        "grid h-screen overflow-hidden bg-navy-700 text-white transition-[grid-template-columns] duration-200 ease-out-soft",
        collapsed ? "grid-cols-[64px_1fr]" : "grid-cols-[280px_1fr]"
      )}
    >
      <Sidebar
        lang={lang}
        collapsed={collapsed}
        onToggle={() => setCollapsed((c) => !c)}
        onNew={newConversation}
        onBack={() => router.push(`/?lang=${lang}`)}
        history={history}
        activeId={activeId}
        onSelect={selectConversation}
        onDelete={setConfirmDeleteId}
      />

      <main className="relative overflow-hidden dgi-hero-bg flex flex-col">
        <ColumnWhite
          size={520}
          className={clsx(
            "absolute pointer-events-none z-0 opacity-[0.09]",
            isAr ? "left-[6%] bottom-[8%] -scale-x-100" : "right-[6%] bottom-[8%]"
          )}
        />

        <TopBar
          lang={lang}
          setLang={setLang}
          online={online}
          provider={provider}
          setProvider={setProvider}
          disabled={isLoading}
        />

        <div className="relative z-10 flex-1 overflow-y-auto">
          {isEmpty ? (
            <EmptyState lang={lang} userName={userName} onPick={(q) => send(q)} />
          ) : (
            <div className="max-w-[800px] mx-auto px-7 py-6 flex flex-col gap-6">
              {messages.map((m: UIMessage) => (
                <MessageBubble
                  key={m.id}
                  msg={m}
                  lang={lang}
                  userInitial={userName ? userName.charAt(0).toUpperCase() : (isAr ? "أ" : "M")}
                  isStreaming={
                    isLoading &&
                    m.role === "assistant" &&
                    m.id === messages.filter((x) => x.role === "assistant").at(-1)?.id
                  }
                  streamingStatus={streamingStatus}
                  onOpenPdf={(url, name) => setPdfPanel({ url, name })}
                />
              ))}
              <div ref={bottomRef} />
            </div>
          )}
        </div>

        <Composer
          lang={lang}
          value={input}
          onChange={onInput}
          onKeyDown={onKey}
          onSend={() => send()}
          textareaRef={textareaRef}
          disabled={isLoading}
          themes={themes}
          selectedTheme={selectedTheme}
          onThemeChange={setSelectedTheme}
        />
      </main>

      {confirmDeleteId && (
        <ConfirmDialog
          lang={lang}
          title={isAr ? "حذف المحادثة" : "Supprimer la conversation"}
          message={(() => {
            const c = history.find((x) => x.id === confirmDeleteId);
            const title = c?.title ?? "";
            return isAr
              ? `سيتم حذف «${title}» نهائيا. لا يمكن التراجع عن هذه العملية.`
              : `« ${title} » sera supprimée définitivement. Cette action est irréversible.`;
          })()}
          confirmLabel={isAr ? "حذف" : "Supprimer"}
          cancelLabel={isAr ? "إلغاء" : "Annuler"}
          destructive
          onConfirm={() => {
            deleteConversation(confirmDeleteId);
            setConfirmDeleteId(null);
          }}
          onCancel={() => setConfirmDeleteId(null)}
        />
      )}

      {pdfPanel && (
        <PdfPanel
          url={pdfPanel.url}
          name={pdfPanel.name}
          lang={lang}
          onClose={() => setPdfPanel(null)}
        />
      )}
    </div>
  );
}

// ── Sidebar ────────────────────────────────────────────────────────────────

function Sidebar({
  lang, collapsed, onToggle, onNew, onBack,
  history, activeId, onSelect, onDelete,
}: {
  lang: Lang;
  collapsed: boolean;
  onToggle: () => void;
  onNew: () => void;
  onBack: () => void;
  history: StoredConversation[];
  activeId: string | null;
  onSelect: (id: string) => void;
  onDelete: (id: string) => void;
}) {
  const isAr = lang === "ar";
  return (
    <aside className={clsx(
      "bg-navy-800 flex flex-col p-3.5 overflow-hidden",
      isAr ? "border-l border-white/[0.06]" : "border-r border-white/[0.06]"
    )}>
      {/* Brand + toggle */}
      {!collapsed ? (
        <div className="flex items-center justify-between gap-2.5 mb-4.5 px-1.5 py-1">
          <button
            onClick={onBack}
            aria-label={isAr ? "العودة إلى البوابة" : "Retour à l'accueil"}
            className="flex items-center gap-2.5 min-w-0 rounded-md hover:opacity-85 transition-opacity text-left"
          >
            <ColumnWhite size={30} />
            <div className="flex flex-col min-w-0">
              <span className="text-[13px] font-bold tracking-[0.04em] text-white whitespace-nowrap">DGI · CIFD</span>
              <span className="text-[11px] text-white/78 whitespace-nowrap">{isAr ? "المساعد الجبائي" : "Assistant fiscal"}</span>
            </div>
          </button>
          <button
            onClick={onToggle}
            aria-label="Toggle sidebar"
            className="w-7 h-7 rounded-md text-white/78 hover:text-white hover:bg-white/[0.08] flex items-center justify-center transition-colors flex-shrink-0"
          >
            {isAr ? <ChevronRight size={16} /> : <ChevronLeft size={16} />}
          </button>
        </div>
      ) : (
        <div className="flex flex-col items-center gap-1.5 mb-4.5">
          <button
            onClick={onBack}
            aria-label={isAr ? "العودة إلى البوابة" : "Retour à l'accueil"}
            className="w-10 h-10 rounded-md hover:bg-white/[0.06] flex items-center justify-center transition-colors"
          >
            <ColumnWhite size={26} />
          </button>
          <button
            onClick={onToggle}
            aria-label="Toggle sidebar"
            className="w-9 h-7 rounded-md text-white/78 hover:text-white hover:bg-white/[0.08] flex items-center justify-center transition-colors"
          >
            {isAr ? <ChevronLeft size={16} /> : <ChevronRight size={16} />}
          </button>
        </div>
      )}

      {/* New conversation */}
      <button
        onClick={onNew}
        className={clsx(
          "flex items-center gap-2.5 bg-white/[0.06] hover:bg-white/[0.12] text-white border border-white/12 rounded-xl text-[14px] font-semibold transition-colors mb-5",
          collapsed ? "px-0 py-2.5 justify-center" : "px-3.5 py-2.5"
        )}
      >
        <Plus size={16} />
        {!collapsed && <span>{isAr ? "محادثة جديدة" : "Nouvelle conversation"}</span>}
      </button>

      {!collapsed && (
        <>
          <div className="text-[10px] font-semibold tracking-[0.18em] uppercase text-gold-300 px-2 pb-2">
            {isAr ? "المحادثات الأخيرة" : "Conversations récentes"}
          </div>
          {history.length === 0 ? (
            <div className="flex-1 overflow-y-auto flex items-center justify-center px-3">
              <p className="text-[12px] text-white/55 text-center leading-relaxed">
                {isAr ? "ستظهر محادثاتك هنا." : "Vos conversations apparaîtront ici."}
              </p>
            </div>
          ) : (
            <div className="flex-1 overflow-y-auto -mx-1.5 px-1.5 flex flex-col gap-0.5">
              {[...history].sort((a, b) => b.updatedAt - a.updatedAt).map((c) => (
                <ConvoItem
                  key={c.id}
                  convo={c}
                  active={c.id === activeId}
                  lang={lang}
                  onSelect={() => onSelect(c.id)}
                  onDelete={() => onDelete(c.id)}
                />
              ))}
            </div>
          )}
        </>
      )}
      {collapsed && <div className="flex-1" />}

      {/* Footer links */}
      <div className="mt-auto pt-3.5 border-t border-white/[0.08] flex flex-col gap-0.5">
        {!collapsed && (
          <>
            <a href={`/aide?lang=${lang}`} className="flex items-center gap-2.5 px-3 py-2.5 rounded-lg text-[13px] text-white/78 hover:text-white hover:bg-white/[0.06] transition-colors">
              <HelpCircle size={15} strokeWidth={1.8} />
              <span>{isAr ? "مساعدة" : "Aide & FAQ"}</span>
            </a>
            <button onClick={onBack} className="flex items-center gap-2.5 px-3 py-2.5 rounded-lg text-[13px] text-white/78 hover:text-white hover:bg-white/[0.06] transition-colors text-left">
              <ArrowLeft size={15} strokeWidth={1.8} className={isAr ? "rotate-180" : ""} />
              <span>{isAr ? "العودة إلى البوابة" : "Retour à l'accueil"}</span>
            </button>
          </>
        )}
        {collapsed && (
          <button onClick={onBack} className="w-full h-9 rounded-lg text-white/78 hover:text-white hover:bg-white/[0.06] flex items-center justify-center transition-colors" aria-label={isAr ? "العودة" : "Retour"}>
            <ArrowLeft size={16} strokeWidth={1.8} className={isAr ? "rotate-180" : ""} />
          </button>
        )}
      </div>
    </aside>
  );
}

// ── Conversation item ──────────────────────────────────────────────────────

function ConvoItem({
  convo, active, lang, onSelect, onDelete,
}: {
  convo: StoredConversation;
  active: boolean;
  lang: Lang;
  onSelect: () => void;
  onDelete: () => void;
}) {
  const isAr = lang === "ar";

  function handleDelete(e: React.MouseEvent) {
    e.stopPropagation();
    onDelete();
  }

  return (
    <div
      onClick={onSelect}
      className={clsx(
        "group relative rounded-lg transition-colors cursor-pointer",
        active ? "bg-white/[0.1]" : "hover:bg-white/[0.06]"
      )}
    >
      <div className={clsx(
        "py-2 px-3 flex flex-col gap-0.5 min-w-0",
        isAr ? "text-right pl-9" : "text-left pr-9"
      )}>
        <span
          className={clsx(
            "text-[13px] font-medium truncate",
            active ? "text-white" : "text-white/78"
          )}
          dir="auto"
        >
          {convo.title}
        </span>
        <span className="text-[11px] text-white/55">{formatRelative(convo.updatedAt, lang)}</span>
      </div>
      <button
        onClick={handleDelete}
        aria-label={isAr ? "حذف" : "Supprimer"}
        className={clsx(
          "absolute top-1/2 -translate-y-1/2 w-6 h-6 rounded text-white/55 hover:text-red-300 hover:bg-white/10 flex items-center justify-center opacity-0 group-hover:opacity-100 focus-visible:opacity-100 transition-opacity",
          isAr ? "left-2" : "right-2"
        )}
      >
        <Trash2 size={12} strokeWidth={1.8} />
      </button>
    </div>
  );
}

// ── Top bar ────────────────────────────────────────────────────────────────

function TopBar({
  lang, setLang, online, provider, setProvider, disabled,
}: {
  lang: Lang;
  setLang: (l: Lang) => void;
  online: boolean | null;
  provider: Provider;
  setProvider: (p: Provider) => void;
  disabled: boolean;
}) {
  const isAr = lang === "ar";
  return (
    <div className="relative z-10 flex items-center justify-between px-7 py-4.5 border-b border-white/[0.06]">
      <div className="text-[14px] font-semibold text-white tracking-[0.01em]">
        {isAr ? "المساعد الجبائي" : "Assistant fiscal"}
        <span className="text-white/78 font-normal ml-2">{isAr ? "تجريبي" : "bêta"}</span>
      </div>
      <div className="flex items-center gap-3">
        <span className="inline-flex items-center gap-1.5 text-[11px] text-white/55 font-medium">
          <span className={clsx(
            "w-1.5 h-1.5 rounded-full flex-shrink-0",
            online === null ? "bg-white/40 animate-pulse" : online ? "bg-emerald-400" : "bg-red-400"
          )} />
          {online === null ? (isAr ? "اتصال…" : "Connexion…") : online ? (isAr ? "متصل" : "En ligne") : (isAr ? "غير متصل" : "Hors ligne")}
        </span>
        <div
          className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full bg-white/[0.06] border border-white/12"
          title={isAr ? "مزوّد النموذج اللغوي" : "Fournisseur du modèle"}
        >
          <button
            onClick={() => setProvider("groq")}
            disabled={disabled}
            className={clsx(
              "px-2 py-0.5 text-[12px] font-semibold rounded-full transition-colors disabled:opacity-50",
              provider === "groq" ? "bg-white text-navy-800" : "text-white/55"
            )}
          >Groq</button>
          <button
            onClick={() => setProvider("puter")}
            disabled={disabled}
            className={clsx(
              "px-2 py-0.5 text-[12px] font-semibold rounded-full transition-colors disabled:opacity-50",
              provider === "puter" ? "bg-white text-navy-800" : "text-white/55"
            )}
          >Kimi K2 · Puter</button>
        </div>
        <div className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full bg-white/[0.06] border border-white/12">
          <button
            onClick={() => setLang("fr")}
            className={clsx("px-2 py-0.5 text-[12px] font-semibold rounded-full transition-colors", lang === "fr" ? "bg-white text-navy-800" : "text-white/55")}
          >FR</button>
          <button
            onClick={() => setLang("ar")}
            className={clsx("px-2 py-0.5 text-[12px] font-semibold rounded-full transition-colors", lang === "ar" ? "bg-white text-navy-800" : "text-white/55")}
          >عربي</button>
        </div>
      </div>
    </div>
  );
}

// ── Empty state ────────────────────────────────────────────────────────────

function EmptyState({ lang, userName, onPick }: { lang: Lang; userName: string; onPick: (q: string) => void }) {
  const isAr = lang === "ar";

  const groups = useMemo<{ label: string; items: string[] }[]>(() => isAr ? [
    { label: "الأفراد",   items: ["كيف أصرّح بدخلي السنوي؟", "ما هو الجواز الضريبي؟"] },
    { label: "المؤسسات", items: ["نسبة الضريبة على الشركات في ٢٠٢٦", "تصريح الأداء على القيمة المضافة"] },
    { label: "المهن الحرة", items: ["شروط النظام التقديري", "الخصم على المنبع للأتعاب"] },
  ] : [
    { label: "Particuliers",         items: ["Comment déclarer mes revenus 2025 ?", "Qu'est-ce que l'attestation fiscale ?"] },
    { label: "Entreprises",          items: ["Taux de l'IS en 2026", "Déclaration TVA mensuelle"] },
    { label: "Professions libérales", items: ["Conditions du régime forfaitaire", "Retenue à la source sur honoraires"] },
  ], [isAr]);

  return (
    <div className="max-w-[760px] mx-auto px-7 pt-[8vh] pb-8 dgi-fade-up">
      <div className="eyebrow eyebrow-on-navy mb-5">
        {isAr ? "خدمة رسمية · مركز الإعلام الجبائي عن بعد" : "Service officiel · CIFD"}
      </div>
      {userName && (
        <p className={clsx(
          "mb-2 leading-tight text-white/70",
          isAr
            ? "font-arabic text-[22px] md:text-[26px]"
            : "font-serif italic text-[22px] md:text-[26px]"
        )}>
          {isAr ? <>مرحبا، <span className="text-gold-300 font-bold not-italic">{userName}</span></>
                : <>Bonjour, <span className="text-gold-300 font-bold not-italic">{userName}</span></>}
        </p>
      )}
      <h1 className={clsx(
        "font-extrabold text-white leading-[1.04] tracking-[-0.025em] mb-10",
        isAr ? "font-arabic text-[40px] md:text-[46px] tracking-normal leading-[1.2]" : "text-[42px] md:text-[52px]"
      )}>
        {isAr
          ? <>كيف يمكنني<br />مساعدتك؟</>
          : <>Comment puis-je<br />vous aider&nbsp;?</>}
      </h1>

      <div className="flex flex-col gap-4.5">
        {groups.map((g) => (
          <div key={g.label}>
            <div className={clsx(
              "text-[11px] font-semibold uppercase tracking-[0.12em] text-gold-300 mb-2.5",
              isAr && "tracking-[0.06em] font-arabic"
            )}>
              {g.label}
            </div>
            <div className="flex flex-wrap gap-2">
              {g.items.map((q) => (
                <button
                  key={q}
                  onClick={() => onPick(q)}
                  className={clsx(
                    "px-4 py-2 rounded-full bg-white/[0.06] border border-white/14 text-white text-[14px] hover:bg-white/[0.14] hover:-translate-y-[1px] transition-all duration-150 ease-out-soft",
                    isAr ? "font-arabic" : "italic"
                  )}
                >
                  « {q} »
                </button>
              ))}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

// ── Message bubble ─────────────────────────────────────────────────────────

function MessageBubble({
  msg, lang, userInitial, isStreaming, streamingStatus, onOpenPdf,
}: {
  msg: UIMessage;
  lang: Lang;
  userInitial: string;
  isStreaming: boolean;
  streamingStatus: string;
  onOpenPdf: (url: string, name: string) => void;
}) {
  const isAr = lang === "ar";
  const isUser = msg.role === "user";
  const text = getTextContent(msg);
  const isThinking = isStreaming && !text;

  if (isUser) {
    const Avatar = (
      <div className="w-[34px] h-[34px] rounded-lg bg-navy-900 text-white flex items-center justify-center text-[13px] font-bold flex-shrink-0">
        {userInitial}
      </div>
    );
    const Bubble = (
      <div
        dir="auto"
        className={clsx(
          "max-w-[75%] w-fit bg-navy-900 text-white text-[15px] leading-[1.55] font-medium px-5 py-3 shadow-[0_1px_2px_rgba(0,0,0,0.18)] break-words",
          isAr ? "rounded-[16px_16px_16px_4px]" : "rounded-[16px_16px_4px_16px]"
        )}
      >
        {text}
      </div>
    );
    return (
      <div className={clsx("flex gap-3 items-start", isAr ? "justify-start" : "justify-end")}>
        {isAr ? <>{Avatar}{Bubble}</> : <>{Bubble}{Avatar}</>}
      </div>
    );
  }

  const chunksData = getDataPart<ChunksData>(msg, "data-chunks");
  const metaData   = getDataPart<MetaData>(msg, "data-meta");

  return (
    <div className={clsx("flex gap-3.5 items-start", isAr && "flex-row-reverse")}>
      <div className="w-[34px] h-[34px] rounded-lg bg-white/[0.1] border border-white/[0.18] flex items-center justify-center flex-shrink-0">
        <ColumnWhite size={22} />
      </div>
      <div className="flex flex-col gap-2.5 max-w-[640px] min-w-0">
        <div className="text-[11px] font-bold uppercase tracking-[0.14em] text-gold-300">
          {isAr ? "المساعد الجبائي" : "Assistant DGI"}
        </div>

        <div className={clsx(
          "bg-white text-navy-900 border border-navy-900/10 px-5 py-4 shadow-[0_1px_2px_rgba(0,0,0,0.18)]",
          isAr ? "rounded-[16px_16px_4px_16px]" : "rounded-[16px_16px_16px_4px]"
        )}>
          {isThinking ? (
            <ThinkingState status={streamingStatus} lang={lang} />
          ) : isStreaming ? (
            <div className="text-[14.5px] leading-[1.7] text-ink whitespace-pre-wrap" dir="auto">
              {text}
              <span className="dgi-caret" />
            </div>
          ) : (
            <div className="prose-answer text-[14.5px]" dir="auto">
              <ReactMarkdown>{text}</ReactMarkdown>
            </div>
          )}
        </div>

        {!isStreaming && chunksData && chunksData.chunks.length > 0 && (
          <>
            <AxisSeam tone="onNavy" className="w-full max-w-[220px] mt-1 dgi-fade-up" />
            <div className="text-[11px] font-semibold uppercase tracking-[0.14em] text-gold-300 dgi-fade-up">
              {isAr ? "المصادر الرسمية" : "Sources officielles"}
            </div>
            <div className="grid sm:grid-cols-2 gap-2.5 dgi-fade-up">
              {chunksData.chunks.slice(0, 6).map((c, i) => (
                <CitationCard key={i} chunk={c} lang={lang} onOpen={onOpenPdf} />
              ))}
            </div>
          </>
        )}

        {!isStreaming && metaData && (
          <p className="text-[11px] text-white/55 mt-0.5 dgi-fade-up">
            {chunksData ? `${chunksData.latency_retrieval_ms.toFixed(0)} ms ${isAr ? "استرجاع" : "récupération"} · ` : ""}
            {metaData.latency_generation_ms.toFixed(0)} ms {isAr ? "توليد" : "génération"}
          </p>
        )}

        {!isStreaming && text && (
          <div className="flex gap-1 mt-0.5">
            {[
              { Icon: Copy,      title: isAr ? "نسخ"  : "Copier" },
              { Icon: ThumbsUp,  title: isAr ? "مفيد" : "Utile" },
              { Icon: ThumbsDown, title: isAr ? "غير مفيد" : "Pas utile" },
              { Icon: RotateCw,  title: isAr ? "إعادة" : "Régénérer" },
            ].map(({ Icon, title }) => (
              <button
                key={title}
                title={title}
                className="w-[30px] h-[30px] rounded-md text-white/55 hover:text-white hover:bg-white/[0.08] flex items-center justify-center transition-colors"
              >
                <Icon size={14} strokeWidth={1.8} />
              </button>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

// ── Citation card ──────────────────────────────────────────────────────────

function CitationCard({
  chunk, lang, onOpen,
}: {
  chunk: ChunkInfo;
  lang: Lang;
  onOpen: (url: string, name: string) => void;
}) {
  const isAr = lang === "ar";
  const title = chunk.source_file.replace(/\.pdf$/i, "");
  const score = chunk.rerank_score != null
    ? `rerank ${chunk.rerank_score.toFixed(2)}`
    : chunk.rrf_score != null
    ? `rrf ${chunk.rrf_score.toFixed(3)}`
    : chunk.score != null
    ? chunk.score.toFixed(2)
    : "";

  const pdfUrl = `/api/pdf/${encodeURIComponent(chunk.source_file)}`;

  return (
    <div
      role="button"
      tabIndex={0}
      onClick={() => onOpen(pdfUrl, title)}
      onKeyDown={(e) => e.key === "Enter" && onOpen(pdfUrl, title)}
      title={isAr ? `فتح ${title}` : `Ouvrir ${title}`}
      className={clsx(
        "group relative bg-white border border-navy-900/10 rounded-lg px-3.5 py-3 flex flex-col gap-1.5 cursor-pointer",
        "hover:bg-paper hover:-translate-y-[1px] hover:border-gold-300 hover:shadow-[0_2px_8px_rgba(0,0,0,0.10)]",
        "transition-all duration-150 ease-out-soft",
        isAr ? "pr-5" : "pl-5"
      )}
    >
      <span className={clsx(
        "absolute top-3 bottom-3 w-[2px] bg-gold-600 rounded-full",
        isAr ? "right-0" : "left-0"
      )} />

      {/* Download button — appears on hover, force-saves without opening panel */}
      <a
        href={pdfUrl}
        download={chunk.source_file}
        onClick={(e) => e.stopPropagation()}
        title={isAr ? "تحميل PDF" : "Télécharger le PDF"}
        className={clsx(
          "absolute top-2.5 opacity-0 group-hover:opacity-100 transition-opacity",
          "w-[22px] h-[22px] rounded flex items-center justify-center",
          "text-navy-400 hover:text-navy-700 hover:bg-navy-100",
          isAr ? "left-2.5" : "right-2.5"
        )}
      >
        <Download size={11} strokeWidth={2} />
      </a>

      <div className="inline-flex items-center gap-1.5 text-[10px] font-bold text-gold-700 uppercase tracking-[0.1em] pr-7">
        <FileText size={11} strokeWidth={2} />
        <span className="truncate">{title}</span>
        {chunk.est_abroge && (
          <span className="ml-1 text-[9px] bg-red-50 text-red-600 border border-red-100 px-1.5 py-0.5 rounded-full font-bold flex-shrink-0">
            {isAr ? "ملغى" : "ABROGÉ"}
          </span>
        )}
      </div>
      <div className="text-[11px] text-grey-500 truncate">{chunk.context}</div>
      <div className="text-[12px] leading-[1.5] text-grey-700 italic line-clamp-3" dir="auto">
        « {chunk.excerpt}{chunk.excerpt.length >= 200 ? "…" : ""} »
      </div>
      {score && (
        <div className="text-[10px] font-mono text-emerald-700 mt-0.5">{score}</div>
      )}
    </div>
  );
}

// ── Confirm dialog ─────────────────────────────────────────────────────────

function ConfirmDialog({
  lang, title, message, confirmLabel, cancelLabel, onConfirm, onCancel, destructive = false,
}: {
  lang: Lang;
  title: string;
  message: string;
  confirmLabel: string;
  cancelLabel: string;
  onConfirm: () => void;
  onCancel: () => void;
  destructive?: boolean;
}) {
  const isAr = lang === "ar";

  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if (e.key === "Escape") onCancel();
      if (e.key === "Enter")  onConfirm();
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onCancel, onConfirm]);

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center px-4 dgi-fade-up"
      style={{ background: "rgba(18,37,72,0.55)", backdropFilter: "blur(6px)" }}
      onClick={onCancel}
    >
      <div
        className="relative w-full max-w-[420px] bg-paper rounded-2xl shadow-4 p-7"
        onClick={(e) => e.stopPropagation()}
        role="dialog"
        aria-modal="true"
      >
        <h2 className={clsx(
          "text-[20px] font-bold text-navy-900 leading-[1.25] mb-2",
          isAr && "font-arabic"
        )}>
          {title}
        </h2>
        <p className={clsx(
          "text-[14px] text-grey-700 leading-[1.55] mb-6",
          isAr && "font-arabic leading-[1.75]"
        )} dir="auto">
          {message}
        </p>
        <div className={clsx("flex gap-2 items-center justify-end", isAr && "flex-row-reverse")}>
          <button
            onClick={onCancel}
            className="text-[13px] font-semibold text-grey-700 hover:text-navy-800 px-4 py-2.5 rounded-lg hover:bg-grey-100 transition-colors"
          >
            {cancelLabel}
          </button>
          <button
            onClick={onConfirm}
            autoFocus
            className={clsx(
              "text-[13px] font-semibold text-white px-5 py-2.5 rounded-lg transition-colors",
              destructive ? "bg-red-600 hover:bg-red-700" : "bg-navy-700 hover:bg-navy-600"
            )}
          >
            {confirmLabel}
          </button>
        </div>
      </div>
    </div>
  );
}

// ── Thinking state ─────────────────────────────────────────────────────────

function ThinkingState({ status, lang }: { status: string; lang: Lang }) {
  const label = status
    ? status
    : lang === "ar"
    ? "جارٍ التحليل…"
    : "Réflexion en cours…";
  return (
    <span className="text-[13px] text-grey-400 italic animate-pulse">
      {label}
    </span>
  );
}

// ── Composer ───────────────────────────────────────────────────────────────

function Composer({
  lang, value, onChange, onKeyDown, onSend, textareaRef, disabled,
  themes, selectedTheme, onThemeChange,
}: {
  lang: Lang;
  value: string;
  onChange: (e: React.ChangeEvent<HTMLTextAreaElement>) => void;
  onKeyDown: (e: React.KeyboardEvent<HTMLTextAreaElement>) => void;
  onSend: () => void;
  textareaRef: React.RefObject<HTMLTextAreaElement | null>;
  disabled: boolean;
  themes: string[];
  selectedTheme: string | null;
  onThemeChange: (t: string | null) => void;
}) {
  const isAr = lang === "ar";
  return (
    <div className="relative z-10 max-w-[800px] mx-auto w-full px-7 pt-4 pb-6">
      <div className="flex flex-col gap-1 bg-white border border-navy-900/10 rounded-3xl px-3.5 py-2.5 shadow-[0_4px_16px_rgba(0,0,0,0.2)] transition-all focus-within:border-navy-700">
        <textarea
          ref={textareaRef as unknown as React.Ref<HTMLTextAreaElement>}
          value={value}
          onChange={onChange}
          onKeyDown={onKeyDown}
          placeholder={isAr ? "اطرح سؤالك حول الضرائب…" : "Posez votre question sur les impôts…"}
          rows={1}
          disabled={disabled}
          className="flex-1 bg-transparent border-0 outline-none focus-visible:shadow-none resize-none text-[15px] leading-[1.5] text-navy-900 placeholder-grey-400 py-1 px-1 max-h-[160px] min-h-[24px]"
          dir="auto"
        />
        <div className="flex items-end justify-between gap-2">
          <ThemeFilter lang={lang} themes={themes} selected={selectedTheme} onChange={onThemeChange} />
          <button
            onClick={onSend}
            disabled={disabled || !value.trim()}
            aria-label={isAr ? "إرسال" : "Envoyer"}
            className="w-[38px] h-[38px] rounded-full bg-navy-700 hover:bg-navy-600 active:scale-95 text-white flex items-center justify-center transition-all disabled:bg-grey-200 disabled:text-grey-400 disabled:cursor-not-allowed flex-shrink-0"
          >
            <ArrowUp size={16} strokeWidth={2.5} />
          </button>
        </div>
      </div>
      <p className="text-center text-[11px] text-white/55 mt-2.5 leading-relaxed">
        {isAr
          ? "هذه الأداة تجريبية — تحقق دائماً من الإجابات مع خبير في المركز الدولي للصواب الجبائي (CIFD)"
          : "Outil expérimental — vérifiez toujours les réponses avec un expert de la CIFD"}
      </p>
    </div>
  );
}

// ── Theme filter ───────────────────────────────────────────────────────────
// Opens upward — the composer sits at the bottom of the viewport, so a
// downward dropdown would risk being clipped by the window edge.

function ThemeFilter({
  lang, themes, selected, onChange,
}: {
  lang: Lang;
  themes: string[];
  selected: string | null;
  onChange: (t: string | null) => void;
}) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  const isAr = lang === "ar";

  useEffect(() => {
    function onClickOutside(e: MouseEvent) {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false);
    }
    document.addEventListener("mousedown", onClickOutside);
    return () => document.removeEventListener("mousedown", onClickOutside);
  }, []);

  if (themes.length === 0) return <div />;

  return (
    <div className="relative" ref={ref}>
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        className={clsx(
          "flex items-center gap-1.5 pl-2.5 pr-2 py-1.5 rounded-full border text-[12.5px] font-semibold transition-colors",
          selected
            ? "bg-navy-050 border-navy-300 text-navy-800"
            : "bg-transparent border-navy-900/12 text-grey-500 hover:border-navy-900/25 hover:text-grey-700"
        )}
      >
        <SlidersHorizontal size={12} />
        <span className="max-w-[140px] truncate">
          {selected ?? (isAr ? "تصفية" : "Filtres")}
        </span>
        <ChevronDown size={12} className={clsx("transition-transform", open && "rotate-180")} />
      </button>

      {open && (
        <div
          className={clsx(
            "absolute bottom-[calc(100%+8px)] w-56 max-h-[280px] overflow-y-auto bg-white border border-navy-900/10 rounded-xl shadow-3 py-1.5 z-20",
            isAr ? "right-0" : "left-0"
          )}
        >
          <button
            onClick={() => { onChange(null); setOpen(false); }}
            className="w-full flex items-center justify-between px-4 py-2.5 text-[13px] text-navy-800 hover:bg-navy-050 transition-colors"
          >
            {isAr ? "كل المواضيع" : "Tous les thèmes"}
            {!selected && <Check size={13} className="text-navy-700" />}
          </button>
          <div className="border-t border-navy-900/[0.06] my-1" />
          {themes.map((t) => (
            <button
              key={t}
              onClick={() => { onChange(t); setOpen(false); }}
              className="w-full flex items-center justify-between px-4 py-2.5 text-[13px] text-navy-800 hover:bg-navy-050 transition-colors"
            >
              <span className="truncate">{t}</span>
              {selected === t && <Check size={13} className="text-navy-700 flex-shrink-0" />}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

// ── PDF panel ──────────────────────────────────────────────────────────────

function PdfPanel({
  url, name, lang, onClose,
}: {
  url: string;
  name: string;
  lang: Lang;
  onClose: () => void;
}) {
  const isAr = lang === "ar";

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") onClose(); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  return (
    <>
      {/* Backdrop */}
      <div
        className="fixed inset-0 z-40 bg-navy-900/60 backdrop-blur-[3px]"
        onClick={onClose}
        aria-hidden="true"
      />

      {/* Centered modal wrapper */}
      <div
        className="fixed inset-0 z-50 flex items-center justify-center p-5 pointer-events-none"
        aria-modal="true"
        role="dialog"
        aria-label={name}
      >
        <div
          className="pointer-events-auto w-full max-w-[1100px] h-[88vh] bg-white rounded-2xl shadow-[0_24px_80px_rgba(0,0,0,0.35)] flex flex-col overflow-hidden"
          style={{ animation: "pdfModalIn 0.22s cubic-bezier(0.34,1.56,0.64,1) both" }}
          onClick={(e) => e.stopPropagation()}
        >
          {/* Header — light band with DGI column mark */}
          <div className={clsx(
            "flex items-center gap-3 px-5 py-3 bg-paper border-b border-navy-900/10 flex-shrink-0",
            isAr && "flex-row-reverse"
          )}>
            <ColumnNavy size={28} />
            <div className="w-px h-5 bg-navy-900/10 flex-shrink-0" />
            <FileText size={13} className="text-gold-700 flex-shrink-0" strokeWidth={2} />
            <span
              className="text-[13px] font-semibold text-navy-900 truncate flex-1 min-w-0"
              dir="auto"
              title={name}
            >
              {name}
            </span>
            <a
              href={url}
              download={name}
              title={isAr ? "تحميل" : "Télécharger le PDF"}
              className="flex-shrink-0 w-8 h-8 rounded-lg flex items-center justify-center text-grey-500 hover:text-navy-700 hover:bg-navy-100 transition-colors"
            >
              <Download size={15} strokeWidth={2} />
            </a>
            <button
              onClick={onClose}
              title={isAr ? "إغلاق" : "Fermer"}
              className="flex-shrink-0 w-8 h-8 rounded-lg flex items-center justify-center text-grey-500 hover:text-navy-700 hover:bg-navy-100 transition-colors"
            >
              <X size={15} strokeWidth={2} />
            </button>
          </div>

          {/* PDF viewer */}
          <iframe
            src={url}
            title={name}
            className="flex-1 w-full border-0 bg-grey-100"
          />
        </div>
      </div>

      <style>{`
        @keyframes pdfModalIn {
          from { transform: scale(0.96) translateY(8px); opacity: 0; }
          to   { transform: scale(1)    translateY(0);   opacity: 1; }
        }
      `}</style>
    </>
  );
}
