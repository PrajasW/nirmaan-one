import { AppShell } from "@/components/app-shell";
import { Assistant } from "@/components/assistant";
import { requireUser } from "@/lib/session";
import { findMatches, getBeneficiaryByEmail, getEligible, getHome } from "@/lib/data";
import { can, ROLE_LABEL } from "@/lib/rbac";

export const dynamic = "force-dynamic";

export default async function AppLayout({ children }: { children: React.ReactNode }) {
  const user = await requireUser();
  const canReview = can(user, "records:merge");
  const canListBeneficiaries = can(user, "beneficiaries:list");
  const canWriteBeneficiary = can(user, "beneficiary:write");
  const canViewEligibility = can(user, "eligibility:view");
  const canSearch = can(user, "search:use");
  const canViewReports = can(user, "reports:view");
  const canManageUsers = can(user, "users:manage");

  const [eligible, home, matches, own] = await Promise.all([
    canViewEligibility ? getEligible() : Promise.resolve([]),
    getHome(),
    canReview ? findMatches() : Promise.resolve([]),
    !canListBeneficiaries ? getBeneficiaryByEmail(user.email) : Promise.resolve(null),
  ]);

  const scopedEligible =
    user.role === "program_manager" && user.programId
      ? eligible.filter((e) => e.to_id === user.programId)
      : eligible;

  const alerts = !canListBeneficiaries
    ? [
        ...(own?.eligible.length
          ? [{
              kind: "info" as const,
              n: own.eligible.length,
              text: `next-stage program available (${own.eligible[0].to_name})`,
              at: own.eligible[0].completed_at,
              href: `/beneficiaries/${own.b.id}`,
            }]
          : []),
        ...home.alerts.filter((a) => a.kind === "ok"),
      ]
    : user.role === "program_manager" && user.programId
      ? home.alerts.filter((a) => a.kind === "ok" || a.href.includes(`program=${user.programId}`))
      : home.alerts;

  return (
    <>
      <AppShell
        user={{ name: user.name, email: user.email, roleLabel: ROLE_LABEL[user.role] }}
        alerts={alerts}
        referrals={new Set(scopedEligible.map((e) => `${e.beneficiary_id}-${e.to_id}`)).size}
        matches={matches.length}
        canReviewMatches={canReview}
        canListBeneficiaries={canListBeneficiaries}
        canWriteBeneficiary={canWriteBeneficiary}
        canViewEligibility={canViewEligibility}
        canViewReports={canViewReports}
        canManageUsers={canManageUsers}
        canSearch={canSearch}
        myBeneficiaryId={own?.b.id ?? null}
      >
        {children}
      </AppShell>
      <Assistant key={user.id} userId={user.id} userName={user.name} userRole={user.role} />
    </>
  );
}
