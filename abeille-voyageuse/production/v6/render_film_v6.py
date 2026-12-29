"""
render_film_v6.py — M5 Full Film Production Renderer (Scenes 01–20 + Credits, 1080p30 CFR)
for L'Abeille Voyageuse V6.

Capabilities:
  - Voice-driven scene pacing measured directly from `audio_v6/voice_manifest.json`
  - Zero-duplication direct integration of M4's `pilote_coquelicots_v6/handoff/`
    (`sc_05_raw.mp4`, `sc_06_raw.mp4`, `stem_*_v6.wav`, `handoff_timings.json`)
  - True 16-part articulated 2D cel animation (`PoseBankV6`, `LiliRigV6`) with
    decoupled On-1s / On-2s / On-3s cadence, 2f/2f/3f opaque cel blinks, Spring1D overlap,
    and non-destructive lip-sync across all 10 orientations & canonical variants
    (`winter_bonnet`, `hold_lantern`, `back`, `low_angle`, `high_angle`, `profile_l/r`, etc.)
  - 7-layer living multiplane backgrounds (`LivingSceneStage`), animated secondary cast
    (`tulipes`, `marguerites`, `roses`, `fleur_rose`, `lapin`, `oiseau_bleu`, `poussin`,
    `coccinelle`, `ecureuil`, `bee_friend`, `butterfly_orange`, `butterfly_purple`,
    `vieux_tournesol` lip-sync pair), BD p. 12 3 medallions & still life, p. 13 4 seasons,
    p. 14 golden heart trail, and p. 15 verbatim credits
  - Crash-resilient JSON checkpointing (`checkpoints/v6_film.json`), `--only` / `--force` /
    `--dry-run` / `--assemble-only`, atomic `.tmp` writes + `ffprobe` validation
  - Exact per-scene A/V duration lock (`abs(a_dur - v_dur) <= 1/30 s`) and single-pass
    continuous 48 kHz PCM master audio (`-16.0 LUFS`, `TP <= -1.0 dBTP`) + 21 MP4 chapters

Exclusively uses `.venv` packages (`cv2`, `PIL`, `numpy`, `wave`, `ffmpeg`/`ffprobe`, stdlib).
"""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import math
import multiprocessing
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]  # abeille-voyageuse/
REPO = ROOT.parent

if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from audio_v6 import (
    SR_48K,
    AudioLayerSpec,
    get_audio_duration_s,
    hysteresis_gate,
    load_smooth_amp,
    master_loudnorm_two_pass,
    mix_multilayer_audio,
    pad_or_trim_samples,
    read_wav_f32,
    synthesize_brook_ambience,
    synthesize_chime,
    synthesize_night_crickets,
    synthesize_petal_rustle,
    synthesize_wing_flutter,
    write_wav_pcm16,
)
from lili_rig_v6 import (
    LiliArticulatedPoseV6,
    LiliRigV6,
    Spring1D,
    hermite_eval,
    natural_blink_curve,
)
from multiplane_v6 import (
    ArticulatedFlower,
    BendingPoppyFlower,
    CutsManifest,
    DriftingCloud,
    FPS,
    H,
    LivingSceneStage,
    SecondarySpriteActor,
    W,
    add_glow_particles,
    apply_film_grade,
    composite_rgba,
    draw_particles,
    draw_pollen_slipstream,
    draw_shooting_star,
    load_depth_map,
    load_rgb_1080p,
    load_rgba_f32,
    smootherstep,
    smoothstep,
)
from pose_library_v6 import PoseBankV6

DECOUPAGE_PATH = ROOT / "production" / "scenario" / "DECOUPAGE_20_SCENES_FINAL.json"
VOICE_MANIFEST_PATH = ROOT / "production" / "audio_v6" / "voice_manifest.json"
HANDOFF_DIR = ROOT / "production" / "scenes" / "pilote_coquelicots_v6" / "handoff"
PILOT_V6_DIR = ROOT / "production" / "scenes" / "pilote_coquelicots_v6"

FILM_DIR = ROOT / "production" / "scenes" / "film_v6"
TMP_DIR = FILM_DIR / "_tmp"
SFX_CACHE_DIR = FILM_DIR / "_sfx_cache"
AUDIO_V6_DIR = ROOT / "production" / "audio_v6"
CKPT_PATH = ROOT / "production" / "checkpoints" / "v6_film.json"
MASTER_MP4 = ROOT / "production" / "masters" / "L_Abeille_Voyageuse_Film_Animation_2D_1080p30_V6.mp4"

PLATES_DIR = ROOT / "production" / "scenes" / "new_plates"
KF_DIR = ROOT / "ghibli_film" / "keyframes"
DP_DIR = ROOT / "ghibli_film" / "depth_maps"
ASSETS_2D_DIR = ROOT / "assets" / "anime_2d"
PILOT_CH06_DIR = ROOT / "assets" / "pilot_ch06"
OST_DIR = ROOT / "ghibli_film" / "audio" / "ost"
AUDIO_DIR = ROOT / "assets" / "audio"

SAMPLES_PER_FRAME = SR_48K // FPS  # 1600 exact


# ---------------------------------------------------------------------------
# Atomic JSON, FFprobe, Font & Image Helpers
# ---------------------------------------------------------------------------

def atomic_write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


def atomic_write_text(path: Path, txt: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(txt, encoding="utf-8")
    os.replace(tmp, path)


def load_font(size: int = 44, bold: bool = False) -> ImageFont.ImageFont:
    cands = (
        ["C:/Windows/Fonts/georgia.ttf", "C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/arialbd.ttf"]
        if not bold
        else ["C:/Windows/Fonts/georgiab.ttf", "C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/arialbd.ttf"]
    )
    for fp in cands:
        if Path(fp).exists():
            try:
                return ImageFont.truetype(fp, size)
            except OSError:
                pass
    return ImageFont.load_default()


def ffprobe_video_summary(path: Path) -> dict[str, Any]:
    raw = subprocess.check_output(
        ["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)],
        text=True,
    )
    d = json.loads(raw)
    v = next((s for s in d.get("streams", []) if s.get("codec_type") == "video"), {})
    a = next((s for s in d.get("streams", []) if s.get("codec_type") == "audio"), {})
    return {
        "width": v.get("width"),
        "height": v.get("height"),
        "r_frame_rate": v.get("r_frame_rate"),
        "codec_name": v.get("codec_name"),
        "pix_fmt": v.get("pix_fmt"),
        "nb_frames": int(v["nb_frames"]) if str(v.get("nb_frames", "")).isdigit() else 0,
        "v_dur": float(v.get("duration", 0.0) or 0.0),
        "a_dur": float(a.get("duration", 0.0) or 0.0),
        "a_sr": int(a["sample_rate"]) if str(a.get("sample_rate", "")).isdigit() else 0,
        "a_ch": a.get("channels"),
    }


def open_scene_encoder(tmp_mp4: Path, wav_path: Path, crf: int = 15) -> subprocess.Popen:
    cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
        "-i", str(wav_path),
        "-c:v", "libx264", "-profile:v", "high", "-level", "4.1",
        "-crf", str(crf), "-preset", "medium", "-pix_fmt", "yuv420p",
        "-r", str(FPS), "-video_track_timescale", "15360",
        "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
        "-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-ac", "2",
        "-shortest", "-movflags", "+faststart",
        str(tmp_mp4),
    ]
    return subprocess.Popen(cmd, stdin=subprocess.PIPE)


# ---------------------------------------------------------------------------
# Clean PoseBank, Lip-Sync Graft & Animated Secondary Cast
# ---------------------------------------------------------------------------

def prepare_clean_pose_bank() -> tuple[PoseBankV6, dict[str, np.ndarray], np.ndarray]:
    bank = PoseBankV6()
    full_baskets: dict[str, np.ndarray] = {}
    for oname in bank.available_orientations():
        assets = bank.get_orientation(oname, "default")
        if "basket" in assets.parts:
            full_baskets[oname] = assets.parts["basket"].copy()

    tqr = bank.get_orientation("three_quarter_r", "default")
    leg_r = tqr.parts["leg_r"].copy()
    fade_w = np.ones((leg_r.shape[1],), dtype=np.float32)
    fade_w[484:490] = np.linspace(1.0, 0.0, 6, dtype=np.float32)
    fade_w[490:] = 0.0
    leg_r[:, :, 3] *= fade_w[None, :]
    tqr.parts["leg_r"] = leg_r

    clean_arm_r = tqr.parts["arm_r"].copy()
    arm_mask = (clean_arm_r[:, :, 3] > 0.08).astype(np.uint8)
    n_lbl, lbls, stats, _ = cv2.connectedComponentsWithStats(arm_mask, connectivity=8)
    if n_lbl > 2:
        main_lbl = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
        clean_arm_r[:, :, 3] *= (lbls == main_lbl).astype(np.float32)
    tqr.parts["arm_r"] = clean_arm_r

    # Illustrated parchment map prop in right paw for sc_11 / sc_18 (never a blank rectangle)
    ps = tqr.parts["torso"].shape[0]
    pil_map = Image.new("RGBA", (ps, ps), (0, 0, 0, 0))
    dr_m = ImageDraw.Draw(pil_map)
    mx0, my0, mx1, my1 = int(ps * 0.755), int(ps * 0.545), int(ps * 0.892), int(ps * 0.652)
    # Rolled outer border & warm cream parchment body
    dr_m.rounded_rectangle((mx0, my0, mx1, my1), radius=10, fill=(244, 228, 188, 255), outline=(122, 79, 43, 255), width=4)
    dr_m.rounded_rectangle((mx0 + 6, my0 + 6, mx1 - 6, my1 - 6), radius=6, outline=(176, 134, 86, 220), width=2)
    # Center fold crease
    mid_x = (mx0 + mx1) // 2
    dr_m.line([(mid_x, my0 + 6), (mid_x, my1 - 6)], fill=(192, 158, 112, 190), width=2)
    # Tiny green hills & meadow doodles
    dr_m.arc((mx0 + 16, my0 + 18, mx0 + 52, my0 + 42), 180, 360, fill=(104, 148, 72, 230), width=3)
    dr_m.ellipse((mx1 - 40, my0 + 16, mx1 - 24, my0 + 30), fill=(116, 162, 82, 220))
    # Dotted sepia route trail
    trail_pts = [(mx0 + 22, my1 - 22), (mx0 + 44, my1 - 36), (mid_x + 4, my0 + 46), (mx1 - 42, my1 - 26), (mx1 - 22, my0 + 44)]
    for ti in range(len(trail_pts) - 1):
        p0, p1 = trail_pts[ti], trail_pts[ti + 1]
        for k in range(3):
            u0 = k / 3.0
            u1 = (k + 0.55) / 3.0
            dr_m.line(
                [(p0[0] + (p1[0] - p0[0]) * u0, p0[1] + (p1[1] - p0[1]) * u0),
                 (p0[0] + (p1[0] - p0[0]) * u1, p0[1] + (p1[1] - p0[1]) * u1)],
                fill=(132, 74, 38, 235), width=3,
            )
    # Crisp red X destination mark
    rx, ry = mx1 - 22, my0 + 40
    dr_m.line([(rx - 8, ry - 8), (rx + 8, ry + 8)], fill=(208, 46, 38, 255), width=4)
    dr_m.line([(rx - 8, ry + 8), (rx + 8, ry - 8)], fill=(208, 46, 38, 255), width=4)
    tqr.parts["prop_map"] = np.asarray(pil_map, dtype=np.float32) / 255.0
    tqr.pivots["prop_map"] = (float(ps * 0.770), float(ps * 0.625))

    return bank, full_baskets, clean_arm_r


def apply_basket_fill(full_basket: np.ndarray, fill_level: float) -> np.ndarray:
    fill = max(0.0, min(1.0, float(fill_level)))
    if fill >= 0.98:
        return full_basket
    h, w = full_basket.shape[:2]
    ys, xs = np.where(full_basket[:, :, 3] > 0.25)
    if len(ys) == 0:
        return full_basket
    bx0, by0, bx1, by1 = int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())
    cx = 0.5 * (bx0 + bx1)
    cy = by0 + (by1 - by0) * 0.42
    rx = max(12.0, (bx1 - bx0) * 0.42)
    ry = max(8.0, (by1 - by0) * 0.20)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    bowl_mask = np.clip((1.0 - (((xx - cx) / rx) ** 2 + ((yy - cy) / ry) ** 2)) * 3.5, 0.0, 1.0)
    r, g, b, a = full_basket[:, :, 0], full_basket[:, :, 1], full_basket[:, :, 2], full_basket[:, :, 3]
    is_gold = np.clip((r - b - 0.16) / 0.24, 0.0, 1.0) * (a > 0.3).astype(np.float32)
    pollen_mask = (bowl_mask * is_gold)[:, :, None]
    empty_rgb = np.stack([
        np.full((h, w), 0.38, dtype=np.float32),
        np.full((h, w), 0.23, dtype=np.float32),
        np.full((h, w), 0.12, dtype=np.float32),
    ], axis=2)
    reveal = np.clip(fill * 1.15 - np.clip(1.0 - (yy - (cy - ry)) / (2.0 * ry), 0.0, 1.0) * (1.0 - fill), 0.0, 1.0)[:, :, None]
    out = full_basket.copy()
    out[:, :, :3] = full_basket[:, :, :3] * (1.0 - pollen_mask * (1.0 - reveal)) + empty_rgb * (pollen_mask * (1.0 - reveal))
    return out


class SecondaryAnimatedActor:
    """Secondary character/flower with closed / talk / blink RGBA states and organic motion."""

    def __init__(self, closed_path: Path, talk_path: Path | None = None, blink_path: Path | None = None):
        self.closed = load_rgba_f32(closed_path)
        self.talk = load_rgba_f32(talk_path) if (talk_path and talk_path.exists()) else self.closed
        self.blink = load_rgba_f32(blink_path) if (blink_path and blink_path.exists()) else self.closed

    def draw(
        self,
        canvas: np.ndarray,
        cx: float,
        cy: float,
        target_w: float,
        t: float,
        angle_deg: float = 0.0,
        facing: float = 1.0,
        flap_hz: float = 0.0,
        talking: bool = False,
        blinking: bool = False,
        bob_amp: float = 0.0,
        bob_hz: float = 1.5,
        tint: tuple[float, float, float] = (1.0, 1.0, 1.0),
    ) -> list[float]:
        sp = self.blink if blinking else (self.talk if talking else self.closed)
        flap = (0.62 + 0.38 * (math.sin(t * flap_hz * math.pi) ** 2)) if flap_hz > 0.1 else 1.0
        dy = bob_amp * math.sin(t * bob_hz * 2.0 * math.pi) if bob_amp > 0.0 else 0.0
        sy_breathe = 1.0 + 0.015 * math.sin(t * 2.1 + cx * 0.01)
        return composite_rgba(
            canvas, sp, cx, cy + dy, target_w,
            angle_deg=angle_deg, sx_mult=facing * flap, sy_mult=sy_breathe, tint=tint,
        )


