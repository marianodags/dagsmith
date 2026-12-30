"""Electronics Engineer: builds the wiring from the checked parts and tests it against design rules.

No model writes wiring. The rules read the finished wiring, so a mistake in the builder is caught too.
"""
import csv
import io
import re

from . import reference
from .base import AgentError, Context, Result

VOLTS = {"+5V": 5.0, "PUMP_FUSED": 5.0, "PUMP_5V": 5.0, "BOARD_5V": 5.0, "+3V3": 3.3}
USB_LOW_V = 4.4  # USB 2.0 lets a port sink to this, so a board made for USB has to live with it
# ESP32 pin facts, from the ESP32 datasheet pin tables.
INPUT_ONLY, STRAPPING, FLASH, SERIAL, ADC1 = {34, 35, 36, 39}, {0, 2, 5, 12, 15}, set(range(6, 12)), {1, 3}, set(range(32, 40))
PIN_LIMIT_MA = 20  # our own limit, half of what the pin can source
STARTUP_FACTOR = 3  # assumption: a motor draws about three times its running current while it starts
SUPPLY_MA = 3000
FUSE_MA = 1000
# Usual limits of slow-blow fuses (IEC 60127-2): hold 1.5 times their rating for an hour, open at 2.1 times within two minutes.
FUSE_HOLDS, FUSE_OPENS = 1.5, 2.1


def build(research: dict) -> dict:
    parts = {p["id"]: p for p in research["parts"]}
    # With a pump, the board gets its 5 V through a diode, so power from its USB plug cannot flow back to the pump.
    pins = {"5V": "BOARD_5V" if "pump" in parts else "+5V", "3V3": "+3V3", "GND": "GND"}
    c = [{"ref": "PS1", "kind": "supply", "part": "", "name": "5 V DC power supply, 3 A or more", "pins": {"+": "+5V", "-": "GND"}},
         {"ref": "U1", "kind": "controller", "part": "controller", "name": parts["controller"]["name"], "pins": pins}]

    def resistor(ref, value, a, b):
        c.append({"ref": ref, "kind": "resistor", "part": "", "name": f"Resistor {value} ohm, 1/4 W", "ohm": value, "pins": {"1": a, "2": b}})

    if "soil_sensor" in parts:
        pins["GPIO34"] = "SOIL"
        c.append({"ref": "U2", "kind": "sensor", "part": "soil_sensor", "name": parts["soil_sensor"]["name"], "pins": {"VCC": "+3V3", "GND": "GND", "AOUT": "SOIL"}})
        resistor("R5", 1_000_000, "SOIL", "GND")  # a loose sensor wire then reads zero, which the firmware treats as a fault
    if "oled" in parts:
        pins |= {"GPIO21": "SDA", "GPIO22": "SCL"}
        c.append({"ref": "DS1", "kind": "display", "part": "oled", "name": parts["oled"]["name"], "pins": {"VIN": "+3V3", "GND": "GND", "DATA": "SDA", "CLK": "SCL"}})
        resistor("R3", 4700, "SDA", "+3V3")
        resistor("R4", 4700, "SCL", "+3V3")
    if "pump" in parts:
        pins["GPIO26"] = "PUMP_CTRL"
        c += [{"ref": "M1", "kind": "motor", "part": "pump", "name": parts["pump"]["name"], "pins": {"+": "PUMP_5V", "-": "PUMP_LOW"}},
              {"ref": "F1", "kind": "fuse", "part": "", "name": "Fuse 1 A slow-blow, with holder", "ma": FUSE_MA, "pins": {"1": "+5V", "2": "PUMP_FUSED"}},
              {"ref": "S1", "kind": "switch", "part": "", "name": "Hand switch for the pump, 3 A or more", "pins": {"1": "PUMP_FUSED", "2": "PUMP_5V"}},
              {"ref": "Q1", "kind": "mosfet", "part": "mosfet", "name": parts["mosfet"]["name"], "pins": {"G": "GATE", "D": "PUMP_LOW", "S": "GND"}},
              {"ref": "D1", "kind": "diode", "part": "diode", "name": parts["diode"]["name"], "pins": {"K": "PUMP_5V", "A": "PUMP_LOW"}},
              {"ref": "D2", "kind": "power_diode", "part": "diode", "name": parts["diode"]["name"], "pins": {"K": "BOARD_5V", "A": "+5V"}},
              {"ref": "C1", "kind": "capacitor", "part": "", "name": "Electrolytic capacitor 470 uF, 16 V", "pins": {"+": "+5V", "-": "GND"}}]
        resistor("R1", 180, "PUMP_CTRL", "GATE")
        resistor("R2", 10000, "PUMP_CTRL", "GND")
    if not any("+3V3" in x["pins"].values() for x in c if x["kind"] != "controller"):
        del pins["3V3"]
    return {"components": c}


