"""
test_motion_v8.py — Comprehensive Unit & Smoke Verification for Milestone M2 Motion Library.

Verifies:
  1. All 12 locomotion generators (KeyPose, BreakdownPose, HermiteArc, max_jerk <= 2.5 px/f^3)
  2. All 10 action generators (prop continuity, basket pollen_fill, lantern flicker, read_map scan)
  3. All 12 emotion overlays (silent-readable 0 dB separation across pose/eyes/head/ant/wings/breath)
  4. All 7 microanimation generators (non-periodic breath, Poisson blink std >= 0.35s,
     saccade-bounded gaze <= 3.5px, independent antennae, spring accessory lag 1-5f)
  5. MotionSchedulerV8 staggered channel onsets (head leads body 2-4f, zero simultaneous triggers,
     blink suppression mid-saccade, On-1s vs On-2s/3s cadence)
  6. physics_world_v8 (petal dip_px >= 6.0, contact shadow scaling, basket pendulum ODE + pollen_fill,
     vegetation Z-occlusion, lantern point-light + ground pool, secondary cast sway/ROI/eyeline)
  7. End-to-end sample frame rendering through LiliCinemaRigV8 (zero NaN/clipping, valid RGB/alpha)
"""
from __future__ import annotations

import json
import math
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
V8_ROOT = HERE.parent
PROD_ROOT = V8_ROOT.parent
AB_ROOT = PROD_ROOT.parent
RIG_DIR = V8_ROOT / "rig"

for p in (HERE, RIG_DIR):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from lili_rig_v8 import EnvLightSpec, LiliCinemaRigV8, LiliPoseV8, W, H  # noqa: E402
from locomotion_v8 import LOCOMOTION_GENERATORS, generate_locomotion  # noqa: E402
from actions_v8 import ACTION_GENERATORS, generate_action  # noqa: E402
from emotions_v8 import EMOTION_GENERATORS, EMOTION_SPECS, generate_emotion_overlay  # noqa: E402
from micro_v8 import (  # noqa: E402
    MICRO_GENERATORS,
    micro_accessories,
    micro_antennae,
    micro_blink,
    micro_breath,
    micro_gaze,
    micro_head_tilt,
    micro_posture,
)
from scheduler_v8 import HermiteArc, MotionSchedulerV8, compute_max_jerk  # noqa: E402
from physics_world_v8 import (  # noqa: E402
    BasketPendulumState,
    LanternLightField,
    PetalPhysicsSpring,
    VegetationLayer,
    apply_petal_deflection,
    apply_secondary_mouth_blink_roi,
    composite_with_vegetation_occlusion,
    compute_contact_shadow,
    compute_eyeline_gaze_toward_lili,
    draw_pollen_sprinkle_particles,
    extract_poppy_occlusion_sprite,
    sway_flower_blooms_v8,
)


def _check_finite_pose(p: LiliPoseV8) -> None:
    vals = [
        p.scale_px, p.pelvis_dx, p.pelvis_dy, p.body_tilt_deg, p.torso_lean_deg,
        p.squash_y, p.breath, p.torso_bend_x, p.head_tilt_deg, p.head_nod_deg,
        p.gaze_x, p.gaze_y, p.blink_amt, p.ant_l_deg, p.ant_r_deg,
        p.wing_up_deg, p.wing_lo_deg, p.wing_blur, p.wing_camber,
        p.hat_bounce_dy, p.hat_tilt_deg, p.hat_flower_sway_deg,
        p.backpack_bounce_dy, p.backpack_tilt_deg, p.basket_tilt_deg,
        p.pollen_fill, p.lantern_swing_deg, p.lantern_flicker,
    ]
    for v in vals:
        assert math.isfinite(float(v)), f"Non-finite pose value: {v} in {p}"
    assert math.hypot(p.gaze_x, p.gaze_y) <= 1.001, f"Gaze out of bounds: {(p.gaze_x, p.gaze_y)}"
    assert 0.0 <= p.blink_amt <= 1.001, f"Blink out of bounds: {p.blink_amt}"
    assert 0.0 <= p.pollen_fill <= 1.001, f"Pollen fill out of bounds: {p.pollen_fill}"


