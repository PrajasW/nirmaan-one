import { AppShell } from "@/components/app-shell";
import { Assistant } from "@/components/assistant";
import { requireUser } from "@/lib/session";
import { findMatches, getEligible, getHome } from "@/lib/data";
import { can, ROLE_LABEL } from "@/lib/rbac";

export const dynamic = "force-dynamic";

export default async function AppLayout({ children }: { children: React.ReactNode }) {
  const user = await requireUser();
  const canReview = can(user, "records:merge");
  const [eligible, home, matches] = await Promise.all([getEligible(), getHome(), canReview ? findMatches() : Promise.resolve([])]);
  return (
    <>
      <AppShell
        user={{ name: user.name, email: user.email, roleLabel: ROLE_LABEL[user.role] }}
        alerts={home.alerts}
        referrals={new Set(eligible.map((e) => `${e.beneficiary_id}-${e.to_id}`)).size}
        matches={matches.length}
        canReviewMatches={canReview}
      >
        {children}
      </AppShell>
      <Assistant userName={user.name} />
    </>
  );
}
