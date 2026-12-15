"""Assess the services of a catalogue against the SPII Interoperability Guidelines (SPII 3B, proof of concept).

The three SPII tools flow into each other:

1. Describe: a service is described once, in the SURF EOSC Node service catalogue (EOSC service bundle).
2. Assess: this script takes that description and the service's address, runs the catalogue's checker
   (spii_check/ in this repository, section 9 of the guidelines) and writes a report per service. The report is also
   written in the report format of the SPII 1B Principles Alignment Tool, with the guidelines as a framework,
   so a person can open it in 1B and assess what cannot be checked automatically.
3. Feed back: reports/index.json lists every service with its summary; the catalogue shows it with the service.

    python tools/assess.py ../eosc-services-catalog            # every service in the catalogue
    python tools/assess.py ../eosc-services-catalog research-drive
    python tools/assess.py ../eosc-services-catalog --address https://example.org/   # any address

The well-known addresses are looked up relative to the address checked. That address is, in this order:
`catalogue.checkAddress` (optional field in the service file), the origin of `catalogue.launchUrl`, or
`service.webpage`.
"""

from __future__ import annotations

import json
import re
import sys
from datetime import date
from pathlib import Path
from urllib.parse import quote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
SITE = "https://surf-ori.github.io/spii-3b-toolbox-shared-tools/"
CATALOGUE_SITE = "https://surf-ori.github.io/eosc-services-catalog/"
TOOL_1B = "https://surf-ori.github.io/spii-1b-principles-alignment-tool/"
STATUS = {"valid": "compliant", "invalid": "progress", "not-found": "non-compliant", "not-applicable": "not-applicable", "not-checked": None}
RANK = ["invalid", "valid", "not-found", "not-checked", "not-applicable"]  # how sub-results of one guideline combine (first wins)
EEN_MODEL = None  # the catalogue's pydantic model of the EOSC service bundle (api.eosc_model), for G2.1, when it can be imported
REFUSED = (401, 403, 429)  # the site answered, but refused the automatic checker: nothing can be concluded


def load_framework() -> dict:
    return json.loads(sorted((ROOT / "data" / "frameworks").glob("spii-interop-v*.json"))[-1].read_text(encoding="utf-8"))


def address_for(bundle: dict) -> tuple[str, str]:
    own = bundle.get("catalogue", {})
    if own.get("checkAddress"):
        return own["checkAddress"], "catalogue.checkAddress"
    if own.get("launchUrl"):
        u = urlsplit(own["launchUrl"])
        return f"{u.scheme}://{u.netloc}/", "origin of catalogue.launchUrl"
    return bundle["service"]["webpage"], "service.webpage"


def describe(bundle: dict, desc_url: str, sc) -> list[dict]:
    """G2.1-G2.5 from the service's description in the catalogue (step 1), with the checker's own rules."""
    service, own = bundle.get("service", {}), bundle.get("catalogue", {})
    out = []
    missing = [f for f in sc.EEN_REQUIRED if not service.get(f)]
    observed = f"required fields missing: {missing or 'none'}"
    if EEN_MODEL is None:
        observed += "; EEN model not available, required fields only"
    else:
        try:
            EEN_MODEL.model_validate({"id": bundle.get("id"), "service": service})
            observed += "; validates against the EEN model v2.0.0"
        except ValueError as e:
            missing.append(str(e).splitlines()[0])
    out.append(sc.result("G2.1", "critical", "EOSC service profile", "invalid" if missing else "valid", desc_url, observed))
    cats = [c.get("category", "") for c in service.get("categories", [])]
    out.append(sc.result("G2.2", "critical", "Service classification",
                         "valid" if cats and all(c.startswith("service_classification-") for c in cats) else "invalid", desc_url, ", ".join(cats)))
    stages, derived = own.get("landscape", []), own.get("_landscapeDerived", False)
    out.append(sc.result("G2.3", "important", "Place on the landscape", "not-found" if not stages else "valid" if set(stages) <= sc.STAGES else "invalid",
                         desc_url, f"stages{' (derived by the catalogue from the EOSC categories)' if derived else ''}: {stages or 'not given'}; "
                                   f"research object types: {own.get('researchObjectTypes', 'not given')}"))
    iface = own.get("interfaces", {})
    out.append(sc.result("G2.4", "important", "Machine interfaces in the description", "valid" if iface.get("apiCatalog") else "not-found", desc_url,
                         json.dumps(iface) if iface else "no catalogue.interfaces (API catalogue, contracts, MCP server)"))
    out.append(sc.result("G2.5", "important", "Registration", "valid" if own.get("eoscExchange") else "invalid", desc_url,
                         "in the SURF EOSC Node catalogue and in the EOSC Exchange, so harvested by the EOSC EU Node" if own.get("eoscExchange")
                         else "in the SURF EOSC Node catalogue, but not (yet) in the EOSC Exchange"))
    return out


