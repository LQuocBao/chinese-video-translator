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
  const contentType = request.headers.get("content-type");
  if (contentType) headers.set("content-type", contentType);
  if (token) headers.set("x-app-token", token);
  const ifMatch = request.headers.get("if-match");
  if (ifMatch) headers.set("if-match", ifMatch);
  const idemKey = request.headers.get("idempotency-key");
  if (idemKey) headers.set("idempotency-key", idemKey);

  const method = request.method;
  const body = method === "GET" || method === "HEAD" ? undefined : await request.text();

  try {
    const upstream = await fetch(targetUrl, {
      method,
      headers,
      body,
      cache: "no-store",
    });
    const text = await upstream.text();
    return new NextResponse(text, {
      status: upstream.status,
      headers: {
        "content-type": upstream.headers.get("content-type") ?? "application/json",
      },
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
