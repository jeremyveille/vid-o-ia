"""
redirect_scenes_v11.py — V11 Cinematic Re-Director & Living-Environment Pass
for ALL remaining chapters of L'Abeille Voyageuse (sc_01..sc_04, sc_07..sc_12, sc_14..sc_20, credits_final).

Fixes the systemic static-camera weakness identified in the V10 full-film visual audit:
  - Breaks 20–38s locked wide frames into motivated, smooth Hermite/Bezier camera moves
    (gentle push-ins, lateral drifts, crane pull-backs, breathing holds).
  - Adds subtle, mood-appropriate LIVING ATMOSPHERE particles & light:
      * Morning golden dust motes & dawn sun glow (sc_01, sc_02, sc_03, sc_20)
      * Fountain / waterfall mist shimmer & droplets (sc_04, sc_11)
      * Multi-phase drifting petals & honey-gold pollen (sc_07, sc_08, sc_09, sc_10, sc_12, sc_14, sc_15, sc_16, sc_17)
      * Subtle twinkling stars & breathing warm lantern glow (sc_18, credits_final)
      * Seasonal life (spring petals -> summer shimmer -> autumn leaves -> winter snow in sc_19)
  - Preserves 100% of Lili's canonical identity, lip-sync, timing, and Parisian French voices!
  - Uses lossless/high-quality CRF 15 bt709 H.264 intermediates so final Master (CRF 15) and
    Partage (CRF 21) encodes are razor clean.
"""
from __future__ import annotations

import json
import math
import subprocess
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

W, H, FPS = 1920, 1080, 30


@dataclass(frozen=True)
class SceneDirection:
    scene_id: str
    title: str
    mood: str  # dawn | meadow | water | poppy | golden | sunset | night | seasons | epilogue | credits
    # Camera keyframes: list of (u_norm, zoom, cx_off_px, cy_off_px)
    cam_keys: list[tuple[float, float, float, float]]
    particle_kind: str  # pollen | petals | mist | dust | stars | seasons | none
    particle_count: int = 18
    glow_xy: tuple[float, float] = (0.78, 0.22)
    glow_rgb: tuple[float, float, float] = (1.0, 0.88, 0.58)
    glow_strength: float = 0.045
    vignette: float = 0.14


def _hermite_eval(keys: list[tuple[float, float, float, float]], u: float) -> tuple[float, float, float]:
    """Smooth cubic-eased multi-keyframe camera interpolation (C1 continuous, zero linear robotic look)."""
    if u <= keys[0][0]:
        return keys[0][1], keys[0][2], keys[0][3]
    if u >= keys[-1][0]:
        return keys[-1][1], keys[-1][2], keys[-1][3]
    for i in range(len(keys) - 1):
        u0, z0, x0, y0 = keys[i]
        u1, z1, x1, y1 = keys[i + 1]
        if u0 <= u <= u1:
            t = (u - u0) / max(1e-6, u1 - u0)
            s = t * t * (3.0 - 2.0 * t)
            return z0 + (z1 - z0) * s, x0 + (x1 - x0) * s, y0 + (y1 - y0) * s
    return keys[-1][1], keys[-1][2], keys[-1][3]


def _make_vignette(strength: float) -> np.ndarray:
    yy = np.linspace(-1.0, 1.0, H, dtype=np.float32)[:, None]
    xx = np.linspace(-1.0, 1.0, W, dtype=np.float32)[None, :]
    r2 = xx * xx * 0.85 + yy * yy * 1.15
    return np.clip(1.0 - r2 * strength, 0.72, 1.0)[:, :, None]


def _make_glow_mask(xy: tuple[float, float]) -> np.ndarray:
    yy = np.linspace(0.0, 1.0, H, dtype=np.float32)[:, None]
    xx = np.linspace(0.0, 1.0, W, dtype=np.float32)[None, :]
    d2 = ((xx - xy[0]) / 0.42) ** 2 + ((yy - xy[1]) / 0.48) ** 2
    return np.exp(-d2 * 1.15)[:, :, None]


