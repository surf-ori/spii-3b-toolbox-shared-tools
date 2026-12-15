# CLAUDE.md

Agent context for working on the `spii-3b-toolbox-shared-tools` repository.

## What this repo is

The feedback and issue tracker for SPII deliverable 3B, Interoperability Assessment Tool, and since
2026-12-14 its **proof of concept**. It checks the services of the SURF EOSC Node catalogue
([eosc-services-catalog](https://github.com/surf-ori/eosc-services-catalog)) against the SPII 3A
Interoperability Guidelines. Three SPII tools flow into each other:

1. **Describe:** a service is described in the catalogue.
2. **Assess:** 3B checks it automatically, and the 1B alignment tool takes over for the rest.
3. **Feed back:** the catalogue shows the assessment with the service.

- `tools/build_framework.py` turns the guidelines' `draft.md` into an alignment framework in the 1B format,
  `data/frameworks/spii-interop-v<version>.json`. It covers every recommendation (F1-IR4, G1.1-G4.7) with its
  levels, effort, check, `automatic` flag and a link to its anchor in the guidelines.
- `spii_check/` holds the checks (section 9 of the guidelines), keyed by guideline id: `check(address, fetch,
  een_model)`. The checks live here only. The catalogue imports them for its own report (its
  `tools/spii_report.py`, after `pip install` of this repository, see `pyproject.toml`).
- `tools/assess.py <catalogue checkout> [slugs] [--address URL]` runs `spii_check`, with the catalogue's EEN
  model (`api/eosc_model.py`) for G2.1. It takes G2.1-G2.5 from the service file and writes the following to
  `reports/`:
  - `<slug>.json`: the 3B report;
  - `<slug>.1b.json`: the same assessment as a 1B report, with the framework under `customFrameworks`;
  - `<slug>.principles.json`: a 1B starter made from the description;
  - `index.json`: what the 3B page and the catalogue read.

  The address checked is `catalogue.checkAddress`, else the origin of `catalogue.launchUrl`, else
  `service.webpage`.
- `.github/workflows/assess.yml` runs weekly, on dispatch (optional `address`), and on an issue made with the
  form `check-request.yml`. `tools/request_address.py` reads that address from the issue body (untrusted, so
  passed through an environment variable only). The workflow commits the reports to `main` and replies on the
  issue.
- `checker.js` (no dependencies) runs the same checks in the browser (`SPIICheck.check`, `summarise`, `to1b`),
  for "Check an address now" and "Check again in your browser". A file the browser may not read (no CORS, G1.8,
  or unreachable) is `not-checked`, never `not-found`. Keep it in step with `spii_check/`.
  Such a check is opened in 1B by `#framework=<url>&report=<data: URL>`: the hash, because a whole report
  does not fit in a query string that GitHub Pages accepts.
- Tests (`.github/workflows/test.yml`, on every push and pull request):
  - `pytest test`: `spii_check` on a recorded site, `test/fixtures/catalogue.json` (the catalogue as it
    will be online, recorded with `test/record.py --local`), in the variants of `test/replay.py`: as recorded,
    no CORS, API unreachable, empty, and broken (one fault per guideline).
  - `node test/compare.mjs`: `checker.js` in Chromium on the same variants must give the same verdict as
    `spii_check` per guideline, or `not-checked` where the browser may not read a file. Change the checks in
    both, and run both tests.
- Security: a report holds what other sites said. In `index.html`, text goes through `esc`, numbers through
  `num`, verdicts through `kind` and links through `href` (http(s) and blob only); `node test/test-xss.mjs`
  checks this with a hostile report and a hostile site. `spii_check.public` keeps every request on public http(s)
  addresses, also after redirects; keep it so when adding checks.
- The SPII journey (`spii-journey.js` of the design system): `#check=<address>&service=<slug>` fills in the browser check (it starts with a click), the result carries the journey's name, the 1B report carries `serviceId` so 1B adds it to the same infrastructure, and the step is marked done (also when the weekly report of that service is opened). `tools/assess.py` writes `serviceId` (and the stages) into the 1B reports too.
- Checks run in the browser are kept in this browser (`localStorage` "spii-3b.browser-checks.v1", the latest per service or address, at most 25) and shown at the top of the table, marked "in this browser"; `#mine-<slug>` opens one like a fresh check (1B link with `serviceId`, downloads, Check again, Remove). Stored entries are untrusted: `mine()` keeps only well-formed ones and the page shows them through the same `esc`/`num`/`kind`/`href`. Test: `test/test-browser-checks.mjs`.
- The joint summary (`spii-export.js` of the design system): "Export the summary" in every detail (the service's catalogue id, or `address:<host>` for a plain address, with the report on screen) and Export and Import in the journey bar, the same as in 2B and 1B. An imported summary's interoperability check becomes a check in this browser (`applier("interoperability")`).
- `index.html` is the tool: the services with their results, a detail view per service (`#<slug>`), and links
  to 1B (`?report=`) and to the catalogue.

The deliverable's status lives on the [spii-overview](https://github.com/surf-ori/spii-overview) page.

## Issue template

`.github/ISSUE_TEMPLATE/feedback.yml` collects name, organisation, role, and "representing
infrastructure" alongside the feedback itself, so the origin of each issue stays traceable. See
`AGENTS.md` for how to process incoming issues.

## Way of working

See the "Way of working" section on
[spii-overview](https://surf-ori.github.io/spii-overview/#way-of-working) for the full process: a
curator triages each issue and records the outcome (accepted, rejected, or already covered)
directly on the issue with a short rationale before closing it. Curators are not yet assigned for
this deliverable. Until one is, leave issues open for a human curator rather than closing them on
your own judgement.

## AI-generated content

If an agent drafts a closing comment or decision on an issue here, that comment is
public-interest text about a policy deliverable. Follow the `eu-ai-act-transparency-label-for-ai-generated-content` skill:
say plainly in the comment that it was drafted with AI assistance, mirroring the disclosure
already on the spii-overview page.

## Conventions

- English throughout.
- Keep the page a single static file without a build step. Reports are data, made by the workflow; regenerate
  rather than edit them.
- Run `python tools/build_framework.py` after the guidelines change, and `python tools/assess.py
  ../eosc-services-catalog` to check locally. The EEN model check needs `pydantic`; `pyyaml` and `jsonschema`
  are used for contracts and the MCP Server Card.
- The checks are automatic and can be wrong. Say so where results are shown.

## Look and navigation

`index.html` loads the [SPII design system](https://surf-ori.github.io/spii-design-system/) (`spii.css`, `spii-nav.js`): the shared top bar with the menu to the other SPII sites and the theme choice, the floating Feedback button (it opens `.github/ISSUE_TEMPLATE/feedback.yml` with the text in the `feedback` field), the favicon and this deliverable's hexagon and accent colour (`data-accent` on `<html>`). The page's own dark tokens apply under `:root[data-theme="dark"]` and, for "system", under the dark-mode media query. Without the design system the page keeps working in the SPII green.
