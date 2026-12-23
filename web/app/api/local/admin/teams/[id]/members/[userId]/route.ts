import { NextRequest, NextResponse } from "next/server";
import { forwardLocalRequest } from "../../../../../proxy";

export async function PATCH(request: NextRequest, { params }: { params: Promise<{ id: string; userId: string }> }) {
  const { id, userId } = await params;
  if (!/^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i.test(id) || !/^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i.test(userId)) return NextResponse.json({ detail: "Team or account unavailable." }, { status: 404 });
  return forwardLocalRequest(request, `admin/teams/${id}/members/${userId}`);
}
