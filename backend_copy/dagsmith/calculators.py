"""Textbook formulas as pure functions. Units are in the names. Material values and limits are always inputs."""
from math import acos, atan, atan2, cos, degrees, exp, hypot, pi, radians, sin, sqrt

G = 9.80665  # standard gravity, m/s2


# --- electrical ---

def cable_voltage_drop(supply_v, current_a, length_m, area_mm2, resistivity_ohm_mm2_per_m, max_drop_percent):
    ohm = resistivity_ohm_mm2_per_m * 2 * length_m / area_mm2
    return {"resistance_mohm": 1000 * ohm, "drop_v": current_a * ohm, "drop_percent": 100 * current_a * ohm / supply_v, "heat_w": current_a**2 * ohm}


def wire_current(load_w, supply_v, wire_limit_a):
    return {"current_a": load_w / supply_v}


def wire_heat(current_a, rated_a, rated_rise_k, ambient_c, insulation_c):
    rise = rated_rise_k * (current_a / rated_a) ** 2
    return {"rise_k": rise, "allowed_rise_k": insulation_c - ambient_c, "wire_c": ambient_c + rise}


def fuse_size(load_a, headroom_factor, start_a, start_factor, fuse_a, wire_limit_a):
    """Three limits at once, because the normal current alone never picks a fuse."""
    return {"smallest_fuse_a": load_a * headroom_factor, "smallest_for_start_a": start_a / start_factor}


def fuse_pair(near_supply_a, near_load_a, needed_ratio):
    return {"ratio": near_supply_a / near_load_a}


def motor_start(rated_v, stall_a, supply_v, series_ohm, limit_a, part_a):
    """A motor that stands still is only a resistor, so it starts with its blocked current."""
    winding = rated_v / stall_a
    start = supply_v / (winding + series_ohm)
    return {"winding_ohm": winding, "start_a": start, "limited_a": min(start, limit_a)}


def connector_pin(load_a, pins, headroom_factor, pin_a, supply_v, rated_v):
    return {"smallest_pin_a": headroom_factor * load_a / pins}


def rail_budget(rail_v, steady_a, extra_a, headroom_factor, source_a):
    worst = steady_a + extra_a
    return {"worst_a": worst, "worst_w": worst * rail_v, "smallest_source_a": worst * headroom_factor}


def switch_contact(load_a, headroom_factor, contact_a):
    return {"smallest_contact_a": load_a * headroom_factor}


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


def _bar(moment_nmm, shear_n, deflection_mm, width_mm, height_mm):
    return {"stress_mpa": 6 * moment_nmm / (width_mm * height_mm**2), "shear_mpa": 1.5 * shear_n / (width_mm * height_mm), "deflection_mm": deflection_mm}


def bar_two_supports(load_n, load_n_per_m, length_mm, width_mm, height_mm, modulus_gpa, allowed_stress_mpa, allowed_shear_mpa, allowed_deflection_mm):
    """Both loads are worked out alone and added up. That is right as long as the bar bends little."""
    per_mm, ei = load_n_per_m / 1000, modulus_gpa * 1000 * width_mm * height_mm**3 / 12
    return _bar(load_n * length_mm / 4 + per_mm * length_mm**2 / 8, (load_n + per_mm * length_mm) / 2,
                load_n * length_mm**3 / (48 * ei) + 5 * per_mm * length_mm**4 / (384 * ei), width_mm, height_mm)


def bar_one_end(load_n, load_n_per_m, length_mm, width_mm, height_mm, modulus_gpa, allowed_stress_mpa, allowed_shear_mpa, allowed_deflection_mm):
    per_mm, ei = load_n_per_m / 1000, modulus_gpa * 1000 * width_mm * height_mm**3 / 12
    return _bar(load_n * length_mm + per_mm * length_mm**2 / 2, load_n + per_mm * length_mm,
                load_n * length_mm**3 / (3 * ei) + per_mm * length_mm**4 / (8 * ei), width_mm, height_mm)


def shaft_combined(torque_nm, load_n, span_mm, load_at_mm, diameter_mm, yield_mpa, modulus_gpa, needed_safety, allowed_deflection_mm):
    """Bending and torsion together, by von Mises. The equivalent torque alone would give the same greatest shear stress."""
    rest = span_mm - load_at_mm
    moment = load_n * load_at_mm * rest / span_mm / 1000
    bending, shear = 32000 * moment / (pi * diameter_mm**3), 16000 * torque_nm / (pi * diameter_mm**3)
    mises = sqrt(bending**2 + 3 * shear**2)
    return {"bearing_a_n": load_n * rest / span_mm, "bearing_b_n": load_n * load_at_mm / span_mm, "moment_nm": moment, "bending_mpa": bending, "shear_mpa": shear, "equivalent_nm": hypot(moment, torque_nm),
            "mises_mpa": mises, "safety": yield_mpa / mises, "deflection_mm": load_n * (load_at_mm * rest) ** 2 / (3 * modulus_gpa * 1000 * pi * diameter_mm**4 / 64 * span_mm)}


def bearing_life(rating_n, load_n, exponent, speed_rpm, needed_h):
    millions = (rating_n / load_n) ** exponent
    return {"life_million": millions, "life_h": millions * 1e6 / (60 * speed_rpm)}


