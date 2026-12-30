"use client";
import { Activity, BookOpenCheck, Bot, CodeXml, FlaskConical, LayoutDashboard, LogOut, Map as MapIcon, Network, PenLine, ScrollText, ShieldCheck, FileCode2 } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { createContext, useContext, type ReactNode } from "react";
import { useApi } from "@/lib/api";
import { words } from "@/lib/format";
import type { Approval, Me } from "@/lib/types";
import { ThemeButton } from "./theme";
import { Loaded } from "./ui";

const MeContext = createContext<Me | null>(null);
export function useMe(): Me {
  const me = useContext(MeContext);
  if (!me) throw new Error("useMe needs the application shell");
  return me;
}

const NAV = [
  ["/", "Dashboard", LayoutDashboard, "*"], ["/workbench", "Workbench", PenLine, "design"], ["/monitoring", "Agent monitoring", Activity, "design"], ["/design", "Design studio", Network, "design"],
  ["/policies", "Policies", FileCode2, "design"], ["/security", "Security review", ShieldCheck, "design"], ["/approvals", "Approvals", BookOpenCheck, "design"], ["/implementation", "Implementation", CodeXml, "design"],
  ["/roadmap", "Roadmap", MapIcon, "design"], ["/registry", "Agent registry", Bot, "*"], ["/lab", "Identity lab", FlaskConical, "*"], ["/audit", "Audit trail", ScrollText, "audit"],
] as const;

export function Shell({ children }: { children: ReactNode }) {
  const { data: me, error } = useApi<Me>("/me");
  return me ? <Frame me={me}>{children}</Frame> : <main className="p-8"><Loaded data={me} error={error}>{() => null}</Loaded></main>;
}

function Frame({ me, children }: { me: Me; children: ReactNode }) {
  const path = usePathname();
  const reads = me.roles.some((r) => r !== "platform_admin");
  const audits = me.roles.some((r) => r !== "architect");
  const pending = useApi<Approval[]>(reads ? "/approvals?status=pending" : null, 15_000).data?.filter((a) => a.status === "pending").length;
  const visible = NAV.filter(([href]) => href !== "/lab" || me.lab).filter(([, , , need]) => need === "*" || (need === "audit" ? audits : reads));
  return (
    <MeContext.Provider value={me}>
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:z-10 focus:bg-accent-fill focus:p-2 focus:text-white">Skip to content</a>
      {me.llm_mode === "scripted" && (
        <div className="border-b border-line bg-accent-wash px-5 py-1.5 text-center text-[13px]">Agent text comes from prepared answers, because no language model is connected. Sign-in, policy tests, sandbox and approvals are real.</div>
      )}
      <div className="grid min-h-[calc(100vh-34px)] grid-cols-[minmax(0,1fr)] content-start md:content-stretch md:grid-cols-[212px_minmax(0,1fr)]">
        <nav aria-label="Main" className="flex min-w-0 flex-col gap-3 border-b border-line px-3 py-3 md:sticky md:top-0 md:h-[calc(100vh-34px)] md:gap-5 md:border-b-0 md:py-4">
          <Link href="/" className="flex items-center gap-2.5 px-2 font-semibold">
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src="/icon.svg" width={26} height={26} alt="" />IAM Architect AI
          </Link>
          <ul className="flex gap-0.5 overflow-x-auto md:grid md:overflow-y-auto">
            {visible.map(([href, label, Icon]) => {
              const here = href === "/" ? path === "/" : path.startsWith(href);
              return (
                <li key={href}>
                  <Link href={href} aria-current={here ? "page" : undefined} className={`flex items-center gap-2.5 whitespace-nowrap rounded-[7px] p-2 ${here ? "bg-accent-wash font-medium text-ink" : "text-ink-2 hover:bg-raised hover:text-ink"}`}>
                    <Icon size={17} strokeWidth={1.7} aria-hidden className={here ? "text-accent" : ""} />{label}
                    {href === "/approvals" && !!pending && <span className="ml-auto rounded-full bg-raised px-1.5 text-[12px] tabular-nums" aria-label={`${pending} waiting`}>{pending}</span>}
                  </Link>
                </li>
              );
            })}
          </ul>
          <div className="flex items-center gap-2 md:mt-auto md:border-t md:border-line md:pt-3">
            <div className="mr-auto min-w-0 px-2"><div className="truncate font-medium">{me.name}</div><div className="truncate text-[12.5px] text-ink-2">{me.roles.map(words).join(", ")}</div></div>
            <ThemeButton />
            <form action="/api/auth/logout" method="post"><button className="btn btn-small" aria-label="Sign out" title="Sign out"><LogOut size={16} /></button></form>
          </div>
        </nav>
        <main id="main" className="grid min-w-0 content-start gap-4 p-4 pb-10 md:border-l md:border-line md:px-6 md:pt-5">{children}</main>
      </div>
    </MeContext.Provider>
  );
}
