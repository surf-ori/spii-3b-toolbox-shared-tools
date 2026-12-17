"""The checks API (checks_api/app.py) on a recorded site: the weekly check's report on request, and its limits."""

import time

import pytest
from fastapi.testclient import TestClient

import spii_check
from checks_api import app as api
from replay import fetcher, load

ADDRESS = "https://surf-ori.github.io/eosc-services-catalog/"


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(api, "FETCH", fetcher(load("catalogue")))
    api._recent.clear()
    return TestClient(api.app)


def test_a_check_gives_the_weekly_report(client):
    r = client.post("/api/check", json={"address": ADDRESS})
    assert r.status_code == 200
    rep = r.json()
    assert rep["address"] == ADDRESS and rep["framework"].startswith("spii-interop")
    assert rep["guidelinesResults"]["G1.1"]["verdict"] == "valid"
    assert rep["score"]["checked"] > 10 and set(rep["summary"]) == {"valid", "invalid", "not-found", "not-checked", "not-applicable"}


def test_a_service_of_the_catalogue_brings_its_description_and_address(client):
    r = client.post("/api/check", json={"service": "eosc-services-catalog"})
    assert r.status_code == 200
    rep = r.json()
    assert rep["slug"] == "eosc-services-catalog" and rep["serviceId"] and rep["descriptionUrl"].endswith("/services/eosc-services-catalog.json")
    assert rep["guidelinesResults"]["G2.1"]["verdict"] in ("valid", "invalid")


@pytest.mark.parametrize("address", ["http://127.0.0.1/", "http://localhost:8000/", "http://169.254.169.254/latest/meta-data/",
                                     "http://10.0.0.1/", "http://[::1]/", "file:///etc/passwd", "ftp://example.org/", "javascript:alert(1)",
                                     "http://printer.local/"])
def test_only_public_http_addresses(client, address):
    r = client.post("/api/check", json={"address": address})
    assert r.status_code == 422 and "public" in r.json()["detail"]


@pytest.mark.parametrize("service", ["../etc/passwd", "a/b", "UPPER", "x" * 90])
def test_a_service_is_a_slug(client, service):
    assert client.post("/api/check", json={"service": service}).status_code == 422


def test_an_unknown_service(client):
    assert client.post("/api/check", json={"service": "no-such-service"}).status_code == 404


def test_nothing_to_check(client):
    assert client.post("/api/check", json={}).status_code == 422


def test_per_minute_per_client(client, monkeypatch):
    monkeypatch.setattr(api, "PER_MINUTE", 2)
    codes = [client.post("/api/check", json={"address": "http://10.0.0.1/"}).status_code for _ in range(3)]
    assert codes == [422, 422, 429]


def test_busy(client, monkeypatch):
    sem = api.threading.BoundedSemaphore(1)
    sem.acquire()
    monkeypatch.setattr(api, "_running", sem)
    r = client.post("/api/check", json={"address": ADDRESS})
    assert r.status_code == 503 and r.headers["retry-after"]


def test_a_time_limit_per_check(monkeypatch):
    slow = fetcher(load("catalogue"))

    def fetch(url, body=None, headers=None):
        time.sleep(0.05)
        return slow(url, body, headers)
    run = api.limited(fetch, 0.12, 100)
    out = [run(ADDRESS + str(i)).status for i in range(6)]
    assert out[-1] == 0 and "time limit" in run(ADDRESS).text


def test_a_request_limit_per_check():
    run = api.limited(lambda url, body=None, headers=None: spii_check.Response(url, 200, "text/html", "x"), 60, 3)
    assert [run(ADDRESS).status for _ in range(5)] == [200, 200, 200, 0, 0]


def test_cors_only_for_the_sites_that_use_it(client):
    ok = client.options("/api/check", headers={"Origin": "https://surf-ori.github.io", "Access-Control-Request-Method": "POST", "Access-Control-Request-Headers": "content-type"})
    bad = client.options("/api/check", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"})
    assert ok.headers.get("access-control-allow-origin") == "https://surf-ori.github.io"
    assert "access-control-allow-origin" not in bad.headers
    assert "access-control-allow-credentials" not in ok.headers


def test_health_and_about(client):
    assert client.get("/healthz").json() == {"status": "ok"}
    assert client.get("/api/check").json()["limits"]["perMinute"] >= 1
