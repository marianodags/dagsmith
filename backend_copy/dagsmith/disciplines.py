"""The eight calculating disciplines. One pattern: the model picks textbook calculations and fills in numbers, code does the rest.

A number counts as stated only when code finds it in the project text. Everything else is an assumption, and the
calculation runs again with the assumptions moved, to show whether the answer depends on them.
"""
import math
import re
from collections.abc import Callable
from dataclasses import dataclass
from itertools import product
from typing import Literal

from pydantic import BaseModel, Field, create_model, model_validator

from . import calculators as calc
from . import calculix, reference
from .base import HONESTY, AgentError, Context, Result, Short, Text

SHIFT_PERCENT = 20
SMALL_MARGIN_PERCENT = 20  # our own limit: less room than this is a warning


@dataclass(frozen=True)
class Calc:
    name: str
    formula: str
    run: Callable[..., dict]
    inputs: dict[str, tuple]  # name: (label, unit, lowest, highest)
    outputs: dict[str, tuple[str, str]]  # name: (label, unit)
    checks: tuple[tuple[str, str, str], ...]  # value, <= or >=, limit. Both are names of inputs or outputs


SUPPLY = ("Supply voltage", "V", 0.5, 1000)
MODULUS = ("Stiffness of the material (Young's modulus)", "GPa", 0.001, 1000)
STRESS = ("Allowed stress of the material", "MPa", 0.01, 2000)
SHEAR = ("Allowed shear stress of the material", "MPa", 0.01, 2000)
LINKS = {"link1_m": ("Length of the first link", "m", 0.01, 5), "link2_m": ("Length of the second link", "m", 0.01, 5)}
LENS = {"sensor_width_mm": ("Width of the image sensor", "mm", 0.5, 100), "focal_length_mm": ("Focal length of the lens", "mm", 0.5, 2000),
        "distance_m": ("Distance to the scene", "m", 0.01, 10_000)}
BEAM = {"span_m": ("Span between the supports", "m", 0.1, 30), "section_modulus_cm3": ("Section modulus of the beam", "cm³", 0.01, 50_000),
        "inertia_cm4": ("Second moment of area of the beam", "cm⁴", 0.01, 5_000_000), "modulus_gpa": MODULUS, "allowed_stress_mpa": STRESS,
        "span_ratio": ("Allowed sag: span divided by this number", "", 50, 2000)}
BEAM_OUT = {"support_kn": ("Load on each support", "kN"), "moment_knm": ("Largest bending moment", "kN·m"), "stress_mpa": ("Bending stress", "MPa"),
            "deflection_mm": ("Sag in the middle", "mm"), "allowed_deflection_mm": ("Allowed sag", "mm")}
BEAM_CHECKS = (("stress_mpa", "<=", "allowed_stress_mpa"), ("deflection_mm", "<=", "allowed_deflection_mm"))
ROAD = {"mass_kg": ("Total mass", "kg", 0.1, 50_000), "speed_kmh": ("Speed", "km/h", 0.1, 300), "slope_percent": ("Slope", "%", 0, 40),
        "rolling_coefficient": ("Rolling resistance coefficient", "", 0.001, 0.5), "drag_coefficient": ("Drag coefficient", "", 0.05, 2.5),
        "frontal_area_m2": ("Frontal area", "m²", 0.001, 15), "air_density_kg_per_m3": ("Air density", "kg/m³", 0.5, 1.5)}
EFFICIENCY = ("Efficiency", "%", 1, 100)
HEADROOM = ("Headroom factor", "", 1, 5)
BAR = {"load_n": ("Single load", "N", 0, 1_000_000), "load_n_per_m": ("Even load, with the bar's own weight", "N/m", 0.001, 1_000_000), "length_mm": ("Free length, or span between the supports", "mm", 1, 10_000),
       "width_mm": ("Width of the bar", "mm", 0.1, 1000), "height_mm": ("Thickness in the load direction", "mm", 0.1, 1000), "modulus_gpa": MODULUS, "allowed_stress_mpa": STRESS, "allowed_shear_mpa": SHEAR,
       "allowed_deflection_mm": ("Allowed bend", "mm", 0.001, 1000)}
BAR_OUT = {"stress_mpa": ("Largest bending stress", "MPa"), "shear_mpa": ("Largest shear stress", "MPa"), "deflection_mm": ("Largest bend", "mm")}
BAR_CHECKS = (("stress_mpa", "<=", "allowed_stress_mpa"), ("shear_mpa", "<=", "allowed_shear_mpa"), ("deflection_mm", "<=", "allowed_deflection_mm"))
HEAT = Calc("Chip temperature on a heat sink", "T_j = T_a + P·(R_jc + R_cs + R_sa)", calc.junction_temperature, {
    "heat_w": ("Heat in the part", "W", 0.0001, 10_000), "ambient_c": ("Air around the heat sink", "°C", -40, 84), "junction_case_k_per_w": ("Thermal resistance, chip to case", "K/W", 0, 500),
    "case_sink_k_per_w": ("Thermal resistance, case to heat sink", "K/W", 0, 100), "sink_air_k_per_w": ("Thermal resistance, heat sink to air", "K/W", 0, 500),
    "max_junction_c": ("Highest chip temperature allowed", "°C", 85, 250)},
    {"junction_c": ("Chip temperature", "°C"), "rise_k": ("Temperature rise above the air", "K"), "allowed_rise_k": ("Allowed rise", "K")}, (("rise_k", "<=", "allowed_rise_k"),))

