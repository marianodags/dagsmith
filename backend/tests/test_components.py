"""Component records. No test here opens the network: a pretended page takes the place of the maker's."""
import json
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select as rows_of

from dagsmith import components
from dagsmith.base import AgentError
from dagsmith.components import RATINGS, RULES, UNITS, checks, library, proven, says, select, sha256, status, verify
from dagsmith.db import AuditLog, ComponentReview

FUSE, MOTOR, DRIVER = "eaton-s506-2-r", "pololu-4884", "ti-drv8871"


def page(c, change=lambda text: text):
    """A page that says what the record quotes."""
    text = change(". ".join([c.named, *(f"{r.unit_quote} | {r.quote}" for r in c.ratings.values())]))
    return lambda url: f"<html><p>{text}</p></html>".encode()


def altered(id, rating, **more):
    c = library()[id]
    return c.model_copy(update={"ratings": c.ratings | {rating: c.ratings[rating].model_copy(update=more)}})


@pytest.fixture(autouse=True)
def alone(monkeypatch):
    (components.config.DATA / "component_checks.json").unlink(missing_ok=True)
    monkeypatch.setattr(components.httpx, "Client", lambda *a, **k: pytest.fail("a test opened the network"))


@pytest.fixture
def web(client):
    """Only this router, so these tests do not depend on where it is mounted. `client` makes the empty database."""
    app = FastAPI()
    app.include_router(components.router, prefix="/api")
    return TestClient(app)


# --- the shipped records ---

@pytest.mark.parametrize("id", library())
def test_every_shipped_record_is_complete_and_its_quotes_hold_its_numbers(id):
    c = library()[id]
    assert c.datasheet_url or c.product_url
    assert all(says(r) for r in c.ratings.values()), [n for n, r in c.ratings.items() if not says(r)]
    for name, r in c.ratings.items():
        unit = RATINGS[name][2]
        assert UNITS[r.unit][1] == unit and isinstance(r.value, str) <= (unit == ""), name
        assert (r.page is not None) == (r.url.lower().endswith(".pdf") or "lit/ds" in r.url), name
    assert proven(c, checks()[id]) == set(c.ratings), "make the checks again: python -m dagsmith.components --write"


def test_the_status_is_computed_and_never_shipped():
    data = json.loads(components.LIBRARY.read_text("utf-8"))
    assert not any("status" in c or "verified" in json.dumps(c) for c in data["components"])
    assert set(data["checks"]) == set(library()) and components.to_text(data) == components.LIBRARY.read_text("utf-8")
    c, k = library()[MOTOR], checks()[MOTOR]
    assert status(c, None) == "unverified" and status(c, k, k.at) == "verified"
    assert status(c, k, k.at + timedelta(days=181)) == "stale"
    assert status(c, k.model_copy(update={"found": k.found[1:]}), k.at) == "partly"
    assert status(c, k.model_copy(update={"named": False}), k.at) == "unverified"


def test_every_kind_has_records_and_the_microfactory_values_come_from_its_own_parts():
    assert {c.kind for c in library().values()} == set(RULES)
    n = components.rules._n
    assert library()["pololu-4885"].ratings["stall_current"].value == n("motor_stall") and library()[DRIVER].ratings["peak_current"].value == n("driver_a")
    assert library()["siemens-3su1100-1hb20-1pg0"].ratings["contact_dc13"].value == n("stop_a")
    assert '"fact"' in components.LIBRARY.read_text("utf-8")


# --- proof ---

def test_numbers_and_units_are_read_with_care():
    assert components._numbers("4V-8.4V, 3.3 - 5.5VDC, *2 -20 to +70, (1) –40") == {4, 8.4, 3.3, 5.5, 2, -20, 70, 1, -40}
    assert not says(altered(MOTOR, "stall_current", value=0.8).ratings["stall_current"])
    assert not says(altered(MOTOR, "stall_current", unit="mA").ratings["stall_current"])


