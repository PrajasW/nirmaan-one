import { getDistrictStats } from "@/lib/data";
import { requireUser } from "@/lib/session";
import { DISTRICTS, matchDistrict } from "@/lib/districts";
import { DistrictMap, type MapDistrict } from "@/components/district-map";
import { PageHeader } from "@/components/ui";

export const metadata = { title: "District Map" };

export default async function MapPage() {
  const [user, rows] = await Promise.all([requireUser(), getDistrictStats()]);

  // Fold free-text district names onto the master (aliases), keep the rest as "outside Telangana".
  const byId = new Map<string, MapDistrict>();
  const outside = new Map<string, number>();
  for (const r of rows) {
    const d = matchDistrict(r.district);
    if (!d) {
      outside.set(r.district, (outside.get(r.district) ?? 0) + r.beneficiaries);
      continue;
    }
    const cur = byId.get(d.id) ?? { id: d.id, name: d.name, geoRegion: d.geoRegion, lat: d.lat, lon: d.lon, beneficiaries: 0, active: 0, completed: 0, closed: 0, placed: 0, eligible: 0 };
    for (const k of ["beneficiaries", "active", "completed", "closed", "placed", "eligible"] as const) cur[k] += r[k];
    byId.set(d.id, cur);
  }
  const districts = DISTRICTS.filter((d) => byId.has(d.id)).map((d) => byId.get(d.id)!);
  const inState = districts.reduce((s, d) => s + d.beneficiaries, 0);

  return (
    <>
      <PageHeader
        title="District Map"
        subtitle={`${inState.toLocaleString("en-IN")} beneficiaries across ${districts.length} Telangana districts. Hover for details, click a district to focus it.`}
      />
      <DistrictMap
        districts={districts}
        outside={[...outside.entries()].map(([district, beneficiaries]) => ({ district, beneficiaries })).sort((a, b) => b.beneficiaries - a.beneficiaries)}
        // Viewers get aggregate-only numbers: small counts are shown as "<5".
        suppressBelow={user.role === "viewer" ? 5 : undefined}
      />
    </>
  );
}
