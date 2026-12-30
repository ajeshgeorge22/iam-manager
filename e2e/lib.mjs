// Drives an installed Chrome against the running platform. Nothing here is mocked.
import { execFileSync } from "node:child_process";
import { request } from "node:https";
import { existsSync, readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import puppeteer from "puppeteer-core";

export const ROOT = fileURLToPath(new URL("..", import.meta.url));
// CLUSTER=1 uses the test cluster from scripts/cluster.py. Its names exist only there, and its certificate authority is a test one.
const CLUSTER = !!process.env.CLUSTER;
export const WEB = CLUSTER ? "https://iam.northstar.test" : "http://localhost:3000", STORE = "http://localhost:3001", SUPPLIER = "http://localhost:3002";
const CHROME = [process.env.CHROME_PATH, "C:/Program Files/Google/Chrome/Application/chrome.exe", "/usr/bin/google-chrome", "/usr/bin/chromium", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"].find((p) => p && existsSync(p));
export const PASSWORD = process.env.DEMO_PASSWORD ?? readFileSync(`${ROOT}/.env`, "utf8").match(/^DEMO_PASSWORD=(.*)$/m)[1].trim();

export async function open(viewport = { width: 1440, height: 900 }) {
  if (!CHROME) throw new Error("Chrome was not found. Set CHROME_PATH.");
  const browser = await puppeteer.launch({ executablePath: CHROME, headless: true, acceptInsecureCerts: CLUSTER, args: ["--no-first-run", ...(CLUSTER ? ["--host-resolver-rules=MAP *.northstar.test:443 127.0.0.1:8443"] : []), ...(process.env.CI ? ["--no-sandbox"] : [])], defaultViewport: viewport });
  return browser;
}

/** A call from outside the browser. Returns the status. */
export function send(path, options) {
  if (!CLUSTER) return fetch(WEB + path, options).then((r) => r.status);
  const host = new URL(WEB).hostname;
  return new Promise((done, fail) => request({ host: "127.0.0.1", port: 8443, servername: host, path, method: options.method, headers: { Host: host, ...options.headers }, rejectUnauthorized: false }, (r) => { r.resume(); done(r.statusCode); }).on("error", fail).end(options.body));
}

/** A separate browser profile, signed in as one sample person through Keycloak's own page. */
export async function person(browser, name, password = PASSWORD) {
  const context = await browser.createBrowserContext();
  const page = await context.newPage();
  page.problems = [];
  page.on("pageerror", (e) => page.problems.push(e.message));
  page.on("console", (m) => m.type() === "error" && page.problems.push(m.text()));
  await page.goto(`${WEB}/login`, { waitUntil: "networkidle0" });
  await go(page, () => page.click("main a.btn"));
  await keycloak(page, name, password);
  await page.waitForFunction((web) => location.origin === web, { timeout: 15000 }, WEB);
  return page;
}

export async function keycloak(page, name, password) {
  await page.waitForSelector("#username", { timeout: 15000 });
  await page.type("#username", name);
  await page.type("#password", password);
  await go(page, () => page.click("#kc-login"));
}

export const go = (page, act) => Promise.all([page.waitForNavigation({ waitUntil: "domcontentloaded", timeout: 20000 }), act()]);
export const text = (page, selector = "main") => page.$eval(selector, (e) => e.innerText);
export const sees = (page, wanted, timeout = 20000) => page.waitForFunction((w) => document.body.innerText.includes(w), { timeout, polling: 200 }, wanted);

/** Click the visible button or link with exactly this label. */
export async function press(page, label, timeout = 15000) {
  const found = await page.waitForFunction((l) => [...document.querySelectorAll("button, a, summary")].find((e) => e.innerText.trim() === l && !e.disabled && e.offsetParent), { timeout }, label);
  await found.click();
}

export const lab = (args, input) => execFileSync("docker", ["compose", "exec", "-T", "lab-runner", "python", "-m", ...args], { cwd: ROOT, input, encoding: "utf8" }).trim();

/** Runs named checks, prints each one and ends with a failing exit code if any failed. */
export function checks() {
  const results = [];
  return {
    results,
    async check(name, run) {
      try {
        const detail = (await run()) ?? "";
        results.push({ name, passed: true, detail: String(detail) });
        console.log(`pass  ${name}${detail ? `: ${detail}` : ""}`);
      } catch (e) {
        results.push({ name, passed: false, detail: String(e.message).split("\n")[0] });
        console.log(`FAIL  ${name}: ${e.message}`);
        // Shown on the page of the run, so nobody has to search the log.
        if (process.env.GITHUB_ACTIONS) console.log(`::error title=${name.replace(/[:,]/g, " ")}::${e.message.replace(/%/g, "%25").replace(/\r?\n/g, "%0A")}`);
      }
    },
    finish() {
      const bad = results.filter((r) => !r.passed).length;
      console.log(`${results.length - bad} of ${results.length} passed`);
      process.exitCode = bad ? 1 : 0;
    },
  };
}

export function must(condition, message) {
  if (!condition) throw new Error(message);
}

/** Chrome's built-in virtual security key. It behaves like a phone or laptop passkey. */
export async function securityKey(page) {
  const cdp = await page.createCDPSession();
  await cdp.send("WebAuthn.enable");
  const { authenticatorId } = await cdp.send("WebAuthn.addVirtualAuthenticator", {
    options: { protocol: "ctap2", transport: "internal", hasResidentKey: true, hasUserVerification: true, isUserVerified: true, automaticPresenceSimulation: true },
  });
  return {
    verified: (isUserVerified) => cdp.send("WebAuthn.setUserVerified", { authenticatorId, isUserVerified }),
    count: async () => (await cdp.send("WebAuthn.getCredentials", { authenticatorId })).credentials.length,
  };
}
