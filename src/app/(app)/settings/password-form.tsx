"use client";

import { useState } from "react";
import { authClient } from "@/lib/auth-client";

export function PasswordForm() {
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [pending, setPending] = useState(false);
  return (
    <form
      className="grid max-w-md gap-3"
      onSubmit={async (e) => {
        e.preventDefault();
        const f = new FormData(e.currentTarget);
        const next = String(f.get("next"));
        if (next !== String(f.get("confirm"))) return setMsg({ ok: false, text: "New passwords don't match." });
        setPending(true);
        const r = await authClient.changePassword({ currentPassword: String(f.get("current")), newPassword: next, revokeOtherSessions: true });
        setPending(false);
        if (r.error) setMsg({ ok: false, text: r.error.message ?? "Could not change password." });
        else {
          setMsg({ ok: true, text: "Password updated. Other sessions were signed out." });
          (e.target as HTMLFormElement).reset();
        }
      }}
    >
      <div><label className="label">Current password</label><input name="current" type="password" required className="input" /></div>
      <div><label className="label">New password</label><input name="next" type="password" minLength={8} required className="input" /></div>
      <div><label className="label">Confirm new password</label><input name="confirm" type="password" minLength={8} required className="input" /></div>
      {msg && <p className={`rounded-lg px-3 py-2 text-sm ${msg.ok ? "bg-brand-50 text-brand-800" : "bg-red-50 text-red-700"}`}>{msg.text}</p>}
      <div><button className="btn-primary" disabled={pending}>{pending ? "Saving…" : "Change password"}</button></div>
    </form>
  );
}
