import { CheckCircle2, Info, TriangleAlert } from "lucide-react";

export type Alert = { kind: "warn" | "info" | "ok"; n: number; text: string; at: string | null; href: string };

export function timeAgo(d: string | null) {
  if (!d) return "";
  const s = Math.max(1, Math.round((Date.now() - new Date(d).getTime()) / 1000));
  if (s < 3600) return `${Math.max(1, Math.round(s / 60))}m ago`;
  if (s < 86400) return `${Math.round(s / 3600)}h ago`;
  if (s < 86400 * 30) return `${Math.round(s / 86400)}d ago`;
  return `${Math.round(s / (86400 * 30))}mo ago`;
}

export const ALERT_ICON = {
  warn: <TriangleAlert size={15} className="text-white" />,
  info: <Info size={15} className="text-white" />,
  ok: <CheckCircle2 size={15} className="text-white" />,
};
export const ALERT_BG = { warn: "bg-amber-400", info: "bg-blue-500", ok: "bg-brand-600" };

