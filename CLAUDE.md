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
- `tools/assess.py <catalogue checkout> [slugs] [--address URL]` imports the catalogue's
  `tools/spii_check.py`, so the checks live in one place, there. It takes G2.1-G2.5 from the service file and
  writes the following to `reports/`:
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
  or unreachable) is `not-checked`, never `not-found`. Keep it in step with the catalogue's `spii_check.py`.
  Such a check is opened in 1B by `#framework=<url>&report=<data: URL>`: the hash, because a whole report
  does not fit in a query string that GitHub Pages accepts.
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