def build_lipsync_bg_pair(base_path: Path, open_path: Path, roi_norm: tuple[float, float, float, float]) -> tuple[np.ndarray, np.ndarray]:
    base = load_rgb_1080p(base_path)
    talk = load_rgb_1080p(open_path)
    gb = cv2.cvtColor((np.clip(base, 0, 1) * 255).astype(np.uint8), cv2.COLOR_RGB2GRAY).astype(np.float32)
    gt = cv2.cvtColor((np.clip(talk, 0, 1) * 255).astype(np.uint8), cv2.COLOR_RGB2GRAY).astype(np.float32)
    (dx, dy), _ = cv2.phaseCorrelate(gt, gb)
    if abs(dx) < 12.0 and abs(dy) < 12.0:
        M = np.array([[1.0, 0.0, dx], [0.0, 1.0, dy]], dtype=np.float32)
        talk = cv2.warpAffine(talk, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT_101)

    x0, y0, x1, y1 = int(W * roi_norm[0]), int(H * roi_norm[1]), int(W * roi_norm[2]), int(H * roi_norm[3])
    b_sub, t_sub = base[y0:y1, x0:x1], talk[y0:y1, x0:x1]
    d_roi = np.abs(b_sub - t_sub).mean(axis=2)
    thresh = max(0.08, float(np.percentile(d_roi, 95.5)))
    m_bin = (d_roi > thresh).astype(np.uint8)
    m_bin = cv2.morphologyEx(m_bin, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    m_bin = cv2.morphologyEx(m_bin, cv2.MORPH_CLOSE, np.ones((15, 15), np.uint8))
    n, lbl, st, _ = cv2.connectedComponentsWithStats(m_bin)
    comps = sorted([(int(st[i][4]), i) for i in range(1, n) if st[i][4] > 180], reverse=True)[:3]
    mask = np.zeros((H, W), dtype=np.float32)
    for _, ci in comps:
        mask[y0:y1, x0:x1][lbl == ci] = 1.0
    if not comps:
        return base, talk
    mask = cv2.dilate(mask, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (25, 25)))
    mask = cv2.GaussianBlur(mask, (21, 21), 6.0)[:, :, None]
    return base, base * (1.0 - mask) + talk * mask


class LiliActorDriver:
    """Drives 16-part LiliRigV6 with continuous Spring1D overlap, wings, blinks, & stepped On-2s acting."""

    def __init__(self, rig: LiliRigV6, full_baskets: dict[str, np.ndarray]):
        self.rig = rig
        self.full_baskets = full_baskets
        self.hat_spring = Spring1D(omega=13.0, zeta=0.52, value=0.0)
        self.flower_spring = Spring1D(omega=9.5, zeta=0.44, value=0.0)
        self.ant_l_spring = Spring1D(omega=12.0, zeta=0.45, value=0.0)
        self.ant_r_spring = Spring1D(omega=11.5, zeta=0.46, value=0.0)
        self.backpack_spring = Spring1D(omega=10.5, zeta=0.50, value=0.0)
        self.prop_spring = Spring1D(omega=8.0, zeta=0.42, value=0.0)
        self.wing_phase = 0.0
        self.prev_x: float | None = None
        self.prev_y: float | None = None
        self.pollen_trail: list[tuple[float, float, float]] = []

    def reset(self) -> None:
        for sp in (self.hat_spring, self.flower_spring, self.ant_l_spring, self.ant_r_spring, self.backpack_spring, self.prop_spring):
            sp.reset(0.0)
        self.wing_phase = 0.0
        self.prev_x = None
        self.prev_y = None
        self.pollen_trail.clear()

    def set_basket_fill(self, orientation: str, fill_level: float) -> None:
        if orientation in self.full_baskets:
            assets = self.rig.pose_bank.get_orientation(orientation, "default")
            assets.parts["basket"] = apply_basket_fill(self.full_baskets[orientation], fill_level)

    def step_and_composite(
        self,
        bg_rgb: np.ndarray,
        frame_idx: int,
        t: float,
        cx: float,
        cy: float,
        orientation: str = "three_quarter_r",
        variant: str = "default",
        scale_px: float = 340.0,
        body_tilt_deg: float = 0.0,
        torso_lean_deg: float = 0.0,
        head_tilt_deg: float = 0.0,
        head_nod_deg: float = 0.0,
        arm_l_deg: float = 0.0,
        arm_r_deg: float = 0.0,
        leg_l_deg: float = 0.0,
        leg_r_deg: float = 0.0,
        wing_hz: float = 4.6,
        wing_amp: float = 19.0,
        wing_blur: float = 0.35,
        mouth_open: float = 0.0,
        mouth_viseme: str = "closed",
        blink_centers: list[float] | None = None,
        eyelid_state: str = "closed_happy",
        force_blink: float | None = None,
        pollen_fill: float = 0.0,
        prop_name: str | None = None,
        prop_hand: str = "r",
        rim_strength: float = 0.16,
        rim_color: tuple[float, float, float] = (1.0, 0.92, 0.68),
        tint: tuple[float, float, float] = (1.0, 1.0, 1.0),
        foot_anchor: bool = False,
        acting_step_frames: int = 2,
        emit_slipstream: bool = False,
    ) -> dict[str, Any]:
        dt = 1.0 / float(FPS)
        vx = 0.0 if self.prev_x is None else (cx - self.prev_x) / dt
        vy = 0.0 if self.prev_y is None else (cy - self.prev_y) / dt
        self.prev_x, self.prev_y = cx, cy

        self.wing_phase += wing_hz * 2.0 * math.pi * dt
        w_sin = math.sin(self.wing_phase)
        wing_up = wing_amp * w_sin
        wing_lo = wing_amp * 0.72 * math.sin(self.wing_phase - 0.55)
        w_blur = wing_blur * max(0.0, -math.cos(self.wing_phase))

        hat_b = self.hat_spring.step(max(-8.0, min(8.0, -vy * 0.018)), dt)
        fl_sway = self.flower_spring.step(max(-16.0, min(16.0, -vx * 0.025 + 3.5 * math.sin(t * 2.4))), dt)
        ant_l = self.ant_l_spring.step(max(-18.0, min(18.0, -vx * 0.022 + 4.0 * math.sin(t * 2.8))), dt)
        ant_r = self.ant_r_spring.step(max(-18.0, min(18.0, -vx * 0.020 + 4.0 * math.cos(t * 2.6))), dt)
        bp_dy = self.backpack_spring.step(max(-7.0, min(7.0, -vy * 0.016)), dt)
        prop_sw = self.prop_spring.step(max(-24.0, min(24.0, -vx * 0.045 + 3.0 * math.sin(t * 2.1))), dt)

        blink_amt = force_blink if force_blink is not None else natural_blink_curve(t, blink_centers or [], fps=float(FPS))

        if emit_slipstream and (frame_idx % 2 == 0):
            self.pollen_trail.append((cx - 45.0 * (1.0 if vx >= -5 else -1.0), cy + 16.0, t))
            if len(self.pollen_trail) > 48:
                self.pollen_trail = self.pollen_trail[-48:]
            draw_pollen_slipstream(bg_rgb, self.pollen_trail, t)

        self.set_basket_fill(orientation, pollen_fill)
        pose = LiliArticulatedPoseV6(
            orientation=orientation,
            variant=variant,
            scale_px=scale_px,
            frame_idx=frame_idx,
            acting_step_frames=acting_step_frames,
            body_tilt_deg=body_tilt_deg,
            breath=math.sin(t * 2.4),
            torso_lean_deg=torso_lean_deg,
            head_tilt_deg=head_tilt_deg,
            head_nod_deg=head_nod_deg,
            arm_l_deg=arm_l_deg,
            arm_r_deg=arm_r_deg,
            leg_l_deg=leg_l_deg,
            leg_r_deg=leg_r_deg,
            pollen_fill=0.0,
            prop_name=prop_name,
            prop_hand=prop_hand,
            prop_swing_deg=prop_sw,
            wing_up_deg=wing_up,
            wing_lo_deg=wing_lo,
            wing_blur=w_blur,
            ant_l_deg=ant_l,
            ant_r_deg=ant_r,
            hat_bounce_dy=hat_b,
            hat_flower_sway_deg=fl_sway,
            backpack_bounce_dy=bp_dy,
            mouth_open=mouth_open,
            mouth_viseme=mouth_viseme,
            blink_amt=blink_amt,
            eyelid_state=eyelid_state,
            rim_strength=rim_strength,
            rim_color=rim_color,
            tint=tint,
        )
        return self.rig.composite_onto(bg_rgb, pose, cx, cy, foot_anchor=foot_anchor)


# ---------------------------------------------------------------------------
# Voice-Driven Timing Schedule & Audio Helpers
# ---------------------------------------------------------------------------

def build_sfx_cache() -> dict[str, Path]:
    SFX_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    specs = {
        "wing_cruise": lambda p: synthesize_wing_flutter(p, dur=4.0, wing_hz=134.0),
        "wing_hover": lambda p: synthesize_wing_flutter(p, dur=2.5, wing_hz=128.0),
        "chime_magic": lambda p: synthesize_chime(p, variant="magic", dur=2.8),
        "chime_night": lambda p: synthesize_chime(p, variant="night", dur=3.0),
        "petal_rustle": lambda p: synthesize_petal_rustle(p, dur=0.8),
        "brook": lambda p: synthesize_brook_ambience(p, dur=12.0),
        "crickets": lambda p: synthesize_night_crickets(p, dur=18.0),
    }
    out: dict[str, Path] = {}
    for k, fn in specs.items():
        p = SFX_CACHE_DIR / f"{k}.wav"
        if not p.exists():
            fn(p)
        out[k] = p
    return out


ON_SCREEN_SPEAKERS = {
    "Lili", "Tulipe 1", "Tulipe 2", "Marguerite 1", "Marguerite",
    "Vieux Tournesol", "Fleur rose", "Fleurs", "Papillon violet", "Coquelicots",
}


def compute_scene_schedules(dec: dict[str, Any], voice_manifest: dict[str, Any], handoff: dict[str, Any]) -> list[dict[str, Any]]:
    lines_map = voice_manifest.get("lines", {})
    schedules: list[dict[str, Any]] = []

    for sc in dec["scenes"]:
        sid = sc["scene_id"]
        if sid in ("sc_05", "sc_06"):
            split = handoff["splits"][sid]
            nf = int(split["frame_count"])
            dur_s = nf / float(FPS)
            schedules.append({
                "scene_id": sid,
                "scene_number": sc["scene_number"],
                "title": sc["title"],
                "source_mode": "pilote_v6_handoff",
                "n_frames": nf,
                "duration_s": dur_s,
                "shots": sc.get("camera_shots", []),
                "placed_lines": [],
            })
            continue

        # Voice-driven pacing for v6_render scenes + credits_final
        raw_lines = sc.get("dialogue_lines", [])
        placed: list[dict[str, Any]] = []
        cursor_s = 1.6 if sid != "sc_01" else 4.8  # leave title opening breath in sc_01

        for idx, dl in enumerate(raw_lines):
            tid = dl["v6_tts_id"]
            # Avoid duplicate sentence in sc_01 if tts_s01_narratrice_1 already speaks opening
            vm = lines_map.get(tid)
            if not vm or not Path(vm["wav_path"]).exists():
                raise FileNotFoundError(f"Missing voice WAV for {tid} in {VOICE_MANIFEST_PATH}")
            w_path = Path(vm["wav_path"])
            w_dur = get_audio_duration_s(w_path)
            if sid == "sc_19" and tid == "tts_s19_lili_bzzz":
                # Place Lili's final "Bzzz..." cleanly inside the final poppy return vignette (u_sc >= 0.86 => t >= 30.96s)
                t0 = max(cursor_s + 0.5, 31.10)
            else:
                gap = 1.15 if idx > 0 else 0.0
                t0 = cursor_s + gap
            t1 = t0 + w_dur
            placed.append({
                "v6_tts_id": tid,
                "speaker": dl["speaker"],
                "on_screen": dl["speaker"] in ON_SCREEN_SPEAKERS,
                "wav_path": str(w_path),
                "start_s": round(t0, 4),
                "end_s": round(t1, 4),
                "duration_s": round(w_dur, 4),
            })
            cursor_s = max(cursor_s, t1)

        min_needed = (cursor_s + 2.0) if placed else float(sc["target_duration_s"])
        dur_target = max(float(sc["target_duration_s"]), min_needed)
        # Keep sc_19 at 36.0s (1080f) so poppy return vignette starts at 30.96s (frame 929)
        if sid == "sc_19":
            dur_target = 36.0
        # Keep credits_final cleanly within ending_final_48k.wav (50s shared with sc_20 tail)
        elif sid == "credits_final":
            dur_target = 28.0
        n_frames = max(30, int(round(dur_target * FPS)))
        dur_s = n_frames / float(FPS)

        # Normalize shot boundaries to sum exactly to n_frames
        raw_shots = sc.get("camera_shots", [{"shot": sid, "duration_s": dur_s}])
        raw_sum = sum(float(s["duration_s"]) for s in raw_shots) or dur_s
        shot_bounds: list[dict[str, Any]] = []
        f_cur = 0
        for s_idx, s in enumerate(raw_shots):
            if s_idx == len(raw_shots) - 1:
                f_end = n_frames
            else:
                sf_cnt = max(15, int(round((float(s["duration_s"]) / raw_sum) * n_frames)))
                f_end = min(n_frames - 15 * (len(raw_shots) - 1 - s_idx), f_cur + sf_cnt)
            shot_bounds.append({
                "shot": s["shot"],
                "start_frame": f_cur,
                "end_frame": f_end,
                "start_s": f_cur / float(FPS),
                "end_s": f_end / float(FPS),
            })
            f_cur = f_end

        schedules.append({
            "scene_id": sid,
            "scene_number": sc["scene_number"],
            "title": sc["title"],
            "source_mode": sc["source_mode"],
            "n_frames": n_frames,
            "duration_s": dur_s,
            "shots": shot_bounds,
            "placed_lines": placed,
            "raw_scene": sc,
        })

    return schedules


def build_scene_mouth_curves(sched: dict[str, Any]) -> tuple[dict[str, list[float]], dict[str, list[bool]], list[dict[str, Any]]]:
    """Build per-speaker smooth RMS & hysteresis gates + global on-screen telemetry."""
    nf = sched["n_frames"]
    by_spk_amp: dict[str, list[float]] = {}
    by_spk_gate: dict[str, list[bool]] = {}
    on_screen_intervals: list[dict[str, Any]] = []

    for pl in sched["placed_lines"]:
        spk = pl["speaker"]
        t0, t1 = pl["start_s"], pl["end_s"]
        sf = max(0, int(round(t0 * FPS)))
        ef = min(nf, int(round(t1 * FPS)))
        n_clip = max(1, ef - sf)
        amp_clip = load_smooth_amp(pl["wav_path"], n_clip, fps=FPS, alpha=0.18)
        gate_clip = hysteresis_gate(amp_clip, hi=0.18, lo=0.08, min_hold=2)

        amps = by_spk_amp.setdefault(spk, [0.0] * nf)
        gates = by_spk_gate.setdefault(spk, [False] * nf)
        for li in range(n_clip):
            fi = sf + li
            if fi < nf:
                amps[fi] = max(amps[fi], float(amp_clip[li]))
                gates[fi] = gates[fi] or bool(gate_clip[li])

        if pl["on_screen"]:
            on_screen_intervals.append({
                "speaker": spk,
                "start_s": t0,
                "end_s": t1,
                "start_frame": sf,
                "end_frame": ef,
                "audio_path": pl["wav_path"],
            })

    return by_spk_amp, by_spk_gate, on_screen_intervals


