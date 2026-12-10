import * as XLSX from "xlsx";
import { getCurrentUser } from "@/lib/session";
import { can } from "@/lib/rbac";
import { autoMapHeaders } from "@/lib/import-beneficiaries";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

const MAX_BYTES = 5 * 1024 * 1024;
const MAX_ROWS = 1000;

const TEMPLATE_HEADERS = [
  "first_name",
  "last_name",
  "gender",
  "date_of_birth",
  "phone",
  "email",
  "guardian_name",
  "education_level",
  "institution",
  "district",
  "state",
  "program_code",
];

const TEMPLATE_ROWS = [
  ["Ananya", "Sharma", "female", "2008-05-14", "9876543210", "", "Ramesh Sharma", "Class 10", "Zilla Parishad High School", "Hyderabad", "Telangana", "SAP"],
  ["Karthik", "Reddy", "male", "2003-11-20", "9876501234", "karthik@example.com", "", "B.Sc", "Government Degree College", "Warangal", "Telangana", "SDP"],
];

export async function GET(req: Request) {
  const user = await getCurrentUser();
  if (!user) return new Response("Unauthorized", { status: 401 });
  if (!can(user, "beneficiary:write")) return new Response("Forbidden", { status: 403 });

  const format = new URL(req.url).searchParams.get("format") === "csv" ? "csv" : "xlsx";
  const ws = XLSX.utils.aoa_to_sheet([TEMPLATE_HEADERS, ...TEMPLATE_ROWS]);

  if (format === "csv") {
    const csv = XLSX.utils.sheet_to_csv(ws);
    return new Response("\uFEFF" + csv, {
      headers: {
        "Content-Type": "text/csv; charset=utf-8",
        "Content-Disposition": 'attachment; filename="nirmaan-beneficiaries-template.csv"',
      },
    });
  }

  const wb = XLSX.utils.book_new();
  XLSX.utils.book_append_sheet(wb, ws, "Beneficiaries");
  const buf = XLSX.write(wb, { type: "buffer", bookType: "xlsx" }) as Buffer;
  return new Response(new Uint8Array(buf), {
    headers: {
      "Content-Type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
      "Content-Disposition": 'attachment; filename="nirmaan-beneficiaries-template.xlsx"',
    },
  });
}

export async function POST(req: Request) {
  const user = await getCurrentUser();
  if (!user) return Response.json({ error: "Unauthorized" }, { status: 401 });
  if (!can(user, "beneficiary:write")) return Response.json({ error: "Forbidden" }, { status: 403 });

  const form = await req.formData().catch(() => null);
  const file = form?.get("file");
  if (!(file instanceof File)) {
    return Response.json({ error: "Please choose an Excel (.xlsx, .xls) or CSV (.csv) file." }, { status: 400 });
  }
  if (file.size === 0) {
    return Response.json({ error: "The uploaded file is empty." }, { status: 400 });
  }
  if (file.size > MAX_BYTES) {
    return Response.json({ error: "File is too large (maximum 5 MB)." }, { status: 400 });
  }

  const ext = file.name.split(".").pop()?.toLowerCase() ?? "";
  if (!["xlsx", "xls", "csv"].includes(ext)) {
    return Response.json({ error: "Unsupported file type. Upload a .xlsx, .xls, or .csv file." }, { status: 400 });
  }

  try {
    const buffer = Buffer.from(await file.arrayBuffer());
    const wb = XLSX.read(buffer, { type: "buffer", cellDates: true });
    const sheetName = wb.SheetNames[0];
    if (!sheetName) {
      return Response.json({ error: "The spreadsheet has no worksheets." }, { status: 400 });
    }
    const ws = wb.Sheets[sheetName];
    const matrix = XLSX.utils.sheet_to_json<unknown[]>(ws, { header: 1, defval: "" });
    if (matrix.length < 2) {
      return Response.json({ error: "The file must include a header row and at least one data row." }, { status: 400 });
    }

    const rawHeaders = matrix[0].map((h, i) => {
      const text = String(h ?? "").trim();
      return text || `Column ${i + 1}`;
    });

    // Deduplicate identical header names if any
    const seen = new Map<string, number>();
    const headers = rawHeaders.map((h) => {
      const count = (seen.get(h) ?? 0) + 1;
      seen.set(h, count);
      return count === 1 ? h : `${h} (${count})`;
    });

    const rows: Record<string, string>[] = [];
    for (let i = 1; i < matrix.length; i++) {
      const arr = matrix[i];
      if (!Array.isArray(arr)) continue;
      const nonEmpty = arr.some((cell) => cell != null && String(cell).trim() !== "");
      if (!nonEmpty) continue;
      if (rows.length >= MAX_ROWS) {
        return Response.json({ error: `Too many rows (maximum ${MAX_ROWS} beneficiaries per import).` }, { status: 400 });
      }
      const obj: Record<string, string> = {};
      for (let c = 0; c < headers.length; c++) {
        const val = arr[c];
        if (val instanceof Date && !Number.isNaN(val.getTime())) {
          const y = val.getFullYear();
          const m = String(val.getMonth() + 1).padStart(2, "0");
          const d = String(val.getDate()).padStart(2, "0");
          obj[headers[c]] = `${y}-${m}-${d}`;
        } else {
          obj[headers[c]] = val == null ? "" : String(val).trim();
        }
      }
      rows.push(obj);
    }

    if (!rows.length) {
      return Response.json({ error: "No non-empty data rows were found in the file." }, { status: 400 });
    }

    return Response.json({
      fileName: file.name,
      headers,
      rows,
      suggestedMapping: autoMapHeaders(headers),
    });
  } catch {
    return Response.json({ error: "Could not read this file. Make sure it is a valid .xlsx, .xls, or .csv file." }, { status: 400 });
  }
}
