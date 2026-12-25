import "server-only";

import { NextRequest, NextResponse } from "next/server";

export async function forwardLocalRequest(request: NextRequest, resource: "tickets" | "categories" | "me" | "deadline-reminders" | "deadline-reminders/check" | "deadline-escalations" | `tickets/${string}` | "admin/accounts" | `admin/accounts/${string}` | "admin/teams" | `admin/teams/${string}` | "admin/categories" | `admin/categories/${string}`) {
  if (process.env.NODE_ENV !== "development") {
    return NextResponse.json({ detail: "Not found." }, { status: 404 });
  }

  const authorization = request.headers.get("authorization");
  if (!authorization?.startsWith("Bearer ")) {
    return NextResponse.json({ detail: "Sign-in required." }, { status: 401 });
  }

  const mode = process.env.HELPDESK_AUTH_MODE ?? "disabled";
  if (mode !== "disabled" && mode !== "entra") return NextResponse.json({ detail: "Authentication configuration unavailable." }, { status: 503 });
  // Separate loopback listener prevents forwarding Entra tokens to the demo API.
  const port = mode === "entra" ? 8002 : 8001;
  const upstream = new URL(`http://127.0.0.1:${port}/api/v1/${resource}`);
  const isTicketExport = resource === "tickets/export.xlsx";
  const isAttachmentUpload = request.method === "POST" && resource.endsWith("/attachments");
  const isAttachmentDownload = resource.endsWith("/download") && resource.includes("/attachments/");
  if (isAttachmentUpload) {
    for (const key of ["request_id", "file_name"]) {
      const value = request.nextUrl.searchParams.get(key);
      if (value !== null) upstream.searchParams.set(key, value);
    }
  }
  if (request.method === "GET" && (resource === "tickets" || isTicketExport)) {
    const keys = isTicketExport ? ["status", "overdue_only", "q", "priority", "team_id", "category_id", "requester_id", "assignee_id", "updated_from", "updated_to", "sort"] : ["page", "page_size", "status", "overdue_only", "q", "priority", "team_id", "category_id", "requester_id", "assignee_id", "updated_from", "updated_to", "sort"];
    for (const key of keys) {
      const value = request.nextUrl.searchParams.get(key);
      if (value !== null) upstream.searchParams.set(key, value);
    }
  }
  if (request.method === "GET" && (resource === "admin/accounts" || resource === "admin/teams" || resource === "admin/categories")) {
    for (const key of ["page", "q"]) {
      const value = request.nextUrl.searchParams.get(key);
      if (value !== null) upstream.searchParams.set(key, value);
    }
  }
  if (request.method === "GET" && (resource === "tickets/archived" || resource.endsWith("/members") || resource.endsWith("/audit") || resource.endsWith("/comments") || resource.endsWith("/internal-notes") || resource.endsWith("/attachments"))) {
    const page = request.nextUrl.searchParams.get("page");
    if (page !== null) upstream.searchParams.set("page", page);
  }
  try {
    let body: string | ArrayBuffer | undefined;
    if (isAttachmentUpload) {
      if (request.headers.get("content-type") !== "application/octet-stream") {
        return NextResponse.json({ detail: "Send a binary file." }, { status: 415 });
      }
      const reader = request.body?.getReader();
      const chunks: Uint8Array[] = [];
      let length = 0;
      if (reader) {
        while (true) {
          const { done, value } = await reader.read();
          if (done) break;
          length += value.byteLength;
          if (length > 5 * 1024 * 1024) {
            await reader.cancel();
            return NextResponse.json({ detail: "Files must be 5 MiB or smaller." }, { status: 413 });
          }
          chunks.push(value);
        }
      }
      const bytes = new Uint8Array(length);
      let offset = 0;
      for (const chunk of chunks) { bytes.set(chunk, offset); offset += chunk.byteLength; }
      body = bytes.buffer;
    } else if (request.method === "POST" || request.method === "PATCH") {
      body = await request.text();
    }
    const response = await fetch(upstream, {
      method: request.method,
      body,
      headers: body === undefined ? { authorization } : { authorization, "Content-Type": isAttachmentUpload ? "application/octet-stream" : "application/json" },
      cache: "no-store",
      redirect: "error",
      signal: AbortSignal.any([request.signal, AbortSignal.timeout(isTicketExport || isAttachmentUpload || isAttachmentDownload ? 30_000 : 5_000)]),
    });
    if ((isTicketExport || isAttachmentDownload) && response.ok) {
      const headers = new Headers({ "Cache-Control": "no-store" });
      for (const key of ["Content-Type", "Content-Disposition", "X-Content-Type-Options"]) {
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