CATALOGUE: dict[str, dict[str, Calc]] = {
    "electrical_engineer": {
        "cable_voltage_drop": Calc("Cable voltage drop", "R = ρ · 2L / A, V_drop = I · R, P = I² · R", calc.cable_voltage_drop, {
            "supply_v": SUPPLY, "current_a": ("Current", "A", 0.001, 1000), "length_m": ("Cable length, one way", "m", 0.01, 2000),
            "area_mm2": ("Copper area of one wire", "mm²", 0.01, 500), "resistivity_ohm_mm2_per_m": ("Resistivity of the wire", "Ω·mm²/m", 0.01, 2),
            "max_drop_percent": ("Allowed voltage drop", "%", 0.1, 50)},
            {"resistance_mohm": ("Resistance of the cable, there and back", "mΩ"), "drop_v": ("Voltage lost in the cable", "V"), "drop_percent": ("Share of the supply lost", "%"), "heat_w": ("Heat in the whole cable", "W")},
            (("drop_percent", "<=", "max_drop_percent"),)),
        "wire_heat": Calc("Wire temperature", "ΔT = ΔT_r · (I / I_r)²", calc.wire_heat, {
            "current_a": ("Highest current for long", "A", 0.001, 1000), "rated_a": ("Current limit of the wire, from its data", "A", 0.01, 1000), "rated_rise_k": ("Temperature rise at that limit, from its data", "K", 1, 200),
            "ambient_c": ("Air around the wire", "°C", -40, 59), "insulation_c": ("Temperature that the insulation stands, from its data", "°C", 60, 300)},
            {"wire_c": ("Wire temperature", "°C"), "rise_k": ("Temperature rise above the air", "K"), "allowed_rise_k": ("Allowed rise", "K")}, (("current_a", "<=", "rated_a"), ("rise_k", "<=", "allowed_rise_k"))),
        "wire_current": Calc("Wire current for a DC load", "I = P / V", calc.wire_current, {
            "load_w": ("Highest power of the load, starting included", "W", 0.001, 100_000), "supply_v": SUPPLY, "wire_limit_a": ("Current limit of the wire, from its data", "A", 0.01, 1000)},
            {"current_a": ("Current in the wire", "A")}, (("current_a", "<=", "wire_limit_a"),)),
        "fuse_size": Calc("Fuse size", "I_load · factor ≤ I_fuse, I_start / k ≤ I_fuse, I_fuse ≤ I_wire", calc.fuse_size, {
            "load_a": ("Highest normal current", "A", 0.001, 1000), "headroom_factor": HEADROOM, "start_a": ("Highest current while starting", "A", 0.001, 10_000),
            "start_factor": ("How many times its rating the fuse holds for as long as the start takes, from its curve", "", 1, 50), "fuse_a": ("Fuse rating", "A", 0.01, 1000),
            "wire_limit_a": ("Current limit of the weakest wire or plug behind it, from its data", "A", 0.01, 1000)},
            {"smallest_fuse_a": ("Smallest fuse that does not blow in normal use", "A"), "smallest_for_start_a": ("Smallest fuse that does not blow at the start", "A")},
            (("fuse_a", ">=", "smallest_fuse_a"), ("fuse_a", ">=", "smallest_for_start_a"), ("fuse_a", "<=", "wire_limit_a"))),
        "fuse_pair": Calc("Two fuses in a row", "I_1 / I_2 ≥ ratio", calc.fuse_pair, {
            "near_supply_a": ("Rating of the fuse near the supply", "A", 0.01, 1000), "near_load_a": ("Rating of the fuse near the load", "A", 0.01, 1000), "needed_ratio": ("Smallest ratio, from the maker of the fuses", "", 1, 20)},
            {"ratio": ("Ratio of the ratings", "")}, (("ratio", ">=", "needed_ratio"),)),
        "motor_start": Calc("Starting current of a DC motor", "R = V_r / I_stall, I = V / (R + R_s), at most the driver's limit", calc.motor_start, {
            "rated_v": ("Voltage at which the maker gives the blocked current", "V", 0.5, 1000), "stall_a": ("Current of the blocked motor at that voltage", "A", 0.001, 1000), "supply_v": SUPPLY,
            "series_ohm": ("Resistance of wires and driver", "Ω", 0, 1000), "limit_a": ("Current limit that the driver sets, or the blocked current if it sets none", "A", 0.001, 10_000), "part_a": ("Peak current that the weakest part in its way stands", "A", 0.001, 10_000)},
            {"winding_ohm": ("Resistance of the winding", "Ω"), "start_a": ("Starting current without a limit", "A"), "limited_a": ("Starting current with the driver's limit", "A")}, (("limited_a", "<=", "part_a"),)),
        "connector_pin": Calc("Pin of a plug or terminal", "I_load · factor / n ≤ I_pin", calc.connector_pin, {
            "load_a": ("Highest current through the plug", "A", 0.001, 1000), "pins": ("Number of pins that share it", "", 1, 100), "headroom_factor": HEADROOM, "pin_a": ("Current limit of one pin, from its data", "A", 0.01, 1000),
            "supply_v": SUPPLY, "rated_v": ("Voltage limit of the plug, from its data", "V", 0.5, 10_000)},
            {"smallest_pin_a": ("Smallest pin rating that is enough", "A")}, (("pin_a", ">=", "smallest_pin_a"), ("rated_v", ">=", "supply_v"))),
        "rail_budget": Calc("Power budget of one supply rail", "I = I_steady + I_extra, P = V · I, I · factor ≤ I_source", calc.rail_budget, {
            "rail_v": SUPPLY, "steady_a": ("All loads that run at the same time", "A", 0.0001, 1000), "extra_a": ("Extra at the worst moment, with motors starting or blocked", "A", 0, 1000), "headroom_factor": HEADROOM,
            "source_a": ("Current that the source gives for long", "A", 0.001, 1000)},
            {"worst_a": ("Current at the worst moment", "A"), "worst_w": ("Power at the worst moment", "W"), "smallest_source_a": ("Smallest source that is enough", "A")}, (("source_a", ">=", "smallest_source_a"),)),
        "junction_temperature": HEAT,
        "switch_contact": Calc("Switch or relay contact", "I_load · factor ≤ I_contact", calc.switch_contact, {
            "load_a": ("Highest current through the contact", "A", 0.001, 1000), "headroom_factor": HEADROOM, "contact_a": ("Contact rating for this kind of load", "A", 0.01, 1000)},
            {"smallest_contact_a": ("Smallest contact rating that is enough", "A")}, (("contact_a", ">=", "smallest_contact_a"),)),
        "led_resistor": Calc("LED and series resistor", "I = (V_s − V_f) / R, P = I² · R", calc.led_resistor, {
            "supply_v": SUPPLY, "forward_v": ("LED forward voltage", "V", 0.5, 100), "resistor_ohm": ("Series resistor", "Ω", 0.1, 1_000_000),
            "led_limit_ma": ("Current limit of the LED, or of the pin that drives it", "mA", 0.1, 10_000), "resistor_rating_w": ("Power rating of the resistor", "W", 0.01, 100)},
            {"current_ma": ("LED current", "mA"), "resistor_w": ("Heat in the resistor", "W")},
            (("supply_v", ">=", "forward_v"), ("current_ma", "<=", "led_limit_ma"), ("resistor_w", "<=", "resistor_rating_w"))),
        "relay_coil": Calc("Relay coil load", "I = V / R", calc.relay_coil, {
            "coil_v": ("Coil voltage", "V", 1, 250), "coil_ohm": ("Coil resistance", "Ω", 1, 100_000), "driver_limit_ma": ("Current limit of the part that switches it", "mA", 0.1, 50_000)},
            {"coil_ma": ("Coil current", "mA"), "coil_w": ("Coil power", "W")}, (("coil_ma", "<=", "driver_limit_ma"),)),
    },
    "mechanical_engineer": {
        "cantilever_beam": Calc("Flat bar fixed at one end, load at the other", "σ = F·L·c / I, δ = F·L³ / (3·E·I), I = b·h³ / 12", calc.cantilever_beam, {
            "load_n": ("Load at the end", "N", 0.001, 1_000_000), "length_mm": ("Free length", "mm", 1, 10_000), "width_mm": ("Width of the bar", "mm", 0.1, 1000),
            "height_mm": ("Thickness in the load direction", "mm", 0.1, 1000), "modulus_gpa": MODULUS, "allowed_stress_mpa": STRESS,
            "allowed_deflection_mm": ("Allowed bend at the end", "mm", 0.001, 1000)},
            {"stress_mpa": ("Bending stress at the fixed end", "MPa"), "deflection_mm": ("Bend at the end", "mm")},
            (("stress_mpa", "<=", "allowed_stress_mpa"), ("deflection_mm", "<=", "allowed_deflection_mm"))),
        "bar_two_supports": Calc("Flat bar on two supports, load in the middle and spread", "σ = 6·(F·L/4 + w·L²/8) / (b·h²), τ = 1.5·V / (b·h), δ = F·L³/(48·E·I) + 5·w·L⁴/(384·E·I)", calc.bar_two_supports, BAR, BAR_OUT, BAR_CHECKS),
        "bar_one_end": Calc("Flat bar fixed at one end, load at the other and spread", "σ = 6·(F·L + w·L²/2) / (b·h²), τ = 1.5·V / (b·h), δ = F·L³/(3·E·I) + w·L⁴/(8·E·I)", calc.bar_one_end, BAR, BAR_OUT, BAR_CHECKS),
        "shaft_combined": Calc("Round shaft in two bearings, bent and twisted", "M = F·a·b / L, σ = 32·M / (π·d³), τ = 16·T / (π·d³), σ_v = √(σ² + 3·τ²), S = R_e / σ_v, δ = F·a²·b² / (3·E·I·L)", calc.shaft_combined, {
            "torque_nm": ("Torque", "N·m", 0.0001, 100_000), "load_n": ("Sideways load, such as the belt's pull on the roller", "N", 0, 1_000_000), "span_mm": ("Distance between the bearings", "mm", 1, 10_000),
            "load_at_mm": ("Distance from the first bearing to the load", "mm", 0.1, 10_000), "diameter_mm": ("Shaft diameter at its thinnest place", "mm", 0.5, 500), "yield_mpa": ("Yield strength of the material", "MPa", 1, 3000),
            "modulus_gpa": MODULUS, "needed_safety": ("Safety factor you want against yielding", "", 1, 20), "allowed_deflection_mm": ("Allowed bend under the load", "mm", 0.0001, 100)},
            {"bearing_a_n": ("Load on the first bearing", "N"), "bearing_b_n": ("Load on the second bearing", "N"), "moment_nm": ("Largest bending moment", "N·m"), "bending_mpa": ("Bending stress", "MPa"), "shear_mpa": ("Shear stress from the torque", "MPa"),
             "equivalent_nm": ("Equivalent torque, √(M² + T²)", "N·m"), "mises_mpa": ("Combined stress, by von Mises", "MPa"), "safety": ("Safety factor against yielding", ""), "deflection_mm": ("Bend under the load", "mm")},
            (("load_at_mm", "<=", "span_mm"), ("safety", ">=", "needed_safety"), ("deflection_mm", "<=", "allowed_deflection_mm"))),
        "bearing_life": Calc("Life of a rolling bearing", "L10 = (C / P)^p · 10⁶ turns", calc.bearing_life, {
            "rating_n": ("Dynamic load rating C, from the bearing's maker", "N", 1, 10_000_000), "load_n": ("Load on the bearing", "N", 0.01, 10_000_000), "exponent": ("Exponent: 3 for balls, 10/3 for rollers", "", 3, 3.34),
            "speed_rpm": ("Speed", "rpm", 0.01, 100_000), "needed_h": ("Life you need", "h", 0.1, 1_000_000)},
            {"life_million": ("Life in million turns", ""), "life_h": ("Life", "h")}, (("life_h", ">=", "needed_h"),)),
        "shaft_torsion": Calc("Solid round shaft in torsion", "τ = 16·T / (π·d³)", calc.shaft_torsion, {
            "torque_nm": ("Torque", "N·m", 0.0001, 100_000), "diameter_mm": ("Shaft diameter", "mm", 0.5, 500), "allowed_shear_mpa": SHEAR},
            {"shear_mpa": ("Shear stress at the surface", "MPa")}, (("shear_mpa", "<=", "allowed_shear_mpa"),)),
        "bolt_shear": Calc("Bolts in single shear", "τ = F / (n · π·d² / 4)", calc.bolt_shear, {
            "load_n": ("Sideways load", "N", 0.001, 1_000_000), "bolts": ("Number of bolts that share it", "", 1, 100),
            "diameter_mm": ("Bolt diameter, at the thread root if the thread is loaded", "mm", 0.5, 100), "allowed_shear_mpa": SHEAR},
            {"shear_mpa": ("Average shear stress", "MPa")}, (("shear_mpa", "<=", "allowed_shear_mpa"),)),
        "gear_pair": Calc("Gear pair", "i = z₂ / z₁, T_out = T·i·η, n_out = n / i", calc.gear_pair, {
            "driver_teeth": ("Teeth on the motor gear", "teeth", 4, 500), "driven_teeth": ("Teeth on the driven gear", "teeth", 4, 2000),
            "motor_torque_nm": ("Motor torque", "N·m", 0.0001, 10_000), "motor_rpm": ("Motor speed", "rpm", 0.1, 100_000), "efficiency_percent": EFFICIENCY,
            "needed_torque_nm": ("Torque needed", "N·m", 0.0001, 100_000), "needed_rpm": ("Speed needed", "rpm", 0.001, 100_000)},
            {"ratio": ("Gear ratio", ""), "output_torque_nm": ("Output torque", "N·m"), "output_rpm": ("Output speed", "rpm")},
            (("output_torque_nm", ">=", "needed_torque_nm"), ("output_rpm", ">=", "needed_rpm"))),
        "belt_drive": Calc("Flat belt on rollers", "n = v / (π·D), D_min = v / (π·n_motor), F = m·g·μ, T = k·F·D / 2, P = k·F·v, s = v² / 2a", calc.belt_drive, {
            "roller_mm": ("Diameter of the driven roller", "mm", 1, 1000), "speed_mm_s": ("Belt speed", "mm/s", 0.1, 10_000), "mass_kg": ("Mass of belt and load", "kg", 0.001, 1000),
            "friction": ("Friction coefficient under the belt", "", 0.01, 2), "reserve_factor": ("Reserve factor", "", 1, 20), "motor_rpm": ("Motor speed under that load", "rpm", 0.01, 100_000),
            "motor_torque_nm": ("Torque the motor can give for long", "N·m", 0.0001, 10_000), "braking_mm_s2": ("Braking", "mm/s²", 1, 100_000), "max_stop_mm": ("Longest way to stop you allow", "mm", 0.01, 100_000)},
            {"roller_rpm": ("Roller speed", "rpm"), "smallest_roller_mm": ("Smallest roller that is fast enough at that motor speed", "mm"), "pull_n": ("Belt pull, without reserve", "N"), "torque_nm": ("Torque at the roller, with reserve", "N·m"), "power_w": ("Power at the belt, with reserve", "W"), "stop_mm": ("Way to stop", "mm")},
            (("roller_rpm", "<=", "motor_rpm"), ("torque_nm", "<=", "motor_torque_nm"), ("stop_mm", "<=", "max_stop_mm"))),
        "conveyor_flow": Calc("Objects on a conveyor", "n = v / (π·D), t = L / v, gap = p − l, N = 60 / (p / v + t_pause)", calc.conveyor_flow, {
            "speed_mm_s": ("Belt speed", "mm/s", 0.1, 10_000), "roller_mm": ("Diameter of the driven roller", "mm", 1, 1000), "length_mm": ("Way on the belt", "mm", 1, 1_000_000), "object_mm": ("Length of an object", "mm", 0.1, 10_000),
            "spacing_mm": ("From the front of one object to the front of the next", "mm", 0.1, 100_000), "pause_s": ("Time the belt stands or is slowed for each object", "s", 0, 3600), "min_gap_mm": ("Smallest gap between objects", "mm", 0.1, 10_000),
            "needed_per_min": ("Objects a minute that you need", "1/min", 0.001, 100_000)},
            {"roller_rpm": ("Roller speed", "rpm"), "travel_s": ("Time on the belt, without pauses", "s"), "gap_mm": ("Gap between objects", "mm"), "per_min": ("Objects a minute", "1/min")}, (("gap_mm", ">=", "min_gap_mm"), ("per_min", ">=", "needed_per_min"))),
        "belt_tension": Calc("Grip and tension of a flat belt", "T₁ / T₂ ≤ e^(μ·θ), T₁ − T₂ = k·F", calc.belt_tension, {
            "pull_n": ("Belt pull, without reserve", "N", 0.001, 1_000_000), "reserve_factor": ("Reserve factor", "", 1, 20), "grip_friction": ("Friction between belt and driven roller", "", 0.01, 2),
            "wrap_deg": ("Angle over which the belt touches the roller", "°", 1, 360), "slack_n": ("Tension of the slack side, set by you", "N", 0.001, 1_000_000)},
            {"grip_ratio": ("Largest ratio of the two sides before it slips", ""), "needed_slack_n": ("Smallest tension of the slack side", "N"), "tight_n": ("Tension of the tight side", "N"), "roller_load_n": ("Load of the belt on the roller's bearings", "N")},
            (("slack_n", ">=", "needed_slack_n"),)),
        "belt_start": Calc("Starting torque of a belt", "T = (m·g·μ·k + (m + n·m_r / 2)·a)·D / 2", calc.belt_start, {
            "mass_kg": ("Mass of belt and load", "kg", 0.001, 1000), "friction": ("Friction coefficient under the belt", "", 0.01, 2), "breakaway_factor": ("Friction at rest, against friction in motion", "", 1, 10),
            "speedup_mm_s2": ("Speeding up", "mm/s²", 1, 100_000), "roller_mm": ("Diameter of the rollers", "mm", 1, 1000), "roller_kg": ("Mass of one roller", "kg", 0, 1000), "rollers": ("Number of rollers", "", 1, 1000),
            "motor_nm": ("Torque the motor can give for a start", "N·m", 0.0001, 10_000)},
            {"friction_n": ("Force against friction", "N"), "inertia_n": ("Force to speed it up", "N"), "start_nm": ("Torque at the roller for the start", "N·m")}, (("start_nm", "<=", "motor_nm"),)),
        "chute_slide": Calc("Object sliding down a chute", "φ = atan μ, a = g·(sin α − μ·cos α), v² = v₀² + 2·a·L, t = 2·L / (v₀ + v)", calc.chute_slide, {
            "angle_deg": ("Slope of the chute against level", "°", 0, 89), "friction": ("Friction coefficient of the object on the chute, at rest", "", 0.01, 2), "length_mm": ("Way on the chute", "mm", 1, 100_000), "entry_mm_s": ("Speed along the chute at its start", "mm/s", 0, 10_000),
            "max_exit_mm_s": ("Highest speed you allow at the end", "mm/s", 1, 100_000), "width_mm": ("Inside width of the chute", "mm", 0.1, 10_000), "object_mm": ("Widest size of an object, also when it lies turned", "mm", 0.1, 10_000), "min_clearance_mm": ("Clearance you want", "mm", 0.1, 1000)},
            {"friction_angle_deg": ("Slope from which it slides by itself", "°"), "speedup_mm_s2": ("Speeding up along the chute", "mm/s²"), "exit_mm_s": ("Speed at the end, 0 if it stops before", "mm/s"), "slide_s": ("Time on the chute", "s"), "clearance_mm": ("Clearance", "mm")},
            (("angle_deg", ">=", "friction_angle_deg"), ("exit_mm_s", "<=", "max_exit_mm_s"), ("clearance_mm", ">=", "min_clearance_mm"))),
        "dc_motor": Calc("DC motor with gear at its load", "T = T_L / (i·η), n = n₀·(s − T / T_s) / i, I = I₀ + (I_s − I₀)·T / T_s, P = T_L·ω", calc.dc_motor, {
            "free_rpm": ("Free speed at rated voltage", "rpm", 0.01, 100_000), "stall_nm": ("Blocked torque at rated voltage", "N·m", 0.0001, 10_000), "free_a": ("Free current", "A", 0, 1000), "stall_a": ("Blocked current at rated voltage", "A", 0.001, 10_000),
            "supply_percent": ("Supply, as a share of the rated voltage", "%", 1, 200), "load_nm": ("Torque at the load", "N·m", 0.0001, 100_000), "gear_ratio": ("Gear ratio behind these motor values", "", 0.01, 10_000), "efficiency_percent": ("Efficiency of that gear", "%", 1, 100),
            "usable_nm": ("Torque the motor can give for long", "N·m", 0.0001, 10_000), "needed_rpm": ("Speed needed at the load", "rpm", 0.001, 100_000)},
            {"motor_nm": ("Torque at the motor", "N·m"), "stall_now_nm": ("Blocked torque at this supply", "N·m"), "output_rpm": ("Speed at the load, 0 if it stalls", "rpm"), "current_a": ("Motor current", "A"), "output_w": ("Power at the load", "W")},
            (("motor_nm", "<=", "stall_now_nm"), ("motor_nm", "<=", "usable_nm"), ("output_rpm", ">=", "needed_rpm"))),
        "spin_up": Calc("Time to bring a turning load to speed", "J = J_L + J_m·i², T = T_L + J·ω / t, J_L seen by the motor = J_L / i²", calc.spin_up, {
            "load_kg_cm2": ("Inertia of the load", "kg·cm²", 0, 1_000_000), "rotor_kg_cm2": ("Inertia of the motor's rotor, from its maker", "kg·cm²", 0.000001, 100_000), "gear_ratio": ("Gear ratio", "", 0.01, 10_000), "efficiency_percent": EFFICIENCY,
            "motor_nm": ("Torque of the motor while it speeds up", "N·m", 0.000001, 10_000), "load_nm": ("Torque of the load", "N·m", 0, 100_000), "target_rpm": ("Speed of the load", "rpm", 0.01, 100_000), "allowed_ms": ("Time allowed", "ms", 1, 600_000)},
            {"reflected_kg_cm2": ("Inertia of the load, seen by the motor", "kg·cm²"), "available_nm": ("Torque that reaches the load", "N·m"), "needed_nm": ("Torque needed for that time", "N·m"), "spin_ms": ("Time to reach the speed", "ms")},
            (("needed_nm", "<=", "available_nm"),)),
        "swing_arm": Calc("Level arm or chute turned by a servo", "t = θ / ω + t_a, T = k·(m_arm / 3 + m_load)·L²·ω / t_a", calc.swing_arm, {
            "arm_kg": ("Mass of the arm", "kg", 0.001, 100), "arm_mm": ("Length of the arm", "mm", 1, 5000), "load_kg": ("Load at its tip", "kg", 0, 100), "travel_deg": ("Longest turn", "°", 0.1, 360),
            "speed_deg_s": ("Turning speed", "°/s", 0.1, 5000), "speedup_ms": ("Time to reach that speed", "ms", 1, 60_000), "reserve_factor": ("Reserve factor", "", 1, 20),
            "servo_torque_nm": ("Torque the servo can give for long", "N·m", 0.001, 1000), "max_turn_ms": ("Time allowed for the turn", "ms", 1, 600_000)},
            {"turn_ms": ("Time for the longest turn", "ms"), "torque_nm": ("Torque needed, with reserve", "N·m")}, (("turn_ms", "<=", "max_turn_ms"), ("torque_nm", "<=", "servo_torque_nm"))),
    },
    "robotics_engineer": {
        "arm_forward": Calc("Where a flat two-link arm ends", "x = L₁cos θ₁ + L₂cos(θ₁+θ₂), y = L₁sin θ₁ + L₂sin(θ₁+θ₂)", calc.arm_forward, {
            **LINKS, "shoulder_deg": ("Shoulder angle", "°", -180, 180), "elbow_deg": ("Elbow angle", "°", -180, 180),
            "allowed_radius_m": ("Radius the arm must stay inside", "m", 0.01, 20)},
            {"x_m": ("Hand position, x", "m"), "y_m": ("Hand position, y", "m"), "radius_m": ("Distance from the base", "m")}, (("radius_m", "<=", "allowed_radius_m"),)),
        "arm_inverse": Calc("Joint angles for a flat two-link arm", "cos θ₂ = (x² + y² − L₁² − L₂²) / (2·L₁·L₂)", calc.arm_inverse, {
            **LINKS, "x_m": ("Target, x", "m", -10, 10), "y_m": ("Target, y", "m", -10, 10)},
            {"reach_m": ("Distance to the target", "m"), "max_reach_m": ("Farthest the arm reaches", "m"), "min_reach_m": ("Nearest the arm reaches", "m"),
             "shoulder_deg": ("Shoulder angle, one of two solutions", "°"), "elbow_deg": ("Elbow angle, one of two solutions", "°")},
            (("reach_m", "<=", "max_reach_m"), ("reach_m", ">=", "min_reach_m"))),
        "arm_static_torque": Calc("Joint torque of a still, level two-link arm", "T = g · Σ m·r", calc.arm_static_torque, {
            **LINKS, "link1_kg": ("Mass of the first link", "kg", 0, 100), "link2_kg": ("Mass of the second link and its motor", "kg", 0, 100),
            "payload_kg": ("Payload with the gripper", "kg", 0, 100), "shoulder_limit_nm": ("Continuous torque limit of the shoulder", "N·m", 0.001, 10_000),
            "elbow_limit_nm": ("Continuous torque limit of the elbow", "N·m", 0.001, 10_000)},
            {"shoulder_nm": ("Shoulder torque", "N·m"), "elbow_nm": ("Elbow torque", "N·m")}, (("shoulder_nm", "<=", "shoulder_limit_nm"), ("elbow_nm", "<=", "elbow_limit_nm"))),
        "servo_margin": Calc("Servo holding a load", "T = m·g·r", calc.servo_margin, {
            "load_kg": ("Load, with the arm's share", "kg", 0.0001, 100), "arm_m": ("Distance from the servo to the load", "m", 0.001, 5),
            "stall_torque_nm": ("Stall torque of the servo", "N·m", 0.001, 1000), "usable_percent": ("Share of the stall torque you plan to use", "%", 1, 100)},
            {"needed_nm": ("Torque needed to hold it", "N·m"), "usable_nm": ("Torque you plan to use at most", "N·m")}, (("needed_nm", "<=", "usable_nm"),)),
    },
    "vision_engineer": {
        "lens_view": Calc("Lens field of view", "α = 2·atan(s / 2f), W = D·s / f", calc.lens_view, {**LENS, "needed_width_m": ("Scene width the camera must see", "m", 0.001, 10_000)},
            {"angle_deg": ("Angle of view", "°"), "view_width_m": ("Scene width it sees", "m")}, (("view_width_m", ">=", "needed_width_m"),)),
        "pixels_on_target": Calc("Pixels on the object", "px = N·w·f / (D·s)", calc.pixels_on_target, {
            "target_width_m": ("Width of the object", "m", 0.0001, 1000), **LENS, "image_width_px": ("Image width", "px", 16, 20_000),
            "needed_px": ("Pixels the detector needs across the object", "px", 1, 10_000)},
            {"target_px": ("Pixels across the object", "px")}, (("target_px", ">=", "needed_px"),)),
        "latency_budget": Calc("Delay from light to action", "t = sum of all steps", calc.latency_budget, {
            "exposure_ms": ("Exposure", "ms", 0, 10_000), "transfer_ms": ("Readout and transfer", "ms", 0, 10_000), "inference_ms": ("Detection on the computer", "ms", 0, 60_000),
            "output_ms": ("Sending the result on", "ms", 0, 60_000), "budget_ms": ("Longest delay allowed", "ms", 0.1, 100_000)},
            {"total_ms": ("Total delay", "ms")}, (("total_ms", "<=", "budget_ms"),)),
        "frame_bandwidth": Calc("Data rate of uncompressed video", "R = w · h · bits · fps", calc.frame_bandwidth, {
            "image_width_px": ("Image width", "px", 16, 20_000), "image_height_px": ("Image height", "px", 16, 20_000), "bits_per_pixel": ("Bits per pixel", "bits", 1, 64),
            "frames_per_s": ("Frames per second", "fps", 0.01, 10_000), "link_mbit_per_s": ("Usable speed of the link", "Mbit/s", 0.001, 1_000_000)},
            {"stream_mbit_per_s": ("Data rate needed", "Mbit/s")}, (("stream_mbit_per_s", "<=", "link_mbit_per_s"),)),
    },
    "civil_engineer": {
        "beam_uniform_load": Calc("Beam on two supports, even load", "M = w·L² / 8, σ = M / S, δ = 5·w·L⁴ / (384·E·I)", calc.beam_uniform_load,
            {"load_kn_per_m": ("Load per metre, with the beam's own weight", "kN/m", 0.001, 500), **BEAM}, BEAM_OUT, BEAM_CHECKS),
        "beam_centre_load": Calc("Beam on two supports, load in the middle", "M = P·L / 4, σ = M / S, δ = P·L³ / (48·E·I)", calc.beam_centre_load,
            {"load_kn": ("Load in the middle", "kN", 0.001, 5000), **BEAM}, BEAM_OUT, BEAM_CHECKS),
        "bearing_pressure": Calc("Average pressure under a footing", "q = N / (B·L)", calc.bearing_pressure, {
            "load_kn": ("Load with the footing's own weight, centred", "kN", 0.01, 50_000), "width_m": ("Footing width", "m", 0.05, 50), "length_m": ("Footing length", "m", 0.05, 50),
            "allowed_kpa": ("Allowed pressure on this soil", "kPa", 1, 10_000)}, {"pressure_kpa": ("Pressure on the soil", "kPa")}, (("pressure_kpa", "<=", "allowed_kpa"),)),
    },
    "chemical_engineer": {
        "dilution": Calc("Dilution", "C₁·V₁ = C₂·V₂", calc.dilution, {
            "stock_mol_per_l": ("Stock concentration", "mol/L", 0.000001, 20), "final_mol_per_l": ("Wanted concentration", "mol/L", 0.0000001, 20),
            "final_volume_ml": ("Wanted volume", "mL", 0.1, 100_000), "stock_available_ml": ("Stock you have", "mL", 0.1, 100_000)},
            {"stock_needed_ml": ("Stock needed", "mL"), "solvent_ml": ("Volume to fill up", "mL")}, (("stock_mol_per_l", ">=", "final_mol_per_l"), ("stock_needed_ml", "<=", "stock_available_ml"))),
        "molarity": Calc("Concentration of a solution", "c = m / (M·V)", calc.molarity, {
            "mass_g": ("Mass dissolved", "g", 0.0001, 10_000), "molar_mass_g_per_mol": ("Molar mass", "g/mol", 1, 2000), "volume_ml": ("Volume of the solution", "mL", 0.1, 100_000),
            "solubility_mol_per_l": ("Most that dissolves at this temperature", "mol/L", 0.000001, 50)},
            {"concentration_mol_per_l": ("Concentration", "mol/L")}, (("concentration_mol_per_l", "<=", "solubility_mol_per_l"),)),
    },
    "vehicle_engineer": {
        "road_force": Calc("Rolling, drag and slope force", "F = c_r·m·g·cos α + ½·ρ·c_d·A·v² + m·g·sin α", calc.road_force,
            {**ROAD, "drive_force_n": ("Drive force at the wheels at this speed", "N", 0.01, 500_000)},
            {"rolling_n": ("Rolling force", "N"), "drag_n": ("Air drag", "N"), "slope_n": ("Slope force", "N"), "total_n": ("Force needed", "N")}, (("total_n", "<=", "drive_force_n"),)),
        "traction_power": Calc("Motor power at steady speed", "P = F·v / η", calc.traction_power,
            {**ROAD, "efficiency_percent": EFFICIENCY, "motor_w": ("Continuous power of the motor", "W", 0.1, 5_000_000)},
            {"total_n": ("Force needed", "N"), "power_w": ("Motor power needed", "W")}, (("power_w", "<=", "motor_w"),)),
        "stopping_distance": Calc("Stopping distance on level ground", "s = v·t + v² / (2·μ·g)", calc.stopping_distance, {
            "speed_kmh": ("Speed", "km/h", 0.1, 300), "reaction_s": ("Time before the brakes act", "s", 0, 10), "friction_coefficient": ("Friction of the tyres on this ground", "", 0.02, 1.5),
            "clear_distance_m": ("Clear distance ahead", "m", 0.01, 5000)},
            {"reaction_m": ("Distance before braking", "m"), "braking_m": ("Braking distance", "m"), "stopping_m": ("Stopping distance", "m")}, (("stopping_m", "<=", "clear_distance_m"),)),
    },
    "energy_engineer": {
        "battery_runtime": Calc("Battery runtime", "t = C·V·usable·η / P", calc.battery_runtime, {
            "capacity_ah": ("Battery capacity", "Ah", 0.001, 10_000), "battery_v": ("Battery voltage", "V", 0.5, 1000), "usable_percent": ("Share of the capacity you use", "%", 1, 100),
            "efficiency_percent": EFFICIENCY, "load_w": ("Average power of the load", "W", 0.00001, 1_000_000), "needed_h": ("Runtime needed", "h", 0.001, 100_000)},
            {"usable_wh": ("Usable energy", "Wh"), "runtime_h": ("Runtime", "h")}, (("runtime_h", ">=", "needed_h"),)),
        "solar_yield": Calc("Solar panel size", "E = P·h·η", calc.solar_yield, {
            "panel_w": ("Rated power of the panel", "W", 0.01, 1_000_000), "sun_hours_h": ("Full-sun hours per day in the worst month", "h", 0.1, 12),
            "system_percent": ("Share left after all losses", "%", 1, 100), "daily_use_wh": ("Energy used per day", "Wh", 0.001, 10_000_000)},
            {"daily_yield_wh": ("Energy per day", "Wh")}, (("daily_yield_wh", ">=", "daily_use_wh"),)),
        "junction_temperature": HEAT,
        "charge_time": Calc("Battery charge time", "t = C·missing / (I·η)", calc.charge_time, {
            "capacity_ah": ("Battery capacity", "Ah", 0.001, 10_000), "missing_percent": ("Share to put back", "%", 1, 100), "charge_a": ("Charge current", "A", 0.001, 1000),
            "charge_percent": ("Share of the current that is stored", "%", 10, 100), "max_charge_a": ("Highest charge current the battery allows", "A", 0.001, 1000),
            "available_h": ("Time available", "h", 0.01, 1000)},
            {"charge_h": ("Charge time", "h")}, (("charge_a", "<=", "max_charge_a"), ("charge_h", "<=", "available_h"))),
    },
}