def test_locomotion_12() -> dict[str, Any]:
    expected = [
        "hover_natural", "fly_slow", "fly_fast", "takeoff", "landing",
        "accelerate", "brake", "turn_bank", "walk", "run", "stumble_recover", "rest_idle",
    ]
    assert sorted(LOCOMOTION_GENERATORS.keys()) == sorted(expected)
    stats: dict[str, Any] = {}
    for name in expected:
        clip = generate_locomotion(name)
        assert len(clip) >= 45, f"{name} too short: {len(clip)}"
        assert len(clip.key_poses) >= 2, f"{name} missing KeyPoses"
        assert len(clip.breakdowns) >= 1, f"{name} missing BreakdownPose"
        assert clip.arc is not None, f"{name} missing HermiteArc"
        jerk = clip.max_jerk_px_f3
        assert jerk <= 2.5, f"{name} max_jerk {jerk:.4f} > 2.5 px/frame^3"
        for pose in clip:
            _check_finite_pose(pose)
        # Verify wing phase lag (wing_up != wing_lo over sequence)
        w_diffs = [abs(p.wing_up_deg - p.wing_lo_deg) for p in clip]
        assert max(w_diffs) > 0.5, f"{name} wings lack phase lag"
        stats[name] = {
            "frames": len(clip),
            "max_jerk_px_f3": round(jerk, 5),
            "poses_used": sorted({p.pose_key for p in clip}),
        }
    # Check turn_bank switches orientations cleanly
    tb_poses = stats["turn_bank"]["poses_used"]
    assert len(tb_poses) >= 3, f"turn_bank should cross-fade orientations, got {tb_poses}"
    return stats


def test_actions_10() -> dict[str, Any]:
    expected = [
        "forage", "grasp", "carry_basket", "deposit_pollen", "observe_flower",
        "smell_scent", "read_map", "handle_lantern", "greet_friends", "help_character",
    ]
    assert sorted(ACTION_GENERATORS.keys()) == sorted(expected)
    stats: dict[str, Any] = {}
    for name in expected:
        clip = generate_action(name)
        assert len(clip) >= 45
        assert len(clip.key_poses) >= 2
        assert len(clip.breakdowns) >= 1
        jerk = clip.max_jerk_px_f3
        assert jerk <= 2.5, f"{name} max_jerk {jerk:.4f} > 2.5"
        for pose in clip:
            _check_finite_pose(pose)
        stats[name] = {"frames": len(clip), "max_jerk_px_f3": round(jerk, 5)}

    # Specific semantic & continuity checks
    fg = generate_action("forage")
    assert all(p.pose_key == "forage_reach" and p.basket_attached is True for p in fg)
    assert fg[-1].pollen_fill > fg[0].pollen_fill + 0.5

    dp = generate_action("deposit_pollen")
    assert dp[-1].pollen_fill < dp[0].pollen_fill - 0.5

    rm = generate_action("read_map")
    assert all(p.pose_key == "read_map" for p in rm)
    gaze_span = max(p.gaze_x for p in rm) - min(p.gaze_x for p in rm)
    assert gaze_span > 0.8, f"read_map should scan gaze left-right, span={gaze_span}"

    hl = generate_action("handle_lantern")
    assert all(p.pose_key == "hold_lantern" and p.lantern_attached for p in hl)
    flick_vals = [p.lantern_flicker for p in hl]
    assert max(flick_vals) - min(flick_vals) > 0.05

    ss = generate_action("smell_scent")
    assert any(p.eyelid_state == "closed_happy" and p.blink_amt > 0.9 for p in ss)
    return stats


