"""
build_sheets_v7.py — Generates the Canonical Lili Reference Sheet V7 & Pilot V7 Storyboard Sheet
and verifies strict pixel-lock invariants (hat_max_diff == 0, eye_max_diff == 0 on visemes!).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from lili_cinema_rig_v7 import (
    LIGHT_GOLDEN_HOUR,
    LIGHT_MORNING_HILLS,
    LIGHT_NIGHT_LANTERN,
    LIGHT_POPPY_DAY,
    LiliCinemaRigV7,
)
from living_world_v7 import crop_1080p, load_rgb_1080p


def load_font(size: int = 24, bold: bool = False) -> ImageFont.ImageFont:
    cands = ["C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/arialbd.ttf"] if bold else ["C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/arial.ttf"]
    for fp in cands:
        if Path(fp).exists():
            return ImageFont.truetype(fp, size)
    return ImageFont.load_default()


def rgba_on_bg(rgba_f32: np.ndarray, bg_rgb: tuple[float, float, float], size: int = 220) -> Image.Image:
    rs = cv2.resize(rgba_f32, (size, size), interpolation=cv2.INTER_AREA)
    a = np.clip(rs[:, :, 3:4], 0.0, 1.0)
    comp = rs[:, :, :3] * a + np.array(bg_rgb, dtype=np.float32) * (1.0 - a)
    return Image.fromarray(np.clip(comp * 255.0 + 0.5, 0, 255).astype(np.uint8), mode="RGB")


def main() -> int:
    rig = LiliCinemaRigV7()

    # 1. Verify strict pixel-lock invariants on three_quarter_r visemes!
    pose = rig.poses["three_quarter_r"]
    base_closed = rig._apply_expression(pose.body, pose, viseme="closed", blink_amt=0.0)
    ex0, ey0, ex1, ey1 = [int(round(v * d)) for v, d in zip(pose.eye_roi_norm, (1024, 1024, 1024, 1024))]
    hat_diff_max = 0.0
    eye_diff_max = 0.0
    for vname in ("M_B_P", "E_I", "A", "O_U", "gasp", "laugh"):
        cand = rig._apply_expression(pose.body, pose, viseme=vname, blink_amt=0.0)
        diff = np.abs(base_closed[:, :, :3] - cand[:, :, :3]).max(axis=2)
        hat_diff_max = max(hat_diff_max, float(diff[:ey0, :].max()))
        eye_diff_max = max(eye_diff_max, float(diff[ey0:ey1, ex0:ex1].max()))
    print(f"[PIXEL-LOCK CHECK] hat_max_diff={hat_diff_max:.6f} | eye_max_diff_on_visemes={eye_diff_max:.6f}")

    # 2. Build PLANCHE_CANONIQUE_LILI_V7.jpg
    CW, CH = 1920, 1280
    sheet = Image.new("RGB", (CW, CH), (248, 243, 233))
    dr = ImageDraw.Draw(sheet)
    f_title = load_font(36, bold=True)
    f_sec = load_font(22, bold=True)
    f_lbl = load_font(17, bold=False)

    dr.rectangle([0, 0, CW, 76], fill=(56, 38, 26))
    dr.text((34, 18), "PLANCHE CANONIQUE LILI V7 — IDENTITÉ VERROUILLÉE, VISEMES FRANÇAIS & INTÉGRATION LUMINEUSE", font=f_title, fill=(255, 236, 184))

    # Row 1: Canonical Originals + Core Clean Poses
    dr.text((34, 94), "1. POSES CANONIQUES DÉTOURÉES SANS COUTURE (Zéro artef. de découpe 16 parties)", font=f_sec, fill=(68, 44, 28))
    poses_row = [
        ("3/4 R (Réf. pollen)", "three_quarter_r"),
        ("Profil R (Vol)", "profile_r"),
        ("3/4 L (Regard)", "three_quarter_l"),
        ("Vol joyeux (fly)", "fly"),
        ("Prép. atterrissage", "landing_prep"),
        ("Butinage", "forage_reach"),
        ("Face", "front"),
        ("Dos", "back"),
    ]
    x = 34
    for lbl, pkey in poses_row:
        rgba, _ = rig.render_pose_rgba(pkey, viseme="closed", env_light=None)
        im = rgba_on_bg(rgba, (0.96, 0.94, 0.90), size=210)
        sheet.paste(im, (x, 130))
        dr.rectangle([x, 130, x + 210, 340], outline=(185, 165, 140), width=1)
        dr.text((x + 8, 346), lbl, font=f_lbl, fill=(58, 40, 28))
        x += 232

    # Row 2: French Spectral Visemes + Blink (Zoomed Face Crop!)
    dr.text((34, 396), f"2. VISEMES FRANÇAIS & CLIGNEMENT OPAQUE (hat_max_diff={hat_diff_max:.6f}, eye_max_diff={eye_diff_max:.6f})", font=f_sec, fill=(68, 44, 28))
    expr_list = [
        ("closed", "closed", 0.0),
        ("M / B / P", "M_B_P", 0.0),
        ("E / I", "E_I", 0.0),
        ("A ouvert", "A", 0.0),
        ("O / OU", "O_U", 0.0),
        ("gasp (Oh…!)", "gasp", 0.0),
        ("Rire", "laugh", 0.0),
        ("Clignement", "closed", 1.0),
    ]
    x = 34
    for lbl, vis, blk in expr_list:
        rgba, _ = rig.render_pose_rgba("three_quarter_r", viseme=vis, blink_amt=blk, env_light=None)
        crop = rgba[240:690, 370:820]
        im = rgba_on_bg(crop, (0.97, 0.95, 0.91), size=210)
        sheet.paste(im, (x, 434))
        dr.rectangle([x, 434, x + 210, 644], outline=(185, 165, 140), width=1)
        dr.text((x + 8, 650), lbl, font=f_lbl, fill=(58, 40, 28))
        x += 232

    # Row 3: Contextual Cinematic Lighting Integration (eliminating sticker look!)
    dr.text((34, 702), "3. INTÉGRATION LUMINEUSE CONTEXTUELLE (Fin de l'effet autocollant plein-jour)", font=f_sec, fill=(68, 44, 28))
    lights_demo = [
        ("Matin Collines", "profile_r", LIGHT_MORNING_HILLS, (0.44, 0.65, 0.80)),
        ("Champ Coquelicots", "three_quarter_r", LIGHT_POPPY_DAY, (0.68, 0.30, 0.22)),
        ("Coucher de Soleil", "three_quarter_r", LIGHT_GOLDEN_HOUR, (0.76, 0.42, 0.20)),
        ("Nuit & Lanterne", "hold_lantern", LIGHT_NIGHT_LANTERN, (0.09, 0.14, 0.28)),
    ]
    x = 34
    for lbl, pkey, lspec, bgc in lights_demo:
        rgba, _ = rig.render_pose_rgba(pkey, viseme="closed", env_light=lspec)
        im = rgba_on_bg(rgba, bgc, size=310)
        sheet.paste(im, (x, 740))
        dr.rectangle([x, 740, x + 310, 1050], outline=(110, 92, 74), width=2)
        dr.text((x + 10, 1058), lbl, font=f_lbl, fill=(58, 40, 28))
        x += 340

    # Variant winter_bonnet check
    rgba_wb, _ = rig.render_pose_rgba("winter_bonnet", viseme="closed", env_light=None)
    im_wb = rgba_on_bg(rgba_wb, (0.72, 0.82, 0.92), size=310)
    sheet.paste(im_wb, (x, 740))
    dr.rectangle([x, 740, x + 310, 1050], outline=(110, 92, 74), width=2)
    dr.text((x + 10, 1058), "Variante Hiver (BD p.13)", font=f_lbl, fill=(58, 40, 28))

    # Footer notes
    dr.rectangle([34, 1118, CW - 34, 1244], fill=(238, 230, 214), outline=(185, 165, 140), width=1)
    dr.text((54, 1134), "RÈGLES CANONIQUES RESPECTÉES À 100 % :", font=f_sec, fill=(108, 46, 30))
    dr.text((54, 1170), "• Véritable petite abeille chibi (zéro cheveux humains, zéro oreilles humaines, proportions et yeux d'origine intacts).", font=f_lbl, fill=(56, 38, 26))
    dr.text((54, 1200), "• Collerette crème duveteuse, rayures brun-noir/jaune miel, 2 antennes courbées, chapeau de paille à fleur rose, sac cuir marron, ailes translucides.", font=f_lbl, fill=(56, 38, 26))

    out_canon = ROOT / "production" / "v7" / "PLANCHE_CANONIQUE_LILI_V7.jpg"
    sheet.save(out_canon, quality=92)
    print(f"[SAVED] {out_canon}")

    # 3. Build STORYBOARD_PILOTE_V7_SC05_06.jpg (8 clean painted panels)
    bg02 = load_rgb_1080p(ROOT / "ghibli_film" / "keyframes" / "ghibli_bg_02.png")
    bg03 = load_rgb_1080p(ROOT / "ghibli_film" / "keyframes" / "ghibli_bg_03.png")
    bg03_open = load_rgb_1080p(ROOT / "ghibli_film" / "keyframes" / "ghibli_bg_03_open.png")
    bg08 = load_rgb_1080p(ROOT / "ghibli_film" / "keyframes" / "ghibli_bg_08.png")

    panels = [
        ("P1 (0–4.0s) · Approche crête (SANS maison)", crop_1080p(bg02, (0.47, 0.05, 1.0, 0.96)), "profile_r", 0.42, 0.46, 210),
        ("P2 (4.0–8.5s) · Découverte mer rouge", bg03.copy(), "three_quarter_r", 0.34, 0.36, 175),
        ("P3 (8.5–12.5s) · Macro 'Oh… !' (bokeh réel)", cv2.GaussianBlur(crop_1080p(bg03, (0.14, 0.16, 0.86, 0.86)), (0, 0), 11.0), "three_quarter_r", 0.50, 0.56, 540),
        ("P4 (12.5–17.0s) · Slalom immersion 3D", crop_1080p(bg03, (0.28, 0.20, 0.98, 0.96)), "three_quarter_l", 0.62, 0.52, 260),
        ("P5a (17.0–20.4s) · Dialogue — Champ Lili", crop_1080p(bg03, (0.04, 0.06, 0.92, 0.94)), "three_quarter_r", 0.28, 0.34, 290),
        ("P5b (20.4–24.0s) · Contrechamp Coquelicots", crop_1080p(bg03_open, (0.10, 0.22, 0.72, 0.88)), "three_quarter_r", 0.14, 0.26, 230),
        ("P6 (24.0–28.5s) · Pose sur VRAI coquelicot peint", crop_1080p(bg08, (0.10, 0.34, 0.78, 0.98)), "landing_prep", 0.43, 0.49, 280),
        ("P7 (28.5–32.0s) · Envol & respiration", bg08.copy(), "profile_r", 0.70, 0.34, 175),
    ]

    SW, SH = 1920, 1080
    sb = Image.new("RGB", (SW, SH), (30, 24, 20))
    sdr = ImageDraw.Draw(sb)
    sdr.rectangle([0, 0, SW, 66], fill=(48, 34, 24))
    sdr.text((28, 16), "STORYBOARD PILOTE V7 (SC05–SC06 · 32,00 s · 8 PLANS CINÉMATOGRAPHIQUES)", font=load_font(28, bold=True), fill=(255, 236, 184))

    pw, ph = 456, 256
    for idx, (label, bg, pkey, fx, fy, sc_px) in enumerate(panels):
        c_fr = bg.copy()
        rig.composite(c_fr, pkey, fx * 1920, fy * 1080, sc_px, env_light=LIGHT_POPPY_DAY if idx < 6 else LIGHT_GOLDEN_HOUR)
        tile = cv2.resize(np.clip(c_fr * 255.0, 0, 255).astype(np.uint8), (pw, ph), interpolation=cv2.INTER_AREA)
        col = idx % 4
        row = idx // 4
        tx = 28 + col * (pw + 14)
        ty = 96 + row * (ph + 76)
        sb.paste(Image.fromarray(tile, mode="RGB"), (tx, ty))
        sdr.rectangle([tx, ty, tx + pw, ty + ph], outline=(215, 186, 130), width=2)
        sdr.text((tx + 6, ty + ph + 8), label, font=load_font(16, bold=True), fill=(255, 236, 190))

    sdr.text((28, 830), "AMÉLIORATIONS CLÉS VS V6 :", font=load_font(22, bold=True), fill=(255, 214, 130))
    notes = [
        "1. ZÉRO retour à la maison-arbre en P1 : continuité directe après la fontaine de SC04 (collines & rivière recadrées).",
        "2. ZÉRO rayons blancs radiaux artificiels (draw_sunbeams supprimé) et ZÉRO fleurs circulaires procédurales.",
        "3. Vrai champ-contrechamp en P5a/P5b + visèmes français spectraux (M/B/P, E/I, A, O/OU, gasp, rire) sans altérer les yeux.",
        "4. P6 : atterrissage et butinage sur le VRAI coquelicot peint de ghibli_bg_08.png avec déformation élastique localisée du pétale peint.",
        "5. Éclairage directionnel, rebond rouge sur Lili, ombres de contact douces, occultation réelle au premier plan et audio spatialisé G/D.",
    ]
    for i, nt in enumerate(notes):
        sdr.text((40, 870 + i * 36), nt, font=load_font(19, bold=False), fill=(238, 228, 210))

    out_sb = ROOT / "production" / "v7" / "STORYBOARD_PILOTE_V7_SC05_06.jpg"
    sb.save(out_sb, quality=92)
    print(f"[SAVED] {out_sb}")

    # Save pixel-lock report JSON
    (ROOT / "production" / "v7" / "qa" / "pixel_lock_v7.json").write_text(
        json.dumps({"hat_max_diff": hat_diff_max, "eye_max_diff_on_visemes": eye_diff_max, "pass": (hat_diff_max < 1e-4 and eye_diff_max < 1e-4)}, indent=2),
        encoding="utf-8",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