def reached(components: list[dict], start: str) -> set[str]:
    """Every wire that power on this one can flow to. A switch counts as on, and a diode lets it through one way."""
    found, grew = {start}, True
    while grew:
        grew = False
        for c in components:
            p = c["pins"]
            ways = [(p["1"], p["2"]), (p["2"], p["1"])] if c["kind"] in ("fuse", "switch", "resistor") else [(p["A"], p["K"])] if c["kind"] in ("diode", "power_diode") else []
            for a, b in ways:
                if a in found and b not in found and b != "GND":
                    found.add(b)
                    grew = True
    return found


def current_ma(components: list[dict], value) -> float:
    """Worst case: controller at its peak while the pump starts."""
    total = value("controller", "supply_ma")
    for c in components:
        if c["kind"] in ("sensor", "display"):
            total += value(c["part"], "ma")
        elif c["kind"] == "motor":
            total += STARTUP_FACTOR * value(c["part"], "ma")
    return total


def check(circuit: dict, research: dict) -> list[dict]:
    """Design rules on the finished wiring. Each gives pass, warn or fail with its numbers."""
    parts = circuit["components"]
    facts = {p["id"]: p["facts"] for p in research["parts"]}
    value = lambda part, key: facts[part][key]["value"]
    kind = lambda k: [c for c in parts if c["kind"] == k]
    nets: dict[str, list[tuple[dict, str]]] = {}
    for c in parts:
        for pin, net in c["pins"].items():
            nets.setdefault(net, []).append((c, pin))
    out = []

    def rule(name, ok, detail, bad="fail"):
        out.append({"name": name, "result": "pass" if ok else bad, "detail": detail})

    alone = sorted(n for n, x in nets.items() if len(x) < 2)
    rule("Every wire ends at two parts", not alone, f"Loose: {', '.join(alone)}" if alone else f"{len(nets)} connections")
    ungrounded = [c["ref"] for c in parts if c["pins"].get("GND", c["pins"].get("-" if c["kind"] == "supply" else "GND", "GND")) != "GND"]
    rule("All parts share one ground", not ungrounded and bool(kind("supply")), f"Not grounded: {', '.join(ungrounded)}" if ungrounded else "Everything returns to GND")

    fixed = {"supply": {"+": "+5V", "-": "GND"}, "controller": {"5V": "BOARD_5V" if kind("motor") else "+5V", "GND": "GND"}, "capacitor": {"+": "+5V", "-": "GND"}, "display": {"DATA": "SDA", "CLK": "SCL"}}
    wrong = [f"{c['ref']} {pin}" for c in parts for pin, net in fixed.get(c["kind"], {}).items() if c["pins"].get(pin) != net]
    wrong += [f"{c['ref']} 3V3" for c in kind("controller") if c["pins"].get("3V3", "+3V3") != "+3V3"]
    rule("Power and display wires are the right way round", not wrong, f"Wrong: {', '.join(wrong)}" if wrong else "Supply, controller, capacitor and display")

    for c in parts:
        if c["part"] and c["kind"] in ("sensor", "display", "motor"):
            net = c["pins"].get("VCC") or c["pins"].get("VIN") or c["pins"].get("+")
            low, high, volts = value(c["part"], "min_v"), value(c["part"], "max_v"), VOLTS.get(net)
            rule(f"{c['ref']} gets the right voltage", volts is not None and low <= volts <= high, f"{volts} V given, {low} to {high} V allowed")

    u1 = kind("controller")[0]
    gpio = {int(p[4:]): n for p, n in u1["pins"].items() if p.startswith("GPIO")}
    limit = value("controller", "gpio_max_v")
    rule("Controller pins do not fight each other", len(set(gpio.values())) == len(gpio) and not set(gpio.values()) & {"GND", *VOLTS}, f"Uses GPIO {', '.join(map(str, sorted(gpio)))}")
    risky = sorted(set(gpio) & (STRAPPING | FLASH | SERIAL))
    rule("No boot, flash or USB serial pins used", not risky, f"Risky: {risky}" if risky else "None used")
    for n, net in gpio.items():
        seen = [3.3]
        for c, pin in nets[net]:
            if c["kind"] == "sensor" and pin == "AOUT":
                seen.append(value(c["part"], "out_max_v"))
                rule(f"GPIO {n} can read the sensor", n in ADC1, "It is an ADC1 pin" if n in ADC1 else "It is not an ADC1 pin")
            if c["kind"] == "resistor":
                seen += [VOLTS.get(other, 0) for other in c["pins"].values()]
        reads = any(c["kind"] == "sensor" for c, _ in nets[net])
        if reads:
            pull = next((c for c in kind("resistor") if set(c["pins"].values()) == {net, "GND"}), None)
            rule("A loose sensor wire is noticed", pull is not None and 470_000 <= pull["ohm"] <= 2_200_000, f"{pull['ref']} pulls it to zero, {pull['ohm']} ohm" if pull else "No resistor from the sensor signal to GND")
        drives = [] if reads else [c for c, _ in nets[net] if c["kind"] in ("resistor", "mosfet", "display")]
        if drives:
            rule(f"GPIO {n} can be an output", n not in INPUT_ONLY, "It can" if n not in INPUT_ONLY else "It is input-only")
        rule(f"GPIO {n} never sees too much voltage", max(seen) <= limit and net not in ("+5V", "BOARD_5V"), f"At most {max(seen)} V, limit {limit} V")
        loads = [c["ref"] for c, _ in nets[net] if c["kind"] in ("motor", "diode", "supply")]
        rule(f"GPIO {n} drives no load directly", not loads, f"Connected to {', '.join(loads)}" if loads else "Only small signals")

    if kind("motor"):
        usb = reached(parts, u1["pins"].get("5V", ""))
        fed = [m["ref"] for m in kind("motor") if m["pins"]["+"] in usb]
        rule("USB power cannot reach the pump", not fed and "+5V" not in usb, f"The board's USB plug would feed {', '.join(fed) or 'the supply wire'}" if fed or "+5V" in usb else "Even with the hand switch on, it ends at the board")
        d = next((d for d in kind("power_diode") if d["pins"] == {"K": u1["pins"].get("5V"), "A": "+5V"}), None)
        own = value("controller", "supply_ma") + sum(value(c["part"], "ma") for c in parts if c["kind"] in ("sensor", "display"))
        volts = 5 - value(d["part"], "drop_v") if d else 0
        rule("The board gets enough power through its diode", d is not None and value(d["part"], "ma") >= own and volts >= USB_LOW_V,
             f"{d['ref']} is rated {value(d['part'], 'ma')} mA for {own} mA, and leaves {volts:.2f} V at 1 A. A USB port may give as little as {USB_LOW_V} V. A supply below 5 V leaves less, so measure it" if d else "No diode from the 5 V supply to the board, right way round")
    for m in kind("motor"):
        plus, minus = m["pins"]["+"], m["pins"]["-"]
        running, volts = value(m["part"], "ma"), VOLTS.get(plus, 0)
        start = STARTUP_FACTOR * running
        q = next((q for q in kind("mosfet") if q["pins"]["D"] == minus and q["pins"]["S"] == "GND"), None)
        rule(f"{m['ref']} is switched by a transistor", q is not None, f"{q['ref']} between pump and ground" if q else "No transistor between pump and ground")
        if q:
            gate = q["pins"]["G"]
            r = next((r for r in kind("resistor") if gate in r["pins"].values() and set(r["pins"].values()) & set(gpio.values())), None)
            rule(f"{q['ref']} turns on fully", 3.3 >= value(q["part"], "drive_v"), f"3.3 V at the gate, specified from {value(q['part'], 'drive_v')} V")
            rule(f"{q['ref']} is strong enough", value(q["part"], "max_ma") >= 2 * start and value(q["part"], "max_v") >= 2 * volts,
                 f"{start} mA while starting (assumed {STARTUP_FACTOR} times running), rated {value(q['part'], 'max_ma')} mA. Heat while running about {running**2 * value(q['part'], 'rds_ohm') / 1000:.0f} mW")
            ma = 3300 / r["ohm"] if r else float("inf")
            rule(f"{q['ref']} gate current is limited", ma <= PIN_LIMIT_MA, f"{ma:.0f} mA at most, our limit is {PIN_LIMIT_MA} mA" if r else "No resistor between pin and gate")
            quiet = {gate, *(r["pins"].values() if r else ())}
            pull = next((p for p in kind("resistor") if "GND" in p["pins"].values() and quiet & set(p["pins"].values())), None)
            firm = pull is not None and r is not None and 10 * r["ohm"] <= pull["ohm"] <= 100_000  # weak enough to switch on, strong enough to hold
            rule(f"{m['ref']} stays off while the controller starts", firm, f"{pull['ref']} holds the gate low, {pull['ohm']} ohm" if pull else "Nothing holds the gate low")
        s = next((s for s in kind("switch") if plus in s["pins"].values()), None)
        f = next((f for f in kind("fuse") if s and set(f["pins"].values()) & set(s["pins"].values()) and "+5V" in f["pins"].values()), None)
        rule(f"A person can cut the power of {m['ref']}", s is not None and f is not None and plus != "+5V", f"{s['ref']} cuts it, whatever the firmware does" if s else "No hand switch")
        rule(f"{m['ref']} has a fuse", f is not None and running < f["ma"] and start <= FUSE_HOLDS * f["ma"] and FUSE_OPENS * f["ma"] < SUPPLY_MA,
             f"{f['ma']} mA slow-blow: holds the {start} mA assumed at start, and a short from this {SUPPLY_MA} mA supply opens it. Usual fuse limits, so check the datasheet of your fuse" if f else "No fuse")
        d = next((d for d in kind("diode") if d["pins"]["K"] == plus and d["pins"]["A"] == minus), None)
        rule(f"{m['ref']} has a flyback diode, right way round", d is not None and value(d["part"], "ma") >= running and value(d["part"], "max_v") >= 2 * volts,
             f"{d['ref']}: cathode to {plus}, rated {value(d['part'], 'ma')} mA and {value(d['part'], 'max_v')} V" if d else "Missing or reversed")
    for d in kind("display"):
        missing = [n for n in (d["pins"]["DATA"], d["pins"]["CLK"]) if not any(set(r["pins"].values()) == {n, "+3V3"} and 1000 <= r["ohm"] <= 10_000 for r in kind("resistor"))]
        rule("Display wires have pull-up resistors to 3.3 V", not missing, f"Missing on {', '.join(missing)}" if missing else "Both have one")

    need = current_ma(parts, value)
    rule("The power supply is strong enough", need * 1.25 <= SUPPLY_MA, f"{need:.0f} mA at worst with an assumed pump start, supply gives {SUPPLY_MA} mA")
    small = sum(value(c["part"], "ma") for c in parts if c["kind"] in ("sensor", "display"))
    rule("The board can feed the 3.3 V parts", False, f"They need {small} mA. The board maker's page gives no limit, so measure the 3.3 V pin", "warn")
    open_facts = [f"{p['name']}: {f['meaning']}" for p in research["parts"] for f in p["facts"].values() if not f["confirmed"]]
    rule("Every number was found in a datasheet", not open_facts, "Not confirmed: " + "; ".join(open_facts) if open_facts else "All confirmed", "warn")
    return out


