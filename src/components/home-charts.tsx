"use client";

import { useState } from "react";
import { Area, AreaChart, CartesianGrid, Cell, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis, type TooltipContentProps } from "recharts";

/** Tiny trend line under each KPI. */
export function Sparkline({ data, color, id }: { data: { month: string; v: number }[]; color: string; id: string }) {
  return (
    <ResponsiveContainer width="100%" height="100%">
      <AreaChart data={data} margin={{ top: 4, right: 0, bottom: 0, left: 0 }}>
        <defs>
          <linearGradient id={`sp-${id}`} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor={color} stopOpacity={0.28} />
            <stop offset="100%" stopColor={color} stopOpacity={0} />
          </linearGradient>
        </defs>
        <YAxis hide domain={["dataMin", "dataMax"]} />
        <Tooltip
          cursor={false}
          content={({ active, payload }) =>
            active && payload?.length ? (
              <div className="rounded-md border border-line bg-white px-2 py-1 text-[11px] shadow">
                {payload[0].payload.month}: <b>{Number(payload[0].value).toLocaleString("en-IN")}</b>
              </div>
            ) : null
          }
        />
        <Area type="monotone" dataKey="v" stroke={color} strokeWidth={2} fill={`url(#sp-${id})`} dot={false} isAnimationActive={false} />
      </AreaChart>
    </ResponsiveContainer>
  );
}

function RateTip({ active, payload }: Partial<TooltipContentProps<number, string>>) {
  if (!active || !payload?.length) return null;
  return (
    <div className="rounded-xl border border-line bg-white px-3 py-2 shadow-lg">
      <div className="text-base font-semibold text-ink">{payload[0].value}%</div>
      <div className="text-[11px] text-slate-600">Transition Rate · {payload[0].payload.month}</div>
    </div>
  );
}

/** Impact Analytics: monthly transition rate with 6M / 1Y / All range toggle. */
export function ImpactChart({ data }: { data: { month: string; v: number }[] }) {
  const [range, setRange] = useState<"6M" | "1Y" | "All">("6M");
  const shown = range === "All" ? data : data.slice(range === "6M" ? -6 : -12);
  return (
    <div>
      <div className="absolute top-4 right-5 flex gap-1.5">
        {(["6M", "1Y", "All"] as const).map((r) => (
          <button key={r} onClick={() => setRange(r)}
            className={`rounded-full px-3.5 py-1 text-xs font-semibold transition ${range === r ? "bg-brand-700 text-white" : "bg-slate-100 text-slate-600 hover:bg-slate-200"}`}>
            {r}
          </button>
        ))}
      </div>
      <div className="h-[190px]">
        <ResponsiveContainer width="100%" height="100%">
          <AreaChart data={shown} margin={{ top: 10, right: 12, bottom: 0, left: -18 }}>
            <defs>
              <linearGradient id="impact" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="#1f8a48" stopOpacity={0.22} />
                <stop offset="100%" stopColor="#1f8a48" stopOpacity={0.02} />
              </linearGradient>
            </defs>
            <CartesianGrid stroke="#eef1ee" />
            <XAxis dataKey="month" tick={{ fontSize: 11, fill: "#6b7280" }} axisLine={false} tickLine={false} interval="preserveStartEnd" minTickGap={24} />
            <YAxis tick={{ fontSize: 11, fill: "#6b7280" }} axisLine={false} tickLine={false} domain={[0, 100]} unit="%" />
            <Tooltip content={<RateTip />} cursor={{ stroke: "#9ca3af", strokeDasharray: "3 3" }} />
            <Area type="monotone" dataKey="v" name="Transition rate" stroke="#10703b" strokeWidth={2.2} fill="url(#impact)"
              dot={{ r: 3.5, fill: "#10703b", stroke: "#fff", strokeWidth: 1.5 }} activeDot={{ r: 5, stroke: "#fff", strokeWidth: 2 }} />
          </AreaChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}

export const SHARE_COLORS = ["#1f8a48", "#7fb2ec", "#f4b23f", "#8b6fe0", "#ee7fac"];

/** Program-wise share of enrollments. */
export function ProgramDonut({ data }: { data: { name: string; pct: number }[] }) {
  return (
    <ResponsiveContainer width="100%" height="100%">
      <PieChart>
        <Pie data={data} dataKey="pct" nameKey="name" innerRadius="30%" outerRadius="100%" startAngle={90} endAngle={-270} stroke="#fff" strokeWidth={3} isAnimationActive={false}>
          {data.map((_, i) => <Cell key={i} fill={SHARE_COLORS[i] ?? "#b4b4b4"} />)}
        </Pie>
        <Tooltip
          content={({ active, payload }) =>
            active && payload?.length ? (
              <div className="rounded-md border border-line bg-white px-2 py-1 text-xs shadow">{payload[0].name}: <b>{payload[0].value}%</b></div>
            ) : null
          }
        />
      </PieChart>
    </ResponsiveContainer>
  );
}
