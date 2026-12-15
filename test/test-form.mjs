// The assessment form in 3B: an answer per recommendation, filled in from the check where it can be,
// a person's own answer never overwritten, saved as you go, answers given in 1B before taken over,
// and stored answers treated as untrusted (shown as text only).
//
//   node test/test-form.mjs      (Playwright with Chromium; the page's own files are served from this checkout)
import { readFileSync, existsSync } from "node:fs";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";

const { chromium } = createRequire(import.meta.url)("playwright");
const ROOT = fileURLToPath(new URL("..", import.meta.url));
const SITE = "https://surf-ori.github.io/spii-3b-toolbox-shared-tools/";
const OTHER = "https://example.test/";
let failures = 0;
const check = (name, ok, detail = "") => { if (!ok) failures++; console.log((ok ? "PASS  " : "FAIL  ") + name + (ok ? "" : "  -> " + detail)); };
const IDX = JSON.parse(readFileSync(ROOT + "reports/index.json", "utf8"));
const SVC = IDX.services.find((s) => s.serviceId && s.summary.valid > 0 && s.summary["not-found"] > 0) || IDX.services[0];
const SID = SVC.serviceId;

const browser = await chromium.launch();
const ctx = await browser.newContext();
await ctx.route("**/*", (route) => {
  const u = route.request().url();
  if (u.startsWith(SITE)) {
    const path = ROOT + (decodeURIComponent(new URL(u).pathname.slice("/spii-3b-toolbox-shared-tools/".length)) || "index.html");
    if (!existsSync(path)) return route.fulfill({ status: 404, body: "" });
    return route.fulfill({ body: readFileSync(path), contentType: path.endsWith(".html") ? "text/html" : path.endsWith(".js") ? "text/javascript" : "application/json" });
  }
  if (u.startsWith(OTHER)) return route.fulfill({ status: new URL(u).pathname === "/" ? 200 : 404, headers: { "access-control-allow-origin": "*" }, contentType: "text/html", body: "<!doctype html><title>Example</title>" });
  if (u.startsWith("https://surf-ori.github.io/spii-design-system/")) return route.continue();
  return route.abort();
});
const page = await ctx.newPage();
const errors = [];
page.on("pageerror", (e) => errors.push(e.message));
const stored = () => page.evaluate((sid) => ((JSON.parse(localStorage.getItem("spii-3b.answers.v1")) || {})[sid] || {}).answers || {}, SID);
const openService = async () => {
  await page.goto(SITE + "#" + SVC.slug);
  await page.waitForSelector("#detail [data-ans]", { timeout: 15000 });
};

// answers given in 1B before (its framework spii-interop, in the joint summary's parts) are taken over
await page.goto(SITE);
await page.evaluate((sid) => {
  localStorage.setItem("spii-dossier.parts.v1", JSON.stringify({ [sid]: { principles: { report: { frameworks: { "spii-interop": {
    "spii-f1": { status: "progress", notes: "DOIs for datasets, not yet for software" },
    "spii-g1-1": { status: "compliant", notes: "Checked automatically by SPII 3B. Not a person's answer." } } } } } } }));
}, SID);
await openService();
let a = await stored();
check("form: an answer field and What to do for each of the 36 recommendations", (await page.locator("#detail [data-ans]").count()) === 36 && (await page.locator("#detail details.todo").count()) === 36);
check("form: Part B (research objects) and Part C (the service), each with its GORC elements", (await page.locator("#detail .part h3").allInnerTexts()).join("|") === "Part B · Research objects|Part C · The service" && (await page.locator("#detail .part svg .spii-gorc-cell.is-lit").count()) === 6, await page.locator("#detail .part h3").allInnerTexts());
check("form: What to do holds the concrete steps from the guidelines", /\/\.well-known\/api-catalog/.test(await page.locator('#detail .rec:has([data-ans="G1.1"]) details.todo').textContent()));
check("1B's earlier answers are taken over, 3B's own copy is not", a.F1 && a.F1.level === "progress" && a.F1.by === "person" && /not yet for software/.test(a.F1.note) && !a["G1.1"], JSON.stringify(a));

