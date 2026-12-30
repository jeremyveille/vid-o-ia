"""
build_v9_keyframes.py — Generate canonical Start/End keyframe pairs (16:9, 1024x576)
for ComfyUI Pika H3 Flex FL2VA (First-Last-Frame to Video) 2D animation generation.

Every keyframe locks Lili's exact canonical identity using LiliCinemaRigV8 on the
approved Studio Ghibli painted backgrounds (zero human hair, zero human ears,
original glossy brown eyes, straw hat + pink flower, cream collar, brown backpack,
woven basket).
"""
from __future__ import annotations

import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
V9_DIR = HERE.parent
PROD_DIR = V9_DIR.parent
AB_DIR = PROD_DIR.parent
OUT_DIR = V9_DIR / "comfy" / "keyframes"

for _p in (V9_DIR / "engine", PROD_DIR / "v8" / "rig", PROD_DIR / "v8" / "motion", PROD_DIR / "v7"):
    if _p.exists() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from lili_rig_v8 import (  # noqa: E402
    H,
    LIGHT_GOLDEN_HOUR,
    LIGHT_MORNING_HILLS,
    LIGHT_POPPY_CLOSEUP,
    LIGHT_POPPY_DAY,
    LiliCinemaRigV8,
    LiliPoseV8,
    W,
)
from living_world_v7 import crop_1080p, load_rgb_1080p, make_soft_bokeh_plate  # noqa: E402
from world_v9 import apply_hero_petal_bend_v9  # noqa: E402

KF_DIR = AB_DIR / "ghibli_film" / "keyframes"
PLATES_DIR = PROD_DIR / "scenes" / "new_plates"

TW, TH = 1024, 576  # Clean 16:9 divisible by 32 for Pika H3 Flex FL2VA


