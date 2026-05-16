"use client";

import { useState, useEffect, useRef } from "react";
import { useChat, type UIMessage } from "@ai-sdk/react";
import ReactMarkdown from "react-markdown";
import {
  ArrowUp, ChevronDown, ChevronRight, RotateCcw,
  Building2, Landmark, FileCheck, BadgePercent,
} from "lucide-react";
import clsx from "clsx";
import { getHealth } from "@/lib/api";
import type { ChunkInfo } from "@/lib/api";
import { LogoDGI } from "@/components/Logos";

// ── Helpers ────────────────────────────────────────────────────────────────

function getTextContent(msg: UIMessage): string {
  return msg.parts
    .filter((p): p is { type: "text"; text: string } => p.type === "text")
    .map((p) => p.text)
    .join("");
}

type ChunksData = { chunks: ChunkInfo[]; latency_retrieval_ms: number };
type MetaData   = { log_id: number; latency_generation_ms: number; provider: string; model: string };

function getDataPart<T>(msg: UIMessage, typeName: string): T | undefined {
  return (msg.parts as Array<{ type: string; data?: unknown }>)
    .find((p) => p.type === typeName)?.data as T | undefined;
}

// ── Chips ──────────────────────────────────────────────────────────────────

const CHIPS = [
  { icon: Building2,    label: "Ventes immobilières",  query: "Quels sont les droits d'enregistrement applicables aux ventes immobilières ?" },
  { icon: Landmark,     label: "Origine de propriété", query: "Qu'est-ce que l'origine de propriété et quel est le taux du droit complémentaire ?" },
  { icon: FileCheck,    label: "Promoteurs agréés",    query: "Quel est le régime pour les acquisitions auprès d'un promoteur immobilier agréé ?" },
  { icon: BadgePercent, label: "Exonérations",         query: "Quelles sont les exonérations prévues en matière de droits d'enregistrement ?" },
];

// ── Page ───────────────────────────────────────────────────────────────────