// fill in from the report shown (the weekly check)
await page.locator('#detail [data-ans="F2"]').selectOption("compliant");
await page.locator('#detail [data-note="F2"]').fill("All six fields are required in the deposit form");
await page.locator('#detail [data-note="F2"]').dispatchEvent("change");
await page.click("#detail [data-fill]");
await page.waitForSelector(".toast");
a = await stored();
const verdicts = SVC.verdicts, expected = Object.keys(verdicts).filter((g) => /^[A-Z]{1,3}\d+(\.\d+)?$/.test(g) && ["valid", "invalid", "not-found", "not-applicable"].includes(verdicts[g]));
const map = { "valid": "compliant", "invalid": "progress", "not-found": "non-compliant", "not-applicable": "na" };
check("fill in: every checked recommendation gets the answer of its verdict, marked as from the check", expected.length > 5 && expected.every((g) => a[g] && a[g].by === "check" && a[g].level === map[verdicts[g]] && /^Checked automatically by SPII 3B\./.test(a[g].note)), JSON.stringify(expected.map((g) => [g, verdicts[g], a[g]])).slice(0, 400));
check("fill in: the person's answers stay (F1 from 1B, F2 typed here)", a.F1.level === "progress" && a.F2.level === "compliant" && a.F2.by === "person" && /deposit form/.test(a.F2.note));
check("fill in: the page shows the answers and the progress", (await page.locator(`#detail [data-ans="${expected[0]}"]`).inputValue()) === map[verdicts[expected[0]]] && /Answered \d+ of 36/.test(await page.locator("#detail .progress").innerText()));

// overrule a filled-in answer, fill in again: the person's answer stays
const g0 = expected[0];
await page.locator(`#detail [data-ans="${g0}"]`).selectOption("na");
await page.click("#detail [data-fill]");
a = await stored();
check("overruled: a person's answer on a checked recommendation is kept on the next fill-in", a[g0].level === "na" && a[g0].by === "person", JSON.stringify(a[g0]));
check("toast says how many of your own answers were kept", /of your own answers kept/.test((await page.locator(".toast").last().innerText())));

// saved as you go: after a reload the answers are there
await page.reload(); await page.waitForSelector("#detail [data-ans]");
check("after a reload: the answers and notes are still there", (await page.locator('#detail [data-ans="F2"]').inputValue()) === "compliant" && /deposit form/.test(await page.locator('#detail [data-note="F2"]').inputValue()) && (await page.locator(`#detail [data-ans="${g0}"]`).inputValue()) === "na");
const part = await page.evaluate((sid) => ((JSON.parse(localStorage.getItem("spii-dossier.parts.v1")) || {})[sid] || {}).interoperability, SID);
check("the answers go into the joint summary (every SPII tool exports them)", part && part.answers && part.answers.F2 && part.answers.F2.level === "compliant");

// run the checks in the browser and fill in, for an address
await page.goto(SITE);
await page.fill("#live-url", OTHER);
await page.locator("#live button").first().click();
await page.waitForFunction(() => /Checked in your browser just now/.test(document.querySelector("#detail").textContent), null, { timeout: 20000 });
await page.click("#detail [data-run-fill]");
await page.waitForFunction(() => /answers filled in from the check/.test([...document.querySelectorAll(".toast")].map((t) => t.textContent).join(" ")), null, { timeout: 20000 });
const own = await page.evaluate(() => { const all = JSON.parse(localStorage.getItem("spii-3b.answers.v1")) || {}; const k = Object.keys(all).find((x) => /^address:example-test/.test(x)); return k ? all[k].answers : null; });
check("Run the checks and fill in: an address checked in the browser gets its answers (G1.1 not found)", own && own["G1.1"] && own["G1.1"].level === "non-compliant" && own["G1.1"].by === "check", JSON.stringify(own).slice(0, 300));

// stored answers are untrusted: shown as text only
await page.evaluate((sid) => {
  const all = JSON.parse(localStorage.getItem("spii-3b.answers.v1")) || {};
  all[sid] = { name: "<img src=x onerror=window.__xss=1>", answers: { F3: { level: "<img src=x onerror=window.__xss=2>", note: "</textarea><img src=x onerror=window.__xss=3>", by: "person" }, "G1.1\"><img src=x onerror=window.__xss=4>": { level: "compliant", note: "x" } } };
  localStorage.setItem("spii-3b.answers.v1", JSON.stringify(all));
}, SID);
await openService();
await page.waitForTimeout(500);
check("hostile stored answers: no script ran, the note is text, a bad level or id is dropped", (await page.evaluate(() => window.__xss)) === undefined && (await page.locator("#detail img").count()) === 0 && /<\/textarea><img/.test(await page.locator('#detail [data-note="F3"]').inputValue()) && (await page.locator('#detail [data-ans="F3"]').inputValue()) === "");
check("no page errors", errors.length === 0, errors.join(" | "));
await browser.close();
console.log(failures ? failures + " FAILED" : "all passed");
process.exit(failures ? 1 : 0);