def test_a_quote_that_is_not_on_the_page_fails():
    c = library()[MOTOR]
    assert not verify(c, page(c)).missing
    assert verify(c, page(c, lambda t: t.replace("Stall current @ 12V: 0.90 A", "Stall current @ 12V: 1.90 A"))).missing == ["rated_voltage", "stall_current"]
    assert verify(c, page(c, lambda t: t.replace("170 rpm", "170 rpms").replace("speed @ 12V: 170", "speed @ 12V: 1170"))).missing == ["no_load_speed"]
    other = verify(c, page(c, lambda t: t.replace(c.named, "item #: 48841")))
    assert not other.named and status(c, other) == "unverified"


def test_an_altered_number_fails_and_the_old_check_no_longer_counts():
    c, k = altered(MOTOR, "stall_torque", value=37.0), checks()[MOTOR]
    assert "stall_torque" in verify(c, page(c)).missing
    assert status(c, k, k.at) == "unverified" and sha256(c) != k.record_sha256


def test_an_edge_digit_is_not_a_piece_of_a_longer_number(tmp_path):
    (tmp_path / "a.html").write_text("limit 145 V and 5 A at 2.12", "utf-8")
    doc = components.Document(tmp_path / "a.html")
    assert not components._in(doc, "45 V", None) and components._in(doc, "145 V", None) and not components._in(doc, "at 2.1", None)


def test_a_page_that_cannot_be_read_is_no_check():
    def gone(url):
        raise AgentError("The maker's address was not found")
    with pytest.raises(AgentError, match="not found"):
        verify(library()[MOTOR], gone)
    with pytest.raises(AgentError):
        verify(library()[MOTOR], lambda url: b"%PDF-1.7 broken")


@pytest.mark.parametrize("url,ip", [("http://example.com/a", "93.184.216.34"), ("https://example.com/a", "127.0.0.1"), ("https://example.com/a", "192.168.1.1"), ("https://example.com:8765/a", "93.184.216.34"),
                                    ("https://me@example.com/a", "93.184.216.34"), ("https://example.com/a", "::1"), ("file:///c:/x", "93.184.216.34")])
def test_addresses_inside_the_network_are_never_opened(monkeypatch, url, ip):
    monkeypatch.setattr(components.socket, "getaddrinfo", lambda *a, **k: [(2, 1, 6, "", (ip, 443))])
    with pytest.raises(AgentError):
        components._public(url)


def test_a_redirect_is_checked_again(monkeypatch):
    monkeypatch.setattr(components.socket, "getaddrinfo", lambda host, *a, **k: [(2, 1, 6, "", ("127.0.0.1" if host == "inside.example" else "93.184.216.34", 443))])

    class Moved:
        has_redirect_location = True
        headers = {"location": "https://inside.example/"}
        __enter__, __exit__ = lambda self: self, lambda self, *a: None

    opened = []

    @contextmanager
    def open_(url, address):
        opened.append(url)
        yield Moved()

    monkeypatch.setattr(components, "_open", open_)
    with pytest.raises(AgentError, match="does not open"):
        components.fetch("https://maker.example/a.pdf")
    assert opened == ["https://maker.example/a.pdf"]


def test_fetch_tries_the_next_checked_address_when_the_first_does_not_connect(monkeypatch):
    monkeypatch.setattr(components.socket, "getaddrinfo", lambda *a, **k: [(2, 1, 6, "", ("93.184.216.34", 443)), (2, 1, 6, "", ("93.184.216.35", 443))])

    class Reply:
        has_redirect_location = False
        __enter__, __exit__ = lambda self: self, lambda self, *a: None
        raise_for_status = lambda self: None
        iter_bytes = lambda self: iter([b"ok"])

    tried = []

    class Client:
        def __init__(self, **kwargs):
            pass
        __enter__, __exit__ = lambda self: self, lambda self, *a: False

        def stream(self, method, url, **kwargs):
            tried.append(url)
            if len(tried) == 1:
                raise components.httpx.ConnectError("first address did not answer")
            return Reply()

    monkeypatch.setattr(components.httpx, "Client", Client)
    assert components.fetch("https://maker.example/a") == b"ok"
    assert tried == ["https://93.184.216.34/a", "https://93.184.216.35/a"]


