"use client";

import { useState } from "react";
import { Sidebar } from "./sidebar";
import { Topbar, type Alert } from "./topbar";

export function AppShell({
  children, user, alerts, referrals, matches, canReviewMatches, canListBeneficiaries, canWriteBeneficiary, canViewEligibility, canViewReports, canManageUsers, canSearch, myBeneficiaryId,
}: {
  children: React.ReactNode;
  user: { name: string; email: string; roleLabel: string };
  alerts: Alert[];
  referrals: number;
  matches: number;
  canReviewMatches: boolean;
  canListBeneficiaries: boolean;
  canWriteBeneficiary: boolean;
  canViewEligibility: boolean;
  canViewReports: boolean;
  canManageUsers: boolean;
  canSearch: boolean;
  myBeneficiaryId: number | null;
}) {
  const [open, setOpen] = useState(false);
  return (
    <div className="min-h-screen">
      <Sidebar
        open={open}
        onClose={() => setOpen(false)}
        referrals={referrals}
        matches={matches}
        canReviewMatches={canReviewMatches}
        canListBeneficiaries={canListBeneficiaries}
        canWriteBeneficiary={canWriteBeneficiary}
        canViewEligibility={canViewEligibility}
        canViewReports={canViewReports}
        canManageUsers={canManageUsers}
        myBeneficiaryId={myBeneficiaryId}
      />
      <div className="lg:pl-[236px]">
        <Topbar user={user} alerts={alerts} canSearch={canSearch} onMenu={() => setOpen(true)} />
        <main className="mx-auto max-w-[1440px] px-4 pb-10 sm:px-6">{children}</main>
      </div>
    </div>
  );
}
