"use client";

import { useFormStatus } from "react-dom";
import { Loader2 } from "lucide-react";

/** Submit button that shows a spinner instantly while its form's server action runs. */
export function SubmitButton({ children, variant = "primary", className = "", pendingText, disabled }: {
  children: React.ReactNode; variant?: "primary" | "secondary"; className?: string; pendingText?: string; disabled?: boolean;
}) {
  const { pending } = useFormStatus();
  return (
    <button type="submit" disabled={pending || disabled} aria-busy={pending}
      className={`${variant === "primary" ? "btn-primary" : "btn-secondary"} ${className}`}>
      {pending && <Loader2 size={14} className="animate-spin" />}
      {pending && pendingText ? pendingText : children}
    </button>
  );
}
