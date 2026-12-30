"""Research Scientist: picks proven building blocks and checks their numbers against the makers' own pages.

The model only chooses blocks. Every number comes from the catalogue below, and counts as checked only when its
line was found in the maker's document on this computer, today or in the saved copy.
"""
import hashlib
import html
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

import httpx
from pydantic import BaseModel, Field
from pypdf import PdfReader

from . import config, reference
from .base import HONESTY, AgentError, Context, Result, Short, Text
from .safety import SafetyClass, audit

MAX_BYTES = 20_000_000

DOCS = {
    "wroom": "https://www.espressif.com/sites/default/files/documentation/esp32-wroom-32e_esp32-wroom-32ue_datasheet_en.pdf",
    "esp32": "https://www.espressif.com/sites/default/files/documentation/esp32_datasheet_en.pdf",
    "devkit": "https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32/esp32-devkitc/user_guide.html",
    "soil": "https://wiki.dfrobot.com/Capacitive_Soil_Moisture_Sensor_SKU_SEN0193",
    "oled": "https://www.adafruit.com/product/326",
    "pump": "https://www.adafruit.com/product/3910",
    "mosfet": "https://www.aosmd.com/res/data_sheets/AO3400A.pdf",
    "diode": "https://www.st.com/resource/en/datasheet/1n5819.pdf",
}

# part -> name, block, note, and facts: id -> (meaning, value used in calculations, document, page to look at first, line to find)
CATALOGUE = {
    "controller": ("ESP32-DevKitC V4 with ESP32-WROOM-32E", "controller", "", {
        "supply_ma": ("Its supply must deliver at least 500 mA", 500, "wroom", 28, r"external power supply 0\.5 — — A"),
        "gpio_max_v": ("A pin takes at most the 3.3 V supply plus 0.3 V", 3.6, "wroom", 28, r"VDD1 \+ 0\.3 V"),
        "gpio_ma": ("A pin sources about 40 mA at its strongest setting", 40, "wroom", 29, r"IOH High-level source current .{0,160}?— 40 — mA"),
        "input_only": ("GPIO 34 to 39 can only be inputs", None, "esp32", 61, r"GPIO pins 34-39 are input-only"),
        "adc1": ("GPIO 34 is an analog input of ADC1", None, "devkit", 1, r"GPIO34, ADC1_CH6"),
        "one_supply": ("Power the board from one source only, never USB and the 5V pin together", None, "devkit", 1, r"one and only one of the options above"),
    }),
    "soil_sensor": ("DFRobot SEN0193 capacitive soil moisture sensor", "soil_moisture", "Keep the electronics above the marked line dry", {
        "min_v": ("Works from 3.3 V", 3.3, "soil", 1, r"Operating Voltage 3\.3 ~ 5\.5 VDC"),
        "max_v": ("Works up to 5.5 V", 5.5, "soil", 1, r"Operating Voltage 3\.3 ~ 5\.5 VDC"),
        "out_max_v": ("Its signal stays below 3.0 V", 3.0, "soil", 1, r"Output Voltage 0 ~ 3\.0 ?VDC"),
        "ma": ("Uses 5 mA", 5, "soil", 1, r"Operating Current 5 ?mA"),
    }),
    "oled": ("Adafruit 326 OLED display, 0.96 inch, 128x64", "oled_display", "Buy the version with STEMMA QT connectors. Older ones need jumpers set to I2C and a reset wire, which this design does not have", {
        "min_v": ("Works with 3 V logic", 3.0, "oled", 1, r"3V or 5V microcontroller"),
        "max_v": ("Works with 5 V logic", 5.0, "oled", 1, r"3V or 5V microcontroller"),
        "ma": ("Uses about 20 mA", 20, "oled", 1, r"~20mA"),
        "address": ("I2C address 0x3C or 0x3D", None, "oled", 1, r"0x3C-0x3D"),
    }),
    "pump": ("Adafruit 3910 peristaltic pump", "water_pump", "", {
        "min_v": ("Works from 5 V", 5.0, "pump", 1, r"Motor voltage: 5 to 6 VDC"),
        "max_v": ("Works up to 6 V", 6.0, "pump", 1, r"Motor voltage: 5 to 6 VDC"),
        "ma": ("Uses 500 mA", 500, "pump", 1, r"Motor current: 500mA"),
    }),
    "mosfet": ("AO3400A N-channel MOSFET", "water_pump", "Very small SOT-23 part: buy it on a breakout board, or with a SOT-23 adapter", {
        "drive_v": ("Fully specified at a 2.5 V gate, so 3.3 V turns it on", 2.5, "mosfet", 1, r"at VGS = 2\.5V\) < 48m"),
        "rds_ohm": ("At most 0.048 ohm at a 2.5 V gate", 0.048, "mosfet", 1, r"at VGS = 2\.5V\) < 48m"),
        "max_v": ("Switches up to 30 V", 30, "mosfet", 2, r"BVDSS 30 V"),
        "max_ma": ("Carries up to 5.7 A at 25 °C", 5700, "mosfet", 1, r"VGS=10V\) 5\.7A"),
    }),
    "diode": ("1N5819 Schottky diode", "water_pump", "The stripe marks the cathode", {
        "ma": ("Carries 1 A on average", 1000, "diode", 1, r"IF\(AV\) 1 ?A"),
        "max_v": ("Blocks 40 V", 40, "diode", 1, r"VRRM 40 V"),
        "drop_v": ("Takes at most 0.55 V at 1 A", 0.55, "diode", 2, r"IF = 1 A 0\.45 0\.50 0\.55 V"),
    }),
}
BLOCKS = {"soil_moisture": "Capacitive soil moisture sensor, calibrated by the user", "oled_display": "Small I2C screen for moisture and status, with pull-up resistors",
          "water_pump": "Small 5 V water pump, with its MOSFET switch, gate resistors, flyback diode, fuse, hand switch that cuts the pump, and a diode that keeps USB power away from it",
          "sorting_machine": "The complete 12 V electronics of a small desktop sorting machine: belt motor with driver and encoder, chute servo, five light beams, emergency stop, input protection and controller. It cannot be mixed with the other blocks"}