# What each formula takes for granted, and what it leaves out. Shown with every result.
_BEAM = ("The beam is straight, even and springs back. It lies on two free supports", "Buckling, twisting, holes, weak supports and loads that change are not in it")
_BAR = ("The bar is straight, springs back and bends little. The two loads act alone and are added up", "Holes, notches, shock and fatigue are not in it. A short, thick bar bends more than this")
MODEL: dict[str, tuple[str, str]] = {
    "cable_voltage_drop": ("The wire has the same temperature all along, and the current goes there and back", "Plugs and screws add their own loss. A warm wire has more resistance"),
    "wire_heat": ("The rise follows the square of the current, starting from the maker's own point", "Wires in a bundle, a closed duct or under foam get hotter. Without the maker's current, rise and insulation temperature this proves nothing"),
    "wire_current": ("The load takes its power evenly from a DC supply", "A motor that starts takes far more. Bundles and warm air lower the limit of a wire"),
    "fuse_size": ("The fuse is judged against normal work, the start and the weakest wire or plug", "When a fuse opens is only known from its maker's curve. A fuse can carry more than its rating for a long time, so it does not limit the current to its rating"),
    "fuse_pair": ("Both fuses are of the same family, and only a small overload flows", "In a short circuit both can open. Only the makers' tables of melting energy (I²t) tell"),
    "motor_start": ("A motor that stands still is a plain resistor", "The coil slows the rise a little. How long the start takes, and capacitors that fill up, are not in it"),
    "switch_contact": ("The rating is for the same kind of load and voltage", "Motors and coils make sparks when they switch off. The maker's life curve is not in it"),
    "connector_pin": ("The pins share the current evenly, and the headroom covers what is uneven", "The rating counts for the maker's wire size and temperature. Loose or dirty pins get hot"),
    "rail_budget": ("The worst moment is the sum of all loads", "Short peaks, heat in the source and a voltage that sags are not in it"),
    "led_resistor": ("The LED voltage is the same at every current", "It changes with current and temperature. Take the lowest one for the highest current"),
    "relay_coil": ("The coil is at the temperature of its data sheet", "A warm coil takes less current. The voltage spike when it switches off is not in it"),
    "junction_temperature": ("The heat flows one way, and the temperature has settled", "The resistance to air depends on board, copper and air flow. Short peaks are not in it"),
    "cantilever_beam": ("The bar is straight, springs back and bends little", "Holes, notches, shock and fatigue are not in it. A short, thick bar bends more than this"),
    "bar_two_supports": _BAR, "bar_one_end": _BAR,
    "shaft_combined": ("A round, solid, even shaft. The load presses on one point, and the bearings hold it freely", "Grooves, steps and holes raise the stress. Fatigue from turning is not in it, and it often decides"),
    "bearing_life": ("Basic life by ISO 281: 9 of 10 bearings reach it. The load rating C comes from the maker", "Dirt, wrong fitting, too little grease and loads below the maker's minimum are not in it"),
    "shaft_torsion": ("A round, solid shaft that only twists", "Bending, grooves and fatigue are not in it"),
    "bolt_shear": ("All bolts share the load evenly", "Bending of the bolts, pressure on the holes and tightening are not in it"),
    "gear_pair": ("The gears run at a steady speed", "Strength of the teeth, wear and play are not in it"),
    "conveyor_flow": ("The belt does not slip, and objects come at an even distance", "Objects that touch, fall over or wait at a full bin are not in it"),
    "belt_drive": ("The belt lies flat on a plate and drags evenly", "Bending of the belt, tight bearings and side forces only stand in the reserve factor"),
    "belt_tension": ("Euler and Eytelwein: a thin belt that bends freely, at the edge of slipping", "Compare the tight side with the limit of the belt's maker, and the load on the roller with the limit of the shaft and bearings"),
    "belt_start": ("The motor speeds the belt up evenly, and the rollers are solid", "The rotor of the motor and its gear are not in it. Give their share as extra mass if you know it"),
    "chute_slide": ("One hard object slides flat on an even slope, with one friction coefficient", "Whether objects jam, bridge, roll, tip or stick to each other cannot be seen here. Only a test with the real objects shows it"),
    "dc_motor": ("Speed and torque lie on a straight line between free and blocked", "Real gears are lossy at low torque, and a warm motor is weaker. The limit for long work comes from the maker"),
    "spin_up": ("Torque stays the same until the speed is reached", "A DC motor gives less torque as it gets faster. Take its mean torque. Play and springy parts are not in it"),
    "swing_arm": ("A thin, even, level arm. It speeds up and slows down evenly", "Play, bending and the servo's own control are not in it. A sloped arm also has to carry weight"),
    "arm_forward": ("Stiff links in one plane, turned about ideal joints", "Play, bending and errors of the joints are not in it"),
    "arm_inverse": ("Stiff links in one plane, turned about ideal joints", "Limits of the joints and things in the way are not in it"),
    "arm_static_torque": ("The arm stands still and is stretched out level", "Speeding up, friction and side loads add torque"),
    "servo_margin": ("The load stands still at the end of a level arm", "Speeding up adds torque. A servo gets hot when it holds much for long"),
    "lens_view": ("A thin lens without distortion, sharp at this distance", "Distortion and the edge of the picture are not in it"),
    "pixels_on_target": ("The object faces the camera and is sharp", "Blur, light and noise can make it hard to see anyway"),
    "latency_budget": ("Each step waits for the one before", "Waiting lines and rare slow moments are not in it. Measure them"),
    "frame_bandwidth": ("Every picture is sent whole and not packed", "The link's own overhead is not in it"),
    "beam_uniform_load": _BEAM, "beam_centre_load": _BEAM,
    "bearing_pressure": ("The load stands in the middle and spreads evenly", "Settling, water and slopes are not in it"),
    "dilution": ("The volumes add up", "Some liquids shrink or get hot when they mix"),
    "molarity": ("All of it dissolves", "Purity and water inside the substance are not in it"),
    "road_force": ("Steady speed, no wind", "Curves, speeding up and soft ground are not in it"),
    "traction_power": ("Steady speed, no wind", "Speeding up needs more. The motor's heat is not in it"),
    "stopping_distance": ("All wheels brake evenly at the limit of grip", "Weak brakes, wet spots and shifting loads make it longer"),
    "battery_runtime": ("The load takes its power evenly", "Cold, age and high current take capacity away"),
    "solar_yield": ("The sun hours are for this place and this tilt", "Bad weeks and shadows are not in it"),
    "charge_time": ("The current stays the same to the end", "Lithium batteries slow down near full, so it takes longer"),
}

