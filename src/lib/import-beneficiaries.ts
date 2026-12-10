import { z } from "zod";
import { matchDistrict } from "./districts";

export type ImportFieldKey =
  | "firstName"
  | "lastName"
  | "gender"
  | "dateOfBirth"
  | "phone"
  | "email"
  | "guardianName"
  | "educationLevel"
  | "institution"
  | "district"
  | "state"
  | "programCode";

export type ImportFieldDef = {
  key: ImportFieldKey;
  label: string;
  required: boolean;
  aliases: string[];
};

export const IMPORT_FIELDS: ImportFieldDef[] = [
  { key: "firstName", label: "First name", required: true, aliases: ["firstname", "first_name", "first name", "givenname", "given name", "fname"] },
  { key: "lastName", label: "Last name", required: true, aliases: ["lastname", "last_name", "last name", "surname", "familyname", "family name", "lname"] },
  { key: "gender", label: "Gender", required: true, aliases: ["gender", "sex"] },
  { key: "dateOfBirth", label: "Date of birth", required: true, aliases: ["dateofbirth", "date_of_birth", "date of birth", "dob", "birthdate", "birth date"] },
  { key: "phone", label: "Mobile number", required: false, aliases: ["phone", "mobile", "mobilenumber", "mobile number", "phonenumber", "phone number", "contact", "contactno"] },
  { key: "email", label: "Email", required: false, aliases: ["email", "emailaddress", "email address", "mail"] },
  { key: "guardianName", label: "Parent / guardian", required: false, aliases: ["guardianname", "guardian_name", "guardian", "parent", "parentguardian", "parent / guardian", "fathername", "mothername"] },
  { key: "educationLevel", label: "Education level", required: true, aliases: ["educationlevel", "education_level", "education level", "education", "qualification", "class", "grade"] },
  { key: "institution", label: "School / institution", required: false, aliases: ["institution", "school", "college", "schoolinstitution", "school / institution"] },
  { key: "district", label: "District", required: true, aliases: ["district", "dist", "city"] },
  { key: "state", label: "State", required: false, aliases: ["state", "province"] },
  { key: "programCode", label: "First program (code or name)", required: false, aliases: ["programcode", "program_code", "program code", "program", "firstprogram", "first program"] },
];

const cleanHeader = (h: string) => h.toLowerCase().replace(/[*_\-\s/]+/g, "");

export function autoMapHeaders(headers: string[]): Record<ImportFieldKey, string> {
  const mapping = {} as Record<ImportFieldKey, string>;
  const normalizedHeaders = headers.map((h) => ({ raw: h, clean: cleanHeader(h) }));
  const used = new Set<string>();

  for (const field of IMPORT_FIELDS) {
    const aliasSet = new Set([cleanHeader(field.key), cleanHeader(field.label), ...field.aliases.map(cleanHeader)]);
    const exact = normalizedHeaders.find((h) => !used.has(h.raw) && aliasSet.has(h.clean));
    if (exact) {
      mapping[field.key] = exact.raw;
      used.add(exact.raw);
    } else {
      mapping[field.key] = "";
    }
  }
  return mapping;
}

function pad2(n: number) {
  return String(n).padStart(2, "0");
}

function validYmd(y: number, m: number, d: number): string | null {
  if (y < 1900 || y > 2100 || m < 1 || m > 12 || d < 1 || d > 31) return null;
  const dt = new Date(Date.UTC(y, m - 1, d));
  if (dt.getUTCFullYear() !== y || dt.getUTCMonth() !== m - 1 || dt.getUTCDate() !== d) return null;
  return `${y}-${pad2(m)}-${pad2(d)}`;
}

export function normalizeDate(raw: unknown): string | null {
  if (raw == null || raw === "") return null;
  if (raw instanceof Date && !Number.isNaN(raw.getTime())) {
    return validYmd(raw.getFullYear(), raw.getMonth() + 1, raw.getDate());
  }
  if (typeof raw === "number" && Number.isFinite(raw)) {
    // Excel serial date (days since 1899-12-30)
    const utcMs = Math.round((raw - 25569) * 86400 * 1000);
    const dt = new Date(utcMs);
    if (!Number.isNaN(dt.getTime())) {
      return validYmd(dt.getUTCFullYear(), dt.getUTCMonth() + 1, dt.getUTCDate());
    }
  }
  const s = String(raw).trim();
  if (!s) return null;

  // YYYY-MM-DD or YYYY/MM/DD (or ISO timestamp)
  const iso = s.match(/^(\d{4})[-/](\d{1,2})[-/](\d{1,2})(?:[T\s].*)?$/);
  if (iso) return validYmd(Number(iso[1]), Number(iso[2]), Number(iso[3]));

  // DD/MM/YYYY or DD-MM-YYYY or DD.MM.YYYY (standard Indian format)
  const dmy = s.match(/^(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{4})$/);
  if (dmy) return validYmd(Number(dmy[3]), Number(dmy[2]), Number(dmy[1]));

  return null;
}

