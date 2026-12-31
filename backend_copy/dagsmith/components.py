"""Component records: bought parts whose numbers were found, word for word, in their makers' own pages, and plain rules that choose between them.

A record ships in component_library.json. Its status is never written there: it follows from the newest check, which code made
by reading the page again and which belongs to exactly this record. Choosing uses only numbers that such a check found.
"""
import functools
import hashlib
import ipaddress
import json
import logging
import re
import socket
import tempfile
import threading
import time
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import urljoin, urlsplit, urlunsplit

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError
from sqlalchemy import select as rows_of
from sqlalchemy.orm import Session

from . import calculators, config, microfactory
from . import microfactory_rules as rules
from .base import AgentError
from .db import ComponentReview, session
from .microfactory_circuit import FUSE_A, R_HEAD, V5, V33
from .microfactory_electronics import _pattern
from .research import MAX_BYTES, Document
from .safety import SafetyClass, audit

log = logging.getLogger("dagsmith.components")
LIBRARY = Path(__file__).with_name("component_library.json")
STALE = timedelta(days=180)
SECONDS = 60  # for one document
NEAR = 2  # pages before and after the noted one, so a changed document cannot keep the PC busy
_busy = threading.Lock()  # one check at a time

Category = Literal["mechanical", "electronics", "sensors", "actuators"]
Status = Literal["verified", "partly", "unverified", "stale"]
# kind -> name for people, and whether a person must agree before it is used, because a wrong choice can hurt or start a fire
KINDS = {
    "motor": ("Gear motor", False), "servo": ("Servo", False), "motor_driver": ("Motor driver", True), "regulator": ("5 V regulator", True), "fuse": ("Fuse", True), "fuse_holder": ("Fuse holder", True),
    "wire": ("Wire", True), "emergency_stop": ("Emergency stop button", True), "beam_sensor": ("Light beam sensor", False), "power_sensor": ("Current and voltage sensor", False), "controller": ("Controller board", False),
    "belt": ("Conveyor belt", False), "bearing": ("Bearing", False), "shaft_hub": ("Hub for a shaft", False),
}
# rating -> group, name for people, unit that rules calculate in ("" for a text)
RATINGS = {
    "supply_min": ("electrical", "Lowest supply voltage", "V"), "supply_max": ("electrical", "Highest supply voltage", "V"), "rated_voltage": ("electrical", "Made for", "V"),
    "output_voltage": ("electrical", "Output voltage", "V"), "output_current": ("electrical", "Current for long", "A"), "peak_current": ("electrical", "Peak current", "A"), "rated_current": ("electrical", "Rated current", "A"),
    "no_load_current": ("electrical", "Current without load", "A"), "stall_current": ("electrical", "Current when blocked", "A"), "logic_high": ("electrical", "Lowest signal that counts as on", "V"),
    "voltage_ac": ("electrical", "Rated voltage, AC", "V"), "voltage_dc": ("electrical", "Rated voltage, DC", "V"), "breaking_current": ("electrical", "Current it can safely break", "A"),
    "opens_at": ("electrical", "Opens within 2 minutes at", "x"), "contact_dc13": ("electrical", "Contact, DC-13", "A"), "contacts": ("electrical", "Contacts that open", ""), "ampacity": ("electrical", "Current the wire may carry", "A"),
    "wire_ohm": ("electrical", "Resistance", "Ω/m"), "bus_max": ("electrical", "Highest voltage it can measure", "V"), "current_range": ("electrical", "Highest current it can measure", "A"),
    "led_current": ("electrical", "Highest lamp current", "A"), "adc_max": ("electrical", "Highest voltage it measures well", "V"),
    "no_load_speed": ("mechanical", "Speed without load", "rpm"), "stall_torque": ("mechanical", "Torque when blocked", "Nm"), "rated_torque": ("mechanical", "Torque for long", "Nm"), "gear_ratio": ("mechanical", "Gear ratio", ""), "encoder": ("mechanical", "Encoder", ""),
    "range": ("mechanical", "Sensing distance", "mm"), "direct_opening": ("mechanical", "Opens its contact by force", ""), "stop_standard": ("mechanical", "Emergency stop standard", ""),
    "pulley_min": ("mechanical", "Smallest roller", "mm"), "tensile": ("mechanical", "Highest pull for each mm of width", "N/mm"), "dynamic_load": ("mechanical", "Dynamic load", "N"), "static_load": ("mechanical", "Static load", "N"),
    "speed_max": ("mechanical", "Highest speed", "rpm"), "bore": ("dimensions", "Fits a shaft of", "mm"), "shaft": ("dimensions", "Shaft", "mm"), "size": ("dimensions", "Size", ""), "conductor": ("dimensions", "Conductor", ""),
    "package": ("dimensions", "Package", ""), "temp_min": ("temperature", "Lowest temperature", "°C"), "temp_max": ("temperature", "Highest temperature", "°C"),
}
# unit in a maker's page -> factor, unit for calculating, other ways to write it
UNITS = {
    "V": (1, "V", ()), "mV": (0.001, "V", ()), "A": (1, "A", ()), "mA": (0.001, "A", ()), "Nm": (1, "Nm", ()), "kg·cm": (0.0980665, "Nm", ("kg.cm",)), "rpm": (1, "rpm", ()), "min -1": (1, "rpm", ()), "mm": (1, "mm", ()), "cm": (10, "mm", ()),
    "N": (1, "N", ()), "N/mm": (1, "N/mm", ()), "°C": (1, "°C", ("℃", "o C")), "Ω/1000ft": (1 / 304.8, "Ω/m", ()), "In": (1, "x", ()), "": (1, "", ()),
}

