"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { Bell, ChevronDown, LogOut, Menu, Search, Settings, Sparkles } from "lucide-react";
import { ALERT_BG, ALERT_ICON, timeAgo, type Alert } from "./alert-style";
export type { Alert };
import { signOut } from "@/lib/auth-client";

type Hit = { id: number; uid: string; name: string; district: string; current: string | null };

function useOutside(ref: React.RefObject<HTMLElement | null>, close: () => void) {
  useEffect(() => {
    const h = (e: MouseEvent) => ref.current && !ref.current.contains(e.target as Node) && close();
    document.addEventListener("mousedown", h);
    return () => document.removeEventListener("mousedown", h);
  }, [ref, close]);
}

export function Topbar({ user, alerts, canSearch, onMenu }: {
  user: { name: string; email: string; roleLabel: string };
  alerts: Alert[];
  canSearch: boolean;
  onMenu: () => void;
}) {
  const router = useRouter();
  const [q, setQ] = useState("");
  const [hits, setHits] = useState<Hit[]>([]);
  const [sel, setSel] = useState(0);
  const [focused, setFocused] = useState(false);
  const [loading, setLoading] = useState(false);
  const [bell, setBell] = useState(false);
  const [menu, setMenu] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);
  const searchRef = useRef<HTMLDivElement>(null);
  const bellRef = useRef<HTMLDivElement>(null);
  const menuRef = useRef<HTMLDivElement>(null);
  useOutside(searchRef, () => setFocused(false));
  useOutside(bellRef, () => setBell(false));
  useOutside(menuRef, () => setMenu(false));

  const active = alerts.filter((a) => a.n > 0);

  // Ctrl/Cmd+K focuses search.
  useEffect(() => {
    if (!canSearch) return;
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        inputRef.current?.focus();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [canSearch]);

  // Debounced search, stale requests aborted.
  useEffect(() => {
    if (q.trim().length < 2) {
      setHits([]);
      return;
    }
    const ac = new AbortController();
    const t = setTimeout(async () => {
      setLoading(true);
      try {
        const r = await fetch(`/api/search?q=${encodeURIComponent(q)}`, { signal: ac.signal });
        if (r.ok) {
          setHits(await r.json());
          setSel(0);
        }
      } catch {}
      setLoading(false);
    }, 120);
    return () => {
      clearTimeout(t);
      ac.abort();
    };
  }, [q]);

  const go = (h: Hit) => {
    setFocused(false);
    setQ("");
    inputRef.current?.blur();
    router.push(`/beneficiaries/${h.id}`);
  };

  const initials = user.name.split(" ").map((p) => p[0]).slice(0, 2).join("").toUpperCase();
  const showResults = focused && q.trim().length >= 2;

  return (
    <header className="sticky z-30 flex items-center gap-3 bg-canvas/90 px-4 py-4 backdrop-blur sm:px-6 lg:px-6" style={{ top: "env(safe-area-inset-top, 0px)" }}>
      <button className="rounded-xl p-2 text-slate-600 hover:bg-white lg:hidden" onClick={onMenu} aria-label="Open menu">
        <Menu size={22} />
      </button>

      {canSearch ? (
      <div ref={searchRef} className="relative max-w-[760px] flex-1">
        <Search size={20} className="pointer-events-none absolute top-1/2 left-4 -translate-y-1/2 text-slate-400" />
        <input
          ref={inputRef}
          value={q}
          onChange={(e) => setQ(e.target.value)}
          onFocus={() => setFocused(true)}
          onKeyDown={(e) => {
            if (e.key === "Escape") { setFocused(false); inputRef.current?.blur(); }
            if (e.key === "ArrowDown") { e.preventDefault(); setSel((s) => Math.min(s + 1, hits.length - 1)); }
            if (e.key === "ArrowUp") { e.preventDefault(); setSel((s) => Math.max(s - 1, 0)); }
            if (e.key === "Enter" && hits[sel]) go(hits[sel]);
          }}
          placeholder="Search by name, phone or Nirmaan ID..."
          className="h-12 w-full rounded-full border border-line bg-white pr-16 pl-12 text-[15px] shadow-[0_1px_2px_rgba(16,24,40,0.04)] outline-none placeholder:text-slate-400 focus:border-brand-500 focus:ring-4 focus:ring-brand-100"
        />
        <kbd className="pointer-events-none absolute top-1/2 right-4 hidden -translate-y-1/2 rounded-md bg-slate-100 px-1.5 py-0.5 text-[10px] text-slate-500 sm:block">Ctrl K</kbd>
        {showResults && (
          <div className="absolute top-14 right-0 left-0 z-40 overflow-hidden rounded-2xl border border-line bg-white shadow-xl">
            <ul className="max-h-80 overflow-y-auto py-1">
              {hits.map((h, i) => (
                <li key={h.id}>
                  <button onMouseEnter={() => setSel(i)} onClick={() => go(h)}
                    className={`flex w-full items-center gap-3 px-4 py-2.5 text-left ${i === sel ? "bg-brand-50" : ""}`}>
                    <span className="grid size-9 place-items-center rounded-full bg-brand-100 text-xs font-semibold text-brand-800">
                      {h.name.split(" ").map((p) => p[0]).slice(0, 2).join("")}
                    </span>
                    <span className="min-w-0 flex-1">
                      <span className="block truncate text-sm font-medium">{h.name}</span>
                      <span className="block truncate text-xs text-muted">{h.uid} · {h.district}{h.current ? ` · ${h.current}` : ""}</span>
                    </span>
                  </button>
                </li>
              ))}
              {loading && !hits.length && <li className="px-4 py-4 text-sm text-muted">Searching…</li>}
              {!loading && !hits.length && <li className="px-4 py-4 text-sm text-muted">No beneficiaries found.</li>}
            </ul>
            <button
              onClick={() => { setFocused(false); window.dispatchEvent(new Event("open-assistant")); }}
              className="flex w-full items-center gap-2 border-t border-line px-4 py-3 text-left text-sm text-brand-700 hover:bg-brand-50"
            >
              <Sparkles size={15} /> Ask Nirmaan AI about &ldquo;{q}&rdquo;
            </button>
          </div>
        )}
      </div>
      ) : (
        <div className="flex items-center gap-2 rounded-full border border-line bg-white px-4 py-2 text-sm text-slate-600">
          <span className="size-2 rounded-full bg-brand-600" />
          <span>{user.roleLabel} View</span>
        </div>
      )}

      <div className="ml-auto flex items-center gap-2 sm:gap-4">
        <button
          onClick={() => window.dispatchEvent(new Event("open-assistant"))}
          className="hidden items-center gap-2 rounded-full bg-brand-700 px-4 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-brand-800 md:inline-flex"
          title="Ask Nirmaan AI (Ctrl+J)"
        >
          <Sparkles size={16} /> Ask AI
        </button>
        <div ref={bellRef} className="relative">
          <button onClick={() => setBell((b) => !b)} className="relative rounded-full p-2.5 text-slate-600 hover:bg-white" aria-label="Notifications">
            <Bell size={24} strokeWidth={1.7} />
            {active.length > 0 && (
              <span className="absolute top-1 right-1 grid size-[18px] place-items-center rounded-full bg-red-500 text-[10px] font-semibold text-white ring-2 ring-canvas">
                {active.length}
              </span>
            )}
          </button>
          {bell && (
            <div className="absolute right-0 mt-2 w-[340px] max-w-[calc(100vw-2rem)] overflow-hidden rounded-2xl border border-line bg-white shadow-xl">
              <div className="border-b border-line px-4 py-3 text-sm font-semibold">Notifications</div>
              {active.length ? active.map((a) => (
                <Link key={a.text} href={a.href} onClick={() => setBell(false)} className="flex items-start gap-3 px-4 py-3 hover:bg-slate-50">
                  <span className={`mt-0.5 grid size-6 shrink-0 place-items-center rounded-full ${ALERT_BG[a.kind]}`}>{ALERT_ICON[a.kind]}</span>
                  <span className="flex-1 text-sm">{a.n} {a.text}</span>
                  <span className="text-xs text-muted">{timeAgo(a.at)}</span>
                </Link>
              )) : <p className="px-4 py-6 text-center text-sm text-muted">You&apos;re all caught up.</p>}
            </div>
          )}
        </div>

        <span className="hidden h-8 w-px bg-line sm:block" />

        <div ref={menuRef} className="relative">
          <button onClick={() => setMenu((m) => !m)} className="flex items-center gap-2 rounded-full p-1 pr-2 hover:bg-white">
            <span className="grid size-11 place-items-center rounded-full bg-gradient-to-br from-brand-600 to-brand-800 text-sm font-semibold text-white ring-2 ring-white">
              {initials}
            </span>
            <ChevronDown size={18} className="text-slate-600" />
          </button>
          {menu && (
            <div className="absolute right-0 mt-2 w-64 overflow-hidden rounded-2xl border border-line bg-white shadow-xl">
              <div className="border-b border-line px-4 py-3">
                <div className="truncate text-sm font-semibold">{user.name}</div>
                <div className="truncate text-xs text-muted">{user.email}</div>
                <span className="mt-1.5 inline-block rounded-full bg-brand-100 px-2 py-0.5 text-[11px] font-medium text-brand-800">{user.roleLabel}</span>
              </div>
              <Link href="/settings" onClick={() => setMenu(false)} className="flex items-center gap-2.5 px-4 py-2.5 text-sm hover:bg-slate-50">
                <Settings size={16} className="text-slate-500" /> Settings
              </Link>
              <button
                onClick={async () => { await signOut(); router.push("/login"); router.refresh(); }}
                className="flex w-full items-center gap-2.5 px-4 py-2.5 text-left text-sm text-red-600 hover:bg-red-50"
              >
                <LogOut size={16} /> Sign out
              </button>
            </div>
          )}
        </div>
      </div>
    </header>
  );
}
