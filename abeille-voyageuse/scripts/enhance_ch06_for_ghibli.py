"""
enhance_ch06_for_ghibli.py — Non-destructive Studio Ghibli Enhancement & Harmonization
of the Modern 2D Chapter 06 Pilot for seamless integration into L'Abeille Voyageuse.

Preserves 100% of:
  - L_Abeille_Voyageuse_Pilote_Ch06_2D_Moderne_1080p.mp4 (untouched original pilot)
  - Canonical Lili l'abeille identity (pixel-locked HD RGBA triplet from assets/pilot_ch06/)
  - Validated 3-voice French dialogue, BGM, bee buzz & magic pollen chime audio (-13.29 LUFS)

Targeted non-destructive upgrades:
  1. Independent 6-phase animated flapping wings on canonical Lili (Shots 1, 2, 4) + subtle
     buoyant squash-and-stretch and velocity-coupled flight pitch.
  2. Animated sunlight ripples localized strictly to the blue brook water (Shots 1 & 4).
  3. Drifting Studio Ghibli upper-left sunbeams matching Chapter 05 lighting continuity.
  4. Progressive elastic flower perk-up + golden pollen shower in Shot 3.
  5. Targeted Studio Ghibli color/luminance/35mm film grade harmonizing New Ch06
     (mean_val ~0.77 -> ~0.68, warm golden temperature) seamlessly between Ch05 and Ch07,
     with a subtle golden-hour warmth kiss in the final 1.4s anticipating Ch07 sunset.
"""
from __future__ import annotations

import json
import math
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np

PROJECT_DIR = Path(r"C:\Users\jerem\vidéo ia\abeille-voyageuse")
PILOT_MP4 = PROJECT_DIR / "L_Abeille_Voyageuse_Pilote_Ch06_2D_Moderne_1080p.mp4"
ASSETS_DIR = PROJECT_DIR / "assets" / "pilot_ch06"
OUT_DIR = PROJECT_DIR / "ghibli_film" / "chapters_ghibli"
TMP_DIR = PROJECT_DIR / "ghibli_film" / "_tmp_ch06_integration"
OUT_MP4 = OUT_DIR / "ch_06_enhanced_2d_ghibli_30fps.mp4"

OUT_DIR.mkdir(parents=True, exist_ok=True)
TMP_DIR.mkdir(parents=True, exist_ok=True)

sys.path.insert(0, str(PROJECT_DIR / "scripts"))
sys.path.insert(0, str(PROJECT_DIR / "ghibli_film" / "scripts"))
import render_ch06_pilot as p6
import render_ghibli_film as gh

W, H, FPS = 1920, 1080, 30
_GY, _GX = np.mgrid[0:H, 0:W].astype(np.float32)
_VIGNETTE = (
    1.0
    - 0.20 * (((_GX / W - 0.5) * 1.45) ** 2 + ((_GY / H - 0.5) * 1.35) ** 2)
).clip(0.78, 1.0)[:, :, None].astype(np.float32)


def detect_brook_mask(rgb: np.ndarray) -> np.ndarray:
    """Detect blue sunlit brook pixels on the left meadow for subtle animated water shimmer."""
    u8 = np.clip(rgb * 255.0, 0, 255).astype(np.uint8)
    hsv = cv2.cvtColor(u8, cv2.COLOR_RGB2HSV).astype(np.float32)
    hue, sat, val = hsv[:, :, 0], hsv[:, :, 1] / 255.0, hsv[:, :, 2] / 255.0
    # Blue/cyan water in lower-left brook region (y > 0.48, x < 0.62)
    is_water = (
        (hue >= 86) & (hue <= 132) & (sat > 0.22) & (val > 0.28)
        & (_GY > H * 0.46) & (_GX < W * 0.65)
    ).astype(np.float32)
    is_water = cv2.GaussianBlur(is_water, (15, 15), 4.0)
    return np.clip(is_water, 0.0, 1.0)


