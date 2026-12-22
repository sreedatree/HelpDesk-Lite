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
  const isTicketExport = resource === "tickets/export.xlsx";
  if (request.method === "GET" && (resource === "tickets" || isTicketExport)) {
    const keys = isTicketExport ? ["status", "overdue_only", "q", "priority", "team_id", "category_id", "requester_id", "assignee_id", "updated_from", "updated_to", "sort"] : ["page", "page_size", "status", "overdue_only", "q", "priority", "team_id", "category_id", "requester_id", "assignee_id", "updated_from", "updated_to", "sort"];
    for (const key of keys) {
      const value = request.nextUrl.searchParams.get(key);
      if (value !== null) upstream.searchParams.set(key, value);
    }
  }
  if (request.method === "GET" && (resource.endsWith("/audit") || resource.endsWith("/comments") || resource.endsWith("/internal-notes"))) {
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
      signal: AbortSignal.any([request.signal, AbortSignal.timeout(isTicketExport ? 30_000 : 5_000)]),
    });
    if (isTicketExport && response.ok) {
      const headers = new Headers({ "Cache-Control": "no-store" });
      for (const key of ["Content-Type", "Content-Disposition"]) {
        const value = response.headers.get(key);
        if (value) headers.set(key, value);
      }
      return new NextResponse(response.body, { status: response.status, headers });
    }
    return NextResponse.json(await response.json(), {
      status: response.status,
      headers: { "Cache-Control": "no-store" },
    });
  } catch {
    return NextResponse.json({ detail: "The local API is unavailable." }, { status: 503 });
  }
}