def save_kf(frame_f32: np.ndarray, name: str) -> Path:
    u8 = np.clip(frame_f32 * 255.0 + 0.5, 0.0, 255.0).astype(np.uint8)
    im = Image.fromarray(u8).resize((TW, TH), Image.Resampling.LANCZOS)
    p = OUT_DIR / f"{name}.png"
    im.save(p)
    return p


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    rig = LiliCinemaRigV8()

    bg03 = load_rgb_1080p(KF_DIR / "ghibli_bg_03.png")
    bg08 = load_rgb_1080p(KF_DIR / "ghibli_bg_08.png")
    tired = load_rgb_1080p(PLATES_DIR / "bg_s15_fleur_rose_fatiguee.png")
    awake = load_rgb_1080p(PLATES_DIR / "bg_s15_fleur_rose_eveillee.png")

    p6_box = (0.10, 0.34, 0.78, 0.98)
    bg_p6 = crop_1080p(bg08, p6_box)
    bg_pop_cu = make_soft_bokeh_plate(bg03, (0.14, 0.16, 0.86, 0.86), blur_sigma=11.0, warm_glow=(0.08, 0.05, 0.02))

    # 1. POPPY LANDING (Start: landing_prep descending -> End: settled on flexed poppy cup)
    f = bg_p6.copy()
    p_start = LiliPoseV8(
        pose_key="landing_prep", scale_px=310.0, body_tilt_deg=10.0, torso_lean_deg=-5.0,
        gaze_x=0.45, gaze_y=0.65, head_nod_deg=6.0, wing_up_deg=26.0, wing_lo_deg=18.0,
        leg_l_extend=0.95, leg_r_extend=0.95, basket_attached=True, pollen_fill=0.15,
    )
    rig.composite_onto(f, p_start, 590.0, 290.0, anchor="center", env_light=LIGHT_POPPY_CLOSEUP)
    save_kf(f, "poppy_land_start")

    f = apply_hero_petal_bend_v9(bg_p6, (852.0, 742.0), dip_px=20.0, sway_px=4.0)
    p_end = LiliPoseV8(
        pose_key="three_quarter_r", scale_px=325.0, body_tilt_deg=2.0, squash_y=0.95,
        gaze_x=0.40, gaze_y=0.30, eyelid_state="closed_happy", blink_amt=0.0,
        wing_up_deg=-10.0, wing_lo_deg=-6.0, basket_attached=True, pollen_fill=0.22,
    )
    rig.composite_onto(f, p_end, 852.0, 760.0, anchor="foot", contact_shadow_strength=0.65, contact_shadow_rx=85.0, contact_shadow_ry=18.0, env_light=LIGHT_POPPY_CLOSEUP)
    save_kf(f, "poppy_land_end")

    # 2. POPPY DISCOVERY REACTION CU (Start: calm curiosity -> End: joyful wonder)
    f = bg_pop_cu.copy()
    p_r0 = LiliPoseV8(
        pose_key="three_quarter_r", scale_px=560.0, gaze_x=0.35, gaze_y=-0.20,
        eyelid_state="open", mouth_viseme="closed", wing_up_deg=16.0, wing_lo_deg=10.0,
        basket_attached=True, pollen_fill=0.15,
    )
    rig.composite_onto(f, p_r0, 920.0, 560.0, env_light=LIGHT_POPPY_CLOSEUP)
    save_kf(f, "poppy_react_start")

    f = bg_pop_cu.copy()
    p_r1 = LiliPoseV8(
        pose_key="three_quarter_r", scale_px=585.0, head_tilt_deg=-6.0, head_nod_deg=-6.0,
        gaze_x=0.28, gaze_y=-0.45, ant_l_deg=12.0, ant_r_deg=16.0,
        eyelid_state="wide", mouth_viseme="smile", wing_up_deg=-14.0, wing_lo_deg=-8.0,
        basket_attached=True, pollen_fill=0.15,
    )
    rig.composite_onto(f, p_r1, 955.0, 535.0, env_light=LIGHT_POPPY_CLOSEUP)
    save_kf(f, "poppy_react_end")

    # 3. POPPY TAKEOFF (Start: crouched ready on poppy -> End: soaring across rainbow sky!)
    f = apply_hero_petal_bend_v9(bg08, (775.0, 795.0), dip_px=14.0, sway_px=-3.0, radius_x=175.0, radius_y=85.0)
    p_t0 = LiliPoseV8(
        pose_key="three_quarter_r", scale_px=240.0, squash_y=0.87, body_tilt_deg=8.0,
        gaze_x=0.65, gaze_y=-0.25, wing_up_deg=-14.0, wing_lo_deg=-10.0,
        basket_attached=True, pollen_fill=0.90,
    )
    rig.composite_onto(f, p_t0, 770.0, 795.0, anchor="foot", contact_shadow_strength=0.6, env_light=LIGHT_GOLDEN_HOUR)
    save_kf(f, "poppy_takeoff_start")

    f = bg08.copy()
    p_t1 = LiliPoseV8(
        pose_key="profile_r", scale_px=155.0, body_tilt_deg=-12.0,
        gaze_x=0.65, gaze_y=-0.30, wing_up_deg=24.0, wing_lo_deg=16.0,
        basket_attached=True, pollen_fill=0.90,
    )
    rig.composite_onto(f, p_t1, 1480.0, 290.0, env_light=LIGHT_GOLDEN_HOUR)
    save_kf(f, "poppy_takeoff_end")

    # 4. POPPY FORAGE (Start: leaning forward ready -> End: happy full pollen basket)
    f = apply_hero_petal_bend_v9(bg_p6, (852.0, 742.0), dip_px=15.0)
    p_f0 = LiliPoseV8(
        pose_key="forage_reach", scale_px=322.0, torso_lean_deg=8.0,
        gaze_x=0.70, gaze_y=0.40, arm_r_deg=-15.0, arm_r_extend=0.7,
        wing_up_deg=-10.0, wing_lo_deg=-6.0, basket_attached=True, pollen_fill=0.18,
    )
    rig.composite_onto(f, p_f0, 852.0, 756.0, anchor="foot", contact_shadow_strength=0.65, env_light=LIGHT_POPPY_CLOSEUP)
    save_kf(f, "poppy_forage_start")

    f = apply_hero_petal_bend_v9(bg_p6, (852.0, 742.0), dip_px=13.0)
    p_f1 = LiliPoseV8(
        pose_key="forage_reach", scale_px=322.0, head_nod_deg=-4.0,
        gaze_x=0.55, gaze_y=0.25, eyelid_state="closed_happy",
        wing_up_deg=-10.0, wing_lo_deg=-6.0, basket_attached=True, pollen_fill=0.92,
    )
    rig.composite_onto(f, p_f1, 864.0, 752.0, anchor="foot", contact_shadow_strength=0.65, env_light=LIGHT_POPPY_CLOSEUP)
    save_kf(f, "poppy_forage_end")

    # 5. TIRED FLOWER APPROACH & CONCERN (Start: arriving right -> End: hovering sympathetically close)
    f = tired.copy()
    p_ta0 = LiliPoseV8(
        pose_key="profile_l", scale_px=240.0, body_tilt_deg=-6.0,
        gaze_x=-0.70, gaze_y=0.15, wing_up_deg=20.0, wing_lo_deg=14.0,
        basket_attached=True, pollen_fill=0.90,
    )
    rig.composite_onto(f, p_ta0, 1520.0, 390.0, env_light=LIGHT_MORNING_HILLS)
    save_kf(f, "tired_approach_start")

    f = tired.copy()
    p_ta1 = LiliPoseV8(
        pose_key="three_quarter_l", scale_px=305.0, body_tilt_deg=-4.0, head_tilt_deg=-7.0,
        gaze_x=-0.72, gaze_y=0.22, eyelid_state="soft_concern", ant_l_deg=-10.0, ant_r_deg=-12.0,
        wing_up_deg=12.0, wing_lo_deg=8.0, basket_attached=True, pollen_fill=0.90,
    )
    rig.composite_onto(f, p_ta1, 1085.0, 465.0, env_light=LIGHT_MORNING_HILLS)
    save_kf(f, "tired_approach_end")

    # 6. TIRED FLOWER AWAKENING (Start: pouring golden pollen on drooping flower -> End: radiant bloom!)
    f = tired.copy()
    p_aw0 = LiliPoseV8(
        pose_key="three_quarter_l", scale_px=305.0, torso_lean_deg=-8.0, body_tilt_deg=-6.0,
        gaze_x=-0.75, gaze_y=0.25, arm_r_deg=-14.0, arm_r_extend=0.5,
        wing_up_deg=14.0, wing_lo_deg=10.0, basket_attached=True, pollen_fill=0.88,
    )
    rig.composite_onto(f, p_aw0, 1030.0, 430.0, env_light=LIGHT_MORNING_HILLS)
    save_kf(f, "tired_awaken_start")

    f = awake.copy()
    p_aw1 = LiliPoseV8(
        pose_key="three_quarter_l", scale_px=312.0, head_tilt_deg=6.0,
        gaze_x=-0.72, gaze_y=-0.18, eyelid_state="closed_happy", ant_l_deg=8.0, ant_r_deg=10.0,
        wing_up_deg=-6.0, wing_lo_deg=-2.0, basket_attached=True, pollen_fill=0.45,
    )
    rig.composite_onto(f, p_aw1, 1140.0, 455.0, env_light=LIGHT_MORNING_HILLS)
    save_kf(f, "tired_awaken_end")

    # 7. POPPY VALLEY FLY-IN (Wide establishing bg03)
    f = bg03.copy()
    p_fl0 = LiliPoseV8(
        pose_key="profile_r", scale_px=185.0, body_tilt_deg=-6.0,
        wing_up_deg=22.0, wing_lo_deg=14.0, basket_attached=True, pollen_fill=0.15,
    )
    rig.composite_onto(f, p_fl0, 290.0, 320.0, env_light=LIGHT_POPPY_DAY)
    save_kf(f, "poppy_fly_start")

    f = bg03.copy()
    p_fl1 = LiliPoseV8(
        pose_key="three_quarter_r", scale_px=275.0, body_tilt_deg=10.0,
        gaze_x=0.60, gaze_y=0.35, wing_up_deg=-16.0, wing_lo_deg=-10.0,
        basket_attached=True, pollen_fill=0.15,
    )
    rig.composite_onto(f, p_fl1, 1280.0, 510.0, env_light=LIGHT_POPPY_DAY)
    save_kf(f, "poppy_fly_end")

    print(f"Saved 14 canonical keyframes in {OUT_DIR}")


if __name__ == "__main__":
    main()
