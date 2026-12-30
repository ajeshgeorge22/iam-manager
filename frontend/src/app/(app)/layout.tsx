import type { ReactNode } from "react";
import { headers } from "next/headers";
import { redirect } from "next/navigation";
import { Shell } from "@/components/shell";
import { getSession } from "@/lib/session";

export default async function AppLayout({ children }: { children: ReactNode }) {
  if (!(await getSession())) redirect(`/login?next=${encodeURIComponent((await headers()).get("x-page") ?? "/")}`);
  return <Shell>{children}</Shell>;
}