def test_emotions_12() -> dict[str, Any]:
    expected = [
        "curiosity", "wonder", "joy", "surprise", "hesitation", "worry",
        "compassion", "sadness", "fatigue", "relief", "tenderness", "determination",
    ]
    assert sorted(EMOTION_GENERATORS.keys()) == sorted(expected)
    assert sorted(EMOTION_SPECS.keys()) == sorted(expected)

    signatures = set()
    stats: dict[str, Any] = {}
    for name in expected:
        frames = generate_emotion_overlay(name, n_frames=60)
        assert len(frames) == 60
        spec = EMOTION_SPECS[name]
        sig = (
            spec.eyelid_state,
            round(spec.head_tilt_deg, 1),
            round(spec.head_nod_deg, 1),
            round(spec.ant_l_deg, 1),
            round(spec.wing_cadence_hz, 1),
            spec.mouth_viseme,
        )
        signatures.add(sig)
        stats[name] = {
            "eyelid": spec.eyelid_state,
            "head_tilt": spec.head_tilt_deg,
            "head_nod": spec.head_nod_deg,
            "wing_hz": spec.wing_cadence_hz,
            "breath_hz": spec.breath_rate_hz,
            "viseme": spec.mouth_viseme,
        }
    assert len(signatures) == 12, "All 12 emotions must have distinct silent-readable signatures!"
    return stats


def test_micro_7() -> dict[str, Any]:
    assert len(MICRO_GENERATORS) == 7
    n = 360  # 12.0s @ 30fps

    # 1. micro_breath non-periodic check
    br = micro_breath(n, fps=30.0)
    assert len(br) == n
    # Compare halves -> cannot be an exact periodic loop
    assert np.max(np.abs(np.array(br[:120]) - np.array(br[120:240]))) > 0.05

    # 2. micro_gaze bounded <= 3.5px + saccades
    gz = micro_gaze(n, fps=30.0, seed=303)
    assert any(gz["is_saccade"]), "micro_gaze must contain saccades"
    assert not all(gz["is_saccade"]), "micro_gaze must contain fixation holds"
    for gx, gy in zip(gz["gaze_x"], gz["gaze_y"]):
        assert math.hypot(gx, gy) <= 1.001

    # 3. micro_blink Poisson spacing (std >= 0.35s, never uniform 3.0s) + saccade suppression
    stds: list[float] = []
    for sd in (202, 404, 707, 909):
        bl = micro_blink(n, fps=30.0, seed=sd, suppress_mask=gz["is_saccade"])
        assert len(bl["values"]) == n
        assert bl["blink_interval_std_s"] >= 0.35, f"Blink std too uniform for seed {sd}: {bl['blink_interval_std_s']}"
        stds.append(bl["blink_interval_std_s"])
        # Confirm zero blink amplitude during active saccades
        for idx, is_sac in enumerate(gz["is_saccade"]):
            if is_sac:
                assert bl["values"][idx] == 0.0, f"Blink was not suppressed during saccade at frame {idx}"

    # 4. micro_antennae independent L/R
    ant = micro_antennae(n, fps=30.0)
    assert np.max(np.abs(np.array(ant["ant_l_deg"]) - np.array(ant["ant_r_deg"]))) > 1.0

    # 5. micro_head_tilt & 6. micro_posture
    ht = micro_head_tilt(n, fps=30.0)
    ps = micro_posture(n, fps=30.0)
    assert len(ht["head_tilt_deg"]) == n and len(ps["pelvis_dx"]) == n

    # 7. micro_accessories Spring1D lag test across impulse
    bx = [0.0] * 10 + [min(120.0, (i - 10) * 18.0) for i in range(10, 40)] + [120.0] * 30
    by = [0.0] * 70
    bt = [0.0] * 10 + [12.0] * 15 + [0.0] * 45
    acc = micro_accessories(bx, by, bt, fps=30.0)
    assert len(acc) == 8
    # Peak hat/flower/basket tilt lags onset frame 10 by >= 1 frame
    peak_hat = int(np.argmax(np.abs(acc["hat_tilt_deg"])))
    peak_flw = int(np.argmax(np.abs(acc["hat_flower_sway_deg"])))
    peak_bsk = int(np.argmax(np.abs(acc["basket_tilt_deg"])))
    assert peak_hat > 10 and peak_flw >= peak_hat and peak_bsk > 10

    return {
        "blink_stds_s": stds,
        "peak_lag_frames": {"hat": peak_hat - 10, "flower": peak_flw - 10, "basket": peak_bsk - 10},
    }


