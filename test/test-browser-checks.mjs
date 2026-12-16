// Checks run in the browser are kept in this browser and shown in the table, marked "in this browser":
// the latest per service or address, opened again like a fresh check, removable. A stored entry is
// treated as untrusted (another page on the same site could have written it).
//
//   node test/test-browser-checks.mjs      (Playwright with Chromium; the page's own files are served from this checkout)
import { readFileSync, existsSync } from "node:fs";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";

const { chromium } = createRequire(import.meta.url)("playwright");
const ROOT = fileURLToPath(new URL("..", import.meta.url));
const SITE = "https://surf-ori.github.io/spii-3b-toolbox-shared-tools/";
const OTHER = "https://example.test/";
let failures = 0;
const check = (name, ok, detail = "") => { if (!ok) failures++; console.log((ok ? "PASS  " : "FAIL  ") + name + (ok ? "" : "  -> " + detail)); };

const browser = await chromium.launch();
const ctx = await browser.newContext();
await ctx.route("**/*", (route) => {
  const u = route.request().url();
  if (u.startsWith(SITE)) {
    const path = ROOT + ((decodeURIComponent(new URL(u).pathname.slice("/spii-3b-toolbox-shared-tools/".length)) || "index.html").replace(/\/$/, "/index.html"));
    if (!existsSync(path)) return route.fulfill({ status: 404, body: "" });
    return route.fulfill({ body: readFileSync(path), contentType: path.endsWith(".html") ? "text/html" : path.endsWith(".js") ? "text/javascript" : "application/json" });
  }
  if (u.startsWith(OTHER)) // a site without machine interfaces, readable from the browser
    return route.fulfill({ status: new URL(u).pathname === "/" ? 200 : 404, headers: { "access-control-allow-origin": "*" }, contentType: "text/html", body: "<!doctype html><title>Example</title>" });
  if (u.startsWith("https://surf-ori.github.io/spii-design-system/")) return route.continue();
  return route.abort();
});
const page = await ctx.newPage();
const errors = [];
page.on("pageerror", (e) => errors.push(e.message));
const mineRows = () => page.locator("#rows tr:has(.mine-tag)");
const runCheck = async () => {
  await page.fill("#live-url", OTHER);
  await page.locator("#live button").first().click();
  await page.waitForFunction(() => /Checked in your browser just now/.test(document.querySelector("#detail").textContent), null, { timeout: 20000 });
};

await page.goto(SITE + "checks/", { waitUntil: "networkidle" });
const weekly = await page.locator("#rows tr").count();
check("no browser checks yet: only the weekly ones", (await mineRows().count()) === 0 && weekly >= 16, String(weekly));
await runCheck();
check("a browser check is kept and shown at the top of the table, marked", (await mineRows().count()) === 1 && (await page.locator("#rows tr").first().locator(".mine-tag").count()) === 1 && (await page.locator("#rows tr").count()) === weekly + 1);
check("its address is in the page's address (#mine-…), its row selected", new URL(page.url()).hash === "#mine-example-test" && (await page.locator("#rows tr.sel .mine-tag").count()) === 1, page.url());
check("the count above the table says so", /1 checked in this browser/.test(await page.locator("#meta").innerText()), await page.locator("#meta").innerText());

await page.reload({ waitUntil: "networkidle" });
await page.waitForFunction(() => /Checked in this browser on/.test(document.querySelector("#detail").textContent), null, { timeout: 10000 }).catch(() => {});
check("after a reload: still in the table, and opened again from its address", (await mineRows().count()) === 1 && /Checked in this browser on \d{4}-\d{2}-\d{2}/.test(await page.locator("#detail").innerText()));
check("opened again: the download and Remove are there, and no link that sends the guidelines to 1B", (await page.locator('#detail a[href*="spii-1b-principles-alignment-tool"]').count()) === 0 && (await page.locator("#detail a[download]").count()) === 1 && (await page.locator("#detail [data-drop]").count()) === 1);

await runCheck();
check("checked again: still one row (the latest per address)", (await mineRows().count()) === 1);

await page.locator("#detail [data-drop]").click();
check("Remove: the row is gone, the detail closed, the weekly rows stay", (await mineRows().count()) === 0 && (await page.locator("#detail").isHidden()) && (await page.locator("#rows tr").count()) === weekly);

// stored entries are untrusted: a bad id is ignored, a hostile name is text
const X = `"'><img src=x onerror="window.__x=1"><svg onload="window.__x=1">`;
await page.evaluate((X) => localStorage.setItem("spii-3b.browser-checks.v1", JSON.stringify([
  { slug: "mine-hostile", report: { name: X, address: "javascript:window.__x=2", checkedOn: X, summary: { valid: X }, score: { valid: X, checked: X, automatic: X }, guidelinesResults: { "G1.1": { verdict: X, checks: [{ guideline: "G1.1", verdict: X, observed: X, warnings: [X] }] } } } },
  { slug: '"><img src=x onerror="window.__x=3">', report: { name: "bad id", guidelinesResults: {} } },
  "not an entry", null,
])), X);
await page.goto(SITE + "checks/#mine-hostile", { waitUntil: "networkidle" });
await page.reload({ waitUntil: "networkidle" }); // only the # changed: no new page load
await page.waitForTimeout(500);
for (const el of await page.locator("#rows tr:has(.mine-tag), #detail a, #detail .obs").all()) await el.hover({ timeout: 300 }).catch(() => {});
const f = await page.evaluate(() => ({
  x: window.__x, rows: document.querySelectorAll("#rows tr .mine-tag").length,
  on: [...document.querySelectorAll("*")].some((e) => [...e.attributes].some((a) => /^on/i.test(a.name))),
  js: [...document.querySelectorAll("a[href]")].some((a) => /^\s*(javascript|data):/i.test(a.getAttribute("href"))),
}));
check("stored entries: a bad id is ignored, a hostile one is shown as text only", f.rows === 1 && f.x === undefined && !f.on && !f.js, JSON.stringify(f));
check("no page errors", errors.length === 0, JSON.stringify(errors));

await browser.close();
console.log(failures ? failures + " failed" : "all passed");
process.exit(failures ? 1 : 0);