Line = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
Word = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Rating(Strict):
    value: float | Word
    unit: Literal[tuple(UNITS)] = ""
    quote: Line
    unit_quote: str = Field("", max_length=160)  # the heading of a table, when the line itself has no unit
    url: str = Field(pattern=r"^https://")
    page: int | None = Field(None, ge=1)  # of a PDF


class Availability(Strict):
    seen: Word
    where: Word
    on: Word


class Component(Strict):
    id: str = Field(pattern=r"^[a-z0-9_-]{2,80}$")
    manufacturer: Word
    mpn: Word
    name: Word
    category: Category
    kind: Literal[tuple(KINDS)]
    datasheet_url: str | None = Field(pattern=r"^https://")
    product_url: str | None = Field(pattern=r"^https://")
    named: Word  # how the maker's document names this part, so numbers of another part cannot pass
    part: str = ""  # its id in microfactory_rules.PARTS, when the Microfactory's own design uses it
    availability: Availability | None = None  # None: nobody looked
    note: str = Field("", max_length=400)
    ratings: dict[Literal[tuple(RATINGS)], Rating] = Field(min_length=1)


class Check(Strict):
    """What code found when it read the maker's pages."""
    at: datetime
    record_sha256: str
    named: bool
    found: list[str]
    missing: list[str]
    documents: dict[str, str]  # address -> SHA-256


def _record(raw: dict) -> Component:
    """A rating with `fact` takes quote, address and page from the parts of the Microfactory, so no line is kept twice."""
    raw = dict(raw)
    home = raw.get("datasheet_url") or raw.get("product_url")
    ratings = {}
    for name, r in raw["ratings"].items():
        r = dict(r)
        part = r.pop("part", raw.get("part"))
        if what := r.pop("fact", None):
            source = next(p for p in rules.PARTS if p["id"] == part)
            f = next(f for f in source["facts"] if f["what"] == what and f["confirmed"])
            r |= {"quote": f["quote"], "url": f.get("url", source["url"]), "page": int(f["page"]) if f["page"] else None}
        ratings[name] = {"url": home} | r
    return Component(**raw | {"ratings": ratings})


@functools.cache
def _shipped() -> tuple[dict[str, Component], dict[str, Check]]:
    data = json.loads(LIBRARY.read_text("utf-8"))
    found = [_record(raw) for raw in data["components"]]
    return {c.id: c for c in found}, {id: Check(**c) for id, c in data["checks"].items()}


def library() -> dict[str, Component]:
    return _shipped()[0]


def sha256(c: Component) -> str:
    return hashlib.sha256(json.dumps(c.model_dump(mode="json"), sort_keys=True, ensure_ascii=False).encode()).hexdigest()


# --- proof ---

def _numbers(text: str) -> set[float]:
    """Every number in a line. A dash is a minus sign only when it stands alone in front, so "4V-8.4V" and "3.3 - 5 V" are ranges."""
    return {-float(m[2]) if m[1] else float(m[2]) for m in re.finditer(r"((?<![^\s(])[-–−])?(?<![\d.])(\d+(?:\.\d+)?)", text)}


def says(r: Rating) -> bool:
    """The quote itself holds the value and its unit. Without this a number could be changed and keep its old quote."""
    if isinstance(r.value, str):
        return re.sub(r"\s", "", r.value) in re.sub(r"\s", "", r.quote)
    names = "|".join(re.escape(x).replace(r"\ ", r"\s*") for x in (r.unit, *UNITS[r.unit][2]))
    return r.value in _numbers(r.quote) and (not r.unit or bool(re.search(rf"(?<![A-Za-z])(?:{names})(?:DC|dc|AC|ac)?(?![A-Za-z])", r.unit_quote or r.quote)))


def _in(doc: Document, text: str, page: int | None) -> bool:
    """The same characters in the same order, close to the noted page. A number at the edge must not be the piece of a longer one."""
    pattern = re.compile((r"(?<![\d.])" if text[0].isdigit() else "") + _pattern(text) + (r"(?![\d]|\.\d)" if text[-1].isdigit() else ""))
    pages = range(len(doc.pages)) if page is None else range(max(0, page - 1 - NEAR), min(len(doc.pages), page + NEAR))
    for i in list(pages)[:2 * NEAR + 1]:
        if i not in doc.cache:
            doc.cache[i] = re.sub(r"\s+", " ", doc.pages[i].extract_text() or "")
        if pattern.search(doc.cache[i]):
            return True
    return False


