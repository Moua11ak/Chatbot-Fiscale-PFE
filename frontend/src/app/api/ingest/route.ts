import { NextRequest, NextResponse } from "next/server";

export const dynamic = "force-dynamic";

export async function POST(req: NextRequest) {
  const formData = await req.formData();

  const controller = new AbortController();
  const timeoutId = setTimeout(() => controller.abort(), 300_000); // 5 min for heavy PDFs

  try {
    const res = await fetch("http://localhost:8003/api/ingest", {
      method: "POST",
      body: formData,
      signal: controller.signal,
    });

    clearTimeout(timeoutId);
    const data = await res.json().catch(() => ({}));

    if (!res.ok) {
      return NextResponse.json(data, { status: res.status });
    }
    return NextResponse.json(data);
  } catch (err) {
    clearTimeout(timeoutId);
    if (err instanceof Error && err.name === "AbortError") {
      return NextResponse.json(
        { detail: "Timeout — l'ingestion a pris trop de temps" },
        { status: 504 }
      );
    }
    return NextResponse.json(
      { detail: "Erreur de connexion au backend" },
      { status: 502 }
    );
  }
}