export default function ChatPage() {
  const [online, setOnline]                     = useState<boolean | null>(null);
  const [streamingStatus, setStreamingStatus]   = useState("");
  const [input, setInput]                       = useState("");

  const bottomRef   = useRef<HTMLDivElement>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  const { messages, status, sendMessage, setMessages } = useChat({
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    onData: (dataPart: any) => {
      if (dataPart.type === "data-status" && dataPart.data?.text) {
        setStreamingStatus(dataPart.data.text);
      }
    },
    onFinish: () => setStreamingStatus(""),
    onError: (e: Error) => console.error("Chat error:", e),
  });

  const isLoading = status === "submitted" || status === "streaming";
  const isEmpty   = messages.length === 0;

  useEffect(() => {
    getHealth().then((h) => setOnline(h.status === "ok")).catch(() => setOnline(false));
  }, []);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  function send(question?: string) {
    const q = (question ?? input).trim();
    if (!q || isLoading) return;
    sendMessage({ text: q });
    setInput("");
    if (textareaRef.current) textareaRef.current.style.height = "auto";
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

  return (
    <div className="flex flex-col flex-1 min-h-0">

      {/* Messages */}
      <div className="flex-1 overflow-y-auto">
        {isEmpty
          ? <Hero onChip={(q) => send(q)} />
          : (
            <div className="max-w-[680px] mx-auto px-4 py-10 space-y-10">
              {messages.map((m: UIMessage) => (
                <Bubble
                  key={m.id}
                  msg={m}
                  isStreaming={
                    isLoading &&
                    m.role === "assistant" &&
                    m.id === messages.filter((x: UIMessage) => x.role === "assistant").at(-1)?.id
                  }
                  streamingStatus={streamingStatus}
                />
              ))}
              <div ref={bottomRef} />
            </div>
          )
        }
      </div>

      {/* Input */}
      <div className="bg-[#F8F9FA] px-4 pt-3 pb-5">
        <div className="max-w-[680px] mx-auto space-y-2">
          <div className="bg-white rounded-2xl border border-gray-200 shadow-[0_2px_12px_rgba(0,0,0,0.06)] hover:shadow-[0_4px_20px_rgba(0,0,0,0.09)] focus-within:border-jibaya-300 focus-within:shadow-[0_4px_20px_rgba(26,102,204,0.12)] transition-all duration-200">
            <textarea
              ref={textareaRef}
              value={input}
              onChange={onInput}
              onKeyDown={onKey}
              placeholder="Posez votre question sur les droits d'enregistrement… أو اكتب سؤالك بالعربية"
              rows={1}
              disabled={isLoading}
              className="w-full resize-none bg-transparent text-[14px] text-gray-800 placeholder-gray-400 focus:outline-none disabled:opacity-50 px-5 pt-4 pb-3 leading-relaxed min-h-[52px] max-h-[160px] block"
            />
            <div className="flex items-center justify-between px-4 pb-3">
              <div className="flex items-center gap-2">
                <span className={clsx("w-1.5 h-1.5 rounded-full flex-shrink-0",
                  online === null ? "bg-gray-300 animate-pulse" :
                  online ? "bg-emerald-400" : "bg-red-400"
                )} />
                <span className="text-[11px] text-gray-400 font-medium select-none">
                  {online === null ? "Connexion…" : online ? "Corpus DGI · fr + ar" : "Hors ligne"}
                </span>
              </div>
              <div className="flex items-center gap-2">
                {messages.length > 0 && (
                  <button
                    onClick={() => setMessages([])}
                    title="Nouvelle session"
                    className="w-7 h-7 rounded-lg flex items-center justify-center text-gray-300 hover:text-gray-500 hover:bg-gray-100 transition-colors"
                  >
                    <RotateCcw size={12} />
                  </button>
                )}
                <button
                  onClick={() => send()}
                  disabled={isLoading || !input.trim()}
                  className="w-8 h-8 rounded-xl bg-jibaya-600 hover:bg-jibaya-500 disabled:bg-gray-100 disabled:text-gray-300 text-white flex items-center justify-center transition-all shadow-sm disabled:shadow-none"
                >
                  <ArrowUp size={15} />
                </button>
              </div>
            </div>
          </div>

          <p className="text-center text-[11px] text-gray-400 leading-relaxed">
            Les réponses sont générées à partir des textes officiels de la DGI.
            Vérifiez toujours les sources citées avant toute décision fiscale.
          </p>
        </div>
      </div>

    </div>
  );
}

// ── Hero ───────────────────────────────────────────────────────────────────

function Hero({ onChip }: { onChip: (q: string) => void }) {
  return (
    <div className="flex flex-col items-center justify-center min-h-[62vh] px-4 py-12 select-none">
      <div className="flex flex-col items-center mb-8">
        <div className="mb-5 drop-shadow-md">
          <LogoDGI size={68} />
        </div>
        <h2 className="font-display text-[2.1rem] font-bold text-jibaya-800 text-center leading-tight mb-2">
          Une question fiscale ?
        </h2>
        <p className="text-gray-500 text-[15px] text-center max-w-sm leading-relaxed">
          Je consulte les textes officiels de la DGI pour vous répondre instantanément.
        </p>
        <p className="text-gray-400 text-[13px] mt-1 text-center" dir="rtl">
          يمكنك طرح أسئلتك بالعربية أو الفرنسية
        </p>
      </div>

      <div className="grid grid-cols-2 gap-2.5 w-full max-w-md">
        {CHIPS.map(({ icon: Icon, label, query }) => (
          <button
            key={label}
            onClick={() => onChip(query)}
            className="flex items-center gap-3 px-4 py-3.5 bg-white border border-gray-200 rounded-xl text-left hover:border-jibaya-300 hover:bg-jibaya-50/50 hover:shadow-sm active:scale-[0.98] transition-all duration-150 group"
          >
            <span className="w-8 h-8 rounded-lg bg-jibaya-50 group-hover:bg-jibaya-100 flex items-center justify-center flex-shrink-0 transition-colors">
              <Icon size={15} className="text-jibaya-500" />
            </span>
            <span className="text-[13px] font-medium text-gray-700 group-hover:text-jibaya-700 leading-tight transition-colors">
              {label}
            </span>
          </button>
        ))}
      </div>
    </div>
  );
}

// ── Bubble ─────────────────────────────────────────────────────────────────

function Bubble({
  msg,
  isStreaming,
  streamingStatus,
}: {
  msg: UIMessage;
  isStreaming: boolean;
  streamingStatus: string;
}) {
  const isUser    = msg.role === "user";
  const textContent = getTextContent(msg);
  const isThinking  = isStreaming && !textContent;

  if (isUser) {
    return (
      <div className="flex justify-end">
        <div
          dir="auto"
          className="max-w-[85%] bg-jibaya-600 text-white text-[14px] leading-relaxed rounded-2xl rounded-tr-sm px-5 py-3.5 shadow-sm"
        >
          {textContent}
        </div>
      </div>
    );
  }

  const chunksData = getDataPart<ChunksData>(msg, "data-chunks");
  const metaData   = getDataPart<MetaData>(msg, "data-meta");

  return (
    <div className="flex flex-col gap-3">
      {/* Label */}
      <div className="flex items-center gap-2">
        <LogoDGI size={20} />
        <span className="text-[11px] font-semibold text-jibaya-600 tracking-widest uppercase">
          Assistant DGI
        </span>
      </div>

      {/* Answer card */}
      <div className="bg-white rounded-2xl rounded-tl-sm border border-gray-100 shadow-[0_1px_8px_rgba(0,0,0,0.05)] px-6 py-5">
        {isThinking
          ? <ThinkingState status={streamingStatus} />
          : (
            <div className="prose-answer text-[14px] leading-relaxed" dir="auto">
              <ReactMarkdown>{textContent}</ReactMarkdown>
            </div>
          )
        }
      </div>

      {/* Sources — appear as soon as retrieval data arrives */}
      {chunksData && (
        <div className="pl-1 flex flex-col gap-1.5">
          {metaData && (
            <p className="text-[11px] text-gray-400">
              {chunksData.latency_retrieval_ms.toFixed(0)} ms récupération
              &nbsp;·&nbsp;
              {metaData.latency_generation_ms.toFixed(0)} ms génération
            </p>
          )}
          {chunksData.chunks.length > 0 && <Sources chunks={chunksData.chunks} />}
        </div>
      )}
    </div>
  );
}

// ── Sources ────────────────────────────────────────────────────────────────

function Sources({ chunks }: { chunks: ChunkInfo[] }) {
  const [open, setOpen] = useState(false);

  return (
    <div>
      <button
        onClick={() => setOpen(!open)}
        className="flex items-center gap-1.5 text-[12px] font-medium text-jibaya-400 hover:text-jibaya-600 transition-colors"
      >
        {open ? <ChevronDown size={13} /> : <ChevronRight size={13} />}
        {chunks.length} source{chunks.length > 1 ? "s" : ""} consultée{chunks.length > 1 ? "s" : ""}
      </button>

      {open && (
        <div className="mt-2.5 space-y-2">
          {chunks.map((c, i) => {
            const score = c.rerank_score != null ? `rerank ${c.rerank_score.toFixed(3)}`
              : c.rrf_score != null ? `rrf ${c.rrf_score.toFixed(4)}`
              : `${(c.score ?? 0).toFixed(3)}`;
            return (
              <div key={i} className="bg-gray-50/80 border border-gray-100 rounded-xl px-4 py-3 space-y-1">
                <div className="flex items-center justify-between gap-3">
                  <span className="text-[12px] font-semibold text-jibaya-700 truncate">
                    {c.source_file.replace(".pdf", "")}
                  </span>
                  <div className="flex items-center gap-2 flex-shrink-0">
                    <span className="text-[11px] font-mono text-emerald-600">{score}</span>
                    {c.est_abroge && (
                      <span className="text-[10px] bg-red-50 text-red-500 border border-red-100 px-1.5 py-0.5 rounded-full font-semibold">
                        ABROGÉ
                      </span>
                    )}
                  </div>
                </div>
                <p className="text-[11px] text-gray-400 truncate">{c.context}</p>
                <p className="text-[12px] text-gray-600 leading-relaxed line-clamp-3">
                  {c.excerpt}{c.excerpt.length >= 200 ? "…" : ""}
                </p>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}

// ── ThinkingState ──────────────────────────────────────────────────────────

function ThinkingState({ status }: { status: string }) {
  return (
    <div className="flex items-center gap-3 py-1">
      <div className="flex gap-1.5 items-center">
        {[0, 1, 2].map((i) => (
          <span
            key={i}
            className="w-2 h-2 rounded-full bg-jibaya-200 animate-bounce"
            style={{ animationDelay: `${i * 0.15}s` }}
          />
        ))}
      </div>
      {status && (
        <span className="text-[12px] text-gray-400 animate-pulse">{status}</span>
      )}
    </div>
  );
}