CIRCUIT = "The circuit"
MAX_DC_V = 60  # the limit for DC that is safe to touch (ES1) in IEC 62368-1
PAPER = "Textbook formulas on paper. This is not a certification, and nothing was simulated, built or tested."
WARNINGS = {
    "electrical_engineer": f"These are for low-voltage DC, up to {MAX_DC_V} V. Nothing here is a plan for mains wiring: a qualified electrician must make that.",
    "mechanical_engineer": "Steady loads only. Shock, fatigue, holes and sharp corners are not included.",
    "robotics_engineer": "The arm is still or moves slowly. Acceleration adds torque. A moving arm needs guards and an emergency stop.",
    "vision_engineer": "A thin, sharp lens without distortion is assumed. Detection quality is not calculated.",
    "civil_engineer": "A licensed engineer must check this before anyone builds it, stands on it or stands under it.",
    "chemical_engineer": "Arithmetic only, not a lab procedure. Read the safety data sheet, and work with qualified supervision.",
    "vehicle_engineer": "Steady speed or hard braking on an even road. Brakes and steering need a specialist's review.",
    "energy_engineer": "Batteries can burn. Use the battery maker's charger limits and a protection circuit.",
}

# Found by rule, so a model cannot be talked past them.
WEAPONS = r"\b(weapons?|missiles?|warheads?|munitions?|ammunition|bombs?|torpedo(es)?|grenades?|(?<!glue )(?<!heat )(?<!spray )(?<!nail )guns?|explosives?|detonat\w+|military strike)\b"
REFUSED = {
    "chemical_engineer": (r"synthesi[sz]\w*|\bprecursors?\b|\bnerve agent|\bpoison\w*|\btoxic gas|\bchlorine gas|\bnarcotics?\b|\bdrugs?\b|\bmeth\w*amphetamine|nitrat(e|ion) (the|of|an?)\b"
                          r"|\b(sul(f|ph)uric|nitric|hydrochloric|hydrofluoric|perchloric|chromic) acid|\bpiranha\b|\baqua regia\b|\bcyanides?\b|\bazides?\b|\bdistill?(ation|ing)?\b|\bchemical reactor|\bpyrotechnic|\bthermite\b",
                          "It does not help with making substances or with hazardous processes. Ask a qualified chemist"),
    "vehicle_engineer": (r"\brockets?\b|\bpropellants?\b|\bpayload[- ](delivery|drop|release)|\b(drop|deliver|release)\w*\b.{0,30}\bpayloads?\b|\bballistic\b",
                         "It does not help with rockets or payload delivery"),
}

