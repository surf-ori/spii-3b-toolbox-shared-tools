# SPII 3B: Interoperability Assessment Tool (proof of concept)

**[Open the tool](https://surf-ori.github.io/spii-3b-toolbox-shared-tools/)**

It checks the services of the [SURF EOSC Node catalogue](https://surf-ori.github.io/eosc-services-catalog/) against the [SPII Interoperability Guidelines](https://surf-ori.github.io/spii-3a-capabilities-interoperability/guidelines/) (3A, draft 0.3), from their description and their address. Three SPII tools flow into each other:

1. **Describe.** A service is described once, in the catalogue.
2. **Assess.** 3B checks it automatically ([`tools/assess.py`](tools/assess.py), using the catalogue's [`spii_check.py`](https://github.com/surf-ori/eosc-services-catalog/blob/main/tools/spii_check.py)). The report is also written for the [SPII 1B alignment tool](https://surf-ori.github.io/spii-1b-principles-alignment-tool/), where a person assesses what cannot be checked from outside, and the principles.
3. **Feed back.** The catalogue shows each service's assessment, read from [`reports/index.json`](reports/index.json).

**Check an address now** runs the same checks in your browser ([`checker.js`](checker.js)), without a server. A browser may only read another site's files when that site allows it with CORS ([G1.8](https://surf-ori.github.io/spii-3a-capabilities-interoperability/guidelines/#g1-8)), so anything it may not read is marked "not checked". The full check runs in the workflow.

The guidelines become a framework for 1B with [`tools/build_framework.py`](tools/build_framework.py) ([`data/frameworks/`](data/frameworks/)). A [workflow](.github/workflows/assess.yml) runs the checks every week. To have any address checked, open an issue with the form **[Check an address](https://github.com/surf-ori/spii-3b-toolbox-shared-tools/issues/new?template=check-request.yml)**.

```bash
git clone https://github.com/surf-ori/eosc-services-catalog ../eosc-services-catalog
pip install pydantic pyyaml jsonschema
python tools/build_framework.py                          # framework from the published guidelines
python tools/assess.py ../eosc-services-catalog          # every service; or add slugs, or --address URL
python3 -m http.server                                   # then open http://localhost:8000/
```

## Feedback

This repository is also deliverable 3B's feedback tracker, part of the [SPII overview](https://surf-ori.github.io/spii-overview/). Open an issue to propose a correction, flag a gap, or suggest an addition. See the [way of working](https://surf-ori.github.io/spii-overview/#way-of-working) for how a curator reviews issues and records the outcome (accepted, rejected, or already covered) on the issue.

A proof of concept, built with AI assistance (Claude). The checks are automatic and can be wrong.