def test_a_rebound_name_is_not_looked_up_or_opened_again(monkeypatch):
    asked = []

    def resolve(host, *a, **k):
        asked.append(host)
        return [(2, 1, 6, "", ("93.184.216.34" if len(asked) == 1 else "127.0.0.1", 443))]

    monkeypatch.setattr(components.socket, "getaddrinfo", resolve)

    class Reply:
        has_redirect_location = False
        __enter__, __exit__ = lambda self: self, lambda self, *a: None
        raise_for_status = lambda self: None
        iter_bytes = lambda self: iter([b"<html>ok</html>"])

    calls = []

    class Client:
        def __init__(self, **kwargs):
            pass
        __enter__, __exit__ = lambda self: self, lambda self, *a: False

        def stream(self, method, url, **kwargs):
            calls.append((method, url, kwargs))
            return Reply()

    monkeypatch.setattr(components.httpx, "Client", Client)
    assert components.fetch("https://maker.example/datasheet.pdf") == b"<html>ok</html>"
    assert asked == ["maker.example"]
    method, url, kwargs = calls[0]
    assert method == "GET" and url == "https://93.184.216.34/datasheet.pdf"
    assert kwargs["headers"]["Host"] == "maker.example"
    assert kwargs["extensions"] == {"sni_hostname": "maker.example"}


# --- choosing ---

NEEDS = {s[0]: {k: v for k, (v, _) in s[3].items()} for s in components.microfactory_needs()}


def option(kind, needs, id):
    return next(o for o in select(kind, needs)["options"] if o["component_id"] == id)


def test_undersized_parts_are_rejected_with_the_reason():
    slow, weak, strong = (option("motor", NEEDS["motor"], x) for x in ("pololu-4886", "pololu-4884", "pololu-4845"))
    assert slow["verdict"] == "rejected" and "Speed under load" in slow["reason"]
    assert strong["verdict"] == "rejected" and "Current when blocked" in strong["reason"]  # the neighbours cannot take it
    assert weak["verdict"] == "fits" and option("motor", NEEDS["motor"] | {"torque_nm": 0.2}, "pololu-4884")["verdict"] == "rejected"
    low = option("motor_driver", NEEDS["motor_driver"], "pololu-2990")
    assert low["verdict"] == "rejected" and "11 V" in low["reason"]
    assert option("motor_driver", NEEDS["motor_driver"] | {"motor_stall_a": 5}, DRIVER)["verdict"] == "rejected"
    assert option("servo", NEEDS["servo"] | {"signal_v": 1.8}, "feetech-fs5106b")["verdict"] == "rejected"  # signal too low
    assert option("fuse", NEEDS["fuse"], "eaton-s506-4-r")["verdict"] == "rejected"  # above the weakest plug


def test_a_missing_number_never_passes():
    for s in components.shortlist_microfactory():
        for o in s["options"]:
            assert all(r["has"] is not None for r in o["rows"] if r["result"] == "pass")
            assert o["verdict"] != "fits" or not o["missing"] and all(r["result"] == "pass" for r in o["rows"])
    fuse = option("fuse", NEEDS["fuse"], FUSE)
    assert "Voltage, DC" in fuse["missing"] and fuse["verdict"] == "missing_data"  # 250 V AC says nothing about DC
    assert "Current for long, up to the current limit" in option("motor_driver", NEEDS["motor_driver"], DRIVER)["missing"]
    assert option("motor", {}, MOTOR)["verdict"] == "missing_data"  # needs that nobody gave do not pass either


def test_a_number_that_was_not_found_counts_as_missing(monkeypatch):
    k = checks()[MOTOR]
    monkeypatch.setattr(components, "checks", lambda: {MOTOR: k.model_copy(update={"found": [x for x in k.found if x != "stall_torque"]})})
    o = option("motor", NEEDS["motor"], MOTOR)
    assert o["verdict"] == "missing_data" and {"Torque it can give for long", "Speed under load, slowest motor"} <= set(o["missing"])


def test_the_order_is_plain_and_unknown_words_are_refused():
    for s in components.shortlist_microfactory():
        rank = [(o["verdict"] == "rejected", len(o["missing"])) for o in s["options"]]
        assert s["options"] and rank == sorted(rank) and all(o["reason"] for o in s["options"])
        assert all(n["why"] and n["unit"] is not None for n in s["needs"])
    with pytest.raises(ValueError, match="Unknown need colour"):
        select("motor", {"colour": 1})
    with pytest.raises(ValueError, match="no rules"):
        select("rocket", {})


