"""Deterministic checks for the studio's button and LED reference."""


def validate_reference(spec: dict, profile: dict, wiring: list[list[str]]) -> list[dict]:
    findings = []
    source = profile["source"]

    def rule(id, name, status, component, evidence, reference, correction, severity="high"):
        findings.append({
            "id": id, "name": name, "status": status, "severity": severity,
            "component": component, "evidence": evidence, "reference": reference,
            "correction": correction,
            "verification": "computed" if status in ("passed", "failed") else "unverified",
        })

    def status(ok):
        return "passed" if ok else "failed"

    pins = profile["pins"]
    led = pins.get(spec["led_pin"], {})
    button = pins.get(spec["button_pin"], {})
    rule("E-PIN-01", "LED output pin", status(led.get("output", False)), "Board LED pin",
         f"Pin {spec['led_pin']}: output={led.get('output', False)}", source,
         "Choose a curated output pin.")
    rule("E-PIN-02", "Button internal pull-up", status(button.get("pullup", False)), "Board button pin",
         f"Pin {spec['button_pin']}: pull-up={button.get('pullup', False)}", source,
         "Choose a pin with an internal pull-up.")
    rule("E-PIN-03", "Distinct pins", status(spec["led_pin"] != spec["button_pin"]), "Board",
         f"LED {spec['led_pin']}, button {spec['button_pin']}", "Studio reference topology",
         "Assign separate pins.")
    current = (profile["volts"] - 1.8) / spec["resistor_ohms"] * 1000
    rule("E-LED-01", "Estimated LED current", status(current <= 10), "LED and resistor",
         f"{current:.3f} mA estimated at {profile['volts']} V, 1.8 V assumed drop, "
         f"{spec['resistor_ohms']} ohm; design target 10 mA", "Studio estimate: I = (V - Vf) / R",
         "Check the actual LED rating and choose a suitable resistor.")

    # Each row joins two terminals. Components themselves do not join their terminals.
    groups = {}

    def root(pin):
        groups.setdefault(pin, pin)
        while groups[pin] != pin:
            pin = groups[pin]
        return pin

    for a, b, c, d, *_ in wiring:
        groups[root((a, b))] = root((c, d))

    def connected(a, b):
        return root(a) == root(b)

    series = connected(("Board", spec["led_pin"]), ("Resistor", "1")) and connected(
        ("Resistor", "2"), ("LED", "Anode"))
    bypass = connected(("Resistor", "1"), ("Resistor", "2"))
    rule("E-WIRE-01", "Series resistor connection", status(series and not bypass), "LED circuit",
         f"Series connections present={series}; resistor bypassed={bypass}", "Studio reference topology",
         "Place the resistor in series with the LED and remove any bypass.")
    polarity = connected(("LED", "Cathode"), ("Board", "GND"))
    rule("E-WIRE-02", "LED polarity", status(polarity and not connected(("LED", "Anode"), ("Board", "GND"))),
         "LED", f"Cathode connected to ground={polarity}", "Studio reference topology",
         "Connect the cathode to ground and the anode to the resistor.")
    ground = connected(("Button", "2"), ("Board", "GND")) and polarity
    button_signal = connected(("Board", spec["button_pin"]), ("Button", "1"))
    short = connected(("Board", spec["led_pin"]), ("Board", "GND")) or connected(
        ("Board", spec["button_pin"]), ("Board", "GND"))
    rule("E-WIRE-03", "Button and shared ground", status(ground and button_signal and not short), "Button and board",
         f"Ground return={ground}; button signal={button_signal}; signal short to ground={short}",
         "Studio reference topology", "Check button terminals and ground returns.")
    joined = connected(("Board", spec["led_pin"]), ("Board", spec["button_pin"]))
    rule("E-WIRE-04", "Separate signal nets", status(not joined), "Board",
         f"LED and button signal nets joined={joined}", "Studio reference topology",
         "Keep the LED output and button input on separate nets.")

    rule("E-LED-02", "Actual LED and resistor ratings", "warning", "LED and resistor",
         "The current estimate assumes a 1.8 V LED drop and nominal board voltage.",
         "Studio estimate assumptions", "Confirm the selected parts' ratings and resistor power rating.", "medium")

    for id, name, component, reason, correction, outcome in [
        ("E-POWER-01", "Power budget", "Board and supply", "Supply capacity and total load are not provided.",
         "Check the actual supply and board ratings.", "not_checked"),
        ("E-LEVEL-01", "Logic thresholds", "Board and components", "Actual component thresholds are not provided.",
         "Compare the selected parts' input and output specifications.", "not_checked"),
        ("F-BUILD-01", "Firmware compilation", "src/main.cpp", "No compiler was run by this check.",
         "Compile the exported project in the approved build workflow.", "not_checked"),
        ("P-TEST-01", "Physical verification", "Assembled circuit", "No physical measurements are recorded.",
         "Arrange a separately approved physical test.", "requires_physical_verification"),
    ]:
        rule(id, name, outcome, component, reason, "Studio validation scope", correction, "informational")
    return findings