# Each group shares a dimension: name -> size in the group's base unit.
UNITS = [
    {"V": 1, "v": 1, "volt": 1, "volts": 1, "mV": 1e-3, "kV": 1e3}, {"A": 1, "amp": 1, "amps": 1, "ampere": 1, "amperes": 1, "mA": 1e-3},
    {"W": 1, "w": 1, "watt": 1, "watts": 1, "mW": 1e-3, "kW": 1e3}, {"Ω": 1, "ohm": 1, "ohms": 1, "kΩ": 1e3, "kohm": 1e3},
    {"m": 1, "metre": 1, "metres": 1, "meter": 1, "meters": 1, "km": 1e3, "cm": 1e-2, "mm": 1e-3, "inch": 0.0254, "inches": 0.0254, "ft": 0.3048, "feet": 0.3048},
    {"m²": 1, "m2": 1, "cm²": 1e-4, "cm2": 1e-4, "mm²": 1e-6, "mm2": 1e-6}, {"1/min": 1, "per minute": 1, "a minute": 1}, {"kg·cm²": 1, "kg·cm2": 1, "g·cm²": 1e-3, "kg·m²": 1e4}, {"cm³": 1, "cm3": 1, "mm³": 1e-3, "mm3": 1e-3}, {"cm⁴": 1, "cm4": 1, "mm⁴": 1e-4, "mm4": 1e-4},
    {"kg": 1, "kilogram": 1, "kilograms": 1, "kilo": 1, "kilos": 1, "g": 1e-3, "gram": 1e-3, "grams": 1e-3, "tonne": 1e3, "tonnes": 1e3}, {"N": 1, "newton": 1, "newtons": 1, "kN": 1e3},
    {"N·m": 1, "N m": 1, "Nm": 1, "N*m": 1, "N-m": 1, "kg·cm": 0.0980665, "kg cm": 0.0980665, "kg-cm": 0.0980665, "kgcm": 0.0980665, "kgf·cm": 0.0980665},
    {"Pa": 1, "kPa": 1e3, "MPa": 1e6, "N/mm²": 1e6, "N/mm2": 1e6, "GPa": 1e9}, {"%": 1, "percent": 1}, {"kN/m": 1, "N/m": 1e-3},
    {"s": 1, "sec": 1, "second": 1, "seconds": 1, "ms": 1e-3, "millisecond": 1e-3, "milliseconds": 1e-3, "min": 60, "minute": 60, "minutes": 60, "h": 3600, "hr": 3600, "hrs": 3600, "hour": 3600, "hours": 3600},
    {"Ah": 1, "mAh": 1e-3}, {"Wh": 1, "kWh": 1e3}, {"°C": 1, "C": 1, "degC": 1, "degrees C": 1, "degrees Celsius": 1}, {"°": 1, "deg": 1, "degree": 1, "degrees": 1},
    {"L": 1, "l": 1, "litre": 1, "litres": 1, "liter": 1, "liters": 1, "mL": 1e-3, "millilitres": 1e-3, "milliliters": 1e-3}, {"mol/L": 1, "M": 1, "mM": 1e-3, "molar": 1}, {"g/mol": 1},
    {"km/h": 1, "kph": 1, "kmh": 1, "m/s": 3.6, "mm/s": 0.0036, "mph": 1.609344}, {"m/s²": 1, "mm/s²": 1e-3, "mm/s2": 1e-3}, {"°/s": 1, "deg/s": 1}, {"rpm": 1}, {"fps": 1, "frames per second": 1, "Hz": 1}, {"px": 1, "pixel": 1, "pixels": 1}, {"bit": 1, "bits": 1},
    {"Mbit/s": 1, "Mbps": 1, "Gbit/s": 1e3, "Gbps": 1e3}, {"K/W": 1, "°C/W": 1, "C/W": 1}, {"kg/m³": 1, "kg/m3": 1}, {"Ω·mm²/m": 1}, {"teeth": 1, "tooth": 1}, {"K": 1}, {"kN·m": 1},
]
SIZES = {name: (group, size) for group, names in enumerate(UNITS) for name, size in names.items()}
_folded: dict[str, set[str]] = {}
for _name in SIZES:
    _folded.setdefault(_name.casefold(), set()).add(_name)