def _public(url: str) -> tuple[str, ...]:
    """Only public https addresses. Returns the checked addresses, so the request goes to those exact addresses."""
    try:
        at = urlsplit(url)
        good = at.scheme == "https" and at.hostname and at.port in (None, 443) and not at.username and not at.password
        found = socket.getaddrinfo(at.hostname, 443, type=socket.SOCK_STREAM) if good else []
        addresses = tuple(dict.fromkeys(a[4][0] for a in found))
        good = good and bool(addresses) and all(ipaddress.ip_address(address).is_global for address in addresses)
    except (OSError, ValueError) as e:
        raise AgentError("The maker's address was not found") from e
    if not good:
        raise AgentError("The maker's site leads to an address that Dagsmith does not open")
    return addresses


def _host_name(host: str) -> str:
    try:
        return host.encode("idna").decode("ascii")
    except UnicodeError:
        return host


@contextmanager
def _open(url: str, addresses: tuple[str, ...]):
    """Open the checked addresses in order, with the maker's name as the host and TLS name, so DNS cannot change in between."""
    at = urlsplit(url)
    host = _host_name(at.hostname or "")
    last = None
    with httpx.Client(timeout=20) as client:
        for address in addresses:
            literal = f"[{address}]" if ":" in address else address
            pinned = urlunsplit(("https", literal, at.path or "/", at.query, ""))
            try:
                stream = client.stream("GET", pinned, headers={"User-Agent": "Mozilla/5.0", "Host": host}, extensions={"sni_hostname": host}, timeout=20)
                r = stream.__enter__()
            except (httpx.ConnectError, httpx.ConnectTimeout) as e:
                last = e
                continue
            try:
                yield r
            finally:
                stream.__exit__(None, None, None)
            return
    if last is not None:
        raise last


def fetch(url: str) -> bytes:
    """The document as it is now. research.fetch keeps a saved copy, which would prove nothing about today."""
    end = time.monotonic() + SECONDS
    for _ in range(6):
        addresses = _public(url)
        with _open(url, addresses) as r:
            if r.has_redirect_location:
                location = r.headers.get("location")
                if not location:
                    raise AgentError("The maker's site sent a redirect without an address")
                url = urljoin(url, location)
                continue
            r.raise_for_status()
            body = bytearray()
            for chunk in r.iter_bytes():
                body += chunk
                if len(body) > MAX_BYTES:
                    raise AgentError("The document is too large")
                if time.monotonic() > end:
                    raise AgentError("The maker's site is too slow")
            return bytes(body)
    raise AgentError("The maker's site sends Dagsmith from page to page")


def verify(c: Component, load=fetch) -> Check:
    """Reads every page of the record again and looks up each line. Raises when a page cannot be read, because that says nothing about the numbers."""
    docs, sums = {}, {}
    with tempfile.TemporaryDirectory(prefix="dagsmith-") as folder:
        for i, url in enumerate(dict.fromkeys(r.url for r in c.ratings.values())):
            try:
                body = load(url)
                file = Path(folder, f"{i}{'.pdf' if body.startswith(b'%PDF') else '.html'}")
                file.write_bytes(body)
                docs[url] = Document(file)
            except AgentError as e:
                raise AgentError(f"{e}: {url}") from e
            except httpx.HTTPStatusError as e:
                raise AgentError(f"The maker's site answered {e.response.status_code}: {url}") from e
            except Exception as e:  # pypdf and httpx raise many kinds
                raise AgentError(f"This page could not be read ({type(e).__name__}): {url}") from e
            sums[url] = docs[url].sha256
        try:
            found = [n for n, r in c.ratings.items() if says(r) and _in(docs[r.url], r.quote, r.page) and (not r.unit_quote or _in(docs[r.url], r.unit_quote, r.page))]
            named = any(_in(d, c.named, None) for d in docs.values()) or any(_in(docs[r.url], c.named, r.page) for r in c.ratings.values())
        except Exception as e:
            raise AgentError(f"A document could not be read ({type(e).__name__})") from e
    return Check(at=datetime.now(UTC).replace(microsecond=0), record_sha256=sha256(c), named=named, found=found, missing=[n for n in c.ratings if n not in found], documents=sums)


# --- the newest check of each record ---

