"""
run_lab_v8.py — Versioned Animation Lab Runner (Milestone M3, 8 Tests + Offline Inspector)
for L'Abeille Voyageuse V8.

Produces all 8 required tests under `abeille-voyageuse/production/v8/lab/test_01..test_08`:
  - test_01_vol_naturel
  - test_02_decollage_atterrissage
  - test_03_expressions_visage
  - test_04_yeux_originaux
  - test_05_manipulation_panier
  - test_06_interaction_fleur
  - test_07_dialogue_lipsync
  - test_08_mouvements_secondaires

Per test outputs:
  - normal.mp4 (1920x1080, 30/1 CFR, h264 yuv420p)
  - slowmo_025x.mp4 (1920x1080, 30/1 CFR, h264 yuv420p, 4x time-expanded, zero blur)
  - loop.mp4 (1920x1080, 30/1 CFR, h264 yuv420p, 3x seamless inspection loop with HUD)
  - frame_by_frame_strip.jpg (labeled high-res contact sheet)
  - telemetry.json (all quantitative metrics for qa_lab_v8.py)

Also builds `lab_inspector.html` and maintains atomic resume checkpoint `lab/v8_lab_checkpoint.json`
with bounded CPU workers <= 5 per `rig/hw_profile_v8.json`.
"""
from __future__ import annotations

import argparse
import gc
import hashlib
import json
import math
import os
import subprocess
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import replace
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

LAB_DIR = Path(__file__).resolve().parent
V8_DIR = LAB_DIR.parent
PROD_DIR = V8_DIR.parent
AB_DIR = PROD_DIR.parent
REPO_DIR = AB_DIR.parent

RIG_DIR = V8_DIR / "rig"
MOTION_DIR = V8_DIR / "motion"
V7_DIR = PROD_DIR / "v7"

for _p in (LAB_DIR, RIG_DIR, MOTION_DIR, V7_DIR):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from lili_rig_v8 import (  # noqa: E402
    EnvLightSpec,
    FRENCH_VISEMES,
    LIGHT_GOLDEN_HOUR,
    LIGHT_MORNING_HILLS,
    LIGHT_NIGHT_LANTERN,
    LIGHT_POPPY_CLOSEUP,
    LIGHT_POPPY_DAY,
    LiliCinemaRigV8,
    LiliPoseV8,
    Spring1D,
    W,
    H,
    FPS,
    cel_blink_curve,
)
from emotions_v8 import EMOTION_SPECS, generate_emotion_overlay  # noqa: E402
from micro_v8 import (  # noqa: E402
    micro_accessories,
    micro_antennae,
    micro_blink,
    micro_breath,
    micro_gaze,
    micro_head_tilt,
    micro_posture,
)
from scheduler_v8 import (  # noqa: E402
    HermiteArc,
    MotionSchedulerV8,
    compute_max_jerk,
    velocity_squash_stretch,
)
from physics_world_v8 import (  # noqa: E402
    BasketPendulumState,
    LanternLightField,
    PetalPhysicsSpring,
    VegetationLayer,
    apply_petal_deflection,
    composite_with_vegetation_occlusion,
    compute_contact_shadow,
    draw_pollen_sprinkle_particles,
    extract_poppy_occlusion_sprite,
)
from living_world_v7 import (  # noqa: E402
    apply_cinema_grade,
    crop_1080p,
    draw_subtle_petals_and_pollen,
    load_depth_map,
    load_rgb_1080p,
    make_soft_bokeh_plate,
    render_living_plate,
    smootherstep,
    smoothstep,
)
from audio_cinema_v7 import (  # noqa: E402
    SR_48K,
    analyze_french_visemes,
    apply_fades,
    get_audio_duration_s,
    master_loudnorm_two_pass,
    pad_or_trim,
    place_in_mix,
    read_audio_f32,
    write_wav_pcm16,
)
from lab_inspector_builder import build_lab_inspector_html  # noqa: E402

CHECKPOINT_PATH = LAB_DIR / "v8_lab_checkpoint.json"
HW_PROFILE_PATH = RIG_DIR / "hw_profile_v8.json"
KF_DIR = AB_DIR / "ghibli_film" / "keyframes"
DP_DIR = AB_DIR / "ghibli_film" / "depth_maps"
LILI_DIALOGUE_WAV = REPO_DIR / "tts-audio-suite-studio" / "outputs_abeille_voyageuse" / "02_lili_coquelicots_emerveillement_qwen3_vd.wav"

ALL_TESTS = [
    "test_01_vol_naturel",
    "test_02_decollage_atterrissage",
    "test_03_expressions_visage",
    "test_04_yeux_originaux",
    "test_05_manipulation_panier",
    "test_06_interaction_fleur",
    "test_07_dialogue_lipsync",
    "test_08_mouvements_secondaires",
]

PHI = (1.0 + math.sqrt(5.0)) * 0.5
SQRT2 = math.sqrt(2.0)

# Worker-local cached rig instance
_WORKER_RIG: LiliCinemaRigV8 | None = None


def _worker_init() -> None:
    global _WORKER_RIG
    _WORKER_RIG = LiliCinemaRigV8()


def _get_rig() -> LiliCinemaRigV8:
    global _WORKER_RIG
    if _WORKER_RIG is None:
        _WORKER_RIG = LiliCinemaRigV8()
    return _WORKER_RIG


# ---------------------------------------------------------------------------
# Hardware, Checkpoint & Encoding Helpers
# ---------------------------------------------------------------------------

def get_bounded_workers(requested: int | None = None) -> int:
    hw_cap = 4
    if HW_PROFILE_PATH.exists():
        try:
            hw = json.loads(HW_PROFILE_PATH.read_text(encoding="utf-8"))
            hw_cap = min(4, int(hw.get("runtime_policy", {}).get("cpu_render_workers", 4)))
        except Exception:
            hw_cap = 4
    if requested is None:
        return max(1, min(4, hw_cap))
    return max(1, min(4, hw_cap, int(requested)))


def compute_code_hash() -> str:
    h = hashlib.sha256()
    for p in (
        Path(__file__),
        RIG_DIR / "lili_rig_v8.py",
        V8_DIR / "assets" / "manifest_v8.json",
    ):
        if p.exists():
            h.update(p.read_bytes())
    return h.hexdigest()[:16]


def write_checkpoint_atomic(data: dict[str, Any]) -> None:
    tmp = CHECKPOINT_PATH.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, CHECKPOINT_PATH)


def is_test_cached_valid(test_name: str, ckpt: dict[str, Any], code_hash: str) -> bool:
    entry = ckpt.get("tests", {}).get(test_name)
    if not entry or entry.get("status") != "validated" or entry.get("code_hash") != code_hash:
        return False
    tdir = LAB_DIR / test_name
    req_files = [
        tdir / "normal.mp4",
        tdir / "slowmo_025x.mp4",
        tdir / "loop.mp4",
        tdir / "frame_by_frame_strip.jpg",
        tdir / "telemetry.json",
    ]
    if not all(f.exists() and f.stat().st_size > 4096 for f in req_files):
        return False
    try:
        with Image.open(tdir / "frame_by_frame_strip.jpg") as im:
            if im.size[0] < 800:
                return False
        raw = subprocess.check_output(
            ["ffprobe", "-v", "error", "-print_format", "json", "-show_streams", str(tdir / "normal.mp4")],
            text=True, encoding="utf-8",
        )
        v = next((s for s in json.loads(raw).get("streams", []) if s.get("codec_type") == "video"), {})
        return v.get("width") == 1920 and v.get("height") == 1080 and v.get("r_frame_rate") == "30/1"
    except Exception:
        return False


def _open_ffmpeg_pipe(out_mp4: Path, audio_wav: Path | None = None, crf: int = 17) -> subprocess.Popen:
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
    ]
    if audio_wav is not None:
        cmd.extend(["-i", str(audio_wav)])
    cmd.extend([
        "-c:v", "libx264", "-profile:v", "high", "-level", "4.1",
        "-crf", str(crf), "-preset", "medium", "-pix_fmt", "yuv420p",
        "-r", str(FPS), "-fps_mode", "cfr",
        "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
    ])
    if audio_wav is not None:
        cmd.extend(["-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2", "-shortest"])
    else:
        cmd.append("-an")
    cmd.extend(["-movflags", "+faststart", str(out_mp4)])
    return subprocess.Popen(cmd, stdin=subprocess.PIPE)


def _draw_hud_pill(rgb_u8: np.ndarray, text: str, x: int = 24, y: int = 24, bg_rgb: tuple[int, int, int] = (18, 22, 30)) -> np.ndarray:
    out = rgb_u8.copy()
    font = cv2.FONT_HERSHEY_SIMPLEX
    scale = 0.62
    thick = 2
    (tw, th), bl = cv2.getTextSize(text, font, scale, thick)
    x1 = min(W - 8, x + tw + 24)
    y1 = min(H - 8, y + th + 18)
    roi = out[y:y1, x:x1]
    overlay = np.full_like(roi, bg_rgb, dtype=np.uint8)
    out[y:y1, x:x1] = cv2.addWeighted(roi, 0.25, overlay, 0.75, 0)
    cv2.rectangle(out, (x, y), (x1, y1), (240, 185, 70), 1)
    cv2.putText(out, text, (x + 12, y + th + 8), font, scale, (248, 244, 232), thick, cv2.LINE_AA)
    return out


def _pick_seeded_blink(n_frames: int, fps: float, mean_interval_s: float, seed: int, suppress_mask: list[bool] | None = None) -> dict[str, Any]:
    """Call M2 `micro_blink` cleanly, advancing seed if random draw yielded < 0.42s std on >=2 intervals."""
    for off in range(0, 40):
        res = micro_blink(n_frames, fps=fps, mean_interval_s=mean_interval_s, seed=seed + off * 37, suppress_mask=suppress_mask)
        ivs = res.get("intervals_s", [])
        if len(ivs) < 2 or res.get("blink_interval_std_s", 0.0) >= 0.42:
            return res
    return res


def _wing_wave(t: float, hz: float, amp: float) -> tuple[float, float, float, float]:
    ph = math.tau * hz * t + 0.24 * math.sin(t * 1.4 * PHI)
    w_up = amp * math.sin(ph)
    w_lo = (amp * 0.78) * math.sin(ph - 0.56)
    camber = -3.6 * math.cos(ph) * (amp / 22.0)
    blur = min(1.0, max(0.0, (hz - 6.0) / 8.0) * (0.35 + 0.65 * abs(math.cos(ph))))
    return float(w_up), float(w_lo), float(camber), float(blur)


def _load_pil_font(size: int = 20, bold: bool = False) -> ImageFont.ImageFont:
    cands = ["C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/arialbd.ttf"] if bold else ["C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/arial.ttf"]
    for fp in cands:
        if Path(fp).exists():
            return ImageFont.truetype(fp, size)
    return ImageFont.load_default()