def wiring(components: list[dict]) -> list[dict]:
    """One row per connection, with every part pin on it."""
    nets: dict[str, list[str]] = {}
    for c in components:
        for pin, net in c["pins"].items():
            nets.setdefault(net, []).append(f"{c['ref']} {pin}")
    return [{"net": n, "joins": p} for n, p in nets.items()]


def plan_mismatch(plan: dict) -> dict:
    """The circuit has 5 V and 3.3 V only. Say so when the plan asks for more, before you approve."""
    asks = [f"{r['id']} ({v} V)" for r in plan.get("requirements", []) for v in dict.fromkeys(re.findall(r"\b(\d+(?:\.\d+)?)\s?V\b", f"{r['text']} {r['acceptance']}")) if float(v) > 5.5]
    return {"name": "The plan and the circuit use the same voltages", "result": "warn" if asks else "pass",
            "detail": f"The plan names a higher voltage in {', '.join(asks)}, but this circuit and its pump run on 5 V" if asks else "Nothing above 5 V in the plan"}


def wrong_stop(plan: dict) -> dict:
    """A plan that calls the USB cable the emergency stop is dangerous: the pump runs from its own supply."""
    texts = {"the summary": plan.get("summary", ""), **{r["id"]: f"{r['text']}. {r['acceptance']}" for r in plan.get("requirements", [])},
             **{f"risk {i}": f"{r['risk']}. {r['mitigation']}" for i, r in enumerate(plan.get("risks", []), 1)}}
    says = [where for where, text in texts.items() if any(re.search(r"\busb\b", part, re.I) and re.search(r"\bstops?\b", part, re.I) and re.search(r"unplug|pull|remov|disconnect", part, re.I)
                                                          and not re.search(r"\b(?:not|never)\b", part, re.I) for part in re.split(r"[.;,:]\s", text))]
    return {"name": "The plan names the right emergency stop", "result": "warn" if says else "pass",
            "detail": f"Wrong in {', '.join(says)}: pulling USB does not stop the pump. Use its hand switch or unplug the 5 V supply" if says else "It does not call the USB cable a stop"}


