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
from . import calculix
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

CATALOGUE: dict[str, dict[str, Calc]] = {
    "electrical_engineer": {
        "cable_voltage_drop": Calc("Cable voltage drop", "V_drop = I · ρ · 2L / A", calc.cable_voltage_drop, {
            "supply_v": SUPPLY, "current_a": ("Current", "A", 0.001, 1000), "length_m": ("Cable length, one way", "m", 0.01, 2000),
            "area_mm2": ("Copper area of one wire", "mm²", 0.01, 500), "resistivity_ohm_mm2_per_m": ("Resistivity of the wire", "Ω·mm²/m", 0.01, 2),
            "max_drop_percent": ("Allowed voltage drop", "%", 0.1, 50)},
            {"drop_v": ("Voltage lost in the cable", "V"), "drop_percent": ("Share of the supply lost", "%")}, (("drop_percent", "<=", "max_drop_percent"),)),
        "wire_current": Calc("Wire current for a DC load", "I = P / V", calc.wire_current, {
            "load_w": ("Power of the load", "W", 0.001, 100_000), "supply_v": SUPPLY, "wire_limit_a": ("Current limit of the wire, from its data", "A", 0.01, 1000)},
            {"current_a": ("Current in the wire", "A")}, (("current_a", "<=", "wire_limit_a"),)),
        "fuse_size": Calc("Fuse size", "I_load · factor ≤ I_fuse ≤ I_wire", calc.fuse_size, {
            "load_a": ("Highest normal current", "A", 0.001, 1000), "headroom_factor": ("Headroom factor", "", 1, 5), "fuse_a": ("Fuse rating", "A", 0.01, 1000),
            "wire_limit_a": ("Current limit of the wire, from its data", "A", 0.01, 1000)},
            {"smallest_fuse_a": ("Smallest fuse that does not blow in normal use", "A")}, (("fuse_a", ">=", "smallest_fuse_a"), ("fuse_a", "<=", "wire_limit_a"))),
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
        "junction_temperature": Calc("Chip temperature on a heat sink", "T_j = T_a + P·(R_jc + R_cs + R_sa)", calc.junction_temperature, {
            "heat_w": ("Heat in the part", "W", 0.0001, 10_000), "ambient_c": ("Air around the heat sink", "°C", -40, 84), "junction_case_k_per_w": ("Thermal resistance, chip to case", "K/W", 0, 500),
            "case_sink_k_per_w": ("Thermal resistance, case to heat sink", "K/W", 0, 100), "sink_air_k_per_w": ("Thermal resistance, heat sink to air", "K/W", 0, 500),
            "max_junction_c": ("Highest chip temperature allowed", "°C", 85, 250)},
            {"junction_c": ("Chip temperature", "°C"), "rise_k": ("Temperature rise above the air", "K"), "allowed_rise_k": ("Allowed rise", "K")}, (("rise_k", "<=", "allowed_rise_k"),)),
        "charge_time": Calc("Battery charge time", "t = C·missing / (I·η)", calc.charge_time, {
            "capacity_ah": ("Battery capacity", "Ah", 0.001, 10_000), "missing_percent": ("Share to put back", "%", 1, 100), "charge_a": ("Charge current", "A", 0.001, 1000),
            "charge_percent": ("Share of the current that is stored", "%", 10, 100), "max_charge_a": ("Highest charge current the battery allows", "A", 0.001, 1000),
            "available_h": ("Time available", "h", 0.01, 1000)},
            {"charge_h": ("Charge time", "h")}, (("charge_a", "<=", "max_charge_a"), ("charge_h", "<=", "available_h"))),
    },
}

