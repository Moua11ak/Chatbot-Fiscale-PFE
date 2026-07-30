import { NextRequest, NextResponse } from "next/server";

export const dynamic = "force-dynamic";

export async function POST(req: NextRequest) {
  const formData = await req.formData();

  // Forward the auth cookie so FastAPI can verify the admin token
  const adminToken = req.cookies.get("admin_token")?.value;
  const cookieHeader = adminToken ? `admin_token=${adminToken}` : "";

  const controller = new AbortController();
  const timeoutId = setTimeout(() => controller.abort(), 300_000); // 5 min for heavy PDFs

  try {
    const backendUrl = process.env.BACKEND_URL ?? "http://localhost:8003";
    const res = await fetch(`${backendUrl}/api/ingest`, {
      method: "POST",
      body: formData,
      headers: cookieHeader ? { Cookie: cookieHeader } : {},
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