# --- routes ---

def test_routes_list_filter_and_shortlist(web):
    every = web.get("/api/components").json()
    assert len(every) == len(library()) and {c["status"] for c in every} <= {"verified", "stale"} and every[0]["availability"] is None
    assert {c["kind"] for c in web.get("/api/components?kind=fuse").json()} == {"fuse"}
    assert {c["category"] for c in web.get("/api/components?category=sensors").json()} == {"sensors"}
    assert [c["id"] for c in web.get("/api/components?q=drv8871").json()] == [DRIVER]
    assert web.get("/api/components?status=unverified").json() == [] and web.get("/api/components?category=cars").status_code == 422
    lists = web.get("/api/components/shortlist").json()
    assert {"motor", "motor_driver", "servo", "fuse", "wire", "beam_sensor", "emergency_stop"} <= {s["id"] for s in lists}
    assert web.get(f"/api/components/{FUSE}").json()["needs_review"] and web.get("/api/components/nothing").status_code == 404


def test_a_check_on_your_click_is_kept_and_a_failed_one_changes_nothing(web, dbs, monkeypatch):
    c = library()[MOTOR]
    monkeypatch.setattr(components, "verify", lambda x: verify(x, page(x, lambda t: t.replace("170 rpm", "150 rpm"))))
    after = web.post(f"/api/components/{MOTOR}/verify").json()
    assert after["status"] == "partly" and [r["name"] for r in after["ratings"] if not r["proven"]] == ["no_load_speed"]

    def off(x):
        raise AgentError("The maker's site is too slow")
    monkeypatch.setattr(components, "verify", off)
    failed = web.post(f"/api/components/{MOTOR}/verify")
    assert failed.status_code == 502 and "older check stays" in failed.json()["detail"]
    assert web.get(f"/api/components/{MOTOR}").json()["checked_at"] == after["checked_at"]
    assert [x.outcome for x in dbs.scalars(rows_of(AuditLog).where(AuditLog.action == "component.verify"))] == ["ok", "failed"]
    (components.config.DATA / "component_checks.json").write_text(json.dumps({MOTOR: {"at": "x"}}), "utf-8")
    assert web.get(f"/api/components/{MOTOR}").json()["status"] in ("verified", "stale") and c.id == MOTOR


def test_a_review_belongs_to_exactly_this_record(web, dbs, monkeypatch):
    monkeypatch.setattr(components, "verify", lambda x: verify(x, page(x)))
    seen = web.post(f"/api/components/{FUSE}/verify").json()["record_sha256"]
    body = {"record_sha256": seen, "approved": True, "reason": "I read the sheet"}
    assert web.post(f"/api/components/{FUSE}/review", json=body | {"record_sha256": "0" * 64}).status_code == 409
    assert web.post(f"/api/components/{FUSE}/review", json=body | {"reason": "  "}).status_code == 422
    made = web.post(f"/api/components/{FUSE}/review", json=body)
    assert made.status_code == 201 and made.json()["review"]["current"] and made.json()["review"]["approved"]
    assert dbs.scalar(rows_of(AuditLog).where(AuditLog.action == "component.review")).outcome == "approved"

    new = altered(FUSE, "rated_current", value=3.0)
    monkeypatch.setattr(components, "_shipped", lambda: ({FUSE: new}, {}))
    old = web.get(f"/api/components/{FUSE}").json()
    assert not old["review"]["current"] and old["status"] == "unverified"
    refused = web.post(f"/api/components/{FUSE}/review", json=body | {"record_sha256": sha256(new)})
    assert refused.status_code == 409 and "Check it again" in refused.json()["detail"]
    assert web.post(f"/api/components/{FUSE}/review", json=body | {"record_sha256": sha256(new), "approved": False}).status_code == 201
    assert len(dbs.scalars(rows_of(ComponentReview)).all()) == 2


def test_a_check_from_the_future_is_not_believed(monkeypatch):
    k = checks()[MOTOR]
    components._keep(MOTOR, k.model_copy(update={"at": datetime.now(UTC) + timedelta(days=400), "found": []}))
    assert checks()[MOTOR].at == k.at
