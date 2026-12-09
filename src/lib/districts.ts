/**
 * Nirmaan's district master for Telangana (all 33 current districts).
 *
 * Boundaries are the 33 post-2019 Telangana districts in
 * src/data/telangana_districts.json (see telangana_districts.LICENSE).
 * Each district maps directly to its own GeoJSON polygon (`geoRegion: name`).
 */
export type District = { id: string; name: string; aliases: string[]; geoRegion: string; lat: number; lon: number };

export const DISTRICTS: District[] = [
  { id: "ADB", name: "Adilabad", aliases: ["adilabad dist"], geoRegion: "Adilabad", lat: 19.52, lon: 78.566 },
  { id: "BKG", name: "Bhadradri Kothagudem", aliases: ["bhadradri", "kothagudem", "bhadradri kothagudem dist"], geoRegion: "Bhadradri Kothagudem", lat: 17.688, lon: 80.71 },
  { id: "HNK", name: "Hanumakonda", aliases: ["hanamkonda", "warangal urban", "hanumakonda dist"], geoRegion: "Hanumakonda", lat: 18.025, lon: 79.479 },
  { id: "HYD", name: "Hyderabad", aliases: ["hyd", "hyderabad urban", "hyderabad dist", "hyderabad district"], geoRegion: "Hyderabad", lat: 17.394, lon: 78.471 },
  { id: "JGT", name: "Jagtial", aliases: ["jagitial", "jagtial dist"], geoRegion: "Jagtial", lat: 18.832, lon: 78.876 },
  { id: "JGN", name: "Jangaon", aliases: ["jangaon dist", "janagama"], geoRegion: "Jangaon", lat: 17.734, lon: 79.274 },
  { id: "JBP", name: "Jayashankar Bhupalapally", aliases: ["jayashankar", "bhupalapally", "bhupalpally"], geoRegion: "Jayashankar Bhupalapally", lat: 18.502, lon: 79.924 },
  { id: "JGD", name: "Jogulamba Gadwal", aliases: ["gadwal", "jogulamba", "jogulamba gadwal dist"], geoRegion: "Jogulamba Gadwal", lat: 16.072, lon: 77.781 },
  { id: "KMR", name: "Kamareddy", aliases: ["kamareddy dist"], geoRegion: "Kamareddy", lat: 18.324, lon: 78.062 },
  { id: "KNR", name: "Karimnagar", aliases: ["karimnagar dist", "karim nagar"], geoRegion: "Karimnagar", lat: 18.378, lon: 79.236 },
  { id: "KMM", name: "Khammam", aliases: ["khammam dist"], geoRegion: "Khammam", lat: 17.199, lon: 80.361 },
  { id: "KBA", name: "Kumuram Bheem Asifabad", aliases: ["komaram bheem", "komaram bheem asifabad", "kumuram bheem", "asifabad"], geoRegion: "Kumuram Bheem Asifabad", lat: 19.359, lon: 79.417 },
  { id: "MBD", name: "Mahabubabad", aliases: ["mahabubabad dist", "mahbubabad"], geoRegion: "Mahabubabad", lat: 17.668, lon: 79.983 },
  { id: "MBN", name: "Mahabubnagar", aliases: ["mahbubnagar", "mahaboobnagar", "mbnr"], geoRegion: "Mahabubnagar", lat: 16.758, lon: 77.99 },
  { id: "MNC", name: "Mancherial", aliases: ["mancherial dist"], geoRegion: "Mancherial", lat: 18.996, lon: 79.515 },
  { id: "MDK", name: "Medak", aliases: ["medak dist"], geoRegion: "Medak", lat: 17.955, lon: 78.26 },
  { id: "MDL", name: "Medchal-Malkajgiri", aliases: ["medchal", "malkajgiri", "medchal malkajgiri", "medchal dist"], geoRegion: "Medchal-Malkajgiri", lat: 17.543, lon: 78.558 },
  { id: "MLG", name: "Mulugu", aliases: ["mulugu dist"], geoRegion: "Mulugu", lat: 18.289, lon: 80.337 },
  { id: "NGK", name: "Nagarkurnool", aliases: ["nagarkurnool dist", "nagar kurnool"], geoRegion: "Nagarkurnool", lat: 16.388, lon: 78.588 },
  { id: "NLG", name: "Nalgonda", aliases: ["nalgonda dist", "nalgonda district"], geoRegion: "Nalgonda", lat: 16.876, lon: 79.193 },
  { id: "NRP", name: "Narayanpet", aliases: ["narayanpet dist"], geoRegion: "Narayanpet", lat: 16.644, lon: 77.581 },
  { id: "NRM", name: "Nirmal", aliases: ["nirmal dist"], geoRegion: "Nirmal", lat: 19.113, lon: 78.315 },
  { id: "NZB", name: "Nizamabad", aliases: ["nizamabad dist", "nizambad"], geoRegion: "Nizamabad", lat: 18.701, lon: 78.211 },
  { id: "PDP", name: "Peddapalli", aliases: ["peddapalli dist"], geoRegion: "Peddapalli", lat: 18.621, lon: 79.451 },
  { id: "RJS", name: "Rajanna Sircilla", aliases: ["sircilla", "rajanna", "rajanna sircilla dist"], geoRegion: "Rajanna Sircilla", lat: 18.416, lon: 78.761 },
  { id: "RRD", name: "Rangareddy", aliases: ["ranga reddy", "r r dist", "rr district", "r.r. district", "rangareddy dist", "r r district"], geoRegion: "Rangareddy", lat: 17.131, lon: 78.412 },
  { id: "SRD", name: "Sangareddy", aliases: ["sangareddy dist", "sanga reddy"], geoRegion: "Sangareddy", lat: 17.783, lon: 77.877 },
  { id: "SDP", name: "Siddipet", aliases: ["siddipet dist"], geoRegion: "Siddipet", lat: 18.01, lon: 78.849 },
  { id: "SRP", name: "Suryapet", aliases: ["suryapet dist"], geoRegion: "Suryapet", lat: 17.081, lon: 79.755 },
  { id: "VKB", name: "Vikarabad", aliases: ["vikarabad dist"], geoRegion: "Vikarabad", lat: 17.253, lon: 77.746 },
  { id: "WNP", name: "Wanaparthy", aliases: ["wanaparthy dist"], geoRegion: "Wanaparthy", lat: 16.295, lon: 78.037 },
  { id: "WGL", name: "Warangal", aliases: ["warangal rural", "warangal dist"], geoRegion: "Warangal", lat: 17.92, lon: 79.747 },
  { id: "YBG", name: "Yadadri Bhuvanagiri", aliases: ["yadadri", "bhuvanagiri", "bhongir", "yadadri bhongir"], geoRegion: "Yadadri Bhuvanagiri", lat: 17.452, lon: 78.981 },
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
  HYD: "bottom right", MDL: "top right", RRD: "bottom center", SRD: "top left", VKB: "middle left", YBG: "top right",
  HNK: "top left", WGL: "bottom right", MBN: "bottom center", NLG: "bottom center", KMM: "bottom center",
};
