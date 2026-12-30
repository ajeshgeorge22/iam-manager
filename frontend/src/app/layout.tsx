import type { Metadata } from "next";
import { cookies, headers } from "next/headers";
import type { ReactNode } from "react";
import "./globals.css";

export const metadata: Metadata = { title: { default: "IAM Architect AI", template: "%s | IAM Architect AI" }, description: "Identity architecture workbench. Synthetic data only.", icons: { icon: "/icon.svg" } };

export default async function Root({ children }: { children: ReactNode }) {
  // Reading a header makes every page dynamic, which the per-request script nonce needs.
  await headers();
  const theme = (await cookies()).get("theme")?.value === "light" ? "light" : "dark";
  return <html lang="en" data-theme={theme}><body>{children}</body></html>;
}
