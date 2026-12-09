import { PageHeader } from "@/components/ui";
import { ProgramForm } from "./program-form";
import { requireUser } from "@/lib/session";
import { can } from "@/lib/rbac";
import { Forbidden } from "@/components/forbidden";

export const metadata = { title: "New program" };

export default async function NewProgram() {
  const user = await requireUser();
  if (!can(user, "program:create")) return <Forbidden what="creating programs" />;
  return (
    <>
      <PageHeader title="New program" subtitle="Add an intervention to the Nirmaan lifecycle. Set up pathways afterwards so eligibility is detected automatically." />
      <ProgramForm />
    </>
  );
}