PAPER = "Textbook formulas on paper. This is not a certification, and nothing was simulated, built or tested."
WARNINGS = {
    "electrical_engineer": "These are for low-voltage DC. Mains wiring needs a qualified electrician.",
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
    {"m²": 1, "m2": 1, "cm²": 1e-4, "cm2": 1e-4, "mm²": 1e-6, "mm2": 1e-6}, {"cm³": 1, "cm3": 1, "mm³": 1e-3, "mm3": 1e-3}, {"cm⁴": 1, "cm4": 1, "mm⁴": 1e-4, "mm4": 1e-4},
    {"kg": 1, "kilogram": 1, "kilograms": 1, "kilo": 1, "kilos": 1, "g": 1e-3, "gram": 1e-3, "grams": 1e-3, "tonne": 1e3, "tonnes": 1e3}, {"N": 1, "newton": 1, "newtons": 1, "kN": 1e3},
    {"N·m": 1, "N m": 1, "Nm": 1, "N*m": 1, "N-m": 1, "kg·cm": 0.0980665, "kg cm": 0.0980665, "kg-cm": 0.0980665, "kgcm": 0.0980665, "kgf·cm": 0.0980665},
    {"Pa": 1, "kPa": 1e3, "MPa": 1e6, "N/mm²": 1e6, "N/mm2": 1e6, "GPa": 1e9}, {"%": 1, "percent": 1}, {"kN/m": 1, "N/m": 1e-3},
    {"s": 1, "sec": 1, "second": 1, "seconds": 1, "ms": 1e-3, "millisecond": 1e-3, "milliseconds": 1e-3, "min": 60, "minute": 60, "minutes": 60, "h": 3600, "hr": 3600, "hrs": 3600, "hour": 3600, "hours": 3600},
    {"Ah": 1, "mAh": 1e-3}, {"Wh": 1, "kWh": 1e3}, {"°C": 1, "C": 1, "degC": 1, "degrees C": 1, "degrees Celsius": 1}, {"°": 1, "deg": 1, "degree": 1, "degrees": 1},
    {"L": 1, "l": 1, "litre": 1, "litres": 1, "liter": 1, "liters": 1, "mL": 1e-3, "millilitres": 1e-3, "milliliters": 1e-3}, {"mol/L": 1, "M": 1, "mM": 1e-3, "molar": 1}, {"g/mol": 1},
    {"km/h": 1, "kph": 1, "kmh": 1, "m/s": 3.6, "mph": 1.609344}, {"rpm": 1}, {"fps": 1, "frames per second": 1, "Hz": 1}, {"px": 1, "pixel": 1, "pixels": 1}, {"bit": 1, "bits": 1},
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
        calculations: list[Picked] = Field(max_length=6, description="Only calculations this project needs. Empty if none fits")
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
        text = "Every input was found in your text, so nothing was moved"
    elif flips:
        text = f"The answer {now}, but {then} when assumed inputs move by {SHIFT_PERCENT}%" + (f". Enough on its own: {', '.join(alone)}" if alone else ", several at once")
    else:
        text = f"The answer stays the same when the assumed inputs move by {SHIFT_PERCENT}%, alone or together"
    return {"moved_percent": SHIFT_PERCENT, "flips": flips, "alone": alone, "not_moved": fixed, "text": text}


def _refuse(agent: str, text: str) -> None:
    pattern, reason = REFUSED.get(agent, (None, ""))
    if m := re.search(WEAPONS, text, re.I):
        raise AgentError(f"Dagsmith does not help with weapons or explosives. Found: {m[0]}")
    if pattern and (m := re.search(pattern, text, re.I)):
        raise AgentError(f"This specialist cannot help here. {reason}. Found: {m[0]}")


def calculate(ctx: Context) -> Result:
    """Runs for every discipline in CATALOGUE. ctx.agent says which one."""
    catalogue = CATALOGUE[ctx.agent]
    requirements = ctx.artifacts.get("EngineeringPlan", {}).get("requirements", [])
    texts = [("Your text", f"{ctx.name}\n{ctx.description}"), *((f"Requirement {r['id']}", f"{r['text']}\n{r['acceptance']}") for r in requirements)]
    if ctx.reason:
        texts.append(("Your reason to do it again", ctx.reason))
    # The plan's own words are checked too, but a number in them is not one you stated.
    _refuse(ctx.agent, "\n".join([*(t for _, t in texts), ctx.title, ctx.details, ctx.acceptance]))
    menu = "\n".join(f"- {k}: {c.name}. {c.formula}\n" + "\n".join(f"  - {n}: {label}, {f'in {unit}, ' if unit else ''}{low} to {high}" for n, (label, unit, low, high) in c.inputs.items())
                     for k, c in catalogue.items())
    choice = ctx.ask(choice_schema(ctx.agent), f"{HONESTY} Pick the calculations this project needs from the list and fill in their inputs, in the units shown. Do not calculate anything yourself. "
                     "Mark an input stated only if that number is in the project text. Everything else is assumed, also material values and limits you know. "
                     f"Never help with weapons, making substances or hazardous processes: return no calculations.\n\nCalculations:\n{menu}", ctx.brief())
    if not choice.calculations:
        raise AgentError(f"None of this specialist's calculations fits this project. It can do: {', '.join(c.name.lower() for c in catalogue.values())}")
    touching = getattr(choice, "compatibility", [])
    _refuse(ctx.agent, "\n".join([*(p.about for p in choice.calculations), *(f"{t.material} {t.substance}" for t in touching)]))

    done = []
    for p in choice.calculations:
        c, given = catalogue[p.id], {i.name: i for i in p.inputs}
        values = {n: given[n].value for n in c.inputs}
        rows = []
        for n, (label, unit, _, _) in c.inputs.items():
            source = find_stated(values[n], unit, texts) if given[n].basis == "stated" else ""
            reason = source or given[n].why
            if given[n].basis == "stated" and not source:
                reason = "The model called it stated, but this number is not in your text"
            rows.append({"name": n, "label": label, "value": values[n], "unit": unit, "basis": "stated" if source else "assumed", "source": reason})
        out, checks, verdict = judge(c, values)
        done.append({"id": p.id, "name": c.name, "about": p.about, "formula": c.formula, "inputs": rows,
                     "results": [{"label": label, "value": _short(out[n]), "unit": unit} for n, (label, unit) in c.outputs.items()],
                     "checks": checks, "verdict": verdict, "sensitivity": sensitivity(c, values, [r["name"] for r in rows if r["basis"] == "assumed"])})
        if p.id == "cantilever_beam" and out["deflection_mm"]:
            made = done[-1]["simulation"] = calculix.check_beam(ctx.tool, values, out["deflection_mm"])
            if made["settled"]:  # the bricks can show a bend that the formula leaves out
                checks.append(_against("Bend at the end, by CalculiX", made["deflection_mm"], "<=", c.inputs["allowed_deflection_mm"][0], values["allowed_deflection_mm"], "mm"))
                done[-1]["verdict"] = _worst(checks)
    content = {"calculations": done, "assumptions": [f"{d['name']}: {r['label']} {r['value']:g} {r['unit']}".strip() + f". {r['source']}" for d in done for r in d["inputs"] if r["basis"] == "assumed"],
               "warnings": [WARNINGS[ctx.agent], PAPER], "not_covered": choice.not_covered,
               "open_questions": [f"Does {t.material} resist {t.substance}? Dagsmith does not answer this. Ask the maker of the material" for t in touching]}
    return Result(content, "calculated", {f"documentation/calculations/{ctx.agent}.md": as_text(content)})


def as_text(content: dict) -> str:
    lines = ["# Calculations", "", *(f"- {w}" for w in content["warnings"])]
    for d in content["calculations"]:
        lines += ["", f"## {d['name']}: {d['about']}", "", f"Formula: {d['formula']}", "", *(f"- {r['label']}: {r['value']:g} {r['unit']} ({r['basis']}). {r['source']}" for r in d["inputs"]), "",
                  *(f"- **{r['label']}: {'no solution' if r['value'] is None else format(r['value'], 'g')} {r['unit']}**" for r in d["results"]), "",
                  *(f"- {k['verdict'].upper()}: {k['value']} is {k['is']:g} {k['unit']}, {k['rule']} {k['limit_is']:g} {k['unit']} allowed" for k in d["checks"]), "", d["sensitivity"]["text"] + ".", *(["", f"Second way: {d['simulation']['text']}."] if "simulation" in d else [])]
    for title, key in (("Not covered", "not_covered"), ("Open questions", "open_questions")):
        if content[key]:
            lines += ["", f"## {title}", "", *(f"- {x}" for x in content[key])]
    return "\n".join(lines) + "\n"
