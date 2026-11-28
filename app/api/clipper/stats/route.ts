import { NextResponse } from "next/server";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

export async function GET(request: Request) {
  const origin = request.headers.get("origin");
  if (origin) {
    try {
      if (new URL(origin).host !== new URL(request.url).host) {
        return NextResponse.json({ ok: false, error: "Origin tidak diizinkan." }, { status: 403 });
      }
    } catch {
      return NextResponse.json({ ok: false, error: "Origin tidak valid." }, { status: 403 });
    }
  }

  const base = process.env.CLIPPER_MASTER_URL?.trim().replace(/\/$/, "");
  const token = process.env.CLIPPER_API_TOKEN?.trim();
  if (!base || !token) {
    return NextResponse.json({ ok: false, error: "Master lokal belum dikonfigurasi." }, { status: 503, headers: { "Cache-Control": "no-store" } });
  }

  try {
    const upstream = await fetch(`${base}/stats`, {
      headers: { Authorization: `Bearer ${token}` },
      cache: "no-store",
      signal: AbortSignal.timeout(8000),
    });
    const data = await upstream.json().catch(() => ({}));
    return NextResponse.json(data, { status: upstream.status, headers: { "Cache-Control": "no-store" } });
  } catch {
    return NextResponse.json({ ok: false, error: "Master lokal belum merespons." }, { status: 502, headers: { "Cache-Control": "no-store" } });
  }
}
