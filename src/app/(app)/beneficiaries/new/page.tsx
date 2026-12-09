import { listPrograms } from "@/lib/data";
import { PageHeader } from "@/components/ui";
import { RegisterForm } from "./register-form";
import { requireUser } from "@/lib/session";
import { can, canActOnProgram } from "@/lib/rbac";
import { Forbidden } from "@/components/forbidden";

export const metadata = { title: "Register beneficiary" };

export default async function NewBeneficiary() {
  const user = await requireUser();
  if (!can(user, "beneficiary:write")) return <Forbidden what="beneficiary registration" />;
  const programs = (await listPrograms()).filter((p) => p.status === "active" && canActOnProgram(user, p.id));
  return (
    <>
      <PageHeader title="Register beneficiary" subtitle="Each person is registered once and receives a permanent Nirmaan ID that follows them across every program." />
      <RegisterForm programs={programs.map((p) => ({ id: p.id, name: p.name, minAge: p.min_age, maxAge: p.max_age }))} />
    </>
  );
}
