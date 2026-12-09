"use client";

import {
  Area, AreaChart, Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis,
  type TooltipContentProps,
} from "recharts";

const AXIS = { fontSize: 11, fill: "#666666" };
const GRID = "#eceef2";

/* Ordered "lifecycle state" ramp: one blue hue light→dark, dropped in neutral gray. */
export const STATUS_SERIES = [
  { key: "completed", label: "Completed", color: "#1b64be" },
  { key: "in_progress", label: "In progress", color: "#519ced" },
  { key: "enrolled", label: "Enrolled", color: "#b6d5f8" },
  { key: "dropped", label: "Dropped", color: "#b4b4b4" },
] as const;

function Tip({ active, payload, label }: Partial<TooltipContentProps<number, string>>) {
  if (!active || !payload?.length) return null;
  const total = payload.reduce((s, p) => s + (Number(p.value) || 0), 0);
  return (
    <div className="rounded-lg border border-line bg-white px-3 py-2 text-xs shadow-lg">
      <div className="mb-1 font-semibold text-ink">{label}</div>
      {payload.map((p) => (
        <div key={String(p.dataKey)} className="flex items-center gap-2 py-0.5">
          <span className="size-2.5 rounded-sm" style={{ background: p.color }} />
          <span className="flex-1 text-slate-600">{p.name}</span>
          <span className="font-medium tabular-nums text-ink">{Number(p.value).toLocaleString("en-IN")}</span>
        </div>
      ))}
      {payload.length > 1 && (
        <div className="mt-1 flex justify-between border-t border-line pt-1 text-slate-600">
          <span>Total</span>
          <span className="font-medium tabular-nums text-ink">{total.toLocaleString("en-IN")}</span>
        </div>
      )}
    </div>
  );
}

function LegendRow({ items }: { items: { label: string; color: string }[] }) {
  return (
    <div className="mb-3 flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-600">
      {items.map((i) => (
        <span key={i.label} className="inline-flex items-center gap-1.5">
          <span className="size-2.5 rounded-sm" style={{ background: i.color }} />
          {i.label}
        </span>
      ))}
    </div>
  );
}