FAMILIES = {"sorting_machine": "microfactory"}  # block: the design in reference.DESIGNS
ALWAYS = "an ESP32 controller board, a 5 V 3 A power supply that feeds everything, common ground and a supply capacitor"


class Block(BaseModel):
    id: Literal[tuple(BLOCKS)]
    why: Short = Field(description="Which need of this project it covers")


class PartsChoice(BaseModel):
    blocks: list[Block] = Field(max_length=len(BLOCKS), description="Only blocks this project needs. Empty if none fits")
    not_covered: list[Text] = Field(max_length=20, description="Hardware needs of this project that no block covers, such as a battery or Wi-Fi alarm")


def fetch(url: str) -> tuple[Path, bool]:
    """The document, from the saved copy when there is one. The second value says whether it was downloaded now."""
    folder = config.DATA / "datasheets"
    file = folder / (hashlib.sha256(url.encode()).hexdigest()[:24] + (".pdf" if url.lower().endswith(".pdf") else ".html"))
    if file.exists():
        return file, False
    body = bytearray()
    with httpx.stream("GET", url, follow_redirects=True, timeout=40, headers={"User-Agent": "Mozilla/5.0"}) as r:
        r.raise_for_status()
        if r.url.scheme != "https":
            raise ValueError("the site sent Dagsmith on to an address without https")
        for chunk in r.iter_bytes():
            body += chunk
            if len(body) > MAX_BYTES:
                raise ValueError("the document is too large")
    if url.lower().endswith(".pdf") and not body.startswith(b"%PDF"):
        raise ValueError("the maker's site did not send a PDF")
    folder.mkdir(parents=True, exist_ok=True)
    part = file.with_suffix(".part")
    part.write_bytes(body)
    part.replace(file)
    return file, True


class Document:
    def __init__(self, file: Path):
        self.sha256 = hashlib.sha256(file.read_bytes()).hexdigest()
        self.saved_at = datetime.fromtimestamp(file.stat().st_mtime, timezone.utc).isoformat(timespec="seconds")
        self.cache: dict[int, str] = {}
        if file.suffix == ".pdf":
            self.pages = PdfReader(file).pages
        else:
            text = re.sub(r"(?s)<(script|style).*?</\1>|<[^>]+>", " ", file.read_text("utf-8", "ignore"))
            self.pages, self.cache = [None], {0: re.sub(r"\s+", " ", html.unescape(text))}

    def find(self, pattern: str, page: int) -> tuple[int, str] | None:
        """Page number and the found line. Looks near the expected page first, because reading a page is slow."""
        for i in sorted(range(len(self.pages)), key=lambda i: abs(i - page + 1)):
            if i not in self.cache:
                self.cache[i] = re.sub(r"\s+", " ", self.pages[i].extract_text() or "")
            if m := re.search(pattern, self.cache[i]):
                return i + 1, m[0][:160]
        return None


