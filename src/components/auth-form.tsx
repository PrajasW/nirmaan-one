"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { signIn, signUp } from "@/lib/auth-client";
import { Logo } from "./logo";

export function AuthForm({ mode }: { mode: "login" | "signup" }) {
  const router = useRouter();
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function onSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError(null);
    setPending(true);
    const f = new FormData(e.currentTarget);
    const email = String(f.get("email"));
    const password = String(f.get("password"));
    const res = mode === "login"
      ? await signIn.email({ email, password })
      : await signUp.email({ email, password, name: String(f.get("name")) });
    setPending(false);
    if (res.error) return setError(res.error.message ?? "Something went wrong");
    router.push("/");
    router.refresh();
  }

  return (
    <div className="grid min-h-screen lg:grid-cols-2">
      <div className="relative hidden flex-col justify-between overflow-hidden bg-brand-900 p-12 text-white lg:flex">
        <Logo light />
        <div className="relative z-10 max-w-md">
          <h1 className="text-4xl leading-tight font-semibold">Every beneficiary.<br />Every program.<br />One journey.</h1>
          <p className="mt-4 text-brand-100/80">
            Nirmaan One tracks individuals from School Adoption through Skill Development to Impact Hiring — and tells you who is ready for the next stage of support.
          </p>
          <div className="mt-10 flex items-center gap-2 text-xs">
            {["School Adoption", "Skill Development", "Impact Hiring"].map((s, i, a) => (
              <span key={s} className="flex items-center gap-2">
                <span className="rounded-full bg-white/10 px-3 py-1.5">{s}</span>
                {i < a.length - 1 && <span className="text-brand-200">→</span>}
              </span>
            ))}
          </div>
        </div>
        <p className="text-xs text-brand-100/60">© {new Date().getFullYear()} Nirmaan Organization</p>
        <div className="absolute -right-32 -bottom-32 size-96 rounded-full bg-brand-700/40" />
        <div className="absolute top-24 -right-16 size-48 rounded-full bg-brand-600/20" />
      </div>
      <div className="flex items-center justify-center p-6">
        <form onSubmit={onSubmit} className="w-full max-w-sm space-y-4">
          <div className="lg:hidden"><Logo /></div>
          <div>
            <h2 className="text-2xl font-semibold">{mode === "login" ? "Welcome back" : "Create your account"}</h2>
            <p className="mt-1 text-sm text-muted">{mode === "login" ? "Sign in to Nirmaan One" : "New accounts start as read-only Viewers until an administrator assigns a role."}</p>
          </div>
          {mode === "signup" && (
            <div><label className="label" htmlFor="name">Full name</label><input id="name" name="name" required className="input" /></div>
          )}
          <div><label className="label" htmlFor="email">Email</label><input id="email" name="email" type="email" required className="input" defaultValue={mode === "login" ? "admin@nirmaan.org" : ""} /></div>
          <div><label className="label" htmlFor="password">Password</label><input id="password" name="password" type="password" minLength={8} required className="input" /></div>
          {error && <p className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p>}
          <button className="btn-primary w-full" disabled={pending}>{pending ? "Please wait…" : mode === "login" ? "Sign in" : "Create account"}</button>
          {mode === "login" && (
            <div className="rounded-lg bg-slate-100 p-3 text-xs text-slate-600">
              <div className="mb-1.5 font-medium text-slate-700">Demo accounts (password <b>Nirmaan@123</b>) — click to fill:</div>
              <div className="grid grid-cols-2 gap-1.5">
                {[
                  ["admin@nirmaan.org", "Priya Sharma · Admin"],
                  ["manager@nirmaan.org", "Karthik Rao · Manager (SDP)"],
                  ["field@nirmaan.org", "Ananya Reddy · Field Officer"],
                  ["viewer@nirmaan.org", "Aarav Kumar · Beneficiary"],
                ].map(([email, role]) => (
                  <button key={email} type="button"
                    onClick={(e) => {
                      const f = (e.currentTarget as HTMLButtonElement).form!;
                      (f.elements.namedItem("email") as HTMLInputElement).value = email;
                      (f.elements.namedItem("password") as HTMLInputElement).value = "Nirmaan@123";
                    }}
                    className="rounded-md bg-white px-2 py-1.5 text-left hover:ring-1 hover:ring-brand-500">
                    <span className="block font-medium text-slate-800">{role}</span>
                    <span className="block truncate text-[11px]">{email}</span>
                  </button>
                ))}
              </div>
            </div>
          )}
          <p className="text-center text-sm text-muted">
            {mode === "login" ? <>New here? <Link href="/signup" className="font-medium text-brand-700">Create an account</Link></>
              : <>Already have an account? <Link href="/login" className="font-medium text-brand-700">Sign in</Link></>}
          </p>
        </form>
      </div>
    </div>
  );
}