def build_scene_audio_layers(sched: dict[str, Any], sfx: dict[str, Path], bgm_offset_s: float) -> tuple[list[AudioLayerSpec], list[AudioLayerSpec]]:
    """Return (bgm_layers, sfx_and_voice_layers) for a scene so both per-scene and master share exact mix."""
    sid = sched["scene_id"]
    dur_s = sched["duration_s"]
    bgm_layers: list[AudioLayerSpec] = []
    fg_layers: list[AudioLayerSpec] = []

    # BGM choice
    if sid == "sc_01":
        op_wav = OST_DIR / "opening_final_48k.wav"
        bgm_layers.append(AudioLayerSpec(op_wav, delay_s=0.0, offset_s=0.0, duration_s=dur_s, gain=0.52, fade_in_s=0.5, fade_out_s=1.0))
    elif sid == "sc_20":
        ed_wav = OST_DIR / "ending_final_48k.wav"
        split_t = max(8.0, dur_s - 20.0)
        bgm_layers.append(AudioLayerSpec(AUDIO_DIR / "bgm_meadow.mp3", delay_s=0.0, offset_s=bgm_offset_s, duration_s=split_t + 1.0, gain=0.38, loop=True, fade_in_s=0.5, fade_out_s=1.2))
        bgm_layers.append(AudioLayerSpec(ed_wav, delay_s=split_t, offset_s=0.0, duration_s=dur_s - split_t, gain=0.50, fade_in_s=1.2, fade_out_s=0.0))
    elif sid == "credits_final":
        ed_wav = OST_DIR / "ending_final_48k.wav"
        bgm_layers.append(AudioLayerSpec(ed_wav, delay_s=0.0, offset_s=20.0, duration_s=dur_s, gain=0.56, fade_in_s=0.2, fade_out_s=2.2))
    else:
        bgm_layers.append(AudioLayerSpec(AUDIO_DIR / "bgm_meadow.mp3", delay_s=0.0, offset_s=bgm_offset_s, duration_s=dur_s, gain=0.38, loop=True, fade_in_s=0.4, fade_out_s=0.4))

    # Contextual ambience & foley
    if sid in ("sc_01", "sc_02", "sc_03", "sc_07", "sc_08", "sc_09", "sc_10", "sc_12", "sc_15", "sc_17", "sc_20"):
        fg_layers.append(AudioLayerSpec(AUDIO_DIR / "sfx_breeze.mp3", delay_s=0.0, duration_s=dur_s, gain=0.16, loop=True, fade_in_s=0.3, fade_out_s=0.3))
    if sid in ("sc_01", "sc_02", "sc_03", "sc_15", "sc_19", "sc_20"):
        fg_layers.append(AudioLayerSpec(sfx["wing_cruise"], delay_s=2.0, gain=0.26))
    if sid in ("sc_04", "sc_11", "sc_13", "sc_14"):
        fg_layers.append(AudioLayerSpec(sfx["brook"], delay_s=0.0, duration_s=dur_s, gain=0.24 if sid != "sc_11" else 0.36, loop=True, fade_in_s=0.4, fade_out_s=0.4))
    if sid in ("sc_10", "sc_13", "sc_14", "sc_15", "sc_17", "sc_20"):
        fg_layers.append(AudioLayerSpec(sfx["chime_magic"], delay_s=max(1.0, dur_s * 0.48), gain=0.40, fade_out_s=0.4))
    if sid in ("sc_16", "sc_18"):
        fg_layers.append(AudioLayerSpec(sfx["crickets"], delay_s=0.0, duration_s=dur_s, gain=0.30, loop=True, fade_in_s=0.5, fade_out_s=0.5))
    if sid == "sc_18":
        fg_layers.append(AudioLayerSpec(sfx["chime_night"], delay_s=dur_s * 0.35, gain=0.44, fade_out_s=0.5))
        fg_layers.append(AudioLayerSpec(sfx["chime_night"], delay_s=dur_s * 0.62, gain=0.38, fade_out_s=0.5))
    if sid in ("sc_07", "sc_09", "sc_17"):
        fg_layers.append(AudioLayerSpec(sfx["petal_rustle"], delay_s=dur_s * 0.32, gain=0.42))

    # Voices
    for pl in sched["placed_lines"]:
        fg_layers.append(AudioLayerSpec(pl["wav_path"], delay_s=pl["start_s"], gain=1.08, fade_in_s=0.015, fade_out_s=0.04, is_voice=True))

    return bgm_layers, fg_layers


# ---------------------------------------------------------------------------
# Painterly Props & Overlay Helpers (Medallions, Heart Trail, Title, Credits)
# ---------------------------------------------------------------------------

def draw_title_card_overlay(canvas: np.ndarray, t: float, title_text: str = "L'Abeille Voyageuse") -> None:
    if t < 0.8 or t > 8.2:
        return
    env = smoothstep(0.8, 2.0, t) * (1.0 - smoothstep(6.8, 8.2, t))
    if env <= 0.01:
        return
    pil = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    dr = ImageDraw.Draw(pil)
    f_big = load_font(86, bold=True)
    f_sub = load_font(34, bold=False)
    a_main = int(round(255 * env))
    # Soft drop shadow + warm ivory-gold title
    bbox = dr.textbbox((0, 0), title_text, font=f_big)
    tw = bbox[2] - bbox[0]
    tx, ty = (W - tw) // 2, 130
    dr.text((tx + 3, ty + 4), title_text, font=f_big, fill=(38, 24, 14, int(a_main * 0.72)))
    dr.text((tx, ty), title_text, font=f_big, fill=(255, 242, 196, a_main))
    sub = "Un voyage au cœur des fleurs"
    sb = dr.textbbox((0, 0), sub, font=f_sub)
    sx = (W - (sb[2] - sb[0])) // 2
    dr.text((sx + 2, ty + 108), sub, font=f_sub, fill=(38, 24, 14, int(a_main * 0.65)))
    dr.text((sx, ty + 106), sub, font=f_sub, fill=(246, 232, 200, int(a_main * 0.92)))

    ov = np.asarray(pil, dtype=np.float32) / 255.0
    a = ov[:, :, 3:4]
    canvas[:] = canvas * (1.0 - a) + ov[:, :, :3] * a


def draw_medallion_with_halo(canvas: np.ndarray, med_rgba: np.ndarray, cx: float, cy: float, size_px: float, alpha: float, t: float) -> None:
    if alpha <= 0.01:
        return
    # Soft radial golden dream glow behind medallion
    r_glow = int(size_px * 0.72)
    x0, y0 = max(0, int(cx - r_glow)), max(0, int(cy - r_glow))
    x1, y1 = min(W, int(cx + r_glow)), min(H, int(cy + r_glow))
    if x1 > x0 and y1 > y0:
        yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
        d2 = ((xx - cx) ** 2 + (yy - cy) ** 2) / max(1.0, float((size_px * 0.56) ** 2))
        halo = np.exp(-d2 * 1.4) * alpha * (0.48 + 0.08 * math.sin(t * 2.5))
        canvas[y0:y1, x0:x1] = np.clip(canvas[y0:y1, x0:x1] + halo[:, :, None] * np.array([1.0, 0.88, 0.45], dtype=np.float32), 0.0, 1.0)
    med = med_rgba.copy()
    med[:, :, 3] *= float(max(0.0, min(1.0, alpha)))
    composite_rgba(canvas, med, cx, cy, size_px, angle_deg=0.0)


def draw_lantern_halo(canvas: np.ndarray, lx: float, ly: float, t: float, strength: float = 0.65) -> None:
    rad = 260
    x0, y0 = max(0, int(lx - rad)), max(0, int(ly - rad))
    x1, y1 = min(W, int(lx + rad)), min(H, int(ly + rad))
    if x1 <= x0 or y1 <= y0:
        return
    yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
    d2 = ((xx - lx) ** 2 + (yy - ly) ** 2) / (110.0 ** 2)
    flicker = 0.92 + 0.08 * math.sin(t * 7.5)
    g = np.exp(-d2 * 0.85) * strength * flicker
    canvas[y0:y1, x0:x1] = np.clip(canvas[y0:y1, x0:x1] + g[:, :, None] * np.array([1.0, 0.82, 0.36], dtype=np.float32), 0.0, 1.0)


def heart_curve_xy(u: float, cx: float = 960.0, cy: float = 410.0, scale: float = 13.5) -> tuple[float, float]:
    # Classic parametric heart traced clockwise from top cleft
    ang = u * 2.0 * math.pi
    hx = 16.0 * (math.sin(ang) ** 3)
    hy = -(13.0 * math.cos(ang) - 5.0 * math.cos(2 * ang) - 2.0 * math.cos(3 * ang) - math.cos(4 * ang))
    return cx + hx * scale, cy + hy * scale


# ---------------------------------------------------------------------------
# Per-Scene Renderers (`sc_01`..`sc_04`, `sc_07`..`sc_20`, `credits_final`)
# ---------------------------------------------------------------------------

