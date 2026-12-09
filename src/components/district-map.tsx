"use client";

/**
 * District map of Telangana: Nirmaan's districts shaded by a metric, with a marker per district.
 * A React/SVG port of the Plotly `district_map` (choropleth + Scattergeo markers):
 *  - 2016 district outlines are shaded by the metric; newer Nirmaan districts inside an old
 *    outline are added up (rates are combined as Σnumerator / Σdenominator, not averaged);
 *  - outlines with no Nirmaan district are drawn in a neutral fill;
 *  - each Nirmaan district has its own marker + label with its exact numbers;
 *  - `suppressBelow` shows small counts as "<n" (aggregate-only roles).
 * No map tiles are used, so the map works offline.
 */
import Link from "next/link";
import { useMemo, useRef, useState } from "react";
import { geoMercator, geoPath } from "d3-geo";
import type { Feature, FeatureCollection, MultiPolygon, Polygon } from "geojson";
import { ArrowRight, ChevronRight, MapPin, X } from "lucide-react";
import geo from "@/data/telangana_districts.json";
import { LABEL_POS } from "@/lib/districts";

export type MapDistrict = {
  id: string; name: string; geoRegion: string; lat: number; lon: number;
  beneficiaries: number; active: number; completed: number; closed: number; placed: number; eligible: number;
};

type Metric = { key: string; label: string; value?: keyof MapDistrict; rateOf?: [keyof MapDistrict, keyof MapDistrict] };
const METRICS: Metric[] = [
  { key: "beneficiaries", label: "Beneficiaries", value: "beneficiaries" },
  { key: "active", label: "Active enrollments", value: "active" },
  { key: "placed", label: "Placed in jobs", value: "placed" },
  { key: "eligible", label: "Awaiting next stage", value: "eligible" },
  { key: "completion", label: "Completion rate", rateOf: ["completed", "closed"] },
];

const TEAL_RAMP: [number, string][] = [[0, "#a3cbd6"], [0.25, "#7fb0c1"], [0.5, "#5B91A3"], [0.75, "#3f6d86"], [1, "#2F4A63"]];
const EMPTY_FILL = "#e9eef1";
const INK = "#1b1f1d";
const W = 640;
const H = 600;

const FC = geo as unknown as FeatureCollection<Polygon | MultiPolygon, { name: string }>;

function hex(c: string) {
  return [1, 3, 5].map((i) => parseInt(c.slice(i, i + 2), 16));
}
function rampColor(t: number) {
  const x = Math.max(0, Math.min(1, t));
  for (let i = 1; i < TEAL_RAMP.length; i++) {
    const [p1, c1] = TEAL_RAMP[i];
    const [p0, c0] = TEAL_RAMP[i - 1];
    if (x <= p1) {
      const f = (x - p0) / (p1 - p0);
      const a = hex(c0);
      const b = hex(c1);
      return `rgb(${a.map((v, k) => Math.round(v + (b[k] - v) * f)).join(",")})`;
    }
  }
  return TEAL_RAMP[TEAL_RAMP.length - 1][1];
}

/** Pixel offset + anchor for Plotly-style text positions. */
function labelOffset(pos: string | undefined): { dx: number; dy: number; anchor: "start" | "middle" | "end" } {
  switch (pos) {
    case "bottom right": return { dx: 8, dy: 16, anchor: "start" };
    case "top right": return { dx: 8, dy: -9, anchor: "start" };
    case "middle left": return { dx: -10, dy: 4, anchor: "end" };
    case "top left": return { dx: -8, dy: -9, anchor: "end" };
    case "bottom center": return { dx: 0, dy: 19, anchor: "middle" };
    default: return { dx: 0, dy: -11, anchor: "middle" };
  }
}

function niceTicks(max: number, isRate: boolean) {
  if (isRate) return [0, 0.25, 0.5, 0.75, 1].filter((t) => t <= max + 1e-9);
  const step = [1, 2, 5, 10, 20, 25, 50, 100, 200, 250, 500, 1000].find((s) => max / s <= 4) ?? Math.ceil(max / 4);
  const out: number[] = [];
  for (let v = 0; v <= max + 1e-9; v += step) out.push(v);
  return out;
}

