// Every page, in both themes and on a phone: accessibility rules (axe, WCAG 2.2 AA), sideways scrolling and script errors.
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { WEB, checks, must, open, person } from "./lib.mjs";

const axe = readFileSync(createRequire(import.meta.url).resolve("axe-core/axe.min.js"), "utf8");
const PAGES = ["/", "/workbench", "/monitoring", "/design", "/policies", "/security", "/approvals", "/implementation", "/roadmap", "/registry", "/lab", "/audit"];
const t = checks();
const browser = await open();
try {
  const page = await person(browser, "daniel");
  await page.setBypassCSP(true); // only so that axe can be injected
  for (const look of ["dark", "light", "phone"]) {
    await page.setViewport(look === "phone" ? { width: 390, height: 844, isMobile: true, hasTouch: true } : { width: 1440, height: 900 });
    await page.evaluate((l) => (document.cookie = `theme=${l === "light" ? "light" : "dark"}; path=/`), look);
    for (const path of PAGES) {
      await t.check(`${path} ${look}`, async () => {
        await page.goto(WEB + path, { waitUntil: "domcontentloaded" });
        await page.waitForFunction(() => document.querySelector("h1") && !document.body.innerText.includes("Loading..."), { timeout: 15000 });
        await new Promise((r) => setTimeout(r, 400));
        must((await page.evaluate(() => document.documentElement.dataset.theme)) === (look === "light" ? "light" : "dark"), "wrong theme");
        const wide = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
        must(wide <= 0, `scrolls sideways by ${wide} px`);
        await page.evaluate(axe);
        const found = await page.evaluate(() => axe.run(document, { runOnly: ["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"] }).then((r) => r.violations.map((v) => `${v.id} (${v.nodes.length}): ${v.nodes[0].target} ${v.nodes[0].any[0]?.message ?? ""}`)));
        must(!found.length, found.join(" | "));
      });
    }
  }
  await t.check("no script errors", async () => must(!page.problems.length, page.problems.join(" | ")));
} finally {
  await browser.close();
}
t.finish();