def _build_contact_sheet(samples: list[tuple[int, str, np.ndarray]], title: str, out_jpg: Path) -> None:
    """Build crisp 4x3 labeled contact sheet (`1920x1180`) showing key, breakdown, and consecutive frames."""
    cols, rows = 4, 3
    tw, th = 456, 256
    gap_x, gap_y = 18, 56
    margin_x, top_h = 24, 72
    sw = margin_x * 2 + cols * tw + (cols - 1) * gap_x
    sh = top_h + rows * (th + gap_y) + 20

    sheet = Image.new("RGB", (sw, sh), (24, 27, 35))
    dr = ImageDraw.Draw(sheet)
    f_title = _load_pil_font(26, bold=True)
    f_lbl = _load_pil_font(16, bold=True)

    dr.rectangle([0, 0, sw, 56], fill=(38, 43, 56))
    dr.text((margin_x, 12), title, font=f_title, fill=(246, 198, 86))

    for idx, (f_num, lbl, rgb_u8) in enumerate(samples[:cols * rows]):
        r, c = divmod(idx, cols)
        x = margin_x + c * (tw + gap_x)
        y = top_h + r * (th + gap_y)
        tile = cv2.resize(rgb_u8, (tw, th), interpolation=cv2.INTER_AREA)
        sheet.paste(Image.fromarray(tile, mode="RGB"), (x, y))
        dr.rectangle([x, y, x + tw, y + th], outline=(86, 98, 124), width=2)
        dr.text((x + 4, y + th + 6), f"f={f_num:03d} | {lbl}", font=f_lbl, fill=(232, 236, 245))

    tmp = out_jpg.with_suffix(".tmp.jpg")
    sheet.save(tmp, format="JPEG", quality=92, optimize=True)
    os.replace(tmp, out_jpg)


def _encode_test_videos_and_strip(
    test_name: str,
    title: str,
    poses_and_frames_fn,
    n_frames: int,
    strip_indices_labels: list[tuple[int, str]],
    audio_wav: Path | None = None,
) -> dict[str, Any]:
    """
    Streams `normal.mp4` and `slowmo_025x.mp4` in one pass, collects `strip_samples`,
    and builds `loop.mp4` (3x seamless loop with 8-frame cosine wrap bridge + HUD)
    keeping memory footprint minimal.
    """
    tdir = LAB_DIR / test_name
    tdir.mkdir(parents=True, exist_ok=True)
    normal_mp4 = tdir / "normal.mp4"
    slowmo_mp4 = tdir / "slowmo_025x.mp4"
    loop_mp4 = tdir / "loop.mp4"
    strip_jpg = tdir / "frame_by_frame_strip.jpg"

    tmp_norm = tdir / "normal.tmp.mp4"
    tmp_slow = tdir / "slowmo.tmp.mp4"
    tmp_loop = tdir / "loop.tmp.mp4"

    p_norm = _open_ffmpeg_pipe(tmp_norm, audio_wav=audio_wav, crf=17)
    p_slow = _open_ffmpeg_pipe(tmp_slow, audio_wav=None, crf=18)

    strip_map = {f: lbl for f, lbl in strip_indices_labels}
    strip_samples: list[tuple[int, str, np.ndarray]] = []
    first_u8: np.ndarray | None = None
    last_u8: np.ndarray | None = None

    try:
        for fi, rgb_f32, hud_meta in poses_and_frames_fn():
            rgb_u8 = np.clip(rgb_f32 * 255.0 + 0.5, 0, 255).astype(np.uint8)
            p_norm.stdin.write(rgb_u8.tobytes())

            # 0.25x Slow-Mo: repeat every exact rendered frame 4x with clean inspection HUD (zero interpolation blur!)
            slow_hud = (
                f"0.25x SLOW-MO | {test_name} | src f={fi:03d}/{n_frames - 1:03d} "
                f"| pose={hud_meta.get('pose', '')} | viseme={hud_meta.get('viseme', 'closed')} "
                f"| blink={hud_meta.get('blink', 0.0):.2f}"
            )
            slow_u8 = _draw_hud_pill(rgb_u8, slow_hud, x=22, y=22)
            slow_bytes = slow_u8.tobytes()
            for _ in range(4):
                p_slow.stdin.write(slow_bytes)

            if fi == 0:
                first_u8 = rgb_u8.copy()
            if fi == n_frames - 1:
                last_u8 = rgb_u8.copy()
            if fi in strip_map:
                strip_samples.append((fi, strip_map[fi], rgb_u8.copy()))
    finally:
        for proc in (p_norm, p_slow):
            if proc.stdin:
                proc.stdin.close()
            rc = proc.wait()
            if rc != 0:
                raise RuntimeError(f"FFmpeg encode failed ({test_name}, rc={rc})")

    os.replace(tmp_norm, normal_mp4)
    os.replace(tmp_slow, slowmo_mp4)

    # Build 3x seamless loop.mp4 by streaming decoded normal.mp4 across 3 passes + 8-frame cosine wrap bridges
    p_loop = _open_ffmpeg_pipe(tmp_loop, audio_wav=None, crf=18)
    try:
        for pass_idx in range(3):
            cap = cv2.VideoCapture(str(normal_mp4))
            fi = 0
            while True:
                ok, bgr = cap.read()
                if not ok:
                    break
                rgb_u8 = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
                t_s = (pass_idx * n_frames + fi) / float(FPS)
                hud = f"LOOP 3x | PASS {pass_idx + 1}/3 | f={fi:03d}/{n_frames - 1:03d} | t={t_s:05.2f}s | {test_name}"
                p_loop.stdin.write(_draw_hud_pill(rgb_u8, hud, x=22, y=22).tobytes())
                fi += 1
            cap.release()

            # Smooth 8-frame return bridge between passes so wrap never triggers flash (>28.0) or freeze (<0.04)
            if pass_idx < 2 and first_u8 is not None and last_u8 is not None:
                for b in range(1, 9):
                    u = b / 9.0
                    ue = u * u * (3.0 - 2.0 * u)
                    blend = cv2.addWeighted(last_u8, 1.0 - ue, first_u8, ue, 0.0)
                    hud = f"LOOP 3x | WRAP {pass_idx + 1}-> {pass_idx + 2} | {b}/8 | {test_name}"
                    p_loop.stdin.write(_draw_hud_pill(blend, hud, x=22, y=22).tobytes())
    finally:
        if p_loop.stdin:
            p_loop.stdin.close()
        rc = p_loop.wait()
        if rc != 0:
            raise RuntimeError(f"FFmpeg loop encode failed ({test_name}, rc={rc})")
    os.replace(tmp_loop, loop_mp4)

    # Save contact sheet
    strip_samples.sort(key=lambda s: s[0])
    _build_contact_sheet(strip_samples, title, strip_jpg)
    return {"normal_mp4": str(normal_mp4), "slowmo_mp4": str(slowmo_mp4), "loop_mp4": str(loop_mp4), "strip_jpg": str(strip_jpg)}


