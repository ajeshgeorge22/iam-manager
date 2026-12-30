// Records a captioned walkthrough of the running application. Every scene is a live recording: nothing is drawn or staged.
// With --render, only builds the video again from the last recordings.
// Two things are added: the caption strip below the picture and a dot that shows the mouse. "x4" marks scenes that play faster.
import { execFileSync } from "node:child_process";
import { copyFileSync, mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { ROOT, STORE, WEB, go, keycloak, lab, must, open, person, press, securityKey, sees } from "./lib.mjs";

const OUT = `${ROOT}/e2e/out/video`, W = 1440, H = 810, STRIP = 90;
const FONT = process.env.FONT ?? (process.platform === "win32" ? "C:/Windows/Fonts/segoeui.ttf" : "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf");
const RENDER_ONLY = process.argv.includes("--render");
if (!RENDER_ONLY) rmSync(OUT, { recursive: true, force: true });
mkdirSync(OUT, { recursive: true });
mkdirSync(`${ROOT}/docs/assets/demo`, { recursive: true });
copyFileSync(FONT, `${OUT}/font.ttf`);
const wait = (ms) => new Promise((r) => setTimeout(r, ms));
const scenes = RENDER_ONLY ? JSON.parse(readFileSync(`${OUT}/scenes.json`, "utf8")) : [];

const pointer = () => {
  const add = () => {
    if (document.getElementById("demo-pointer")) return;
    const dot = document.createElement("div");
    dot.id = "demo-pointer";
    Object.assign(dot.style, { position: "fixed", width: "18px", height: "18px", borderRadius: "50%", background: "rgba(255,196,61,.75)", border: "2px solid #fff", zIndex: 2147483647, pointerEvents: "none", left: "-40px", top: "0" });
    document.documentElement.append(dot);
    addEventListener("mousemove", (e) => { dot.style.left = `${e.clientX - 9}px`; dot.style.top = `${e.clientY - 9}px`; }, true);
  };
  document.readyState === "loading" ? addEventListener("DOMContentLoaded", add) : add();
};

/** Records one scene. The words go into the caption strip. */
async function scene(page, words, act, { speed = 1, hold = 2200 } = {}) {
  await page.bringToFront();
  const file = `${String(scenes.length + 1).padStart(2, "0")}.webm`;
  const recorder = await page.screencast({ path: `${OUT}/${file}` });
  try {
    await move(page, W * 0.7, H * 0.4);
    await move(page, W * 0.66, H * 0.44, 15);
    await stay(page, 700);
    await act?.();
    await stay(page, hold * speed);
  } finally {
    await recorder.stop();
  }
  scenes.push({ file, words: speed > 1 ? `${words}  (x${speed})` : words, speed });
  console.log("recorded", file, words);
}

let at = { x: 0, y: 0 };
const move = (page, x, y, steps = 1) => { at = { x, y }; return page.mouse.move(x, y, { steps }); };
/** Chrome sends no picture while nothing changes. A trembling pointer keeps still moments in the recording. */
async function stay(page, ms) {
  for (const end = Date.now() + ms, start = { ...at }; Date.now() < end;) {
    await page.mouse.move(start.x + (Math.floor(Date.now() / 120) % 2), start.y);
    await wait(120);
  }
}

async function point(page, target) {
  const handle = typeof target === "string" ? await page.waitForFunction((l) => [...document.querySelectorAll("button, a, summary")].find((e) => e.innerText.trim().startsWith(l) && !e.disabled && e.offsetParent), { timeout: 15000 }, target) : target;
  await handle.evaluate((e) => e.scrollIntoView({ block: "center", behavior: "instant" }));
  const box = await handle.boundingBox();
  await move(page, box.x + box.width / 2, box.y + box.height / 2, 25);
  await wait(350);
  return handle;
}
const click = async (page, target) => (await point(page, target)).click();
const scroll = async (page, by, steps = 24) => {
  await move(page, W / 2 + 100, H / 2);
  for (let i = 0; i < steps; i++) { await page.mouse.wheel({ deltaY: by / steps }); await wait(40); }
};
const to = async (page, path) => {
  await page.goto(WEB + path, { waitUntil: "domcontentloaded" });
  await page.waitForFunction(() => document.querySelector("h1") && !document.body.innerText.includes("Loading..."), { timeout: 15000 });
  await wait(1200);
};
const review = async (page, words) => page.waitForFunction((w) => [...document.querySelectorAll("li")].find((l) => w.every((x) => l.innerText.includes(x)) && l.querySelector("button"))?.querySelector("button"), { timeout: 20000 }, words);

async function record() {
const browser = await open({ width: W, height: H });
const name = `ana-${Math.random().toString(36).slice(2, 7)}`;
let first;
try {
  const [maya, daniel, rosa, ines] = [await person(browser, "maya"), await person(browser, "daniel"), await person(browser, "rosa"), await person(browser, "ines")];
  for (const p of [maya, daniel, rosa, ines]) await p.evaluateOnNewDocument(pointer);

  await to(maya, "/");
  await scene(maya, "IAM Architect AI, running locally. Company and data are invented. Agent text is prepared, not written by a live language model.", async () => { await stay(maya, 2500); await scroll(maya, 500); }, { hold: 2500 });

  await to(maya, "/workbench");
  await scene(maya, "Maya, an architect, describes a need in plain language.", async () => {
    await (await maya.waitForSelector("textarea")).click();
    await maya.keyboard.type("Design an authorization framework for returns APIs using RBAC, ABAC, least privilege and separation of duties.", { delay: 22 });
    await click(maya, "Start design");
    await maya.waitForFunction(() => /\/workbench\/[0-9a-f-]{36}/.test(location.pathname), { timeout: 15000 });
  }, { hold: 1200 });
  const request = maya.url().split("/").pop();

  await scene(maya, "Agents draft in parallel. The first policy fails tests on a real OPA engine and is corrected. Then the work stops for a person.", async () => {
    await sees(maya, "Waiting for approval", 90000);
  }, { speed: 2, hold: 2500 });
  const title = await maya.$eval("h1", (e) => e.innerText);

  await to(maya, `/design?request=${request}`);
  await scene(maya, "The proposed design, with citations to the knowledge base.", () => scroll(maya, 700, 40));

  await to(daniel, "/approvals");
  await scene(daniel, "Daniel, a security reviewer, sees the checks first. The approval counts for this exact version and its hash only.", async () => {
    await (await point(daniel, await review(daniel, [title]))).click();
    await sees(daniel, "human-written tests passed");
    await stay(daniel, 4000);
    await click(daniel, "Approve");
  }, { hold: 1800 });

  await maya.goto(`${WEB}/workbench/${request}`, { waitUntil: "domcontentloaded" });
  await maya.waitForFunction(() => document.querySelector("main").innerText.includes("Export package") && !document.querySelector("main").innerText.includes("Waiting for approval"), { timeout: 90000 });
  await to(maya, `/implementation?request=${request}`);
  await sees(maya, "approved policy is unchanged", 60000);
  await scene(maya, "Only now is code written. It is tested in a container without network, secrets or root.", async () => { await stay(maya, 2500); await click(maya, "app/test_main.py"); });

  await to(rosa, "/approvals");
  await scene(rosa, "Rosa, a release manager, promotes the tested policy. It needs a second, separate decision by a different person.", async () => {
    await (await point(rosa, await review(rosa, [title, "policy northstar"]))).click();
    await stay(rosa, 2500);
    await click(rosa, "Promote");
    await stay(rosa, 2000);
  });

  await to(daniel, "/policies");
  await scene(daniel, "The live policy answers. An associate who asks for another store is refused, with the reason.", async () => {
    await click(daniel, "Associate reads another store");
    await click(daniel, "Ask");
    await sees(daniel, "no rule allows this");
  }, { hold: 3000 });

  first = lab(["lab.person", "add", name]);
  const shop = await (await browser.createBrowserContext()).newPage();
  await shop.evaluateOnNewDocument(pointer);
  await securityKey(shop);
  shop.on("dialog", (d) => d.accept("Store handheld"));
  await shop.goto(`${STORE}/enrol`, { waitUntil: "networkidle0" });
  await keycloak(shop, name, first);
  await shop.waitForSelector("#registerWebAuthn");
  await go(shop, () => shop.click("#registerWebAuthn"));
  await sees(shop, "Hello");
  await scene(shop, "Identity lab: a store associate signed in with a password. Every store refuses, because a passkey is required.", undefined, { hold: 4500 });
  await scene(shop, "The passkey sign-in, with Chrome's virtual security key. The associate sees their own store and no other.", async () => {
    await click(shop, "Now sign in with your passkey");
    await shop.waitForSelector("#authenticateWebAuthnButton");
    await wait(1200);
    await go(shop, async () => (await point(shop, await shop.$("#authenticateWebAuthnButton"))).click());
    await sees(shop, "phishing_resistant");
  }, { hold: 3500 });

  await to(daniel, "/lab");
  await scene(daniel, "An autonomous agent: SPIRE attests its container, Keycloak and Vault issue short-lived credentials, suspension stops it.", async () => {
    const run = await daniel.waitForFunction(() => [...document.querySelectorAll("section, div")].filter((e) => e.innerText?.startsWith("C. Autonomous agent") && e.querySelector("button")).at(-1)?.querySelector("button"), { timeout: 10000 });
    await (await point(daniel, run)).click();
    await sees(daniel, "Running...", 5000);
    await daniel.waitForFunction(() => !document.body.innerText.includes("Running..."), { timeout: 90000 });
    await stay(daniel, 600);
    await scroll(daniel, 450, 40);
  }, { speed: 2, hold: 2500 });

  await to(ines, "/audit");
  await scene(ines, "Ines, an auditor, verifies the chain of audit records.", async () => { await click(ines, "Verify the chain"); await sees(ines, "intact"); }, { hold: 3500 });
} finally {
  await browser.close();
  if (first) lab(["lab.person", "remove", name]);
}
writeFileSync(`${OUT}/scenes.json`, JSON.stringify(scenes));
}
if (!RENDER_ONLY) await record();

const ffmpeg = (...args) => execFileSync("ffmpeg", ["-y", "-loglevel", "error", ...args], { cwd: OUT, stdio: ["ignore", "inherit", "inherit"] });
const wrap = (s, width = 100) => s.split(" ").reduce((l, w) => ((l.at(-1) + " " + w).length > width ? [...l, w] : [...l.slice(0, -1), `${l.at(-1)} ${w}`.trim()]), [""]);
for (const [i, s] of scenes.entries()) {
  const lines = wrap(s.words);
  must(lines.length <= 2, `caption ${i + 1} is too long`);
  const texts = lines.map((line, n) => {
    writeFileSync(`${OUT}/${i}-${n}.txt`, line);
    return `drawtext=fontfile=font.ttf:textfile=${i}-${n}.txt:expansion=none:fontsize=25:fontcolor=white:x=(w-text_w)/2:y=${H + STRIP / 2 - (lines.length * 34) / 2 + n * 34 + 3}`;
  });
  ffmpeg("-i", s.file, "-vf", [`setpts=(PTS-STARTPTS)/${s.speed}`, "fps=30", `scale=${W}:${H}`, `pad=${W}:${H + STRIP}:0:0:color=0x15161c`, ...texts, "format=yuv420p"].join(","), "-an", "-c:v", "libx264", "-crf", "23", "-preset", "veryfast", `${i}.mp4`);
}
writeFileSync(`${OUT}/list.txt`, scenes.map((_, i) => `file '${i}.mp4'`).join("\n"));
ffmpeg("-f", "concat", "-safe", "0", "-i", "list.txt", "-c", "copy", "-movflags", "+faststart", `${ROOT}/docs/assets/demo/walkthrough.mp4`);
console.log("saved docs/assets/demo/walkthrough.mp4");
