// Real screenshots of the running application, saved for the documentation. Fill the platform first: python scripts/dev.py demo
import { mkdirSync, readFileSync } from "node:fs";
import { ROOT, STORE, SUPPLIER, WEB, go, keycloak, lab, open, person, press, securityKey, sees } from "./lib.mjs";

const OUT = `${ROOT}/docs/assets/screenshots`;
const wait = (ms) => new Promise((r) => setTimeout(r, ms));
mkdirSync(OUT, { recursive: true });
const browser = await open({ width: 1440, height: 900, deviceScaleFactor: 1.5 });
const only = process.argv.slice(2);
const wanted = (name) => !only.length || only.includes(name);

async function shot(page, name, path, prepare) {
  if (!wanted(name)) return;
  if (path) await page.goto(path.startsWith("http") ? path : WEB + path, { waitUntil: "domcontentloaded" });
  await page.waitForFunction(() => document.querySelector("h1, h2") && !document.body.innerText.includes("Loading..."), { timeout: 15000 });
  await prepare?.();
  await wait(1200);
  await page.screenshot({ path: `${OUT}/${name}.png` });
  console.log("saved", name);
}

try {
  const daniel = await person(browser, "daniel");
  const requests = await daniel.evaluate(async () => (await fetch("/api/v1/architecture/requests")).json());
  const find = (words, status) => (requests.items ?? requests).find((r) => (!status || r.status === status) && words.test(`${r.title} ${r.text ?? ""}`))?.id;
  const northstar = find(/northstar retail/i, "completed"), waiting = find(/./, "awaiting_approval");
  if (!northstar) throw new Error("The Northstar request is missing. Run: python scripts/dev.py demo");

  await shot(daniel, "dashboard", "/");
  await shot(daniel, "request", `/workbench/${northstar}`);
  await shot(daniel, "monitoring", `/monitoring?request=${northstar}`);
  await shot(daniel, "design", `/design?request=${northstar}`);
  const tab = (name) => async () => { await press(daniel, name); await wait(800); };
  await shot(daniel, "design-passwordless", `/design?request=${northstar}`, tab("Authentication"));
  await shot(daniel, "design-agent-identity", `/design?request=${northstar}`, tab("AI-agent identity"));
  await shot(daniel, "policy-code", "/policies", async () => { await press(daniel, "View Rego"); });
  await shot(daniel, "policies", "/policies", async () => {
    await press(daniel, "Associate reads another store");
    await press(daniel, "Ask");
    await sees(daniel, "no rule allows this");
  });
  await shot(daniel, "security", `/security?request=${northstar}`);
  await shot(daniel, "approvals", "/approvals", async () => {
    const row = await daniel.waitForFunction(() => [...document.querySelectorAll("main li")].find((l) => /passwordless/i.test(l.innerText))?.querySelector("button"), { timeout: 10000 });
    await row.click();
    await wait(1500);
  });
  await shot(daniel, "test-results", `/security?request=${northstar}`, async () => {
    await daniel.evaluate(() => [...document.querySelectorAll("h2, h3")].find((h) => /tests?$/i.test(h.innerText.trim()))?.scrollIntoView({ block: "start" }));
  });
  await shot(daniel, "implementation", `/implementation?request=${northstar}`, tab("terraform/main.tf"));
  await shot(daniel, "roadmap", `/roadmap?request=${northstar}`);
  await shot(daniel, "registry", "/registry");
  await shot(daniel, "lab", "/lab");
  if (waiting) console.log("a design is waiting for approval:", waiting);

  await daniel.evaluate(() => (document.cookie = "theme=light; path=/"));
  await shot(daniel, "dashboard-light", "/");
  await daniel.evaluate(() => (document.cookie = "theme=dark; path=/"));
  await daniel.setViewport({ width: 390, height: 844, deviceScaleFactor: 2, isMobile: true, hasTouch: true });
  await shot(daniel, "dashboard-phone", "/");

  if (wanted("request-new")) {
    const maya = await person(browser, "maya");
    await shot(maya, "request-new", "/workbench", async () => {
      await maya.type("textarea", "Design an authorization framework for returns APIs using RBAC, ABAC, least privilege and separation of duties.");
    });
  }

  if (wanted("audit")) {
    const ines = await person(browser, "ines");
    await shot(ines, "audit", "/audit", async () => { await press(ines, "Verify the chain"); await sees(ines, "intact"); });
  }

  if (wanted("store-portal")) {
    const name = `ana-${Math.random().toString(36).slice(2, 7)}`, first = lab(["lab.person", "add", name]);
    try {
      const page = await (await browser.createBrowserContext()).newPage();
      await securityKey(page);
      page.on("dialog", (d) => d.accept("Store handheld"));
      await page.goto(`${STORE}/enrol`, { waitUntil: "networkidle0" });
      await keycloak(page, name, first);
      await page.waitForSelector("#registerWebAuthn");
      await go(page, () => page.click("#registerWebAuthn"));
      await press(page, "Now sign in with your passkey");
      await page.waitForSelector("#authenticateWebAuthnButton");
      await go(page, () => page.click("#authenticateWebAuthnButton"));
      await sees(page, "phishing_resistant");
      await shot(page, "store-portal");
    } finally {
      lab(["lab.person", "remove", name]);
    }
  }

  if (wanted("grafana")) {
    const page = await (await browser.createBrowserContext()).newPage();
    await page.goto("http://localhost:3003/login", { waitUntil: "networkidle2" });
    await page.type("input[name=user]", "admin");
    await page.type("input[name=password]", readFileSync(`${ROOT}/.env`, "utf8").match(/^GRAFANA_PASSWORD=(.*)$/m)[1].trim());
    await page.click("button[type=submit]");
    await wait(3000);
    await page.goto("http://localhost:3003/d/iam-architect?from=now-15m&to=now&kiosk", { waitUntil: "domcontentloaded" });
    await wait(6000);
    await page.screenshot({ path: `${OUT}/grafana.png` });
    console.log("saved grafana");
  }

  if (wanted("supplier-portal")) {
    const page = await (await browser.createBrowserContext()).newPage();
    await page.goto(SUPPLIER, { waitUntil: "networkidle0" });
    console.log("supplier portal:", (await page.evaluate(() => document.body.innerText)).replace(/\s+/g, " ").slice(0, 400));
    await page.screenshot({ path: `${OUT}/supplier-portal.png` });
  }
} finally {
  await browser.close();
}