def combine(results: list[dict]) -> dict:
    """One verdict per guideline id; G1.7 has a result per well-known address."""
    by = {}
    for r in results:
        gid = r["guideline"].split()[0]
        by.setdefault(gid, []).append(r)
    out = {}
    for gid, rs in by.items():
        verdicts = [r["verdict"] for r in rs]
        verdict = next(v for v in RANK if v in verdicts)
        if gid == "G1.7" and "invalid" not in verdicts and "valid" in verdicts:
            verdict = "valid"
        out[gid] = {"verdict": verdict, "level": rs[0]["level"], "title": rs[0]["title"] if len(rs) == 1 else "Registered well-known addresses",
                    "checks": rs}
    return out


def notes(g: dict) -> str:
    parts = []
    for r in g["checks"]:
        head = (r["guideline"].split(" ", 1)[1] + ": " if " " in r["guideline"] else "") + r["verdict"]
        parts.append(f"{head}. {r['observed']}".strip() + (f" ({r['url']})" if r["url"] else "") +
                     ("; " + "; ".join(r["warnings"]) if r["warnings"] else ""))
    return "Checked automatically by SPII 3B. " + " | ".join(parts)


def assess(slug: str, bundle: dict, address: str, source: str, sc, fw: dict) -> dict:
    home = sc.http_fetch(address)
    report = sc.check(address, een_model=EEN_MODEL)
    refused = home.status in REFUSED
    if refused:  # a refusal says nothing about what the site offers
        for r in report["results"]:
            if r["verdict"] in ("not-found", "not-applicable"):
                r["verdict"] = "not-checked"
                r["observed"] = f"The site refused the automatic checker (HTTP {home.status}); not checked. " + r["observed"]
    desc_url = f"{CATALOGUE_SITE}services/{slug}.json" if slug else ""
    results = [r for r in report["results"] if r["guideline"] not in ("G2.1", "G2.2", "G2.3", "G2.4") or not bundle]
    if bundle:
        results += describe(bundle, desc_url, sc)
    by = combine(results)
    principles = [p for s in fw["sections"] for p in s["principles"]]
    auto = [p["guideline"] for p in principles if p["guideline"] in by]
    counted = [g for g in auto if by[g]["verdict"] not in ("not-applicable", "not-checked")]
    summary = {v: sum(1 for g in auto if by[g]["verdict"] == v) for v in ("valid", "invalid", "not-found", "not-checked", "not-applicable")}
    crit = [p["guideline"] for p in principles if "critical" in p["levels"] and p["guideline"] in counted]
    name = bundle["service"]["name"] if bundle else address
    out = {
        "_readme": "Interoperability assessment by the SPII Interoperability Assessment Tool (3B), proof of concept. "
                   "Open it in the SPII 1B tool with the link in links.alignmentTool to see it per recommendation and to assess the rest.",
        "name": name, "slug": slug or None, "serviceId": bundle.get("id") if bundle else None,
        "address": address, "addressSource": source, "descriptionUrl": desc_url or None,
        "reachable": not refused, "homeStatus": home.status,
        "checkedOn": report["checkedOn"], "guidelines": report["guidelines"], "guidelinesVersion": report["guidelinesVersion"],
        "framework": fw["id"] + "-v" + fw["version"],
        "score": {"valid": summary["valid"], "checked": len(counted), "automatic": len(auto), "manual": len(principles) - len(auto),
                  "criticalValid": sum(1 for g in crit if by[g]["verdict"] == "valid"), "critical": len(crit)},
        "summary": summary,
        "guidelines_": {gid: {k: v for k, v in g.items()} for gid, g in sorted(by.items(), key=lambda kv: order(kv[0], principles))},
    }
    out["guidelinesResults"] = out.pop("guidelines_")
    return out


def order(gid: str, principles: list[dict]) -> int:
    ids = [p["guideline"] for p in principles]
    return ids.index(gid) if gid in ids else len(ids)


def to_1b(r: dict, bundle: dict, fw: dict) -> dict:
    """The same assessment in the report format of the SPII 1B tool, with the guidelines as its framework."""
    entries = {"spii-" + gid.lower().replace(".", "-"): ({"status": STATUS[g["verdict"]]} if STATUS[g["verdict"]] else {}) | {"notes": notes(g)}
               for gid, g in r["guidelinesResults"].items()}
    desc = bundle["service"].get("description", "") if bundle else ""
    return {
        "_readme": "SPII 3B interoperability assessment in the SPII 1B report format. Recommendations without a status are left for a person.",
        "serviceId": bundle["id"] if bundle else "",  # 1B finds the same infrastructure again by it (the SPII journey)
        "name": r["name"],
        "description": (desc + " " if desc else "") + f"Interoperability checked automatically by SPII 3B on {r['checkedOn'][:10]} at {r['address']} ({r['addressSource']}).",
        "url": bundle["service"].get("webpage", r["address"]) if bundle else r["address"],
        "assessedOn": r["checkedOn"][:10],
        "activities": [],
        "frameworks": {fw["id"]: entries},
        "customFrameworks": [fw],
    }