def check_parts(ids: list[str], load=fetch, catalogue=CATALOGUE, docs=DOCS) -> tuple[list[dict], list[dict]]:
    """Every fact of the chosen parts, each marked as found or not found in the maker's document."""
    documents, sources, parts = {}, [], []
    for name in dict.fromkeys(f[2] for i in ids for f in catalogue[i][3].values()):
        source = {"id": name, "url": docs[name], "sha256": "", "saved_at": "", "error": ""}
        try:
            documents[name] = d = Document(load(docs[name])[0])
            source |= {"sha256": d.sha256, "saved_at": d.saved_at}
        except Exception as e:  # a missing or broken document makes facts unconfirmed, it does not stop the work
            source["error"] = f"{type(e).__name__}: {e}"[:300]
        sources.append(source)
    for i in ids:
        name, block, note, facts = catalogue[i]
        checked = {}
        for key, (meaning, value, doc, page, pattern) in facts.items():
            hit = None
            if pattern and doc in documents:
                try:
                    hit = documents[doc].find(pattern, page)
                except Exception as e:
                    next(s for s in sources if s["id"] == doc)["error"] = f"Cannot read it: {type(e).__name__}"
            checked[key] = {"meaning": meaning, "value": value, "confirmed": hit is not None, "source": docs[doc],
                            "page": hit[0] if hit and docs[doc].lower().endswith(".pdf") else None, "quote": hit[1] if hit else ""}
        parts.append({"id": i, "name": name, "block": block, "note": note, "facts": checked})
    return parts, sources


def research(ctx: Context) -> Result:
    menu = "\n".join(f"- {k}: {v}" for k, v in BLOCKS.items())
    choice = ctx.ask(PartsChoice, f"{HONESTY} Choose the hardware blocks this project needs from the list, and list every hardware need the "
                     f"blocks do not cover. Always included: {ALWAYS}. Everything named in a block is covered by it. Do not name parts yourself.\n\nBlocks:\n{menu}", ctx.brief())
    chosen = {b.id: b.why for b in choice.blocks}
    if not chosen:
        raise AgentError("Dagsmith has no checked parts for this project yet. It knows soil moisture, a small screen, a small water pump, and a desktop sorting machine", "missing_data")
    if family := FAMILIES.get(next((b for b in chosen if b in FAMILIES), "")):  # a complete design: nothing else is added to it
        dropped = [f"{BLOCKS[b]}. It cannot be added to this design" for b in chosen if b not in FAMILIES]
        chosen = {b: why for b, why in chosen.items() if b in FAMILIES}
        catalogue, docs = reference.load(family).catalogue()
        parts, sources = check_parts(list(catalogue), catalogue=catalogue, docs=docs)
    else:
        dropped = []
        parts, sources = check_parts([i for i, p in CATALOGUE.items() if p[1] == "controller" or p[1] in chosen])
    for s in sources:
        audit(ctx.db, "datasheet.read", SafetyClass.RESEARCH, "failed" if s["error"] else "ok", f"{s['url']} {s['error']}", ctx.project_id)
    facts = [f for p in parts for f in p["facts"].values()]
    lines = [f"# Parts and sources\n\n{sum(f['confirmed'] for f in facts)} of {len(facts)} facts were found in the makers' documents.\n"]
    for p in parts:
        lines.append(f"\n## {p['name']}\n" + (f"\n{p['note']}\n" if p["note"] else ""))
        for f in p["facts"].values():
            proof = f'"{f["quote"]}"' + (f", page {f['page']}" if f["page"] else "") if f["confirmed"] else "**NOT CONFIRMED, check it yourself**"
            lines.append(f"- {f['meaning']}. {proof}. <{f['source']}>")
    content = {"blocks": [{"id": k, "why": v} for k, v in chosen.items()], "parts": parts, "sources": sources, "not_covered": [*choice.not_covered, *dropped]} | ({"family": family} if family else {})
    return Result(content, "sources_checked" if all(f["confirmed"] for f in facts) else "partly_confirmed", {"research/parts.md": "\n".join(lines) + "\n"})


if __name__ == "__main__":  # python -m dagsmith.research: shows which facts can be confirmed right now
    found, used = check_parts(list(CATALOGUE))
    print(json.dumps([s for s in used if s["error"]], indent=1))
    for part in found:
        for key, fact in part["facts"].items():
            print("OK  " if fact["confirmed"] else "MISS", part["id"], key, fact["page"] or "", fact["quote"][:90])