def _init_particles(count: int, seed: int) -> list[dict]:
    rng = np.random.default_rng(seed)
    pts = []
    for _ in range(count):
        pts.append({
            "x": float(rng.uniform(0, W)),
            "y": float(rng.uniform(0, H)),
            "vx": float(rng.uniform(14.0, 42.0)),
            "vy": float(rng.uniform(-12.0, 18.0)),
            "r": float(rng.uniform(1.8, 5.2)),
            "phase": float(rng.uniform(0, math.tau)),
            "alpha": float(rng.uniform(0.28, 0.72)),
            "freq": float(rng.uniform(0.7, 1.9)),
        })
    return pts


def _draw_living_particles(frame: np.ndarray, pts: list[dict], t: float, kind: str, u: float) -> None:
    if kind == "none" or not pts:
        return
    ov = frame.copy()
    for p in pts:
        if kind == "seasons":
            # 0.0-0.25 spring pink petals | 0.25-0.50 summer pollen | 0.50-0.75 autumn leaves | 0.75-1.0 winter snow
            if u < 0.25:
                sub = "petals"
            elif u < 0.50:
                sub = "pollen"
            elif u < 0.75:
                sub = "leaves"
            else:
                sub = "snow"
        else:
            sub = kind

        if sub == "snow":
            px = (p["x"] + t * p["vx"] * 0.55 + math.sin(t * p["freq"] + p["phase"]) * 28.0) % W
            py = (p["y"] + t * (48.0 + p["r"] * 9.0)) % H
            col = (248, 250, 255)  # BGR
            cv2.circle(ov, (int(px), int(py)), max(2, int(p["r"])), col, -1, cv2.LINE_AA)
        elif sub == "leaves":
            px = (p["x"] + t * (p["vx"] * 1.45) + math.sin(t * 2.1 + p["phase"]) * 22.0) % W
            py = (p["y"] + t * (32.0 + p["r"] * 6.0)) % H
            col = (48, 128, 224) if (int(p["phase"] * 10) % 2 == 0) else (36, 86, 205)
            cv2.ellipse(ov, (int(px), int(py)), (int(p["r"] * 1.9), int(p["r"] * 0.85)),
                        (t * 65.0 + p["phase"] * 50.0) % 360.0, 0, 360, col, -1, cv2.LINE_AA)
        elif sub == "petals":
            px = (p["x"] + t * (p["vx"] * 1.25) + math.sin(t * 1.6 + p["phase"]) * 18.0) % W
            py = (p["y"] + t * (16.0 + p["r"] * 2.5) + math.cos(t * 1.2 + p["phase"]) * 8.0) % H
            col = (182, 165, 252) if (int(p["phase"] * 10) % 2 == 0) else (105, 118, 245)
            cv2.ellipse(ov, (int(px), int(py)), (int(p["r"] * 1.7), int(p["r"] * 0.78)),
                        (t * 48.0 + p["phase"] * 40.0) % 360.0, 0, 360, col, -1, cv2.LINE_AA)
        elif sub == "mist":
            px = (p["x"] + t * p["vx"] * 0.65) % W
            py = (p["y"] - t * 14.0 + math.sin(t * p["freq"] + p["phase"]) * 9.0) % H
            cv2.circle(ov, (int(px), int(py)), max(2, int(p["r"] * 1.15)), (250, 248, 236), -1, cv2.LINE_AA)
        elif sub == "stars":
            tw = 0.45 + 0.55 * math.sin(t * (2.0 + p["freq"]) + p["phase"])
            if p["y"] < H * 0.58:
                cv2.circle(ov, (int(p["x"]), int(p["y"])), max(1, int(p["r"] * 0.55 * (0.7 + tw * 0.6))),
                           (210, 244, 255), -1, cv2.LINE_AA)
        else:  # warm honey-gold pollen / dawn dust
            px = (p["x"] + t * p["vx"] * 0.55 + math.sin(t * p["freq"] + p["phase"]) * 14.0) % W
            py = (p["y"] + t * p["vy"] * 0.35 + math.cos(t * (p["freq"] * 0.85) + p["phase"]) * 10.0) % H
            r = max(1, int(p["r"] * 0.68))
            cv2.circle(ov, (int(px), int(py)), r + 2, (98, 206, 255), -1, cv2.LINE_AA)  # soft gold halo (BGR)
            cv2.circle(ov, (int(px), int(py)), r, (188, 246, 255), -1, cv2.LINE_AA)      # warm cream core

    alpha = 0.24 if kind in ("mist", "stars") else 0.34
    cv2.addWeighted(ov, alpha, frame, 1.0 - alpha, 0.0, dst=frame)