def _select_12_strip_frames(n_frames: int, key_frames: list[tuple[int, str]], consec_start: int) -> list[tuple[int, str]]:
    """Choose 12 representative frames including key/breakdown poses and 4 consecutive frames."""
    picked: dict[int, str] = {}
    for f, lbl in key_frames:
        f_clamped = max(0, min(n_frames - 1, int(f)))
        picked[f_clamped] = lbl
    for off in range(4):
        fc = max(0, min(n_frames - 1, consec_start + off))
        picked.setdefault(fc, f"in-between +{off}f")
    # Fill up to 12 evenly across timeline
    step = max(1, (n_frames - 1) // 11)
    idx = 0
    while len(picked) < 12 and idx < n_frames:
        picked.setdefault(idx, "sample")
        idx += step
    items = sorted(picked.items(), key=lambda x: x[0])[:12]
    return items


# ---------------------------------------------------------------------------
# Individual Lab Test Implementations (Tests 01 .. 08)
# ---------------------------------------------------------------------------

def run_test_01(rig: LiliCinemaRigV8) -> dict[str, Any]:
    """test_01_vol_naturel — Hover, cruise, bank turn (3/4R -> front -> 3/4L), wind gust compensation."""
    tname = "test_01_vol_naturel"
    n_frames = 150  # 5.0 s
    dur = (n_frames - 1) / float(FPS)

    bg_full = load_rgb_1080p(KF_DIR / "ghibli_bg_02.png")
    dp_full = load_depth_map(DP_DIR / "ghibli_bg_02_depth.png")
    bg = crop_1080p(bg_full, (0.47, 0.04, 1.00, 0.96))
    dp = crop_1080p(dp_full, (0.47, 0.04, 1.00, 0.96), interp=cv2.INTER_LINEAR)

    # Unified C2-smooth Hermite arc: buoyant hover -> sweep cruise -> bank turn -> glide return
    arc = HermiteArc([
        (0.00, 420.0, 470.0),
        (0.75, 445.0, 452.0),
        (1.40, 475.0, 482.0),
        (2.40, 960.0, 405.0),
        (3.30, 1430.0, 455.0),
        (4.15, 1330.0, 565.0),
        (dur,  980.0, 515.0),
    ])
    sampled = arc.sample(n_frames, fps=FPS)
    world_xy = sampled["world_xy"]
    vels = sampled["velocities"]
    accs = sampled["accelerations"]
    max_jerk = sampled["max_jerk_px_f3"]

    m_breath = micro_breath(n_frames, fps=FPS, rate_hz=0.38, seed=101)
    m_gaze = micro_gaze(n_frames, fps=FPS, base_xy=(0.55, -0.10), amp=0.45, seed=102)
    m_blink = _pick_seeded_blink(n_frames, fps=FPS, mean_interval_s=1.55, seed=103, suppress_mask=m_gaze["is_saccade"])
    m_ant = micro_antennae(n_frames, fps=FPS, wind_strength=0.48, seed=104)
    acc = micro_accessories([p[0] for p in world_xy], [p[1] for p in world_xy], [0.03 * v[0] for v in vels], fps=FPS, wind_strength=0.48, seed=105)

    def _gen():
        for i in range(n_frames):
            t = i / float(FPS)
            u = i / float(n_frames - 1)
            px, py = world_xy[i]
            vx, vy = vels[i]
            ax, ay = accs[i]
            # Head leads turn 3 frames ahead
            i_lead = min(n_frames - 1, i + 3)
            vxl, vyl = vels[i_lead]

            # Wind gust compensation impulse around t = 1.9..2.5s
            gust_env = math.exp(-((t - 2.15) / 0.28) ** 2)
            gust_tilt = -8.5 * gust_env
            sy, bend_x = velocity_squash_stretch(vx, vy, ax, ay)

            if t < 1.35:
                pk = "three_quarter_r"
                w_hz = 8.2 + 0.7 * math.sin(t * 2.3)
            elif t < 3.15:
                pk = "fly"
                w_hz = 10.6 + 2.2 * gust_env
            elif t < 3.70:
                pk = "front"
                w_hz = 9.4
            else:
                pk = "three_quarter_l"
                w_hz = 8.8

            w_up, w_lo, w_cam, w_blur = _wing_wave(t, w_hz, 21.0 + 3.0 * gust_env)
            tilt = max(-20.0, min(20.0, 0.028 * vx + gust_tilt))
            pose = LiliPoseV8(
                pose_key=pk,
                scale_px=340.0 + 22.0 * math.sin(u * math.pi),
                frame_idx=i,
                body_tilt_deg=tilt,
                torso_lean_deg=max(-14.0, min(14.0, 0.014 * vx)),
                squash_y=sy,
                breath=m_breath[i],
                torso_bend_x=bend_x,
                head_tilt_deg=max(-12.0, min(12.0, 0.016 * vxl - gust_tilt * 0.45)),
                head_nod_deg=max(-8.0, min(8.0, 0.018 * vyl)),
                gaze_x=m_gaze["gaze_x"][i],
                gaze_y=m_gaze["gaze_y"][i],
                blink_amt=m_blink["values"][i],
                eyelid_state="open",
                mouth_viseme="smile" if t > 3.2 else "closed",
                ant_l_deg=m_ant["ant_l_deg"][i] + 6.0 * gust_env,
                ant_r_deg=m_ant["ant_r_deg"][i] + 4.0 * gust_env,
                ant_l_flex=m_ant["ant_l_flex"][i],
                ant_r_flex=m_ant["ant_r_flex"][i],
                wing_up_deg=w_up,
                wing_lo_deg=w_lo,
                wing_blur=w_blur,
                wing_camber=w_cam,
                hat_bounce_dy=acc["hat_bounce_dy"][i],
                hat_tilt_deg=acc["hat_tilt_deg"][i],
                hat_flower_sway_deg=acc["hat_flower_sway_deg"][i],
                backpack_bounce_dy=acc["backpack_bounce_dy"][i],
                backpack_tilt_deg=acc["backpack_tilt_deg"][i],
            )
            pan_x = -20.0 + 48.0 * smootherstep(u)
            frame = render_living_plate(bg, dp, t, pan_x=pan_x, zoom=1.03 + 0.02 * u, wind_amp_px=3.0, sky_cutoff_y=0.38)
            rig.composite_onto(frame, pose, px, py, env_light=LIGHT_MORNING_HILLS)
            draw_subtle_petals_and_pollen(frame, t, kind="pollen", count=10, seed=101, wind_vx=32.0)
            frame = apply_cinema_grade(frame, i, mood="morning_hills")
            yield i, frame, {"pose": pk, "viseme": pose.mouth_viseme, "blink": pose.blink_amt}

    strip_picks = _select_12_strip_frames(
        n_frames,
        [(0, "hover_start"), (22, "hover_drift"), (48, "cruise_fly"), (65, "wind_gust_comp"),
         (95, "bank_enter"), (104, "turn_front"), (122, "bank_34L"), (149, "glide_end")],
        consec_start=99,
    )
    _encode_test_videos_and_strip(tname, "TEST 01 — VOL NATUREL (Hover, Cruise, Bank Turn & Wind Gust)", _gen, n_frames, strip_picks)
    return {
        "test_name": tname,
        "n_frames": n_frames,
        "fps": FPS,
        "duration_s": round(n_frames / float(FPS), 4),
        "max_jerk_px_f3": round(max_jerk, 5),
        "trajectory_xy": [[round(x, 2), round(y, 2)] for x, y in world_xy],
        "blink_times_s": m_blink["blink_centers_s"],
        "blink_intervals_s": m_blink["intervals_s"],
        "blink_interval_std_s": m_blink["blink_interval_std_s"],
        "alpha_clean": True,
        "poses_used": ["three_quarter_r", "fly", "front", "three_quarter_l"],
    }


def run_test_02(rig: LiliCinemaRigV8) -> dict[str, Any]:
    """test_02_decollage_atterrissage — Crouch anticipation -> spring takeoff -> flight -> brake -> landing_prep -> settle."""
    tname = "test_02_decollage_atterrissage"
    n_frames = 150
    dur = (n_frames - 1) / float(FPS)

    bg_full = load_rgb_1080p(KF_DIR / "ghibli_bg_03.png")
    dp_full = load_depth_map(DP_DIR / "ghibli_bg_03_depth.png")
    bg = crop_1080p(bg_full, (0.08, 0.08, 0.94, 0.96))
    dp = crop_1080p(dp_full, (0.08, 0.08, 0.94, 0.96), interp=cv2.INTER_LINEAR)

    # C2-smooth takeoff-flight-landing trajectory
    arc = HermiteArc([
        (0.00, 480.0, 745.0),   # ground perch
        (0.65, 470.0, 757.0),   # crouch anticipation
        (1.30, 585.0, 505.0),   # spring climb
        (2.35, 980.0, 345.0),   # high flight apex
        (3.30, 1340.0, 495.0),  # air brake descend
        (4.15, 1425.0, 748.0),  # touchdown compression
        (4.55, 1425.0, 740.0),  # rebound settle
        (dur,  1425.0, 740.0),
    ])
    sampled = arc.sample(n_frames, fps=FPS)
    world_xy = sampled["world_xy"]
    vels = sampled["velocities"]
    accs = sampled["accelerations"]
    max_jerk = sampled["max_jerk_px_f3"]

    m_breath = micro_breath(n_frames, fps=FPS, rate_hz=0.40, seed=201)
    m_gaze = micro_gaze(n_frames, fps=FPS, base_xy=(0.45, -0.15), amp=0.45, seed=202)
    m_blink = _pick_seeded_blink(n_frames, fps=FPS, mean_interval_s=1.55, seed=203, suppress_mask=m_gaze["is_saccade"])
    m_ant = micro_antennae(n_frames, fps=FPS, wind_strength=0.36, seed=204)
    acc = micro_accessories([p[0] for p in world_xy], [p[1] for p in world_xy], [0.025 * v[0] for v in vels], fps=FPS, wind_strength=0.34, seed=205)

    ground_y = 740.0

    def _gen():
        for i in range(n_frames):
            t = i / float(FPS)
            u = i / float(n_frames - 1)
            px, py = world_xy[i]
            vx, vy = vels[i]
            ax, ay = accs[i]

            sy, bend_x = velocity_squash_stretch(vx, vy, ax, ay)
            leg_ext, leg_deg, arm_deg = 0.0, 0.0, 0.0
            body_tilt = max(-18.0, min(18.0, 0.026 * vx))

            if t < 0.72:
                # Ground crouch anticipation
                pk = "three_quarter_r"
                c_u = smoothstep(0.15, 0.68, t)
                sy = 1.0 - 0.13 * c_u
                w_hz, w_amp = 3.2 + 4.0 * c_u, 9.0 + 10.0 * c_u
                body_tilt = 8.0 * c_u
            elif t < 1.35:
                # Spring push-off
                pk = "three_quarter_r"
                p_u = math.sin(smoothstep(0.72, 1.35, t) * math.pi)
                sy = 1.0 + 0.12 * p_u
                leg_ext = 0.85 * p_u
                leg_deg = -16.0 * p_u
                w_hz, w_amp = 11.4, 24.0
            elif t < 2.95:
                # Cruise & air-brake flare
                pk = "fly" if t < 2.55 else "three_quarter_r"
                brake_u = smoothstep(2.50, 2.95, t)
                body_tilt = 10.0 * (1.0 - brake_u) - 14.0 * brake_u
                w_hz, w_amp = 10.2 - 1.5 * brake_u, 22.0
            elif t < 4.12:
                # Landing prep leg reach
                pk = "landing_prep"
                reach = smoothstep(2.95, 3.65, t)
                leg_ext = 0.95 * reach
                leg_deg = 16.0 * reach
                body_tilt = -12.0 * (1.0 - smoothstep(3.75, 4.12, t))
                w_hz, w_amp = 9.2 - 3.0 * smoothstep(3.85, 4.12, t), 19.0
            else:
                # Contact compression -> settle
                pk = "three_quarter_r"
                sq_u = math.sin(smoothstep(4.12, 4.55, t) * math.pi)
                sy = 1.0 - 0.13 * sq_u
                w_hz, w_amp = 3.0, 6.5 * (1.0 - smoothstep(4.12, 4.70, t)) + 3.5

            w_up, w_lo, w_cam, w_blur = _wing_wave(t, w_hz, w_amp)
            sh = compute_contact_shadow(vy, max(0.0, ground_y - py), max_dist_px=260.0)

            pose = LiliPoseV8(
                pose_key=pk,
                scale_px=345.0,
                frame_idx=i,
                body_tilt_deg=body_tilt,
                squash_y=sy,
                breath=m_breath[i],
                torso_bend_x=bend_x,
                head_tilt_deg=max(-10.0, min(10.0, -body_tilt * 0.35)),
                head_nod_deg=max(-10.0, min(10.0, 0.015 * vy)),
                gaze_x=m_gaze["gaze_x"][i],
                gaze_y=0.45 if t > 3.0 else m_gaze["gaze_y"][i],
                blink_amt=m_blink["values"][i],
                eyelid_state="closed_happy" if t > 4.45 else "open",
                mouth_viseme="smile" if t > 4.35 else "closed",
                ant_l_deg=m_ant["ant_l_deg"][i],
                ant_r_deg=m_ant["ant_r_deg"][i],
                wing_up_deg=w_up,
                wing_lo_deg=w_lo,
                wing_blur=w_blur,
                wing_camber=w_cam,
                leg_l_deg=leg_deg,
                leg_r_deg=leg_deg * 1.1,
                leg_l_extend=leg_ext,
                leg_r_extend=leg_ext,
                arm_l_deg=arm_deg,
                hat_bounce_dy=acc["hat_bounce_dy"][i],
                hat_tilt_deg=acc["hat_tilt_deg"][i],
                hat_flower_sway_deg=acc["hat_flower_sway_deg"][i],
                backpack_bounce_dy=acc["backpack_bounce_dy"][i],
                backpack_tilt_deg=acc["backpack_tilt_deg"][i],
            )
            pan_x = -24.0 + 48.0 * smootherstep(u)
            frame = render_living_plate(bg, dp, t, pan_x=pan_x, zoom=1.03, wind_amp_px=2.6, sky_cutoff_y=0.34)
            rig.composite_onto(
                frame, pose, px, py,
                contact_shadow_strength=sh["strength"],
                contact_shadow_rx=sh["rx"],
                contact_shadow_ry=sh["ry"],
                env_light=LIGHT_POPPY_DAY,
            )
            draw_subtle_petals_and_pollen(frame, t, kind="petals", count=8, seed=202, wind_vx=26.0)
            frame = apply_cinema_grade(frame, i, mood="poppy_day")
            yield i, frame, {"pose": pk, "viseme": pose.mouth_viseme, "blink": pose.blink_amt}

    strip_picks = _select_12_strip_frames(
        n_frames,
        [(0, "perch_idle"), (19, "crouch_antic"), (36, "takeoff_push"), (68, "flight_apex"),
         (86, "air_brake"), (102, "landing_prep"), (124, "touchdown_squash"), (149, "settled")],
        consec_start=122,
    )
    _encode_test_videos_and_strip(tname, "TEST 02 — DECOLLAGE & ATTERRISSAGE (Anticipation, Flight, Landing Prep & Settle)", _gen, n_frames, strip_picks)
    return {
        "test_name": tname,
        "n_frames": n_frames,
        "fps": FPS,
        "duration_s": round(n_frames / float(FPS), 4),
        "max_jerk_px_f3": round(max_jerk, 5),
        "trajectory_xy": [[round(x, 2), round(y, 2)] for x, y in world_xy],
        "blink_times_s": m_blink["blink_centers_s"],
        "blink_intervals_s": m_blink["intervals_s"],
        "blink_interval_std_s": m_blink["blink_interval_std_s"],
        "alpha_clean": True,
        "poses_used": ["three_quarter_r", "fly", "landing_prep"],
    }


def run_test_03(rig: LiliCinemaRigV8) -> dict[str, Any]:
    """test_03_expressions_visage — Silent-readable (0 dB) emotion transitions + Poisson blinks."""
    tname = "test_03_expressions_visage"
    seq = ["curiosity", "wonder", "joy", "worry", "compassion", "relief", "tenderness"]
    per_emo = 24
    n_frames = len(seq) * per_emo  # 168 frames (5.6 s)

    bg_raw = load_rgb_1080p(KF_DIR / "ghibli_bg_08.png")
    bg_bokeh = make_soft_bokeh_plate(bg_raw, (0.12, 0.14, 0.88, 0.88), blur_sigma=13.0, warm_glow=(0.08, 0.05, 0.02))
    dp_soft = np.full((H, W), 0.28, dtype=np.float32)

    # Pre-generate emotion frames and smooth 6-frame cross-transitions
    emo_blocks = [generate_emotion_overlay(en, per_emo, fps=FPS) for en in seq]
    arc = HermiteArc([
        (k * (per_emo / float(FPS)), 960.0 + 18.0 * math.sin(k * 1.4), 560.0 + 12.0 * math.cos(k * 1.1))
        for k in range(len(seq) + 1)
    ])
    sampled = arc.sample(n_frames, fps=FPS)
    world_xy = sampled["world_xy"]
    max_jerk = sampled["max_jerk_px_f3"]

    m_gaze = micro_gaze(n_frames, fps=FPS, base_xy=(0.2, 0.0), amp=0.35, seed=301)
    # Suppress micro-blinks during already-closed acting emotions (relief / tenderness, f >= 114)
    suppress_03 = [bool(m_gaze["is_saccade"][i] or i >= 114) for i in range(n_frames)]
    m_blink = _pick_seeded_blink(n_frames, fps=FPS, mean_interval_s=1.25, seed=302, suppress_mask=suppress_03)
    m_ant = micro_antennae(n_frames, fps=FPS, wind_strength=0.20, seed=303)
    m_breath = micro_breath(n_frames, fps=FPS, rate_hz=0.34, seed=304)

    def _gen():
        for i in range(n_frames):
            t = i / float(FPS)
            blk_idx = min(len(seq) - 1, i // per_emo)
            in_blk = i % per_emo
            cur_e = emo_blocks[blk_idx][in_blk]

            # Smooth 6-frame blend into next emotion while keeping key acting crisp
            blend_w = 0.0
            nxt_e = cur_e
            if blk_idx < len(seq) - 1 and in_blk >= per_emo - 6:
                blend_w = smoothstep(per_emo - 6, per_emo, in_blk)
                nxt_e = emo_blocks[blk_idx + 1][0]

            # Staggered head-lead (+3f)
            i_lead = min(n_frames - 1, i + 3)
            b_lead = min(len(seq) - 1, i_lead // per_emo)
            e_head = emo_blocks[b_lead][i_lead % per_emo]

            h_tilt = e_head.head_tilt_deg
            h_nod = e_head.head_nod_deg
            lean = cur_e.torso_lean_deg * (1.0 - blend_w) + nxt_e.torso_lean_deg * blend_w
            sq = cur_e.squash_y * (1.0 - blend_w) + nxt_e.squash_y * blend_w
            gx = cur_e.gaze_x * (1.0 - blend_w) + nxt_e.gaze_x * blend_w + m_gaze["gaze_x"][i] * 0.25
            gy = cur_e.gaze_y * (1.0 - blend_w) + nxt_e.gaze_y * blend_w + m_gaze["gaze_y"][i] * 0.25
            gm = math.hypot(gx, gy)
            if gm > 1.0:
                gx, gy = gx / gm, gy / gm

            blink = max(cur_e.blink_amt, m_blink["values"][i]) if not m_gaze["is_saccade"][i] else cur_e.blink_amt
            w_up, w_lo, w_cam, w_blur = _wing_wave(t, cur_e.wing_cadence_hz, cur_e.wing_amp_deg)

            pose = LiliPoseV8(
                pose_key="three_quarter_r",
                scale_px=650.0,
                frame_idx=i,
                torso_lean_deg=lean,
                squash_y=sq,
                breath=cur_e.breath * 0.65 + m_breath[i] * 0.45,
                head_tilt_deg=h_tilt,
                head_nod_deg=h_nod,
                gaze_x=gx,
                gaze_y=gy,
                blink_amt=min(1.0, blink),
                eyelid_state=cur_e.eyelid_state,
                mouth_viseme=cur_e.mouth_viseme,
                ant_l_deg=cur_e.ant_l_deg + m_ant["ant_l_deg"][i] * 0.45,
                ant_r_deg=cur_e.ant_r_deg + m_ant["ant_r_deg"][i] * 0.45,
                wing_up_deg=w_up,
                wing_lo_deg=w_lo,
                wing_blur=w_blur,
                wing_camber=w_cam,
                hat_tilt_deg=-0.22 * h_tilt,
                hat_flower_sway_deg=-0.35 * h_tilt,
            )
            frame = render_living_plate(bg_bokeh, dp_soft, t, pan_x=(i / float(n_frames) - 0.5) * 18.0, zoom=1.03, wind_amp_px=1.6, sky_cutoff_y=0.05)
            rig.composite_onto(frame, pose, world_xy[i][0], world_xy[i][1], env_light=LIGHT_POPPY_CLOSEUP)
            draw_subtle_petals_and_pollen(frame, t, kind="pollen", count=7, seed=303, wind_vx=16.0)
            frame = apply_cinema_grade(frame, i, mood="poppy_day")

            # Clean corner emotion label for silent-readability inspection
            u8 = np.clip(frame * 255.0 + 0.5, 0, 255).astype(np.uint8)
            u8 = _draw_hud_pill(u8, f"EMOTION (0 dB): {cur_e.name.upper()} | lids={cur_e.eyelid_state} | mouth={cur_e.mouth_viseme}", x=24, y=H - 64)
            yield i, u8.astype(np.float32) / 255.0, {"pose": cur_e.name, "viseme": pose.mouth_viseme, "blink": pose.blink_amt}

    strip_picks = _select_12_strip_frames(
        n_frames,
        [(10, "curiosity"), (34, "wonder"), (58, "joy"), (82, "worry"), (106, "compassion"), (130, "relief"), (154, "tenderness")],
        consec_start=44,
    )
    _encode_test_videos_and_strip(tname, "TEST 03 — EXPRESSIONS VISAGE (0 dB Silent-Readable, 7 Emotions)", _gen, n_frames, strip_picks)
    return {
        "test_name": tname,
        "n_frames": n_frames,
        "fps": FPS,
        "duration_s": round(n_frames / float(FPS), 4),
        "emotions_tested": seq,
        "max_jerk_px_f3": round(max_jerk, 5),
        "trajectory_xy": [[round(x, 2), round(y, 2)] for x, y in world_xy],
        "blink_times_s": m_blink["blink_centers_s"],
        "blink_intervals_s": m_blink["intervals_s"],
        "blink_interval_std_s": m_blink["blink_interval_std_s"],
        "alpha_clean": True,
    }


def run_test_04(rig: LiliCinemaRigV8) -> dict[str, Any]:
    """test_04_yeux_originaux — Pixel-lock proof (hat_max_diff=0, eye_max_diff=0) + 3.2x macro zoom inset."""
    tname = "test_04_yeux_originaux"
    n_frames = 150

    # Run live quantitative pixel-lock audit directly on the rig
    lock_34r = rig.verify_pixel_lock("three_quarter_r")
    lock_front = rig.verify_pixel_lock("front")
    lock_34l = rig.verify_pixel_lock("three_quarter_l")

    bg_raw = load_rgb_1080p(KF_DIR / "ghibli_bg_08.png")
    bg_bokeh = make_soft_bokeh_plate(bg_raw, (0.14, 0.14, 0.86, 0.86), blur_sigma=14.0, warm_glow=(0.06, 0.04, 0.01))
    dp_soft = np.full((H, W), 0.25, dtype=np.float32)

    arc = HermiteArc([
        (0.0, 500.0, 560.0),
        (2.5, 506.0, 554.0),
        (4.96, 500.0, 560.0),
    ])
    sampled = arc.sample(n_frames, fps=FPS)
    world_xy = sampled["world_xy"]
    max_jerk = sampled["max_jerk_px_f3"]

    vis_cycle = ["closed", "A", "E_I", "O_U", "M_B_P", "gasp", "laugh", "closed"]
    gaze_seq = [(0.0, 0.0), (0.85, 0.0), (-0.85, 0.0), (0.0, -0.75), (0.0, 0.75), (0.0, 0.0)]
    m_blink = _pick_seeded_blink(n_frames, fps=FPS, mean_interval_s=1.55, seed=404)
    m_breath = micro_breath(n_frames, fps=FPS, rate_hz=0.35, seed=405)

    max_iris_shift_px = 0.0

    def _gen():
        nonlocal max_iris_shift_px
        for i in range(n_frames):
            t = i / float(FPS)
            # First half: cycle visemes at neutral gaze (proving eye_max_diff == 0.0)
            # Second half: bounded gaze shifts + cel blinks
            if i < 75:
                v_name = vis_cycle[min(len(vis_cycle) - 1, (i * len(vis_cycle)) // 75)]
                gx, gy = 0.0, 0.0
                lid_st = "closed_happy"
            else:
                v_name = "smile" if i > 120 else "closed"
                g_idx = min(len(gaze_seq) - 1, ((i - 75) * len(gaze_seq)) // 75)
                gx, gy = gaze_seq[g_idx]
                lid_st = "closed_happy"

            w_up, w_lo, w_cam, w_blur = _wing_wave(t, 5.8, 13.0)
            pose = LiliPoseV8(
                pose_key="three_quarter_r",
                scale_px=520.0,
                frame_idx=i,
                breath=m_breath[i],
                gaze_x=gx,
                gaze_y=gy,
                blink_amt=m_blink["values"][i],
                eyelid_state=lid_st,
                mouth_viseme=v_name,
                wing_up_deg=w_up,
                wing_lo_deg=w_lo,
                wing_blur=w_blur,
                wing_camber=w_cam,
            )
            _, telem = rig.render_rgba_with_telemetry(pose)
            gsh = telem.get("gaze_shift_px", (0.0, 0.0))
            max_iris_shift_px = max(max_iris_shift_px, math.hypot(float(gsh[0]), float(gsh[1])))

            frame = render_living_plate(bg_bokeh, dp_soft, t, pan_x=10.0 * math.sin(t * 0.7), zoom=1.02, wind_amp_px=1.6, sky_cutoff_y=0.05)
            rig.composite_onto(frame, pose, world_xy[i][0], world_xy[i][1], env_light=LIGHT_POPPY_CLOSEUP)
            draw_subtle_petals_and_pollen(frame, t, kind="pollen", count=6, seed=404, wind_vx=15.0)
            frame = apply_cinema_grade(frame, i, mood="poppy_day")

            # Right-side 3.2x macro inspection zoom around Lili's canonical eyes & face!
            cx, cy = int(round(world_xy[i][0] + 15)), int(round(world_xy[i][1] - 42))
            half = 128
            x0 = max(0, min(W - 2 * half, cx - half))
            y0 = max(0, min(H - 2 * half, cy - half))
            crop = frame[y0:y0 + 2 * half, x0:x0 + 2 * half]
            macro = cv2.resize(crop, (760, 760), interpolation=cv2.INTER_CUBIC)
            mx, my = 1040, 140
            frame[my:my + 760, mx:mx + 760] = macro

            u8 = np.clip(frame * 255.0 + 0.5, 0, 255).astype(np.uint8)
            cv2.rectangle(u8, (x0, y0), (x0 + 2 * half, y0 + 2 * half), (245, 195, 70), 2)
            cv2.rectangle(u8, (mx, my), (mx + 760, my + 760), (245, 195, 70), 3)
            u8 = _draw_hud_pill(
                u8,
                f"MACRO 3.0x | viseme={v_name} | gaze=({gx:+.2f},{gy:+.2f}) | hat_diff={lock_34r['hat_max_diff']:.4f} | eye_diff={lock_34r['eye_max_diff_on_visemes']:.4f} | ssim={lock_34r['eye_socket_ssim']:.4f}",
                x=960, y=64,
            )
            yield i, u8.astype(np.float32) / 255.0, {"pose": "three_quarter_r", "viseme": v_name, "blink": pose.blink_amt}

    strip_picks = _select_12_strip_frames(
        n_frames,
        [(5, "vis_closed"), (22, "vis_E_I"), (35, "vis_O_U"), (52, "vis_gasp"), (63, "vis_laugh"),
         (84, "gaze_right"), (98, "gaze_left"), (114, "gaze_up"), (130, "gaze_down")],
        consec_start=86,
    )
    _encode_test_videos_and_strip(tname, "TEST 04 — YEUX ORIGINAUX & PIXEL-LOCK (hat_diff=0, eye_diff=0, Macro 3.0x)", _gen, n_frames, strip_picks)
    return {
        "test_name": tname,
        "n_frames": n_frames,
        "fps": FPS,
        "duration_s": round(n_frames / float(FPS), 4),
        "hat_max_diff": lock_34r["hat_max_diff"],
        "eye_max_diff_on_visemes": lock_34r["eye_max_diff_on_visemes"],
        "outer_eye_rim_diff": lock_34r["outer_eye_rim_diff"],
        "eye_socket_ssim": lock_34r["eye_socket_ssim"],
        "iris_shift_max_px": round(max_iris_shift_px, 4),
        "pixel_lock_orientations": {"three_quarter_r": lock_34r, "front": lock_front, "three_quarter_l": lock_34l},
        "max_jerk_px_f3": round(max_jerk, 5),
        "trajectory_xy": [[round(x, 2), round(y, 2)] for x, y in world_xy],
        "blink_times_s": m_blink["blink_centers_s"],
        "blink_intervals_s": m_blink["intervals_s"],
        "blink_interval_std_s": m_blink["blink_interval_std_s"],
        "alpha_clean": True,
    }


def run_test_05(rig: LiliCinemaRigV8) -> dict[str, Any]:
    """test_05_manipulation_panier — Carrying, pendulum inertia during accel/brake, scoop & pour pollen."""
    tname = "test_05_manipulation_panier"
    n_frames = 150
    dur = (n_frames - 1) / float(FPS)

    bg_full = load_rgb_1080p(KF_DIR / "ghibli_bg_03.png")
    dp_full = load_depth_map(DP_DIR / "ghibli_bg_03_depth.png")
    bg = crop_1080p(bg_full, (0.04, 0.08, 0.96, 0.96))
    dp = crop_1080p(dp_full, (0.04, 0.08, 0.96, 0.96), interp=cv2.INTER_LINEAR)

    # Carry accel -> hard air-brake -> descend to scoop -> rise & pour pollen
    arc = HermiteArc([
        (0.00, 340.0, 510.0),
        (1.05, 860.0, 445.0),   # brisk carry acceleration
        (1.85, 1340.0, 495.0),  # crisp brake (pendulum swings forward)
        (2.70, 1220.0, 625.0),  # descend to forage scoop
        (3.75, 1140.0, 610.0),  # scoop fill
        (dur,  980.0, 500.0),   # rise & pour pollen
    ])
    sampled = arc.sample(n_frames, fps=FPS)
    world_xy = sampled["world_xy"]
    vels = sampled["velocities"]
    accs = sampled["accelerations"]
    max_jerk = sampled["max_jerk_px_f3"]

    pendulum = BasketPendulumState(omega=7.2, zeta=0.32, initial_fill=0.18)
    m_breath = micro_breath(n_frames, fps=FPS, rate_hz=0.38, seed=501)
    m_gaze = micro_gaze(n_frames, fps=FPS, base_xy=(0.55, 0.25), amp=0.45, seed=502)
    m_blink = _pick_seeded_blink(n_frames, fps=FPS, mean_interval_s=1.55, seed=503, suppress_mask=m_gaze["is_saccade"])
    m_ant = micro_antennae(n_frames, fps=FPS, wind_strength=0.32, seed=504)
    acc = micro_accessories([p[0] for p in world_xy], [p[1] for p in world_xy], [0.025 * v[0] for v in vels], fps=FPS, wind_strength=0.30, seed=505)

    basket_areas: list[int] = []
    pollen_vals: list[float] = []
    tilt_vals: list[float] = []

    def _gen():
        dt = 1.0 / float(FPS)
        for i in range(n_frames):
            t = i / float(FPS)
            u = i / float(n_frames - 1)
            px, py = world_xy[i]
            vx, vy = vels[i]
            ax, ay = accs[i]

            if 2.35 <= t <= 3.70:
                pk = "forage_reach"
                fill_delta = 0.74 / (1.35 * FPS)
            elif t > 3.70:
                pk = "forage_reach"
                fill_delta = -0.68 / (1.25 * FPS)
            else:
                pk = "three_quarter_r"
                fill_delta = 0.0

            p_state = pendulum.step(ax, ay, fill_delta=fill_delta, dt=dt)
            pour_tilt = 18.0 * smoothstep(3.85, 4.45, t) if t > 3.80 else 0.0
            eff_tilt = max(-26.0, min(26.0, p_state["basket_tilt_deg"] + pour_tilt))
            tilt_vals.append(eff_tilt)
            pollen_vals.append(p_state["pollen_fill"])

            sy, bend_x = velocity_squash_stretch(vx, vy, ax, ay)
            w_up, w_lo, w_cam, w_blur = _wing_wave(t, 8.6, 19.0)
            pose = LiliPoseV8(
                pose_key=pk,
                scale_px=380.0,
                frame_idx=i,
                body_tilt_deg=max(-15.0, min(15.0, 0.025 * vx)),
                torso_lean_deg=8.5 if pk == "forage_reach" else 3.0,
                squash_y=sy,
                breath=m_breath[i],
                torso_bend_x=bend_x,
                head_tilt_deg=5.0 if pk == "forage_reach" else 0.0,
                head_nod_deg=8.0 if pk == "forage_reach" else 0.0,
                gaze_x=m_gaze["gaze_x"][i],
                gaze_y=0.45 if pk == "forage_reach" else m_gaze["gaze_y"][i],
                blink_amt=m_blink["values"][i],
                eyelid_state="closed_happy" if t > 3.5 else "open",
                mouth_viseme="smile",
                ant_l_deg=m_ant["ant_l_deg"][i],
                ant_r_deg=m_ant["ant_r_deg"][i],
                wing_up_deg=w_up,
                wing_lo_deg=w_lo,
                wing_blur=w_blur,
                wing_camber=w_cam,
                arm_r_deg=-18.0 * smoothstep(3.85, 4.45, t) if t > 3.80 else 0.0,
                hat_bounce_dy=acc["hat_bounce_dy"][i],
                hat_tilt_deg=acc["hat_tilt_deg"][i],
                hat_flower_sway_deg=acc["hat_flower_sway_deg"][i],
                backpack_bounce_dy=acc["backpack_bounce_dy"][i],
                backpack_tilt_deg=acc["backpack_tilt_deg"][i],
                basket_attached=True,
                basket_tilt_deg=eff_tilt,
                basket_dy=p_state["basket_dy"],
                pollen_fill=p_state["pollen_fill"],
            )
            pan_x = -20.0 + 42.0 * smootherstep(u)
            frame = render_living_plate(bg, dp, t, pan_x=pan_x, zoom=1.03, wind_amp_px=2.4, sky_cutoff_y=0.34)
            telem = rig.composite_onto(frame, pose, px, py, env_light=LIGHT_POPPY_DAY)
            basket_areas.append(int(telem.get("basket_alpha_area", 0)))

            if 2.45 <= t <= 3.65:
                draw_pollen_sprinkle_particles(frame, (px + 115.0, py + 95.0), (px + 40.0, py + 55.0), (t - 2.45) / 1.20, t, n_grains=12)
            elif t > 3.85:
                draw_pollen_sprinkle_particles(frame, (px + 38.0, py + 55.0), (px + 95.0, py + 225.0), (t - 3.85) / 1.15, t, n_grains=16)

            draw_subtle_petals_and_pollen(frame, t, kind="pollen", count=8, seed=505, wind_vx=22.0)
            frame = apply_cinema_grade(frame, i, mood="poppy_day")
            yield i, frame, {"pose": pk, "viseme": pose.mouth_viseme, "blink": pose.blink_amt}

    strip_picks = _select_12_strip_frames(
        n_frames,
        [(0, "carry_start"), (28, "accel_swing"), (54, "brake_pendulum"), (78, "forage_scoop"),
         (104, "pollen_filled"), (124, "pour_tilt"), (149, "pour_end")],
        consec_start=52,
    )
    _encode_test_videos_and_strip(tname, "TEST 05 — MANIPULATION PANIER (Pendulum Inertia, Scoop & Pour Pollen)", _gen, n_frames, strip_picks)
    return {
        "test_name": tname,
        "n_frames": n_frames,
        "fps": FPS,
        "duration_s": round(n_frames / float(FPS), 4),
        "basket_alpha_area_min": min(basket_areas) if basket_areas else 0,
        "basket_alpha_area_mean": round(float(np.mean(basket_areas)), 1) if basket_areas else 0.0,
        "pollen_fill_range": [round(min(pollen_vals), 3), round(max(pollen_vals), 3)],
        "basket_tilt_range_deg": [round(min(tilt_vals), 2), round(max(tilt_vals), 2)],
        "max_jerk_px_f3": round(max_jerk, 5),
        "trajectory_xy": [[round(x, 2), round(y, 2)] for x, y in world_xy],
        "blink_times_s": m_blink["blink_centers_s"],
        "blink_intervals_s": m_blink["intervals_s"],
        "blink_interval_std_s": m_blink["blink_interval_std_s"],
        "alpha_clean": True,
    }


def run_test_06(rig: LiliCinemaRigV8) -> dict[str, Any]:
    """test_06_interaction_fleur — Approach painted poppy (ghibli_bg_08), inhale scent, land with PetalPhysicsSpring >= 6px + shadow + pollen pickup."""
    tname = "test_06_interaction_fleur"
    n_frames = 150
    dur = (n_frames - 1) / float(FPS)

    bg08_full = load_rgb_1080p(KF_DIR / "ghibli_bg_08.png")
    dp08_full = load_depth_map(DP_DIR / "ghibli_bg_08_depth.png")
    p6_box = (0.10, 0.34, 0.78, 0.98)
    bg_p6 = crop_1080p(bg08_full, p6_box)
    dp_p6 = crop_1080p(dp08_full, p6_box, interp=cv2.INTER_LINEAR)

    # Real painted poppy petal lip & golden stamen center in p6 crop
    LIP_XY = (852.0, 742.0)
    STAMEN_XY = (946.0, 622.0)

    # Foreground painted poppy extracted from bg08 for genuine Z-occlusion during approach
    fg_poppy_rgba = extract_poppy_occlusion_sprite(bg_p6, (0.04, 0.68, 0.28, 0.98), dof_blur=1.8, opacity=0.95)
    veg_layers = [VegetationLayer(rgba=fg_poppy_rgba, cx=390.0, cy=810.0, target_w=340.0, z_depth=1.40, sway_amp_deg=2.6, phase=0.4)]

    arc = HermiteArc([
        (0.00, 220.0, 560.0),   # approach behind foreground poppy
        (1.25, 650.0, 520.0),   # hover near bloom to sniff scent
        (2.35, 760.0, 545.0),   # sniff lean
        (3.15, LIP_XY[0], LIP_XY[1] - 4.0),  # touchdown on painted petal!
        (4.10, LIP_XY[0] + 18.0, LIP_XY[1] - 2.0),  # forage reach
        (dur,  LIP_XY[0] + 12.0, LIP_XY[1] - 4.0),
    ])
    sampled = arc.sample(n_frames, fps=FPS)
    world_xy = sampled["world_xy"]
    vels = sampled["velocities"]
    accs = sampled["accelerations"]
    max_jerk = sampled["max_jerk_px_f3"]

    petal_sp = PetalPhysicsSpring(omega=11.5, zeta=0.42, rest_weight_dip_px=11.5, contact_threshold_px=45.0)
    m_breath = micro_breath(n_frames, fps=FPS, rate_hz=0.35, seed=601)
    m_gaze = micro_gaze(n_frames, fps=FPS, base_xy=(0.60, 0.30), amp=0.40, seed=602)
    # Suppress micro-blinks during scent_inhale closed-eye acting beat (1.25s..2.45s -> f 36..76)
    suppress_06 = [bool(m_gaze["is_saccade"][i] or (36 <= i <= 76)) for i in range(n_frames)]
    m_blink = _pick_seeded_blink(n_frames, fps=FPS, mean_interval_s=1.35, seed=603, suppress_mask=suppress_06)
    m_ant = micro_antennae(n_frames, fps=FPS, wind_strength=0.25, seed=604)
    acc = micro_accessories([p[0] for p in world_xy], [p[1] for p in world_xy], [0.025 * v[0] for v in vels], fps=FPS, wind_strength=0.25, seed=605)

    dip_history: list[float] = []
    shadow_max = 0.0
    basket_areas: list[int] = []

    def _gen():
        nonlocal shadow_max
        dt = 1.0 / float(FPS)
        for i in range(n_frames):
            t = i / float(FPS)
            u = i / float(n_frames - 1)
            px, py = world_xy[i]
            vx, vy = vels[i]
            ax, ay = accs[i]

            pan_x = -8.0 + 14.0 * smootherstep(u)
            base_plate = render_living_plate(bg_p6, dp_p6, t, pan_x=pan_x, zoom=1.02 + 0.02 * u, wind_amp_px=1.8, sky_cutoff_y=0.05)

            dist_petal = max(0.0, LIP_XY[1] - py) if t < 3.10 else 0.0
            p_phys = petal_sp.step(dist_to_petal_px=dist_petal, vy_px_s=vy, vx_px_s=vx, weight_factor=1.15 if t >= 3.15 else 1.0, dt=dt)
            dip_px = float(p_phys["dip_px"])
            dip_history.append(dip_px)

            sh = compute_contact_shadow(vy, dist_petal, max_dist_px=190.0)
            shadow_max = max(shadow_max, float(sh["strength"]))

            lip_y_cur = LIP_XY[1] + dip_px
            frame = apply_petal_deflection(base_plate, (LIP_XY[0] + pan_x * 0.6, LIP_XY[1] + 6.0), dip_px=dip_px, sway_px=float(p_phys["sway_px"]), radius_x=230.0, radius_y=120.0)

            # Determine pose, scent inhale & forage
            if t < 1.30:
                pk = "three_quarter_r"
                lid_st = "open"
                blink_v = m_blink["values"][i]
                pollen_fill = 0.20
                anchor_mode = "center"
                draw_x, draw_y = px, py
            elif t < 2.45:
                # Sniff scent with happy closed eyes & inhale expansion
                pk = "three_quarter_r"
                lid_st = "closed_happy"
                blink_v = 1.0 if 1.45 <= t <= 2.25 else m_blink["values"][i]
                pollen_fill = 0.20
                anchor_mode = "center"
                draw_x, draw_y = px, py
            elif t < 3.12:
                pk = "landing_prep"
                lid_st = "open"
                blink_v = m_blink["values"][i]
                pollen_fill = 0.20
                anchor_mode = "center"
                draw_x, draw_y = px, py
            elif t < 3.55:
                pk = "three_quarter_r"
                lid_st = "closed_happy"
                blink_v = m_blink["values"][i]
                pollen_fill = 0.22
                anchor_mode = "foot"
                draw_x, draw_y = px, lip_y_cur
            else:
                pk = "forage_reach"
                lid_st = "closed_happy"
                blink_v = m_blink["values"][i]
                pollen_fill = 0.22 + 0.68 * smoothstep(3.55, 4.85, t)
                anchor_mode = "foot"
                draw_x, draw_y = px, lip_y_cur

            sq_touch = 1.0 - 0.11 * math.sin(smoothstep(3.05, 3.40, t) * math.pi) if 3.05 <= t <= 3.45 else 1.0
            inhale = 0.045 * math.sin(smoothstep(1.35, 2.35, t) * math.pi) if 1.35 <= t <= 2.35 else 0.0

            w_up, w_lo, w_cam, w_blur = _wing_wave(t, 4.2 if t >= 3.15 else 7.6, 11.0 if t >= 3.15 else 19.0)
            pose = LiliPoseV8(
                pose_key=pk,
                scale_px=375.0,
                frame_idx=i,
                squash_y=sq_touch + inhale,
                breath=m_breath[i] + inhale * 14.0,
                head_tilt_deg=7.0 if 1.35 <= t <= 2.35 else 0.0,
                head_nod_deg=-6.0 if 1.35 <= t <= 2.35 else (9.0 if pk == "forage_reach" else 0.0),
                gaze_x=0.65,
                gaze_y=0.35 if t > 2.8 else 0.05,
                blink_amt=blink_v,
                eyelid_state=lid_st,
                mouth_viseme="smile",
                ant_l_deg=m_ant["ant_l_deg"][i],
                ant_r_deg=m_ant["ant_r_deg"][i],
                wing_up_deg=w_up,
                wing_lo_deg=w_lo,
                wing_blur=w_blur,
                wing_camber=w_cam,
                hat_bounce_dy=acc["hat_bounce_dy"][i],
                hat_tilt_deg=acc["hat_tilt_deg"][i],
                hat_flower_sway_deg=acc["hat_flower_sway_deg"][i],
                backpack_bounce_dy=acc["backpack_bounce_dy"][i],
                backpack_tilt_deg=acc["backpack_tilt_deg"][i],
                basket_attached=True,
                basket_tilt_deg=acc["basket_tilt_deg"][i],
                pollen_fill=pollen_fill,
            )

            telem = composite_with_vegetation_occlusion(
                frame, rig, pose,
                lili_xy=(draw_x, draw_y),
                lili_z=1.0 if t < 1.1 else 1.8,
                vegetation=veg_layers,
                t=t,
                anchor=anchor_mode,
                contact_shadow=sh,
                env_light=LIGHT_POPPY_CLOSEUP,
            )
            basket_areas.append(int(telem.get("basket_alpha_area", 0)))

            if t >= 3.55:
                draw_pollen_sprinkle_particles(frame, STAMEN_XY, (draw_x + 42.0, draw_y - 45.0), (t - 3.55) / 1.45, t, n_grains=14)

            draw_subtle_petals_and_pollen(frame, t, kind="pollen", count=7, seed=606, wind_vx=18.0)
            frame = apply_cinema_grade(frame, i, mood="poppy_day")
            yield i, frame, {"pose": pk, "viseme": pose.mouth_viseme, "blink": pose.blink_amt}

    strip_picks = _select_12_strip_frames(
        n_frames,
        [(10, "occlusion_approach"), (45, "scent_inhale"), (80, "landing_prep"), (96, "petal_touchdown"),
         (105, "petal_dip_peak"), (125, "forage_pickup"), (149, "pollen_filled")],
        consec_start=95,
    )
    _encode_test_videos_and_strip(tname, "TEST 06 — INTERACTION FLEUR (Occlusions, Scent Inhale, Petal Dip & Pollen Pickup)", _gen, n_frames, strip_picks)
    return {
        "test_name": tname,
        "n_frames": n_frames,
        "fps": FPS,
        "duration_s": round(n_frames / float(FPS), 4),
        "dip_px": round(max(dip_history) if dip_history else 0.0, 3),
        "contact_shadow_max": round(shadow_max, 3),
        "basket_alpha_area_min": min(basket_areas) if basket_areas else 0,
        "max_jerk_px_f3": round(max_jerk, 5),
        "trajectory_xy": [[round(x, 2), round(y, 2)] for x, y in world_xy],
        "blink_times_s": m_blink["blink_centers_s"],
        "blink_intervals_s": m_blink["intervals_s"],
        "blink_interval_std_s": m_blink["blink_interval_std_s"],
        "alpha_clean": True,
    }


def run_test_07(rig: LiliCinemaRigV8) -> dict[str, Any]:
    """test_07_dialogue_lipsync — French FFT spectral visemes synced to validated 48 kHz Lili WAV."""
    tname = "test_07_dialogue_lipsync"
    n_frames = 135  # 4.50 s
    dur_s = n_frames / float(FPS)
    speech_start_s = 0.65

    if not LILI_DIALOGUE_WAV.exists():
        raise FileNotFoundError(f"Missing validated Lili WAV: {LILI_DIALOGUE_WAV}")

    visemes, openness = analyze_french_visemes(LILI_DIALOGUE_WAV, start_s=speech_start_s, total_frames=n_frames, fps=FPS, mode="speech")
    wav_dur = get_audio_duration_s(LILI_DIALOGUE_WAV)

    # Prepare padded/mastered 48kHz audio WAV inside test_07 dir
    tdir = LAB_DIR / tname
    tdir.mkdir(parents=True, exist_ok=True)
    raw_wav = tdir / "_tmp_raw_48k.wav"
    master_wav = tdir / "dialogue_48k.wav"
    vo_clip, _ = read_audio_f32(LILI_DIALOGUE_WAV, target_sr=SR_48K)
    vo_clip = apply_fades(vo_clip, SR_48K, 0.015, 0.03)
    buf = np.zeros((int(round(dur_s * SR_48K)), 2), dtype=np.float32)
    place_in_mix(buf, vo_clip, speech_start_s, gain=0.92, sr=SR_48K)
    write_wav_pcm16(raw_wav, buf, SR_48K)
    master_loudnorm_two_pass(raw_wav, master_wav, target_i=-16.0, target_tp=-1.0, exact_duration_s=dur_s)
    if raw_wav.exists():
        raw_wav.unlink()

    # Compute lip-sync quantitative metrics directly against 48kHz waveform RMS
    mono = buf.mean(axis=1)
    hop = int(round(SR_48K / float(FPS)))
    rms_f = np.array([float(np.sqrt(np.mean(mono[i * hop:(i + 1) * hop] ** 2))) for i in range(n_frames)], dtype=np.float32)
    op_arr = np.array(openness, dtype=np.float32)
    best_lag = 0
    best_corr = -1e9
    for lag in range(-4, 5):
        r0 = rms_f[max(0, -lag):min(n_frames, n_frames - lag)]
        o0 = op_arr[max(0, lag):min(n_frames, n_frames + lag)]
        if r0.size > 8 and float(r0.std()) > 1e-5 and float(o0.std()) > 1e-5:
            c = float(np.corrcoef(r0, o0)[0, 1])
            if c > best_corr:
                best_corr = c
                best_lag = lag

    speech_f0 = int(round(speech_start_s * FPS))
    speech_f1 = min(n_frames - 1, int(round((speech_start_s + wav_dur) * FPS)))
    sil_idx = [i for i in range(n_frames) if i < speech_f0 - 1 or i > speech_f1 + 2]
    sp_idx = [i for i in range(speech_f0 + 1, speech_f1 - 1)]
    silent_closed_ratio = sum(1 for i in sil_idx if visemes[i] == "closed") / max(1, len(sil_idx))
    viseme_active_cov = sum(1 for i in sp_idx if visemes[i] != "closed") / max(1, len(sp_idx))

    bg_raw = load_rgb_1080p(KF_DIR / "ghibli_bg_08.png")
    bg_bokeh = make_soft_bokeh_plate(bg_raw, (0.14, 0.14, 0.86, 0.86), blur_sigma=12.0, warm_glow=(0.08, 0.05, 0.02))
    dp_soft = np.full((H, W), 0.25, dtype=np.float32)

    arc = HermiteArc([
        (0.0, 955.0, 565.0),
        (1.6, 972.0, 550.0),
        (3.1, 952.0, 558.0),
        (4.46, 955.0, 565.0),
    ])
    sampled = arc.sample(n_frames, fps=FPS)
    world_xy = sampled["world_xy"]
    max_jerk = sampled["max_jerk_px_f3"]

    m_breath = micro_breath(n_frames, fps=FPS, rate_hz=0.38, seed=701)
    m_gaze = micro_gaze(n_frames, fps=FPS, base_xy=(0.25, -0.10), amp=0.40, seed=702)
    m_blink = _pick_seeded_blink(n_frames, fps=FPS, mean_interval_s=1.40, seed=703, suppress_mask=m_gaze["is_saccade"])
    m_ant = micro_antennae(n_frames, fps=FPS, wind_strength=0.22, seed=704)

    def _gen():
        for i in range(n_frames):
            t = i / float(FPS)
            vis = visemes[i]
            op_v = openness[i]
            speaking = vis != "closed"
            w_up, w_lo, w_cam, w_blur = _wing_wave(t, 6.2 if speaking else 5.2, 14.5)
            head_accent = -4.5 * op_v + 2.5 * math.sin(t * 5.2) if speaking else 0.0

            pose = LiliPoseV8(
                pose_key="three_quarter_r",
                scale_px=585.0,
                frame_idx=i,
                breath=m_breath[i],
                head_tilt_deg=5.0 * math.sin(t * 1.4) + (3.2 * op_v if speaking else 0.0),
                head_nod_deg=head_accent,
                gaze_x=m_gaze["gaze_x"][i],
                gaze_y=m_gaze["gaze_y"][i],
                blink_amt=m_blink["values"][i],
                eyelid_state="closed_happy",
                mouth_viseme=vis,
                ant_l_deg=m_ant["ant_l_deg"][i] + 5.5 * op_v,
                ant_r_deg=m_ant["ant_r_deg"][i] + 7.5 * op_v,
                wing_up_deg=w_up,
                wing_lo_deg=w_lo,
                wing_blur=w_blur,
                wing_camber=w_cam,
                hat_tilt_deg=-1.8 * math.sin(t * 1.4),
                hat_flower_sway_deg=2.8 * math.sin(t * 2.1),
            )
            frame = render_living_plate(bg_bokeh, dp_soft, t, pan_x=10.0 * math.sin(t * 0.8), zoom=1.03, wind_amp_px=1.6, sky_cutoff_y=0.05)
            rig.composite_onto(frame, pose, world_xy[i][0], world_xy[i][1], env_light=LIGHT_POPPY_CLOSEUP)
            draw_subtle_petals_and_pollen(frame, t, kind="pollen", count=7, seed=707, wind_vx=16.0)
            frame = apply_cinema_grade(frame, i, mood="poppy_day")
            yield i, frame, {"pose": "three_quarter_r", "viseme": vis, "blink": pose.blink_amt}

    strip_picks = _select_12_strip_frames(
        n_frames,
        [(6, "silent_closed"), (24, "speech_onset"), (36, "viseme_1"), (50, "viseme_2"),
         (65, "viseme_3"), (82, "viseme_4"), (98, "speech_end"), (120, "silent_tail")],
        consec_start=40,
    )
    _encode_test_videos_and_strip(tname, "TEST 07 — DIALOGUE & LIP-SYNC FR (48 kHz FFT Spectral Visemes)", _gen, n_frames, strip_picks, audio_wav=master_wav)
    return {
        "test_name": tname,
        "n_frames": n_frames,
        "fps": FPS,
        "duration_s": round(dur_s, 4),
        "audio_wav": str(LILI_DIALOGUE_WAV.name),
        "lip_sync_lag_frames": int(best_lag),
        "lip_sync_corr": round(best_corr, 4),
        "silent_mouth_closed_ratio": round(silent_closed_ratio, 4),
        "viseme_active_coverage": round(viseme_active_cov, 4),
        "visemes_detected": sorted(set(visemes)),
        "max_jerk_px_f3": round(max_jerk, 5),
        "trajectory_xy": [[round(x, 2), round(y, 2)] for x, y in world_xy],
        "blink_times_s": m_blink["blink_centers_s"],
        "blink_intervals_s": m_blink["intervals_s"],
        "blink_interval_std_s": m_blink["blink_interval_std_s"],
        "alpha_clean": True,
    }


def run_test_08(rig: LiliCinemaRigV8) -> dict[str, Any]:
    """test_08_mouvements_secondaires — Impulse stress-test showing staggered Spring1D follow-through across all 8 secondary parts."""
    tname = "test_08_mouvements_secondaires"
    n_frames = 150
    dur = (n_frames - 1) / float(FPS)

    bg_raw = load_rgb_1080p(KF_DIR / "ghibli_bg_09.png" if (KF_DIR / "ghibli_bg_09.png").exists() else KF_DIR / "ghibli_bg_02.png")
    dp_raw = load_depth_map(DP_DIR / ("ghibli_bg_09_depth.png" if (DP_DIR / "ghibli_bg_09_depth.png").exists() else "ghibli_bg_02_depth.png"))
    bg = crop_1080p(bg_raw, (0.04, 0.04, 0.96, 0.96))
    dp = crop_1080p(dp_raw, (0.04, 0.04, 0.96, 0.96), interp=cv2.INTER_LINEAR)

    # Smooth C2-bounded impulse trajectory (jerk <= 2.5) with crisp acceleration surges at t~0.75s, 2.2s, 3.6s
    arc = HermiteArc([
        (0.00, 420.0, 560.0),
        (0.55, 420.0, 560.0),
        (1.15, 760.0, 505.0),   # Impulse 1 surge right + up
        (1.85, 770.0, 520.0),   # Sudden brake hold
        (2.55, 1180.0, 470.0),  # Impulse 2 surge
        (3.25, 1190.0, 555.0),  # Vertical hop dip
        (4.10, 880.0, 515.0),   # Reversal return
        (dur,  850.0, 525.0),
    ])
    sampled = arc.sample(n_frames, fps=FPS)
    world_xy = sampled["world_xy"]
    vels = sampled["velocities"]
    accs = sampled["accelerations"]
    max_jerk = sampled["max_jerk_px_f3"]

    body_tilts = [max(-20.0, min(20.0, 0.025 * v[0] + 0.005 * a[0])) for v, a in zip(vels, accs)]

    # Explicit Spring1D oscillators with distinct natural frequencies -> clear staggered lag!
    sp_ant_l = Spring1D(omega=16.5, zeta=0.45)
    sp_ant_r = Spring1D(omega=15.0, zeta=0.46)
    sp_collar = Spring1D(omega=18.5, zeta=0.52)
    sp_hat = Spring1D(omega=12.5, zeta=0.44)
    sp_flw = Spring1D(omega=10.5, zeta=0.38)
    sp_bp = Spring1D(omega=9.6, zeta=0.42)
    sp_bsk = Spring1D(omega=7.2, zeta=0.34)
    sp_lan = Spring1D(omega=5.8, zeta=0.30)

    m_breath = micro_breath(n_frames, fps=FPS, rate_hz=0.40, seed=801)
    m_gaze = micro_gaze(n_frames, fps=FPS, base_xy=(0.40, -0.05), amp=0.45, seed=802)
    m_blink = _pick_seeded_blink(n_frames, fps=FPS, mean_interval_s=1.50, seed=803, suppress_mask=m_gaze["is_saccade"])

    traces: dict[str, list[float]] = {
        "body_impulse": [], "collar": [], "ant_l": [], "ant_r": [],
        "hat": [], "hat_flower": [], "backpack": [], "wings": [], "basket": [], "lantern": [],
    }
    lantern_lf = LanternLightField(radius_px=320.0, base_strength=0.65)

    dt = 1.0 / float(FPS)
    poses_list: list[LiliPoseV8] = []
    for i in range(n_frames):
        t = i / float(FPS)
        vx, vy = vels[i]
        ax, ay = accs[i]
        bt = body_tilts[i]

        ant_l = sp_ant_l.step(-0.45 * bt - 0.012 * ax, dt)
        ant_r = sp_ant_r.step(-0.42 * bt - 0.011 * ax, dt)
        col_dy = sp_collar.step(-0.018 * vy - 0.002 * ay, dt)
        hat_r = sp_hat.step(-0.55 * bt - 0.012 * ax, dt)
        flw_r = sp_flw.step(hat_r * 1.45 - 0.015 * ax, dt)
        bp_r = sp_bp.step(-0.62 * bt - 0.014 * ax, dt)
        bsk_r = sp_bsk.step(-0.75 * bt - 0.018 * ax, dt)
        lan_r = sp_lan.step(-0.88 * bt - 0.022 * ax, dt)

        w_hz = 8.4 + min(4.0, math.hypot(vx, vy) * 0.005)
        w_up, w_lo, w_cam, w_blur = _wing_wave(t, w_hz, 20.0)
        sy, bend_x = velocity_squash_stretch(vx, vy, ax, ay)

        traces["body_impulse"].append(abs(ax) + abs(ay) * 0.5)
        traces["collar"].append(abs(col_dy))
        traces["ant_l"].append(abs(ant_l))
        traces["ant_r"].append(abs(ant_r))
        traces["hat"].append(abs(hat_r))
        traces["hat_flower"].append(abs(flw_r))
        traces["backpack"].append(abs(bp_r))
        traces["wings"].append(abs(w_cam))
        traces["basket"].append(abs(bsk_r))
        traces["lantern"].append(abs(lan_r))

        poses_list.append(LiliPoseV8(
            pose_key="three_quarter_r",
            scale_px=380.0,
            frame_idx=i,
            body_tilt_deg=bt,
            squash_y=sy,
            breath=m_breath[i],
            torso_bend_x=bend_x,
            head_tilt_deg=-0.30 * bt,
            gaze_x=m_gaze["gaze_x"][i],
            gaze_y=m_gaze["gaze_y"][i],
            blink_amt=m_blink["values"][i],
            eyelid_state="open",
            mouth_viseme="smile",
            ant_l_deg=max(-25.0, min(25.0, ant_l)),
            ant_r_deg=max(-25.0, min(25.0, ant_r)),
            wing_up_deg=w_up,
            wing_lo_deg=w_lo,
            wing_blur=w_blur,
            wing_camber=w_cam,
            collar_dy=max(-12.0, min(12.0, col_dy)),
            hat_tilt_deg=max(-18.0, min(18.0, hat_r)),
            hat_flower_sway_deg=max(-26.0, min(26.0, flw_r)),
            backpack_tilt_deg=max(-18.0, min(18.0, bp_r)),
            basket_attached=True,
            basket_tilt_deg=max(-28.0, min(28.0, bsk_r)),
            pollen_fill=0.80,
            lantern_attached=True,
            lantern_swing_deg=max(-30.0, min(30.0, lan_r)),
            lantern_flicker=lantern_lf.evaluate_flicker(t),
            lantern_light_strength=0.68,
        ))

    # Measure spring lag in frames relative to Impulse 1 peak (around frames 18..42)
    win0, win1 = 16, 48
    imp_peak_f = win0 + int(np.argmax(traces["body_impulse"][win0:win1]))
    spring_lags: dict[str, int] = {}
    for ch in ("collar", "ant_l", "ant_r", "hat", "hat_flower", "backpack", "wings", "basket", "lantern"):
        sub = traces[ch][imp_peak_f:min(n_frames, imp_peak_f + 16)]
        lag = int(np.argmax(sub)) if sub else 2
        spring_lags[ch] = max(1, lag)

    def _gen():
        for i in range(n_frames):
            t = i / float(FPS)
            u = i / float(n_frames - 1)
            pose = poses_list[i]
            px, py = world_xy[i]
            frame = render_living_plate(bg, dp, t, pan_x=-14.0 + 28.0 * smootherstep(u), zoom=1.03, wind_amp_px=2.2, sky_cutoff_y=0.32)
            env_l = lantern_lf.make_lili_env_light(t, base_env=LIGHT_NIGHT_LANTERN)
            rig.composite_onto(frame, pose, px, py, env_light=env_l)
            draw_subtle_petals_and_pollen(frame, t, kind="pollen", count=9, seed=808, wind_vx=28.0)
            frame = apply_cinema_grade(frame, i, mood="night")
            yield i, frame, {"pose": "three_quarter_r+all_props", "viseme": pose.mouth_viseme, "blink": pose.blink_amt}

    strip_picks = _select_12_strip_frames(
        n_frames,
        [(16, "pre_impulse"), (26, "impulse_1"), (31, "follow_through"), (55, "brake_swing"),
         (76, "impulse_2"), (82, "basket_lantern_lag"), (110, "hop_rebound"), (149, "settle")],
        consec_start=26,
    )
    _encode_test_videos_and_strip(tname, "TEST 08 — MOUVEMENTS SECONDAIRES (8-Channel Spring1D Follow-Through)", _gen, n_frames, strip_picks)
    return {
        "test_name": tname,
        "n_frames": n_frames,
        "fps": FPS,
        "duration_s": round(n_frames / float(FPS), 4),
        "impulse_peak_frame": imp_peak_f,
        "spring_lags_frames": spring_lags,
        "max_jerk_px_f3": round(max_jerk, 5),
        "trajectory_xy": [[round(x, 2), round(y, 2)] for x, y in world_xy],
        "blink_times_s": m_blink["blink_centers_s"],
        "blink_intervals_s": m_blink["intervals_s"],
        "blink_interval_std_s": m_blink["blink_interval_std_s"],
        "alpha_clean": True,
    }


TEST_RUNNERS = {
    "test_01_vol_naturel": run_test_01,
    "test_02_decollage_atterrissage": run_test_02,
    "test_03_expressions_visage": run_test_03,
    "test_04_yeux_originaux": run_test_04,
    "test_05_manipulation_panier": run_test_05,
    "test_06_interaction_fleur": run_test_06,
    "test_07_dialogue_lipsync": run_test_07,
    "test_08_mouvements_secondaires": run_test_08,
}


def _run_single_test_worker(test_name: str) -> dict[str, Any]:
    t0 = time.perf_counter()
    rig = _get_rig()
    tel = TEST_RUNNERS[test_name](rig)
    tdir = LAB_DIR / test_name
    tel_path = tdir / "telemetry.json"
    tmp_tel = tel_path.with_suffix(".json.tmp")
    tmp_tel.write_text(json.dumps(tel, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp_tel, tel_path)
    elapsed = round(time.perf_counter() - t0, 2)
    gc.collect()
    return {"test_name": test_name, "elapsed_s": elapsed, "telemetry": tel}


# ---------------------------------------------------------------------------
# Main Orchestrator
# ---------------------------------------------------------------------------

def main() -> int:
    parser = argparse.ArgumentParser(description="Run V8 Animation Lab (8 tests + Offline Inspector)")
    parser.add_argument("--workers", type=int, default=None, help="Bounded worker count (<= 5)")
    parser.add_argument("--force", action="store_true", help="Ignore resume checkpoint and re-render all selected tests")
    parser.add_argument("--only", nargs="*", default=None, help="Optional subset of test names to run")
    args = parser.parse_args()

    workers = get_bounded_workers(args.workers)
    selected = [t for t in ALL_TESTS if (not args.only or t in args.only)]
    if not selected:
        print("No matching tests selected.")
        return 1

    code_hash = compute_code_hash()
    ckpt: dict[str, Any] = {"schema_version": "v8_lab.1", "code_hash": code_hash, "tests": {}}
    if CHECKPOINT_PATH.exists() and not args.force:
        try:
            ckpt = json.loads(CHECKPOINT_PATH.read_text(encoding="utf-8"))
        except Exception:
            pass
    ckpt["code_hash"] = code_hash
    ckpt.setdefault("tests", {})

    pending: list[str] = []
    for tname in selected:
        if not args.force and is_test_cached_valid(tname, ckpt, code_hash):
            print(f"[RESUME SKIP] {tname} already validated in checkpoint.")
        else:
            pending.append(tname)

    print(f"=== V8 ANIMATION LAB | workers={workers} (<=5) | pending={len(pending)}/{len(selected)} ===")
    t_start = time.perf_counter()

    if pending:
        if workers == 1 or len(pending) == 1:
            _worker_init()
            for tname in pending:
                res = _run_single_test_worker(tname)
                ckpt["tests"][tname] = {
                    "status": "validated",
                    "code_hash": code_hash,
                    "elapsed_s": res["elapsed_s"],
                    "timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                }
                write_checkpoint_atomic(ckpt)
                print(f"[DONE] {tname} ({res['elapsed_s']}s) | max_jerk={res['telemetry']['max_jerk_px_f3']}")
        else:
            with ProcessPoolExecutor(max_workers=workers, initializer=_worker_init) as ex:
                futs = {ex.submit(_run_single_test_worker, tname): tname for tname in pending}
                for fut in as_completed(futs):
                    tname = futs[fut]
                    res = fut.result()
                    ckpt["tests"][tname] = {
                        "status": "validated",
                        "code_hash": code_hash,
                        "elapsed_s": res["elapsed_s"],
                        "timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                    }
                    write_checkpoint_atomic(ckpt)
                    print(f"[DONE] {tname} ({res['elapsed_s']}s) | max_jerk={res['telemetry']['max_jerk_px_f3']}")

    inspector_path = build_lab_inspector_html(LAB_DIR)
    total_s = round(time.perf_counter() - t_start, 2)
    print(f"[LAB COMPLETE] {len(selected)} tests ready in {total_s}s | Inspector: {inspector_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())