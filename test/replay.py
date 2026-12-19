"""Replay a recorded site (test/fixtures/<name>.json) to spii_check, in variants that both checkers get.

    python test/replay.py catalogue broken    # {"address", "responses", "report"} as JSON, for test/compare.mjs

Variants: as-recorded; no-cors (no site sends Access-Control-Allow-Origin); api-unreachable (the API host
does not answer, as services.eosc.nl in December 2026); empty (a home page without links, nothing else);
broken (one fault per guideline, see BREAK).
"""

import copy
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "test" / "fixtures"
VARIANTS = ["as-recorded", "no-cors", "api-unreachable", "empty", "broken"]


def key(url: str, body: dict | None = None) -> str:
    """GET <url>, or POST <url> <JSON-RPC method> for the MCP calls of G4."""
    return f"POST {url} {body.get('method', '')}" if body is not None else f"GET {url}"


def load(name: str, variant: str = "as-recorded") -> dict:
    site = json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))
    responses = site["responses"]
    if variant == "no-cors":
        for r in responses.values():
            r["cors"] = ""
    elif variant == "api-unreachable":
        for k, r in responses.items():
            if "://services.eosc.nl/" in k:
                r.update(status=0, type="", text="not reached", cors="")
    elif variant == "empty":
        site["responses"] = {key(site["address"]): {"status": 200, "type": "text/html", "text": "<!doctype html><title>Empty</title>", "cors": "*"}}
    elif variant == "broken":
        for k, change in BREAK.items():
            r = responses[k.replace("{a}", site["address"])]
            r["text"] = change(r["text"])
    return site


def _json(change):
    def apply(text):
        d = json.loads(text)
        change(d)
        return json.dumps(d)
    return apply


def _drop_service_desc(cat):
    for e in cat["linkset"]:
        if not e["anchor"].endswith("/.well-known/api-catalog"):
            e.pop("service-desc", None)
            e.pop("service-doc", None)
            return


BREAK = {  # one fault each, so the verdicts move from valid to invalid
    "GET {a}": lambda t: t.replace('rel="license"', 'rel="x-license"'),                       # G1.3
    "GET {a}.well-known/api-catalog": _json(_drop_service_desc),                               # G1.1
    "GET {a}services/eosc-services-catalog.json": _json(lambda d: (d["service"].pop("trl"),    # G2.1
                                                                    d["catalogue"].update(landscape=["somewhere"]))),  # G2.3
    "GET {a}contracts/een-service-bundles.odcs.yaml": lambda t: t.replace("spiiInteractionType", "x-spiiInteractionType"),  # G3.2
    "GET https://services.eosc.nl/api/openapi.json": _json(lambda d: d.pop("openapi")),        # A1
    "GET {a}.well-known/eosc-federation/node": _json(lambda d: d.pop("node_endpoint")),        # G1.7 node
    "GET https://services.eosc.nl/mcp/server-card": _json(lambda d: d.pop("version")),         # G4.2
    "POST https://services.eosc.nl/mcp tools/list": lambda t: t.replace("/dataContract", "/x-contract"),  # G4.3
}


def fetcher(site: dict):
    import spii_check

    def fetch(url, body=None, headers=None):
        r = site["responses"].get(key(url, body))
        if r is None:
            return spii_check.Response(url, 404, cors="*")
        return spii_check.Response(url, r["status"], r["type"], r["text"], r["cors"])
    return fetch


def report(name: str, variant: str) -> dict:
    sys.path.insert(0, str(ROOT))
    import spii_check
    site = load(name, variant)
    return {**site, "report": spii_check.check(site["address"], fetcher(site))}


if __name__ == "__main__":
    json.dump(report(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "as-recorded"), sys.stdout, ensure_ascii=False)