export function normalizePhone(raw: unknown): string | undefined {
  if (raw == null) return undefined;
  let digits = String(raw).replace(/\D/g, "");
  if (!digits) return undefined;
  if (digits.length === 12 && digits.startsWith("91")) digits = digits.slice(2);
  else if (digits.length === 11 && digits.startsWith("0")) digits = digits.slice(1);
  return digits;
}

export function normalizeGender(raw: unknown): string {
  const s = String(raw ?? "").trim().toLowerCase();
  if (["female", "f", "woman", "girl"].includes(s)) return "female";
  if (["male", "m", "man", "boy"].includes(s)) return "male";
  if (["other", "o", "non-binary", "nonbinary", "transgender"].includes(s)) return "other";
  return s;
}

export const ImportRowSchema = z.object({
  firstName: z.string().min(1, "First name is required"),
  lastName: z.string().min(1, "Last name is required"),
  gender: z.enum(["female", "male", "other"], { message: "Gender must be female, male, or other" }),
  dateOfBirth: z.string().regex(/^\d{4}-\d{2}-\d{2}$/, "Invalid date of birth (use YYYY-MM-DD or DD/MM/YYYY)"),
  phone: z.string().regex(/^[6-9]\d{9}$/, "Phone must be a 10-digit Indian mobile number").optional(),
  email: z.email("Invalid email").optional(),
  guardianName: z.string().optional(),
  educationLevel: z.string().min(1, "Education level is required"),
  institution: z.string().optional(),
  district: z.string().min(1, "District is required"),
  state: z.string().min(1, "State is required"),
  programId: z.number().int().positive().optional(),
});

export type NormalizedImportRow = z.infer<typeof ImportRowSchema>;

export type ProgramOption = {
  id: number;
  code: string;
  name: string;
};

export type DuplicateHit = {
  id: number;
  uid: string;
  name: string;
  reason: string;
};

export type PreviewRow = {
  rowNumber: number;
  data: {
    firstName: string;
    lastName: string;
    gender: string;
    dateOfBirth: string;
    phone?: string;
    email?: string;
    guardianName?: string;
    educationLevel: string;
    institution?: string;
    district: string;
    state: string;
    programId?: number;
    programLabel?: string;
  };
  errors: string[];
  duplicate: DuplicateHit | null;
};

const str = (v: unknown) => {
  if (v == null) return undefined;
  const t = String(v).trim();
  return t === "" ? undefined : t;
};

export function normalizeAndValidateRow(
  rawRow: Record<string, unknown>,
  mapping: Record<ImportFieldKey, string>,
  programs: ProgramOption[],
  defaultProgramId?: number,
): { data: PreviewRow["data"]; errors: string[] } {
  const get = (k: ImportFieldKey) => {
    const col = mapping[k];
    return col ? rawRow[col] : undefined;
  };

  const firstName = str(get("firstName")) ?? "";
  const lastName = str(get("lastName")) ?? "";
  const gender = normalizeGender(get("gender"));
  const dobRaw = get("dateOfBirth");
  const dateOfBirth = normalizeDate(dobRaw) ?? "";
  const phone = normalizePhone(get("phone"));
  const email = str(get("email"));
  const guardianName = str(get("guardianName"));
  const educationLevel = str(get("educationLevel")) ?? "";
  const institution = str(get("institution"));
  const rawDistrict = str(get("district")) ?? "";
  const matchedDistrict = rawDistrict ? matchDistrict(rawDistrict) : null;
  const district = matchedDistrict ? matchedDistrict.name : rawDistrict;
  const state = str(get("state")) ?? "Telangana";

  const errors: string[] = [];
  if (dobRaw != null && String(dobRaw).trim() !== "" && !dateOfBirth) {
    errors.push("Invalid date of birth");
  } else if (dateOfBirth && new Date(dateOfBirth) > new Date()) {
    errors.push("Date of birth is in the future");
  }

  let programId: number | undefined = defaultProgramId;
  let programLabel: string | undefined;
  const rawProg = str(get("programCode"));
  if (rawProg) {
    const needle = rawProg.toLowerCase();
    const hit = programs.find((p) => p.code.toLowerCase() === needle || p.name.toLowerCase() === needle);
    if (!hit) {
      errors.push(`Unknown or inaccessible program "${rawProg}"`);
      programId = undefined;
    } else {
      programId = hit.id;
      programLabel = hit.code;
    }
  } else if (programId) {
    programLabel = programs.find((p) => p.id === programId)?.code;
  }

  const candidate = {
    firstName,
    lastName,
    gender,
    dateOfBirth,
    phone,
    email,
    guardianName,
    educationLevel,
    institution,
    district,
    state,
    programId,
  };

  const parsed = ImportRowSchema.safeParse(candidate);
  if (!parsed.success) {
    for (const issue of parsed.error.issues) {
      if (issue.path[0] === "dateOfBirth" && errors.some((e) => e.includes("date of birth"))) continue;
      errors.push(issue.message);
    }
  }

  return {
    data: { ...candidate, programLabel },
    errors,
  };
}