export function DistrictMap({ districts, outside, suppressBelow }: {
  districts: MapDistrict[];
  outside: { district: string; beneficiaries: number }[];
  suppressBelow?: number;
}) {
  const [metricKey, setMetricKey] = useState("beneficiaries");
  const [selected, setSelected] = useState<string | null>(null);
  const [tip, setTip] = useState<{ x: number; y: number; html: React.ReactNode } | null>(null);
  const boxRef = useRef<HTMLDivElement>(null);
  const metric = METRICS.find((m) => m.key === metricKey)!;
  const isRate = !!metric.rateOf;

  const fmtCount = (v: number) => (suppressBelow && Number.isInteger(v) && v >= 0 && v < suppressBelow ? `<${suppressBelow}` : v.toLocaleString("en-IN"));
  const fmtRate = (v: number | null) => (v == null ? "—" : `${Math.round(v * 100)}%`);
  const valueOf = (d: MapDistrict): number | null =>
    metric.rateOf ? ((d[metric.rateOf[1]] as number) > 0 ? (d[metric.rateOf[0]] as number) / (d[metric.rateOf[1]] as number) : null) : (d[metric.value!] as number);
  const show = (v: number | null) => (v == null ? "—" : isRate ? fmtRate(v) : fmtCount(v));

  const { paths, regionVal, members, zmax, projection } = useMemo(() => {
    const projection = geoMercator().fitExtent([[16, 16], [W - 16, H - 16]], FC);
    const path = geoPath(projection);
    const members = new Map<string, MapDistrict[]>();
    for (const d of districts) members.set(d.geoRegion, [...(members.get(d.geoRegion) ?? []), d]);
    const regionVal = new Map<string, number>();
    for (const [region, ds] of members) {
      if (metric.rateOf) {
        const num = ds.reduce((s, d) => s + (d[metric.rateOf![0]] as number), 0);
        const den = ds.reduce((s, d) => s + (d[metric.rateOf![1]] as number), 0);
        if (den > 0) regionVal.set(region, num / den);
      } else {
        regionVal.set(region, ds.reduce((s, d) => s + (d[metric.value!] as number), 0));
      }
    }
    const vals = [...regionVal.values()];
    const zmax = isRate ? 1 : Math.max(1, ...vals);
    const paths = FC.features.map((f: Feature<Polygon | MultiPolygon, { name: string }>) => ({ name: f.properties.name, d: path(f) ?? "" }));
    return { paths, regionVal, members, zmax, projection };
  }, [districts, metric, isRate]);

  const selDistrict = districts.find((d) => d.id === selected) ?? null;
  const selRegion = selDistrict?.geoRegion;

  const move = (e: React.MouseEvent, html: React.ReactNode) => {
    const r = boxRef.current!.getBoundingClientRect();
    setTip({ x: e.clientX - r.left, y: e.clientY - r.top, html });
  };

  const ranked = [...districts].sort((a, b) => (valueOf(b) ?? -1) - (valueOf(a) ?? -1));
  const rankedMax = Math.max(1e-9, ...ranked.map((d) => valueOf(d) ?? 0));
  const ticks = niceTicks(zmax, isRate);

  // Selected region outline is drawn last so its dark stroke sits on top.
  const ordered = [...paths].sort((a, b) => Number(a.name === selRegion) - Number(b.name === selRegion));

  return (
    <div className="grid gap-5 xl:grid-cols-[1.55fr_1fr]">
      <section className="card p-5">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 className="text-[17px] font-semibold">Where Nirmaan works</h2>
            <p className="text-[13px] text-muted">Telangana districts shaded by {metric.label.toLowerCase()}</p>
          </div>
          <div className="flex flex-wrap gap-1.5" role="radiogroup" aria-label="Metric">
            {METRICS.map((m) => (
              <button key={m.key} role="radio" aria-checked={m.key === metricKey} onClick={() => setMetricKey(m.key)}
                className={`rounded-full px-3 py-1 text-xs font-medium transition ${m.key === metricKey ? "bg-[#2F4A63] text-white" : "bg-slate-100 text-slate-600 hover:bg-slate-200"}`}>
                {m.label}
              </button>
            ))}
          </div>
        </div>

        <div ref={boxRef} className="relative mx-auto mt-2 max-w-[620px]" onMouseLeave={() => setTip(null)}>
          <svg viewBox={`0 0 ${W} ${H}`} className="h-auto w-full select-none" role="img" aria-label={`Map of Telangana districts shaded by ${metric.label}`}>
            {ordered.map(({ name, d }) => {
              const v = regionVal.get(name);
              const covered = v != null;
              const isSel = name === selRegion;
              const who = (members.get(name) ?? []).map((m) => m.name).join(" + ");
              return (
                <path key={name} d={d}
                  fill={covered ? rampColor(v! / zmax) : EMPTY_FILL}
                  stroke={isSel ? "#131B2B" : "#ffffff"} strokeWidth={isSel ? 3 : 1.5} strokeLinejoin="round"
                  className={covered ? "cursor-pointer transition-[filter] hover:brightness-95" : ""}
                  onClick={() => covered && setSelected((s) => (members.get(name)?.some((m) => m.id === s) ? null : members.get(name)![0].id))}
                  onMouseMove={(e) => move(e, covered ? (
                    <><b>{name}</b> <span className="text-slate-500">(2016 boundary)</span><br />Nirmaan districts: {who}<br />{metric.label}: <b>{show(v!)}</b></>
                  ) : (<><b>{name}</b><br />No Nirmaan district here yet</>))}
                />
              );
            })}

            {districts.filter((d) => valueOf(d) != null || !isRate).map((d) => {
              const [x, y] = projection([d.lon, d.lat]) ?? [0, 0];
              const isSel = d.id === selected;
              const o = labelOffset(LABEL_POS[d.id]);
              return (
                <g key={d.id} className="cursor-pointer" onClick={() => setSelected((s) => (s === d.id ? null : d.id))}
                  onMouseMove={(e) => move(e, (
                    <><b>{d.name}</b><br />{metric.label}: <b>{show(valueOf(d))}</b>
                      <br />Beneficiaries: {fmtCount(d.beneficiaries)}<br />Active: {fmtCount(d.active)}
                      <br />Placed: {fmtCount(d.placed)}<br />Completion: {fmtRate(d.closed ? d.completed / d.closed : null)}</>
                  ))}>
                  <circle cx={x} cy={y} r={14} fill="transparent" />
                  <circle cx={x} cy={y} r={isSel ? 7.5 : 4.5} fill={isSel ? "#131B2B" : "#ffffff"} stroke={isSel ? "#CFEAE0" : "#131B2B"} strokeWidth={isSel ? 3 : 2} />
                  <text x={x + o.dx} y={y + o.dy} textAnchor={o.anchor} fontSize={12.5} fill={INK}
                    stroke="#fff" strokeWidth={3.5} strokeLinejoin="round" paintOrder="stroke" className="pointer-events-none">
                    <tspan fontWeight={600}>{d.name}</tspan> {show(valueOf(d))}
                  </text>
                </g>
              );
            })}
          </svg>

          {tip && (
            <div className="pointer-events-none absolute z-10 max-w-[260px] rounded-lg border border-[#d8e2e7] bg-white px-3 py-2 text-xs leading-relaxed text-ink shadow-lg"
              style={{ left: Math.min(tip.x + 14, (boxRef.current?.clientWidth ?? 600) - 250), top: tip.y + 14 }}>
              {tip.html}
            </div>
          )}
        </div>

        {/* Horizontal colour scale */}
        <div className="mx-auto mt-1 w-1/2 min-w-[220px]">
          <div className="mb-1 text-center text-[11px] text-slate-600">{metric.label}</div>
          <div className="h-2.5 rounded-sm" style={{ background: `linear-gradient(to right, ${TEAL_RAMP.map(([p, c]) => `${c} ${p * 100}%`).join(", ")})` }} />
          <div className="relative mt-1 h-4 text-[10px] text-slate-500">
            {ticks.map((t) => (
              <span key={t} className="absolute -translate-x-1/2" style={{ left: `${(t / zmax) * 100}%` }}>
                {isRate ? `${Math.round(t * 100)}%` : t.toLocaleString("en-IN")}
              </span>
            ))}
          </div>
        </div>

        <details className="group mt-4 rounded-xl border border-line">
          <summary className="flex cursor-pointer list-none items-center gap-2 px-4 py-2.5 text-sm text-slate-700">
            <ChevronRight size={15} className="transition group-open:rotate-90" /> Table view
          </summary>
          <div className="overflow-x-auto border-t border-line">
            <table className="w-full text-sm">
              <thead className="bg-slate-50/60">
                <tr>
                  <th className="th">District</th><th className="th">2016 outline</th><th className="th text-right">Beneficiaries</th>
                  <th className="th text-right">Active</th><th className="th text-right">Placed</th><th className="th text-right">Awaiting next stage</th><th className="th text-right">Completion</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {districts.map((d) => (
                  <tr key={d.id}>
                    <td className="td font-medium">{d.name}</td><td className="td text-muted">{d.geoRegion}</td>
                    <td className="td text-right tabular-nums">{fmtCount(d.beneficiaries)}</td><td className="td text-right tabular-nums">{fmtCount(d.active)}</td>
                    <td className="td text-right tabular-nums">{fmtCount(d.placed)}</td><td className="td text-right tabular-nums">{fmtCount(d.eligible)}</td>
                    <td className="td text-right tabular-nums">{fmtRate(d.closed ? d.completed / d.closed : null)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </details>
      </section>

      <aside className="flex flex-col gap-5">
        {selDistrict ? (
          <section className="card p-5">
            <div className="flex items-start justify-between">
              <div>
                <h2 className="flex items-center gap-2 text-[17px] font-semibold"><MapPin size={18} className="text-[#2F4A63]" /> {selDistrict.name}</h2>
                <p className="text-[13px] text-muted">
                  {selDistrict.geoRegion === selDistrict.name ? "District" : `Inside the 2016 ${selDistrict.geoRegion} outline`}
                </p>
              </div>
              <button onClick={() => setSelected(null)} className="rounded-md p-1 text-slate-400 hover:bg-slate-100" aria-label="Clear selection"><X size={16} /></button>
            </div>
            <dl className="mt-4 grid grid-cols-2 gap-3">
              {[
                ["Beneficiaries", fmtCount(selDistrict.beneficiaries)],
                ["Active enrollments", fmtCount(selDistrict.active)],
                ["Completed", fmtCount(selDistrict.completed)],
                ["Placed in jobs", fmtCount(selDistrict.placed)],
                ["Completion rate", fmtRate(selDistrict.closed ? selDistrict.completed / selDistrict.closed : null)],
                ["Awaiting next stage", fmtCount(selDistrict.eligible)],
              ].map(([k, v]) => (
                <div key={k} className="rounded-xl bg-slate-50 px-3 py-2.5">
                  <dt className="text-[11px] text-muted">{k}</dt>
                  <dd className="text-lg font-semibold tabular-nums">{v}</dd>
                </div>
              ))}
            </dl>
            <Link href={`/beneficiaries?q=${encodeURIComponent(selDistrict.name)}`} className="mt-4 flex items-center justify-between rounded-xl border border-line px-4 py-2.5 text-sm font-medium hover:border-brand-300 hover:bg-brand-50">
              View beneficiaries in {selDistrict.name} <ArrowRight size={15} />
            </Link>
          </section>
        ) : null}

        <section className="card p-5">
          <h2 className="text-[17px] font-semibold">Districts by {metric.label.toLowerCase()}</h2>
          <p className="mb-4 text-[13px] text-muted">Click a district to focus it on the map</p>
          <ul className="space-y-3.5">
            {ranked.map((d) => {
              const v = valueOf(d);
              return (
                <li key={d.id}>
                  <button onClick={() => setSelected((s) => (s === d.id ? null : d.id))} className="w-full text-left">
                    <div className="flex items-baseline justify-between text-[13px]">
                      <span className={`font-semibold ${d.id === selected ? "text-[#2F4A63] underline" : ""}`}>{d.name}</span>
                      <span className="text-slate-600 tabular-nums">{show(v)}</span>
                    </div>
                    <div className="mt-1.5 h-1.5 overflow-hidden rounded-full bg-slate-100">
                      <div className="h-full rounded-full" style={{ width: `${((v ?? 0) / rankedMax) * 100}%`, background: d.id === selected ? "#131B2B" : "#3f6d86" }} />
                    </div>
                  </button>
                </li>
              );
            })}
          </ul>
        </section>

        {outside.length > 0 && (
          <section className="card p-5">
            <h2 className="text-[15px] font-semibold">Outside Telangana</h2>
            <p className="mb-3 text-[12px] text-muted">Not shown on the map</p>
            <ul className="space-y-1.5 text-[13px]">
              {outside.map((o) => (
                <li key={o.district} className="flex justify-between">
                  <Link href={`/beneficiaries?q=${encodeURIComponent(o.district)}`} className="hover:text-brand-700">{o.district}</Link>
                  <span className="text-slate-600 tabular-nums">{fmtCount(o.beneficiaries)}</span>
                </li>
              ))}
            </ul>
          </section>
        )}
        <p className="px-1 text-[11px] leading-relaxed text-slate-400">
          Boundaries: Telangana districts (2016) from gggodhwani/telangana_boundaries, MIT licence. Medchal-Malkajgiri and Sangareddy are counted inside their 2016 outlines (Rangareddy, Medak).
        </p>
      </aside>
    </div>
  );
}
