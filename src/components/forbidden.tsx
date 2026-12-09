import Link from "next/link";
import { ShieldAlert } from "lucide-react";

export function Forbidden({ what = "this page" }: { what?: string }) {
  return (
    <div className="card mx-auto mt-10 max-w-md p-8 text-center">
      <ShieldAlert className="mx-auto text-amber-600" size={32} />
      <h1 className="mt-3 text-lg font-semibold">Access restricted</h1>
      <p className="mt-1 text-sm text-muted">Your role doesn&apos;t allow access to {what}. Ask an administrator if you need it.</p>
      <Link href="/" className="btn-secondary mt-5">Back to dashboard</Link>
    </div>
  );
}
