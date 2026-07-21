// Experimental: Puter.js in-browser LLM client (https://developer.puter.com).
// Runs entirely client-side — no backend/API key involved. Used only when the
// user flips the "Kimi K2 (Puter)" toggle in the chat UI; the default Groq
// path in generation/llm_client.py is completely unaffected by this file.

const PUTER_SCRIPT_SRC = "https://js.puter.com/v2/";
const PUTER_MODEL = "moonshotai/kimi-k2";

// eslint-disable-next-line @typescript-eslint/no-explicit-any
type PuterGlobal = { ai: { chat: (input: any, options?: any) => Promise<any> } };

declare global {
  interface Window {
    puter?: PuterGlobal;
  }
}

let loadPromise: Promise<PuterGlobal> | null = null;

function loadPuter(): Promise<PuterGlobal> {
  if (typeof window === "undefined") {
    return Promise.reject(new Error("Puter ne peut être utilisé que dans le navigateur"));
  }
  if (window.puter) return Promise.resolve(window.puter);
  if (loadPromise) return loadPromise;

  loadPromise = new Promise((resolve, reject) => {
    const existing = document.querySelector(`script[src="${PUTER_SCRIPT_SRC}"]`);
    const script = existing instanceof HTMLScriptElement ? existing : document.createElement("script");
    script.src = PUTER_SCRIPT_SRC;
    script.onload = () => {
      if (window.puter) resolve(window.puter);
      else reject(new Error("Puter.js chargé mais indisponible sur window.puter"));
    };
    script.onerror = () => reject(new Error("Échec du chargement de Puter.js"));
    if (!existing) document.head.appendChild(script);
  });

  return loadPromise;
}

/** Streams the answer token-by-token via Puter's Kimi K2 model. */
export async function* askPuterStream(prompt: string, systemPrompt: string): AsyncGenerator<string> {
  const puter = await loadPuter();
  const response = await puter.ai.chat(
    [
      { role: "system", content: systemPrompt },
      { role: "user", content: prompt },
    ],
    { model: PUTER_MODEL, stream: true }
  );

  // Non-streaming fallback if Puter returns a plain response instead of an async iterator.
  if (!response || typeof response[Symbol.asyncIterator] !== "function") {
    const text = typeof response === "string" ? response : response?.message?.content ?? String(response ?? "");
    yield text;
    return;
  }

  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  for await (const part of response as AsyncIterable<any>) {
    const delta = typeof part === "string" ? part : part?.text ?? "";
    if (delta) yield delta;
  }
}
