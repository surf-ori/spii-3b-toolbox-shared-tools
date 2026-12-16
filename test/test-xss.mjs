// The 3B page with hostile data: a weekly report whose every field carries HTML, event handlers, javascript:
// links or a quote that tries to leave its attribute, and a check in the browser of a hostile site that puts
// the same into everything the checker reads (links, API catalogue, Server Card, MCP tools, RSL terms).
// Nothing may run, no element may get an on… attribute, and every link must stay http(s), blob or on the page.
//
//   node test/test-xss.mjs      (Playwright with Chromium; the page's own files are served from this checkout)
import { readFileSync, existsSync } from "node:fs";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";

const { chromium } = createRequire(import.meta.url)("playwright");
const ROOT = fileURLToPath(new URL("..", import.meta.url));
const SITE = "https://surf-ori.github.io/spii-3b-toolbox-shared-tools/";
const EVIL = "https://evil.example/";
const X = (n) => `"'><img src=x onerror="window.__xss=${n}"><svg onload="window.__xss=${n}">`;
const JS = (n) => `javascript:window.__xss=${n}`;

const verdicts = { "G1.1": X(1), "G1.2": "valid" };
const index = { services: [{ slug: "evil", name: X(2), address: JS(3), addressSource: X(4), checkedOn: X(5), reachable: false, homeStatus: X(6),
  score: { valid: X(7), checked: X(8), automatic: X(9), manual: X(10), criticalValid: X(11), critical: X(12) },
  summary: { valid: X(13), invalid: 1, "not-found": X(14), "not-applicable": 1 }, verdicts,
  report: SITE + "reports/evil.json", assessment: JS(15), alignmentTool: JS(16), principles: "data:text/html,<script>parent.__xss=17</script>", catalogue: JS(18) }] };
const check = (g, n) => ({ guideline: g + " " + X(n), level: X(n), title: X(n), verdict: X(n), url: JS(n), observed: X(n), warnings: [X(n)] });
const report = { name: X(20), address: JS(21), addressSource: X(22), descriptionUrl: JS(23), reachable: false, homeStatus: X(24), checkedOn: X(25),
  guidelinesVersion: X(26), score: index.services[0].score, summary: index.services[0].summary,
  guidelinesResults: { "G1.1": { verdict: X(27), checks: [check("G1.1", 28)] }, "G1.7": { verdict: "invalid", checks: [check("G1.7", 29), check("G1.7", 30)] } } };

const json = (o) => JSON.stringify(o);
const site = { // what the hostile site answers to the check in the browser (CORS open, so everything is read)
  "": `<!doctype html><title>x</title><link rel="describedby" href="${JS(40)}"><link rel="license" href="${JS(41)}"><link rel="cite-as" href="${X(42)}">`,
  ".well-known/api-catalog": json({ linkset: [{ anchor: EVIL + ".well-known/api-catalog", describedby: [{ href: JS(43), profile: "https://eosc-service-catalogues-specs " + X(43) }] },
    { anchor: X(44), "service-desc": [{ href: JS(45) }, { href: EVIL + "card.json", type: "application/mcp-server-card+json" }],
      describedby: [{ href: EVIL + "c.odcs.yaml", profile: "open-data-contract-standard" }, { href: EVIL + "codemeta.json", profile: "codemeta " + X(46) }] }] }),
  "c.odcs.yaml": `apiVersion: ${X(47)}\nkind: DataContract\nid: ${X(48)}\n`,
  "card.json": json({ name: X(49), version: X(50), description: X(51), remotes: [{ type: "streamable-http", url: EVIL + "mcp" }] }),
  ".well-known/ard.json": json({ entries: [{ type: "application/mcp-server-card+json", url: JS(52) }] }),
  ".well-known/eosc-federation/node": json({ node_endpoint: X(53), capabilities: [{ capability_type: X(54), endpoint: JS(55), version: X(56) }] }),
  "robots.txt": `License: ${EVIL}l.xml`,
  "l.xml": `<rsl xmlns="https://rslstandard.org/rsl"><content url="/"><license><permits>${X(57).replace(/[<>&"']/g, "")}&lt;img src=x onerror=window.__xss=58&gt;</permits></license></content></rsl>`,
};
const mcp = { "server/discover": { result: { supportedVersions: [X(60)] } }, "tools/list": { result: { tools: [{ name: X(61), _meta: { "x/dataContract": JS(62) } }] } } };

