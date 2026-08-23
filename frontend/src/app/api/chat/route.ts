export const dynamic = "force-dynamic";
export const maxDuration = 120;

type UIMessagePart = { type: string; text?: string };
type UIMessage = { role: string; parts?: UIMessagePart[]; content?: string };

function extractText(msg: UIMessage): string {
  // v6 format: parts array
  if (msg.parts) {
    return msg.parts
      .filter((p) => p.type === "text")
      .map((p) => p.text ?? "")
      .join("");
  }
  // fallback: plain content string
  return msg.content ?? "";
}

export async function POST(req: Request) {
  const { messages, theme } = await req.json() as { messages: UIMessage[]; theme?: string | null };

  const question = extractText(messages[messages.length - 1]);
  const history = messages.slice(-7, -1).map((m) => ({
    role: m.role,
    content: extractText(m),
  }));

  let upstream: Response;
  try {
    const backendUrl = process.env.BACKEND_URL ?? "http://localhost:8003";
    upstream = await fetch(`${backendUrl}/api/chat/stream`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Cookie: req.headers.get("cookie") ?? "",
      },
      body: JSON.stringify({ question, langue: null, theme: theme || null, top_k: 20, top_n: 15, history }),
      signal: AbortSignal.timeout(120_000),
    });
  } catch {
    return new Response(
      JSON.stringify({ error: "Erreur de connexion au backend" }),
      { status: 502, headers: { "Content-Type": "application/json" } }
    );
  }

  if (!upstream.ok) {
    const text = await upstream.text();
    return new Response(text, { status: upstream.status });
  }

  return new Response(upstream.body, {
    headers: {
      "Content-Type": "text/event-stream",
      "Cache-Control": "no-cache",
      "Connection": "keep-alive",
      "X-Accel-Buffering": "no",
      "x-vercel-ai-ui-message-stream": "v1",
    },
  });
}