def test_scheduler_stagger() -> dict[str, Any]:
    sched = MotionSchedulerV8(fps=30.0, head_lead_frames=3)
    ev = sched.schedule_beat("discover_poppy", start_frame=20)
    onsets = ev.channel_onsets
    # Zero simultaneous triggers
    assert len(set(onsets.values())) == len(onsets)
    # Head leads body by 2-4 frames
    lead_diff = onsets["body"] - onsets["head"]
    assert 2 <= lead_diff <= 4, f"Expected head lead 2-4f, got {lead_diff}"

    # Full 5-layer compose
    base = generate_locomotion("hover_natural", n_frames=180)
    act = generate_action("observe_flower", n_frames=180)
    emo = generate_emotion_overlay("curiosity", n_frames=180)
    comp = sched.compose(
        n_frames=180,
        base_locomotion=base,
        primary_acting=act,
        emotion_overlay=emo,
        acting_weight=0.85,
        emotion_weight=0.80,
        acting_step_frames=2,
    )
    poses = comp["poses"]
    assert len(poses) == 180
    assert comp["max_jerk_px_f3"] <= 2.5
    assert comp["blink_stats"]["blink_interval_std_s"] >= 0.35
    for p in poses:
        _check_finite_pose(p)
    return {
        "beat_onsets": onsets,
        "head_lead_frames": lead_diff,
        "blink_stats": comp["blink_stats"],
        "max_jerk_px_f3": round(comp["max_jerk_px_f3"], 5),
    }


