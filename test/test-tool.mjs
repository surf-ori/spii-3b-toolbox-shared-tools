// The Interoperability Assessment Tool: SPII 1B's assessment tool in its 3B jacket (index.html), with the
// interoperability guidelines as its framework and 3B's automatic checks; the weekly checks on checks/.
// The sites come from local checkouts: this one, ../spii-1b-principles-alignment-tool (B1_DIR) and
// ../spii-design-system (DS_DIR) and ../eosc-services-catalog (CAT_DIR, the catalogue the one app shows as its Overview).
//
//   node test/test-tool.mjs
import { readFileSync, existsSync, statSync } from "node:fs";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";
import path from "node:path";

const { chromium } = createRequire(import.meta.url)("playwright");
const HERE = fileURLToPath(new URL("..", import.meta.url));
const dir = (env, name) => path.resolve(process.env[env] || path.join(HERE, "..", name)) + "/";
const SITES = { "spii-3b-toolbox-shared-tools": HERE, "spii-1b-principles-alignment-tool": dir("B1_DIR", "spii-1b-principles-alignment-tool"), "spii-design-system": dir("DS_DIR", "spii-design-system"), "eosc-services-catalog": dir("CAT_DIR", "eosc-services-catalog") };
const GH = "https://surf-ori.github.io/", T3B = GH + "spii-3b-toolbox-shared-tools/", T1B = GH + "spii-1b-principles-alignment-tool/";
const OTHER = "https://tool.example.test/";
const TYPES = { ".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".json": "application/json", ".svg": "image/svg+xml", ".woff2": "font/woff2" };
let failures = 0;
const check = (name, ok, detail = "") => { if (!ok) failures++; console.log((ok ? "PASS  " : "FAIL  ") + name + (ok ? "" : "  -> " + detail)); };
const SID = "surf-node:servicebundle:example-tool", KEY = "spii-alignment-poc.v1";

const browser = await chromium.launch();
const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 } });
await ctx.route("**/*", (route) => {
  const u = new URL(route.request().url());
  if (u.origin + "/" === GH) {
    const [, site, ...rest] = u.pathname.split("/");
    if (SITES[site]) {
      let f = path.join(SITES[site], decodeURIComponent(rest.join("/")));
      if (!f.startsWith(SITES[site])) return route.fulfill({ status: 404, body: "" });
      if (existsSync(f) && statSync(f).isDirectory()) f = path.join(f, "index.html");
      return existsSync(f) ? route.fulfill({ body: readFileSync(f), contentType: TYPES[path.extname(f)] || "application/octet-stream" }) : route.fulfill({ status: 404, body: "" });
    }
    return route.continue(); // the 2A taxonomy
  }
  if (u.origin + "/" === OTHER) // a tool with an API catalogue that lists nothing, readable from the browser
    return route.fulfill({ status: u.pathname === "/" ? 200 : 404, headers: { "access-control-allow-origin": "*" }, contentType: "text/html", body: "<!doctype html><title>Example tool</title>" });
  return route.abort();
});
const page = await ctx.newPage();
const errors = []; page.on("pageerror", (e) => errors.push(e.message));
const db = () => page.evaluate((k) => JSON.parse(localStorage.getItem(k) || "{}"), KEY);

// answers from 3B's earlier form are taken over; a journey is on its way for the example tool
await page.goto(T3B + "checks/"); // same origin: set the storage first
await page.evaluate(([sid]) => {
  localStorage.clear();
  localStorage.setItem("spii-3b.answers.v1", JSON.stringify({ [sid]: { name: "Example tool", answers: { F1: { level: "progress", note: "DOIs for datasets only", by: "person" }, "G1.1\"><img src=x onerror=window.__x=1>": { level: "compliant" } } } }));
  localStorage.setItem("spii-journey.v1", JSON.stringify({ service: { id: sid, name: "Example tool", webpage: "https://tool.example.test/", address: "https://tool.example.test/" }, done: { describe: true } }));
}, [SID]);