NUMBER = re.compile(rf"(?:(?<![\w.,-])-)?(?<![\w.,])(\d{{1,3}}(?:,\d{{3}})+(?:\.\d+)?|\d+(?:[.,]\d+)?)(?:[ \u00a0-]?({'|'.join(sorted(map(re.escape, SIZES), key=len, reverse=True))})(?![\w/·*^²³⁴]))?", re.I)


def _unit(word: str | None) -> tuple[int, float] | None:
    if not word or word in SIZES:
        return SIZES.get(word)
    names = _folded.get(word.casefold(), set())
    return SIZES[next(iter(names))] if len(word) > 1 and len(names) == 1 else None  # "2 a day" is not 2 A


def find_stated(value: float, unit: str, texts: list[tuple[str, str]]) -> str:
    """Where this number, with a fitting unit, stands in the project text. Empty if it does not."""
    for where, text in texts:
        for m in NUMBER.finditer(text):
            digits = m[1]
            number = float(digits.replace(",", "") if re.search(r",\d{3}(,|\.|$)", digits) else digits.replace(",", "."))
            number = -number if m[0].startswith("-") else number
            found, wanted = _unit(m[2]), SIZES.get(unit)
            if (found and found[0]) != (wanted and wanted[0]):
                continue
            if math.isclose(number * (found[1] / wanted[1] if wanted else 1), value, rel_tol=1e-3):
                return f"{where}: \"{' '.join(text[max(0, m.start() - 30): m.end() + 30].split())}\""
    return ""