const browser = await chromium.launch();
const page = await browser.newPage();
let failures = 0;
const fail = (m) => { failures++; console.log("FAIL " + m); };
if (process.env.DEBUG) page.on("pageerror", (e) => console.log("pageerror " + e.message));
page.on("dialog", (d) => { fail("a dialog opened: " + d.message()); d.dismiss(); });
await page.route("**/*", (route) => {
  const q = route.request(), u = q.url();
  if (u === SITE + "reports/index.json") return route.fulfill({ contentType: "application/json", body: json(index) });
  if (u === SITE + "reports/evil.json") return route.fulfill({ contentType: "application/json", body: json(report) });
  if (u.startsWith(SITE)) {
    const path = ROOT + ((decodeURIComponent(new URL(u).pathname.slice("/spii-3b-toolbox-shared-tools/".length)) || "index.html").replace(/\/$/, "/index.html"));
    if (!existsSync(path)) return route.fulfill({ status: 404, body: "" });
    return route.fulfill({ body: readFileSync(path), contentType: path.endsWith(".html") ? "text/html" : path.endsWith(".js") ? "text/javascript" : "application/json" });
  }
  if (u.startsWith(EVIL)) {
    const cors = { "access-control-allow-origin": "*" };
    if (q.method() === "POST") return route.fulfill({ headers: cors, contentType: "application/json", body: json({ jsonrpc: "2.0", id: 1, ...mcp[JSON.parse(q.postData()).method] }) });
    const body = site[u.slice(EVIL.length)];
    return route.fulfill({ status: body === undefined ? 404 : 200, headers: cors, contentType: u.endsWith(".xml") ? "application/xml" : "text/html", body: body || "" });
  }
  if (u.startsWith("https://surf-ori.github.io/spii-design-system/")) return route.continue(); // the page's own look and menu
  return route.abort();
});

const scan = async (what) => {
  for (const el of await page.locator("#rows tr, #detail a, #detail .obs").all()) await el.hover({ timeout: 300 }).catch(() => {});
  const f = await page.evaluate(() => ({
    xss: window.__xss,
    on: [...document.querySelectorAll("*")].flatMap((e) => [...e.attributes].filter((a) => /^on/i.test(a.name)).map((a) => e.tagName + "[" + a.name + "]")),
    links: [...document.querySelectorAll("a[href]")].map((a) => a.getAttribute("href")).filter((h) => /^\s*[a-z][a-z0-9+.-]*:/i.test(h) && !/^(https?|blob|mailto):/i.test(h)),
    srcs: [...document.querySelectorAll("[src]")].map((e) => e.getAttribute("src")).filter((s) => /^\s*(javascript|data):/i.test(s)),
  }));
  if (f.xss !== undefined) fail(`${what}: script ran (window.__xss = ${f.xss})`);
  if (f.on.length) fail(`${what}: event handler attributes: ${[...new Set(f.on)].join(", ")}`);
  if (f.links.length) fail(`${what}: links that are not http(s), blob or mailto: ${f.links.join(", ")}`);
  if (f.srcs.length) fail(`${what}: javascript: or data: sources: ${f.srcs.join(", ")}`);
};

await page.goto(SITE + "checks/#evil", { waitUntil: "networkidle" });
await page.waitForFunction(() => /Assessment/.test(document.querySelector("#detail").textContent), null, { timeout: 10000 }).catch(() => fail("the weekly report did not open"));
await scan("weekly report");

await page.fill("#live-url", EVIL);
await page.locator("#live button, #live [type=submit]").first().click();
await page.waitForFunction(() => /Checked in your browser just now/.test(document.querySelector("#detail").textContent), null, { timeout: 30000 }).catch(() => fail("the check in the browser did not finish"));
const text = await page.locator("#detail").textContent();
if (!text.includes("onerror")) fail("the hostile texts are not shown as text");
await scan("check in the browser");
await browser.close();
console.log(failures ? `${failures} problem(s)` : "ok: a hostile weekly report and a hostile site checked in the browser are shown as text; no script, no event handlers, no javascript: or data: links");
process.exit(failures ? 1 : 0);
