"""The checks of spii_check on a recorded site (test/fixtures/catalogue.json, the SURF EOSC Node catalogue)
and on variants of it (test/replay.py). test/compare.mjs runs checker.js on the same variants."""

import pytest

from replay import VARIANTS, report

NOT_OFFERED = {"G1.5": "not-found", "G1.7 resourcesync": "not-applicable", "G1.7 void": "not-applicable",
               "G1.7 openid-configuration": "not-applicable", "G1.7 oauth-protected-resource": "not-applicable",
               "G1.7 security.txt": "not-applicable", "G4.4": "not-applicable"}  # what the catalogue does not offer
MET = ["G1.1", "G1.2", "G1.3", "G1.4", "G1.8", "G2.1", "G2.2", "G2.3", "G2.4", "G2.6", "G3.1", "G3.2", "A1",
       "G1.7 eosc-federation/node", "G4.1", "G4.2", "G4.3", "G4.5"]
BROKEN = ["G1.1", "G1.3", "G2.1", "G2.3", "G3.2", "A1", "G1.7 eosc-federation/node", "G4.2", "G4.3"]  # test/replay.py BREAK


def verdicts(variant):
    return {r["guideline"]: r["verdict"] for r in report("catalogue", variant)["report"]["results"]}


def test_the_catalogue_meets_what_it_offers():
    assert verdicts("as-recorded") == {**{g: "valid" for g in MET}, **NOT_OFFERED}


def test_each_fault_is_found():
    v = verdicts("broken")
    assert {g for g, x in v.items() if x == "invalid"} == set(BROKEN)
    assert all(v[g] == "valid" for g in MET if g not in BROKEN)


def test_without_cors_only_g1_8_changes():
    assert verdicts("no-cors") == {**verdicts("as-recorded"), "G1.8": "not-found"}


def test_an_empty_site_has_nothing():
    assert set(verdicts("empty").values()) == {"not-found", "not-applicable"}


@pytest.mark.parametrize("variant", VARIANTS)
def test_report_is_keyed_by_guideline(variant):
    r = report("catalogue", variant)["report"]
    ids = [x["guideline"] for x in r["results"]]
    assert len(ids) == len(set(ids))
    assert all({"guideline", "level", "title", "verdict", "url", "observed", "warnings"} <= set(x) for x in r["results"])
    assert sum(r["summary"].values()) == len(ids)


def test_g2_1_uses_the_een_model_when_given():
    import spii_check
    from replay import fetcher, load

    class Rejects:
        @staticmethod
        def model_validate(data):
            raise ValueError("1 validation error for ServiceBundle\nservice.trl: missing")

    site = load("catalogue")
    g21 = next(x for x in spii_check.check(site["address"], fetcher(site), Rejects)["results"] if x["guideline"] == "G2.1")
    assert g21["verdict"] == "invalid" and "required fields only" not in g21["observed"]


def test_an_unreachable_api_is_not_met():
    v = verdicts("api-unreachable")
    assert v["A1"] == "invalid" and v["G2.6"] == "invalid"  # listed, but they do not answer
    assert v["G4.1"] == v["G4.2"] == v["G4.3"] == "not-found"
    assert all(v[g] == "valid" for g in ["G1.1", "G1.2", "G1.8", "G2.1", "G3.1", "G3.2", "G4.5"])


@pytest.mark.parametrize("url", ["file:///etc/passwd", "ftp://example.org/", "http://127.0.0.1:8000/", "http://localhost/",
                                 "http://[::1]/", "http://10.0.0.1/", "http://192.168.1.1/", "http://169.254.169.254/latest/meta-data/",
                                 "http://metadata.google.internal/", "javascript:alert(1)"])
def test_no_requests_outside_public_http(url):
    """A checked site names further addresses itself; none may lead into the checking machine's network."""
    import spii_check
    r = spii_check.http_fetch(url)
    assert r.status == 0 and r.text in ("not an http(s) address", "not a public address")


def test_no_redirect_into_our_own_network():
    import urllib.request

    import spii_check
    req = urllib.request.Request("https://example.org/")
    with pytest.raises(ValueError):
        spii_check._Redirect().redirect_request(req, None, 302, "Found", {}, "http://169.254.169.254/")