def sensor_missing(plan: dict, parts: list[dict]) -> dict:
    """The other rules check the parts that are there. This one checks for the part everything else depends on."""
    asks = [r["id"] for r in plan.get("requirements", []) if re.search(r"moisture", f"{r['text']} {r['acceptance']}", re.I)]
    lost = asks and not any(c["kind"] == "sensor" for c in parts)
    return {"name": "What the plan measures has a sensor", "result": "fail" if lost else "pass",
            "detail": f"{', '.join(asks)} need soil moisture, but no sensor was chosen. Dagsmith knows one, the capacitive DFRobot SEN0193. "
                      "Name it in the project description, then plan again" if lost else "Nothing the plan measures is left out"}


def _refuse_broken(checks: list[dict]) -> None:
    if failed := [f"{c['name']}: {c['detail']}" for c in checks if c["result"] == "fail"]:
        raise AgentError("The circuit broke a design rule. " + "; ".join(failed), "test_failed")


def design(ctx: Context) -> Result:
    research = ctx.artifacts["ResearchReport"]
    if family := research.get("family"):  # a complete design with rules of its own
        own = reference.load(family)
        circuit = own.made()
        circuit |= {"checks": [*own.results(), wrong_stop(ctx.artifacts.get("EngineeringPlan", {}))], "wiring": wiring(circuit["components"]), "warnings": [*circuit["warnings"], *own.NOT_COVERED], "not_covered": research["not_covered"]}
        _refuse_broken(circuit["checks"])
        return _handed_over(circuit, research)
    circuit, plan = build(research), ctx.artifacts.get("EngineeringPlan", {})
    checks = [*check(circuit, research), plan_mismatch(plan), wrong_stop(plan), sensor_missing(plan, circuit["components"])]
    _refuse_broken(checks)
    parts = circuit["components"]
    value = lambda part, key: next(p for p in research["parts"] if p["id"] == part)["facts"][key]["value"]
    has_oled = any(c["kind"] == "display" for c in parts)
    circuit |= {
        "wiring": wiring(parts), "checks": checks, "supply": {"needs_ma": current_ma(parts, value), "gives_ma": SUPPLY_MA},
        "warnings": ["Never connect USB and the 5 V supply at the same time. Unplug the 5 V supply before you load firmware over USB.",
                     *(["D2 keeps USB power away from the pump. Check that once at the bench, and still keep the pump's hand switch off while you work on USB.",
                       "To stop the pump in an emergency, turn its hand switch off or unplug the 5 V supply. Pulling the USB cable or sending STOP is not an emergency stop.",
                       "Only the pump has a fuse. The 5 V wire to the ESP32 board has none, so check it for a short before the first power.",
                       "Keep fingers, hair and loose clothes away from the turning pump head, and fix the tube at both ends so it cannot slip off."] if any(c["kind"] == "motor" for c in parts) else []),
                     "Keep water away from the electronics, and put the board higher than the water.",
                     "This was checked by rules on paper. No simulator ran and nothing was built.",
                     *(["The first start needs the display jumpers set to I2C."] if has_oled else [])],
        "not_covered": research["not_covered"]}
    return _handed_over(circuit, research)


def _handed_over(circuit: dict, research: dict) -> Result:
    parts, checks = circuit["components"], circuit["checks"]
    bom = io.StringIO()
    writer = csv.writer(bom, lineterminator="\n")
    writer.writerow(["Ref", "Part", "Source"])
    docs = {p["id"]: next(iter(p["facts"].values()))["source"] for p in research["parts"]}
    writer.writerows([c["ref"], c["name"], docs.get(c["part"], "any maker")] for c in parts)
    text = ["# Wiring", "", "Checked by rules on paper. Not simulated, not built.", "", "| Connection | Join these pins |", "| --- | --- |",
            *(f"| {w['net']} | {', '.join(w['joins'])} |" for w in circuit["wiring"]), "", "## Parts", "", *(f"- {c['ref']}: {c['name']}" for c in parts),
            "", "## Warnings", "", *(f"- {w}" for w in circuit["warnings"]), "", "## Checks", "", *(f"- {c['result'].upper()} {c['name']}: {c['detail']}" for c in checks)]
    return Result(circuit, "static_checked", {"electronics/wiring.md": "\n".join(text) + "\n", "electronics/bom.csv": bom.getvalue()})
