#!/usr/bin/env python3
"""
Builds a verified exercise-to-GIF mapping across all 20 workouts,
downloads unique GIFs locally into gifs/ for 100% offline playback,
emits exercise_gif_map.json, updates workout_db_bundle.js, and
generates a clickable visual audit page (gif_audit.html).
"""
import concurrent.futures
import json
import os
import re
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GIFS_DIR = ROOT / "gifs"
CDN_BASE = "https://cdn.jsdelivr.net/gh/JahelCuadrado/ExerciseGymGifsDB@v1.1.0"
CDN_CATALOG_URL = f"{CDN_BASE}/api/en/exercises.json"
CACHE_CATALOG_PATH = Path("/tmp/cdn_catalog.json")


def normalize_key(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(name or "").lower()).strip("_")


# Explicit, verified 1-to-1 mapping from normalized exercise key -> ExerciseGymGifsDB ID.
# Keys mapped to None have no accurate match in ExerciseGymGifsDB and will cleanly render
# a tailored animated SVG instead of a misleading GIF.
CURATED_EXERCISE_MAP = {
    # --- WARM-UPS & MOBILITY ---
    "jumping_jacks": "cardio/star-jump-male",
    "star_jumps": "cardio/star-jump-male",
    "world_s_greatest_stretch": "hamstrings/world-greatest-stretch",
    "high_knees_march_to_jog": "cardio/short-stride-run",
    "high_knees": "cardio/high-knee-against-wall",
    "bodyweight_squat_to_reach": "glutes/weighted-squat",
    "inchworm_walkouts": "abs/inchworm",
    "inchworm_to_push_up": "abs/inchworm-v-2",
    "glute_bridges": "glutes/low-glute-bridge-on-floor",
    "alternating_cossack_squats": "glutes/weighted-cossack-squats-male",
    "bodyweight_good_mornings": "hamstrings/barbell-good-morning",
    "reverse_lunge_with_overhead_reach": "abs/lunge-with-twist",
    "tempo_bodyweight_squats": "glutes/weighted-squat",
    "air_squats_with_calf_raise": "glutes/weighted-squat",
    "arm_circles_chest_openers": "pectorals/dynamic-chest-stretch-male",
    "band_or_towel_pull_aparts_or_prone_y_t_ws": None,  # SVG fallback (no exact pull-apart in catalog)
    "cat_cow_to_thread_the_needle": None,  # SVG fallback (no cat-cow in catalog)
    "scapular_push_ups": "pectorals/push-up-plus",
    "slow_tempo_incline_push_ups": "pectorals/incline-push-up",
    "alternating_lunge_with_twist": "abs/lunge-with-twist",
    "lateral_shuffle_reach": "cardio/skater-hops",
    "mountain_climbers_controlled": "cardio/mountain-climber",

    # --- COOLDOWN STRETCHES ---
    "standing_quad_stretch": "quads/all-fours-squad-stretch",
    "seated_hamstring_fold": "hamstrings/hamstring-stretch",
    "kneeling_hip_flexor_stretch": "quads/intermediate-hip-flexor-and-quad-stretch",
    "standing_calf_wall_stretch": "calves/calf-push-stretch-with-hands-against-wall",
    "child_s_pose_deep_breathing": None,  # SVG stretch fallback (no child's pose in catalog)
    "figure_4_glute_stretch": "glutes/seated-piriformis-stretch",
    "doorway_or_rack_chest_stretch": "pectorals/chest-and-front-of-shoulder-stretch",
    "overhead_tricep_lat_stretch": "triceps/overhead-triceps-stretch",
    "supine_spinal_twist": "glutes/iron-cross-stretch",
    "supine_diaphragmatic_breathing": None,  # SVG stretch/breathing fallback

    # --- SQUATS, LUNGES & LOWER BODY ---
    "barbell_back_squat": "glutes/barbell-full-squat",
    "barbell_front_squat": "glutes/barbell-front-squat",
    "dumbbell_goblet_squat": "glutes/dumbbell-squat",
    "dumbbell_goblet_squat_tempo_3_1_1": "glutes/dumbbell-squat",
    "dumbbell_goblet_cyclist_squat": "glutes/dumbbell-squat",
    "dumbbell_bulgarian_split_squat": "quads/barbell-single-leg-split-squat",
    "bodyweight_squat_jumps": "glutes/bodyweight-drop-jump-squat",
    "bodyweight_squat_jumps_box_jump_swap": "glutes/jump-squat",
    "fast_feet_to_drop_squat": "glutes/bodyweight-drop-jump-squat",
    "squat_jump_to_180_degree_turn": "glutes/jump-squat-v-2",
    "alternating_jump_lunges": "glutes/lunge-with-jump",
    "alternating_reverse_lunges_dumbbell": "glutes/dumbbell-rear-lunge",
    "dumbbell_reverse_lunges": "glutes/dumbbell-rear-lunge",
    "dumbbell_front_rack_reverse_lunges": "glutes/dumbbell-rear-lunge",
    "dumbbell_goblet_reverse_lunge_to_knee_drive": "glutes/dumbbell-rear-lunge",
    "kettlebell_goblet_reverse_lunge": "glutes/dumbbell-rear-lunge",
    "kettlebell_goblet_curtsy_lunge": "glutes/curtsey-squat",
    "dumbbell_walking_lunges": "glutes/walking-lunge",
    "dumbbell_step_ups": "glutes/dumbbell-step-up",
    "explosive_bench_step_ups": "glutes/dumbbell-step-up",
    "seated_or_standing_calf_raise_heavy_dumbbell": "calves/dumbbell-standing-calf-raise",
    "standing_dumbbell_calf_raises": "calves/dumbbell-standing-calf-raise",

    # --- HINGES, DEADLIFTS, GLUTES & SWINGS ---
    "barbell_conventional_deadlift": "glutes/barbell-deadlift",
    "barbell_trap_bar_or_conventional_deadlift": "glutes/trap-bar-deadlift",
    "barbell_romanian_deadlift": "glutes/barbell-romanian-deadlift",
    "dumbbell_romanian_deadlift": "glutes/dumbbell-romanian-deadlift",
    "single_leg_dumbbell_romanian_deadlift": "glutes/dumbbell-single-leg-deadlift",
    "dumbbell_sumo_deadlift": "glutes/barbell-sumo-deadlift",
    "barbell_glute_bridge_floor": "glutes/barbell-glute-bridge",
    "barbell_hip_thrust": "glutes/barbell-glute-bridge-two-legs-on-bench-male",
    "dumbbell_bench_hip_thrust": "glutes/glute-bridge-two-legs-on-bench-male",
    "kettlebell_swings": "glutes/kettlebell-swing",
    "kettlebell_alternating_swings": "glutes/kettlebell-swing",
    "dumbbell_alternating_swings": "glutes/kettlebell-swing",
    "dumbbell_alternating_snatch": "glutes/dumbbell-one-arm-snatch",
    "dumbbell_ground_to_overhead": "delts/kettlebell-one-arm-snatch",
    "dumbbell_ground_to_overhead_deadball_over_shoulder_swap": "delts/kettlebell-one-arm-snatch",

    # --- CHEST & PUSH-UPS ---
    "barbell_bench_press": "pectorals/barbell-bench-press",
    "barbell_flat_bench_press": "pectorals/barbell-bench-press",
    "dumbbell_flat_bench_press": "pectorals/dumbbell-bench-press",
    "dumbbell_floor_or_bench_press": "pectorals/dumbbell-bench-press",
    "incline_barbell_or_dumbbell_press": "pectorals/dumbbell-incline-bench-press",
    "incline_dumbbell_bench_press": "pectorals/dumbbell-incline-bench-press",
    "incline_dumbbell_chest_press": "pectorals/dumbbell-incline-bench-press",
    "dumbbell_chest_fly": "pectorals/dumbbell-fly",
    "incline_dumbbell_fly": "pectorals/dumbbell-incline-fly",
    "dumbbell_pullover": "pectorals/dumbbell-pullover",
    "push_ups": "pectorals/push-up",
    "push_up_knee_tucks_or_mountain_climber_push_ups": "glutes/push-up-inside-leg-kick",
    "push_up_to_side_plank_rotation": "abs/push-up-to-side-plank",

    # --- BACK, ROWS & PULL-UPS ---
    "barbell_bent_over_row": "upper-back/barbell-bent-over-row",
    "dumbbell_bent_over_row": "upper-back/dumbbell-bent-over-row",
    "dumbbell_bent_over_row_heavy": "upper-back/dumbbell-bent-over-row",
    "chest_supported_incline_dumbbell_row": "upper-back/dumbbell-incline-row",
    "single_arm_dumbbell_bench_row": "upper-back/dumbbell-one-arm-bent-over-row",
    "single_arm_dumbbell_row": "upper-back/dumbbell-one-arm-bent-over-row",
    "dumbbell_renegade_row": "upper-back/kettlebell-alternating-renegade-row",
    "inverted_bodyweight_row_barbell_in_rack": "upper-back/inverted-row",
    "lat_pulldown": "lats/cable-lat-pulldown-full-range-of-motion",
    "lat_pulldown_wide_grip": "lats/cable-pulldown",
    "lat_pulldown_underhand_grip": "lats/cable-underhand-pulldown",
    "pull_ups": "lats/pull-up",
    "pull_ups_chin_over_bar": "lats/chin-up",
    "pull_ups_or_assisted_pull_ups": "lats/assisted-pull-up",
    "pull_ups_or_lat_pulldown": "lats/pull-up",
    "weighted_or_bodyweight_pull_ups": "lats/pull-up",
    "seated_cable_row": "upper-back/cable-seated-row",
    "seated_cable_row_close_neutral_grip": "upper-back/cable-straight-back-seated-row",
    "cable_straight_arm_pulldown": "lats/cable-straight-arm-pulldown",
    "fast_tempo_cable_straight_arm_pulldown": "lats/cable-straight-arm-pulldown",
    "cable_straight_arm_pulldown_fast_tempo": "lats/cable-straight-arm-pulldown",
    "cable_face_pulls": "delts/cable-standing-rear-delt-row-with-rope",

    # --- SHOULDERS & COMPOUND PRESSES ---
    "seated_dumbbell_overhead_press": "delts/dumbbell-seated-shoulder-press",
    "seated_dumbbell_shoulder_press": "delts/dumbbell-seated-shoulder-press",
    "standing_barbell_or_dumbbell_overhead_press": "delts/dumbbell-standing-overhead-press",
    "standing_dumbbell_shoulder_press": "delts/dumbbell-standing-overhead-press",
    "dumbbell_arnold_press": "delts/dumbbell-arnold-press",
    "standing_dumbbell_arnold_press": "delts/dumbbell-arnold-press",
    "dumbbell_push_press": "delts/dumbbell-push-press",
    "standing_dumbbell_push_press": "delts/dumbbell-push-press",
    "dumbbell_thrusters": "delts/barbell-thruster",
    "dumbbell_squat_to_press": "delts/barbell-thruster",
    "dumbbell_squat_to_press_thrusters": "delts/barbell-thruster",
    "dumbbell_lateral_raises": "delts/dumbbell-lateral-raise",
    "cable_single_arm_lateral_raise": "delts/cable-one-arm-lateral-raise",
    "dumbbell_upright_row": "delts/dumbbell-upright-row",

    # --- ARMS (BICEPS & TRICEPS) ---
    "ez_bar_bicep_curl": "biceps/ez-barbell-curl",
    "ez_bar_preacher_or_standing_curl": "biceps/ez-barbell-curl",
    "ez_bar_reverse_or_standard_curl": "biceps/barbell-reverse-curl",
    "dumbbell_hammer_curls": "biceps/dumbbell-hammer-curl",
    "incline_dumbbell_bicep_curl": "biceps/dumbbell-incline-biceps-curl",
    "cable_rope_tricep_pushdown": "triceps/cable-pushdown-with-rope-attachment",
    "cable_straight_bar_tricep_pushdown": "triceps/cable-pushdown",
    "overhead_cable_rope_tricep_extension": "triceps/cable-overhead-triceps-extension-rope-attachment",
    "flat_bench_dumbbell_skull_crushers": "triceps/dumbbell-lying-triceps-extension",

    # --- CORE & ABS ---
    "bicycle_crunches": "abs/band-bicycle-crunch",
    "v_ups": "abs/band-v-up",
    "v_up_to_bicycle_crunch_combo": "abs/band-alternating-v-up",
    "flutter_kicks": "glutes/flutter-kicks",
    "hollow_body_hold_to_flutter_kicks": "glutes/flutter-kicks",
    "dead_bug": "abs/dead-bug",
    "weighted_crunch_dumbbell": "abs/crunch-floor",
    "cable_kneeling_rope_crunch": "abs/cable-kneeling-crunch",
    "hanging_knee_raises": "abs/assisted-hanging-knee-raise",
    "hanging_leg_raises_or_cable_crunch": "abs/arm-slingers-hanging-straight-legs",
    "russian_twists": "abs/russian-twist",
    "russian_twists_weighted_dumbbell": "abs/weighted-russian-twist",
    "ab_wheel_or_barbell_rollouts": "abs/barbell-rollerout",
    "forearm_plank": "abs/weighted-front-plank",
    "side_plank_with_hip_dip": "abs/bodyweight-incline-side-plank",
    "plank_up_downs_commandos": "abs/front-plank-with-twist",
    "plank_jacks": "abs/power-point-plank",
    "cable_pallof_press": "abs/band-horizontal-pallof-press",
    "cable_woodchop_high_to_low": None,  # SVG fallback (no cable woodchop in catalog)
    "cable_woodchop_low_to_high": None,  # SVG fallback
    "dumbbell_high_to_low_woodchops": None,  # SVG fallback
    "explosive_dumbbell_high_to_low_chops": None,  # SVG fallback

    # --- CARDIO, ERGS & CONDITIONING ---
    "rowing_machine_60s_power_piece": None,  # Bespoke animated rowing SVG
    "rowing_machine_escalation": None,
    "rowing_machine_intervals": None,
    "rowing_machine_max_meters": None,
    "rowing_machine_max_output": None,
    "rowing_machine_pyramid_sprints": None,
    "rowing_machine_sprint": None,
    "rowing_machine_steady_power": None,
    "rowing_machine_threshold_pull": None,
    "stationary_bike_climb": "cardio/stationary-bike-run-v-3",
    "stationary_bike_high_cadence_push": "cardio/stationary-bike-run-v-3",
    "stationary_bike_sprint": "cardio/stationary-bike-run-v-3",
    "stationary_bike_sprint_pyramid": "cardio/stationary-bike-run-v-3",
    "stationary_bike_standing_sprint": "cardio/stationary-bike-run-v-3",
    "stationary_bike_tabata_pace_ride": "cardio/stationary-bike-run-v-3",
    "deadmill_incline_treadmill_drive": "cardio/walking-on-incline-treadmill",
    "deadmill_max_incline_treadmill_march": "cardio/walking-on-incline-treadmill",
    "deadmill_max_incline_treadmill_sprint": "cardio/run",
    "deadmill_sprint": "cardio/run",
    "deadmill_sprint_sprint_shuttle_10m": "cardio/run",
    "max_incline_treadmill_power_march": "cardio/walking-on-incline-treadmill",
    "max_incline_treadmill_sprint": "cardio/run",
    "mountain_climbers": "cardio/mountain-climber",
    "cross_body_mountain_climbers": "abs/bridge-mountain-climber-cross-body",
    "mountain_climber_to_plank_jack_4_2": "cardio/mountain-climber",
    "burpees": "cardio/burpee",
    "burpee_broad_jumps": "cardio/burpee",
    "burpee_to_high_knee_sprint_4x": "cardio/burpee",
    "half_burpee_to_tuck_jump": "cardio/jack-burpee",
    "dumbbell_devil_s_press_light_moderate": "cardio/dumbbell-burpee",
    "speed_sprawls": "cardio/burpee",
    "sprawl_to_high_knees": "cardio/burpee",
    "sprawl_to_squat_jump": "cardio/burpee",
    "broad_jumps": "quads/forward-jump",
    "broad_jump_to_backpedal": "quads/forward-jump",
    "broad_jump_to_squat_pulse": "quads/forward-jump",
    "tuck_jumps": "glutes/jump-squat",
    "lateral_skater_hops": "cardio/skater-hops",
    "lateral_bunny_hops": "cardio/astride-jumps-male",
    "lateral_hops_bodyweight": "cardio/astride-jumps-male",
    "bench_hop_lateral_hop_overs": "cardio/astride-jumps-male",
    "heavy_dumbbell_bear_crawl": "cardio/bear-crawl",
    "cable_rope_alternating_slams": None,  # Bespoke SVG fallback
    "cable_tricep_rope_alternating_slams": None,  # Bespoke SVG fallback
    "dumbbell_shadow_boxing": None,  # Bespoke SVG fallback
    "rapid_light_dumbbell_shadow_boxing": None,  # Bespoke SVG fallback
}


