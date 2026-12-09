/**
 * Nirmaan's district master for Telangana.
 *
 * Boundaries are the 10 Telangana districts as drawn in 2016 (src/data/telangana_districts.json,
 * MIT licence — see telangana_districts.LICENSE). Nirmaan uses the newer districts, so
 * Medchal-Malkajgiri sits inside the old Rangareddy outline and Sangareddy inside old Medak:
 * shading adds those up, and each Nirmaan district keeps its own marker with its exact numbers.
 */
export type District = { id: string; name: string; aliases: string[]; geoRegion: string; lat: number; lon: number };

export const DISTRICTS: District[] = [
  { id: "HYD", name: "Hyderabad", aliases: ["hyd", "hyderabad urban", "hyderabad dist", "hyderabad district"], geoRegion: "Hyderabad", lat: 17.385, lon: 78.487 },
  { id: "RRD", name: "Rangareddy", aliases: ["ranga reddy", "r r dist", "rr district", "r.r. district", "rangareddy dist", "r r district"], geoRegion: "Rangareddy", lat: 17.25, lon: 78.25 },
  { id: "MDL", name: "Medchal-Malkajgiri", aliases: ["medchal", "malkajgiri", "medchal malkajgiri", "medchal dist"], geoRegion: "Rangareddy", lat: 17.55, lon: 78.56 },
  { id: "SRD", name: "Sangareddy", aliases: ["sangareddy dist", "sanga reddy"], geoRegion: "Medak", lat: 17.62, lon: 78.09 },
  { id: "WGL", name: "Warangal", aliases: ["warangal urban", "hanamkonda", "warangal dist"], geoRegion: "Warangal", lat: 17.97, lon: 79.59 },
  { id: "NLG", name: "Nalgonda", aliases: ["nalgonda dist", "nalgonda district"], geoRegion: "Nalgonda", lat: 17.05, lon: 79.27 },
  { id: "KMM", name: "Khammam", aliases: ["khammam dist"], geoRegion: "Khammam", lat: 17.25, lon: 80.15 },
  { id: "KNR", name: "Karimnagar", aliases: ["karimnagar dist", "karim nagar"], geoRegion: "Karimnagar", lat: 18.44, lon: 79.13 },
  { id: "MBN", name: "Mahabubnagar", aliases: ["mahbubnagar", "mahaboobnagar", "mbnr"], geoRegion: "Mahabubnagar", lat: 16.74, lon: 78.0 },
  { id: "NZB", name: "Nizamabad", aliases: ["nizamabad dist", "nizambad"], geoRegion: "Nizamabad", lat: 18.67, lon: 78.09 },
];

const norm = (s: string) => s.toLowerCase().replace(/[^a-z0-9.]+/g, " ").trim();
const INDEX = new Map<string, District>();
for (const d of DISTRICTS) for (const k of [d.name, d.id, ...d.aliases]) INDEX.set(norm(k), d);

/** Match a free-text district (as typed at registration) to the master, or null if outside Telangana. */
export function matchDistrict(raw: string): District | null {
  const n = norm(raw);
  return INDEX.get(n) ?? INDEX.get(n.replace(/\b(dist|district)\b/g, "").trim()) ?? null;
}

/** Label placement for the districts that crowd around Hyderabad. */
export const LABEL_POS: Record<string, "bottom right" | "top right" | "middle left" | "top left" | "bottom center" | "top center"> = {
  HYD: "bottom right", MDL: "top right", RRD: "middle left", SRD: "top left", MBN: "bottom center", NLG: "bottom center", KMM: "bottom center",
};