def render_scene_frames(
    sched: dict[str, Any],
    driver: LiliActorDriver,
    sfx: dict[str, Path],
    bgm_offset_s: float,
    assets_cache: dict[str, Any],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """
    Render one scene MP4 atomically (`film_v6/{sid}.mp4`), returning its subject ROI timeline
    and dialogue telemetry metadata for full-film aggregation.
    """
    sid = sched["scene_id"]
    nf = sched["n_frames"]
    dur_s = sched["duration_s"]
    shots = sched["shots"]
    out_mp4 = FILM_DIR / f"{sid}.mp4"
    tmp_mp4 = TMP_DIR / f"{sid}.tmp.mp4"
    scene_raw_wav = TMP_DIR / f"{sid}_raw.wav"
    scene_master_wav = TMP_DIR / f"{sid}_master_48k.wav"

    TMP_DIR.mkdir(parents=True, exist_ok=True)
    FILM_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Mix & master scene audio locked to exact frame sample count
    bgm_layers, fg_layers = build_scene_audio_layers(sched, sfx, bgm_offset_s)
    mix_multilayer_audio(bgm_layers + fg_layers, duration_s=dur_s, out_wav=scene_raw_wav, duck_bgm_on_voice=True, bgm_duck_gain=0.52)
    master_loudnorm_two_pass(scene_raw_wav, scene_master_wav, target_i=-16.0, target_tp=-1.0, exact_duration_s=dur_s)

    by_spk_amp, by_spk_gate, on_screen_intervals = build_scene_mouth_curves(sched)

    # Helper to query speaker talking state at frame fi
    def spk_talk(spk: str, fi: int) -> tuple[float, bool]:
        amps = by_spk_amp.get(spk)
        gates = by_spk_gate.get(spk)
        if not amps or not gates or fi >= len(amps):
            return 0.0, False
        return float(amps[fi]), bool(gates[fi])

    # Load commonly needed plates/actors from cache
    def get_bg(rel: str) -> np.ndarray:
        if rel not in assets_cache:
            assets_cache[rel] = load_rgb_1080p(ROOT / rel)
        return assets_cache[rel]

    def get_dp(rel: str) -> np.ndarray:
        if rel not in assets_cache:
            assets_cache[rel] = load_depth_map(ROOT / rel)
        return assets_cache[rel]

    def get_sec(key: str, closed_p: str, talk_p: str | None = None, blink_p: str | None = None) -> SecondaryAnimatedActor:
        if key not in assets_cache:
            assets_cache[key] = SecondaryAnimatedActor(
                ROOT / closed_p,
                ROOT / talk_p if talk_p else None,
                ROOT / blink_p if blink_p else None,
            )
        return assets_cache[key]

    clouds_day = [
        DriftingCloud(240.0, 120.0, 390.0, 92.0, 18.0, 0.24),
        DriftingCloud(980.0, 102.0, 440.0, 100.0, 14.0, 0.20),
        DriftingCloud(1550.0, 152.0, 340.0, 82.0, 21.0, 0.22),
    ]
    clouds_sunset = [
        DriftingCloud(220.0, 128.0, 410.0, 94.0, 16.0, 0.26, tint=(1.0, 0.91, 0.76)),
        DriftingCloud(1020.0, 110.0, 430.0, 98.0, 13.0, 0.22, tint=(1.0, 0.88, 0.72)),
    ]
    birds_day = [(280.0, 155.0, 40.0, 0.70, 0.3), (345.0, 178.0, 36.0, 0.60, 1.5), (1410.0, 142.0, 33.0, 0.55, 2.7)]

    bee_friend = get_sec("bee_friend", "assets/anime_2d/bee_friend_hd.png")
    bfly_orange = get_sec("bfly_orange", "assets/anime_2d/butterfly_orange_hd.png")
    bfly_purple = get_sec("bfly_purple", "production/scenes/new_plates/sprite_butterfly_purple_closed.png", "assets/anime_2d/butterfly_purple_hd_talk.png")

    driver.reset()
    cuts = CutsManifest(fps=FPS, total_frames=nf)
    if sid != "sc_19":
        for sh in shots[1:]:
            cuts.add_hard_cut(sh["start_frame"])
    if sid == "sc_01":
        cuts.add_fade_window(0, 14, "fade_in")
    elif sid == "credits_final":
        cuts.add_fade_window(max(0, nf - 45), nf - 1, "fade_out")

    frame_telemetry: list[dict[str, Any]] = []
    roi_timeline: list[dict[str, Any]] = []
    heart_pts: list[tuple[float, float]] = []

    # Scene-specific stage preparations
    stages: dict[str, Any] = {}
    if sid == "sc_01":
        stages["dawn"] = LivingSceneStage(get_bg("ghibli_film/keyframes/ghibli_opening_dawn.png"), get_dp("ghibli_film/depth_maps/ghibli_opening_dawn_depth.png"), mood="dawn", water_kind="river", clouds=clouds_day, birds=birds_day)
        stages["hives"] = LivingSceneStage(
            get_bg("ghibli_film/keyframes/ghibli_bg_01.png"), get_dp("ghibli_film/depth_maps/ghibli_bg_01_depth.png"),
            mood="dawn", clouds=clouds_day, birds=birds_day,
            midground_flowers=[
                ArticulatedFlower(260.0, 1090.0, 210.0, 40.0, (0.86, 0.24, 0.20), sway_phase=0.3, kind="poppy"),
                ArticulatedFlower(1680.0, 1095.0, 200.0, 38.0, (0.94, 0.93, 0.88), sway_phase=1.6, kind="daisy"),
            ],
        )
    elif sid == "sc_02":
        stages["atelier"] = LivingSceneStage(get_bg("production/scenes/new_plates/bg_s04_atelier_depart.png"), mood="dawn", fg_elements=[])
        stages["door"] = LivingSceneStage(get_bg("ghibli_film/keyframes/ghibli_bg_01.png"), get_dp("ghibli_film/depth_maps/ghibli_bg_01_depth.png"), mood="spring", clouds=clouds_day, birds=birds_day)
    elif sid == "sc_03":
        stages["hills"] = LivingSceneStage(get_bg("ghibli_film/keyframes/ghibli_bg_02.png"), get_dp("ghibli_film/depth_maps/ghibli_bg_02_depth.png"), mood="spring", water_kind="river", clouds=clouds_day, birds=birds_day)
    elif sid == "sc_04":
        stages["fountain"] = LivingSceneStage(
            get_bg("production/scenes/new_plates/bg_s06_fontaine_jardin.png"), mood="spring", water_kind="waterfall", clouds=clouds_day,
            midground_flowers=[ArticulatedFlower(230.0, 1095.0, 215.0, 40.0, (0.92, 0.56, 0.68), sway_phase=0.5, kind="poppy")],
        )
    elif sid == "sc_07":
        stages["tulips"] = LivingSceneStage(
            get_bg("production/scenes/new_plates/bg_s10_tulipes_ballerines.png"), mood="spring", clouds=clouds_day,
            midground_flowers=[ArticulatedFlower(250.0, 1105.0, 220.0, 42.0, (0.95, 0.54, 0.68), sway_phase=0.4, kind="tulip")],
        )
    elif sid == "sc_08":
        bg_d = get_bg("ghibli_film/keyframes/ghibli_bg_04.png")
        stages["daisies"] = LivingSceneStage(
            bg_d, mood="spring", clouds=clouds_day,
            midground_flowers=[ArticulatedFlower(290.0, 1100.0, 210.0, 40.0, (0.96, 0.95, 0.90), sway_phase=0.8, kind="daisy")],
        )
    elif sid == "sc_09":
        stages["roses"] = LivingSceneStage(
            get_bg("production/scenes/new_plates/bg_s12_roses_confiture.png"), mood="spring", clouds=clouds_day,
            midground_flowers=[ArticulatedFlower(240.0, 1100.0, 220.0, 44.0, (0.92, 0.44, 0.56), sway_phase=0.2, kind="rose")],
        )
    elif sid == "sc_10":
        sun_closed, sun_talk = build_lipsync_bg_pair(
            KF_DIR / "ghibli_bg_05.png", KF_DIR / "ghibli_bg_05_open.png", roi_norm=(0.55, 0.25, 0.90, 0.72)
        )
        stages["sun_closed"] = sun_closed
        stages["sun_talk"] = sun_talk
        stages["sun"] = LivingSceneStage(sun_closed, get_dp("ghibli_film/depth_maps/ghibli_bg_05_depth.png"), mood="spring", clouds=clouds_day)
    elif sid == "sc_11":
        stages["cascade"] = LivingSceneStage(get_bg("production/scenes/new_plates/bg_s14a_cascade_carte.png"), mood="spring", water_kind="waterfall", clouds=clouds_day)
    elif sid == "sc_12":
        stages["picnic"] = LivingSceneStage(get_bg("production/scenes/new_plates/bg_s14b_piquenique_amis.png"), mood="spring", clouds=clouds_day, birds=birds_day)
    elif sid == "sc_13":
        stages["tired"] = LivingSceneStage(get_bg("production/scenes/new_plates/bg_s15_fleur_rose_fatiguee.png"), mood="spring", water_kind="river", clouds=clouds_day)
        stages["awake"] = LivingSceneStage(get_bg("production/scenes/new_plates/bg_s15_fleur_rose_eveillee.png"), mood="spring", water_kind="river", clouds=clouds_day)
    elif sid == "sc_14":
        stages["tired"] = LivingSceneStage(get_bg("assets/pilot_ch06/shot1_meadow_tired.png"), mood="spring", water_kind="river", clouds=clouds_day)
        stages["clean"] = LivingSceneStage(get_bg("assets/pilot_ch06/shot4_bg_clean.png"), mood="spring", water_kind="river", clouds=clouds_day)
    elif sid == "sc_15":
        stages["trail"] = LivingSceneStage(get_bg("ghibli_film/keyframes/ghibli_bg_07.png"), get_dp("ghibli_film/depth_maps/ghibli_bg_07_depth.png"), mood="sunset", water_kind="sunset_lake", clouds=clouds_sunset)
        stages["valley"] = LivingSceneStage(get_bg("ghibli_film/keyframes/ghibli_bg_01.png"), get_dp("ghibli_film/depth_maps/ghibli_bg_01_depth.png"), mood="spring", clouds=clouds_day, birds=birds_day)
    elif sid == "sc_16":
        stages["petal"] = LivingSceneStage(get_bg("production/scenes/new_plates/bg_s18_coucher_soleil_petale.png"), mood="sunset", water_kind="sunset_lake", clouds=clouds_sunset)
    elif sid == "sc_17":
        stages["poppy"] = LivingSceneStage(
            get_bg("ghibli_film/keyframes/ghibli_bg_03.png"), get_dp("ghibli_film/depth_maps/ghibli_bg_03_depth.png"), mood="sunset", clouds=clouds_sunset,
            midground_flowers=[ArticulatedFlower(1380.0, 1110.0, 340.0, 74.0, (0.86, 0.20, 0.18), sway_phase=0.4, sway_amp_px=12.0, kind="poppy")],
        )
        stages["rainbow"] = LivingSceneStage(get_bg("ghibli_film/keyframes/ghibli_bg_08.png"), get_dp("ghibli_film/depth_maps/ghibli_bg_08_depth.png"), mood="sunset", clouds=clouds_sunset)
    elif sid == "sc_18":
        stages["night"] = LivingSceneStage(get_bg("ghibli_film/keyframes/ghibli_bg_09.png"), get_dp("ghibli_film/depth_maps/ghibli_bg_09_depth.png"), mood="night", water_kind="river")
        stages["still"] = LivingSceneStage(get_bg("production/scenes/new_plates/still_p12_chapeau_carte_miel.png"), mood="night")
        stages["med1"] = load_rgba_f32(PLATES_DIR / "medallion_tournesols.png")
        stages["med2"] = load_rgba_f32(PLATES_DIR / "medallion_muguet_papillon.png")
        stages["med3"] = load_rgba_f32(PLATES_DIR / "medallion_cerisiers_roses.png")
    elif sid == "sc_19":
        stages["spring"] = LivingSceneStage(get_bg("production/scenes/new_plates/bg_s21a_printemps_cerisiers.png"), mood="spring", clouds=clouds_day)
        stages["summer"] = LivingSceneStage(get_bg("production/scenes/new_plates/bg_s21b_ete_plage_fleurs.png"), mood="spring", water_kind="sunset_lake", clouds=clouds_day)
        stages["autumn"] = LivingSceneStage(get_bg("production/scenes/new_plates/bg_s21c_automne_champignons.png"), mood="sunset", clouds=clouds_sunset)
        stages["winter"] = LivingSceneStage(get_bg("production/scenes/new_plates/bg_s21d_hiver_neige_bonhomme.png"), mood="winter", clouds=clouds_day)
        stages["poppy"] = LivingSceneStage(get_bg("ghibli_film/keyframes/ghibli_bg_03.png"), get_dp("ghibli_film/depth_maps/ghibli_bg_03_depth.png"), mood="sunset", clouds=clouds_sunset)
        stages["icecream"] = load_rgba_f32(PLATES_DIR / "prop_p13_glace_fleur.png")
        stages["mushrooms"] = load_rgba_f32(PLATES_DIR / "prop_p13_ecureuil_champignons.png")
    elif sid == "sc_20":
        stages["epilogue"] = LivingSceneStage(get_bg("ghibli_film/keyframes/ghibli_bg_10.png"), get_dp("ghibli_film/depth_maps/ghibli_bg_10_depth.png"), mood="sunset", clouds=clouds_sunset)
    elif sid == "credits_final":
        stages["night"] = LivingSceneStage(get_bg("ghibli_film/keyframes/ghibli_bg_09.png"), get_dp("ghibli_film/depth_maps/ghibli_bg_09_depth.png"), mood="night")
        stages["p15_lili"] = load_rgba_f32(PLATES_DIR / "still_p15_lili_generique.png")

    proc = open_scene_encoder(tmp_mp4, scene_master_wav, crf=15)
    prev_subshot: str | None = None
    try:
        for fi in range(nf):
            t = fi / float(FPS)
            u_sc = fi / float(max(1, nf - 1))

            # Active shot lookup
            sh_idx = 0
            for k, sh in enumerate(shots):
                if sh["start_frame"] <= fi < sh["end_frame"]:
                    sh_idx = k
                    break
            sh_cur = shots[sh_idx]
            sh_u = (fi - sh_cur["start_frame"]) / float(max(1, sh_cur["end_frame"] - sh_cur["start_frame"] - 1))

            if sid == "sc_18":
                cur_subshot: str | None = f"sh_{sh_idx}" if sh_idx != 3 else ("still" if sh_u < 0.42 else "lantern")
            elif sid == "sc_19":
                cur_subshot = (
                    "spring" if u_sc < 0.22 else
                    ("summer" if u_sc < 0.44 else
                     ("autumn" if u_sc < 0.66 else
                      ("winter" if u_sc < 0.86 else "poppy")))
                )
            else:
                cur_subshot = None
            if cur_subshot is not None:
                if prev_subshot is not None and cur_subshot != prev_subshot:
                    cuts.add_hard_cut(fi)
                prev_subshot = cur_subshot

            tel: dict[str, Any] = {"subject_bbox": [640, 260, 1280, 820], "mouth_viseme": "closed", "acting_clock_frame": fi, "mouth_roi": None}
            active_acting = True
            frame = np.zeros((H, W, 3), dtype=np.float32)
            active_gate = False
            active_rms = 0.0
            active_spk = ""

            # Check on-screen speaker activity for telemetry
            for pl in sched["placed_lines"]:
                if pl["on_screen"]:
                    a_v, g_v = spk_talk(pl["speaker"], fi)
                    if g_v or a_v > active_rms:
                        active_rms = max(active_rms, a_v)
                    if g_v:
                        active_gate = True
                        active_spk = pl["speaker"]

            lili_amp, lili_gate = spk_talk("Lili", fi)

            # ---------------------------------------------------------------
            # SCENE-BY-SCENE TRUE 2D STAGING & ACTING
            # ---------------------------------------------------------------
            if sid == "sc_01":
                if sh_idx == 0:
                    st = stages["dawn"]
                    frame = st.render_backdrop(t, pan_x=-35.0 + 70.0 * sh_u, pan_y=-18.0 + 28.0 * sh_u, zoom=1.02 + 0.04 * sh_u)
                    cx, cy, vx, _ = hermite_eval([(0.0, 240.0, 560.0), (0.5, 920.0, 480.0), (1.0, 1620.0, 440.0)], sh_u)
                    bee_friend.draw(frame, cx - 150.0, cy - 60.0 + 18.0 * math.sin(t * 2.5), 145.0, t, angle_deg=-5.0, flap_hz=5.2)
                    bfly_orange.draw(frame, 1380.0 + 90.0 * math.sin(t * 0.9), 640.0 + 35.0 * math.cos(t * 1.4), 130.0, t, flap_hz=3.8)
                    tel = driver.step_and_composite(
                        frame, fi, t, cx, cy + 16.0 * math.sin(t * 2.2),
                        orientation="three_quarter_r", scale_px=265.0, body_tilt_deg=10.0, torso_lean_deg=8.0,
                        blink_centers=[3.2, 7.6], emit_slipstream=True,
                    )
                    frame = st.render_foreground_and_grade(frame, fi, t, pan_x=30.0 * sh_u, particle_kind="pollen", particle_count=32)
                    draw_title_card_overlay(frame, t)
                elif sh_idx == 1:
                    st = stages["hives"]
                    frame = st.render_backdrop(t, pan_x=-25.0 + 55.0 * sh_u, zoom=1.04)
                    cx, cy, _, _ = hermite_eval([(0.0, 420.0, 520.0), (0.5, 760.0, 470.0), (1.0, 1080.0, 510.0)], sh_u)
                    bee_friend.draw(frame, 1260.0 + 40.0 * math.sin(t * 1.8), 490.0 + 22.0 * math.cos(t * 2.2), 160.0, t, facing=-1.0, flap_hz=5.0)
                    tel = driver.step_and_composite(
                        frame, fi, t, cx, cy, orientation="profile_r" if sh_u < 0.6 else "three_quarter_r",
                        scale_px=285.0, body_tilt_deg=6.0, arm_r_deg=18.0 * math.sin(t * 2.5), blink_centers=[14.5, 19.2],
                    )
                    frame = st.render_foreground_and_grade(frame, fi, t, pan_x=25.0 * sh_u, particle_kind="pollen", particle_count=28)
                else:
                    st = stages["hives"]
                    frame = st.render_backdrop(t, pan_x=30.0 + 18.0 * sh_u, zoom=1.06 + 0.05 * sh_u)
                    ori = "back" if sh_u < 0.65 else "three_quarter_r"
                    tel = driver.step_and_composite(
                        frame, fi, t, 880.0, 580.0 + 8.0 * math.sin(t * 1.6),
                        orientation=ori, scale_px=340.0, head_tilt_deg=-5.0 if ori == "back" else 4.0,
                        wing_hz=3.4, wing_amp=12.0, blink_centers=[26.5, 31.0],
                    )
                    frame = st.render_foreground_and_grade(frame, fi, t, pan_x=35.0, particle_kind="pollen", particle_count=30)
                if fi < 14:
                    frame *= float(fi) / 14.0

            elif sid == "sc_02":
                if sh_idx == 0:
                    st = stages["atelier"]
                    frame = st.render_backdrop(t, pan_x=-30.0 + 50.0 * sh_u, zoom=1.04 + 0.04 * sh_u, breeze_amp=0.0)
                    tel = driver.step_and_composite(
                        frame, fi, t, 760.0 + 60.0 * sh_u, 640.0 + 6.0 * math.sin(t * 2.0),
                        orientation="three_quarter_r" if sh_u < 0.7 else "front", scale_px=360.0,
                        head_nod_deg=8.0 * math.sin(t * 1.8), arm_l_deg=-15.0, arm_r_deg=18.0,
                        mouth_open=lili_amp, mouth_viseme="talk" if lili_gate else "closed",
                        wing_hz=2.8, wing_amp=8.0, blink_centers=[2.8, 7.2, 11.4],
                    )
                    frame = st.render_foreground_and_grade(frame, fi, t, pan_x=20.0 * sh_u, sunbeam_origin_x=0.72, sunbeam_strength=0.16, particle_kind="pollen", particle_count=20, fg_grass_sway=False)
                else:
                    st = stages["door"]
                    frame = st.render_backdrop(t, pan_x=-20.0 + 60.0 * sh_u, zoom=1.04)
                    # Anticipation crouch -> joyful departure!
                    if sh_u < 0.45:
                        cx, cy = 680.0, 620.0 + 14.0 * smoothstep(0.30, 0.45, sh_u)
                        tilt = -6.0 * smoothstep(0.30, 0.45, sh_u)
                        ori = "three_quarter_r"
                    else:
                        u_fly = (sh_u - 0.45) / 0.55
                        cx, cy, _, _ = hermite_eval([(0.0, 680.0, 620.0), (0.5, 1180.0, 490.0), (1.0, 1780.0, 420.0)], u_fly)
                        tilt = 14.0
                        ori = "profile_r"
                    bee_friend.draw(frame, 480.0, 590.0 + 10.0 * math.sin(t * 2.4), 195.0, t, flap_hz=4.5)
                    tel = driver.step_and_composite(
                        frame, fi, t, cx, cy, orientation=ori, scale_px=340.0,
                        body_tilt_deg=tilt, arm_r_deg=28.0 if lili_gate else 10.0,
                        mouth_open=lili_amp, mouth_viseme="talk" if lili_gate else "closed",
                        blink_centers=[16.0, 21.0], emit_slipstream=(sh_u >= 0.45),
                    )
                    frame = st.render_foreground_and_grade(frame, fi, t, pan_x=30.0 * sh_u, particle_kind="pollen", particle_count=26)

            elif sid == "sc_03":
                st = stages["hills"]
                frame = st.render_backdrop(t, pan_x=-40.0 + 90.0 * u_sc, zoom=1.03 + 0.04 * math.sin(u_sc * math.pi))
                cx, cy, vx, vy = hermite_eval([
                    (0.0, 220.0, 460.0), (0.35, 760.0, 380.0), (0.68, 1240.0, 540.0), (1.0, 1760.0, 430.0)
                ], u_sc)
                ori = "high_angle" if (0.48 <= u_sc <= 0.78) else "profile_r"
                oiseau = get_sec("oiseau", "production/scenes/new_plates/sprite_oiseau_bleu_closed.png", "production/scenes/new_plates/sprite_oiseau_bleu_talk.png", "production/scenes/new_plates/sprite_oiseau_bleu_blink.png")
                oiseau.draw(frame, 420.0 + 950.0 * u_sc, 290.0 + 35.0 * math.sin(t * 2.2), 185.0, t, angle_deg=-8.0, bob_amp=14.0, bob_hz=2.0)
                tel = driver.step_and_composite(
                    frame, fi, t, cx, cy, orientation=ori, scale_px=275.0,
                    body_tilt_deg=max(-15.0, min(18.0, vy * 0.03 + 8.0)), wing_hz=5.4, wing_amp=22.0,
                    blink_centers=[3.5, 9.8, 16.5], emit_slipstream=True,
                )
                frame = st.render_foreground_and_grade(frame, fi, t, pan_x=50.0 * u_sc, particle_kind="pollen", particle_count=30)

            elif sid == "sc_04":
                st = stages["fountain"]
                frame = st.render_backdrop(t, pan_x=-25.0 + 55.0 * u_sc, zoom=1.03 + 0.03 * sh_u)
                bfly_orange.draw(frame, 760.0 + 140.0 * math.sin(t * 1.1), 540.0 + 45.0 * math.cos(t * 1.6), 150.0, t, flap_hz=4.0)
                if sh_idx == 0:
                    cx, cy, _, _ = hermite_eval([(0.0, 260.0, 520.0), (0.6, 680.0, 480.0), (1.0, 740.0, 520.0)], sh_u)
                    ori = "three_quarter_r"
                else:
                    cx, cy, _, _ = hermite_eval([(0.0, 740.0, 520.0), (0.65, 840.0, 495.0), (1.0, 1740.0, 450.0)], sh_u)
                    ori = "three_quarter_r" if sh_u < 0.72 else "profile_r"
                tel = driver.step_and_composite(
                    frame, fi, t, cx, cy, orientation=ori, scale_px=310.0,
                    head_tilt_deg=6.0 * math.sin(t * 1.5), arm_r_deg=22.0 if lili_gate else 6.0,
                    mouth_open=lili_amp, mouth_viseme="talk" if lili_gate else "closed",
                    blink_centers=[3.0, 8.5, 14.8, 19.5], emit_slipstream=(sh_idx == 1 and sh_u > 0.65),
                )
                frame = st.render_foreground_and_grade(frame, fi, t, pan_x=30.0 * u_sc, particle_kind="pollen", particle_count=26)

            elif sid == "sc_07":
                st = stages["tulips"]
                frame = st.render_backdrop(t, pan_x=-18.0 + 36.0 * u_sc, zoom=1.03)
                tulipes = get_sec("tulipes", "production/scenes/new_plates/sprite_tulipes_closed.png", "production/scenes/new_plates/sprite_tulipes_talk.png", "production/scenes/new_plates/sprite_tulipes_blink.png")
                _, t1_g = spk_talk("Tulipe 1", fi)
                _, t2_g = spk_talk("Tulipe 2", fi)
                t_blink = natural_blink_curve(t, [2.4, 7.2, 13.8, 21.0]) > 0.5
                t_bb = tulipes.draw(
                    frame, 1320.0, 670.0, 610.0, t,
                    angle_deg=5.5 * math.sin(t * 2.8), talking=(t1_g or t2_g), blinking=t_blink, bob_amp=14.0, bob_hz=1.4,
                )
                laugh_active = lili_gate or (sh_idx == 1 and sh_u < 0.7)
                ori = "front" if (sh_idx == 1 and 0.2 < sh_u < 0.8) else "three_quarter_r"
                lean = -10.0 * abs(math.sin(t * 6.0)) if lili_gate else 4.0 * math.sin(t * 1.5)
                tel = driver.step_and_composite(
                    frame, fi, t, 540.0 + 18.0 * math.sin(t * 1.2), 545.0 + (12.0 * abs(math.sin(t * 5.5)) if lili_gate else 8.0 * math.sin(t * 2.0)),
                    orientation=ori, scale_px=345.0, torso_lean_deg=lean, head_nod_deg=-12.0 if lili_gate else 3.0,
                    arm_l_deg=-24.0 if lili_gate else 0.0, arm_r_deg=26.0 if lili_gate else 10.0,
                    mouth_open=lili_amp, mouth_viseme="laugh" if lili_gate else "closed",
                    pollen_fill=1.0, blink_centers=[4.0, 10.5, 18.0, 24.5],
                )
                if (t1_g or t2_g) and not lili_gate:
                    tel["mouth_roi"] = [t_bb[0] + 150, t_bb[1] + 120, t_bb[2] - 150, t_bb[1] + 260]
                frame = st.render_foreground_and_grade(frame, fi, t, pan_x=18.0 * u_sc, particle_kind="pollen", particle_count=26)

            elif sid == "sc_08":
                st = stages["daisies"]
                frame = st.render_backdrop(t, pan_x=-14.0 + 28.0 * u_sc, zoom=1.03)
                margs = get_sec("marguerites", "production/scenes/new_plates/sprite_marguerites_closed.png", "production/scenes/new_plates/sprite_marguerites_talk.png", "production/scenes/new_plates/sprite_marguerites_blink.png")
                _, m_g = spk_talk("Marguerite 1", fi)
                m_blink = natural_blink_curve(t, [3.1, 9.4, 15.2, 20.8]) > 0.5
                blush_t = smoothstep(10.0, 13.0, t)
                m_tint = (1.0, 1.0 - 0.06 * blush_t, 1.0 - 0.06 * blush_t)
                m_bb = margs.draw(
                    frame, 1220.0, 680.0, 520.0, t,
                    angle_deg=3.5 * math.sin(t * 1.9), talking=m_g, blinking=m_blink, bob_amp=6.0, bob_hz=1.0, tint=m_tint,
                )
                tel = driver.step_and_composite(
                    frame, fi, t, 710.0, 495.0 + 9.0 * math.sin(t * 2.1),
                    orientation="three_quarter_r", scale_px=330.0,
                    torso_lean_deg=8.0 if lili_gate else 2.0, arm_l_deg=18.0 if lili_gate else 0.0, arm_r_deg=24.0 if lili_gate else 6.0,
                    mouth_open=lili_amp, mouth_viseme="talk" if lili_gate else "closed",
                    pollen_fill=1.0, blink_centers=[4.2, 11.0, 17.5],
                )
                if m_g and not lili_gate:
                    tel["mouth_roi"] = [m_bb[0] + 120, m_bb[1] + 90, m_bb[2] - 120, m_bb[1] + 240]
                frame = st.render_foreground_and_grade(frame, fi, t, pan_x=14.0 * u_sc, particle_kind="pollen", particle_count=24)

            elif sid == "sc_09":
                st = stages["roses"]
                frame = st.render_backdrop(t, pan_x=-16.0 + 32.0 * u_sc, zoom=1.03)
                roses = get_sec("roses", "production/scenes/new_plates/sprite_roses_closed.png", "production/scenes/new_plates/sprite_roses_talk.png", "production/scenes/new_plates/sprite_roses_blink.png")
                roses.draw(frame, 1340.0, 650.0, 520.0, t, angle_deg=2.5 * math.sin(t * 1.6), blinking=(natural_blink_curve(t, [3.6, 10.2, 17.8]) > 0.5))
                savoring = (sh_idx == 1 and sh_u > 0.58 and not lili_gate)
                tel = driver.step_and_composite(
                    frame, fi, t, 560.0 + 80.0 * sh_u, 520.0 + 10.0 * math.sin(t * 2.0),
                    orientation="three_quarter_r" if sh_idx == 0 else "profile_r", scale_px=335.0,
                    head_tilt_deg=-7.0 if savoring else 4.0, force_blink=1.0 if savoring else None,
                    mouth_open=lili_amp, mouth_viseme="talk" if lili_gate else "closed",
                    pollen_fill=1.0, blink_centers=[3.0, 8.8, 15.0],
                )
                frame = st.render_foreground_and_grade(frame, fi, t, pan_x=16.0 * u_sc, particle_kind="pollen", particle_count=28)

            elif sid == "sc_10":
                st = stages["sun"]
                _, sun_g = spk_talk("Vieux Tournesol", fi)
                bg_cur = stages["sun_talk"] if sun_g else stages["sun_closed"]
                frame = st.render_backdrop(t, pan_x=-10.0 + 20.0 * u_sc, zoom=1.02 + 0.02 * sh_u, bg_override=bg_cur)
                nod = 8.0 * math.sin(t * 3.0) if sun_g else 2.0 * math.sin(t * 1.2)
                tel = driver.step_and_composite(
                    frame, fi, t, 500.0, 620.0 + 8.0 * math.sin(t * 1.9),
                    orientation="low_angle" if sh_idx == 0 else "three_quarter_r", scale_px=330.0,
                    head_tilt_deg=-6.0, head_nod_deg=nod, pollen_fill=1.0,
                    blink_centers=[3.5, 9.5, 16.0, 23.0, 29.0],
                )
                if sun_g:
                    tel["mouth_roi"] = [1220, 440, 1460, 560]
                frame = st.render_foreground_and_grade(frame, fi, t, pan_x=10.0 * u_sc, sunbeam_origin_x=0.80, sunbeam_strength=0.18, particle_kind="pollen", particle_count=34)

            elif sid == "sc_11":
                st = stages["cascade"]
                frame = st.render_backdrop(t, pan_x=-15.0 + 30.0 * u_sc, pan_y=12.0 * (1.0 - sh_u), zoom=1.03)
                cx, cy, _, _ = hermite_eval([(0.0, 420.0, 500.0), (0.5, 640.0, 535.0), (1.0, 720.0, 515.0)], u_sc)
                ori = "three_quarter_r" if sh_idx == 0 else ("back" if sh_u > 0.65 else "three_quarter_r")
                tel = driver.step_and_composite(
                    frame, fi, t, cx, cy, orientation=ori, scale_px=315.0,
                    prop_name="map" if ori != "back" else None, prop_hand="r",
                    mouth_open=lili_amp, mouth_viseme="talk" if lili_gate else "closed",
                    pollen_fill=1.0, blink_centers=[3.8, 10.4, 17.6],
                )
                frame = st.render_foreground_and_grade(frame, fi, t, pan_x=15.0 * u_sc, particle_kind="pollen", particle_count=26)

            elif sid == "sc_12":
                st = stages["picnic"]
                frame = st.render_backdrop(t, pan_x=-18.0 + 36.0 * u_sc, zoom=1.03)
                lapin = get_sec("lapin", "production/scenes/new_plates/sprite_lapin_closed.png", "production/scenes/new_plates/sprite_lapin_talk.png", "production/scenes/new_plates/sprite_lapin_blink.png")
                oiseau = get_sec("oiseau", "production/scenes/new_plates/sprite_oiseau_bleu_closed.png", "production/scenes/new_plates/sprite_oiseau_bleu_talk.png", "production/scenes/new_plates/sprite_oiseau_bleu_blink.png")
                poussin = get_sec("poussin", "production/scenes/new_plates/sprite_poussin_closed.png", "production/scenes/new_plates/sprite_poussin_talk.png", "production/scenes/new_plates/sprite_poussin_blink.png")
                cocci = get_sec("cocci", "production/scenes/new_plates/sprite_coccinelle.png")

                lapin.draw(frame, 1460.0, 660.0, 380.0, t, blinking=(natural_blink_curve(t, [2.9, 8.8, 16.4, 22.0]) > 0.5), bob_amp=6.0, bob_hz=1.2)
                oiseau.draw(frame, 420.0, 665.0, 225.0, t, facing=-1.0, blinking=(natural_blink_curve(t, [4.2, 11.5, 19.2]) > 0.5), bob_amp=8.0, bob_hz=1.8)
                poussin.draw(frame, 680.0, 720.0, 195.0, t, blinking=(natural_blink_curve(t, [5.1, 13.0, 20.5]) > 0.5), bob_amp=9.0, bob_hz=2.1)
                cocci.draw(frame, 1150.0, 780.0, 95.0, t, angle_deg=-8.0 + 5.0 * math.sin(t * 2.0))

                tel = driver.step_and_composite(
                    frame, fi, t, 880.0 + 40.0 * math.sin(t * 0.8), 495.0 + 10.0 * math.sin(t * 2.2),
                    orientation="front" if sh_idx == 1 else "three_quarter_r", scale_px=300.0,
                    arm_l_deg=-22.0 * math.sin(t * 3.0), arm_r_deg=24.0 * math.sin(t * 3.0),
                    mouth_open=lili_amp, mouth_viseme="talk" if lili_gate else "closed",
                    pollen_fill=1.0, blink_centers=[3.4, 9.6, 15.8, 22.4],
                )
                frame = st.render_foreground_and_grade(frame, fi, t, pan_x=18.0 * u_sc, particle_kind="pollen", particle_count=26)

            elif sid == "sc_13":
                awake_blend = smoothstep(0.35, 0.72, sh_u) if sh_idx == 1 else 0.0
                bg_tired = stages["tired"].render_backdrop(t, pan_x=-14.0 + 28.0 * u_sc, zoom=1.03)
                bg_awake = stages["awake"].render_backdrop(t, pan_x=-14.0 + 28.0 * u_sc, zoom=1.03)
                frame = bg_tired * (1.0 - awake_blend) + bg_awake * awake_blend

                _, f_tired_g = spk_talk("Fleur rose", fi)
                pollen_amt = 1.0 - 0.45 * awake_blend
                pouring = (sh_idx == 1 and sh_u < 0.65)
                if pouring:
                    # Shimmering magic pollen stream flowing left onto the reviving pink flower
                    pts = [
                        (1060.0 - (k * 26.0) + 12.0 * math.sin(t * 7.0 + k), 430.0 + k * 14.0 + 16.0 * ((t * 3.0 + k * 0.2) % 1.0), 5.5, 0.88)
                        for k in range(12)
                    ]
                    add_glow_particles(frame, pts)

                tel = driver.step_and_composite(
                    frame, fi, t, 1160.0 - (40.0 if sh_idx == 1 else 0.0), 470.0 + 10.0 * math.sin(t * 2.0),
                    orientation="three_quarter_l", scale_px=315.0,
                    torso_lean_deg=-14.0 if pouring else -2.0, arm_l_deg=-30.0 if pouring else -8.0,
                    mouth_open=lili_amp, mouth_viseme="talk" if lili_gate else "closed",
                    pollen_fill=pollen_amt, blink_centers=[3.8, 10.2, 16.8, 22.8],
                )
                if f_tired_g and not lili_gate:
                    tel["mouth_roi"] = [640, 320, 880, 520]
                frame = stages["awake"].render_foreground_and_grade(frame, fi, t, pan_x=14.0 * u_sc, particle_kind="pollen", particle_count=34)

            elif sid == "sc_14":
                awake_u = smoothstep(0.28, 0.65, sh_u) if sh_idx == 1 else 0.0
                st_t = stages["tired"]
                st_c = stages["clean"]
                f_tired = st_t.render_backdrop(t, pan_x=-15.0 + 30.0 * u_sc, zoom=1.03)
                if awake_u <= 0.01:
                    frame = f_tired
                elif awake_u >= 0.99:
                    frame = st_c.render_backdrop(t, pan_x=-15.0 + 30.0 * u_sc, zoom=1.03)
                else:
                    f_clean = st_c.render_backdrop(t, pan_x=-15.0 + 30.0 * u_sc, zoom=1.03)
                    frame = f_tired * (1.0 - awake_u) + f_clean * awake_u
                st = st_c if awake_u > 0.5 else st_t

                _, m_g = spk_talk("Marguerite", fi)
                _, fl_g = spk_talk("Fleurs", fi)
                if sh_idx == 1 and sh_u < 0.60:
                    pts = [
                        (740.0 + k * 34.0, 485.0 + k * 22.0 + 20.0 * ((t * 3.5 + k * 0.15) % 1.0), 5.5, 0.90)
                        for k in range(14)
                    ]
                    add_glow_particles(frame, pts)

                tel = driver.step_and_composite(
                    frame, fi, t, 540.0 + 60.0 * sh_u, 485.0 + 10.0 * math.sin(t * 2.1),
                    orientation="front" if (sh_idx == 1 and sh_u > 0.65) else "three_quarter_r", scale_px=315.0,
                    torso_lean_deg=12.0 if (sh_idx == 1 and sh_u < 0.60) else 0.0,
                    arm_r_deg=28.0 if (sh_idx == 1 and sh_u < 0.60) else 12.0,
                    mouth_open=lili_amp, mouth_viseme="talk" if lili_gate else "closed",
                    pollen_fill=0.55 - 0.30 * awake_u, blink_centers=[3.6, 10.8, 17.4, 21.8],
                )
                if (m_g or fl_g) and not lili_gate:
                    tel["mouth_roi"] = [1080, 520, 1460, 720]
                frame = st.render_foreground_and_grade(frame, fi, t, pan_x=15.0 * u_sc, particle_kind="pollen", particle_count=32)

            elif sid == "sc_15":
                _, bp_lost_g = spk_talk("Papillon violet", fi)
                if sh_idx == 0:
                    st = stages["trail"]
                    frame = st.render_backdrop(t, pan_x=-15.0 + 25.0 * sh_u, zoom=1.03)
                    bp_bb = bfly_purple.draw(frame, 1280.0, 540.0 + 14.0 * math.sin(t * 2.2), 235.0, t, facing=-1.0, flap_hz=3.2, talking=bp_lost_g)
                    tel = driver.step_and_composite(
                        frame, fi, t, 560.0 + 60.0 * sh_u, 520.0 + 8.0 * math.sin(t * 2.0),
                        orientation="three_quarter_r", scale_px=310.0, torso_lean_deg=6.0,
                        arm_r_deg=20.0, mouth_open=lili_amp, mouth_viseme="talk" if lili_gate else "closed",
                        blink_centers=[3.2, 8.6],
                    )
                elif sh_idx == 1:
                    # Lili guides purple butterfly R->L (consistent 180-deg continuity!) looking back
                    st = stages["trail"]
                    frame = st.render_backdrop(t, pan_x=35.0 - 70.0 * sh_u, zoom=1.04)
                    cx, cy, _, _ = hermite_eval([(0.0, 1460.0, 480.0), (0.5, 960.0, 445.0), (1.0, 460.0, 470.0)], sh_u)
                    bp_bb = bfly_purple.draw(frame, cx + 230.0, cy + 25.0 + 12.0 * math.sin(t * 3.0), 215.0, t, facing=-1.0, flap_hz=4.5, talking=bp_lost_g)
                    tel = driver.step_and_composite(
                        frame, fi, t, cx, cy, orientation="three_quarter_l" if (int(t * 1.2) % 2 == 0) else "profile_l",
                        scale_px=295.0, body_tilt_deg=-8.0, mouth_open=lili_amp, mouth_viseme="talk" if lili_gate else "closed",
                        blink_centers=[12.4, 16.5], emit_slipstream=True,
                    )
                else:
                    st = stages["valley"]
                    frame = st.render_backdrop(t, pan_x=-20.0 + 40.0 * sh_u, zoom=1.03)
                    bfly_orange.draw(frame, 1440.0 + 50.0 * math.sin(t * 1.4), 450.0 + 25.0 * math.cos(t * 2.0), 175.0, t, facing=-1.0, flap_hz=4.2)
                    bp_bb = bfly_purple.draw(frame, 1180.0, 500.0 + 18.0 * math.sin(t * 2.8), 230.0, t, facing=-1.0, flap_hz=4.8, talking=bp_lost_g)
                    tel = driver.step_and_composite(
                        frame, fi, t, 640.0, 515.0 + 10.0 * math.sin(t * 2.1),
                        orientation="three_quarter_r", scale_px=315.0, arm_l_deg=-18.0, arm_r_deg=20.0,
                        mouth_open=lili_amp, mouth_viseme="talk" if lili_gate else "closed",
                        blink_centers=[21.0, 25.4],
                    )
                if bp_lost_g and not lili_gate:
                    tel["mouth_roi"] = [bp_bb[0] + 40, bp_bb[1] + 40, bp_bb[2] - 40, bp_bb[1] + 150]
                frame = st.render_foreground_and_grade(frame, fi, t, pan_x=15.0 * u_sc, particle_kind="pollen", particle_count=28)

            elif sid == "sc_16":
                st = stages["petal"]
                frame = st.render_backdrop(t, pan_x=-10.0 + 20.0 * u_sc, zoom=1.03)
                if sh_idx == 0:
                    # Canonical BACK orientation seated on giant pink petal gazing at sunset!
                    tel = driver.step_and_composite(
                        frame, fi, t, 540.0, 625.0, orientation="back", scale_px=295.0,
                        head_tilt_deg=3.0 * math.sin(t * 0.9), wing_hz=2.6, wing_amp=7.0, foot_anchor=False,
                    )
                elif sh_idx == 1:
                    tel = driver.step_and_composite(
                        frame, fi, t, 550.0, 610.0, orientation="three_quarter_r", scale_px=330.0,
                        head_tilt_deg=-6.0,
                        mouth_open=lili_amp, mouth_viseme="talk" if lili_gate else "closed",
                        wing_hz=2.8, wing_amp=8.0, blink_centers=[10.2, 14.5],
                    )
                else:
                    tel = driver.step_and_composite(
                        frame, fi, t, 620.0, 590.0, orientation="front", scale_px=365.0,
                        force_blink=1.0, eyelid_state="sleep", head_tilt_deg=4.0 * math.sin(t * 0.8),
                        wing_hz=2.4, wing_amp=6.0,
                    )
                frame = st.render_foreground_and_grade(frame, fi, t, pan_x=10.0 * u_sc, sunbeam_origin_x=0.68, sunbeam_strength=0.18, particle_kind="fireflies" if sh_idx == 2 else "pollen", particle_count=28)

            elif sid == "sc_17":
                if sh_idx in (0, 1):
                    st = stages["poppy"]
                    frame = st.render_backdrop(t, pan_x=-12.0 + 24.0 * sh_u, zoom=1.03)
                    if sh_idx == 0:
                        tel = driver.step_and_composite(
                            frame, fi, t, 1140.0, 690.0, orientation="three_quarter_r", scale_px=315.0,
                            torso_lean_deg=14.0, arm_l_deg=26.0, arm_r_deg=34.0,
                            force_blink=1.0 if not lili_gate else 0.0, eyelid_state="closed_happy",
                            mouth_open=lili_amp, mouth_viseme="talk" if lili_gate else "closed",
                        )
                    else:
                        cocci = get_sec("cocci", "production/scenes/new_plates/sprite_coccinelle.png")
                        cocci.draw(frame, 1380.0 + 10.0 * math.sin(t * 1.4), 735.0, 110.0, t, angle_deg=-6.0)
                        tel = driver.step_and_composite(
                            frame, fi, t, 760.0, 585.0 + 10.0 * math.sin(t * 2.0),
                            orientation="three_quarter_r", scale_px=305.0, head_tilt_deg=7.0,
                            blink_centers=[11.5, 14.8],
                        )
                else:
                    st = stages["rainbow"]
                    frame = st.render_backdrop(t, pan_x=-16.0 + 32.0 * sh_u, zoom=1.03)
                    if sh_idx == 2:
                        cx, cy, _, _ = hermite_eval([(0.0, 460.0, 480.0), (0.5, 960.0, 390.0), (1.0, 1420.0, 490.0)], sh_u)
                        tel = driver.step_and_composite(
                            frame, fi, t, cx, cy, orientation="three_quarter_r" if sh_u < 0.7 else "front",
                            scale_px=300.0, body_tilt_deg=10.0, blink_centers=[18.2, 22.0], emit_slipstream=True,
                        )
                    else:
                        cx, cy, _, _ = hermite_eval([(0.0, 520.0, 540.0), (1.0, 1620.0, 420.0)], sh_u)
                        tel = driver.step_and_composite(
                            frame, fi, t, cx, cy, orientation="three_quarter_r", scale_px=310.0,
                            body_tilt_deg=12.0, blink_centers=[26.5, 30.0], emit_slipstream=True,
                        )
                frame = st.render_foreground_and_grade(frame, fi, t, pan_x=14.0 * u_sc, particle_kind="petals", particle_count=26)

            elif sid == "sc_18":
                if sh_idx in (0, 1, 2):
                    st = stages["night"]
                    frame = st.render_backdrop(t, pan_x=-12.0 + 24.0 * u_sc, zoom=1.03)
                    if sh_idx == 0:
                        cx, cy, _, _ = hermite_eval([(0.0, 340.0, 460.0), (1.0, 920.0, 480.0)], sh_u)
                        tel = driver.step_and_composite(
                            frame, fi, t, cx, cy, orientation="three_quarter_r", scale_px=300.0,
                            prop_name="map", prop_hand="r", mouth_open=lili_amp, mouth_viseme="talk" if lili_gate else "closed",
                            rim_color=(0.74, 0.84, 1.0), tint=(0.86, 0.90, 1.0), blink_centers=[2.8, 5.8],
                        )
                    elif sh_idx == 1:
                        draw_shooting_star(frame, t, sh_cur["start_s"] + 2.0, 2.4, (1480.0, 130.0), (540.0, 340.0))
                        tel = driver.step_and_composite(
                            frame, fi, t, 640.0, 660.0, orientation="back", scale_px=300.0,
                            wing_hz=2.5, wing_amp=7.0, rim_color=(0.74, 0.84, 1.0), tint=(0.86, 0.90, 1.0),
                        )
                    else:
                        # 3 luminous dream medallions blooming sequentially in starry night sky!
                        m1_a = smoothstep(0.04, 0.20, sh_u) * (1.0 - smoothstep(0.88, 0.98, sh_u))
                        m2_a = smoothstep(0.28, 0.44, sh_u) * (1.0 - smoothstep(0.88, 0.98, sh_u))
                        m3_a = smoothstep(0.52, 0.68, sh_u) * (1.0 - smoothstep(0.88, 0.98, sh_u))
                        draw_medallion_with_halo(frame, stages["med1"], 410.0, 370.0 + 10.0 * math.sin(t * 1.4), 390.0, m1_a, t)
                        draw_medallion_with_halo(frame, stages["med2"], 960.0, 310.0 + 10.0 * math.cos(t * 1.3), 410.0, m2_a, t)
                        draw_medallion_with_halo(frame, stages["med3"], 1510.0, 370.0 + 10.0 * math.sin(t * 1.5 + 1.0), 390.0, m3_a, t)
                        tel = driver.step_and_composite(
                            frame, fi, t, 960.0, 745.0, orientation="front", scale_px=270.0,
                            head_tilt_deg=5.0 * math.sin(t * 1.1), rim_color=(1.0, 0.92, 0.68),
                            tint=(0.90, 0.92, 1.0), blink_centers=[18.2, 22.0],
                        )
                    frame = st.render_foreground_and_grade(frame, fi, t, pan_x=12.0 * u_sc, particle_kind="stars", particle_count=48)
                    draw_particles(frame, t, kind="fireflies", count=24, seed=1818)
                else:
                    # Shot 4: first half still life (hat, map, Miel de fleurs), second half lantern flight!
                    if sh_u < 0.42:
                        st = stages["still"]
                        frame = st.render_backdrop(t, pan_x=-10.0 + 20.0 * (sh_u / 0.42), zoom=1.02 + 0.04 * (sh_u / 0.42))
                        active_acting = False
                        tel = {"subject_bbox": [280, 260, 1640, 920], "mouth_viseme": "closed", "acting_clock_frame": fi, "mouth_roi": None}
                        frame = st.render_foreground_and_grade(frame, fi, t, pan_x=10.0 * sh_u, particle_kind="fireflies", particle_count=34)
                    else:
                        u_lan = (sh_u - 0.42) / 0.58
                        st = stages["night"]
                        frame = st.render_backdrop(t, pan_x=15.0 + 35.0 * u_lan, zoom=1.04)
                        cx, cy, _, _ = hermite_eval([(0.0, 1460.0, 490.0), (0.5, 960.0, 430.0), (1.0, 420.0, 390.0)], u_lan)
                        draw_lantern_halo(frame, cx + 65.0, cy + 55.0, t, strength=0.72)
                        tel = driver.step_and_composite(
                            frame, fi, t, cx, cy, orientation="three_quarter_r", variant="hold_lantern",
                            scale_px=310.0, prop_name="lantern", prop_hand="r", body_tilt_deg=-7.0,
                            rim_color=(1.0, 0.86, 0.44), tint=(0.92, 0.92, 0.96), blink_centers=[29.5, 32.5],
                        )
                        frame = st.render_foreground_and_grade(frame, fi, t, pan_x=25.0 * u_lan, particle_kind="stars", particle_count=48)
                        draw_particles(frame, t, kind="fireflies", count=26, seed=1899)

            elif sid == "sc_19":
                # 5 crisp seasonal vignettes matching BD p. 13
                if u_sc < 0.22:
                    u_s = u_sc / 0.22
                    st = stages["spring"]
                    frame = st.render_backdrop(t, pan_x=-25.0 + 50.0 * u_s, zoom=1.03)
                    cx, cy, _, _ = hermite_eval([(0.0, 260.0, 500.0), (1.0, 1620.0, 410.0)], u_s)
                    tel = driver.step_and_composite(frame, fi, t, cx, cy, orientation="three_quarter_r", scale_px=300.0, body_tilt_deg=10.0, blink_centers=[3.0], emit_slipstream=True)
                    frame = st.render_foreground_and_grade(frame, fi, t, pan_x=25.0 * u_s, particle_kind="sakura", particle_count=38)
                elif u_sc < 0.44:
                    u_s = (u_sc - 0.22) / 0.22
                    st = stages["summer"]
                    frame = st.render_backdrop(t, pan_x=-20.0 + 40.0 * u_s, zoom=1.03)
                    composite_rgba(frame, stages["icecream"], 520.0, 670.0, 265.0, angle_deg=-5.0)
                    tel = driver.step_and_composite(frame, fi, t, 860.0 + 90.0 * u_s, 540.0 + 12.0 * math.sin(t * 2.5), orientation="three_quarter_l", scale_px=310.0, arm_l_deg=-22.0, blink_centers=[11.0])
                    frame = st.render_foreground_and_grade(frame, fi, t, pan_x=20.0 * u_s, particle_kind="pollen", particle_count=26)
                elif u_sc < 0.66:
                    u_s = (u_sc - 0.44) / 0.22
                    st = stages["autumn"]
                    frame = st.render_backdrop(t, pan_x=-20.0 + 40.0 * u_s, zoom=1.03)
                    composite_rgba(frame, stages["mushrooms"], 1360.0, 740.0, 360.0)
                    ecureuil = get_sec("ecureuil", "production/scenes/new_plates/sprite_ecureuil_closed.png", None, "production/scenes/new_plates/sprite_ecureuil_blink.png")
                    ecureuil.draw(frame, 1120.0, 690.0, 330.0, t, blinking=(natural_blink_curve(t, [18.5, 22.0]) > 0.5), bob_amp=6.0)
                    tel = driver.step_and_composite(frame, fi, t, 640.0 + 120.0 * u_s, 520.0 + 12.0 * math.sin(t * 2.2), orientation="three_quarter_r", scale_px=305.0, blink_centers=[19.2])
                    frame = st.render_foreground_and_grade(frame, fi, t, pan_x=20.0 * u_s, particle_kind="petals", particle_count=28)
                elif u_sc < 0.86:
                    u_s = (u_sc - 0.66) / 0.20
                    st = stages["winter"]
                    frame = st.render_backdrop(t, pan_x=-15.0 + 30.0 * u_s, zoom=1.03)
                    # Canonical BD p. 13 winter_bonnet (blue knit cap & scarf, locked face/eyes/stripes!)
                    tel = driver.step_and_composite(
                        frame, fi, t, 1080.0 - 120.0 * u_s, 540.0 + 14.0 * math.sin(t * 2.4),
                        orientation="three_quarter_r", variant="winter_bonnet", scale_px=320.0,
                        arm_r_deg=24.0 * math.sin(t * 2.6),
                        mouth_open=lili_amp, mouth_viseme="talk" if lili_gate else "closed",
                        blink_centers=[26.0, 29.5],
                    )
                    frame = st.render_foreground_and_grade(frame, fi, t, pan_x=15.0 * u_s, particle_kind="snow", particle_count=54)
                else:
                    u_s = (u_sc - 0.86) / 0.14
                    st = stages["poppy"]
                    frame = st.render_backdrop(t, pan_x=-12.0 + 24.0 * u_s, zoom=1.04)
                    # Straw hat restored immediately!
                    tel = driver.step_and_composite(
                        frame, fi, t, 880.0 + 260.0 * u_s, 480.0 + 10.0 * math.sin(t * 2.2),
                        orientation="three_quarter_r", variant="default", scale_px=300.0,
                        mouth_open=lili_amp, mouth_viseme="talk" if lili_gate else "closed",
                        blink_centers=[33.0], emit_slipstream=True,
                    )
                    frame = st.render_foreground_and_grade(frame, fi, t, pan_x=12.0 * u_s, particle_kind="pollen", particle_count=32)

            elif sid == "sc_20":
                st = stages["epilogue"]
                frame = st.render_backdrop(t, pan_x=-15.0 + 30.0 * u_sc, zoom=1.03)
                bfly_orange.draw(frame, 360.0 + 80.0 * math.sin(t * 0.9), 520.0 + 30.0 * math.cos(t * 1.4), 150.0, t, flap_hz=4.0)
                bfly_purple.draw(frame, 1540.0 + 70.0 * math.cos(t * 0.8), 510.0 + 28.0 * math.sin(t * 1.3), 175.0, t, facing=-1.0, flap_hz=4.2)

                if sh_idx == 0:
                    # Trace glowing golden heart in the evening sky!
                    hx, hy = heart_curve_xy(sh_u, cx=960.0, cy=380.0, scale=12.5)
                    if fi % 2 == 0:
                        heart_pts.append((hx, hy))
                    if heart_pts:
                        glow_pts = [(px, py, 5.2, 0.72 + 0.25 * math.sin(t * 3.0 + idx * 0.3)) for idx, (px, py) in enumerate(heart_pts)]
                        add_glow_particles(frame, glow_pts)
                    ori = "three_quarter_r" if math.cos(sh_u * 2 * math.pi) >= 0 else "three_quarter_l"
                    tel = driver.step_and_composite(
                        frame, fi, t, hx, hy, orientation=ori, scale_px=275.0,
                        body_tilt_deg=8.0, blink_centers=[4.0, 9.5], emit_slipstream=True,
                    )
                else:
                    if heart_pts:
                        glow_pts = [(px, py, 4.8, 0.65 * (1.0 - 0.5 * sh_u)) for idx, (px, py) in enumerate(heart_pts)]
                        add_glow_particles(frame, glow_pts)
                    tel = driver.step_and_composite(
                        frame, fi, t, 960.0, 545.0 + 10.0 * math.sin(t * 2.0),
                        orientation="front" if sh_u < 0.75 else "three_quarter_r", scale_px=345.0,
                        arm_l_deg=-26.0 * math.sin(t * 3.5), arm_r_deg=32.0 * math.sin(t * 3.5),
                        mouth_open=lili_amp, mouth_viseme="talk" if lili_gate else "closed",
                        blink_centers=[16.5, 22.0, 27.5],
                    )
                frame = st.render_foreground_and_grade(frame, fi, t, pan_x=15.0 * u_sc, sunbeam_origin_x=0.50, sunbeam_strength=0.16, particle_kind="pollen", particle_count=34)

            elif sid == "credits_final":
                st = stages["night"]
                frame = st.render_backdrop(t, pan_x=-10.0 + 20.0 * u_sc, zoom=1.02)
                frame = st.render_foreground_and_grade(frame, fi, t, pan_x=10.0 * u_sc, particle_kind="stars", particle_count=55, fg_grass_sway=False)
                draw_particles(frame, t, kind="fireflies", count=20, seed=2121)

                # Soft warm cream parchment panel on left + canonical BD p. 15 Lili on right
                panel_a = 0.84 * smoothstep(0.0, 1.2, t)
                x0_p, y0_p, x1_p, y1_p = 110, 90, 1180, 990
                parch = np.array([0.96, 0.91, 0.81], dtype=np.float32)
                frame[y0_p:y1_p, x0_p:x1_p] = frame[y0_p:y1_p, x0_p:x1_p] * (1.0 - panel_a * 0.86) + parch * (panel_a * 0.86)

                composite_rgba(frame, stages["p15_lili"], 1530.0, 560.0 + 16.0 * math.sin(t * 1.4), 560.0, angle_deg=2.5 * math.sin(t * 0.9))

                # Scroll verbatim BD p. 15 credits + local studio credits smoothly
                credits_lines = [
                    ("L'ABEILLE VOYAGEUSE", True, (68, 42, 22)),
                    ("", False, (68, 42, 22)),
                    ("... Texte intégral et inédit ...", False, (86, 56, 32)),
                    ("Illustrations de Jérémy V.", True, (68, 42, 22)),
                    ("Couverture de P. SWILLE.V", False, (68, 42, 22)),
                    ("IA", False, (86, 56, 32)),
                    ("", False, (68, 42, 22)),
                    ("Anjou Édition Pour Les Nuls", True, (118, 52, 34)),
                    ("http://anjou-edition-pour-les-nuls.ags49.fr", False, (86, 56, 32)),
                    ("Dépôt légal du : 6 juillet 2020", False, (68, 42, 22)),
                    ("à : 92 INPI - Courbevoie - France", False, (68, 42, 22)),
                    ("(Publication destinée à la jeunesse).", False, (86, 56, 32)),
                    ("", False, (68, 42, 22)),
                    ("— PRODUCTION ANIMATION 2D V6 (100 % LOCALE) —", True, (118, 52, 34)),
                    ("Animation 2D & Rigging : Pipeline Python / OpenCV / PoseBank V6", False, (68, 42, 22)),
                    ("Voix Françaises Locales : Qwen3-TTS 1.7B VoiceDesign & ChatterBox 23L", False, (68, 42, 22)),
                    ("Musique Originale : Ouverture Sol Majeur & Final Fa Majeur (48 kHz)", False, (68, 42, 22)),
                    ("", False, (68, 42, 22)),
                    ("Merci pour votre voyage avec Lili !", True, (148, 58, 42)),
                ]
                pil_cr = Image.new("RGBA", (x1_p - x0_p, y1_p - y0_p), (0, 0, 0, 0))
                dr_cr = ImageDraw.Draw(pil_cr)
                f_b = load_font(34, bold=True)
                f_r = load_font(27, bold=False)
                base_y = int(round(780.0 - u_sc * 920.0))
                for li, (txt, is_b, col) in enumerate(credits_lines):
                    if not txt:
                        continue
                    fnt = f_b if is_b else f_r
                    yy_l = base_y + li * 48
                    if -50 <= yy_l <= (y1_p - y0_p):
                        bb_t = dr_cr.textbbox((0, 0), txt, font=fnt)
                        tw = bb_t[2] - bb_t[0]
                        dr_cr.text(((x1_p - x0_p - tw) // 2, yy_l), txt, font=fnt, fill=(*col, 255))
                cr_arr = np.asarray(pil_cr, dtype=np.float32) / 255.0
                ca = cr_arr[:, :, 3:4]
                frame[y0_p:y1_p, x0_p:x1_p] = frame[y0_p:y1_p, x0_p:x1_p] * (1.0 - ca) + cr_arr[:, :, :3] * ca

                active_acting = False
                tel = {"subject_bbox": [1260, 260, 1800, 860], "mouth_viseme": "closed", "acting_clock_frame": fi, "mouth_roi": None}
                if fi >= nf - 45:
                    fade_mul = max(0.0, float(nf - 1 - fi) / 45.0)
                    frame *= fade_mul

            u8 = np.clip(frame * 255.0 + 0.5, 0.0, 255.0).astype(np.uint8)
            proc.stdin.write(u8.tobytes())

            cuts.record_subject_frame(fi, tel, active_acting=active_acting)
            roi_timeline.append(cuts.subject_roi_timeline[-1])
            frame_telemetry.append({
                "frame": fi,
                "rms": round(active_rms, 4),
                "gate_open": bool(active_gate),
                "viseme": tel.get("mouth_viseme", "closed") if active_gate else "closed",
                "speaker": active_spk if active_gate else "",
            })

        proc.stdin.close()
        rc = proc.wait()
        if rc != 0:
            raise RuntimeError(f"ffmpeg failed encoding {sid} (rc={rc})")

        probe = ffprobe_video_summary(tmp_mp4)
        if probe["nb_frames"] != nf or abs(probe["v_dur"] - probe["a_dur"]) > (1.0 / FPS + 0.005):
            raise RuntimeError(f"Scene {sid} ffprobe validation failed: expected {nf}f, got {probe}")
        os.replace(tmp_mp4, out_mp4)
    finally:
        for p in (tmp_mp4,):
            if p.exists():
                p.unlink()

    cuts.write(FILM_DIR / f"{sid}_cuts.json")
    atomic_write_json(FILM_DIR / f"{sid}_dialogue_telemetry.json", {
        "version": "6.0",
        "fps": FPS,
        "total_frames": nf,
        "dialogue_intervals": on_screen_intervals,
        "frames": frame_telemetry,
    })

    print(f"  [RENDERED] {sid}.mp4 ({nf}f = {dur_s:.2f}s, {out_mp4.stat().st_size / (1024*1024):.1f} MB)", flush=True)
    return roi_timeline, {
        "scene_id": sid,
        "n_frames": nf,
        "duration_s": dur_s,
        "dialogue_intervals": on_screen_intervals,
        "frames": frame_telemetry,
        "cuts": cuts.to_dict(),
    }


# ---------------------------------------------------------------------------
# Full Film Assembly (Continuous 48 kHz Audio + Video Concat + 21 Chapters)
# ---------------------------------------------------------------------------

def assemble_full_film(schedules: list[dict[str, Any]], sfx: dict[str, Path]) -> dict[str, Any]:
    print("=== ASSEMBLING FULL FILM MASTER (21 SEGMENTS + CONTINUOUS 48 kHz AUDIO + 21 CHAPTERS) ===", flush=True)
    TMP_DIR.mkdir(parents=True, exist_ok=True)
    AUDIO_V6_DIR.mkdir(parents=True, exist_ok=True)
    MASTER_MP4.parent.mkdir(parents=True, exist_ok=True)

    # 1. Compute global offsets & verify every scene MP4 exists
    total_frames = 0
    global_cuts = CutsManifest(fps=FPS, total_frames=0)
    global_frames_tel: list[dict[str, Any]] = []
    global_diag_intervals: list[dict[str, Any]] = []
    concat_lines: list[str] = []
    ffmeta_lines = [";FFMETADATA1", "title=L'Abeille Voyageuse (Animation 2D V6)", "artist=Anjou Edition / Studio Local"]

    pilot_cuts = json.loads((PILOT_V6_DIR / "cuts.json").read_text(encoding="utf-8"))
    pilot_tel = json.loads((PILOT_V6_DIR / "dialogue_telemetry.json").read_text(encoding="utf-8"))

    total_samples_acc = 0
    master_bgm_buf: list[np.ndarray] = []
    master_fg_buf: list[np.ndarray] = []
    bgm_cursor_s = 0.0

    for idx_s, sc in enumerate(schedules):
        sid = sc["scene_id"]
        sp = FILM_DIR / f"{sid}.mp4"
        if not sp.exists():
            raise FileNotFoundError(f"Missing rendered scene {sp}")

        pr = ffprobe_video_summary(sp)
        nf = pr["nb_frames"]
        dur_s = nf / float(FPS)
        sf = total_frames
        ef = sf + nf
        global_cuts.add_scene_boundary(sid, sf, ef)
        if sf > 0:
            global_cuts.add_hard_cut(sf)

        concat_lines.append(f"file '{sp.as_posix()}'")
        ffmeta_lines.extend([
            "[CHAPTER]",
            "TIMEBASE=1/30",
            f"START={sf}",
            f"END={ef}",
            f"title=Scene {sc['scene_number']:02d} - {sc['title']}",
        ])

        n_samp = nf * SAMPLES_PER_FRAME
        total_samples_acc += n_samp

        if sid in ("sc_05", "sc_06"):
            # Map M4 pilot telemetry & stems directly
            f_off = 0 if sid == "sc_05" else 540
            for hc in pilot_cuts.get("hard_cuts", []):
                if f_off < int(hc) < f_off + nf:
                    global_cuts.add_hard_cut(sf + (int(hc) - f_off))
            for fw in pilot_cuts.get("fade_windows", []):
                # Only keep fades inside sc_05/sc_06 if not boundary fade-out (handoff is raw!)
                if sid == "sc_05" and fw.get("type") == "fade_in":
                    pass  # raw handoff has no black fade
            for entry in pilot_cuts.get("subject_roi_timeline", []):
                lf = int(entry["frame"])
                if f_off <= lf < f_off + nf:
                    e2 = dict(entry)
                    e2["frame"] = sf + (lf - f_off)
                    global_cuts.subject_roi_timeline.append(e2)
            for pf in pilot_tel.get("frames", []):
                lf = int(pf["frame"])
                if f_off <= lf < f_off + nf:
                    p2 = dict(pf)
                    p2["frame"] = sf + (lf - f_off)
                    global_frames_tel.append(p2)
            for iv in pilot_tel.get("dialogue_intervals", []):
                is0 = int(iv["start_frame"])
                ie0 = int(iv["end_frame"])
                if f_off <= is0 < f_off + nf:
                    iv2 = dict(iv)
                    iv2["start_frame"] = sf + (is0 - f_off)
                    iv2["end_frame"] = sf + min(nf, ie0 - f_off)
                    iv2["start_s"] = round(iv2["start_frame"] / float(FPS), 4)
                    iv2["end_s"] = round(iv2["end_frame"] / float(FPS), 4)
                    global_diag_intervals.append(iv2)

            # Extract raw stems for sc_05 (first 18s) / sc_06 (last 17s)
            s_i0 = f_off * SAMPLES_PER_FRAME
            s_i1 = s_i0 + n_samp
            bgm_st, _ = read_wav_f32(HANDOFF_DIR / "stem_bgm_v6.wav", SR_48K)
            vl_st, _ = read_wav_f32(HANDOFF_DIR / "stem_vo_lili_v6.wav", SR_48K)
            vf_st, _ = read_wav_f32(HANDOFF_DIR / "stem_vo_fleurs_v6.wav", SR_48K)
            amb_st, _ = read_wav_f32(HANDOFF_DIR / "stem_sfx_amb_v6.wav", SR_48K)
            master_bgm_buf.append(pad_or_trim_samples(bgm_st[s_i0:s_i1], n_samp))
            fg_sum = pad_or_trim_samples(amb_st[s_i0:s_i1], n_samp) * 0.95 + pad_or_trim_samples(vl_st[s_i0:s_i1], n_samp) * 1.08 + pad_or_trim_samples(vf_st[s_i0:s_i1], n_samp) * 1.02
            master_fg_buf.append(fg_sum)
        else:
            sc_cuts = json.loads((FILM_DIR / f"{sid}_cuts.json").read_text(encoding="utf-8"))
            sc_tel = json.loads((FILM_DIR / f"{sid}_dialogue_telemetry.json").read_text(encoding="utf-8"))
            for hc in sc_cuts.get("hard_cuts", []):
                global_cuts.add_hard_cut(sf + int(hc))
            for fw in sc_cuts.get("fade_windows", []):
                global_cuts.add_fade_window(sf + int(fw["start_frame"]), sf + int(fw["end_frame"]), fw.get("type", "fade"))
            for entry in sc_cuts.get("subject_roi_timeline", []):
                e2 = dict(entry)
                e2["frame"] = sf + int(entry["frame"])
                global_cuts.subject_roi_timeline.append(e2)
            for pf in sc_tel.get("frames", []):
                p2 = dict(pf)
                p2["frame"] = sf + int(pf["frame"])
                global_frames_tel.append(p2)
            for iv in sc_tel.get("dialogue_intervals", []):
                iv2 = dict(iv)
                iv2["start_frame"] = sf + int(iv["start_frame"])
                iv2["end_frame"] = sf + int(iv["end_frame"])
                iv2["start_s"] = round(iv2["start_frame"] / float(FPS), 4)
                iv2["end_s"] = round(iv2["end_frame"] / float(FPS), 4)
                global_diag_intervals.append(iv2)

            bgm_l, fg_l = build_scene_audio_layers(sc, sfx, bgm_cursor_s)
            tmp_bgm = TMP_DIR / f"{sid}_bgm.wav"
            tmp_fg = TMP_DIR / f"{sid}_fg.wav"
            mix_multilayer_audio(bgm_l, duration_s=dur_s, out_wav=tmp_bgm, duck_bgm_on_voice=False)
            mix_multilayer_audio(fg_l, duration_s=dur_s, out_wav=tmp_fg, duck_bgm_on_voice=False)
            b_arr, _ = read_wav_f32(tmp_bgm, SR_48K)
            f_arr, _ = read_wav_f32(tmp_fg, SR_48K)
            master_bgm_buf.append(pad_or_trim_samples(b_arr, n_samp))
            master_fg_buf.append(pad_or_trim_samples(f_arr, n_samp))
            if sid not in ("sc_01", "sc_20", "credits_final"):
                bgm_cursor_s += dur_s

        total_frames = ef

    global_cuts.total_frames = total_frames
    global_cuts.dialogue_windows = global_diag_intervals
    global_cuts.write(FILM_DIR / "cuts.json")
    atomic_write_json(FILM_DIR / "dialogue_telemetry.json", {
        "version": "6.0",
        "fps": FPS,
        "total_frames": total_frames,
        "dialogue_intervals": global_diag_intervals,
        "frames": global_frames_tel,
    })

    # 2. Combine ONE continuous 48 kHz master audio track + global voice ducking + two-pass loudnorm
    bgm_full = np.concatenate(master_bgm_buf, axis=0)
    fg_full = np.concatenate(master_fg_buf, axis=0)

    # Smooth voice ducking across entire film using voice-activity telemetry mask
    voice_env = np.zeros(bgm_full.shape[0], dtype=np.float32)
    for iv in global_diag_intervals:
        s_i = max(0, int(round(iv["start_s"] * SR_48K)))
        e_i = min(voice_env.size, int(round(iv["end_s"] * SR_48K)))
        voice_env[s_i:e_i] = 1.0
    # Also duck under Narratrice lines!
    t_cum = 0.0
    for sc in schedules:
        for pl in sc["placed_lines"]:
            s_i = max(0, int(round((t_cum + pl["start_s"]) * SR_48K)))
            e_i = min(voice_env.size, int(round((t_cum + pl["end_s"]) * SR_48K)))
            voice_env[s_i:e_i] = 1.0
        t_cum += sc["duration_s"]
    win_duck = int(0.22 * SR_48K)
    smooth_v = np.convolve(voice_env, np.ones(win_duck, dtype=np.float32) / float(win_duck), mode="same")
    duck_gain = (1.0 - 0.42 * np.clip(smooth_v, 0.0, 1.0))[:, None]

    raw_master_wav = TMP_DIR / "full_film_raw_mix.wav"
    film_master_wav = FILM_DIR / "master_audio_48k.wav"
    audio_v6_master_wav = AUDIO_V6_DIR / "master_audio_48k.wav"
    combined = np.clip(bgm_full * duck_gain + fg_full, -0.96, 0.96)
    write_wav_pcm16(raw_master_wav, combined, SR_48K)

    total_dur_s = total_frames / float(FPS)
    loud_info = master_loudnorm_two_pass(
        raw_master_wav, film_master_wav, target_i=-16.0, target_tp=-1.0, exact_duration_s=total_dur_s
    )
    shutil.copy2(film_master_wav, audio_v6_master_wav)
    print(f"  [MASTER AUDIO] {film_master_wav.name} | {loud_info['output_stats']} | dur={loud_info['duration_s']:.3f}s", flush=True)

    # 3. Video stream concatenation + FFMETADATA chapters + single-pass AAC mux
    concat_file = TMP_DIR / "concat_video.txt"
    ffmeta_file = FILM_DIR / "ffmetadata.txt"
    video_only_mp4 = TMP_DIR / "master_video_only.mp4"
    tmp_master_mp4 = MASTER_MP4.with_suffix(".tmp.mp4")

    atomic_write_text(concat_file, "\n".join(concat_lines) + "\n")
    atomic_write_text(ffmeta_file, "\n".join(ffmeta_lines) + "\n")

    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(concat_file), "-an", "-c:v", "copy", str(video_only_mp4)],
        check=True,
    )
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-i", str(video_only_mp4),
            "-i", str(film_master_wav),
            "-i", str(ffmeta_file),
            "-map", "0:v:0", "-map", "1:a:0", "-map_metadata", "2", "-map_chapters", "2",
            "-c:v", "copy",
            "-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-ac", "2",
            "-metadata:s:a:0", "language=fra",
            "-shortest", "-movflags", "+faststart",
            str(tmp_master_mp4),
        ],
        check=True,
    )

    m_probe = ffprobe_video_summary(tmp_master_mp4)
    if m_probe["nb_frames"] != total_frames or abs(m_probe["v_dur"] - m_probe["a_dur"]) > (1.0 / FPS + 0.01):
        raise RuntimeError(f"Master MP4 ffprobe check failed: expected {total_frames}f, got {m_probe}")
    os.replace(tmp_master_mp4, MASTER_MP4)
    print(f"=== FULL FILM MASTER READY: {MASTER_MP4} ({total_frames}f = {total_dur_s:.2f}s, {MASTER_MP4.stat().st_size / (1024*1024):.1f} MB) ===", flush=True)
    return {"total_frames": total_frames, "total_duration_s": total_dur_s, "master_probe": m_probe, "loudness": loud_info["output_stats"]}