def load_cdn_catalog():
    if CACHE_CATALOG_PATH.exists():
        data = json.loads(CACHE_CATALOG_PATH.read_text(encoding="utf-8"))
    else:
        req = urllib.request.Request(CDN_CATALOG_URL, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        CACHE_CATALOG_PATH.write_text(json.dumps(data), encoding="utf-8")
    items = data if isinstance(data, list) else data.get("exercises", [])
    return {item["id"]: item for item in items}


def collect_workout_exercises():
    master = json.loads((ROOT / "master_index.json").read_text(encoding="utf-8"))
    exercises = {}  # key -> { name, usages: [...] }
    for meta in master["workouts"]:
        w = json.loads((ROOT / meta["file"]).read_text(encoding="utf-8"))
        day_label = f"W{meta['week']}·D{meta['day_number']} {meta['f45_template']}"
        for p in w["phases"]:
            if p["phase_id"] in ("warmup", "cooldown"):
                for ex in p["exercises"]:
                    k = normalize_key(ex["name"])
                    entry = exercises.setdefault(k, {"name": ex["name"], "phase": p["phase_id"], "usages": []})
                    if day_label not in entry["usages"]:
                        entry["usages"].append(day_label)
            elif p["phase_id"] == "main_workout":
                for pod in p["pods"]:
                    for st in pod["stations"]:
                        k = normalize_key(st["name"])
                        entry = exercises.setdefault(k, {"name": st["name"], "phase": "main", "usages": []})
                        if day_label not in entry["usages"]:
                            entry["usages"].append(day_label)
    return master, exercises


def download_gif(cdn_id: str, cdn_url: str) -> tuple[str, str, int]:
    slug = cdn_id.replace("/", "__") + ".gif"
    dest = GIFS_DIR / slug
    if dest.exists() and dest.stat().st_size > 4096:
        header = dest.read_bytes()[:6]
        if header in (b"GIF87a", b"GIF89a"):
            return cdn_id, f"gifs/{slug}", dest.stat().st_size

    req = urllib.request.Request(cdn_url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=25) as resp:
        blob = resp.read()
    if blob[:6] not in (b"GIF87a", b"GIF89a"):
        raise ValueError(f"Invalid GIF header for {cdn_id}: {blob[:16]!r}")
    dest.write_bytes(blob)
    return cdn_id, f"gifs/{slug}", len(blob)


def generate_audit_html(exercises, gif_map, cdn_by_id):
    cards_data = []
    for k in sorted(exercises.keys()):
        info = exercises[k]
        m = gif_map[k]
        cards_data.append({
            "key": k,
            "name": info["name"],
            "phase": info["phase"],
            "usages": info["usages"],
            "localFile": m["localFile"],
            "cdnId": m["cdnId"],
            "cdnName": m["cdnName"],
        })

    compact_catalog = [
        {"id": item["id"], "name": item["name"], "eq": item.get("equipment", ""), "url": item.get("gifUrl", f"{CDN_BASE}/{item['file']}")}
        for item in sorted(cdn_by_id.values(), key=lambda x: x["name"])
    ]

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>F45 GIF Visual Audit (195 Exercises)</title>
  <style>
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    body {{
      background: #090D16;
      color: #F8FAFC;
      font-family: Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      padding: 16px;
    }}
    .topbar {{
      position: sticky;
      top: 0;
      z-index: 20;
      background: rgba(9, 13, 22, 0.95);
      backdrop-filter: blur(8px);
      border: 1px solid rgba(255,255,255,0.12);
      border-radius: 14px;
      padding: 14px;
      margin-bottom: 16px;
      display: flex;
      flex-direction: column;
      gap: 10px;
    }}
    .top-row {{
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
    }}
    h1 {{ font-size: 1.15rem; font-weight: 900; }}
    .sub {{ font-size: 0.8rem; color: #94A3B8; margin-top: 2px; }}
    .actions {{ display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }}
    .btn {{
      background: #1E293B;
      color: #F8FAFC;
      border: 1px solid rgba(255,255,255,0.16);
      border-radius: 8px;
      padding: 7px 12px;
      font-size: 0.78rem;
      font-weight: 700;
      cursor: pointer;
    }}
    .btn:hover {{ background: #2A384E; }}
    .btn-primary {{ background: #EF4444; border-color: #EF4444; }}
    .btn-primary:hover {{ background: #DC2626; }}
    .btn-blue {{ background: #2563EB; border-color: #2563EB; }}
    .controls-row {{
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
      align-items: center;
    }}
    .search-input {{
      flex: 1 1 220px;
      background: #0F172A;
      color: #F8FAFC;
      border: 1px solid rgba(255,255,255,0.16);
      border-radius: 8px;
      padding: 7px 11px;
      font-size: 0.82rem;
    }}
    .chip {{
      padding: 6px 11px;
      border-radius: 999px;
      border: 1px solid rgba(255,255,255,0.14);
      background: #1E293B;
      color: #CBD5E1;
      font-size: 0.74rem;
      font-weight: 700;
      cursor: pointer;
    }}
    .chip.active {{ background: #38BDF8; border-color: #38BDF8; color: #090D16; }}
    .grid {{
      display: grid;
      grid-template-columns: repeat(auto-fill, minmax(250px, 1fr));
      gap: 12px;
    }}
    .card {{
      background: #111827;
      border: 2px solid rgba(255,255,255,0.09);
      border-radius: 12px;
      overflow: hidden;
      display: flex;
      flex-direction: column;
      cursor: pointer;
      transition: border-color 0.15s ease, transform 0.1s ease;
    }}
    .card:hover {{ border-color: rgba(255,255,255,0.28); }}
    .card.flagged {{
      border-color: #EF4444;
      background: rgba(239, 68, 68, 0.1);
      box-shadow: 0 0 0 1px rgba(239, 68, 68, 0.4);
    }}
    .media-box {{
      height: 170px;
      background: #F8FAFC;
      display: flex;
      align-items: center;
      justify-content: center;
      position: relative;
      overflow: hidden;
    }}
    .media-box img {{
      width: 100%;
      height: 100%;
      object-fit: contain;
    }}
    .svg-placeholder {{
      color: #334155;
      font-weight: 800;
      font-size: 0.82rem;
      text-align: center;
      padding: 12px;
    }}
    .flag-pill {{
      position: absolute;
      top: 8px;
      right: 8px;
      padding: 3px 8px;
      border-radius: 999px;
      font-size: 0.65rem;
      font-weight: 800;
      background: rgba(15, 23, 42, 0.82);
      color: #F8FAFC;
    }}
    .card.flagged .flag-pill {{ background: #EF4444; color: #FFFFFF; }}
    .phase-pill {{
      position: absolute;
      top: 8px;
      left: 8px;
      padding: 3px 7px;
      border-radius: 999px;
      font-size: 0.62rem;
      font-weight: 800;
      text-transform: uppercase;
      background: rgba(15, 23, 42, 0.78);
      color: #38BDF8;
    }}
    .card-body {{
      padding: 10px 12px;
      display: flex;
      flex-direction: column;
      gap: 5px;
      flex: 1 1 auto;
    }}
    .ex-title {{ font-size: 0.88rem; font-weight: 800; color: #FFFFFF; line-height: 1.25; }}
    .cdn-meta {{ font-size: 0.72rem; color: #94A3B8; }}
    .usages {{ font-size: 0.66rem; color: #64748B; line-height: 1.3; }}
    .card-actions {{
      display: flex;
      gap: 6px;
      margin-top: auto;
      padding-top: 6px;
    }}
    .card-actions .btn {{ flex: 1; padding: 5px 8px; font-size: 0.7rem; }}
    .alt-note {{ font-size: 0.7rem; color: #34D399; font-weight: 700; }}
    /* Alternative Picker Modal */
    .modal {{
      position: fixed;
      inset: 0;
      background: rgba(2,6,23,0.86);
      display: none;
      align-items: center;
      justify-content: center;
      padding: 16px;
      z-index: 50;
    }}
    .modal.open {{ display: flex; }}
    .modal-box {{
      width: 100%;
      max-width: 780px;
      max-height: 88vh;
      background: #0F172A;
      border: 1px solid rgba(255,255,255,0.16);
      border-radius: 14px;
      display: flex;
      flex-direction: column;
      overflow: hidden;
    }}
    .modal-head {{
      padding: 12px 14px;
      background: #111827;
      border-bottom: 1px solid rgba(255,255,255,0.1);
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
    }}
    .modal-body {{
      padding: 12px 14px;
      overflow-y: auto;
      display: grid;
      grid-template-columns: repeat(auto-fill, minmax(170px, 1fr));
      gap: 10px;
    }}
    .cat-item {{
      background: #162033;
      border: 1px solid rgba(255,255,255,0.1);
      border-radius: 10px;
      overflow: hidden;
      cursor: pointer;
      display: flex;
      flex-direction: column;
    }}
    .cat-item:hover {{ border-color: #38BDF8; }}
    .cat-item img {{ width: 100%; height: 110px; object-fit: contain; background: #F8FAFC; }}
    .cat-item-label {{ padding: 6px 8px; font-size: 0.72rem; font-weight: 700; }}
    .toast {{
      position: fixed;
      bottom: 20px;
      left: 50%;
      transform: translateX(-50%);
      background: #10B981;
      color: #090D16;
      font-weight: 800;
      font-size: 0.8rem;
      padding: 8px 16px;
      border-radius: 999px;
      display: none;
      z-index: 80;
    }}
    .toast.show {{ display: block; }}
  </style>
</head>
<body>
  <div class="topbar">
    <div class="top-row">
      <div>
        <h1>F45 GIF Visual Audit (All 195 Exercises)</h1>
        <div class="sub" id="summaryText">Click any exercise card to flag a mismatch, or pick an alternative from the catalog.</div>
      </div>
      <div class="actions">
        <button class="btn btn-blue" id="copyFlaggedBtn">📋 Copy Flagged List (<span id="flaggedCount">0</span>)</button>
        <button class="btn" id="clearFlagsBtn">Clear Flags</button>
      </div>
    </div>
    <div class="controls-row">
      <input class="search-input" id="searchInput" placeholder="Search exercise, workout (e.g. W1·D2), or GIF name..." />
      <button class="chip active" data-filter="all">All (195)</button>
      <button class="chip" data-filter="gif">Offline GIF</button>
      <button class="chip" data-filter="svg">SVG Fallback</button>
      <button class="chip" data-filter="flagged">Flagged Only</button>
    </div>
  </div>

  <div class="grid" id="grid"></div>

  <div class="modal" id="altModal">
    <div class="modal-box">
      <div class="modal-head">
        <div>
          <div style="font-weight:800;" id="altModalTitle">Find Alternative GIF</div>
          <div style="font-size:0.74rem;color:#94A3B8;">Click a catalog GIF to suggest it as replacement (or mark SVG).</div>
        </div>
        <div style="display:flex;gap:8px;">
          <button class="btn" id="markSvgBtn">Use SVG Instead</button>
          <button class="btn" id="closeAltModal">✕</button>
        </div>
      </div>
      <div style="padding:10px 14px;border-bottom:1px solid rgba(255,255,255,0.08);">
        <input class="search-input" id="altSearchInput" style="width:100%;" placeholder="Search 1,323 catalog exercises (e.g. squat, lunge, row, plank)..." />
      </div>
      <div class="modal-body" id="altResults"></div>
    </div>
  </div>

  <div class="toast" id="toast"></div>

  <script>
    const EXERCISES = {json.dumps(cards_data)};
    const CATALOG = {json.dumps(compact_catalog)};

    let filter = "all";
    let search = "";
    let activeAltKey = null;

    const flagged = new Map(Object.entries(JSON.parse(localStorage.getItem("f45_gif_audit_flags") || "{{}}")));

    function saveFlags() {{
      localStorage.setItem("f45_gif_audit_flags", JSON.stringify(Object.fromEntries(flagged)));
      document.getElementById("flaggedCount").textContent = flagged.size;
    }}

    function showToast(msg) {{
      const t = document.getElementById("toast");
      t.textContent = msg;
      t.classList.add("show");
      setTimeout(() => t.classList.remove("show"), 2200);
    }}

    function esc(s) {{
      return String(s || "").replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;");
    }}

    function render() {{
      const grid = document.getElementById("grid");
      const q = search.trim().toLowerCase();
      const filtered = EXERCISES.filter(ex => {{
        if (filter === "gif" && !ex.localFile) return false;
        if (filter === "svg" && ex.localFile) return false;
        if (filter === "flagged" && !flagged.has(ex.key)) return false;
        if (q) {{
          const hay = (ex.name + " " + ex.key + " " + (ex.cdnName || "") + " " + ex.usages.join(" ")).toLowerCase();
          if (!hay.includes(q)) return false;
        }}
        return true;
      }});

      grid.innerHTML = filtered.map(ex => {{
        const flagInfo = flagged.get(ex.key);
        const isFlagged = Boolean(flagInfo);
        const altLabel = flagInfo && flagInfo.altId ? `Suggested: ${{flagInfo.altId}}` : "";
        return `
          <div class="card ${{isFlagged ? "flagged" : ""}}" data-key="${{esc(ex.key)}}">
            <div class="media-box">
              <span class="phase-pill">${{esc(ex.phase)}}</span>
              <span class="flag-pill">${{isFlagged ? "🚩 FLAGGED" : (ex.localFile ? "OFFLINE GIF" : "SVG")}}</span>
              ${{ex.localFile
                ? `<img src="${{esc(ex.localFile)}}" loading="lazy" alt="${{esc(ex.name)}}" />`
                : `<div class="svg-placeholder">Animated SVG Fallback<br/>(No GIF mapped)</div>`
              }}
            </div>
            <div class="card-body">
              <div class="ex-title">${{esc(ex.name)}}</div>
              <div class="cdn-meta">${{ex.cdnName ? `GIF: ${{esc(ex.cdnName)}} (${{esc(ex.cdnId)}})` : "Using tailored animated SVG"}}</div>
              <div class="usages">Used in: ${{esc(ex.usages.join(", "))}}</div>
              ${{altLabel ? `<div class="alt-note">${{esc(altLabel)}}</div>` : ""}}
              <div class="card-actions">
                <button class="btn ${{isFlagged ? "btn-primary" : ""}}" data-action="flag">${{isFlagged ? "Unflag" : "🚩 Flag Mismatch"}}</button>
                <button class="btn" data-action="alt">🔍 Pick Alt</button>
              </div>
            </div>
          </div>
        `;
      }}).join("");

      grid.querySelectorAll(".card").forEach(card => {{
        const key = card.dataset.key;
        card.addEventListener("click", (e) => {{
          const btn = e.target.closest("button");
          if (btn && btn.dataset.action === "alt") {{
            e.stopPropagation();
            openAltPicker(key);
            return;
          }}
          if (flagged.has(key)) flagged.delete(key);
          else flagged.set(key, {{ name: EXERCISES.find(x => x.key === key).name, currentCdnId: EXERCISES.find(x => x.key === key).cdnId, altId: null }});
          saveFlags();
          render();
        }});
      }});

      const gifCount = EXERCISES.filter(x => x.localFile).length;
      document.getElementById("summaryText").textContent =
        `Showing ${{filtered.length}} of ${{EXERCISES.length}} exercises (${{gifCount}} offline GIFs, ${{EXERCISES.length - gifCount}} SVG fallbacks). Click any card to flag mismatches.`;
      saveFlags();
    }}

    function openAltPicker(key) {{
      activeAltKey = key;
      const ex = EXERCISES.find(x => x.key === key);
      document.getElementById("altModalTitle").textContent = `Alternative for: ${{ex.name}}`;
      const input = document.getElementById("altSearchInput");
      input.value = ex.name.split(" ").slice(0, 2).join(" ");
      renderAltResults();
      document.getElementById("altModal").classList.add("open");
    }}

    function renderAltResults() {{
      const q = document.getElementById("altSearchInput").value.trim().toLowerCase();
      const words = q.split(/\\s+/).filter(Boolean);
      const matches = CATALOG.filter(item => {{
        const hay = (item.name + " " + item.id + " " + item.eq).toLowerCase();
        return words.every(w => hay.includes(w));
      }}).slice(0, 36);

      const box = document.getElementById("altResults");
      box.innerHTML = matches.map(m => `
        <div class="cat-item" data-id="${{esc(m.id)}}">
          <img src="${{esc(m.url)}}" loading="lazy" alt="${{esc(m.name)}}" />
          <div class="cat-item-label">${{esc(m.name)}}<div style="color:#64748B;font-size:0.65rem;">${{esc(m.id)}}</div></div>
        </div>
      `).join("") || `<div style="color:#94A3B8;padding:12px;">No matches found. Try fewer keywords.</div>`;

      box.querySelectorAll(".cat-item").forEach(el => {{
        el.addEventListener("click", () => {{
          const ex = EXERCISES.find(x => x.key === activeAltKey);
          flagged.set(activeAltKey, {{ name: ex.name, currentCdnId: ex.cdnId, altId: el.dataset.id }});
          saveFlags();
          document.getElementById("altModal").classList.remove("open");
          render();
          showToast(`Flagged ${{ex.name}} → ${{el.dataset.id}}`);
        }});
      }});
    }}

    document.getElementById("altSearchInput").addEventListener("input", renderAltResults);
    document.getElementById("closeAltModal").addEventListener("click", () => document.getElementById("altModal").classList.remove("open"));
    document.getElementById("markSvgBtn").addEventListener("click", () => {{
      const ex = EXERCISES.find(x => x.key === activeAltKey);
      flagged.set(activeAltKey, {{ name: ex.name, currentCdnId: ex.cdnId, altId: "USE_SVG" }});
      saveFlags();
      document.getElementById("altModal").classList.remove("open");
      render();
      showToast(`Flagged ${{ex.name}} → Use SVG`);
    }});

    document.getElementById("searchInput").addEventListener("input", (e) => {{ search = e.target.value; render(); }});
    document.querySelectorAll(".chip").forEach(c => {{
      c.addEventListener("click", () => {{
        document.querySelectorAll(".chip").forEach(x => x.classList.remove("active"));
        c.classList.add("active");
        filter = c.dataset.filter;
        render();
      }});
    }});

    document.getElementById("clearFlagsBtn").addEventListener("click", () => {{
      flagged.clear();
      saveFlags();
      render();
    }});

    document.getElementById("copyFlaggedBtn").addEventListener("click", async () => {{
      if (flagged.size === 0) {{
        showToast("No exercises flagged yet!");
        return;
      }}
      const lines = Array.from(flagged.entries()).map(([key, v]) => {{
        const alt = v.altId ? ` -> suggested: ${{v.altId}}` : "";
        return `- ${{v.name}} (${{key}} | current: ${{v.currentCdnId || "SVG"}})${{alt}}`;
      }});
      const text = "Flagged GIF mismatches:\\n" + lines.join("\\n");
      try {{
        await navigator.clipboard.writeText(text);
        showToast(`Copied ${{flagged.size}} flagged items to clipboard!`);
      }} catch (err) {{
        prompt("Copy flagged items:", text);
      }}
    }});

    render();
  </script>
</body>
</html>
"""
    (ROOT / "gif_audit.html").write_text(html, encoding="utf-8")


def main():
    GIFS_DIR.mkdir(exist_ok=True)
    cdn_by_id = load_cdn_catalog()
    master, exercises = collect_workout_exercises()

    # Ensure 100% coverage and validate all non-null CDN IDs exist in catalog
    missing_keys = [k for k in exercises if k not in CURATED_EXERCISE_MAP]
    if missing_keys:
        raise RuntimeError(f"Unmapped exercise keys: {missing_keys}")

    bad_ids = [
        (k, cid) for k, cid in CURATED_EXERCISE_MAP.items()
        if cid is not None and cid not in cdn_by_id
    ]
    if bad_ids:
        raise RuntimeError(f"Invalid CDN IDs not in catalog: {bad_ids}")

    # Collect unique GIF downloads needed
    unique_cdn_ids = sorted({
        CURATED_EXERCISE_MAP[k]
        for k in exercises
        if CURATED_EXERCISE_MAP[k] is not None
    })
    print(f"Exercises: {len(exercises)} | Mapped to GIF: {sum(1 for k in exercises if CURATED_EXERCISE_MAP[k])} | Unique GIF files to download: {len(unique_cdn_ids)}")

    local_paths = {}
    total_bytes = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        futs = [
            pool.submit(
                download_gif,
                cid,
                cdn_by_id[cid].get("gifUrl") or f"{CDN_BASE}/{cdn_by_id[cid]['file']}"
            )
            for cid in unique_cdn_ids
        ]
        for fut in concurrent.futures.as_completed(futs):
            cid, rel_path, sz = fut.result()
            local_paths[cid] = rel_path
            total_bytes += sz

    print(f"Downloaded/verified {len(local_paths)} GIFs ({total_bytes / (1024 * 1024):.1f} MB)")

    # Build exercise_gif_map.json
    gif_map = {}
    for k in sorted(exercises.keys()):
        cid = CURATED_EXERCISE_MAP[k]
        if cid:
            item = cdn_by_id[cid]
            gif_map[k] = {
                "localFile": local_paths[cid],
                "cdnId": cid,
                "cdnName": item["name"],
                "cdnUrl": item.get("gifUrl") or f"{CDN_BASE}/{item['file']}"
            }
        else:
            gif_map[k] = {
                "localFile": None,
                "cdnId": None,
                "cdnName": None,
                "cdnUrl": None
            }

    (ROOT / "exercise_gif_map.json").write_text(
        json.dumps(gif_map, indent=2), encoding="utf-8"
    )

    # Rebuild workout_db_bundle.js including exercise_gif_map
    templates = json.loads((ROOT / "templates.json").read_text(encoding="utf-8"))
    game_systems = json.loads((ROOT / "game_systems_schema.json").read_text(encoding="utf-8"))
    workouts = {}
    for item in master["workouts"]:
        workouts[item["workout_id"]] = json.loads((ROOT / item["file"]).read_text(encoding="utf-8"))

    bundle = {
        "master_index": master,
        "templates": templates,
        "game_systems_schema": game_systems,
        "workouts": workouts,
        "exercise_gif_map": gif_map,
    }
    (ROOT / "workout_db_bundle.js").write_text(
        "/* Auto-generated offline fallback bundle for file:// access */\n"
        f"window.F45_WORKOUT_DB = {json.dumps(bundle, separators=(',', ':'))};\n",
        encoding="utf-8",
    )

    generate_audit_html(exercises, gif_map, cdn_by_id)
    print("Generated exercise_gif_map.json, updated workout_db_bundle.js, and created gif_audit.html")


if __name__ == "__main__":
    main()