// the journey's step: #check=<address>&service=<slug>
await page.goto(T3B + "#check=" + encodeURIComponent(OTHER) + "&service=example-tool", { waitUntil: "networkidle" });
await page.waitForSelector("#i-check-run", { timeout: 15000 });
check("the 3B jacket runs the assessment tool, named for 3B", /Interoperability/.test(await page.locator(".tool-name .label").innerText()) && /hex\/3b\.svg$/.test(await page.locator(".tool-name img").getAttribute("src")) && (await page.locator(".spii-topbar").count()) === 1);
check("its framework: the interoperability guidelines, 33 recommendations (draft 0.5: G3 cut to four)", (await page.locator(".p-row").count()) === 33 && /SPII Interop/.test(await page.locator("#i-fw").innerText()), await page.locator(".p-row").count() + " " + await page.locator("#i-fw").innerText());
let d = await db();
const inf = () => d.infras.find((i) => i.serviceId === SID);
check("the journey's link opens that infrastructure, its address filled in", d.infras.length === 1 && inf() && inf().checkAddress === OTHER && (await page.locator("#i-check-addr").inputValue()) === OTHER, JSON.stringify(d.infras));
check("answers from 3B's earlier form are taken over (a bad id is dropped)", inf().alignments["spii-interop"]["spii-f1"].level === "progress" && Object.keys(inf().alignments["spii-interop"]).length === 1);
check("the step bar is on Interoperability, Describe done (the journey's service)", (await page.locator('.i-step[aria-current="step"]').innerText()).includes("Interoperability") && (await page.locator('.i-step[data-step="describe"].done').count()) === 1 && (await page.locator('.i-step[data-step="principles"].done').count()) === 0, await page.locator(".i-stepbar").innerText());

