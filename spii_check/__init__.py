"""Check an infrastructure against the SPII interoperability guidelines from its address alone.

Follows section 9 of the SPII 3A guidelines (draft 0.3), including G4 (agent access): start from an address, fetch the API catalogue and
what it links, and report per guideline: `valid` (found and valid), `invalid` (found but not valid),
`not-found` or `not-applicable`, with what was fetched and observed. The report is JSON, keyed by guideline
id. Part of the Interoperability Assessment Tool (SPII 3B); checker.js runs the same checks in the browser,
and test/compare.mjs checks that the two agree.

    python -m spii_check https://surf-ori.github.io/eosc-services-catalog/ > report.json

`check(address, fetch, een_model)` takes any `fetch` (url, body, headers) -> Response, so a site can also be
checked from its files (the catalogue does that for itself), and an optional pydantic model of the EOSC
service bundle for G2.1 (the catalogue's `api.eosc_model.ServiceBundle`); without it G2.1 checks the
required fields only.

Well-known addresses are resolved against the address as given (pass the host root for RFC 8615).
"""

from __future__ import annotations

import ipaddress
import json
import re
import socket
from dataclasses import dataclass
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener, getproxies

HERE = Path(__file__).resolve().parent
GUIDELINES = "https://surf-ori.github.io/spii-3a-capabilities-interoperability/guidelines/"
ODCS_SCHEMA = HERE / "schemas" / "odcs-json-schema-v3.2.0.json"
CARD_SCHEMA = HERE / "schemas" / "server-card.schema.json"
CARD_TYPE = "application/mcp-server-card+json"
MAX_BYTES = 5_000_000  # read at most this much of an answer
MCP_VERSION = "2026-07-28"
STAGES = {"conceptualise", "plan", "fund", "collect", "process", "analyse", "store", "publish",
          "preserve", "share", "access", "transform", "assessment"}  # SPII 2A: MaLDReTH M01-M12 and S13
EEN_REQUIRED = ["id", "name", "webpage", "description", "scientificDomains", "categories", "targetUsers",
                "languageAvailabilities", "trl", "orderType"]  # SPII 3A G2.1
CONTRACT_FIELDS = {  # SPII 3A G3.2 (draft 0.5): the core sections of ODCS -> where a contract says them
    "fundamentals": lambda c: all(c.get(k) for k in ("id", "name", "version", "status")) and bool(desc(c).get("purpose")),
    "terms of use": lambda c: bool(desc(c).get("usage")),
    "schema": lambda c: any(isinstance(o, dict) and o.get("properties") for o in c.get("schema") or []),
    "team": lambda c: bool(c.get("team")),
    "support": lambda c: any(isinstance(s, dict) and s.get("url") for s in c.get("support") or []),
    "servers": lambda c: any(isinstance(s, dict) and s.get("location") for s in c.get("servers") or []),
    "SPII terms": lambda c: {"spiiResearchObjectType", "spiiInteractionType", "spiiResearchActivities"} <= set(custom(c)),
}


@dataclass
class Response:
    url: str
    status: int  # 0: not reached
    type: str = ""
    text: str = ""
    cors: str = ""  # Access-Control-Allow-Origin of the answer (G1.8)

    def json(self):
        return json.loads(self.text)


def public(url: str) -> str:
    """The url, if it is http(s) to a public address; raises ValueError otherwise.

    A site that is checked names further addresses itself (in its API catalogue, Server Card, robots.txt ...),
    so every request is checked, also after a redirect: never file: or another scheme, never into the network
    of the machine that runs the check (localhost, private and link-local addresses such as cloud metadata).
    Behind a proxy that resolves names itself, only addresses given as IP literals can be checked here.
    """
    u = urlsplit(url)
    if u.scheme not in ("http", "https") or not u.hostname:
        raise ValueError("not an http(s) address")
    host = u.hostname.strip("[]")
    if host == "localhost" or host.endswith((".localhost", ".local", ".internal")):
        raise ValueError("not a public address")
    try:
        addresses = [ipaddress.ip_address(host)]
    except ValueError:
        try:
            addresses = [ipaddress.ip_address(i[4][0].split("%")[0]) for i in socket.getaddrinfo(host, u.port or 443)]
        except OSError:
            if getproxies().get(u.scheme):
                return url  # the proxy resolves the name and connects
            raise ValueError("the name does not resolve") from None
    if not all(a.is_global for a in addresses):
        raise ValueError("not a public address")
    return url


class _Redirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return super().redirect_request(req, fp, code, msg, headers, public(newurl))