def add_brook_shimmer(frame: np.ndarray, water_mask: np.ndarray, t: float) -> None:
    """Delicate Studio Ghibli sunlight sparkles drifting along the brook surface."""
    wave1 = np.sin(_GX * 0.042 - t * 4.8 + _GY * 0.025)
    wave2 = np.sin(_GX * 0.075 - t * 6.5 - _GY * 0.018)
    glint = np.clip((wave1 * wave2 - 0.52) / 0.48, 0.0, 1.0) ** 2
    shimmer = (glint * water_mask * 0.34)[:, :, None]
    frame[:] = np.clip(frame + shimmer * np.array([1.0, 0.98, 0.88], dtype=np.float32), 0.0, 1.0)


def add_ghibli_sunbeams(frame: np.ndarray, t: float, strength: float = 0.11) -> None:
    dx = _GX / W - 0.14
    dy = _GY / H + 0.10
    ang = np.arctan2(dy, dx + 1e-4)
    rays = (0.5 + 0.5 * np.sin(ang * 15.0 + t * 0.35)) ** 3
    falloff = np.exp(-((dx * dx + dy * dy) * 1.75))
    beam = (rays * falloff * strength)[:, :, None]
    frame[:] = np.clip(frame + beam * np.array([1.0, 0.92, 0.70], dtype=np.float32), 0.0, 1.0)


