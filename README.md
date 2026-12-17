# SPII 3B: Interoperability Assessment Tool (proof of concept)

**[Open the tool](https://surf-ori.github.io/spii-3b-toolbox-shared-tools/)**

It checks the services of the [SURF EOSC Node catalogue](https://surf-ori.github.io/eosc-services-catalog/) against the [SPII Interoperability Guidelines](https://surf-ori.github.io/spii-3a-capabilities-interoperability/guidelines/) (3A, draft 0.4), from their description and their address. Three SPII tools flow into each other:

1. **Describe.** A service is described once, in the catalogue.
2. **Assess.** The [tool](https://surf-ori.github.io/spii-3b-toolbox-shared-tools/) is SPII's one app for infrastructure providers (SPII 1B's page) in its 3B jacket: `index.html` loads 1B's app and runs it with 3B's name; an infrastructure opens on its Interoperability step, with the guidelines as its framework (`data/frameworks/spii-interop-v0.4.json`). The same app has the service catalogue as its Overview, the three steps for providers under "+ Add infrastructure", and Describe and Principles as the other two steps of each infrastructure (since December 2026). On an infrastructure, **Run the automatic checks** runs [`checker.js`](checker.js) in the browser from the tool's address and fills in the answers it can see (found and valid: compliant; found, not valid: making progress; not found: not compliant); a person's own answers stay, and *What to do* under each recommendation gives the concrete steps. 1B and 3B keep the infrastructures in the same place in the browser, each with its own answers. Every week, 3B also checks the catalogue's services ([`tools/assess.py`](tools/assess.py), with [`spii_check/`](spii_check/)); those reports are on the [checks page](https://surf-ori.github.io/spii-3b-toolbox-shared-tools/checks/) (`checks/`), with the checks run in the tool on top.
3. **Feed back.** The catalogue shows each service's assessment, read from [`reports/index.json`](reports/index.json).

**Export the summary** (in each detail, and in the journey bar) saves the joint summary of the service across the SPII tools as Word, PDF (print), JSON or Markdown: its description and place on the landscape (2B), its principles (1B) and this check with the answers of the form. The same export, and its import, are in 2B and 1B.

**Check an address now** keeps each check in your browser (the latest per service or address) and shows it at the top of the table, marked "in this browser"; open it again from there, or remove it. It runs the same checks in your browser ([`checker.js`](checker.js)), without a server. A browser may only read another site's files when that site allows it with CORS ([G1.8](https://surf-ori.github.io/spii-3a-capabilities-interoperability/guidelines/#g1-8)), so anything it may not read is marked "not checked". The full check runs in the workflow.

The guidelines become the framework of the form with [`tools/build_framework.py`](tools/build_framework.py) ([`data/frameworks/`](data/frameworks/)): each recommendation with its levels, check, effort and, as `improvementAction`, its *What to do*; Part B (research objects) and Part C (the service) with their GORC elements. A [workflow](.github/workflows/assess.yml) runs the checks every week. To have any address checked, open an issue with the form **[Check an address](https://github.com/surf-ori/spii-3b-toolbox-shared-tools/issues/new?template=check-request.yml)**.

```bash
git clone https://github.com/surf-ori/eosc-services-catalog ../eosc-services-catalog
pip install pydantic pyyaml jsonschema
python -m spii_check https://example.org/ > report.json   # one address, the report as JSON
python tools/build_framework.py                          # framework from the published guidelines
python tools/assess.py ../eosc-services-catalog          # every service; or add slugs, or --address URL
python3 -m http.server                                   # then open http://localhost:8000/
```

## The checks

The checks are in [`spii_check/`](spii_check/), one per recommendation of the guidelines that can be seen from outside. Other repositories can install them:

```bash
pip install "spii-check @ git+https://github.com/surf-ori/spii-3b-toolbox-shared-tools.git"
```

The [catalogue](https://github.com/surf-ori/eosc-services-catalog) does so for its own report. [`checker.js`](checker.js) does the same checks in the browser. Two tests keep them right, on a recorded copy of the catalogue ([`test/fixtures/`](test/fixtures/)) and variants of it (no CORS, API unreachable, empty, one fault per guideline):

```bash
pip install pyyaml jsonschema pytest && pytest test                                   # the checks
npm install --no-save playwright@1.63.0 && npx playwright install chromium && node test/compare.mjs   # checker.js gives the same verdicts
node test/test-xss.mjs                                                                # the page with hostile data
```

**Security.** A report holds what other sites said, so the page treats it as untrusted: text is escaped, numbers are numbers, verdicts come from the known set, and links are used only when they are http(s). `test/test-xss.mjs` serves the page a hostile weekly report and lets it check a hostile site in the browser; it fails if anything runs. The checker (`spii_check`) fetches only public http(s) addresses, also after a redirect, so a site cannot point it into the network of the machine that runs it, and reads at most 5 MB of an answer.

## The checks API

What a browser cannot read (a site that does not send CORS headers) a server can. [`checks_api/`](checks_api/app.py) runs the weekly check for one address on request:

    POST /api/check  {"address": "https://…", "service": "<catalogue slug>"}

The answer is the same report as `reports/<slug>.json` (`tools/assess.py`). SPII's assessment app asks it first when *Run the automatic checks* is pressed, and runs the checks in the browser (`checker.js`) when it cannot be reached. Its safety rules are those of the command line (`spii_check.public`: public http(s) addresses only, also after redirects and for every address a site names itself), with a time limit and a request limit per check, a few checks at a time, a few per minute per client, and CORS only for the sites that use it (`ALLOWED_ORIGINS`). Settings are in the module's docstring. Run it with `uvicorn checks_api.app:app --port 8001`, or as a container (`Dockerfile`); how it is deployed with the catalogue API: [docs/deploy in spii-overview](https://github.com/surf-ori/spii-overview/tree/main/docs/deploy). Tests: `test/test_checks_api.py`.

## Feedback

This repository is also deliverable 3B's feedback tracker, part of the [SPII overview](https://surf-ori.github.io/spii-overview/). Open an issue to propose a correction, flag a gap, or suggest an addition. See the [way of working](https://surf-ori.github.io/spii-overview/#way-of-working) for how a curator reviews issues and records the outcome (accepted, rejected, or already covered) on the issue.

A proof of concept, built with AI assistance (Claude). The checks are automatic and can be wrong.
