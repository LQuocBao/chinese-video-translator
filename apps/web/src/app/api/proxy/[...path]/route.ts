import { readFileSync } from "node:fs";
import path from "node:path";
import { NextRequest, NextResponse } from "next/server";

const API_BASE = (
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://127.0.0.1:8000/api/v1"
).replace(/\/$/, "");

function resolveLaunchToken(): string {
  if (process.env.APP_LAUNCH_TOKEN) {
    return process.env.APP_LAUNCH_TOKEN;
  }
  const dataRoot = process.env.DATA_ROOT_DIR ?? "C:/CVTData";
  const tokenPath = path.join(dataRoot, ".runtime", "api_token");
  try {
    return readFileSync(tokenPath, "utf-8").trim();
  } catch {
    return "";
  }
}

async function forward(
  request: NextRequest,
  context: { params: Promise<{ path: string[] }> },
): Promise<NextResponse> {
  const { path: segments } = await context.params;
  const targetUrl = new URL(`${API_BASE}/${segments.join("/")}`);
  request.nextUrl.searchParams.forEach((value, key) => {
    targetUrl.searchParams.append(key, value);
  });

  const token = resolveLaunchToken();
  const headers = new Headers();
  const forwardHeaders = ["content-type", "if-match", "idempotency-key", "range"];
  for (const h of forwardHeaders) {
    const val = request.headers.get(h);
    if (val) headers.set(h, val);
  }
  if (token) headers.set("x-app-token", token);

  const method = request.method;
  const body = method === "GET" || method === "HEAD" ? undefined : await request.arrayBuffer();

  try {
    const upstream = await fetch(targetUrl, {
      method,
      headers,
      body,
      cache: "no-store",
    });

    const respHeaders = new Headers();
    const passHeaders = [
      "content-type",
      "content-length",
      "content-range",
      "accept-ranges",
      "content-disposition",
    ];
    for (const h of passHeaders) {
      const val = upstream.headers.get(h);
      if (val) respHeaders.set(h, val);
    }

    return new NextResponse(upstream.body, {
      status: upstream.status,
      headers: respHeaders,
    });
  } catch {
    return NextResponse.json(
      {
        error: {
          code: "API_UNREACHABLE",
          message: "Could not reach local FastAPI server.",
          details: {},
        },
      },
      { status: 503 },
    );
  }
}

export const GET = forward;
export const POST = forward;
export const PATCH = forward;
export const DELETE = forward;