def starter_1b(bundle: dict) -> dict:
    """A principles alignment (1B) that starts from the service's description in the catalogue."""
    s, own = bundle["service"], bundle.get("catalogue", {})
    who = f" Described in the catalogue by {own['filledInBy']} on {own['filledInOn']}." if own.get("filledInBy") else ""
    return {"_readme": "A principles alignment for the SPII 1B tool, started from the service's description in the SURF EOSC Node catalogue.",
            "serviceId": bundle["id"], "name": s["name"], "description": s.get("description", "") + who, "url": s.get("webpage", ""),
            "landscape": own.get("landscape", []),
            "assessedOn": date.today().isoformat(), "activities": [], "frameworks": {}}


def write(path: Path, data: dict):
    path.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def main(args):
    global EEN_MODEL
    cat_dir = Path(args[0]).resolve()
    sys.path.insert(0, str(ROOT))
    import spii_check as sc
    sys.path.insert(0, str(cat_dir))
    try:
        from api.eosc_model import ServiceBundle as EEN_MODEL
    except ImportError:
        print("The catalogue's EEN model could not be imported: G2.1 checks the required fields only.", file=sys.stderr)
    fw = load_framework()
    out_dir = ROOT / "reports"
    out_dir.mkdir(exist_ok=True)
    rest = args[1:]
    if "--address" in rest:
        address = rest[rest.index("--address") + 1]
        slug = "address-" + re.sub(r"[^a-z0-9]+", "-", urlsplit(address).netloc.lower()).strip("-")
        r = assess("", {}, address, "given", sc, fw)
        write(out_dir / f"{slug}.json", r)
        write(out_dir / f"{slug}.1b.json", to_1b(r, {}, fw))
        print(f"{slug}: {r['score']}", file=sys.stderr)
        write_index(out_dir, fw)
        return
    files = sorted((cat_dir / "services").glob("*.json"))
    if rest:
        files = [f for f in files if f.stem in rest]
    published = {}  # catalogue.json: what the catalogue publishes, with the stages it derives (tools/bundle.py)
    try:
        published = {b["id"]: b for b in json.loads((cat_dir / "catalogue.json").read_text(encoding="utf-8"))}
    except (OSError, ValueError, TypeError, KeyError):
        pass
    for f in files:
        bundle = json.loads(f.read_text(encoding="utf-8"))
        pub = published.get(bundle["id"], {}).get("catalogue", {})
        if not bundle.get("catalogue", {}).get("landscape") and pub.get("landscape"):
            bundle.setdefault("catalogue", {})["landscape"] = pub["landscape"]
            bundle["catalogue"]["_landscapeDerived"] = True
        address, source = address_for(bundle)
        r = assess(f.stem, bundle, address, source, sc, fw)
        write(out_dir / f"{f.stem}.json", r)
        write(out_dir / f"{f.stem}.1b.json", to_1b(r, bundle, fw))
        write(out_dir / f"{f.stem}.principles.json", starter_1b(bundle))
        print(f"{f.stem}: {r['score']}", file=sys.stderr)
    write_index(out_dir, fw)


def write_index(out_dir: Path, fw: dict):
    services = []
    for f in sorted(out_dir.glob("*.json")):
        if f.name == "index.json" or f.name.endswith((".1b.json", ".principles.json")):
            continue
        r = json.loads(f.read_text(encoding="utf-8"))
        slug = f.stem
        report_url = SITE + "reports/" + f.name
        services.append({
            "slug": slug, "serviceId": r.get("serviceId"), "name": r["name"], "address": r["address"], "addressSource": r["addressSource"],
            "checkedOn": r["checkedOn"], "score": r["score"], "summary": r["summary"], "reachable": r.get("reachable", True), "homeStatus": r.get("homeStatus"),
            "verdicts": {gid: g["verdict"] for gid, g in r["guidelinesResults"].items()},
            "report": report_url,
            "assessment": SITE + "#" + slug,
            "alignmentTool": TOOL_1B + "?report=" + quote(SITE + "reports/" + slug + ".1b.json", safe=":/"),
            "principles": TOOL_1B + "?report=" + quote(SITE + "reports/" + slug + ".principles.json", safe=":/") if r.get("serviceId") else None,
            "catalogue": CATALOGUE_SITE + "#" + slug if r.get("serviceId") else None,
        })
    write(out_dir / "index.json", {
        "_readme": "Index of the SPII 3B interoperability assessments, one entry per service of the SURF EOSC Node catalogue (and per address checked on request).",
        "generatedOn": max((s["checkedOn"] for s in services), default=None),
        "framework": SITE + "data/frameworks/spii-interop-v" + fw["version"] + ".json",
        "guidelines": "https://surf-ori.github.io/spii-3a-capabilities-interoperability/guidelines/",
        "services": services,
    })


if __name__ == "__main__":
    main(sys.argv[1:])
