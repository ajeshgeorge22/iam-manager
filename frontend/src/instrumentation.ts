import { unsafeSettings } from "./lib/check";

/** Runs once when the server starts. */
export function register() {
  if (process.env.NEXT_RUNTIME !== "nodejs" || process.env.NODE_ENV !== "production") return;
  const problems = unsafeSettings(process.env);
  if (problems.length) {
    console.error(`refusing to start: ${problems.join("; ")}`);
    process.exit(1);
  }
}