def apply_targeted_ghibli_harmony(
    frame: np.ndarray,
    frame_idx: int,
    sunset_kiss: float = 0.0,
    exposure_mult: float = 0.93,
) -> np.ndarray:
    """
    Harmonize Modern 2D Ch06 palette to match surrounding Studio Ghibli chapters (Ch05 & Ch07):
    - Gentle filmic gamma + exposure balance (brings mean_val from ~0.77 into ~0.68 Ghibli range)
    - Warm golden temperature matching Ch05 sunbeams & bridging gracefully into Ch07 sunset
    - Subtle Studio Ghibli 35mm highlight halation + soft optical vignette + fine emulsion grain
    """
    f = np.clip(frame.astype(np.float32), 0.0, 1.0)
    # Filmic gamma & warm Ghibli color temperature
    f = np.power(f, 1.07) * exposure_mult
    r_m = 1.035 + 0.055 * sunset_kiss
    g_m = 0.965 - 0.015 * sunset_kiss
    b_m = 0.885 - 0.065 * sunset_kiss
    f = np.clip(f * np.array([r_m, g_m, b_m], dtype=np.float32) + np.array([0.010, 0.006, 0.008], dtype=np.float32), 0.0, 1.0)

    # Subtle warm highlight halation bloom
    hi = np.clip((f - 0.76) * 2.2, 0.0, 1.0)
    if float(hi.max()) > 0.02:
        small = cv2.resize(hi, (W // 8, H // 8), interpolation=cv2.INTER_AREA)
        bloom = cv2.GaussianBlur(small, (0, 0), 3.0)
        bloom = cv2.resize(bloom, (W, H), interpolation=cv2.INTER_LINEAR)
        f = np.clip(f + bloom * np.array([0.14, 0.11, 0.06], dtype=np.float32), 0.0, 1.0)

    f = f * _VIGNETTE

    # Fine animated 35mm film grain matching render_ghibli_film.py
    rng = np.random.default_rng(600007 + frame_idx * 7919)
    g_small = rng.normal(0.0, 0.010, size=(H // 3, W // 3, 1)).astype(np.float32)
    g_full = cv2.resize(g_small, (W, H), interpolation=cv2.INTER_LINEAR)[:, :, None]
    return np.clip(f + g_full, 0.0, 1.0)


def main() -> int:
    assert PILOT_MP4.exists(), f"Missing original Ch06 Pilot: {PILOT_MP4}"
    timings = json.loads((PROJECT_DIR / "scripts" / "timings_multivoice.json").read_text(encoding="utf-8"))
    ch6 = [c for c in timings["chapters"] if c["index"] == 6][0]
    dur = 15.800
    total_frames = int(round(dur * FPS))  # Exact 474 frames @ 30fps matching pilot!
    segments = ch6["segments"]

    # Extract exact validated audio from the original Ch06 Pilot (lossless PCM 48kHz stereo, -13.29 LUFS!)
    pilot_wav = TMP_DIR / "pilot_ch06_audio_48k.wav"
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error", "-i", str(PILOT_MP4),
            "-vn", "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le",
            str(pilot_wav),
        ],
        check=True,
    )

    print(f"[ENHANCE CH06] Building wing-rigged canonical Lili + Ghibli harmonized 4-shot Ch06 ({total_frames}f @ 30fps)...", flush=True)
    lili_triplet = tuple(gh.harmonize_ghibli_cel(x) for x in p6.build_canonical_lili_sprites())
    lili_rig = gh.build_wing_rigged_triplet(lili_triplet)

    shot1_bg = p6.load_rgb_1080p(ASSETS_DIR / "shot1_meadow_tired.png")
    shot1_water = detect_brook_mask(shot1_bg)
    shot2_bg = p6.build_shot2_meadow_bokeh(shot1_bg)
    shot3_tired = p6.load_rgb_1080p(ASSETS_DIR / "shot3_flowers_tired.png")
    shot3_awake = p6.build_harmonized_shot3_awake(shot3_tired, p6.load_rgb_1080p(ASSETS_DIR / "shot3_flowers_awake.png"))
    shot4_closed, shot4_talk = p6.build_clean_shot4_pair(
        p6.load_rgb_1080p(ASSETS_DIR / "shot4_thanks_closed.png"),
        p6.load_rgb_1080p(ASSETS_DIR / "shot4_bg_clean.png"),
        p6.load_rgb_1080p(ASSETS_DIR / "shot4_thanks_talk.png"),
    )
    shot4_water = detect_brook_mask(shot4_closed)

    T_CUT1, T_CUT2, T_CUT3 = 4.35, 8.75, 12.00
    rng = np.random.default_rng(2026)
    shot2_motes = [(rng.uniform(0.0, 1.0), rng.uniform(-0.8, 1.0), rng.uniform(3.5, 9.5), rng.uniform(0.0, 6.28)) for _ in range(48)]
    shot3_motes = [(rng.uniform(280, 1640), rng.uniform(-120, 420), rng.uniform(140, 290), rng.uniform(4.0, 10.0), rng.uniform(0.0, 6.28)) for _ in range(58)]
    shot4_motes = [(rng.uniform(160, 1760), rng.uniform(140, 960), rng.uniform(18, 52), rng.uniform(3.5, 8.5), rng.uniform(0.0, 6.28)) for _ in range(36)]

    tmp_mp4 = TMP_DIR / "ch06_enhanced_tmp.mp4"
    cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "pipe:0",
        "-i", str(pilot_wav),
        "-map", "0:v:0", "-map", "1:a:0",
        "-c:v", "libx264", "-preset", "medium", "-crf", "16", "-pix_fmt", "yuv420p",
        "-r", str(FPS),
        "-c:a", "aac", "-b:a", "320k", "-ar", "48000", "-ac", "2",
        "-shortest", "-movflags", "+faststart",
        str(tmp_mp4),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)

    trail: list[tuple[float, float, float]] = []

    for f in range(total_frames):
        t = f / float(FPS)
        t_cel = (f // 2) * 2 / float(FPS)  # Clean 15fps cel expressions/blinks
        sunset_kiss = 0.0
        exp_mult = 0.93

        if t < T_CUT1:
            # --- SHOT 1: Wide Meadow + Animated Brook + Organic Swooping Wing-Flapping Lili ---
            u = t / T_CUT1
            sc = 1.01 + 0.065 * p6.smoothstep(0.0, 1.0, u)
            px = -24.0 * p6.smoothstep(0.0, 1.0, u)
            py = -8.0 * p6.smoothstep(0.0, 1.0, u)
            frame = p6.camera_transform(shot1_bg, sc, px, py)
            w_mask = p6.camera_transform(shot1_water[:, :, None], sc, px, py)[:, :, 0] if False else cv2.warpAffine(
                shot1_water,
                np.array([[sc, 0.0, (1.0 - sc) * W * 0.5 + px], [0.0, sc, (1.0 - sc) * H * 0.5 + py]], dtype=np.float32),
                (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0.0,
            )
            add_brook_shimmer(frame, w_mask, t)
            add_ghibli_sunbeams(frame, t, strength=0.11)

            # Organic eased hover-swoop path (enters left, swoops gently down toward tired daisies)
            wps = [
                (0.0, -140.0, 270.0),
                (T_CUT1 * 0.45, 420.0, 385.0),
                (T_CUT1 * 0.78, 690.0, 355.0),
                (T_CUT1, 790.0, 410.0),
            ]
            lx, ly, vx, vy = gh.eval_flight_spline(wps, t)
            ly += 14.0 * math.sin(t * 4.8)
            l_w = 345.0 + 135.0 * p6.smoothstep(0.02, 0.96, u)
            if f % 2 == 0 and lx > 0:
                trail.append((lx - 58.0, ly + 42.0, t))
            gh.draw_pollen_slipstream(frame, trail, t)
            gh.composite_animated_lili(
                frame, lili_rig, 0.0, t, t_cel, lx, ly, l_w,
                gh.bee_pitch_from_velocity(vx, vy, t), facing=1.0, wing_hz=14.0, blink_period=2.8,
            )

        elif t < T_CUT2:
            # --- SHOT 2: Expressive Macro Close-Up — Wing-Flapping Canonical Lili Speaking & Sprinkling Pollen ---
            lt = t - T_CUT1
            lu = lt / (T_CUT2 - T_CUT1)
            mouth = p6.get_speaker_envelope(segments, "lili", t)
            exp_mult = 0.89  # Slightly richer close-up bokeh exposure matching Ghibli depth!

            bg_sc = 1.02 + 0.058 * p6.smoothstep(0.0, 1.0, lu)
            bg_px = -16.0 * p6.smoothstep(0.0, 1.0, lu) + math.cos(lt * 1.9) * 3.5
            bg_py = math.sin(lt * 1.7) * 2.5
            frame = p6.camera_transform(shot2_bg, bg_sc, bg_px, bg_py)
            add_ghibli_sunbeams(frame, t, strength=0.10)

            cx = 845.0 + math.cos(lt * 2.3) * 12.0 + 22.0 * p6.smoothstep(0.0, 1.0, lu)
            cy = 552.0 + math.sin(lt * 3.8) * 14.0 - mouth * 7.0
            target_w = 775.0 + 42.0 * p6.smoothstep(0.0, 1.0, lu)
            tilt = math.sin(lt * 2.9) * 2.8 + (mouth * 2.2)
            gh.composite_animated_lili(
                frame, lili_rig, mouth, t, t_cel, cx, cy, target_w, tilt,
                facing=1.0, wing_hz=13.0, blink_period=2.1,
            )

            # Magic golden pollen burst streaming from Lili's paw & basket around t = 6.35s
            if t >= 6.35:
                pt = t - 6.35
                burst = []
                paw_x, paw_y = cx + target_w * 0.40, cy + target_w * 0.11
                for delay_r, spread, rad, phase in shot2_motes:
                    mt = pt - delay_r * 1.35
                    if mt <= 0.0:
                        continue
                    bx = paw_x + spread * 95.0 + mt * (260.0 + 90.0 * math.sin(phase))
                    by = paw_y + mt * (185.0 + 70.0 * math.cos(phase)) - 60.0 * math.sin(min(math.pi, mt * 2.2))
                    al = p6.smoothstep(0.0, 0.22, mt) * (1.0 - p6.smoothstep(1.6, 2.3, mt)) * (0.65 + 0.35 * math.sin(t * 10.0 + phase))
                    burst.append((bx, by, rad, al))
                p6.add_pollen_particles(frame, burst)

        elif t < T_CUT3:
            # --- SHOT 3: Progressive Daisy Perk-Up Under Golden Magic Pollen Shower ---
            lt = t - T_CUT2
            lu = lt / (T_CUT3 - T_CUT2)
            exp_mult = 0.91
            awake_w = p6.smoothstep(0.20, 0.74, lu)
            blended = shot3_tired * (1.0 - awake_w) + shot3_awake * awake_w

            # Elastic upward perk-up + slight blossoming push-in as daisies recover energy!
            perk_lift = -22.0 * math.sin(p6.smoothstep(0.22, 0.88, lu) * math.pi) * 0.72 - 10.0 * awake_w
            sc = 1.01 + 0.058 * p6.smoothstep(0.0, 1.0, lu)
            frame = p6.camera_transform(blended, sc, 0.0, perk_lift)
            add_ghibli_sunbeams(frame, t, strength=0.12)

            shower = []
            for x0, y0, vy, rad, phase in shot3_motes:
                px = x0 + 38.0 * math.sin(lt * 2.1 + phase)
                py = y0 + lt * vy
                al = p6.smoothstep(0.0, 0.32, lt) * (0.65 + 0.35 * math.sin(t * 9.0 + phase))
                shower.append((px, py, rad, al))
            p6.add_pollen_particles(frame, shower)

        else:
            # --- SHOT 4: Joyful Daisies Thank Flapping-Wing Canonical Lili + Subtle Warm Bridge to Ch07 ---
            lt = t - T_CUT3
            lu = lt / max(0.001, dur - T_CUT3)
            mouth = p6.get_speaker_envelope(segments, "fleurs", t)
            exp_mult = 0.92
            # Gentle warm golden-hour kiss in final 1.4s anticipating Chapter 7's sunset lake!
            sunset_kiss = p6.smoothstep(dur - 1.5, dur - 0.15, t)

            if mouth < 0.14:
                base = shot4_closed
            elif mouth < 0.34:
                base = shot4_closed * 0.48 + shot4_talk * 0.52
            else:
                base = shot4_talk

            sc = 1.052 - 0.042 * p6.smoothstep(0.0, 1.0, lu)
            sway_y = math.sin(lt * 4.8) * (2.8 + mouth * 4.0)
            sway_x = math.sin(lt * 2.4) * 3.2
            frame = p6.camera_transform(base, sc, sway_x, sway_y)
            w_mask = cv2.warpAffine(
                shot4_water,
                np.array([[sc, 0.0, (1.0 - sc) * W * 0.5 + sway_x], [0.0, sc, (1.0 - sc) * H * 0.5 + sway_y]], dtype=np.float32),
                (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0.0,
            )
            add_brook_shimmer(frame, w_mask, t)
            add_ghibli_sunbeams(frame, t, strength=0.11)

            # Canonical wing-flapping Lili hovering proudly upper-left facing RIGHT (+1.0) toward the daisies!
            lx = 415.0 + math.cos(lt * 2.2) * 12.0 + sway_x * 1.1
            ly = 400.0 + math.sin(lt * 3.8) * 15.0 + sway_y * 0.7
            lw = 500.0 * (1.03 - 0.03 * p6.smoothstep(0.0, 1.0, lu))
            ltilt = -2.5 + math.sin(lt * 2.8) * 3.0
            gh.composite_animated_lili(
                frame, lili_rig, 0.0, t, t_cel, lx, ly, lw, ltilt,
                facing=1.0, wing_hz=12.5, blink_period=2.2,
            )

            ambient = []
            for x0, y0, vy, rad, phase in shot4_motes:
                px = x0 + 28.0 * math.sin(lt * 1.8 + phase)
                py = y0 - lt * vy
                al = (0.55 + 0.45 * math.sin(t * 7.5 + phase)) * 0.85
                ambient.append((px, py, rad, al))
            p6.add_pollen_particles(frame, ambient)

        # Harmonized Studio Ghibli 35mm grade
        frame = apply_targeted_ghibli_harmony(frame, f, sunset_kiss=sunset_kiss, exposure_mult=exp_mult)

        # Clean cinema transitions matching all other chapters in the film (0.42s fade-in & fade-out)
        if t < 0.42:
            frame *= p6.smoothstep(0.0, 0.42, t)
        if t > dur - 0.42:
            frame *= (1.0 - p6.smoothstep(dur - 0.42, dur, t))

        u8 = np.clip(frame * 255.0 + 0.5, 0, 255).astype(np.uint8)
        proc.stdin.write(u8.tobytes())

    proc.stdin.close()
    rc = proc.wait()
    if rc != 0:
        raise RuntimeError(f"FFmpeg failed encoding enhanced Ch06 (rc={rc})")

    tmp_mp4.replace(OUT_MP4)
    print(f"[OK] Enhanced Ghibli-Harmonized Ch06 ready -> {OUT_MP4} ({OUT_MP4.stat().st_size/1e6:.2f} MB)", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
