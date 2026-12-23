import { NextRequest } from "next/server";
import { forwardLocalRequest } from "../../../proxy";

export async function GET(request: NextRequest) {
  return forwardLocalRequest(request, "admin/categories/routing-teams");
}