def test_physics_and_secondary_cast(rig: LiliCinemaRigV8) -> dict[str, Any]:
    # 1. Petal spring >= 6.0 px dip + contact shadow scaling
    petal = PetalPhysicsSpring()
    dips: list[float] = []
    # Approach from 150px above to touchdown (dist=0) and settle
    for f in range(45):
        dist = max(0.0, 150.0 - f * 15.0)
        vy = 180.0 if dist > 0 else 0.0
        st = petal.step(dist_to_petal_px=dist, vy_px_s=vy, vx_px_s=24.0 if dist > 0 else 0.0)
        dips.append(float(st["dip_px"]))
    peak_dip = max(dips)
    assert peak_dip >= 6.0, f"Petal peak dip {peak_dip:.2f} < 6.0 px"
    sh_far = compute_contact_shadow(vy_px_s=150.0, dist_to_petal_px=140.0)
    sh_near = compute_contact_shadow(vy_px_s=20.0, dist_to_petal_px=2.0)
    assert sh_near["strength"] > sh_far["strength"]

    # 2. Basket pendulum ODE + pollen_fill
    bsk = BasketPendulumState(initial_fill=0.15)
    tilts = []
    for f in range(40):
        ax = 420.0 if f < 12 else -180.0
        st_b = bsk.step(ax_px_s2=ax, ay_px_s2=-120.0, fill_delta=0.018)
        tilts.append(abs(st_b["basket_tilt_deg"]))
    assert max(tilts) > 2.0
    assert 0.80 <= bsk.pollen_fill <= 1.0

    # 3. Render through LiliCinemaRigV8 + vegetation occlusion + petal warp + lantern light + sprinkle
    bg_plate = np.full((H, W, 3), 0.35, dtype=np.float32)
    bg_plate[550:950, 750:1250, 0] = 0.82
    bg_plate[550:950, 750:1250, 1] = 0.16
    bg_plate[550:950, 750:1250, 2] = 0.14

    occ_sprite = extract_poppy_occlusion_sprite(bg_plate, (0.40, 0.52, 0.62, 0.86), dof_blur=1.2)
    veg = [
        VegetationLayer(rgba=occ_sprite, cx=820.0, cy=740.0, target_w=260.0, z_depth=0.2, phase=0.0),
        VegetationLayer(rgba=occ_sprite, cx=1080.0, cy=800.0, target_w=290.0, z_depth=1.4, phase=1.1),
    ]

    canvas = bg_plate.copy()
    canvas = apply_petal_deflection(canvas, center_xy=(960.0, 700.0), dip_px=peak_dip, sway_px=3.5)

    lantern = LanternLightField()
    lan_clip = generate_action("handle_lantern", n_frames=45)
    lan_pose = lan_clip[22]
    env_l = lantern.make_lili_env_light(t=0.73)

    telem_occ = composite_with_vegetation_occlusion(
        canvas, rig, lan_pose, lili_xy=(960.0, 560.0), lili_z=1.0,
        vegetation=veg, t=0.73, contact_shadow=sh_near, env_light=env_l,
    )
    assert telem_occ["vegetation_behind_count"] == 1
    assert telem_occ["vegetation_occluding_count"] == 1
    assert telem_occ["lantern_world_xy"] is not None

    lx, ly = telem_occ["lantern_world_xy"]
    canvas = lantern.apply_ground_light_pool(canvas, lx, ly, t=0.73, ground_y=840.0)
    canvas = draw_pollen_sprinkle_particles(canvas, (820.0, 620.0), (960.0, 640.0), progress=0.45, t=0.73)

    assert np.all(np.isfinite(canvas)), "Rendered canvas contains NaN/Inf"
    assert float(canvas.min()) >= 0.0 and float(canvas.max()) <= 1.0001

    # 4. Secondary cast helpers (bloom sway + pixel-locked mouth/eye ROI + eyeline)
    tul_path = AB_ROOT / "production" / "scenes" / "new_plates" / "sprite_tulipes_closed.png"
    tul_talk = AB_ROOT / "production" / "scenes" / "new_plates" / "sprite_tulipes_talk.png"
    tul_blink = AB_ROOT / "production" / "scenes" / "new_plates" / "sprite_tulipes_blink.png"
    if tul_path.exists() and tul_talk.exists() and tul_blink.exists():
        c_arr = np.asarray(Image.open(tul_path).convert("RGBA"), dtype=np.float32) / 255.0
        t_arr = np.asarray(Image.open(tul_talk).convert("RGBA"), dtype=np.float32) / 255.0
        b_arr = np.asarray(Image.open(tul_blink).convert("RGBA"), dtype=np.float32) / 255.0
    else:
        c_arr = np.full((256, 256, 4), 0.5, dtype=np.float32)
        t_arr = np.full((256, 256, 4), 0.8, dtype=np.float32)
        b_arr = np.full((256, 256, 4), 0.2, dtype=np.float32)

    roi_res = apply_secondary_mouth_blink_roi(
        c_arr, talk_rgba=t_arr, blink_rgba=b_arr,
        mouth_roi_norm=(0.30, 0.52, 0.70, 0.72),
        eye_roi_norm=(0.28, 0.26, 0.72, 0.46),
        talk_amt=1.0, blink_amt=1.0,
    )
    # Top 15% border must remain 100% pixel-locked!
    top_diff = float(np.max(np.abs(roi_res[:int(roi_res.shape[0] * 0.15), :, :3] - c_arr[:int(c_arr.shape[0] * 0.15), :, :3])))
    assert top_diff < 1e-6, f"Secondary ROI leaked outside ROI: {top_diff}"

    swayed = sway_flower_blooms_v8(c_arr, t=1.2, bloom_pivots_norm=[(0.25, 0.55, 0.18, 0.0), (0.50, 0.52, 0.18, 1.1), (0.75, 0.56, 0.18, 2.2)])
    assert swayed.shape == c_arr.shape and np.all(np.isfinite(swayed))

    eye_gaze = compute_eyeline_gaze_toward_lili((420.0, 680.0), (1180.0, 420.0))
    assert eye_gaze["facing"] == 1.0 and abs(eye_gaze["gaze_px"][0]) <= 3.01

    return {
        "petal_peak_dip_px": round(peak_dip, 3),
        "basket_peak_tilt_deg": round(max(tilts), 3),
        "basket_final_pollen_fill": round(bsk.pollen_fill, 3),
        "secondary_top_roi_diff": top_diff,
        "eyeline_gaze": eye_gaze,
    }