/** Enrollment status per program — horizontal stacked bars. */
export function ProgramStatusChart({ data }: { data: { code: string; name: string; enrolled: number; in_progress: number; completed: number; dropped: number }[] }) {
  return (
    <div>
      <LegendRow items={STATUS_SERIES.map((s) => ({ label: s.label, color: s.color }))} />
      <ResponsiveContainer width="100%" height={Math.max(180, data.length * 46)}>
        <BarChart data={data} layout="vertical" margin={{ left: 0, right: 16, top: 0, bottom: 0 }} barCategoryGap={10}>
          <CartesianGrid horizontal={false} stroke={GRID} />
          <XAxis type="number" tick={AXIS} axisLine={false} tickLine={false} allowDecimals={false} />
          <YAxis type="category" dataKey="name" tick={AXIS} axisLine={false} tickLine={false} width={150} />
          <Tooltip content={<Tip />} cursor={{ fill: "rgba(0,0,0,0.04)" }} />
          {STATUS_SERIES.map((s, i) => (
            <Bar key={s.key} dataKey={s.key} name={s.label} stackId="a" fill={s.color} stroke="#fff" strokeWidth={2}
              radius={i === STATUS_SERIES.length - 1 ? [0, 4, 4, 0] : 0} />
          ))}
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

/** Registrations and completions per month — same unit, one axis. */
export function TrendChart({ data }: { data: { month: string; registrations: number; completions: number }[] }) {
  const series = [
    { key: "registrations", label: "New registrations", color: "var(--series-1)" },
    { key: "completions", label: "Program completions", color: "var(--series-2)" },
  ];
  return (
    <div>
      <LegendRow items={series} />
      <ResponsiveContainer width="100%" height={240}>
        <AreaChart data={data} margin={{ left: -20, right: 8, top: 4, bottom: 0 }}>
          <defs>
            {series.map((s) => (
              <linearGradient key={s.key} id={`g-${s.key}`} x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor={s.color} stopOpacity={0.18} />
                <stop offset="100%" stopColor={s.color} stopOpacity={0} />
              </linearGradient>
            ))}
          </defs>
          <CartesianGrid vertical={false} stroke={GRID} />
          <XAxis dataKey="month" tick={AXIS} axisLine={false} tickLine={false} interval={2} />
          <YAxis tick={AXIS} axisLine={false} tickLine={false} allowDecimals={false} />
          <Tooltip content={<Tip />} cursor={{ stroke: "#999", strokeDasharray: "3 3" }} />
          {series.map((s) => (
            <Area key={s.key} type="monotone" dataKey={s.key} name={s.label} stroke={s.color} strokeWidth={2}
              fill={`url(#g-${s.key})`} dot={false} activeDot={{ r: 4, strokeWidth: 2, stroke: "#fff" }} />
          ))}
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}

/** Single-series horizontal bar (district, current stage…). */
export function SimpleBars({ data, color = "var(--series-1)", label, height }: {
  data: { name: string; n: number; color?: string }[]; color?: string; label: string; height?: number;
}) {
  return (
    <ResponsiveContainer width="100%" height={height ?? Math.max(160, data.length * 34)}>
      <BarChart data={data} layout="vertical" margin={{ left: 0, right: 24, top: 0, bottom: 0 }} barCategoryGap={8}>
        <XAxis type="number" hide allowDecimals={false} />
        <YAxis type="category" dataKey="name" tick={AXIS} axisLine={false} tickLine={false} width={150} />
        <Tooltip content={<Tip />} cursor={{ fill: "rgba(0,0,0,0.04)" }} />
        <Bar dataKey="n" name={label} fill={color} radius={[0, 4, 4, 0]}
          label={{ position: "right", fontSize: 11, fill: "#444" }}
          shape={(props: unknown) => {
            const p = props as { x: number; y: number; width: number; height: number; payload: { color?: string } };
            const r = Math.min(4, p.width / 2);
            const w = Math.max(0, p.width);
            return (
              <path
                d={`M${p.x},${p.y} h${w - r} q${r},0 ${r},${r} v${p.height - 2 * r} q0,${r} -${r},${r} h-${w - r} z`}
                fill={p.payload.color ?? color}
              />
            );
          }}
        />
      </BarChart>
    </ResponsiveContainer>
  );
}

/** Grouped bars: completions per year, one bar per program (colour = program). */
export function YearlyCompletions({ data, programs }: { data: Record<string, number | string>[]; programs: { code: string; color: string }[] }) {
  return (
    <div>
      <LegendRow items={programs.map((p) => ({ label: p.code, color: p.color }))} />
      <ResponsiveContainer width="100%" height={260}>
        <BarChart data={data} margin={{ left: -20, right: 8, top: 4, bottom: 0 }} barGap={2}>
          <CartesianGrid vertical={false} stroke={GRID} />
          <XAxis dataKey="year" tick={AXIS} axisLine={false} tickLine={false} />
          <YAxis tick={AXIS} axisLine={false} tickLine={false} allowDecimals={false} />
          <Tooltip content={<Tip />} cursor={{ fill: "rgba(0,0,0,0.04)" }} />
          {programs.map((p) => (
            <Bar key={p.code} dataKey={p.code} name={p.code} fill={p.color} radius={[4, 4, 0, 0]} maxBarSize={22} />
          ))}
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

/** Gender split per program — stacked bars. */
export function GenderChart({ data }: { data: { code: string; female: number; male: number; other: number }[] }) {
  const series = [
    { key: "female", label: "Female", color: "var(--series-7)" },
    { key: "male", label: "Male", color: "var(--series-3)" },
    { key: "other", label: "Other", color: "#b4b4b4" },
  ];
  return (
    <div>
      <LegendRow items={series} />
      <ResponsiveContainer width="100%" height={240}>
        <BarChart data={data} margin={{ left: -20, right: 8, top: 4, bottom: 0 }}>
          <CartesianGrid vertical={false} stroke={GRID} />
          <XAxis dataKey="code" tick={AXIS} axisLine={false} tickLine={false} />
          <YAxis tick={AXIS} axisLine={false} tickLine={false} allowDecimals={false} />
          <Tooltip content={<Tip />} cursor={{ fill: "rgba(0,0,0,0.04)" }} />
          {series.map((s, i) => (
            <Bar key={s.key} dataKey={s.key} name={s.label} stackId="g" fill={s.color} stroke="#fff" strokeWidth={2}
              radius={i === series.length - 1 ? [4, 4, 0, 0] : 0} maxBarSize={44} />
          ))}
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

