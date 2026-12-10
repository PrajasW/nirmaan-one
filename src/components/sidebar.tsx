"use client";

import Image from "next/image";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { BarChart3, Bot, Building2, FileSpreadsheet, GitCompareArrows, Home, Layers, Map as MapIcon, Send, Settings, ShieldCheck, Users, X } from "lucide-react";
import { Logo } from "./logo";

type Props = {
  open: boolean;
  onClose: () => void;
  referrals: number;
  matches: number;
  canReviewMatches: boolean;
  canListBeneficiaries: boolean;
  canWriteBeneficiary: boolean;
  canViewEligibility: boolean;
  canViewReports: boolean;
  canManageUsers: boolean;
  myBeneficiaryId: number | null;
};

export function Sidebar({ open, onClose, referrals, matches, canReviewMatches, canListBeneficiaries, canWriteBeneficiary, canViewEligibility, canViewReports, canManageUsers, myBeneficiaryId }: Props) {
  const path = usePathname();
  const NAV = [
    { href: "/", label: "Dashboard", icon: Home, match: (p: string) => p === "/" },
    ...(canListBeneficiaries
      ? [{ href: "/beneficiaries", label: "Beneficiaries", icon: Users, match: (p: string) => p.startsWith("/beneficiaries") && !p.startsWith("/beneficiaries/new") }]
      : myBeneficiaryId
        ? [{ href: `/beneficiaries/${myBeneficiaryId}`, label: "My Journey", icon: Users, match: (p: string) => p.startsWith("/beneficiaries") }]
        : []),
    ...(canWriteBeneficiary
      ? [{ href: "/beneficiaries/new?mode=import", label: "Import Excel / CSV", icon: FileSpreadsheet, match: (p: string) => p.startsWith("/beneficiaries/new") }]
      : []),
    { href: "/programs", label: "Programs", icon: Layers, match: (p: string) => p.startsWith("/programs") },
    ...(canViewEligibility
      ? [{ href: "/eligibility", label: "Referrals", icon: Send, match: (p: string) => p.startsWith("/eligibility"), badge: referrals, badgeTone: "green" }]
      : []),
    ...(canViewReports
      ? [{ href: "/reports", label: "Analytics", icon: BarChart3, match: (p: string) => p.startsWith("/reports") }]
      : [{ href: "/organization", label: "Organization", icon: Building2, match: (p: string) => p.startsWith("/organization") }]),
    { href: "/map", label: "District Map", icon: MapIcon, match: (p: string) => p.startsWith("/map") },
    ...(canReviewMatches
      ? [{ href: "/match-review", label: "Match Review", icon: GitCompareArrows, match: (p: string) => p.startsWith("/match-review"), badge: matches, badgeTone: "amber" }]
      : []),
    ...(canManageUsers
      ? [{ href: "/users", label: "Users & Roles", icon: ShieldCheck, match: (p: string) => p.startsWith("/users") }]
      : []),
    { href: "/settings", label: "Settings", icon: Settings, match: (p: string) => p.startsWith("/settings") },
  ];

  return (
    <>
      {open && <div className="fixed inset-0 z-40 bg-black/30 lg:hidden" onClick={onClose} />}
      <aside
        className={`fixed inset-y-0 left-0 z-50 flex w-[236px] flex-col overflow-hidden border-r border-line bg-white transition-transform lg:translate-x-0 ${
          open ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        <div className="flex items-start justify-between px-8 pt-6 pb-7">
          <Link href="/" onClick={onClose}><Logo stacked /></Link>
          <button className="mt-1 text-slate-500 lg:hidden" onClick={onClose} aria-label="Close menu"><X size={20} /></button>
        </div>

        <nav className="relative z-10 flex flex-col gap-1.5 px-3.5">
          {NAV.map(({ href, label, icon: Icon, match, ...rest }) => {
            const active = match(path);
            const badge = "badge" in rest ? (rest.badge as number) : 0;
            const tone = "badgeTone" in rest ? rest.badgeTone : "green";
            return (
              <Link
                key={href}
                href={href}
                prefetch
                onClick={onClose}
                className={`flex items-center gap-3.5 rounded-2xl px-4 py-3 text-[15px] transition ${
                  active ? "bg-brand-100 font-semibold text-brand-800" : "text-slate-700 hover:bg-slate-50"
                }`}
              >
                <Icon size={21} strokeWidth={1.7} className={active ? "text-brand-700" : "text-slate-500"} />
                <span className="flex-1">{label}</span>
                {badge > 0 && (
                  <span className={`grid h-5 min-w-5 place-items-center rounded-full px-1.5 text-[11px] font-semibold text-white ${tone === "amber" ? "bg-amber-400" : "bg-brand-600"}`}>
                    {badge}
                  </span>
                )}
              </Link>
            );
          })}
          <button
            onClick={() => { onClose(); window.dispatchEvent(new Event("open-assistant")); }}
            className="flex items-center gap-3.5 rounded-2xl px-4 py-3 text-left text-[15px] text-slate-700 transition hover:bg-slate-50"
          >
            <Bot size={21} strokeWidth={1.7} className="text-slate-500" />
            <span className="flex-1">Ask AI</span>
            <kbd className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] text-slate-500">Ctrl J</kbd>
          </button>
        </nav>

        <div className="pointer-events-none relative mt-auto -mb-1 min-h-[180px] flex-1">
          <Image src="/images/sidebar-art.png" alt="Educate. Empower. Transform." fill sizes="236px" className="object-cover object-top" />
        </div>
      </aside>
    </>
  );
}