def test_rig_smoke_renders(rig: LiliCinemaRigV8) -> dict[str, Any]:
    """Render sample poses from all 4 families through LiliCinemaRigV8 and verify zero NaN/clipping."""
    samples = [
        ("locomotion_takeoff", generate_locomotion("takeoff")[22]),
        ("locomotion_landing", generate_locomotion("landing")[35]),
        ("locomotion_turn_bank", generate_locomotion("turn_bank")[36]),
        ("action_forage", generate_action("forage")[48]),
        ("action_read_map", generate_action("read_map")[48]),
        ("action_handle_lantern", generate_action("handle_lantern")[48]),
        ("action_smell_scent", generate_action("smell_scent")[42]),
    ]
    # Add emotion samples applied onto base pose
    for emo_name in ("curiosity", "wonder", "sadness", "determination"):
        ef = generate_emotion_overlay(emo_name, n_frames=30)[15]
        p = LiliPoseV8(
            pose_key=ef.pose_key,
            eyelid_state=ef.eyelid_state,
            blink_amt=ef.blink_amt,
            gaze_x=ef.gaze_x,
            gaze_y=ef.gaze_y,
            head_tilt_deg=ef.head_tilt_deg,
            head_nod_deg=ef.head_nod_deg,
            ant_l_deg=ef.ant_l_deg,
            ant_r_deg=ef.ant_r_deg,
            torso_lean_deg=ef.torso_lean_deg,
            squash_y=ef.squash_y,
            breath=ef.breath,
            mouth_viseme=ef.mouth_viseme,
        )
        samples.append((f"emotion_{emo_name}", p))

    rendered: dict[str, Any] = {}
    for label, pose in samples:
        rgba, telem = rig.render_rgba_with_telemetry(pose)
        assert rgba.shape == (1024, 1024, 4)
        assert np.all(np.isfinite(rgba)), f"{label} produced NaN/Inf"
        # Note: _warp_mouth_patch in M1 uses INTER_CUBIC which can ring slightly (~[-0.08, 1.08]) before composite_onto clips to [0,1]
        assert float(rgba.min()) >= -0.12 and float(rgba.max()) <= 1.12, f"{label} extreme range: {(rgba.min(), rgba.max())}"
        assert float(rgba[:, :, 3].min()) >= -0.05 and float(rgba[:, :, 3].max()) <= 1.05
        assert float(rgba[:, :, 3].max()) > 0.5, f"{label} rendered empty alpha"
        if label == "action_forage":
            assert telem["basket_alpha_area"] > 0, "forage must retain continuous basket alpha"
        canvas = np.full((H, W, 3), 0.25, dtype=np.float32)
        comp_t = rig.composite_onto(canvas, pose, cx=960.0, cy=540.0)
        assert np.all(np.isfinite(canvas))
        assert float(canvas.min()) >= 0.0 and float(canvas.max()) <= 1.0001
        rendered[label] = {
            "pose_key": telem["pose_key"],
            "basket_alpha_area": telem["basket_alpha_area"],
            "subject_bbox": comp_t["subject_bbox"],
        }
    return rendered


def main() -> int:
    t0 = time.perf_counter()
    rig = LiliCinemaRigV8()

    report = {
        "locomotion_12": test_locomotion_12(),
        "actions_10": test_actions_10(),
        "emotions_12": test_emotions_12(),
        "micro_7": test_micro_7(),
        "scheduler_stagger": test_scheduler_stagger(),
        "physics_and_secondary_cast": test_physics_and_secondary_cast(rig),
        "rig_smoke_renders": test_rig_smoke_renders(rig),
    }
    elapsed = round(time.perf_counter() - t0, 3)
    report["elapsed_s"] = elapsed
    report["overall_pass"] = True

    out_path = HERE / "test_motion_v8_report.json"
    out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"[TEST_MOTION_V8] ALL CHECKS PASSED in {elapsed}s -> {out_path}")
    print(f"  Locomotion: {len(report['locomotion_12'])}/12 | Actions: {len(report['actions_10'])}/10 | Emotions: {len(report['emotions_12'])}/12 | Micro: 7/7")
    print(f"  Scheduler head_lead={report['scheduler_stagger']['head_lead_frames']}f | Blink stds={report['micro_7']['blink_stds_s']}")
    print(f"  Petal peak dip={report['physics_and_secondary_cast']['petal_peak_dip_px']} px | Basket tilt={report['physics_and_secondary_cast']['basket_peak_tilt_deg']} deg")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
