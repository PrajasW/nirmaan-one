import { getCurrentUser } from "@/lib/session";
import { quickSearch } from "@/lib/data";

export async function GET(req: Request) {
  if (!(await getCurrentUser())) return Response.json([], { status: 401 });
  const q = new URL(req.url).searchParams.get("q") ?? "";
  return Response.json(await quickSearch(q));
}