def http_fetch(url: str, body: dict | None = None, headers: dict | None = None) -> Response:
    """GET, or POST of a JSON body (for the MCP probe of G4.1), to a public http(s) address only (see `public`)."""
    data = json.dumps(body).encode() if body is not None else None
    h = {"User-Agent": "spii-check", **({"Content-Type": "application/json"} if data else {}), **(headers or {})}
    try:
        with build_opener(_Redirect).open(Request(public(url), data=data, headers=h), timeout=10) as r:
            return Response(url, r.status, r.headers.get("content-type", ""), r.read(MAX_BYTES).decode("utf-8", "replace"),
                            r.headers.get("access-control-allow-origin", ""))
    except HTTPError as e:
        return Response(url, e.code, e.headers.get("content-type", ""), cors=e.headers.get("access-control-allow-origin", ""))
    except (URLError, OSError, ValueError) as e:
        return Response(url, 0, text=str(e))


class Links(HTMLParser):
    """The <link> elements of a page: {rel: [attributes, ...]}."""

    def __init__(self):
        super().__init__()
        self.links: dict[str, list[dict]] = {}

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "link" and a.get("rel"):
            for rel in a["rel"].split():
                self.links.setdefault(rel, []).append(a)


def custom(contract: dict) -> dict:
    return {p.get("property"): p.get("value") for p in contract.get("customProperties") or [] if isinstance(p, dict)}


def desc(contract: dict) -> dict:
    d = contract.get("description")
    return d if isinstance(d, dict) else {}


def result(gid, level, title, verdict, url="", observed="", warnings=()):
    return {"guideline": gid, "level": level, "title": title, "verdict": verdict, "url": url,
            "observed": observed, "warnings": list(warnings)}