// run the checks: they fill in what they can see, the person's answers stay
await page.locator('.p-row').first().waitFor();
await page.click("#i-check-run");
await page.waitForFunction(() => /Checked (in your browser|by SPII 3B's checks API): /.test([...document.querySelectorAll(".toast")].map((t) => t.textContent).join(" ")), null, { timeout: 30000 });
d = await db();
const a = inf().alignments["spii-interop"];
check("the checks fill in answers, marked as from the checks", a["spii-g1-1"] && a["spii-g1-1"].level === "non-compliant" && /^Checked automatically by SPII 3B\. On \d{4}-\d{2}-\d{2}/.test(a["spii-g1-1"].note), JSON.stringify(a["spii-g1-1"]));
check("a person's answer stays (F1, not something the checks see)", a["spii-f1"].level === "progress" && a["spii-f1"].note === "DOIs for datasets only");
check("the status says what happened", /Last checked \d{4}-\d{2}-\d{2} at https:\/\/tool\.example\.test\/( in your browser| by SPII 3B's checks API)?: \d+ answers filled in/.test(await page.locator("#i-check-status").innerText()));
const kept = await page.evaluate(() => JSON.parse(localStorage.getItem("spii-3b.browser-checks.v1") || "[]"));
check("the check is kept for the checks page and the joint summary", kept.length === 1 && kept[0].serviceId === "surf-node:servicebundle:example-tool" && kept[0].report.guidelinesResults["G1.1"]);
const parts = await page.evaluate((sid) => (JSON.parse(localStorage.getItem("spii-dossier.parts.v1") || "{}")[sid] || {}).interoperability, SID);
check("the answers go into the joint summary, by guideline id", parts && parts.answers["F1"].by === "person" && parts.answers["G1.1"].by === "check", JSON.stringify(await page.evaluate(() => localStorage.getItem("spii-dossier.parts.v1"))).slice(0, 400));
// a person overrules a filled-in answer; the next run keeps it
await page.evaluate((k) => { const x = JSON.parse(localStorage.getItem(k)); x.infras[0].alignments["spii-interop"]["spii-g1-1"] = { level: "progress", note: "We publish it next month" }; localStorage.setItem(k, JSON.stringify(x)); }, KEY);
await page.reload({ waitUntil: "networkidle" }); await page.waitForSelector("#i-check-run");
await page.click("#i-check-run");
await page.waitForFunction(() => /of your own kept/.test([...document.querySelectorAll(".toast")].map((t) => t.textContent).join(" ")), null, { timeout: 30000 });
d = await db();
check("a person's answer on a checked recommendation is kept on the next run", inf().alignments["spii-interop"]["spii-g1-1"].note === "We publish it next month");
check("the journey marks Interoperability done", (await page.evaluate(() => JSON.parse(localStorage.getItem("spii-journey.v1")).done.check)) === true);

// 1B, same browser: the same infrastructure, on the principles, without the interoperability framework
await page.goto(T1B, { waitUntil: "networkidle" }); await page.waitForSelector("#i-principles .p-row");
const one = await db();
check("1B's address opens the same infrastructure on its Principles step (POSI), its interoperability answers kept apart", /\/principles$/.test(new URL(page.url()).hash) && one.infras.length === 1 && one.activeFw === "posi" && one.activeFw3b === "spii-interop" && one.infras[0].alignments["spii-interop"]["spii-f1"].level === "progress", page.url());
await page.click("#btn-settings"); await page.check("#st-expert"); await page.keyboard.press("Escape"); // the frameworks are expert mode's
await page.click("#btn-framework");
check("1B's Principles step: the principle frameworks, no interoperability framework", !(await page.locator("#fw-select .fw-opt").evaluateAll((os) => os.map((o) => o.dataset.id))).some((id) => /^spii-interop/.test(id)));

// the weekly checks page: the check in this browser on top, a link to assess it in the tool
await page.goto(T3B + "checks/", { waitUntil: "networkidle" });
check("the checks page lists the check from the tool, marked as in this browser", (await page.locator("#rows tr:has(.mine-tag)").count()) === 1);
await page.locator("#rows tr:has(.mine-tag) a.name").click(); await page.waitForSelector("#detail .actions");
const href = await page.locator('#detail a.btn-primary').getAttribute("href");
check("its detail links to the assessment tool for that infrastructure", /\/spii-3b-toolbox-shared-tools\/#check=https%3A%2F%2Ftool\.example\.test%2F&service=example-tool$/.test(href), href);
check("the weekly page no longer has its own answer form", (await page.locator("#detail [data-ans], #detail [data-fill]").count()) === 0);

// an empty browser: 3B's address opens the assessment itself (December 2026 feedback): Your infrastructure, on Interoperability
await page.evaluate(() => localStorage.clear());
await page.goto(T3B, { waitUntil: "networkidle" }); await page.waitForSelector("#i-check-run", { timeout: 15000 });
check("an empty browser: the Interoperability step of “Your infrastructure”, with its scale off by default (as in 1B), without POSI's tour", new URL(page.url()).hash === "#infrastructure/interoperability" && (await page.locator(".tab.infra").innerText()).trim() === "Your infrastructure" && !(await page.isChecked("#i-scale")) && await page.locator("#btn-tour").isHidden(), page.url());
await page.click(".tab.add"); await page.waitForSelector(".routes .route");
check("+ Add infrastructure: the three steps, without POSI's examples", (await page.locator(".routes .route").count()) === 3 && (await page.locator("#a-examples").count()) === 0);
await page.click('[data-new="interop"]'); await page.waitForSelector("#i-check-run");
check("Assess a new infrastructure: its Interoperability step", /\/interoperability$/.test(new URL(page.url()).hash) && /SPII Interop/.test(await page.locator("#i-fw").innerText()), page.url());
check("nothing ran from stored values", (await page.evaluate(() => window.__x)) === undefined);
check("no page errors", errors.length === 0, errors.join(" | "));
await browser.close();
console.log(failures ? failures + " FAILED" : "all passed");
process.exit(failures ? 1 : 0);
