/* SPII 3B: the interoperability check, in the browser.
   The same checks and verdicts as spii_check/ in this repository (section 9 of the SPII 3A guidelines),
   but run with the browser's fetch. A browser may only read another site's files when that site allows it
   with CORS (G1.8); what it may not read is "not-checked", never "not-found". The full check, without that
   limit, runs in the 3B workflow. test/compare.mjs checks that the two give the same verdicts.
   SPIICheck.check(address, {bundle, descUrl}) -> report with results[] like spii_check.py.
   SPIICheck.summarise(report, framework) -> the report shape of tools/assess.py (guidelinesResults, score). */
(function () {
  "use strict";
  var GUIDELINES = "https://surf-ori.github.io/spii-3a-capabilities-interoperability/guidelines/";
  var CARD_TYPE = "application/mcp-server-card+json", MCP_VERSION = "2026-07-28";
  var STAGES = ["conceptualise", "plan", "fund", "collect", "process", "analyse", "store", "publish", "preserve", "share", "access", "transform", "assessment"];
  var EEN_REQUIRED = ["id", "name", "webpage", "description", "scientificDomains", "categories", "targetUsers", "languageAvailabilities", "trl", "orderType"];
  function prop(name) { return new RegExp("property:\\s*[\"']?(" + name + ")[\"']?\\s*$", "m"); }  // a custom property of an ODCS contract
  var CONTRACT_MARKS = { "fundamentals": { test: function (t) { return /^id:\s*\S/m.test(t) && /^name:\s*\S/m.test(t) && /^version:\s*\S/m.test(t) && /^status:\s*\S/m.test(t) && /^\s+purpose:\s*\S/m.test(t); } },
    "terms of use": /^\s+usage:\s*\S/m, "schema": { test: function (t) { return /^schema:/m.test(t) && /^\s+properties:/m.test(t); } },
    "team": /^team:/m, "support": { test: function (t) { return /^support:/m.test(t) && /^\s+(- )?url:\s*\S/m.test(t); } }, "servers": /^\s+location:\s*\S/m,
    "SPII terms": { test: function (t) { return prop("spiiResearchObjectType").test(t) && prop("spiiInteractionType").test(t) && prop("spiiResearchActivities").test(t); } } };  // as spii_check's CONTRACT_FIELDS (SPII 3A G3.2, draft 0.5: the core sections of ODCS)
  var NOT_READ = "the browser was not allowed to read it (the site sends no CORS header) or could not reach it";

  function result(g, level, title, verdict, url, observed, warnings) { return { guideline: g, level: level, title: title, verdict: verdict, url: url || "", observed: observed || "", warnings: warnings || [] }; }
  function join(u, base) { try { return new URL(u, base).href; } catch (e) { return ""; } }
  function get(url, opts) {
    if (!url) return Promise.resolve({ url: url, status: 0, read: false, text: "", type: "" });
    var ctl = new AbortController(), timer = setTimeout(function () { ctl.abort(); }, 12000);
    return fetch(url, Object.assign({ redirect: "follow", signal: ctl.signal, credentials: "omit" }, opts || {}))
      .then(function (r) { return r.text().then(function (t) { clearTimeout(timer); return { url: url, status: r.status, read: true, text: t, type: r.headers.get("content-type") || "" }; }); })
      .catch(function () { clearTimeout(timer); return { url: url, status: 0, read: false, text: "", type: "" }; });
  }
  function json(r) { try { return JSON.parse(r.text); } catch (e) { return null; } }
  function pageLinks(html, base) {
    var out = {};
    if (!html) return out;
    new DOMParser().parseFromString(html, "text/html").querySelectorAll("link[rel][href]").forEach(function (l) {
      l.getAttribute("rel").split(/\s+/).forEach(function (rel) { (out[rel] = out[rel] || []).push({ href: join(l.getAttribute("href"), base), type: l.getAttribute("type") || "", profile: l.getAttribute("profile") || "" }); });
    });
    return out;
  }
  // a fetch that failed in the browser: "not-checked", whatever the guideline
  function unread(g, level, title, url) { return result(g, level, title, "not-checked", url, "Not checked: " + NOT_READ + "."); }

  async function check(address, opt) {
    opt = opt || {};
    address = /\/$/.test(address) ? address : address + "/";
    var out = [], readable = {};
    var note = function (r) { if (r.url && r.read && r.status === 200) readable[r.url] = true; return r; };
    var home = note(await get(address));
    var page = pageLinks(home.status === 200 ? home.text : "", address);
    var sp = {}; Object.keys(page).forEach(function (k) { sp[k] = page[k].map(function (l) { return l.href; }); });

    // G1.1 API catalogue
    var catUrl = join(".well-known/api-catalog", address), cat = note(await get(catUrl)), linkset = [], apis = [];
    if (!cat.read) out.push(unread("G1.1", "critical", "API catalogue", catUrl));
    else if (cat.status !== 200) out.push(result("G1.1", "critical", "API catalogue", "not-found", catUrl, "HTTP " + cat.status));
    else {
      var cj = json(cat);
      if (!cj || !Array.isArray(cj.linkset)) out.push(result("G1.1", "critical", "API catalogue", "invalid", catUrl, "not a Link Set (JSON with linkset)"));
      else {
        linkset = cj.linkset; apis = linkset.filter(function (e) { return !/\/\.well-known\/api-catalog$/.test(e.anchor || ""); });
        var und = apis.filter(function (e) { return !(e["service-desc"] || e["service-doc"]); }).map(function (e) { return e.anchor; });
        out.push(result("G1.1", "critical", "API catalogue", und.length ? "invalid" : "valid", catUrl, apis.length + " interfaces; without service-desc or service-doc: " + (und.join(", ") || "none"),
          /linkset\+json/.test(cat.type) ? [] : ["served as " + (cat.type || "?") + "; RFC 9727 asks application/linkset+json"]));
      }
    }
    var links = function (rel, anchorEnd) { var r = []; linkset.forEach(function (e) { if (!anchorEnd || (e.anchor || "").slice(-anchorEnd.length) === anchorEnd) (e[rel] || []).forEach(function (l) { r.push(Object.assign({}, l, { href: join(l.href, catUrl) })); }); }); return r; };

    // G1.2 service description (and G2 when the address is all we have); not found only when both places to look were read
    var blind = !cat.read || !home.read;
    var described = links("describedby", "/.well-known/api-catalog").filter(function (l) { return /eosc-service-catalogues-specs/.test(l.profile || ""); }).map(function (l) { return l.href; });
    var descUrl = described[0] || (sp.describedby || []).filter(function (u) { return /\.json$/.test(u); })[0] || "";
    var desc = descUrl ? note(await get(descUrl)) : { status: 404, read: true }, bundle = desc.status === 200 ? json(desc) : null;
    if (descUrl ? !desc.read : blind) out.push(unread("G1.2", "critical", "Service description linked", descUrl || catUrl));
    else out.push(result("G1.2", "critical", "Service description linked", !descUrl ? "not-found" : bundle && described.length && (sp.describedby || []).indexOf(descUrl) >= 0 ? "valid" : "invalid",
      descUrl, "from the API catalogue: " + !!described.length + "; from the home page: " + (sp.describedby || []).some(function (u) { return /\.json$/.test(u); }) + "; HTTP " + desc.status));
    if (opt.bundle) out = out.concat(describe(opt.bundle, opt.descUrl || descUrl));
    else if (bundle) out = out.concat(describe(bundle, descUrl).filter(function (r) { return r.guideline !== "G2.5"; }));
    else ["G2.1|critical|EOSC service profile", "G2.2|critical|Service classification", "G2.3|important|Place on the landscape", "G2.4|important|Machine interfaces in the description"].forEach(function (x) {
      x = x.split("|"); out.push((descUrl ? !desc.read : blind) ? unread(x[0], x[1], x[2], descUrl || catUrl) : result(x[0], x[1], x[2], "not-found", descUrl));
    });

    // G1.3 Signposting
    if (!home.read) out.push(unread("G1.3", "important", "Signposting", address));
    else {
      var wanted = ["cite-as", "describedby", "item", "license", "type", "author"], found = wanted.filter(function (r) { return sp[r]; });
      out.push(result("G1.3", "important", "Signposting", found.indexOf("describedby") >= 0 && found.indexOf("license") >= 0 ? "valid" : found.length ? "invalid" : "not-found", address,
        "found (as <link> elements; HTTP Link headers cannot be read by a browser unless exposed): " + (found.join(", ") || "none"), wanted.filter(function (r) { return found.indexOf(r) < 0; }).map(function (r) { return "no " + r; })));
    }

    // G1.4, G3.1, G3.2 data contracts
    var contracts = Array.from(new Set(links("describedby").filter(function (l) { return /open-data-contract-standard/.test(l.profile || "") || /\.odcs\./.test(l.href); }).map(function (l) { return l.href; })));
    out.push(cat.read || contracts.length ? result("G1.4", "important", "Data contracts listed", contracts.length ? "valid" : "not-found", catUrl, contracts.length + " contract(s)") : unread("G1.4", "important", "Data contracts listed", catUrl));
    if (!contracts.length) {
      out.push(cat.read ? result("G3.1", "critical", "Data contract (ODCS)", "not-found", catUrl) : unread("G3.1", "critical", "Data contract (ODCS)", catUrl));
      out.push(cat.read ? result("G3.2", "critical", "Contract contents", "not-found", catUrl) : unread("G3.2", "critical", "Contract contents", catUrl));
    } else {
      var bad = {}, gaps = {}, unreadable = [];
      for (var i = 0; i < contracts.length; i++) {
        var r = note(await get(contracts[i]));
        if (!r.read) { unreadable.push(contracts[i]); continue; }
        var ok = r.status === 200 && /^apiVersion:/m.test(r.text) && /^kind:\s*DataContract/m.test(r.text);
        if (!ok) bad[contracts[i]] = r.status !== 200 ? "HTTP " + r.status : "no apiVersion or kind: DataContract";
        gaps[contracts[i]] = Object.keys(CONTRACT_MARKS).filter(function (k) { return !CONTRACT_MARKS[k].test(r.text); });
      }
      var badN = Object.keys(bad).length, miss = Object.keys(gaps).filter(function (u) { return gaps[u].length; });
      out.push(unreadable.length === contracts.length ? unread("G3.1", "critical", "Data contract (ODCS)", contracts.join(", ")) :
        result("G3.1", "critical", "Data contract (ODCS)", badN ? "invalid" : "valid", contracts.join(", "), contracts.length + " contract(s); with errors: " + (badN ? JSON.stringify(bad) : "none") + " (the browser reads the YAML as text; the full check validates it against the ODCS schema)"));
      out.push(unreadable.length === contracts.length ? unread("G3.2", "critical", "Contract contents", contracts.join(", ")) :
        result("G3.2", "critical", "Contract contents", miss.length ? "invalid" : "valid", contracts.join(", "), "missing: " + (miss.length ? miss.map(function (u) { return u + ": " + gaps[u].join(", "); }).join("; ") : "none")));
    }

    // A1 and G2.6
    var descs = Array.from(new Set(links("service-desc").filter(function (l) { return l.type !== CARD_TYPE; }).map(function (l) { return l.href; }))).sort(), okA = [], unreadA = 0;
    for (var j = 0; j < descs.length; j++) { var d = note(await get(descs[j])); if (!d.read) { unreadA++; continue; } var dj = d.status === 200 ? json(d) : null; okA.push(!!(dj && dj.openapi)); }
    out.push(descs.length && unreadA === descs.length ? unread("A1", "critical", "Metadata retrievable through a documented API", descs.join(", ")) :
      result("A1", "critical", "Metadata retrievable through a documented API", okA.length && okA.every(Boolean) ? "valid" : descs.length ? "invalid" : cat.read ? "not-found" : "not-checked", descs.join(", "),
        "OpenAPI documents that parse: " + okA.filter(Boolean).length + " of " + descs.length + (unreadA ? "; not readable in the browser: " + unreadA : "")));
    var dcatOk = null, dcatNote = "no DCAT catalogue among the interfaces";
    for (var k = 0; k < apis.length; k++) {
      var a = note(await get(apis[k].anchor));
      if (a.status === 200 && /ld\+json/.test(a.type)) { var b = json(a) || {}, svc = b["dcat:service"] || {}; dcatOk = b["@type"] === "dcat:Catalog" && !!svc["dcat:endpointURL"] && !!svc["dcat:endpointDescription"]; dcatNote = apis[k].anchor + ": dcat:Catalog with a dcat:DataService, endpoint URL and description: " + dcatOk; break; }
    }
    var code = links("describedby").filter(function (l) { return /codemeta/.test(l.profile || ""); }).map(function (l) { return l.href; });
    var codeOk = code.length ? (note(await get(code[0]))).status === 200 : false;
    out.push(result("G2.6", "important", "DCAT for services, CodeMeta for software", dcatOk && codeOk ? "valid" : dcatOk === null && !code.length ? (cat.read ? "not-found" : "not-checked") : "invalid", catUrl, dcatNote + "; CodeMeta: " + (codeOk ? code[0] : "not found")));

    // G1.5 inbox, G1.7 well-known addresses
    var inbox = sp["http://www.w3.org/ns/ldp#inbox"] || [];
    out.push(home.read ? result("G1.5", "important", "An inbox for notifications", inbox.length ? "valid" : "not-found", address, "ldp:inbox: " + (inbox.join(", ") || "none")) : unread("G1.5", "important", "An inbox for notifications", address));
    var wk = [["resourcesync", "ResourceSync"], ["void", "VoID"], ["openid-configuration", "OpenID Connect discovery"], ["oauth-protected-resource", "OAuth protected resource metadata"], ["security.txt", "security.txt"]];
    for (var w = 0; w < wk.length; w++) {
      var u = join(".well-known/" + wk[w][0], address), rr = note(await get(u));
      var valid = rr.status === 200 && (wk[w][0] === "security.txt" ? /Contact:/.test(rr.text) : rr.text.trim() !== "");
      out.push(!rr.read ? unread("G1.7 " + wk[w][0], "useful", wk[w][1], u) :
        result("G1.7 " + wk[w][0], "useful", wk[w][1], valid ? "valid" : rr.status === 200 ? "invalid" : "not-applicable", u, "HTTP " + rr.status + " (a 404 means the function is not offered)"));
    }
    var nu = join(".well-known/eosc-federation/node", address), nr = note(await get(nu));
    if (!nr.read) out.push(unread("G1.7 eosc-federation/node", "useful", "EOSC Node discovery file", nu));
    else if (nr.status !== 200) out.push(result("G1.7 eosc-federation/node", "useful", "EOSC Node discovery file", "not-applicable", nu, "HTTP " + nr.status + ": not an EOSC Node"));
    else { var node = json(nr) || {}, caps = node.capabilities || [], badc = caps.filter(function (c) { return !(c.capability_type && c.endpoint && c.version); });
      out.push(result("G1.7 eosc-federation/node", "useful", "EOSC Node discovery file", node.node_endpoint && caps.length && !badc.length ? "valid" : "invalid", nu, caps.length + " capabilities (EOSC Beyond D8.2 fields: " + (badc.length ? "missing in " + badc.length : "all") + ")")); }

    // G4 agents
    out = out.concat(await agents(address, links, sp, catUrl, cat.read, note));

    // G1.8 readable from the browser: everything that answered above was read across sites
    var files = [catUrl, descUrl].concat(contracts).filter(Boolean), tried = files.length, readN = files.filter(function (f) { return readable[f]; }).length;
    out.push(result("G1.8", "useful", "Readable from the browser (CORS)", readN && readN === tried ? "valid" : readN ? "invalid" : "not-found", catUrl,
      "files this page could read from another site: " + readN + " of " + tried + " (the API catalogue, the service description and the data contracts that were found)"));

    var verdicts = out.map(function (r) { return r.verdict; }), summary = {};
    ["valid", "invalid", "not-found", "not-checked", "not-applicable"].forEach(function (v) { summary[v] = verdicts.filter(function (x) { return x === v; }).length; });
    return { subject: address, guidelines: GUIDELINES, guidelinesVersion: "draft 0.3", checkedOn: new Date().toISOString().slice(0, 19) + "Z", checker: "checker.js (in the browser)", summary: summary, results: out, homeRead: home.read, homeStatus: home.status };
  }

  async function agents(address, links, sp, catUrl, catRead, note) {
    var out = [];
    var ardUrl = (sp.ard || [join(".well-known/ard.json", address)])[0], ard = note(await get(ardUrl)), entries = ard.status === 200 ? ((json(ard) || {}).entries || []) : [];
    var cardUrls = links("service-desc").filter(function (l) { return l.type === CARD_TYPE; }).map(function (l) { return l.href; });
    var fromArd = entries.filter(function (e) { return e.type === CARD_TYPE && e.url; }).map(function (e) { return e.url; });
    var card = null, cardErr = ["no MCP Server Card"], cardUnread = false;
    var all = Array.from(new Set(cardUrls.concat(fromArd)));
    for (var i = 0; i < all.length; i++) { var c = note(await get(all[i])); if (!c.read) cardUnread = true; var cj = c.status === 200 ? json(c) : null; if (cj) { card = cj; cardErr = ["name", "version", "description"].filter(function (k) { return !cj[k]; }).map(function (k) { return k + " missing"; }); break; } }
    var blind = !card && (!catRead || !ard.read || cardUnread);  // no Server Card found, but not every place to look was read
    out.push(result("G4.2", "useful", "Agent access pointed to", cardUrls.length && card && !cardErr.length ? "valid" : card ? "invalid" : blind ? "not-checked" : "not-found", catUrl,
      "Server Card from the API catalogue: " + !!cardUrls.length + "; from ard.json: " + !!fromArd.length + (ard.read ? "" : " (ard.json: " + NOT_READ + ")") + "; errors: " + (cardErr.slice(0, 2).join(", ") || "none"), fromArd.length ? [] : ["no ARD entry (/.well-known/ard.json or rel=ard)"]));
    var endpoint = ((card || {}).remotes || []).filter(function (r) { return r.type === "streamable-http"; }).map(function (r) { return r.url; })[0] || "";
    var found = null, tools = [], mcpRead = true;
    if (endpoint) {
      var call = function (method) {
        var meta = { "io.modelcontextprotocol/protocolVersion": MCP_VERSION, "io.modelcontextprotocol/clientCapabilities": {}, "io.modelcontextprotocol/clientInfo": { name: "spii-3b-browser", version: "1" } };
        return get(endpoint, { method: "POST", headers: { "Content-Type": "application/json", "Accept": "application/json, text/event-stream", "MCP-Protocol-Version": MCP_VERSION, "Mcp-Method": method },
          body: JSON.stringify({ jsonrpc: "2.0", id: 1, method: method, params: { _meta: meta } }) });
      };
      var d = await call("server/discover"); mcpRead = d.read; found = d.status === 200 ? (json(d) || {}).result : null;
      if (found) { var t = await call("tools/list"); tools = ((json(t) || {}).result || {}).tools || []; }
    }
    out.push(endpoint && !mcpRead ? unread("G4.1", "useful", "An MCP server", endpoint) :
      result("G4.1", "useful", "An MCP server", found && tools.length ? "valid" : endpoint ? "invalid" : blind ? "not-checked" : "not-found", endpoint,
        "server/discover: " + (found ? "answered" : "no answer") + "; tools: " + JSON.stringify(tools.map(function (x) { return x.name; }))));
    var contracts = {}; tools.forEach(function (x) { contracts[x.name] = Object.keys(x._meta || {}).filter(function (k) { return /\/dataContract$/.test(k); }).map(function (k) { return x._meta[k]; })[0] || null; });
    out.push(result("G4.3", "useful", "Contracts behind the tools", !tools.length ? ((endpoint ? !mcpRead : blind) ? "not-checked" : "not-found") : Object.values(contracts).every(Boolean) ? "valid" : "invalid", endpoint, "tool _meta <prefix>/dataContract: " + (tools.length ? JSON.stringify(contracts) : "no tools")));
    var prmUrl = join(".well-known/oauth-protected-resource", address), prm = note(await get(prmUrl));
    out.push(!prm.read ? unread("G4.4", "useful", "Access and limits", prmUrl) : result("G4.4", "useful", "Access and limits", prm.status === 200 ? "valid" : found ? "not-applicable" : (endpoint ? !mcpRead : blind) ? "not-checked" : "not-found", prmUrl,
      prm.status === 200 ? "protected resource metadata found" : found ? "the MCP server answers without sign-in: public and read-only, no OAuth needed" : "HTTP " + prm.status));
    var robotsUrl = join("robots.txt", address), robots = note(await get(robotsUrl));
    var rsl = (robots.status === 200 ? (robots.text.match(/^license:\s*(\S+)/gim) || []).map(function (l) { return l.split(/:\s*/).slice(1).join(":").trim(); }) : []).concat((sp.license || []).filter(function (u) { return /\.xml$/.test(u); }));
    var verdict = robots.read ? "not-found" : "not-checked", obs = robots.read ? "no License: line in robots.txt and no RSL license link" : "robots.txt: " + NOT_READ;
    for (var j = 0; j < rsl.length; j++) {
      var x = note(await get(rsl[j]));
      if (!x.read) { verdict = "not-checked"; obs = rsl[j] + ": " + NOT_READ; break; }
      var doc = x.status === 200 ? new DOMParser().parseFromString(x.text, "application/xml") : null, root = doc && doc.documentElement;
      var ok = !!root && root.localName === "rsl" && root.namespaceURI === "https://rslstandard.org/rsl" && !!root.querySelector("content license");
      var terms = ok ? Array.from(root.querySelectorAll("permits, prohibits")).map(function (e) { return e.textContent.trim(); }) : [];
      verdict = ok ? "valid" : "invalid"; obs = rsl[j] + ": RSL with content and license: " + ok + "; terms: " + JSON.stringify(terms); break;
    }
    out.push(result("G4.5", "useful", "Terms for AI use (RSL)", verdict, robotsUrl, obs));
    return out;
  }

  // G2.1-G2.5 from a service description (as tools/assess.py does; the EEN model itself only in the full check)
  function describe(bundle, descUrl) {
    var s = bundle.service || {}, own = bundle.catalogue || {}, out = [];
    var missing = EEN_REQUIRED.filter(function (f) { return !s[f] || (Array.isArray(s[f]) && !s[f].length); });
    out.push(result("G2.1", "critical", "EOSC service profile", missing.length ? "invalid" : "valid", descUrl, "required fields missing: " + (missing.join(", ") || "none") + "; the full check also validates against the EEN model"));
    var cats = (s.categories || []).map(function (c) { return c.category || ""; });
    out.push(result("G2.2", "critical", "Service classification", cats.length && cats.every(function (c) { return /^service_classification-/.test(c); }) ? "valid" : "invalid", descUrl, cats.join(", ")));
    var st = own.landscape || [];
    out.push(result("G2.3", "important", "Place on the landscape", !st.length ? "not-found" : st.every(function (x) { return STAGES.indexOf(x) >= 0; }) ? "valid" : "invalid", descUrl,
      "stages: " + (st.join(", ") || "not given") + "; research object types: " + (own.researchObjectTypes || "not given")));
    var iface = own.interfaces || {};
    out.push(result("G2.4", "important", "Machine interfaces in the description", iface.apiCatalog ? "valid" : "not-found", descUrl, Object.keys(iface).length ? JSON.stringify(iface) : "no catalogue.interfaces"));
    out.push(result("G2.5", "important", "Registration", own.eoscExchange ? "valid" : "invalid", descUrl, own.eoscExchange ? "in the SURF EOSC Node catalogue and in the EOSC Exchange" : "in the SURF EOSC Node catalogue, but not (yet) in the EOSC Exchange"));
    return out;
  }

  // the report shape of tools/assess.py: one verdict per guideline, score over the automatic recommendations
  var RANK = ["invalid", "valid", "not-found", "not-checked", "not-applicable"];
  function summarise(report, fw, extra) {
    var by = {};
    report.results.forEach(function (r) { var g = r.guideline.split(" ")[0]; (by[g] = by[g] || []).push(r); });
    var res = {};
    Object.keys(by).forEach(function (g) {
      var rs = by[g], vs = rs.map(function (r) { return r.verdict; });
      var v = RANK.filter(function (x) { return vs.indexOf(x) >= 0; })[0];
      if (g === "G1.7" && vs.indexOf("invalid") < 0 && vs.indexOf("valid") >= 0) v = "valid";
      res[g] = { verdict: v, level: rs[0].level, title: rs.length === 1 ? rs[0].title : "Registered well-known addresses", checks: rs };
    });
    var ps = []; fw.sections.forEach(function (s) { s.principles.forEach(function (p) { ps.push(p); }); });
    var auto = ps.filter(function (p) { return res[p.guideline]; }).map(function (p) { return p.guideline; });
    var counted = auto.filter(function (g) { return ["not-applicable", "not-checked"].indexOf(res[g].verdict) < 0; });
    var crit = ps.filter(function (p) { return p.levels.indexOf("critical") >= 0 && counted.indexOf(p.guideline) >= 0; }).map(function (p) { return p.guideline; });
    var summary = {}; ["valid", "invalid", "not-found", "not-checked", "not-applicable"].forEach(function (v) { summary[v] = auto.filter(function (g) { return res[g].verdict === v; }).length; });
    return Object.assign({
      name: report.subject, address: report.subject, addressSource: "given", checkedOn: report.checkedOn, guidelines: report.guidelines, guidelinesVersion: report.guidelinesVersion,
      checker: report.checker, reachable: report.homeRead, homeStatus: report.homeStatus, inBrowser: true,
      score: { valid: summary.valid, checked: counted.length, automatic: auto.length, manual: ps.length - auto.length, criticalValid: crit.filter(function (g) { return res[g].verdict === "valid"; }).length, critical: crit.length },
      summary: summary, guidelinesResults: res
    }, extra || {});
  }

  // the same assessment for the SPII 1B tool (without the framework, which 1B loads with ?framework=)
  var STATUS = { "valid": "compliant", "invalid": "progress", "not-found": "non-compliant", "not-applicable": "not-applicable" };
  function to1b(r, fw, desc) {
    var e = {};
    Object.keys(r.guidelinesResults).forEach(function (g) {
      var x = r.guidelinesResults[g], n = "Checked in the browser by SPII 3B. " + x.checks.map(function (c) { return (c.guideline.indexOf(" ") > 0 ? c.guideline.split(" ").slice(1).join(" ") + ": " : "") + c.verdict + ". " + c.observed; }).join(" | ");
      e["spii-" + g.toLowerCase().replace(".", "-")] = Object.assign(STATUS[x.verdict] ? { status: STATUS[x.verdict] } : {}, { notes: n.length > 400 ? n.slice(0, 399) + "…" : n });
    });
    var f = {}; f[fw.id] = e;
    return { name: r.name, description: (desc ? desc + " " : "") + "Interoperability checked in the browser by SPII 3B on " + r.checkedOn.slice(0, 10) + " at " + r.address + ".", url: r.address, assessedOn: r.checkedOn.slice(0, 10), activities: [], frameworks: f };
  }

  window.SPIICheck = { check: check, describe: describe, summarise: summarise, to1b: to1b };
})();
