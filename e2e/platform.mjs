// The complete journey in a real browser: submit, watch, review, approve, promote, roll back, verify the audit trail.
import { WEB, checks, must, open, person, press, sees, send, text } from "./lib.mjs";

const t = checks();
const browser = await open();
const openReview = async (page, words) => {
  const row = await page.waitForFunction((w) => [...document.querySelectorAll("li")].find((l) => w.every((x) => l.innerText.includes(x)) && l.querySelector("button")), { timeout: 20000 }, words);
  await (await row.$("button")).click();
};
const wait = (ms) => new Promise((r) => setTimeout(r, ms));
let request, title;
try {
  const [maya, daniel, rosa] = [await person(browser, "maya"), await person(browser, "daniel"), await person(browser, "rosa")];

  await t.check("An architect submits a requirement", async () => {
    await maya.goto(`${WEB}/workbench`, { waitUntil: "networkidle0" });
    await maya.type("textarea", "Design an authorization framework for warehouse APIs using RBAC, ABAC, least privilege and separation of duties.");
    await press(maya, "Start design");
    await maya.waitForFunction(() => /\/workbench\/[0-9a-f-]{36}/.test(location.pathname), { timeout: 15000 });
    request = maya.url().split("/").pop();
    return "Redirected to the new request";
  });

  await t.check("Progress appears without reloading", async () => {
    await maya.evaluate(() => (window.stillHere = true));
    await sees(maya, "Waiting for approval", 90000);
    must(await maya.evaluate(() => window.stillHere), "the page was reloaded");
    title = await text(maya, "h1");
    must((await text(maya)).includes("Correction"), "no correction loop is shown");
    return `"${title}" reached the approval step, with one visible correction`;
  });

  await t.check("The requester cannot approve", async () => {
    await maya.goto(`${WEB}/approvals`, { waitUntil: "networkidle0" });
    await openReview(maya, [title]);
    await wait(1500);
    const buttons = await maya.$$eval("button", (b) => b.filter((x) => x.offsetParent).map((x) => x.innerText.trim()));
    must(!buttons.some((b) => /^Approve/.test(b)), "an Approve button is offered");
    // The server must refuse as well, whatever the page shows.
    const status = await maya.evaluate(async (id) => {
      const a = (await (await fetch("/api/v1/approvals")).json()).find((x) => x.request_id === id && x.status === "pending");
      return (await fetch(`/api/v1/architecture/requests/${id}/approve`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ version_id: a.version.version_id, sha256: a.version.sha256, comments: "" }) })).status;
    }, request);
    must(status === 403, `server answered ${status}`);
    return "No button, and the server answers 403";
  });

  await t.check("A reviewer reads the checks and approves", async () => {
    await daniel.goto(`${WEB}/approvals`, { waitUntil: "networkidle0" });
    await openReview(daniel, [title]);
    await sees(daniel, "human-written tests passed");
    const label = await daniel.$$eval("button", (b) => b.map((x) => x.innerText.trim()).find((x) => /^Approve/.test(x)));
    must(label, "no Approve button");
    await press(daniel, label);
    await wait(1500);
    return `Pressed "${label}"`;
  });

  await t.check("Implementation is built and tested after approval", async () => {
    await maya.goto(`${WEB}/workbench/${request}`, { waitUntil: "domcontentloaded" });
    await sees(maya, "Export package", 90000);
    await maya.waitForFunction(() => document.querySelector("main").innerText.includes("Complete") && !document.querySelector("main").innerText.includes("Waiting for approval"), { timeout: 90000 });
    await maya.goto(`${WEB}/implementation?request=${request}`, { waitUntil: "domcontentloaded" });
    await sees(maya, "authz.rego");
    return "Files and sandbox results are visible";
  });

  await t.check("A release manager promotes the tested policy", async () => {
    await rosa.goto(`${WEB}/approvals`, { waitUntil: "networkidle0" });
    await openReview(rosa, [title, "policy northstar"]);
    await wait(1500);
    const label = await rosa.$$eval("button", (b) => b.map((x) => x.innerText.trim()).find((x) => /^Promote/.test(x)));
    must(label, "no Promote button");
    await press(rosa, label);
    await rosa.waitForFunction(async () => (await (await fetch("/api/v1/policies")).json()).live.policy_id === "northstar-generated-v2", { timeout: 30000, polling: 1000 });
    return "OPA now runs northstar-generated-v2";
  });

  await t.check("The simulator asks the live policy", async () => {
    await daniel.goto(`${WEB}/policies`, { waitUntil: "networkidle0" });
    await press(daniel, "Associate reads another store");
    await press(daniel, "Ask");
    await sees(daniel, "no rule allows this");
    return "Associate reading another store is refused";
  });

  await t.check("Another company sees none of it", async () => {
    const chris = await person(browser, "chris");
    const status = await chris.evaluate(async (id) => (await fetch(`/api/v1/architecture/requests/${id}`)).status, request);
    must(status === 404, `answered ${status}`);
    return "404 for the same address";
  });

  await t.check("The audit chain is intact", async () => {
    const ines = await person(browser, "ines");
    await ines.goto(`${WEB}/audit`, { waitUntil: "networkidle0" });
    await press(ines, "Verify the chain");
    await sees(ines, "intact");
    return "Verified in the browser";
  });

  await t.check("A form on another website cannot act for a signed-in person", async () => {
    const status = await rosa.evaluate(async () => (await fetch("/api/v1/policies/rollback", { method: "POST", mode: "no-cors", headers: { "Content-Type": "text/plain" }, body: "{}" })).status);
    // Same-origin fetches carry the right Origin header, so check a forged one from outside the browser too.
    const cookies = (await rosa.browserContext().cookies()).filter((c) => c.domain === new URL(WEB).hostname).map((c) => `${c.name}=${c.value}`).join("; ");
    const forged = await send("/api/v1/policies/rollback", { method: "POST", headers: { Cookie: cookies, Origin: "https://evil.example", "Content-Type": "application/json" }, body: "{}" });
    must(cookies && forged === 403, `forged request answered ${forged}`);
    return `Foreign origin refused with 403 (own origin: ${status})`;
  });

  await t.check("No script errors anywhere on the way", async () => {
    const all = [maya, daniel, rosa].flatMap((p) => p.problems).filter((p) => !/status of (403|409)/.test(p));
    must(!all.length, [...new Set(all)].join(" | "));
  });
} catch (e) {
  await t.check("Sign-in and the way between the checks", () => { throw e; });
} finally {
  await browser.close();
}
t.finish();
