import { NextRequest } from "next/server";
import { forwardLocalRequest } from "../../proxy";

export function GET(request: NextRequest) {
  return forwardLocalRequest(request, "me/preferences");
}
export function PATCH(request: NextRequest) {
  return forwardLocalRequest(request, "me/preferences");
}
