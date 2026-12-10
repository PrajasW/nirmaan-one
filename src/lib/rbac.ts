/**
 * Role hierarchy (highest → lowest):
 *   admin            – everything, incl. user & role management, creating programs
 *   program_manager  – manages programs/pathways and enrollments; optionally scoped to ONE program
 *   field_officer    – registers beneficiaries, enrolls them, updates progress & notes
 *   viewer           – read-only dashboards & reports; personal details are masked
 */
export const ROLES = ["admin", "program_manager", "field_officer", "viewer"] as const;
export type Role = (typeof ROLES)[number];

export const ROLE_LABEL: Record<Role, string> = {
  admin: "Administrator",
  program_manager: "Program Manager",
  field_officer: "Field Officer",
  viewer: "Beneficiary (Viewer)",
};

export const ROLE_DESCRIPTION: Record<Role, string> = {
  admin: "Full access, manages users and roles",
  program_manager: "Manages programs, pathways and enrollments (optionally for one program)",
  field_officer: "Registers beneficiaries, enrolls them and updates progress",
  viewer: "Views organization-wide impact and their own personal journey",
};

const PERMISSIONS = {
  "beneficiary:write": ["admin", "program_manager", "field_officer"],
  "enrollment:write": ["admin", "program_manager", "field_officer"],
  "note:write": ["admin", "program_manager", "field_officer"],
  "program:create": ["admin"],
  "program:manage": ["admin", "program_manager"],
  "users:manage": ["admin"],
  "pii:view": ["admin", "program_manager", "field_officer"],
  "data:export": ["admin", "program_manager"],
  "records:merge": ["admin", "program_manager"],
  "beneficiaries:list": ["admin", "program_manager", "field_officer"],
  "eligibility:view": ["admin", "program_manager", "field_officer"],
  "search:use": ["admin", "program_manager", "field_officer"],
  "ai:beneficiary": ["admin", "program_manager", "field_officer"],
  "program:roster": ["admin", "program_manager", "field_officer"],
  "reports:view": ["admin", "program_manager", "field_officer"],
} as const satisfies Record<string, readonly Role[]>;

export type Permission = keyof typeof PERMISSIONS;

export type AppUser = { id: string; name: string; email: string; role: Role; programId: number | null };

export function asRole(r: unknown): Role {
  return (ROLES as readonly string[]).includes(String(r)) ? (r as Role) : "viewer";
}

export function can(user: Pick<AppUser, "role">, perm: Permission) {
  return (PERMISSIONS[perm] as readonly Role[]).includes(user.role);
}

/** Program-scoped check: a program manager assigned to one program can only act on that program. */
export function canActOnProgram(user: AppUser, programId: number, perm: Permission = "enrollment:write") {
  if (!can(user, perm)) return false;
  if (user.role === "program_manager" && user.programId) return user.programId === programId;
  return true;
}

export function maskPhone(p: string | null) {
  return p ? `${p.slice(0, 2)}••••••${p.slice(-2)}` : null;
}
export function maskEmail(e: string | null) {
  if (!e) return null;
  const [u, d] = e.split("@");
  return `${u.slice(0, 1)}•••@${d}`;
}