def check(address: str, fetch=http_fetch, een_model=None) -> dict:
    address = address if address.endswith("/") else address + "/"
    out = []
    home = fetch(address)
    page = Links()
    page.feed(home.text if home.status == 200 else "")
    signposts = {rel: [urljoin(address, a["href"]) for a in v] for rel, v in page.links.items()}

    # G1.1 API catalogue
    cat_url = urljoin(address, ".well-known/api-catalog")
    cat = fetch(cat_url)
    linkset, apis = [], []
    if cat.status != 200:
        out.append(result("G1.1", "critical", "API catalogue", "not-found", cat_url, f"HTTP {cat.status}"))
    else:
        try:
            linkset = cat.json()["linkset"]
            apis = [e for e in linkset if not e["anchor"].endswith("/.well-known/api-catalog")]
            undescribed = [e["anchor"] for e in apis if not (e.get("service-desc") or e.get("service-doc"))]
            warn = [] if "application/linkset+json" in cat.type else [f"served as {cat.type or 'no type'}; RFC 9727 asks application/linkset+json"]
            out.append(result("G1.1", "critical", "API catalogue", "invalid" if undescribed or not apis else "valid", cat_url,
                              f"{len(apis)} interfaces; without service-desc or service-doc: {undescribed or 'none'}", warn))
        except (ValueError, KeyError, TypeError) as e:
            out.append(result("G1.1", "critical", "API catalogue", "invalid", cat_url, f"not a Link Set: {e}"))

    def links(rel, anchor_end=None):
        return [l for e in linkset if anchor_end is None or e["anchor"].endswith(anchor_end) for l in e.get(rel, [])]

    # G1.2 / G2 service description
    described = [l["href"] for l in links("describedby", "/.well-known/api-catalog") if "eosc-service-catalogues-specs" in l.get("profile", "")]
    desc_url = (described or [u for u in signposts.get("describedby", []) if u.endswith(".json")] or [""])[0]
    desc = fetch(desc_url) if desc_url else Response("", 404)
    bundle = None
    if desc.status == 200:
        try:
            bundle = desc.json()
        except ValueError:
            pass
    both = bool(described) and desc_url in signposts.get("describedby", []) + [urljoin(address, u) for u in described]
    out.append(result("G1.2", "critical", "Service description linked", "not-found" if not desc_url else "valid" if bundle and both else "invalid",
                      desc_url, f"from the API catalogue: {bool(described)}; from the home page: {any(u.endswith('.json') for u in signposts.get('describedby', []))}; HTTP {desc.status}"))
    if bundle is None:
        for gid, lvl, t in [("G2.1", "critical", "EOSC service profile"), ("G2.2", "critical", "Service classification"),
                            ("G2.3", "important", "Place on the landscape"), ("G2.4", "important", "Machine interfaces in the description")]:
            out.append(result(gid, lvl, t, "not-found", desc_url))
    else:
        service, own = bundle.get("service", {}), bundle.get("catalogue", {})
        missing = [f for f in EEN_REQUIRED if not service.get(f)]
        observed = f"required fields missing: {missing or 'none'}"
        if een_model is None:
            observed += "; EEN model not available, required fields only"
        else:
            try:
                een_model.model_validate({"id": bundle.get("id"), "service": service})
                observed += "; validates against the EEN model v2.0.0"
            except ValueError as e:
                missing.append(str(e).splitlines()[0])
        out.append(result("G2.1", "critical", "EOSC service profile", "invalid" if missing else "valid", desc_url, observed))
        cats = [c.get("category", "") for c in service.get("categories", [])]
        out.append(result("G2.2", "critical", "Service classification", "valid" if cats and all(c.startswith("service_classification-") for c in cats) else "invalid", desc_url, ", ".join(cats)))
        stages = own.get("landscape", [])
        out.append(result("G2.3", "important", "Place on the landscape", "not-found" if not stages else "valid" if set(stages) <= STAGES else "invalid",
                          desc_url, f"stages: {stages}; research object types: {own.get('researchObjectTypes', 'not given')}"))
        iface = own.get("interfaces", {})
        out.append(result("G2.4", "important", "Machine interfaces in the description", "valid" if iface.get("apiCatalog") else "not-found", desc_url, json.dumps(iface)))

    # G1.3 Signposting on the landing page
    wanted = ["cite-as", "describedby", "item", "license", "type", "author"]
    found = [r for r in wanted if r in signposts]
    out.append(result("G1.3", "important", "Signposting", "valid" if {"describedby", "license"} <= set(found) else "invalid" if found else "not-found",
                      address, f"found: {found}", [f"no {r}" for r in wanted if r not in found]))

    # G1.4, G3.1, G3.2 data contracts
    contract_urls = list(dict.fromkeys(l["href"] for l in links("describedby")
                                       if "open-data-contract-standard" in l.get("profile", "") or ".odcs." in l["href"]))
    out.append(result("G1.4", "important", "Data contracts listed", "valid" if contract_urls else "not-found", cat_url, f"{len(contract_urls)} contract(s)"))
    parsed, gaps = {}, {}
    for url in contract_urls:
        r = fetch(url)
        try:
            import yaml
            contract = yaml.safe_load(r.text) if r.status == 200 else None
        except Exception:  # noqa: BLE001 - any parse failure is the verdict
            contract = None
        if contract is None:
            parsed[url] = [f"HTTP {r.status}" if r.status != 200 else "does not parse as YAML"]
            continue
        try:
            import jsonschema
            schema = json.loads(ODCS_SCHEMA.read_text(encoding="utf-8"))
            parsed[url] = [f"{e.json_path}: {e.message}" for e in jsonschema.validators.validator_for(schema)(schema).iter_errors(contract)]
        except ImportError:
            parsed[url] = [] if {"apiVersion", "kind", "id", "version"} <= set(contract) else ["apiVersion, kind, id or version missing"]
        gaps[url] = [k for k, ok in CONTRACT_FIELDS.items() if not ok(contract)]
    if contract_urls:
        bad = {u: e[:2] for u, e in parsed.items() if e}
        out.append(result("G3.1", "critical", "Data contract (ODCS)", "invalid" if bad else "valid", ", ".join(contract_urls),
                          f"{len(contract_urls)} contract(s); with errors: {bad or 'none'}"))
        missing = {u: g for u, g in gaps.items() if g}
        out.append(result("G3.2", "critical", "Contract contents", "invalid" if missing or len(gaps) < len(contract_urls) else "valid",
                          ", ".join(contract_urls), f"missing: {missing or 'none'}"))
    else:
        out.append(result("G3.1", "critical", "Data contract (ODCS)", "not-found", cat_url))
        out.append(result("G3.2", "critical", "Contract contents", "not-found", cat_url))

    # G1.8 readable from the browser: the public files answer a request from another site with CORS
    origin = "https://surf-ori.github.io"
    public = [u for u in dict.fromkeys([cat_url, desc_url] + contract_urls) if u]
    answers = {u: fetch(u, headers={"Origin": origin}) for u in public}
    found = {u: r for u, r in answers.items() if r.status == 200}
    open_ = [u for u, r in found.items() if r.cors in ("*", origin)]
    out.append(result("G1.8", "useful", "Readable from the browser (CORS)",
                      "not-found" if not found else "valid" if len(open_) == len(found) else "invalid" if open_ else "not-found",
                      cat_url, f"files with Access-Control-Allow-Origin for another site: {len(open_)} of {len(found)}",
                      [f"no CORS header: {u}" for u in found if u not in open_]))

    # A1 and G2.6: the interfaces answer, OpenAPI and DCAT
    descs = sorted({l["href"] for l in links("service-desc") if l.get("type") != CARD_TYPE})
    ok = []
    for url in descs:
        r = fetch(url)
        try:
            ok.append(r.status == 200 and "openapi" in r.json())
        except ValueError:
            ok.append(False)
    out.append(result("A1", "critical", "Metadata retrievable through a documented API", "valid" if ok and all(ok) else "invalid" if descs else "not-found",
                      ", ".join(descs), f"OpenAPI documents that parse: {sum(ok)} of {len(descs)}"))
    dcat_note, dcat_ok = "no DCAT catalogue among the interfaces", None
    for e in apis:
        r = fetch(e["anchor"])
        if r.status == 200 and "ld+json" in r.type:
            body = r.json()
            svc = body.get("dcat:service", {})
            dcat_ok = body.get("@type") == "dcat:Catalog" and bool(svc.get("dcat:endpointURL")) and bool(svc.get("dcat:endpointDescription"))
            dcat_note = f"{e['anchor']}: dcat:Catalog with a dcat:DataService, endpoint URL and description: {dcat_ok}"
            break
    code = [l["href"] for l in links("describedby") if "codemeta" in l.get("profile", "")]
    code_ok = bool(code) and fetch(code[0]).status == 200
    out.append(result("G2.6", "important", "DCAT for services, CodeMeta for software",
                      "valid" if dcat_ok and code_ok else "not-found" if dcat_ok is None and not code else "invalid",
                      cat_url, f"{dcat_note}; CodeMeta: {code[0] if code_ok else 'not found'}"))

    # G1.5 inbox, G1.7 registered well-known addresses, EOSC node file, G4 agents
    inbox = signposts.get("http://www.w3.org/ns/ldp#inbox", [])
    out.append(result("G1.5", "important", "An inbox for notifications", "valid" if inbox else "not-found", address, f"ldp:inbox: {inbox or 'none'}"))
    for name, title in [("resourcesync", "ResourceSync"), ("void", "VoID"), ("openid-configuration", "OpenID Connect discovery"),
                        ("oauth-protected-resource", "OAuth protected resource metadata"), ("security.txt", "security.txt")]:
        url = urljoin(address, ".well-known/" + name)
        r = fetch(url)
        valid = r.status == 200 and ("Contact:" in r.text if name == "security.txt" else r.text.strip() != "")
        out.append(result(f"G1.7 {name}", "useful", title, "valid" if valid else "invalid" if r.status == 200 else "not-applicable", url,
                          f"HTTP {r.status} (a 404 means the function is not offered)"))
    url = urljoin(address, ".well-known/eosc-federation/node")
    r = fetch(url)
    if r.status != 200:
        out.append(result("G1.7 eosc-federation/node", "useful", "EOSC Node discovery file", "not-applicable", url, f"HTTP {r.status}: not an EOSC Node"))
    else:
        try:
            node = r.json()
            caps = node.get("capabilities", [])
            bad = [c for c in caps if not {"capability_type", "endpoint", "version"} <= set(c)]
            answers = [f"{c['endpoint']}: HTTP {fetch(c['endpoint']).status}" for c in caps if c.get("endpoint")]
            out.append(result("G1.7 eosc-federation/node", "useful", "EOSC Node discovery file",
                              "valid" if node.get("node_endpoint") and caps and not bad else "invalid", url,
                              f"{len(caps)} capabilities (EOSC Beyond D8.2 fields: {'all' if not bad else 'missing in ' + str(len(bad))})", answers))
        except ValueError as e:
            out.append(result("G1.7 eosc-federation/node", "useful", "EOSC Node discovery file", "invalid", url, str(e)))
    out.extend(check_agents(address, fetch, links, signposts, cat_url))

    verdicts = [r["verdict"] for r in out]
    return {"subject": address, "guidelines": GUIDELINES, "guidelinesVersion": "draft 0.3",
            "checkedOn": datetime.now(timezone.utc).isoformat(timespec="seconds"), "checker": "spii_check (SPII 3B)",
            "summary": {v: verdicts.count(v) for v in ("valid", "invalid", "not-found", "not-applicable")}, "results": out}


