from dagsmith.engineering_validation import validate_reference
from dagsmith.studio import DesignIn, PROFILES, evaluate


def test_reference_findings_and_unverified_limits():
    result = evaluate(DesignIn(board="esp32dev", led_pin="18", button_pin="19", resistor_ohms=330))
    findings = {f["id"]: f for f in result["findings"]}
    assert result["passed"]
    assert len(findings) == len(result["findings"])
    assert findings["E-WIRE-01"]["status"] == "passed"
    assert findings["E-LED-02"]["status"] == "warning"
    assert findings["F-BUILD-01"]["status"] == "not_checked"
    assert findings["P-TEST-01"]["status"] == "requires_physical_verification"
    assert all(f["evidence"] and f["reference"] and f["correction"] for f in findings.values())


def test_reference_detects_bypassed_resistor_and_missing_ground():
    spec = {"board": "esp32dev", "led_pin": "18", "button_pin": "19", "resistor_ohms": 330}
    wiring = evaluate(DesignIn(**spec))["wiring"]
    wiring.append(["Resistor", "1", "Resistor", "2", "Bypass"])
    wiring = [row for row in wiring if row[:2] != ["Button", "2"]]
    findings = {f["id"]: f for f in validate_reference(spec, PROFILES["esp32dev"], wiring)}
    assert findings["E-WIRE-01"]["status"] == "failed"
    assert findings["E-WIRE-03"]["status"] == "failed"


def test_reference_detects_reversed_led():
    spec = {"board": "esp32dev", "led_pin": "18", "button_pin": "19", "resistor_ohms": 330}
    wiring = evaluate(DesignIn(**spec))["wiring"]
    wiring = [[a, ("Cathode" if b == "Anode" else "Anode") if a == "LED" else b,
               c, ("Cathode" if d == "Anode" else "Anode") if c == "LED" else d, purpose]
              for a, b, c, d, purpose in wiring]
    findings = {f["id"]: f for f in validate_reference(spec, PROFILES["esp32dev"], wiring)}
    assert findings["E-WIRE-02"]["status"] == "failed"


def test_reference_detects_joined_signal_nets():
    spec = {"board": "esp32dev", "led_pin": "18", "button_pin": "19", "resistor_ohms": 330}
    wiring = evaluate(DesignIn(**spec))["wiring"] + [["Board", "18", "Board", "19", "Joined"]]
    findings = {f["id"]: f for f in validate_reference(spec, PROFILES["esp32dev"], wiring)}
    assert findings["E-WIRE-04"]["status"] == "failed"