def process_scene_v11(src_mp4: Path, dst_mp4: Path, cfg: SceneDirection, crf: int = 15) -> dict:
    cap = cv2.VideoCapture(str(src_mp4))
    nf = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    fps_in = cap.get(cv2.CAP_PROP_FPS) or 30.0
    if nf <= 0:
        raise RuntimeError(f"Empty video: {src_mp4}")

    vig = _make_vignette(cfg.vignette)
    glow_m = _make_glow_mask(cfg.glow_xy)
    glow_bgr = np.array([cfg.glow_rgb[2], cfg.glow_rgb[1], cfg.glow_rgb[0]], dtype=np.float32)[None, None, :]
    pts = _init_particles(cfg.particle_count, seed=abs(hash(cfg.scene_id)) % 100000)

    tmp_vid = dst_mp4.with_suffix(".vonly.mp4")
    proc = subprocess.Popen([
        "ffmpeg", "-y", "-v", "error",
        "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
        "-c:v", "libx264", "-profile:v", "high", "-level", "4.1",
        "-crf", str(crf), "-preset", "medium", "-pix_fmt", "yuv420p",
        "-r", str(FPS), "-fps_mode", "cfr",
        "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
        "-an", str(tmp_vid),
    ], stdin=subprocess.PIPE)

    written = 0
    while True:
        ok, bgr = cap.read()
        if not ok:
            break
        if bgr.shape[1] != W or bgr.shape[0] != H:
            bgr = cv2.resize(bgr, (W, H), interpolation=cv2.INTER_LANCZOS4)

        u = written / float(max(1, nf - 1))
        t = written / float(FPS)
        z, ox, oy = _hermite_eval(cfg.cam_keys, u)
        # Subtle living handheld/crane breathing (+/- 1.6 px) so holds never look dead
        if cfg.mood != "credits":
            ox += math.sin(t * 0.55) * 2.4
            oy += math.cos(t * 0.42) * 1.4

        if z > 1.0005 or abs(ox) > 0.2 or abs(oy) > 0.2:
            cw = W / z
            ch = H / z
            cx = max(cw * 0.5, min(W - cw * 0.5, W * 0.5 + ox))
            cy = max(ch * 0.5, min(H - ch * 0.5, H * 0.5 + oy))
            M = np.array([[z, 0.0, -(cx - cw * 0.5) * z], [0.0, z, -(cy - ch * 0.5) * z]], dtype=np.float32)
            out = cv2.warpAffine(bgr, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT_101)
        else:
            out = bgr.copy()

        # Subtle living atmosphere particles
        _draw_living_particles(out, pts, t, cfg.particle_kind, u)

        # Gentle breathing sunlight / lantern glow + cinematic soft vignette
        f = out.astype(np.float32) / 255.0
        breath = 0.85 + 0.15 * math.sin(t * (1.8 if cfg.mood == "night" else 0.72))
        if cfg.glow_strength > 0.001:
            f = f + glow_m * glow_bgr * (cfg.glow_strength * breath)
        f = np.clip(f * vig, 0.0, 1.0)
        proc.stdin.write((f * 255.0 + 0.5).astype(np.uint8).tobytes())
        written += 1

    cap.release()
    proc.stdin.close()
    proc.wait()
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg encode failed: {dst_mp4}")

    # Mux original 48 kHz Parisian French audio intact
    subprocess.run([
        "ffmpeg", "-y", "-v", "error",
        "-i", str(tmp_vid), "-i", str(src_mp4),
        "-map", "0:v:0", "-map", "1:a:0",
        "-c:v", "copy",
        "-af", "aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo",
        "-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-ac", "2",
        "-metadata:s:a:0", "language=fra",
        "-shortest", "-movflags", "+faststart", str(dst_mp4),
    ], check=True)
    tmp_vid.unlink(missing_ok=True)
    return {"scene": cfg.scene_id, "frames": written, "fps_in": round(fps_in, 2), "size_mb": round(dst_mp4.stat().st_size / 1048576, 2)}


