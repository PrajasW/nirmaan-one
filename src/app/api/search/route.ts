import { getCurrentUser } from "@/lib/session";
import { can } from "@/lib/rbac";
import { quickSearch } from "@/lib/data";

export async function GET(req: Request) {
  const user = await getCurrentUser();
  if (!user) return Response.json([], { status: 401 });
  if (!can(user, "search:use")) return Response.json([], { status: 403 });
  const q = new URL(req.url).searchParams.get("q") ?? "";
  return Response.json(await quickSearch(q));
}