# ---------------------------------------------------------------------------
# Entrypoint & Parallel Scene Worker
# ---------------------------------------------------------------------------

def _worker_render_scene(task: tuple[dict[str, Any], dict[str, Path], float]) -> tuple[str, int, float]:
    sc, sfx, bgm_cursor_s = task
    cv2.setNumThreads(2)
    pose_bank, full_baskets, clean_arm_r = prepare_clean_pose_bank()
    pose_bank.get_orientation("three_quarter_r", "default").parts["arm_r"] = clean_arm_r
    rig = LiliRigV6(pose_bank)
    driver = LiliActorDriver(rig, full_baskets)
    assets_cache: dict[str, Any] = {}
    render_scene_frames(sc, driver, sfx, bgm_cursor_s, assets_cache)
    return sc["scene_id"], sc["n_frames"], sc["duration_s"]


def main() -> int:
    parser = argparse.ArgumentParser(description="M5 Full Film Renderer (L'Abeille Voyageuse V6)")
    parser.add_argument("--only", type=str, default="", help="Comma-separated scene_ids (e.g. sc_01,sc_02)")
    parser.add_argument("--force", action="store_true", help="Re-render scenes already in checkpoint")
    parser.add_argument("--dry-run", action="store_true", help="Print voice-driven schedule without rendering")
    parser.add_argument("--assemble-only", action="store_true", help="Skip rendering and assemble full film master")
    parser.add_argument("--workers", type=int, default=1, help="Number of parallel scene render workers (e.g. 8)")
    args = parser.parse_args()

    dec = json.loads(DECOUPAGE_PATH.read_text(encoding="utf-8"))
    voice_manifest = json.loads(VOICE_MANIFEST_PATH.read_text(encoding="utf-8"))
    handoff = json.loads((HANDOFF_DIR / "handoff_timings.json").read_text(encoding="utf-8"))

    schedules = compute_scene_schedules(dec, voice_manifest, handoff)
    only_set = {x.strip() for x in args.only.split(",") if x.strip()}

    tot_s = sum(s["duration_s"] for s in schedules)
    tot_f = sum(s["n_frames"] for s in schedules)
    print(f"=== M5 FULL FILM V6 SCHEDULE: {len(schedules)} segments | {tot_f} frames ({tot_s:.2f}s = {tot_s/60.0:.2f} min) ===", flush=True)
    if args.dry_run:
        for s in schedules:
            print(f"  {s['scene_id']:14s} | {s['n_frames']:4d}f ({s['duration_s']:5.2f}s) | lines={len(s['placed_lines'])} | {s['title']}", flush=True)
        return 0

    sfx = build_sfx_cache()
    ckpt = json.loads(CKPT_PATH.read_text(encoding="utf-8")) if CKPT_PATH.exists() else {"version": "6.0", "scenes": {}}
    sc_ckpt: dict[str, Any] = ckpt.setdefault("scenes", {})

    if not args.assemble_only:
        pending_tasks: list[tuple[dict[str, Any], dict[str, Path], float]] = []
        bgm_cursor_s = 0.0
        for sc in schedules:
            sid = sc["scene_id"]
            run_this = (not only_set) or (sid in only_set)
            out_mp4 = FILM_DIR / f"{sid}.mp4"

            if sid in ("sc_05", "sc_06"):
                if run_this:
                    src_raw = HANDOFF_DIR / f"{sid}_raw.mp4"
                    if args.force or not out_mp4.exists() or out_mp4.stat().st_size != src_raw.stat().st_size:
                        FILM_DIR.mkdir(parents=True, exist_ok=True)
                        tmp_c = out_mp4.with_suffix(".tmp.mp4")
                        shutil.copy2(src_raw, tmp_c)
                        os.replace(tmp_c, out_mp4)
                    sc_ckpt[sid] = {"status": "handoff_copied", "n_frames": sc["n_frames"], "duration_s": sc["duration_s"]}
                    atomic_write_json(CKPT_PATH, ckpt)
                    print(f"  [HANDOFF] {sid}.mp4 copied verbatim from {src_raw.name} ({sc['n_frames']}f)", flush=True)
                continue

            cur_bgm = bgm_cursor_s
            if sid not in ("sc_01", "sc_20", "credits_final"):
                bgm_cursor_s += sc["duration_s"]

            if not run_this:
                continue

            if (
                not args.force
                and sid in sc_ckpt
                and out_mp4.exists()
                and (FILM_DIR / f"{sid}_cuts.json").exists()
                and (FILM_DIR / f"{sid}_dialogue_telemetry.json").exists()
            ):
                print(f"  [SKIP-CKPT] {sid}.mp4 ({sc['n_frames']}f)", flush=True)
                continue

            pending_tasks.append((sc, sfx, cur_bgm))

        if pending_tasks:
            # Schedule longest scenes first to minimize tail latency across workers
            pending_tasks.sort(key=lambda item: item[0]["n_frames"], reverse=True)
            n_workers = max(1, min(int(args.workers), len(pending_tasks)))
            print(f"  Rendering {len(pending_tasks)} scenes using {n_workers} worker(s)...", flush=True)
            if n_workers == 1:
                pose_bank, full_baskets, clean_arm_r = prepare_clean_pose_bank()
                pose_bank.get_orientation("three_quarter_r", "default").parts["arm_r"] = clean_arm_r
                rig = LiliRigV6(pose_bank)
                driver = LiliActorDriver(rig, full_baskets)
                assets_cache: dict[str, Any] = {}
                for sc, sfx_d, cur_bgm in pending_tasks:
                    render_scene_frames(sc, driver, sfx_d, cur_bgm, assets_cache)
                    sc_ckpt[sc["scene_id"]] = {"status": "rendered", "n_frames": sc["n_frames"], "duration_s": sc["duration_s"]}
                    atomic_write_json(CKPT_PATH, ckpt)
            else:
                ctx = multiprocessing.get_context("spawn")
                with concurrent.futures.ProcessPoolExecutor(max_workers=n_workers, mp_context=ctx) as ex:
                    futs = {ex.submit(_worker_render_scene, item): item[0]["scene_id"] for item in pending_tasks}
                    for fut in concurrent.futures.as_completed(futs):
                        sid_done, nf_done, dur_done = fut.result()
                        sc_ckpt[sid_done] = {"status": "rendered", "n_frames": nf_done, "duration_s": dur_done}
                        atomic_write_json(CKPT_PATH, ckpt)

    # Assemble master only if all 21 scene MP4s exist
    missing_all = [s["scene_id"] for s in schedules if not (FILM_DIR / f"{s['scene_id']}.mp4").exists()]
    if missing_all:
        print(f"Skipping master assembly; pending scenes: {missing_all}", flush=True)
        return 0

    assemble_full_film(schedules, sfx)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