def get_directions() -> list[SceneDirection]:
    return [
        SceneDirection("sc_01", "Scene 01 - Ouverture, Prairie & Ruches de Lili", "dawn",
                       [(0.0, 1.00, 0, 0), (0.45, 1.05, -24, -8), (0.78, 1.08, 18, -10), (1.0, 1.02, 0, 0)],
                       "pollen", 20, (0.82, 0.18), (1.0, 0.90, 0.62), 0.055, 0.13),
        SceneDirection("sc_02", "Scene 02 - Préparation & Porte « À l'aventure ! »", "dawn",
                       [(0.0, 1.00, 0, 0), (0.55, 1.07, -18, 12), (1.0, 1.02, 16, 0)],
                       "pollen", 14, (0.68, 0.28), (1.0, 0.88, 0.56), 0.05, 0.15),
        SceneDirection("sc_03", "Scene 03 - Envol sur les Collines Dorées", "meadow",
                       [(0.0, 1.06, -42, 6), (0.5, 1.03, 0, -6), (1.0, 1.07, 42, 0)],
                       "pollen", 24, (0.52, 0.18), (1.0, 0.92, 0.68), 0.048, 0.11),
        SceneDirection("sc_04", "Scene 04 - Jardins Parfumés & Ancienne Fontaine", "water",
                       [(0.0, 1.01, -22, 0), (0.55, 1.08, 22, 8), (1.0, 1.02, 0, -4)],
                       "mist", 22, (0.64, 0.26), (0.94, 0.98, 1.0), 0.04, 0.13),
        # sc_05-06 replaced by Pilote_Coquelicots_V11_1080p30.mp4
        SceneDirection("sc_07", "Scene 07 - Les Tulipes Ballerines Rigolotes", "meadow",
                       [(0.0, 1.02, -26, 4), (0.48, 1.09, 28, 10), (1.0, 1.03, 0, -4)],
                       "petals", 20, (0.76, 0.18), (1.0, 0.92, 0.72), 0.045, 0.12),
        SceneDirection("sc_08", "Scene 08 - Les Marguerites Timides", "meadow",
                       [(0.0, 1.01, 0, 0), (0.52, 1.08, 26, 10), (1.0, 1.02, -16, 0)],
                       "pollen", 20, (0.72, 0.22), (1.0, 0.92, 0.70), 0.045, 0.12),
        SceneDirection("sc_09", "Scene 09 - Les Roses Confiture", "meadow",
                       [(0.0, 1.02, -28, 6), (0.48, 1.07, 14, 4), (1.0, 1.01, 24, -4)],
                       "petals", 18, (0.70, 0.22), (1.0, 0.88, 0.72), 0.048, 0.14),
        SceneDirection("sc_10", "Scene 10 - La Sagesse du Vieux Tournesol", "golden",
                       [(0.0, 1.01, -24, 6), (0.50, 1.07, 26, -8), (1.0, 1.03, 8, -4)],
                       "pollen", 22, (0.78, 0.20), (1.0, 0.88, 0.52), 0.06, 0.13),
        SceneDirection("sc_11", "Scene 11 - Belles Découvertes : Cascade & Carte", "water",
                       [(0.0, 1.04, -20, -14), (0.55, 1.08, 12, 8), (1.0, 1.02, 22, -4)],
                       "mist", 28, (0.55, 0.34), (0.95, 0.98, 1.0), 0.048, 0.13),
        SceneDirection("sc_12", "Scene 12 - Nouveaux Amis & Pique-Nique", "meadow",
                       [(0.0, 1.01, 0, 0), (0.46, 1.09, -8, 18), (0.80, 1.06, 16, 8), (1.0, 1.01, 0, 0)],
                       "pollen", 18, (0.72, 0.20), (1.0, 0.91, 0.65), 0.048, 0.12),
        # sc_13 replaced by Pilote_Fleur_Fatiguee_V11_1080p30.mp4
        SceneDirection("sc_14", "Scene 14 - Le Réveil des Marguerites", "meadow",
                       [(0.0, 1.02, -22, 4), (0.55, 1.08, 22, 8), (1.0, 1.01, 0, -4)],
                       "pollen", 24, (0.65, 0.20), (1.0, 0.92, 0.62), 0.052, 0.12),
        SceneDirection("sc_15", "Scene 15 - Le Papillon Violet Perdu", "golden",
                       [(0.0, 1.01, -24, 0), (0.52, 1.08, 18, 10), (1.0, 1.02, 0, -4)],
                       "pollen", 20, (0.74, 0.26), (1.0, 0.82, 0.56), 0.058, 0.14),
        SceneDirection("sc_16", "Scene 16 - Coucher de Soleil & Goutte de Miel", "sunset",
                       [(0.0, 1.00, 0, 0), (0.58, 1.09, -12, 10), (1.0, 1.03, 0, 0)],
                       "pollen", 22, (0.68, 0.34), (1.0, 0.72, 0.42), 0.072, 0.16),
        SceneDirection("sc_17", "Scene 17 - Le Secret des Coquelicots", "golden",
                       [(0.0, 1.05, -34, 4), (0.50, 1.01, 0, -4), (1.0, 1.06, 30, 0)],
                       "petals", 20, (0.54, 0.24), (1.0, 0.86, 0.58), 0.055, 0.12),
        SceneDirection("sc_18", "Scene 18 - Nuit Étoilée, Lanterne & 3 Médaillons", "night",
                       [(0.0, 1.02, -16, 0), (0.48, 1.06, 12, -8), (1.0, 1.01, 0, 0)],
                       "stars", 28, (0.68, 0.52), (1.0, 0.86, 0.48), 0.055, 0.18),
        SceneDirection("sc_19", "Scene 19 - Les Aventures aux Quatre Saisons", "seasons",
                       [(0.0, 1.04, -22, 0), (0.50, 1.02, 18, 4), (1.0, 1.05, -14, -2)],
                       "seasons", 30, (0.62, 0.22), (1.0, 0.92, 0.78), 0.04, 0.12),
        SceneDirection("sc_20", "Scene 20 - Épilogue & Morale Finale", "epilogue",
                       [(0.0, 1.06, 16, 6), (0.45, 1.09, -8, -4), (1.0, 1.00, 0, 0)],
                       "pollen", 22, (0.68, 0.22), (1.0, 0.88, 0.58), 0.058, 0.13),
        SceneDirection("credits_final", "Scene 21 - Générique Officiel Cinématographique", "credits",
                       [(0.0, 1.00, 0, 0), (1.0, 1.00, 0, 0)],
                       "stars", 22, (0.78, 0.16), (0.95, 0.96, 1.0), 0.03, 0.08),
    ]