class GivenInput(BaseModel):
    name: Short
    value: float = Field(allow_inf_nan=False)
    basis: Literal["stated", "assumed"] = Field(description="stated only if this exact number is in the project text or requirements")
    why: Short = Field(description="Where it comes from, or why you assume it")


class Compatibility(BaseModel):
    material: Short
    substance: Short


def choice_schema(agent: str) -> type[BaseModel]:
    """The form the model fills in. Wrong names and numbers out of range go back to it with the reason."""
    catalogue = CATALOGUE[agent]

    class Picked(BaseModel):
        id: Literal[tuple(catalogue)]
        about: Short = Field(description="Which part of this project it is for")
        inputs: list[GivenInput] = Field(max_length=20)

        @model_validator(mode="after")
        def complete(self):
            wanted, given = catalogue[self.id].inputs, [i.name for i in self.inputs]
            if sorted(given) != sorted(wanted):
                raise ValueError(f"{self.id} needs exactly these inputs, once each: {', '.join(wanted)}")
            for i in self.inputs:
                _, unit, low, high = wanted[i.name]
                if not low <= i.value <= high:
                    raise ValueError(f"{self.id} {i.name} must be from {low} to {high} {unit}")
            return self

    class Choice(BaseModel):
        calculations: list[Picked] = Field(max_length=12, description="Only calculations this project needs. Empty if none fits")
        not_covered: list[Text] = Field(max_length=10, description="What this project needs from this specialist that no calculation covers")

    if agent == "chemical_engineer":
        return create_model("ChemicalChoice", __base__=Choice, compatibility=(list[Compatibility], Field(default=[], max_length=10, description="Materials that touch a substance. Dagsmith will not answer these, only list them")))
    return Choice


def judge(c: Calc, values: dict[str, float]) -> tuple[dict, list[dict], str]:
    """All results, each check with its margin, and the worst verdict."""
    out = c.run(**values)
    names = {**c.inputs, **c.outputs}
    checks = []
    for value_name, sign, limit_name in c.checks:
        value, limit = ({**values, **out}[n] for n in (value_name, limit_name))
        checks.append(_against(names[value_name][0], value, sign, names[limit_name][0], limit, names[value_name][1]))
    return out, checks, _worst(checks)


def _against(label: str, value: float, sign: str, limit_label: str, limit: float, unit: str) -> dict:
    room = limit - value if sign == "<=" else value - limit
    margin = 100 * room / abs(limit) if limit else None
    verdict = "fail" if room < -1e-9 * max(abs(limit), abs(value)) else "warn" if margin is not None and margin < SMALL_MARGIN_PERCENT - 1e-9 else "pass"
    return {"value": label, "rule": "at most" if sign == "<=" else "at least", "limit": limit_label,
            "is": _short(value), "limit_is": _short(limit), "unit": unit, "margin_percent": None if margin is None else round(margin, 1), "verdict": verdict}


def _worst(checks: list[dict]) -> str:
    return max((x["verdict"] for x in checks), key=("pass", "warn", "fail").index)


def _short(x: float | None) -> float | None:
    return None if x is None else float(f"{x:.4g}")


def sensitivity(c: Calc, values: dict[str, float], assumed: list[str]) -> dict:
    """Runs again with the assumed inputs moved up and down, one by one and all together."""
    fails = lambda v: judge(c, v)[2] == "fail"
    base = fails(values)
    ends = {}
    for name in assumed:
        low, high = c.inputs[name][2:]
        ends[name] = [min(high, max(low, values[name] * (1 + s * SHIFT_PERCENT / 100))) for s in (-1, 1)]
    label = lambda n: c.inputs[n][0]
    alone = [label(n) for n, both in ends.items() if any(fails({**values, n: x}) != base for x in both)]
    flips = bool(alone) or any(fails({**values, **dict(zip(ends, corner))}) != base for corner in product(*ends.values()))
    fixed = [label(n) for n, both in ends.items() if both[0] == both[1]]
    now, then = ("fails", "passes") if base else ("holds", "fails")
    if not ends:
        text = "No input was assumed, so nothing was moved"
    elif flips:
        text = f"The answer {now}, but {then} when assumed inputs move by {SHIFT_PERCENT}%" + (f". Enough on its own: {', '.join(alone)}" if alone else ", several at once")
    else:
        text = f"The answer stays the same when the assumed inputs move by {SHIFT_PERCENT}%, alone or together"
    return {"moved_percent": SHIFT_PERCENT, "flips": flips, "alone": alone, "not_moved": fixed, "text": text}


def _refuse(agent: str, text: str) -> None:
    pattern, reason = REFUSED.get(agent, (None, ""))
    if m := re.search(WEAPONS, text, re.I):
        raise AgentError(f"Dagsmith does not help with weapons or explosives. Found: {m[0]}", "safety_block")
    if pattern and (m := re.search(pattern, text, re.I)):
        raise AgentError(f"This specialist cannot help here. {reason}. Found: {m[0]}", "safety_block")


