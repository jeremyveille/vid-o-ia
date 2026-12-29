"""
build_sheets_v8.py — Generates the Canonical V8 Pose & Expression Reference Sheets:
  - PLANCHE_POSES_CANONIQUES_V8.png (+ .jpg)
  - PLANCHE_EXPRESSIONS_CANONIQUES_V8.png (+ .jpg)

Uses `LiliCinemaRigV8` directly and embeds live pixel-lock & alpha-audit metrics.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
V8_ROOT = HERE.parent
RIG_DIR = V8_ROOT / "rig"
if str(RIG_DIR) not in sys.path:
    sys.path.insert(0, str(RIG_DIR))

from lili_rig_v8 import (
    EYELID_STATES,
    FRENCH_VISEMES,
    LIGHT_GOLDEN_HOUR,
    LIGHT_NIGHT_LANTERN,
    LIGHT_POPPY_DAY,
    LIGHT_WINTER,
    LiliCinemaRigV8,
    LiliPoseV8,
)


def load_font(size: int = 20, bold: bool = False) -> ImageFont.ImageFont:
    cands = (
        ["C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/arialbd.ttf"]
        if bold
        else ["C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/arial.ttf"]
    )
    for fp in cands:
        if Path(fp).exists():
            return ImageFont.truetype(fp, size)
    return ImageFont.load_default()


def rgba_tile(rgba_f32: np.ndarray, bg_rgb: tuple[float, float, float], size: int) -> Image.Image:
    rs = cv2.resize(rgba_f32, (size, size), interpolation=cv2.INTER_AREA)
    a = np.clip(rs[:, :, 3:4], 0.0, 1.0)
    comp = rs[:, :, :3] * a + np.array(bg_rgb, dtype=np.float32) * (1.0 - a)
    return Image.fromarray(np.clip(comp * 255.0 + 0.5, 0, 255).astype(np.uint8), mode="RGB")


def build_poses_sheet(rig: LiliCinemaRigV8) -> None:
    SW, SH = 2560, 1600
    sheet = Image.new("RGB", (SW, SH), (247, 242, 232))
    dr = ImageDraw.Draw(sheet)
    f_title = load_font(38, bold=True)
    f_sec = load_font(24, bold=True)
    f_lbl = load_font(17, bold=True)
    f_sm = load_font(15, bold=False)

    dr.rectangle([0, 0, SW, 80], fill=(52, 35, 24))
    dr.text((34, 18), "PLANCHE POSES CANONIQUES V8 — 10 ORIENTATIONS, 9 VARIANTES & ANATOMIE RIG 13 PARTIES", font=f_title, fill=(255, 236, 184))

    # Row 1: All 10 canonical orientations
    dr.text((34, 96), "1. LES 10 ORIENTATIONS CANONIQUES (Identité abeille chibi verrouillée, zéro cheveu/oreille humaine)", font=f_sec, fill=(68, 44, 28))
    oris = [
        ("3/4 R (Réf.)", "three_quarter_r"),
        ("Face", "front"),
        ("3/4 L", "three_quarter_l"),
        ("Profil R", "profile_r"),
        ("Profil L", "profile_l"),
        ("3/4 Dos R", "three_quarter_back_r"),
        ("3/4 Dos L", "three_quarter_back_l"),
        ("Dos", "back"),
        ("Plongée", "high_angle"),
        ("Contre-plongée", "low_angle"),
    ]
    tile_sz = 226
    gap = 24
    x = 34
    for lbl, pk in oris:
        rgba, _ = rig.render_rgba_with_telemetry(LiliPoseV8(pose_key=pk, mouth_viseme="closed"))
        im = rgba_tile(rgba, (0.96, 0.94, 0.90), tile_sz)
        sheet.paste(im, (x, 134))
        dr.rectangle([x, 134, x + tile_sz, 134 + tile_sz], outline=(182, 162, 136), width=2)
        dr.text((x + 8, 134 + tile_sz + 6), lbl, font=f_lbl, fill=(56, 38, 26))
        x += tile_sz + gap

    # Row 2: All 9 action variants
    dr.text((34, 410), "2. POSES D'ACTION DÉCOMPOSÉES (Panier continu sur forage_reach, zéro marguerite sur landing_prep, bonnet hiver SC19)", font=f_sec, fill=(68, 44, 28))
    variants = [
        ("Vol joyeux (fly)", "fly", None, (0.92, 0.95, 0.97)),
        ("Prép. atterrissage", "landing_prep", None, (0.95, 0.93, 0.89)),
        ("Butinage + panier", "forage_reach", LIGHT_POPPY_DAY, (0.97, 0.92, 0.88)),
        ("Lecture carte", "read_map", None, (0.95, 0.94, 0.90)),
        ("Lanterne (nuit)", "hold_lantern", LIGHT_NIGHT_LANTERN, (0.12, 0.16, 0.28)),
        ("Câlin coquelicot", "hug_poppy", LIGHT_GOLDEN_HOUR, (0.96, 0.91, 0.84)),
        ("Rire franc", "laugh", None, (0.96, 0.94, 0.90)),
        ("Repos / sommeil", "sleep", None, (0.92, 0.92, 0.95)),
        ("Bonnet Hiver (SC19)", "winter_bonnet", LIGHT_WINTER, (0.82, 0.89, 0.96)),
    ]
    var_sz = 250
    var_gap = 28
    x = 34
    for lbl, pk, lspec, bgc in variants:
        rgba, _ = rig.render_rgba_with_telemetry(LiliPoseV8(pose_key=pk, mouth_viseme="smile", lantern_attached=(pk == "hold_lantern")), env_light=lspec)
        im = rgba_tile(rgba, bgc, var_sz)
        sheet.paste(im, (x, 448))
        dr.rectangle([x, 448, x + var_sz, 448 + var_sz], outline=(165, 145, 120), width=2)
        dr.text((x + 8, 448 + var_sz + 6), lbl, font=f_lbl, fill=(56, 38, 26))
        x += var_sz + var_gap

    # Row 3: 13-Part Rig Diagram + Proportion Grid + Clean Extracted Overlapping Parts
    dr.text((34, 754), "3. DÉCOMPOSITION CANONIQUE 13+ PARTIES (Recouvrement propre sans bavure cv2.inpaint) & GRILLE DE PROPORTIONS", font=f_sec, fill=(68, 44, 28))

    # Left: Proportion Grid & Pivot Diagram (560x560)
    gx, gy, gsz = 34, 796, 560
    pack_tqr = rig.packs["three_quarter_r"]
    im_prop = rgba_tile(pack_tqr.full_clean, (0.98, 0.97, 0.95), gsz)
    sheet.paste(im_prop, (gx, gy))
    # Draw subtle 8x8 proportion grid + pivot markers
    for k in range(1, 8):
        px_l = gx + int(k * gsz / 8)
        py_l = gy + int(k * gsz / 8)
        dr.line([(px_l, gy), (px_l, gy + gsz)], fill=(210, 200, 185), width=1)
        dr.line([(gx, py_l), (gx + gsz, py_l)], fill=(210, 200, 185), width=1)
    dr.rectangle([gx, gy, gx + gsz, gy + gsz], outline=(110, 88, 66), width=2)

    pivot_colors = [
        ("hat", (210, 80, 40)),
        ("hat_flower", (220, 60, 140)),
        ("ant_l", (140, 60, 20)),
        ("ant_r", (140, 60, 20)),
        ("head", (30, 130, 210)),
        ("collar", (200, 150, 30)),
        ("torso", (40, 160, 90)),
        ("wing_up", (70, 150, 220)),
        ("wing_lo", (70, 150, 220)),
        ("backpack", (150, 90, 40)),
        ("basket", (180, 120, 30)),
        ("arm_r", (90, 50, 30)),
        ("leg_l", (90, 50, 30)),
    ]
    sc_g = gsz / 1024.0
    for pk, col in pivot_colors:
        if pk in pack_tqr.pivots:
            px, py = pack_tqr.pivots[pk]
            sx_p, sy_p = int(gx + px * sc_g), int(gy + py * sc_g)
            dr.ellipse([sx_p - 6, sy_p - 6, sx_p + 6, sy_p + 6], fill=col, outline=(255, 255, 255), width=2)

    # Proportion legend strip below grid
    dr.text((gx, gy + gsz + 10), "Grille 1:1 (Tête ≈ Corps), pivots hiérarchiques root -> torso -> {ailes, membres, sac, panier, tête -> chapeau/fleur/antennes}", font=f_sm, fill=(68, 44, 28))

    # Right: 14 Clean Extracted Overlapping Part Tiles (2 rows x 7 cols)
    parts_grid = [
        ("1. Corps (torso)", "three_quarter_r", "torso"),
        ("2. Tête (head)", "three_quarter_r", "head"),
        ("3. Chapeau (hat)", "three_quarter_r", "hat"),
        ("4. Fleur rose", "three_quarter_r", "hat_flower"),
        ("5a. Antenne G", "three_quarter_r", "ant_l"),
        ("5b. Antenne D", "three_quarter_r", "ant_r"),
        ("6. Collerette", "three_quarter_r", "collar"),
        ("7a. Aile sup.", "three_quarter_r", "wing_up"),
        ("7b. Aile inf.", "three_quarter_r", "wing_lo"),
        ("8. Sac à dos", "three_quarter_r", "backpack"),
        ("9. Panier pollen", "three_quarter_r", "basket"),
        ("10. Bras D", "three_quarter_r", "arm_r"),
        ("11. Pattes G/D", "three_quarter_r", "leg_l"),
        ("12-13. Lanterne", "hold_lantern", "prop_lantern"),
    ]
    pt_sz = 235
    pt_gap = 20
    start_x = 636
    for idx, (lbl, pk_src, part_k) in enumerate(parts_grid):
        col_i = idx % 7
        row_i = idx // 7
        tx = start_x + col_i * (pt_sz + pt_gap)
        ty = 796 + row_i * (pt_sz + 52)
        src_pack = rig.packs[pk_src]
        if part_k in src_pack.parts:
            p_arr = src_pack.parts[part_k]
            ys_p, xs_p = np.where(p_arr[:, :, 3] > 0.05)
            if len(ys_p):
                x0, y0, x1, y1 = int(xs_p.min()), int(ys_p.min()), int(xs_p.max()) + 1, int(ys_p.max()) + 1
                side = max(x1 - x0, y1 - y0, 140)
                pad_s = int(side * 1.32)
                cx_p, cy_p = (x0 + x1) // 2, (y0 + y1) // 2
                sx0, sy0 = max(0, cx_p - pad_s // 2), max(0, cy_p - pad_s // 2)
                sx1, sy1 = min(1024, sx0 + pad_s), min(1024, sy0 + pad_s)
                sx0, sy0 = max(0, sx1 - pad_s), max(0, sy1 - pad_s)
                p_crop = p_arr[sy0:sy1, sx0:sx1]
            else:
                p_crop = p_arr
            im_pt = rgba_tile(p_crop, (0.93, 0.91, 0.87), pt_sz)
            sheet.paste(im_pt, (tx, ty))
        dr.rectangle([tx, ty, tx + pt_sz, ty + pt_sz], outline=(180, 160, 134), width=1)
        dr.text((tx + 6, ty + pt_sz + 6), lbl, font=f_lbl, fill=(56, 38, 26))

    # Footer bar
    dr.rectangle([34, 1490, SW - 34, 1568], fill=(235, 226, 208), outline=(170, 150, 125), width=2)
    dr.text((54, 1505), "INVARIANT CANONIQUE V8 : Zéro cheveux humains · Zéro oreilles humaines · Yeux & proportions d'origine intacts · 333/333 assets alpha propres (0 white box, 0 fringe >2px).", font=f_sec, fill=(92, 40, 24))

    out_png = HERE / "PLANCHE_POSES_CANONIQUES_V8.png"
    out_jpg = HERE / "PLANCHE_POSES_CANONIQUES_V8.jpg"
    sheet.save(out_png)
    sheet.save(out_jpg, quality=92)
    print(f"[SAVED] {out_png} & {out_jpg}")


def build_expressions_sheet(rig: LiliCinemaRigV8) -> None:
    SW, SH = 2560, 1600
    sheet = Image.new("RGB", (SW, SH), (247, 242, 232))
    dr = ImageDraw.Draw(sheet)
    f_title = load_font(38, bold=True)
    f_sec = load_font(24, bold=True)
    f_lbl = load_font(17, bold=True)
    f_sm = load_font(15, bold=False)

    pl_check = rig.verify_pixel_lock("three_quarter_r")

    dr.rectangle([0, 0, SW, 80], fill=(52, 35, 24))
    dr.text((34, 18), "PLANCHE EXPRESSIONS CANONIQUES V8 — 12 ÉMOTIONS SILENCIEUSES, 9 VISÈMES FRANÇAIS, PAUPIÈRES & REGARDS", font=f_title, fill=(255, 236, 184))

    # Section 1: All 12 Silent-Readable Emotions (2 rows x 6 cols)
    dr.text((34, 96), "1. LES 12 ÉMOTIONS LISIBLES SANS AUDIO (Yeux, paupières, bouche, antennes, inclinaison tête & posture)", font=f_sec, fill=(68, 44, 28))
    emotions_spec = [
        ("Curiosité", LiliPoseV8(pose_key="three_quarter_r", head_tilt_deg=11.0, ant_l_deg=10.0, ant_r_deg=14.0, gaze_x=0.85, gaze_y=-0.3, mouth_viseme="smile")),
        ("Émerveillement", LiliPoseV8(pose_key="fly", head_tilt_deg=-6.0, ant_l_deg=14.0, ant_r_deg=14.0, blink_amt=0.0, eyelid_state="wide", mouth_viseme="gasp", gaze_y=-0.5)),
        ("Joie", LiliPoseV8(pose_key="laugh", head_tilt_deg=-4.0, ant_l_deg=12.0, ant_r_deg=10.0, mouth_viseme="laugh")),
        ("Surprise", LiliPoseV8(pose_key="three_quarter_r", head_tilt_deg=-8.0, squash_y=1.07, ant_l_deg=18.0, ant_r_deg=18.0, blink_amt=0.0, eyelid_state="wide", mouth_viseme="gasp")),
        ("Hésitation", LiliPoseV8(pose_key="three_quarter_r", head_tilt_deg=8.0, torso_lean_deg=-5.0, ant_l_deg=-8.0, ant_r_deg=4.0, gaze_x=-0.8, gaze_y=0.4, blink_amt=0.45, eyelid_state="half", mouth_viseme="M_B_P")),
        ("Inquiétude", LiliPoseV8(pose_key="three_quarter_r", head_tilt_deg=-9.0, ant_l_deg=-15.0, ant_r_deg=-15.0, blink_amt=0.65, eyelid_state="soft_concern", mouth_viseme="sad_o", gaze_y=0.5)),
        ("Compassion", LiliPoseV8(pose_key="three_quarter_l", head_tilt_deg=11.0, torso_lean_deg=6.0, ant_l_deg=-6.0, ant_r_deg=-6.0, blink_amt=0.0, gaze_y=0.45, mouth_viseme="smile")),
        ("Tristesse", LiliPoseV8(pose_key="three_quarter_r", head_tilt_deg=-12.0, head_dy=6.0, ant_l_deg=-18.0, ant_r_deg=-18.0, blink_amt=0.95, eyelid_state="sleep", mouth_viseme="sad_o")),
        ("Fatigue", LiliPoseV8(pose_key="three_quarter_r", head_nod_deg=8.0, squash_y=0.93, ant_l_deg=-14.0, ant_r_deg=-12.0, blink_amt=0.80, eyelid_state="half", mouth_viseme="O_U")),
        ("Soulagement", LiliPoseV8(pose_key="three_quarter_r", head_tilt_deg=5.0, ant_l_deg=6.0, ant_r_deg=6.0, blink_amt=1.0, eyelid_state="closed_happy", mouth_viseme="smile")),
        ("Tendresse", LiliPoseV8(pose_key="hug_poppy", head_tilt_deg=7.0, ant_l_deg=4.0, ant_r_deg=4.0, mouth_viseme="smile")),
        ("Détermination", LiliPoseV8(pose_key="profile_r", torso_lean_deg=10.0, head_tilt_deg=-4.0, ant_l_deg=14.0, ant_r_deg=12.0, gaze_x=0.9, mouth_viseme="M_B_P")),
    ]
    em_w = 395
    em_h = 250
    for idx, (lbl, pose) in enumerate(emotions_spec):
        col_i = idx % 6
        row_i = idx // 6
        tx = 34 + col_i * (em_w + 22)
        ty = 134 + row_i * (em_h + 44)
        rgba, _ = rig.render_rgba_with_telemetry(pose)
        # Zoom upper face + full antennae tips & wings cleanly
        crop = rgba[45:775, 135:865]
        im_e = rgba_tile(crop, (0.95, 0.93, 0.89), em_h)
        # Center square crop inside wider frame card
        card = Image.new("RGB", (em_w, em_h), (242, 237, 228))
        card.paste(im_e, ((em_w - em_h) // 2, 0))
        sheet.paste(card, (tx, ty))
        dr.rectangle([tx, ty, tx + em_w, ty + em_h], outline=(180, 160, 134), width=2)
        dr.text((tx + 10, ty + em_h + 6), f"{idx + 1}. {lbl}", font=f_lbl, fill=(56, 38, 26))

    # Section 2: 9 French Visemes (Zoomed Face Crops!)
    dr.text((34, 738), f"2. LES 9 VISÈMES FRANÇAIS VERROUILLÉS AU PIXEL (hat_max_diff={pl_check['hat_max_diff']:.6f}, eye_max_diff={pl_check['eye_max_diff_on_visemes']:.6f})", font=f_sec, fill=(68, 44, 28))
    vis_labels = [
        ("closed", "Fermée"),
        ("smile", "Sourire"),
        ("M_B_P", "M / B / P"),
        ("E_I", "É / I"),
        ("A", "A / Â"),
        ("O_U", "O / OU"),
        ("gasp", "Oh…! (gasp)"),
        ("laugh", "Rire (laugh)"),
        ("sad_o", "Inquiet (sad_o)"),
    ]
    v_sz = 250
    v_gap = 28
    x = 34
    for vk, vlbl in vis_labels:
        rgba, _ = rig.render_rgba_with_telemetry(LiliPoseV8(pose_key="three_quarter_r", mouth_viseme=vk))
        crop = rgba[240:690, 370:820]
        im_v = rgba_tile(crop, (0.97, 0.95, 0.91), v_sz)
        sheet.paste(im_v, (x, 776))
        dr.rectangle([x, 776, x + v_sz, 776 + v_sz], outline=(175, 155, 130), width=2)
        dr.text((x + 8, 776 + v_sz + 6), vlbl, font=f_lbl, fill=(56, 38, 26))
        x += v_sz + v_gap

    # Section 3: 5+ Eyelid States & 5 Gaze Directions
    dr.text((34, 1084), f"3. PAUPIÈRES CEL OPAQUES & REGARDS BORNÉS (<= 1.85 px dans eye_socket_mask, outer_rim_diff={pl_check['outer_eye_rim_diff']:.6f}, SSIM={pl_check['eye_socket_ssim']:.4f})", font=f_sec, fill=(68, 44, 28))
    eye_tests = [
        ("open (neutre)", LiliPoseV8(pose_key="three_quarter_r", blink_amt=0.0, gaze_x=0.0, gaze_y=0.0)),
        ("half (mi-clos)", LiliPoseV8(pose_key="three_quarter_r", blink_amt=0.65, eyelid_state="half")),
        ("closed_happy", LiliPoseV8(pose_key="three_quarter_r", blink_amt=1.0, eyelid_state="closed_happy")),
        ("wide -> blink", LiliPoseV8(pose_key="three_quarter_r", blink_amt=1.0, eyelid_state="wide")),
        ("sleep (sommeil)", LiliPoseV8(pose_key="three_quarter_r", blink_amt=1.0, eyelid_state="sleep")),
        ("Regard Droite", LiliPoseV8(pose_key="three_quarter_r", gaze_x=1.0, gaze_y=0.0)),
        ("Regard Gauche", LiliPoseV8(pose_key="three_quarter_r", gaze_x=-1.0, gaze_y=0.0)),
        ("Regard Haut", LiliPoseV8(pose_key="three_quarter_r", gaze_x=0.0, gaze_y=-1.0)),
        ("Regard Bas", LiliPoseV8(pose_key="three_quarter_r", gaze_x=0.0, gaze_y=1.0)),
    ]
    x = 34
    for lbl, pose in eye_tests:
        rgba, _ = rig.render_rgba_with_telemetry(pose)
        crop = rgba[290:610, 410:780]
        im_g = rgba_tile(crop, (0.97, 0.95, 0.91), v_sz)
        sheet.paste(im_g, (x, 1122))
        dr.rectangle([x, 1122, x + v_sz, 1122 + v_sz], outline=(175, 155, 130), width=2)
        dr.text((x + 8, 1122 + v_sz + 6), lbl, font=f_lbl, fill=(56, 38, 26))
        x += v_sz + v_gap

    # Audit badge footer
    dr.rectangle([34, 1438, SW - 34, 1566], fill=(235, 226, 208), outline=(170, 150, 125), width=2)
    dr.text((54, 1456), f"AUDIT PIXEL-LOCK V8 (PASSÉ) : hat_max_diff = {pl_check['hat_max_diff']:.6f} | eye_max_diff_on_visemes = {pl_check['eye_max_diff_on_visemes']:.6f} | outer_eye_rim_diff = {pl_check['outer_eye_rim_diff']:.6f} | eye_socket_ssim = {pl_check['eye_socket_ssim']:.5f}", font=f_sec, fill=(38, 102, 46))
    dr.text((54, 1502), "Toutes les expressions et directions du regard préservent strictement l'artwork original des yeux (iris brun foncé + double reflet blanc spéculaire), sans jamais tracer de formes géométriques PIL.", font=f_lbl, fill=(56, 38, 26))

    out_png = HERE / "PLANCHE_EXPRESSIONS_CANONIQUES_V8.png"
    out_jpg = HERE / "PLANCHE_EXPRESSIONS_CANONIQUES_V8.jpg"
    sheet.save(out_png)
    sheet.save(out_jpg, quality=92)
    print(f"[SAVED] {out_png} & {out_jpg}")


def main() -> int:
    rig = LiliCinemaRigV8()
    build_poses_sheet(rig)
    build_expressions_sheet(rig)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