def _local() -> dict[str, dict]:
    """Checks made on this computer. shortcut: one small file, a table when there are thousands of records."""
    try:
        data = json.loads((config.DATA / "component_checks.json").read_text("utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _keep(id: str, check: Check) -> None:
    config.DATA.mkdir(parents=True, exist_ok=True)
    file = config.DATA / "component_checks.json"
    part = file.with_suffix(".part")
    part.write_text(json.dumps(_local() | {id: check.model_dump(mode="json")}, indent=1), "utf-8")
    part.replace(file)


def checks() -> dict[str, Check]:
    """The newest check of each record. One for an older version of a record counts for nothing."""
    parts, shipped = _shipped()
    local, out = _local(), {}
    for id, c in parts.items():
        known = [shipped[id]] if id in shipped else []
        try:
            known += [Check(**local[id])] if id in local else []
        except (ValidationError, TypeError):
            log.warning("The saved check of %s is damaged and is left out", id)
        now = datetime.now(UTC)
        known = [k for k in known if k.at.tzinfo and k.at <= now + timedelta(days=1) and k.record_sha256 == sha256(c)]
        if known:
            out[id] = max(known, key=lambda k: k.at)
    return out


def proven(c: Component, check: Check | None) -> set[str]:
    """The ratings that count: found by the newest check of exactly this record."""
    if not check or not check.named or check.record_sha256 != sha256(c):
        return set()
    return {n for n, r in c.ratings.items() if n in check.found and says(r)}


def status(c: Component, check: Check | None, now: datetime | None = None) -> Status:
    good = proven(c, check)
    if not good:
        return "unverified"
    if (now or datetime.now(UTC)) - check.at > STALE:
        return "stale"
    return "verified" if good == set(c.ratings) else "partly"


# --- choosing ---

# kind -> (need, what is checked, how, rating, reserve). "min": the rating must reach need x reserve. "max": need must reach rating x reserve.
# "reach": like "min", but room to spare means nothing. "same": within 5 %. "says": the maker's page must say it. A name with ~ is worked out in _worked_out.
_WARM = ("room_c", "Works in the warm air of the case", "reach", "temp_max", 1)
RULES = {
    "motor": [("supply_v", "Made for this supply", "same", "rated_voltage", 1), ("torque_nm", "Torque it can give for long", "min", "~steady_torque", 1), ("speed_rpm", "Speed under load, slowest motor", "min", "~slow_speed", 1),
              ("max_blocked_a", "Current when blocked, for driver and stop button", "max", "stall_current", 1), (None, "Has an encoder, to notice a stuck belt", "says", "encoder", 1)],
    "motor_driver": [("supply_low_v", "Lowest supply", "max", "supply_min", 1), ("spike_v", "Highest voltage, with spikes", "min", "supply_max", 1), ("motor_stall_a", "Current of the blocked motor for a moment", "min", "peak_current", 1.25),
                     ("limit_a", "Current for long, up to the current limit", "min", "output_current", 1), ("signal_v", "Understands the controller's signal", "max", "logic_high", 1), _WARM],
    "servo": [("supply_low_v", "Lowest supply", "max", "supply_min", 1), ("supply_high_v", "Highest supply", "min", "supply_max", 1), ("torque_nm", "Torque for long", "min", "rated_torque", 1),
              ("signal_v", "Understands the controller's signal", "max", "logic_high", 1), ("max_blocked_a", "Current when blocked, for its 5 V supply", "max", "stall_current", 1), _WARM],
    "regulator": [("output_v", "Output voltage", "same", "output_voltage", 1), ("supply_low_v", "Lowest input", "max", "supply_min", 1), ("spike_v", "Highest input, with spikes", "min", "supply_max", 1), ("load_a", "Current for long", "min", "output_current", 1.25), _WARM],
    "fuse": [("load_a", "Holds the normal current", "min", "rated_current", 1.25), ("peak_a", "Holds while motor and servo are blocked", "min", "~holds", 1), ("wire_limit_a", "Not above what the weakest plug and wire take", "max", "rated_current", 1), ("voltage_v", "Voltage, DC", "min", "voltage_dc", 1),
             ("short_a", "Breaks what the adapter can push", "min", "breaking_current", 1), _WARM],
    "fuse_holder": [("fuse_a", "Current of the fuse", "min", "rated_current", 1.25), ("voltage_v", "Voltage", "min", "voltage_ac", 1), _WARM],
    "wire": [("carry_a", "Carries what the fuse lets through", "min", "ampacity", 1), ("voltage_v", "Voltage of its insulation", "min", "voltage_ac", 1), ("max_ohm_m", "Loses little voltage on the way", "max", "wire_ohm", 1), _WARM],
    "emergency_stop": [("load_a", "Contact breaks a motor's current, DC-13", "min", "contact_dc13", 1.25), ("contacts", "Contacts that open", "reach", "contacts", 1), (None, "Opens by force, even when a contact sticks", "says", "direct_opening", 1), (None, "Built to an emergency stop standard", "says", "stop_standard", 1), _WARM],
    "beam_sensor": [("distance_mm", "Reaches across the belt", "min", "range", 1), ("supply_v", "Works from 5 V", "min", "supply_max", 1), _WARM],
    "power_sensor": [("logic_v", "Works from 3.3 V", "max", "supply_min", 1), ("spike_v", "Highest voltage it can measure", "min", "bus_max", 1), ("load_a", "Highest current it can measure", "min", "current_range", 1), _WARM],
    "controller": [("supply_v", "Runs from the 5 V rail", "same", "rated_voltage", 1), ("signal_v", "Measures the highest signal of the light beams", "min", "adc_max", 1)],
    "belt": [("roller_mm", "Bends around this roller", "max", "pulley_min", 1), ("pull_n_mm", "Pull for each mm of width", "min", "tensile", 3), _WARM],
    "bearing": [("shaft_mm", "Fits the shaft", "same", "bore", 1), ("load_n", "Load while standing still", "min", "static_load", 2), ("speed_rpm", "Speed", "min", "speed_max", 2)],
    "shaft_hub": [("shaft_mm", "Fits the shaft of the motor", "same", "bore", 1)],
}
WANTED = {"min": "at least ", "reach": "at least ", "max": "at most ", "same": "", "says": ""}
assert set(RULES) == set(KINDS)
ORDER = ("Parts that fail a check come last. Then: fewer missing numbers first, then a fully checked record, then the most room at its tightest check, where three times is enough. This is an order for you to look at, not a purchase.")
NEED_UNITS = {name: RATINGS[rating][2] for table in RULES.values() for name, _, _, rating, _ in table if name and rating in RATINGS} | {"torque_nm": "Nm", "speed_rpm": "rpm", "peak_a": "A"}


def _worked_out(kind: str, n: dict[str, float], needs: dict[str, float | None]) -> tuple[dict[str, float], dict[str, str]]:
    """Values that no page prints, from ones that it does. One missing number leaves the result out."""
    out, how = {}, {}
    if kind == "motor" and "stall_torque" in n:
        share = rules._n("motor_share")
        out["~steady_torque"], how["~steady_torque"] = n["stall_torque"] * share, f"{share:.0%} of the torque when blocked, the share that Pololu advises"
        if {"no_load_speed", "rated_voltage"} <= set(n) and needs.get("torque_nm") is not None and needs.get("supply_low_v") is not None:
            out["~slow_speed"] = max(0, n["no_load_speed"] * 0.8 * (needs["supply_low_v"] / n["rated_voltage"] - needs["torque_nm"] / n["stall_torque"]))
            how["~slow_speed"] = "Speed without load, 20 % slower motor, at the lowest supply and this torque"
    if kind == "fuse" and "rated_current" in n and needs.get("peak_a") is not None:
        if n["rated_current"] >= needs["peak_a"]:
            out["~holds"] = n["rated_current"]
        else:
            how["~holds"] = "This current is above the rated one, and the sheet gives no time for which the fuse must hold it"
    return out, how


def _row(rule: tuple, needs: dict[str, float | None], n: dict[str, float], texts: dict[str, str], how: dict[str, str]) -> dict:
    need, label, kind, rating, reserve = rule
    row = {"check": label, "kind": kind, "need": needs.get(need) if need else None, "has": n.get(rating, texts.get(rating)), "unit": NEED_UNITS.get(need or "", ""), "reserve": reserve, "room": None, "result": "unknown", "why": how.get(rating, "")}
    if kind == "says":
        return row | ({"result": "pass"} if row["has"] else {"why": "The maker's page we read does not say it"})
    if row["has"] is None:
        return row | {"why": row["why"] or ("It cannot be worked out, a number is missing" if rating.startswith("~") else "The maker's page we read does not give this number")}
    if row["need"] is None:
        return row | {"why": "The design has not decided this yet"}
    has, want = row["has"], row["need"]
    if kind == "same":
        return row | {"result": "pass" if abs(has - want) <= 0.05 * abs(want) else "fail"}
    if kind == "reach":
        return row | {"result": "pass" if has >= want else "fail"}
    room = (has / want if want else float("inf")) if kind == "min" else (want / has if has else float("inf"))
    return row | {"room": round(room, 3) if room != float("inf") else None, "result": "pass" if room >= reserve else "fail"}


def _judge(c: Component, check: Check | None, needs: dict[str, float | None]) -> dict:
    good = proven(c, check)
    n = {k: r.value * UNITS[r.unit][0] for k, r in c.ratings.items() if k in good and not isinstance(r.value, str)}
    texts = {k: r.value for k, r in c.ratings.items() if k in good and isinstance(r.value, str)}
    more, how = _worked_out(c.kind, n, needs)
    rows = [_row(rule, needs, n | more, texts, how) for rule in RULES[c.kind]]
    bad, open_ = [r for r in rows if r["result"] == "fail"], [r["check"] for r in rows if r["result"] == "unknown"]
    tight = min((r for r in rows if r["room"] is not None), key=lambda r: r["room"] / r["reserve"], default=None)
    say = lambda x, unit: f"{x:.3g} {unit}".strip() if isinstance(x, float | int) else str(x)
    if bad:
        reason = "Does not fit. " + ". ".join(f"{r['check']}: it has {say(r['has'], r['unit'])}, wanted {WANTED[r['kind']]}{say(r['need'], r['unit'])}" + (f" with a reserve of {r['reserve']:g} times" if r["reserve"] > 1 else "") for r in bad)
    else:
        reason = (f"{sum(r['result'] == 'pass' for r in rows)} of {len(rows)} checks hold" + (f". Tightest: {tight['check'][0].lower()}{tight['check'][1:]}, {tight['room']:.2f} times what is needed" if tight else "")
                  + (f". Not known: {', '.join(x[0].lower() + x[1:] for x in open_)}" if open_ else ""))
    return {"component_id": c.id, "verdict": "rejected" if bad else "missing_data" if open_ else "fits", "reason": reason, "rows": rows, "missing": open_, "status": status(c, check), "room": round(tight["room"], 3) if tight else None}


def select(kind: str, needs: dict[str, float | None]) -> dict:
    """Every record of a kind against these needs, in order, with a reason for each. A need that is None is not decided yet, and a missing number never passes."""
    if kind not in RULES:
        raise ValueError(f"There are no rules for {kind}. Known: {', '.join(RULES)}")
    known = {r[0] for r in RULES[kind] if r[0]} | ({"supply_low_v"} if kind == "motor" else set())
    if odd := set(needs) - known:
        raise ValueError(f"Unknown need {', '.join(sorted(odd))}. {kind} knows {', '.join(sorted(known))}")
    newest = checks()
    options = [_judge(c, newest.get(c.id), needs) for c in library().values() if c.kind == kind]
    place = {"verified": 0, "partly": 1, "stale": 2, "unverified": 3}
    options.sort(key=lambda o: (o["verdict"] == "rejected", len(o["missing"]), place[o["status"]], -min(o["room"] or 0, 3), o["component_id"]))
    return {"kind": kind, "name": KINDS[kind][0], "needs_review": KINDS[kind][1], "options": options, "order": ORDER}


def _mechanical(calculation: str, result: str) -> float:
    """One result of the design's mechanical calculations."""
    values = next(c[2] for c in rules.mechanical()["calculations"] if c[0] == calculation)
    return getattr(calculators, calculation)(**{k: v[0] for k, v in values.items()})[result]


def microfactory_needs() -> list[tuple[str, str, str, dict[str, tuple[float | None, str]]]]:
    """(id, kind, job, {need: (value, where it comes from)}). Every number is taken from the design's own calculations."""
    n, amps, (rpm, nm) = rules._n, rules._currents(), rules._belt()
    low, high5, low5 = n("adapter_v") * (1 - n("adapter_error")) - n("wires"), V5 * (1 + n("buck_error")), V5 * (1 - n("buck_error"))
    signal = V33 * (1 - n("v33_error"))
    room = {"room_c": (n("room"), "Air inside the case, assumed")}
    spike = {"spike_v": (n("clamp_v"), "Most that the spike guard lets through")}
    supply = {"supply_low_v": (low, "Adapter at its lowest, less what the wires lose")}
    volts = {"voltage_v": (n("shutdown_v"), "The adapter switches off here at the latest")}
    logic = {"signal_v": (signal, "3.3 V of the controller board at its lowest, assumed error")}
    others = amps["safe"]["worst"] - amps["motor"]["worst"]
    return [
        ("motor", "motor", "Drives the belt", supply | {"supply_v": (n("adapter_v"), "Adapter"), "torque_nm": (nm, "Belt torque with a reserve of 3. Weight and friction are assumed"), "speed_rpm": (rpm, "Roller speed for the belt speed of the design"),
                                                         "max_blocked_a": (min(n("driver_a") / 1.25, n("stop_a") - others), "What the stop button's contact can take beside a blocked servo, or the driver with its reserve, whichever is less")}),
        ("motor_driver", "motor_driver", "Switches the belt motor", supply | spike | logic | room | {"motor_stall_a": (amps["motor"]["worst"], "Blocked motor of the design at the highest supply"), "limit_a": (rules._trip()["high"], "Highest current limit that the design sets")}),
        ("servo", "servo", "Turns the chute", logic | room | {"supply_low_v": (low5, "Servo supply at its lowest"), "supply_high_v": (high5, "Servo supply at its highest"), "torque_nm": (_mechanical("swing_arm", "torque_nm"), "Torque for the turn with a reserve of 2. Weight and length of the chute are assumed"),
                                                             "max_blocked_a": (n("buck_a"), "Lowest current that the 5 V supply of the design is stated for")}),
        ("servo_supply", "regulator", "5 V for the servo", supply | spike | room | {"output_v": (V5, "The circuit"), "load_a": (amps["servo"]["worst"], "Blocked servo at the highest 5 V")}),
        ("logic_supply", "regulator", "5 V for the controller", supply | spike | room | {"output_v": (V5, "The circuit"), "load_a": (amps["five"]["worst"], "Controller with Wi-Fi peaks, lamps and encoder")}),
        ("fuse", "fuse", "The only way in for the 12 V", volts | room | {"load_a": (amps["total"]["normal"], "Whole machine in normal work"), "peak_a": (amps["total"]["worst"], "Motor and servo blocked at once"), "wire_limit_a": (n("plug_a"), "One pin of a small plug, assumed"), "short_a": (n("overload_high"), "Most that the adapter gives before it switches off")}),
        ("fuse_holder", "fuse_holder", "Holds the fuse", volts | room | {"fuse_a": (FUSE_A, "Fuse of the design")}),
        ("wire", "wire", "12 V and motor wires", volts | room | {"carry_a": (n("fuse_opens") * FUSE_A, "The fuse opens only at this current, within minutes"), "max_ohm_m": (n("wires") / amps["total"]["worst"] / 1.0, "0.1 V may be lost at the highest current. 0.5 m there and 0.5 m back, assumed")}),
        ("emergency_stop", "emergency_stop", "Cuts the power of everything that moves", room | {"load_a": (amps["safe"]["worst"], "Motor and servo blocked at once"), "contacts": (2, "One cuts the power, one tells the controller")}),
        ("beam_sensor", "beam_sensor", "Sees objects at the entry and in the bins", room | {"distance_mm": (rules.FAR_MM, "The longer of the two distances that the design works with"), "supply_v": (V5, "The circuit")}),
        ("power_sensor", "power_sensor", "Could measure the supply. The design now reads only its voltage, with two resistors", spike | room | {"logic_v": (signal, "3.3 V at its lowest"), "load_a": (amps["total"]["worst"], "Whole machine, motor and servo blocked")}),
        ("controller", "controller", "Runs the program", {"supply_v": (V5, "The circuit"), "signal_v": (rules.beam_volts(R_HEAD)["clear_high"], "Clear light beam at the highest 3.3 V")}),
        ("belt", "belt", "Carries the objects", room | {"roller_mm": (float(microfactory.ROLLER_MM), "Roller of the design"), "pull_n_mm": (None, "The width of the belt is not decided")}),
        ("bearing", "bearing", "Holds the rollers", {"shaft_mm": (None, "The roller shaft is not designed"), "load_n": (_mechanical("belt_tension", "roller_load_n"), "Whole load of one roller at the proposed belt tension, as if one bearing took it all. Weight and friction are assumed"), "speed_rpm": (rpm, "Roller speed")}),
        ("shaft_hub", "shaft_hub", "Joins roller and motor", {"shaft_mm": (4.0, "Shaft of the 25D motors on this list")}),
    ]


def shortlist_microfactory() -> list[dict]:
    """The sourced shortlist for the sorting machine. For a kind with `needs_review` the word of a person is still missing."""
    out = []
    for id, kind, job, needs in microfactory_needs():
        found = select(kind, {k: v for k, (v, _) in needs.items()})
        out.append({"id": id, "job": job, **found, "needs": [{"name": k, "value": v, "unit": NEED_UNITS[k], "why": why} for k, (v, why) in needs.items()],
                    "in_design": [c.id for c in library().values() if c.kind == kind and c.part]})
    return out


# --- routes ---

router = APIRouter(prefix="/components")
DB = Annotated[Session, Depends(session)]


class RatingOut(Rating):
    name: str
    group: str
    label: str
    proven: bool


class ReviewOut(BaseModel):
    approved: bool
    reason: str
    at: datetime
    by: str
    current: bool  # false: the record changed since, so this word no longer counts


class ComponentOut(BaseModel):
    id: str
    manufacturer: str
    mpn: str
    name: str
    category: Category
    kind: str
    kind_name: str
    datasheet_url: str | None
    product_url: str | None
    availability: Availability | None
    note: str
    ratings: list[RatingOut]
    status: Status
    named: bool
    checked_at: datetime | None
    record_sha256: str
    in_design: bool
    needs_review: bool
    review: ReviewOut | None


class Need(BaseModel):
    name: str
    value: float | None
    unit: str
    why: str


class Row(BaseModel):
    check: str
    kind: Literal["min", "reach", "max", "same", "says"]
    need: float | None
    has: float | str | None
    unit: str
    reserve: float
    room: float | None
    result: Literal["pass", "fail", "unknown"]
    why: str


class Option(BaseModel):
    component_id: str
    verdict: Literal["fits", "missing_data", "rejected"]
    reason: str
    rows: list[Row]
    missing: list[str]
    status: Status
    room: float | None


class Shortlist(BaseModel):
    id: str
    job: str
    kind: str
    name: str
    needs_review: bool
    options: list[Option]
    order: str
    needs: list[Need]
    in_design: list[str]


class ReviewIn(Strict):
    record_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")  # what the person saw
    approved: bool
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


def reviews(db: Session) -> dict[str, ComponentReview]:
    """The newest word on each record."""
    return {r.component_id: r for r in db.scalars(rows_of(ComponentReview).order_by(ComponentReview.id))}


def _out(c: Component, check: Check | None, review: ComponentReview | None) -> ComponentOut:
    good, seen = proven(c, check), sha256(c)
    at = review and (review.at if review.at.tzinfo else review.at.replace(tzinfo=UTC))
    return ComponentOut(**c.model_dump(exclude={"ratings", "named", "part"}), kind_name=KINDS[c.kind][0], status=status(c, check), named=bool(check and check.named), checked_at=check and check.at, record_sha256=seen, in_design=bool(c.part), needs_review=KINDS[c.kind][1],
                        ratings=[RatingOut(**r.model_dump(), name=n, group=RATINGS[n][0], label=RATINGS[n][1], proven=n in good) for n, r in c.ratings.items()],
                        review=review and ReviewOut(approved=review.approved, reason=review.reason, at=at, by="You, on this computer", current=review.record_sha256 == seen))


def _found(id: str) -> Component:
    if not (c := library().get(id)):
        raise HTTPException(404, "There is no component with this name")
    return c


FoundComponent = Annotated[Component, Depends(_found)]


@router.get("")
def listing(db: DB, q: Annotated[str, Query(max_length=100)] = "", category: Category | None = None, kind: Annotated[str, Query(max_length=40)] = "", status: Status | None = None) -> list[ComponentOut]:
    newest, said, words = checks(), reviews(db), q.lower().split()
    found = [_out(c, newest.get(c.id), said.get(c.id)) for c in library().values() if (not category or c.category == category) and (not kind or c.kind == kind)
             and all(w in f"{c.manufacturer} {c.mpn} {c.name} {KINDS[c.kind][0]}".lower() for w in words)]
    return [c for c in found if not status or c.status == status]


@router.get("/shortlist")
def shortlist() -> list[Shortlist]:
    return [Shortlist(**s) for s in shortlist_microfactory()]


@router.get("/{id}")
def one(c: FoundComponent, db: DB) -> ComponentOut:
    return _out(c, checks().get(c.id), reviews(db).get(c.id))


@router.post("/{id}/verify")
def check_again(c: FoundComponent, db: DB) -> ComponentOut:
    """Reads the maker's pages now. When one cannot be read, the older check stays."""
    if not _busy.acquire(blocking=False):
        raise HTTPException(409, "Another part is being checked. Try again in a moment")
    try:
        try:
            made = verify(c)
        except AgentError as e:
            audit(db, "component.verify", SafetyClass.RESEARCH, "failed", f"{c.id}: {e}")
            db.commit()
            raise HTTPException(502, f"{e}. The older check stays") from e
        _keep(c.id, made)
    finally:
        _busy.release()
    audit(db, "component.verify", SafetyClass.RESEARCH, "ok", f"{c.id}: {len(made.found)} of {len(c.ratings)} numbers found")
    db.commit()
    return _out(c, checks().get(c.id), reviews(db).get(c.id))


@router.post("/{id}/review", status_code=201)
def review(c: FoundComponent, body: ReviewIn, db: DB) -> ComponentOut:
    """The word of the person at the screen. No agent calls this, and there is no function for one."""
    if body.record_sha256 != sha256(c):
        raise HTTPException(409, "This record changed since you opened it. Load the page again and look at it once more")
    if body.approved and status(c, checks().get(c.id)) != "verified":
        raise HTTPException(409, "Not every number of this record was found in the maker's page lately. Check it again first")
    db.add(ComponentReview(component_id=c.id, record_sha256=body.record_sha256, approved=body.approved, reason=body.reason))
    audit(db, "component.review", SafetyClass.READ_ONLY, "approved" if body.approved else "rejected", f"{c.id}: {body.reason}")
    db.commit()
    return _out(c, checks().get(c.id), reviews(db).get(c.id))


def main() -> None:  # python -m dagsmith.components: checks every record at its maker's page. With --write the checks go into the shipped file
    import sys

    data, bad = json.loads(LIBRARY.read_text("utf-8")), 0
    for c in library().values():
        try:
            made = verify(c)
        except AgentError as e:
            print("NOT READ", c.id, e)
            bad += 1
            continue
        data["checks"][c.id] = made.model_dump(mode="json")
        print("OK  " if made.named and not made.missing else "MISS", c.id, "" if made.named else "not named", *made.missing, flush=True)
        bad += bool(made.missing or not made.named)
    if "--write" in sys.argv:
        data["checks"] = {k: v for k, v in data["checks"].items() if k in library()}
        LIBRARY.write_text(to_text(data), "utf-8", newline="\n")
    sys.exit(bool(bad))


def to_text(data: dict) -> str:
    """JSON with one line for each rating and each check, so a change is easy to read."""
    line = lambda x: json.dumps(x, ensure_ascii=False)
    parts = []
    for c in data["components"]:
        head = "".join(f"\n   {line(k)}: {line(v)}," for k, v in c.items() if k != "ratings")
        parts.append(f"  {{{head}\n   \"ratings\": {{\n" + ",\n".join(f"    {line(k)}: {line(v)}" for k, v in c["ratings"].items()) + "}}")
    return '{"components": [\n' + ",\n".join(parts) + '],\n "checks": {\n' + ",\n".join(f"  {line(k)}: {line(v)}" for k, v in data["checks"].items()) + "}}\n"


if __name__ == "__main__":
    main()
