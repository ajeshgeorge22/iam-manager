// Demo A: a store associate creates a passkey and signs in with it, in a real browser.
import { STORE, checks, go, keycloak, lab, must, open, press, securityKey, sees, text } from "./lib.mjs";

const t = checks();
const name = `ana-${Math.random().toString(36).slice(2, 7)}`;
const first = lab(["lab.person", "add", name]);
const browser = await open();
try {
  const page = await (await browser.createBrowserContext()).newPage();
  const key = await securityKey(page);
  page.on("dialog", (d) => d.accept("Store handheld"));

  await t.check("The store portal offers no password", async () => {
    await page.goto(`${STORE}/login`, { waitUntil: "networkidle0" });
    must(!(await page.$("input[type=password]")), "a password field is shown");
    must(await page.$("#authenticateWebAuthnButton"), "no passkey button");
    return "Keycloak asks for a passkey only";
  });

  await t.check("A new colleague creates a passkey", async () => {
    await page.goto(`${STORE}/enrol`, { waitUntil: "networkidle0" });
    await keycloak(page, name, first);
    await page.waitForSelector("#registerWebAuthn");
    await go(page, () => page.click("#registerWebAuthn"));
    await sees(page, "Hello");
    must((await key.count()) === 1, "no credential on the key");
    return "One passkey stored on the security key";
  });

  await t.check("The password sign-in opens nothing", async () => {
    const body = await text(page);
    must((body.match(/Refused/g) ?? []).length === 3, "a store was visible");
    return "All three stores refused: sign in with a passkey";
  });

  await t.check("Signing in with the passkey works", async () => {
    await press(page, "Now sign in with your passkey");
    // Keycloak may reuse the session, but it must ask for the stronger method.
    await page.waitForSelector("#authenticateWebAuthnButton");
    await go(page, () => page.click("#authenticateWebAuthnButton"));
    await sees(page, "phishing_resistant");
    return "acr is phishing_resistant";
  });

  await t.check("The associate sees their own store only", async () => {
    const rows = await page.$$eval("table:last-of-type tr", (r) => r.slice(1).map((x) => x.innerText.replace(/\s+/g, " ")));
    must(rows[0].includes("Allowed") && rows.slice(1).every((x) => x.includes("Refused")), rows.join(" / "));
    return rows.map((r) => r.split(" ").slice(0, 2).join(" ")).join(", ");
  });

  await t.check("No token or readable cookie reaches the browser", async () => {
    const found = await page.evaluate(() => ({ cookie: document.cookie, stored: localStorage.length + sessionStorage.length, token: /eyJ[\w-]+\./.test(document.documentElement.outerHTML) }));
    must(!found.cookie && !found.stored && !found.token, JSON.stringify(found));
    return "Cookie is HttpOnly, no tokens in the page";
  });

  await t.check("A look-alike address cannot use the passkey", async () => {
    await page.goto("http://127.0.0.1:3001/", { waitUntil: "networkidle0" });
    const outcome = await page.evaluate(() => navigator.credentials.get({ publicKey: { challenge: new Uint8Array(16), rpId: "localhost", userVerification: "required", timeout: 3000 } }).then(() => "signed", (e) => e.name));
    must(outcome === "SecurityError", outcome);
    return "The browser refuses with SecurityError";
  });

  await t.check("A found device without its owner is not enough", async () => {
    const other = await (await browser.createBrowserContext()).newPage();
    const lost = await securityKey(other);
    await lost.verified(false);
    await other.goto(`${STORE}/login`, { waitUntil: "networkidle0" });
    await other.click("#authenticateWebAuthnButton");
    await new Promise((r) => setTimeout(r, 2500));
    must(!other.url().startsWith(STORE), "signed in without user verification");
    return "No sign-in without fingerprint, face or PIN";
  });
} finally {
  await browser.close();
  lab(["lab.person", "remove", name]);
}
console.log(lab(["lab.runner", "Demo A"], JSON.stringify(t.results)));
t.finish();
