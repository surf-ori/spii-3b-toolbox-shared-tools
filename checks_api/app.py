"""The checks API of SPII 3B (proof of concept): the weekly check's report for one address, on request.

    POST /api/check  {"address": "https://…", "service": "<catalogue slug>"}   (either or both)

The answer is the report of tools/assess.py, the same as reports/<slug>.json of the weekly check: per guideline of
the SPII Interoperability Guidelines a verdict (valid, invalid, not-found, not-applicable, not-checked) with what
was fetched and observed. It is for what a browser cannot read (sites that do not send CORS headers): SPII's
assessment app (the 1B page, also at 3B's address) asks it first and falls back to the checks in the browser
(checker.js) when it cannot be reached.

Safety, as the command line: every request of a check, also after a redirect and to every address the site names
itself, goes to a public http(s) address only (`spii_check.public`): never file:, never localhost or the private,
link-local and other non-global networks of the machine that runs it. On top of that, for a service on the
internet: a time limit and a request limit per check, a few checks at a time, a few per minute per client, and
CORS only for the sites that use it. Settings (environment):

    ALLOWED_ORIGINS   comma-separated origins that may call it from a browser (default https://surf-ori.github.io)
    CATALOGUE_URL     the catalogue whose service descriptions it reads (default its GitHub Pages site)
    CHECK_SECONDS     time limit of one check (default 90)
    CHECK_REQUESTS    requests one check may make (default 120)
    MAX_PARALLEL      checks at the same time (default 2)
    PER_MINUTE        checks per client per minute (default 6)
    TRUST_PROXY       1: the client is the first address of X-Forwarded-For (behind a reverse proxy you run)

    uvicorn checks_api.app:app --port 8001
"""

from __future__ import annotations

import importlib.util
import os
import re
import threading
import time
from collections import defaultdict, deque
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

import spii_check as sc

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("assess", ROOT / "tools" / "assess.py")
assess = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(assess)

ALLOWED_ORIGINS = [o.strip() for o in os.environ.get("ALLOWED_ORIGINS", "https://surf-ori.github.io").split(",") if o.strip()]
CATALOGUE_URL = os.environ.get("CATALOGUE_URL", assess.CATALOGUE_SITE).rstrip("/") + "/"
CHECK_SECONDS = float(os.environ.get("CHECK_SECONDS", "90"))
CHECK_REQUESTS = int(os.environ.get("CHECK_REQUESTS", "120"))
MAX_PARALLEL = int(os.environ.get("MAX_PARALLEL", "2"))
PER_MINUTE = int(os.environ.get("PER_MINUTE", "6"))
TRUST_PROXY = os.environ.get("TRUST_PROXY") == "1"
SLUG = re.compile(r"^[a-z0-9][a-z0-9-]{0,80}$")

FETCH = sc.http_fetch  # the tests put a recorded site here
FRAMEWORK = assess.load_framework()

app = FastAPI(
    title="SPII 3B checks API",
    version="0.1.0",
    description="The SPII Interoperability Assessment Tool's checks for one address, on request (proof of concept). "
    "Public http(s) addresses only.",
    docs_url="/api/check/docs",
    redoc_url=None,
    openapi_url="/api/check/openapi.json",
)
# Browsers of the sites that use it only, and never with credentials: nothing here signs in or changes data.
app.add_middleware(CORSMiddleware, allow_origins=ALLOWED_ORIGINS, allow_methods=["GET", "POST"], allow_credentials=False,
                   allow_headers=["Content-Type"], max_age=600)

_running = threading.BoundedSemaphore(MAX_PARALLEL)
_recent: dict[str, deque] = defaultdict(deque)
_lock = threading.Lock()


class CheckRequest(BaseModel):
    address: str | None = Field(None, max_length=2000, description="The address to check (its well-known addresses are looked up relative to it)")
    service: str | None = Field(None, max_length=81, description="A service of the catalogue (its slug): its description is checked too (G2), and its address is used when none is given")


def client_of(request: Request) -> str:
    if TRUST_PROXY:
        fwd = request.headers.get("x-forwarded-for", "")
        if fwd:
            return fwd.split(",")[0].strip()
    return request.client.host if request.client else "?"


def allow(client: str) -> bool:
    now = time.monotonic()
    with _lock:
        q = _recent[client]
        while q and now - q[0] > 60:
            q.popleft()
        if len(q) >= PER_MINUTE:
            return False
        q.append(now)
        return True


def limited(fetch, seconds: float, requests: int):
    """`fetch` that stops answering (status 0) once the check's time or number of requests is used up."""
    deadline, count = time.monotonic() + seconds, [0]

    def run(url, body=None, headers=None):
        count[0] += 1
        if time.monotonic() > deadline:
            return sc.Response(url, 0, text="not fetched: the time limit of this check was reached")
        if count[0] > requests:
            return sc.Response(url, 0, text="not fetched: the request limit of this check was reached")
        return fetch(url, body, headers)
    return run


@app.get("/healthz", include_in_schema=False)
def healthz():
    return {"status": "ok"}


@app.get("/api/check", tags=["checks"], summary="What this API does and its limits")
def about():
    return {"post": "POST /api/check {address, service}", "framework": FRAMEWORK["id"] + "-v" + FRAMEWORK["version"],
            "limits": {"seconds": CHECK_SECONDS, "requests": CHECK_REQUESTS, "parallel": MAX_PARALLEL, "perMinute": PER_MINUTE},
            "docs": "/api/check/docs"}


@app.post("/api/check", tags=["checks"], summary="Check one address (and a catalogue service's description)")
def check(body: CheckRequest, request: Request) -> dict:
    if not body.address and not body.service:
        raise HTTPException(422, "Give an address, a service of the catalogue, or both.")
    if not allow(client_of(request)):  # first, so a client over its limit makes no request at all
        raise HTTPException(429, f"At most {PER_MINUTE} checks per minute.", headers={"Retry-After": "60"})
    bundle, slug, source = {}, "", "given"
    if body.service:
        if not SLUG.match(body.service):
            raise HTTPException(422, "A service is given by its slug in the catalogue (letters, digits, dashes).")
        r = FETCH(CATALOGUE_URL + "services/" + body.service + ".json")
        try:
            bundle = r.json() if r.status == 200 else {}
        except ValueError:
            bundle = {}
        if not isinstance(bundle, dict) or not isinstance(bundle.get("service"), dict):
            raise HTTPException(404, "No such service in the catalogue.")
        slug = body.service
    address = body.address
    if not address:
        try:
            address, source = assess.address_for(bundle)
        except (KeyError, TypeError):
            raise HTTPException(422, "The service has no address to check; give one.") from None
    try:
        sc.public(address)
    except ValueError as e:
        raise HTTPException(422, f"Only public http(s) addresses can be checked ({e}).") from None
    if not _running.acquire(blocking=False):
        raise HTTPException(503, "The checker is busy; try again in a minute.", headers={"Retry-After": "30"})
    try:
        return assess.assess(slug, bundle, address, source, sc, FRAMEWORK, fetch=limited(FETCH, CHECK_SECONDS, CHECK_REQUESTS))
    finally:
        _running.release()