def mcp_call(fetch, url: str, method: str, params: dict | None = None) -> dict | None:
    """One stateless JSON-RPC call (MCP 2026-07-28, Streamable HTTP); None when there is no JSON-RPC result."""
    meta = {"io.modelcontextprotocol/protocolVersion": MCP_VERSION, "io.modelcontextprotocol/clientCapabilities": {},
            "io.modelcontextprotocol/clientInfo": {"name": "spii-check", "version": "1"}}
    r = fetch(url, {"jsonrpc": "2.0", "id": 1, "method": method, "params": {**(params or {}), "_meta": meta}},
              {"Accept": "application/json, text/event-stream", "MCP-Protocol-Version": MCP_VERSION, "Mcp-Method": method})
    try:
        return r.json().get("result") if r.status == 200 else None
    except ValueError:
        return None


def check_agents(address, fetch, links, signposts, cat_url) -> list[dict]:
    """G4: the MCP server, how it is pointed to, its contracts, access, and the terms for AI use."""
    out = []
    ard_url = (signposts.get("ard") or [urljoin(address, ".well-known/ard.json")])[0]
    ard = fetch(ard_url)
    try:
        entries = ard.json().get("entries", []) if ard.status == 200 else []
    except ValueError:
        entries = []
    card_urls = [l["href"] for l in links("service-desc") if l.get("type") == CARD_TYPE]
    from_ard = [e["url"] for e in entries if e.get("type") == CARD_TYPE and e.get("url")]
    card, card_errors = None, ["no MCP Server Card"]
    for url in dict.fromkeys(card_urls + from_ard):
        try:
            card = fetch(url).json()
        except ValueError:
            continue
        try:
            import jsonschema
            defs = json.loads(CARD_SCHEMA.read_text(encoding="utf-8"))
            schema = {"$schema": defs["$schema"], "$ref": "#/$defs/ServerCard", "$defs": defs["$defs"]}
            card_errors = [e.message for e in jsonschema.Draft202012Validator(schema).iter_errors(card)]
        except ImportError:
            card_errors = [f"{k} missing" for k in ("name", "version", "description") if not card.get(k)]
        break
    remotes = [r["url"] for r in (card or {}).get("remotes", []) if r.get("type") == "streamable-http"]
    out.append(result("G4.2", "useful", "Agent access pointed to",
                      "valid" if card_urls and card and not card_errors else "invalid" if card else "not-found", cat_url,
                      f"Server Card from the API catalogue: {bool(card_urls)}; from ard.json: {bool(from_ard)}; schema errors: {card_errors[:2] or 'none'}",
                      [] if from_ard else ["no ARD entry (/.well-known/ard.json or rel=ard)"]))

    endpoint = (remotes or [""])[0]
    found = mcp_call(fetch, endpoint, "server/discover") if endpoint else None
    tools = (mcp_call(fetch, endpoint, "tools/list") or {}).get("tools", []) if found else []
    out.append(result("G4.1", "useful", "An MCP server", "valid" if found and tools else "invalid" if endpoint else "not-found", endpoint,
                      f"server/discover: {'answered, versions ' + str(found.get('supportedVersions')) if found else 'no answer'}; tools: {[t['name'] for t in tools]}"))

    contracts = {t["name"]: next((v for k, v in (t.get("_meta") or {}).items() if k.endswith("/dataContract")), None) for t in tools}
    out.append(result("G4.3", "useful", "Contracts behind the tools",
                      "not-found" if not tools else "valid" if all(contracts.values()) else "invalid", endpoint,
                      f"tool _meta <prefix>/dataContract: {contracts or 'no tools'}"))

    prm = fetch(urljoin(address, ".well-known/oauth-protected-resource"))
    out.append(result("G4.4", "useful", "Access and limits",
                      "valid" if prm.status == 200 else "not-applicable" if found else "not-found", prm.url,
                      "protected resource metadata found" if prm.status == 200 else
                      "the MCP server answers without sign-in: public and read-only, no OAuth needed" if found else f"HTTP {prm.status}"))

    robots = fetch(urljoin(address, "robots.txt"))
    rsl_urls = re.findall(r"(?im)^license:\s*(\S+)", robots.text if robots.status == 200 else "")
    rsl_urls += [u for u in signposts.get("license", []) if u.endswith(".xml")]
    verdict, observed = "not-found", "no License: line in robots.txt and no RSL license link"
    for url in dict.fromkeys(rsl_urls):
        r = fetch(url)
        try:
            import xml.etree.ElementTree as ET
            root = ET.fromstring(r.text) if r.status == 200 else None
            ok = root is not None and root.tag == "{https://rslstandard.org/rsl}rsl" and root.find("{*}content/{*}license") is not None
        except ET.ParseError:
            ok = False
        terms = [e.text for e in root.iter() if e.tag.endswith(("permits", "prohibits"))] if ok else []
        verdict, observed = ("valid" if ok else "invalid"), f"{url}: RSL with content and license: {ok}; terms: {terms}"
        break
    out.append(result("G4.5", "useful", "Terms for AI use (RSL)", verdict, robots.url, observed))
    return out
