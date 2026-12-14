"""Record what the checker fetches from a site, as a fixture for the tests (test/fixtures/<name>.json).

    python test/record.py catalogue https://surf-ori.github.io/eosc-services-catalog/
    python test/record.py catalogue https://surf-ori.github.io/eosc-services-catalog/ --local ../eosc-services-catalog

With --local, the catalogue is recorded as it will be online, from its files and with its API in-process
(its tools/spii_report.py): test/fixtures/catalogue.json is recorded so, as the API host is not public yet.

The tests replay it (test/replay.py), for spii_check and, in Chromium, for checker.js.
"""

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import spii_check  # noqa: E402
from replay import key  # noqa: E402


def record(address: str, source=spii_check.http_fetch) -> dict:
    responses = {}

    def fetch(url, body=None, headers=None):
        r = source(url, body, {"Origin": "https://checker.test", **(headers or {})})  # as a browser asks, so CORS is recorded
        seen = responses.setdefault(key(url, body), {"status": r.status, "type": r.type, "text": r.text, "cors": r.cors})
        seen["cors"] = seen["cors"] or r.cors  # some hosts send CORS only when asked with an Origin header
        return r

    spii_check.check(address, fetch)
    return {"address": address, "recordedOn": datetime.now(timezone.utc).isoformat(timespec="seconds"), "responses": responses}


if __name__ == "__main__":
    name, address = sys.argv[1], sys.argv[2]
    source = spii_check.http_fetch
    if "--local" in sys.argv:
        catalogue = Path(sys.argv[sys.argv.index("--local") + 1]).resolve()
        sys.path.insert(0, str(catalogue / "tools"))
        import spii_report
        source = spii_report.local_fetch(address)
    out = ROOT / "test" / "fixtures" / f"{name}.json"
    out.write_text(json.dumps(record(address, source), indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(out, file=sys.stderr)