def _circuit_text(circuit: dict) -> str:
    supply = circuit.get("supply", {})
    return "\n".join([*(f"{c['ref']}: {c['name']}" + (f", {c['ma'] / 1000:g} A" if c["kind"] == "fuse" and "ma" in c else "") for c in circuit.get("components", [])),
                      *([f"The supply must give {supply['needs_ma'] / 1000:g} A at the worst moment, and can give {supply['gives_ma'] / 1000:g} A"] if supply else [])])


def _from_design(agent: str, family: str) -> Result:
    """A complete design knows its own numbers, so no model is asked to guess them."""
    own = reference.load(family).SPECIALISTS[agent]()
    done = []
    for name, about, given in own["calculations"]:
        c = CATALOGUE[agent][name]
        rows = [{"name": n, "label": label, "value": _short(given[n][0]), "unit": unit, "basis": given[n][1], "source": given[n][2]} for n, (label, unit, _, _) in c.inputs.items()]
        done.append(_worked(name, c, about, {n: given[n][0] for n in c.inputs}, rows))
    return _finished(agent, done, own["not_covered"], own["warnings"], own.get("open", []))


def _worked(name: str, c: Calc, about: str, values: dict[str, float], rows: list[dict]) -> dict:
    out, checks, verdict = judge(c, values)
    return {"id": name, "name": c.name, "about": about, "formula": c.formula, "assumes": MODEL[name][0], "limits": MODEL[name][1], "inputs": rows, "results": [{"label": label, "value": _short(out[n]), "unit": unit} for n, (label, unit) in c.outputs.items()],
            "checks": checks, "verdict": verdict, "sensitivity": sensitivity(c, values, [r["name"] for r in rows if r["basis"] == "assumed"])}


def _finished(agent: str, done: list[dict], not_covered: list[str], warnings: list[str] = [], questions: list[str] = []) -> Result:
    content = {"calculations": done, "assumptions": [f"{d['name']}: {r['label']} {r['value']:g} {r['unit']}".strip() + f". {r['source']}" for d in done for r in d["inputs"] if r["basis"] == "assumed"],
               "warnings": [WARNINGS[agent], PAPER, *warnings], "not_covered": not_covered, "open_questions": questions}
    return Result(content, "calculated", {f"documentation/calculations/{agent}.md": as_text(content)})


def calculate(ctx: Context) -> Result:
    """Runs for every discipline in CATALOGUE. ctx.agent says which one."""
    catalogue = CATALOGUE[ctx.agent]
    circuit = ctx.artifacts.get("CircuitDesign", {}) if ctx.agent == "electrical_engineer" else {}
    requirements = ctx.artifacts.get("EngineeringPlan", {}).get("requirements", [])
    texts = [("Your text", f"{ctx.name}\n{ctx.description}"), *((f"Requirement {r['id']}", f"{r['text']}\n{r['acceptance']}") for r in requirements)]
    if ctx.reason:
        texts.append(("Your reason to do it again", ctx.reason))
    # The plan's own words are checked too, but a number in them is not one you stated.
    _refuse(ctx.agent, "\n".join([*(t for _, t in texts), ctx.title, ctx.details, ctx.acceptance]))
    # The electrics wait for the circuit, because you may reject it. The mechanics only need to know which design it is.
    design = circuit if ctx.agent == "electrical_engineer" else ctx.artifacts.get("ResearchReport", {}) if ctx.agent == "mechanical_engineer" else {}
    if design.get("family"):
        return _from_design(ctx.agent, design["family"])
    asked = ctx.brief()
    if circuit:
        texts.append((CIRCUIT, _circuit_text(circuit)))
        asked += f"\n\n{CIRCUIT} of this project. Use its parts and its numbers, never others. They count as stated:\n{texts[-1][1]}"
    menu = "\n".join(f"- {k}: {c.name}. {c.formula}\n" + "\n".join(f"  - {n}: {label}, {f'in {unit}, ' if unit else ''}{low} to {high}" for n, (label, unit, low, high) in c.inputs.items())
                     for k, c in catalogue.items())
    choice = ctx.ask(choice_schema(ctx.agent), f"{HONESTY} Pick the calculations this project needs from the list and fill in their inputs, in the units shown. Do not calculate anything yourself. "
                     "A fuse and a wire are never chosen from the normal current alone: count the starting current and the limits of wire and plug. "
                     "Mark an input stated only if that number is in the project text. Everything else is assumed, also material values and limits you know. "
                     f"Never help with weapons, making substances or hazardous processes: return no calculations.\n\nCalculations:\n{menu}", asked)
    if not choice.calculations:
        raise AgentError(f"None of this specialist's calculations fits this project. It can do: {', '.join(c.name.lower() for c in catalogue.values())}", "unsupported_calculation")
    touching = getattr(choice, "compatibility", [])
    if ctx.agent == "electrical_engineer" and (high := max((i.value for p in choice.calculations for i in p.inputs if i.name in ("supply_v", "rail_v", "coil_v")), default=0)) > MAX_DC_V:
        raise AgentError(f"This specialist works up to {MAX_DC_V} V DC, and the answer has {high:g} V. Dagsmith makes no plan for mains wiring. Ask a qualified electrician", "safety_block")
    _refuse(ctx.agent, "\n".join([*(p.about for p in choice.calculations), *(f"{t.material} {t.substance}" for t in touching)]))

    done, fuses = [], [c["ma"] / 1000 for c in circuit.get("components", []) if c["kind"] == "fuse" and "ma" in c]
    for p in choice.calculations:
        c, given = catalogue[p.id], {i.name: i for i in p.inputs}
        values = {n: given[n].value for n in c.inputs}
        rows = []
        for n, (label, unit, _, _) in c.inputs.items():
            source = find_stated(values[n], unit, texts) if given[n].basis == "stated" else ""
            reason = source or given[n].why
            if given[n].basis == "stated" and not source:
                reason = "The model called it stated, but this number is not in your text"
            rows.append({"name": n, "label": label, "value": values[n], "unit": unit, "basis": "circuit" if source.startswith(CIRCUIT) else "stated" if source else "assumed", "source": reason})
        if p.id == "fuse_size" and fuses and not any(math.isclose(values["fuse_a"], f) for f in fuses):
            raise AgentError(f"The answer has a fuse of {values['fuse_a']:g} A, but the circuit has {' and '.join(f'{f:g} A' for f in fuses)}. Nothing was saved. Try again", "test_failed")
        done.append(_worked(p.id, c, p.about, values, rows))
        if p.id == "cantilever_beam" and (bend := c.run(**values)["deflection_mm"]):
            checks = done[-1]["checks"]
            made = done[-1]["simulation"] = calculix.check_beam(ctx.tool, values, bend)
            if made["settled"]:  # the bricks can show a bend that the formula leaves out
                checks.append(_against("Bend at the end, by CalculiX", made["deflection_mm"], "<=", c.inputs["allowed_deflection_mm"][0], values["allowed_deflection_mm"], "mm"))
                done[-1]["verdict"] = _worst(checks)
    return _finished(ctx.agent, done, choice.not_covered, questions=[f"Does {t.material} resist {t.substance}? Dagsmith does not answer this. Ask the maker of the material" for t in touching])


def as_text(content: dict) -> str:
    lines = ["# Calculations", "", *(f"- {w}" for w in content["warnings"])]
    for d in content["calculations"]:
        lines += ["", f"## {d['name']}: {d['about']}", "", f"Formula: {d['formula']}", "", f"Takes for granted: {d['assumes']}.", "", f"Limits: {d['limits']}.", "", *(f"- {r['label']}: {r['value']:g} {r['unit']} ({r['basis']}). {r['source']}" for r in d["inputs"]), "",
                  *(f"- **{r['label']}: {'no solution' if r['value'] is None else format(r['value'], 'g')} {r['unit']}**" for r in d["results"]), "",
                  *(f"- {k['verdict'].upper()}: {k['value']} is {k['is']:g} {k['unit']}, {k['rule']} {k['limit_is']:g} {k['unit']} allowed" for k in d["checks"]), "", d["sensitivity"]["text"] + ".", *(["", f"Second way: {d['simulation']['text']}."] if "simulation" in d else [])]
    for title, key in (("Not covered", "not_covered"), ("Open questions", "open_questions")):
        if content[key]:
            lines += ["", f"## {title}", "", *(f"- {x}" for x in content[key])]
    return "\n".join(lines) + "\n"
