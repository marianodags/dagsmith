"""Textbook formulas as pure functions. Units are in the names. Material values and limits are always inputs."""
from math import acos, atan, atan2, cos, degrees, hypot, pi, radians, sin

G = 9.80665  # standard gravity, m/s2


# --- electrical ---

def cable_voltage_drop(supply_v, current_a, length_m, area_mm2, resistivity_ohm_mm2_per_m, max_drop_percent):
    drop = current_a * resistivity_ohm_mm2_per_m * 2 * length_m / area_mm2
    return {"drop_v": drop, "drop_percent": 100 * drop / supply_v}


def wire_current(load_w, supply_v, wire_limit_a):
    return {"current_a": load_w / supply_v}


def fuse_size(load_a, headroom_factor, fuse_a, wire_limit_a):
    return {"smallest_fuse_a": load_a * headroom_factor}


def led_resistor(supply_v, forward_v, resistor_ohm, led_limit_ma, resistor_rating_w):
    amps = (supply_v - forward_v) / resistor_ohm
    return {"current_ma": 1000 * amps, "resistor_w": amps**2 * resistor_ohm}


def relay_coil(coil_v, coil_ohm, driver_limit_ma):
    return {"coil_ma": 1000 * coil_v / coil_ohm, "coil_w": coil_v**2 / coil_ohm}


# --- mechanical ---

def cantilever_beam(load_n, length_mm, width_mm, height_mm, modulus_gpa, allowed_stress_mpa, allowed_deflection_mm):
    inertia_mm4 = width_mm * height_mm**3 / 12
    return {"stress_mpa": load_n * length_mm * (height_mm / 2) / inertia_mm4,
            "deflection_mm": load_n * length_mm**3 / (3 * modulus_gpa * 1000 * inertia_mm4)}


def shaft_torsion(torque_nm, diameter_mm, allowed_shear_mpa):
    return {"shear_mpa": 16 * torque_nm * 1000 / (pi * diameter_mm**3)}


def bolt_shear(load_n, bolts, diameter_mm, allowed_shear_mpa):
    return {"shear_mpa": load_n / (bolts * pi * diameter_mm**2 / 4)}


def gear_pair(driver_teeth, driven_teeth, motor_torque_nm, motor_rpm, efficiency_percent, needed_torque_nm, needed_rpm):
    ratio = driven_teeth / driver_teeth
    return {"ratio": ratio, "output_torque_nm": motor_torque_nm * ratio * efficiency_percent / 100, "output_rpm": motor_rpm / ratio}


# --- robotics ---

def arm_forward(link1_m, link2_m, shoulder_deg, elbow_deg, allowed_radius_m):
    a, b = radians(shoulder_deg), radians(shoulder_deg + elbow_deg)
    x, y = link1_m * cos(a) + link2_m * cos(b), link1_m * sin(a) + link2_m * sin(b)
    return {"x_m": x, "y_m": y, "radius_m": hypot(x, y)}


def arm_inverse(link1_m, link2_m, x_m, y_m):
    """One of the two solutions. The angles are None when the arm cannot get there."""
    reach, most, least = hypot(x_m, y_m), link1_m + link2_m, abs(link1_m - link2_m)
    out = {"reach_m": reach, "max_reach_m": most, "min_reach_m": least, "shoulder_deg": None, "elbow_deg": None}
    if least - 1e-9 <= reach <= most + 1e-9:
        elbow = acos(max(-1, min(1, (reach**2 - link1_m**2 - link2_m**2) / (2 * link1_m * link2_m))))
        out["elbow_deg"] = degrees(elbow)
        out["shoulder_deg"] = degrees(atan2(y_m, x_m) - atan2(link2_m * sin(elbow), link1_m + link2_m * cos(elbow)))
    return out


def arm_static_torque(link1_m, link2_m, link1_kg, link2_kg, payload_kg, shoulder_limit_nm, elbow_limit_nm):
    """Arm stretched out level, the worst case at rest. Each link's weight acts at its middle."""
    return {"shoulder_nm": G * (link1_kg * link1_m / 2 + link2_kg * (link1_m + link2_m / 2) + payload_kg * (link1_m + link2_m)),
            "elbow_nm": G * (link2_kg * link2_m / 2 + payload_kg * link2_m)}


def servo_margin(load_kg, arm_m, stall_torque_nm, usable_percent):
    return {"needed_nm": load_kg * G * arm_m, "usable_nm": stall_torque_nm * usable_percent / 100}


# --- vision ---

def lens_view(sensor_width_mm, focal_length_mm, distance_m, needed_width_m):
    return {"angle_deg": degrees(2 * atan(sensor_width_mm / (2 * focal_length_mm))), "view_width_m": distance_m * sensor_width_mm / focal_length_mm}


def pixels_on_target(target_width_m, sensor_width_mm, focal_length_mm, distance_m, image_width_px, needed_px):
    return {"target_px": image_width_px * target_width_m * focal_length_mm / (distance_m * sensor_width_mm)}


