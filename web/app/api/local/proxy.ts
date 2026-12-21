import "server-only";

import { NextRequest, NextResponse } from "next/server";

export async function forwardLocalRequest(request: NextRequest, resource: "tickets" | "categories" | "me" | "deadline-reminders" | "deadline-reminders/check" | "deadline-escalations" | `tickets/${string}`) {
  if (process.env.NODE_ENV !== "development") {
    return NextResponse.json({ detail: "Not found." }, { status: 404 });
  }

  const authorization = request.headers.get("authorization");
  if (!authorization?.startsWith("Bearer ")) {
    return NextResponse.json({ detail: "Sign-in required." }, { status: 401 });
  }

  const upstream = new URL(`http://127.0.0.1:8001/api/v1/${resource}`);
  if (request.method === "GET" && resource === "tickets") {
    for (const key of ["page", "page_size", "status", "overdue_only"]) {
      const value = request.nextUrl.searchParams.get(key);
      if (value !== null) upstream.searchParams.set(key, value);
    }
  }
  if (request.method === "GET" && resource.endsWith("/audit")) {
    const page = request.nextUrl.searchParams.get("page");
    if (page !== null) upstream.searchParams.set("page", page);
  }
  try {
    const body = (request.method === "POST" || request.method === "PATCH") ? await request.text() : undefined;
    const response = await fetch(upstream, {
      method: request.method,
      body,
      headers: body === undefined ? { authorization } : { authorization, "Content-Type": "application/json" },
      cache: "no-store",
      redirect: "error",
      signal: AbortSignal.timeout(5000),
    });
    return NextResponse.json(await response.json(), {
      status: response.status,
      headers: { "Cache-Control": "no-store" },
    });
  } catch {
    return NextResponse.json({ detail: "The local API is unavailable." }, { status: 503 });
  }
}
