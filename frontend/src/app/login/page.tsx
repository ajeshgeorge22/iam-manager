import { redirect } from "next/navigation";
import { safePath } from "@/lib/safe";
import { getSession } from "@/lib/session";

const ERRORS: Record<string, string> = { expired: "That sign-in took too long. Please try again.", failed: "Sign-in did not work. Please try again." };

export default async function Login({ searchParams }: { searchParams: Promise<{ error?: string; next?: string }> }) {
  const { error, next } = await searchParams;
  const target = safePath(next);
  if (await getSession()) redirect(target);
  return (
    <main className="grid min-h-screen place-items-center p-6">
      <div className="grid max-w-[460px] gap-5">
        <div className="flex items-center gap-3">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src="/icon.svg" width={38} height={38} alt="" /><h1 className="text-[26px]">IAM Architect AI</h1>
        </div>
        <p className="text-[16px]">Describe an identity requirement. Specialist agents propose a design, tools test it, and a person approves the exact version.</p>
        {error && <p role="alert" className="text-crit">{ERRORS[error] ?? ERRORS.failed}</p>}
        <a className="btn btn-primary justify-self-start px-5 py-2.5" href={`/api/auth/login?next=${encodeURIComponent(target)}`}>Sign in with Keycloak</a>
        <p className="text-[13px] text-ink-2">Local demonstration with invented people and data. Run <code className="font-mono">python scripts/dev.py users</code> to see the sample accounts.</p>
      </div>
    </main>
  );
}