def latency_budget(exposure_ms, transfer_ms, inference_ms, output_ms, budget_ms):
    return {"total_ms": exposure_ms + transfer_ms + inference_ms + output_ms}


def frame_bandwidth(image_width_px, image_height_px, bits_per_pixel, frames_per_s, link_mbit_per_s):
    return {"stream_mbit_per_s": image_width_px * image_height_px * bits_per_pixel * frames_per_s / 1e6}


# --- civil ---

def _beam(moment_knm, deflection_m, span_m, section_modulus_cm3, span_ratio):
    return {"moment_knm": moment_knm, "stress_mpa": 1000 * moment_knm / section_modulus_cm3, "deflection_mm": 1000 * deflection_m,
            "allowed_deflection_mm": 1000 * span_m / span_ratio}


def beam_uniform_load(load_kn_per_m, span_m, section_modulus_cm3, inertia_cm4, modulus_gpa, allowed_stress_mpa, span_ratio):
    ei_knm2 = modulus_gpa * 1e6 * inertia_cm4 * 1e-8
    return {"support_kn": load_kn_per_m * span_m / 2,
            **_beam(load_kn_per_m * span_m**2 / 8, 5 * load_kn_per_m * span_m**4 / (384 * ei_knm2), span_m, section_modulus_cm3, span_ratio)}


def beam_centre_load(load_kn, span_m, section_modulus_cm3, inertia_cm4, modulus_gpa, allowed_stress_mpa, span_ratio):
    ei_knm2 = modulus_gpa * 1e6 * inertia_cm4 * 1e-8
    return {"support_kn": load_kn / 2, **_beam(load_kn * span_m / 4, load_kn * span_m**3 / (48 * ei_knm2), span_m, section_modulus_cm3, span_ratio)}


def bearing_pressure(load_kn, width_m, length_m, allowed_kpa):
    return {"pressure_kpa": load_kn / (width_m * length_m)}


# --- chemical ---

def dilution(stock_mol_per_l, final_mol_per_l, final_volume_ml, stock_available_ml):
    stock = final_mol_per_l * final_volume_ml / stock_mol_per_l
    return {"stock_needed_ml": stock, "solvent_ml": final_volume_ml - stock}


def molarity(mass_g, molar_mass_g_per_mol, volume_ml, solubility_mol_per_l):
    return {"concentration_mol_per_l": mass_g / molar_mass_g_per_mol / (volume_ml / 1000)}


# --- vehicle ---

def road_force(mass_kg, speed_kmh, slope_percent, rolling_coefficient, drag_coefficient, frontal_area_m2, air_density_kg_per_m3, drive_force_n):
    angle, speed = atan(slope_percent / 100), speed_kmh / 3.6
    rolling, slope = rolling_coefficient * mass_kg * G * cos(angle), mass_kg * G * sin(angle)
    drag = 0.5 * air_density_kg_per_m3 * drag_coefficient * frontal_area_m2 * speed**2
    return {"rolling_n": rolling, "drag_n": drag, "slope_n": slope, "total_n": rolling + drag + slope}


def traction_power(mass_kg, speed_kmh, slope_percent, rolling_coefficient, drag_coefficient, frontal_area_m2, air_density_kg_per_m3, efficiency_percent, motor_w):
    total = road_force(mass_kg, speed_kmh, slope_percent, rolling_coefficient, drag_coefficient, frontal_area_m2, air_density_kg_per_m3, 0)["total_n"]
    return {"total_n": total, "power_w": total * speed_kmh / 3.6 / (efficiency_percent / 100)}


def stopping_distance(speed_kmh, reaction_s, friction_coefficient, clear_distance_m):
    speed = speed_kmh / 3.6
    reaction, braking = speed * reaction_s, speed**2 / (2 * friction_coefficient * G)
    return {"reaction_m": reaction, "braking_m": braking, "stopping_m": reaction + braking}


# --- energy ---

def battery_runtime(capacity_ah, battery_v, usable_percent, efficiency_percent, load_w, needed_h):
    energy = capacity_ah * battery_v * usable_percent / 100 * efficiency_percent / 100
    return {"usable_wh": energy, "runtime_h": energy / load_w}


def solar_yield(panel_w, sun_hours_h, system_percent, daily_use_wh):
    return {"daily_yield_wh": panel_w * sun_hours_h * system_percent / 100}


def junction_temperature(heat_w, ambient_c, junction_case_k_per_w, case_sink_k_per_w, sink_air_k_per_w, max_junction_c):
    rise = heat_w * (junction_case_k_per_w + case_sink_k_per_w + sink_air_k_per_w)
    return {"rise_k": rise, "allowed_rise_k": max_junction_c - ambient_c, "junction_c": ambient_c + rise}


def charge_time(capacity_ah, missing_percent, charge_a, charge_percent, max_charge_a, available_h):
    return {"charge_h": capacity_ah * missing_percent / 100 / (charge_a * charge_percent / 100)}
