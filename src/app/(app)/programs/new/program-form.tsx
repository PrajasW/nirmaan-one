"use client";

import Link from "next/link";
import { useActionState } from "react";
import { createProgram, type ProgramState } from "@/app/actions";

export function ProgramForm() {
  const [state, action, pending] = useActionState<ProgramState, FormData>(createProgram, {});
  const e = state.errors ?? {};
  const err = (k: string) => e[k] && <p className="mt-1 text-xs text-red-600">{e[k]}</p>;
  return (
    <form action={action} className="card max-w-3xl space-y-4 p-6">
      <div className="grid gap-4 sm:grid-cols-3">
        <div><label className="label">Code *</label><input name="code" placeholder="e.g. DLP" className="input uppercase" />{err("code")}</div>
        <div className="sm:col-span-2"><label className="label">Name *</label><input name="name" placeholder="Digital Literacy Program" className="input" />{err("name")}</div>
        <div><label className="label">Category *</label><input name="category" placeholder="Skill Development" className="input" />{err("category")}</div>
        <div><label className="label">Lifecycle stage *</label><input type="number" name="stage" min={1} max={10} defaultValue={1} className="input" />{err("stage")}</div>
        <div><label className="label">Duration (weeks)</label><input type="number" name="durationWeeks" min={1} className="input" />{err("durationWeeks")}</div>
        <div><label className="label">Min age</label><input type="number" name="minAge" min={0} className="input" />{err("minAge")}</div>
        <div><label className="label">Max age</label><input type="number" name="maxAge" min={0} className="input" />{err("maxAge")}</div>
        <div><label className="label">Capacity</label><input type="number" name="capacity" min={1} className="input" />{err("capacity")}</div>
      </div>
      <div><label className="label">Description</label><textarea name="description" rows={3} className="input" /></div>
      <div className="flex justify-end gap-2">
        <Link href="/programs" className="btn-secondary">Cancel</Link>
        <button className="btn-primary" disabled={pending}>{pending ? "Creating…" : "Create program"}</button>
      </div>
    </form>
  );
}
