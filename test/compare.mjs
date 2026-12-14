// checker.js (the browser) and spii_check (Python) must agree: both check the same recorded site, in the
// variants of test/replay.py, and must give the same verdict per guideline. The one difference allowed:
// where the browser may not read a file (no CORS), checker.js says "not-checked".
//
//   node test/compare.mjs            (PYTHON=... to choose the Python with pyyaml and jsonschema)
//
// checker.js runs in Chromium, on a page of another site (https://checker.test). Playwright answers every
// request from the fixture, but would let the page read every answer, so a browser's CORS rule is applied
// here: an answer without Access-Control-Allow-Origin for that site is aborted, which a page sees exactly
// as it sees a CORS refusal (a TypeError). Not modelled: the preflight a browser sends before the POST
// requests of the MCP probe (G4.1, G4.3); those count as readable when the answer itself allows the site.
import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";

const require = createRequire(import.meta.url);
const { chromium } = require("playwright");
const ROOT = fileURLToPath(new URL("..", import.meta.url));
const ORIGIN = "https://checker.test";
const PYTHON = process.env.PYTHON || "python3";
const VARIANTS = ["as-recorded", "broken", "empty", "no-cors", "api-unreachable"];
const ALLOWED = {}; // "variant guideline": "why the two may differ" (none at present)

const browser = await chromium.launch();
let failures = 0;
for (const variant of VARIANTS) {
  const site = JSON.parse(execFileSync(PYTHON, ["test/replay.py", "catalogue", variant], { cwd: ROOT, maxBuffer: 1 << 26 }));
  const page = await browser.newPage();
  page.on("pageerror", (e) => { failures++; console.log(`  ${variant}: page error ${e.message}`); });
  await page.route("**/*", (route) => {
    const q = route.request(), url = q.url();
    if (url === ORIGIN + "/") return route.fulfill({ contentType: "text/html", body: '<!doctype html><script src="/checker.js"></script>' });
    if (url === ORIGIN + "/checker.js") return route.fulfill({ contentType: "text/javascript", body: readFileSync(ROOT + "checker.js") });
    const key = q.method() === "POST" ? `POST ${url} ${JSON.parse(q.postData() || "{}").method || ""}` : `GET ${url}`;
    const r = site.responses[key] || { status: 404, type: "text/html", text: "", cors: "*" };
    if (!r.status || !["*", ORIGIN].includes(r.cors)) return route.abort();
    return route.fulfill({ status: r.status, contentType: r.type || "application/octet-stream", body: r.text });
  });
  await page.goto(ORIGIN + "/");
  const js = await page.evaluate((a) => window.SPIICheck.check(a), site.address);
  await page.close();

  const py = Object.fromEntries(site.report.results.map((r) => [r.guideline, r.verdict]));
  const br = Object.fromEntries(js.results.map((r) => [r.guideline, r.verdict]));
  const unreadable = Object.values(site.responses).some((r) => !r.status || !["*", ORIGIN].includes(r.cors));
  const ids = [...new Set([...Object.keys(py), ...Object.keys(br)])];
  const diff = ids.filter((g) => py[g] !== br[g] && !(unreadable && br[g] === "not-checked") && !ALLOWED[`${variant} ${g}`]);
  const notChecked = ids.filter((g) => br[g] === "not-checked").length;
  if (unreadable && !notChecked) diff.push("(nothing not-checked, though the browser could not read the site)");
  failures += diff.length;
  console.log(`${diff.length ? "FAIL" : "ok  "} ${variant}: ${ids.length} guidelines, ${ids.length - diff.length} agree` +
    (notChecked ? `, ${notChecked} not-checked in the browser` : ""));
  for (const g of diff) console.log(`       ${g}: Python ${py[g]}, browser ${br[g]}`);
}
await browser.close();
process.exit(failures ? 1 : 0);