def bolt_shear(load_n, bolts, diameter_mm, allowed_shear_mpa):
    return {"shear_mpa": load_n / (bolts * pi * diameter_mm**2 / 4)}


def gear_pair(driver_teeth, driven_teeth, motor_torque_nm, motor_rpm, efficiency_percent, needed_torque_nm, needed_rpm):
    ratio = driven_teeth / driver_teeth
    return {"ratio": ratio, "output_torque_nm": motor_torque_nm * ratio * efficiency_percent / 100, "output_rpm": motor_rpm / ratio}


def belt_drive(roller_mm, speed_mm_s, mass_kg, friction, reserve_factor, motor_rpm, motor_torque_nm, braking_mm_s2, max_stop_mm):
    pull = mass_kg * G * friction
    return {"roller_rpm": 60 * speed_mm_s / (pi * roller_mm), "smallest_roller_mm": 60 * speed_mm_s / (pi * motor_rpm), "pull_n": pull, "torque_nm": reserve_factor * pull * roller_mm / 2000, "power_w": reserve_factor * pull * speed_mm_s / 1000,
            "stop_mm": speed_mm_s**2 / (2 * braking_mm_s2)}


def conveyor_flow(speed_mm_s, roller_mm, length_mm, object_mm, spacing_mm, pause_s, min_gap_mm, needed_per_min):
    return {"roller_rpm": 60 * speed_mm_s / (pi * roller_mm), "travel_s": length_mm / speed_mm_s, "gap_mm": spacing_mm - object_mm, "per_min": 60 / (spacing_mm / speed_mm_s + pause_s)}


def belt_tension(pull_n, reserve_factor, grip_friction, wrap_deg, slack_n):
    """Euler and Eytelwein: at the edge of slipping, tight side / slack side = e^(friction x wrap)."""
    pull, wrap = pull_n * reserve_factor, radians(wrap_deg)
    ratio, tight = exp(grip_friction * wrap), slack_n + pull
    return {"grip_ratio": ratio, "needed_slack_n": pull / (ratio - 1), "tight_n": tight, "roller_load_n": sqrt(max(0, tight**2 + slack_n**2 - 2 * tight * slack_n * cos(wrap)))}


def belt_start(mass_kg, friction, breakaway_factor, speedup_mm_s2, roller_mm, roller_kg, rollers, motor_nm):
    """A solid roller resists like half its mass on the belt."""
    rub, speedup = mass_kg * G * friction * breakaway_factor, (mass_kg + rollers * roller_kg / 2) * speedup_mm_s2 / 1000
    return {"friction_n": rub, "inertia_n": speedup, "start_nm": (rub + speedup) * roller_mm / 2000}


def chute_slide(angle_deg, friction, length_mm, entry_mm_s, max_exit_mm_s, width_mm, object_mm, min_clearance_mm):
    """No time means that the object stops on the chute."""
    speedup = 1000 * G * (sin(radians(angle_deg)) - friction * cos(radians(angle_deg)))
    leave = sqrt(max(0, entry_mm_s**2 + 2 * speedup * length_mm))
    return {"friction_angle_deg": degrees(atan(friction)), "speedup_mm_s2": speedup, "exit_mm_s": leave, "slide_s": 2 * length_mm / (entry_mm_s + leave) if leave else None, "clearance_mm": width_mm - object_mm}


def dc_motor(free_rpm, stall_nm, free_a, stall_a, supply_percent, load_nm, gear_ratio, efficiency_percent, usable_nm, needed_rpm):
    """The straight line from free speed to blocked. Less voltage moves the whole line down."""
    share, torque = supply_percent / 100, load_nm / (gear_ratio * efficiency_percent / 100)
    rpm = max(0, free_rpm * (share - torque / stall_nm)) / gear_ratio
    return {"motor_nm": torque, "stall_now_nm": stall_nm * share, "output_rpm": rpm, "current_a": min(stall_a * share, free_a + (stall_a - free_a) * torque / stall_nm), "output_w": load_nm * rpm * 2 * pi / 60}


def spin_up(load_kg_cm2, rotor_kg_cm2, gear_ratio, efficiency_percent, motor_nm, load_nm, target_rpm, allowed_ms):
    total, speed = (load_kg_cm2 + rotor_kg_cm2 * gear_ratio**2) / 10_000, target_rpm * 2 * pi / 60
    given = motor_nm * gear_ratio * efficiency_percent / 100
    return {"reflected_kg_cm2": load_kg_cm2 / gear_ratio**2, "available_nm": given, "needed_nm": load_nm + total * speed / (allowed_ms / 1000),
            "spin_ms": 1000 * total * speed / (given - load_nm) if given > load_nm else None}


def swing_arm(arm_kg, arm_mm, load_kg, travel_deg, speed_deg_s, speedup_ms, reserve_factor, servo_torque_nm, max_turn_ms):
    """A thin, even arm around its end, with the load at its tip. It speeds up and slows down evenly."""
    inertia = (arm_kg / 3 + load_kg) * (arm_mm / 1000) ** 2
    return {"turn_ms": 1000 * travel_deg / speed_deg_s + speedup_ms, "torque_nm": reserve_factor * inertia * radians(speed_deg_s) / (speedup_ms / 1000)}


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
