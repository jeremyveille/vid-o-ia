"""
render_pilote_coquelicots.py — Flagship 7-Shot Cinematic Pilot (18.0s, 1080p30 CFR)
Scenes 07–08: Découverte du Champ de Coquelicots & Rencontre

Implements ALL 7 shots requested in Mission Section 11:
  Plan 1 — Approche      (0.00–2.40s) : Golden hills wide shot, Lili soaring G->D, river shimmer
  Plan 2 — Révélation    (2.40–5.00s) : Poppy sea opens, slow crane descent, drifting foreground petals
  Plan 3 — Réaction      (5.00–7.40s) : Macro bokeh close-up of canonical Lili slowing down in wonder
  Plan 4 — Immersion     (7.40–10.20s): Camera drops low between giant swaying blurred poppy silhouettes (7 layers!)
  Plan 5 — Rencontre     (10.20–13.20s): Lili meets giant poppy (pixel-locked lip-sync) + Qwen3-TTS 1.7B voice!
  Plan 6 — Butinage      (13.20–15.60s): Delicate hovering/pollination + radiant golden pollen rain burst
  Plan 7 — Contemplation (15.60–18.00s): Wide poetic landscape, Lili takes off toward horizon, held breathing room

Audio:
  - REAL Qwen3-TTS 1.7B VoiceDesign French line (02_lili_coquelicots_emerveillement_qwen3_vd.wav, 2.78s)
  - Orchestral meadow music bed (bgm_meadow.mp3) with dynamic gentle swell & dip around voice
  - Spring wind breeze (sfx_breeze.mp3), delicate bee flight hum (sfx_buzz.mp3)
  - Synthesized celesta/harp wonder chimes (Plan 2 reveal + Plan 6 golden pollen burst)
  - True-peak limiter (alimiter=limit=0.88:level=false -> peak <= -1.1 dB)

Supports --variant v1 (initial pilot) and --variant v2 (post-inspection artistic polish).
"""
from __future__ import annotations

import argparse
import json
import math
import shutil
import subprocess
import sys
import wave
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[3]  # abeille-voyageuse/
REPO = ROOT.parent
OUT_DIR = Path(__file__).resolve().parent
RENDERS_DIR = OUT_DIR / "renders"
VAL_DIR = OUT_DIR / "validation"
TMP_DIR = OUT_DIR / "_tmp"
for d in (RENDERS_DIR, VAL_DIR, TMP_DIR):
    d.mkdir(parents=True, exist_ok=True)

sys.path.insert(0, str(ROOT / "ghibli_film" / "scripts"))
import render_ghibli_film as v2
import render_ghibli_film_v3 as v3

sys.path.insert(0, str(ROOT / "scripts"))
import render_full_film_2d as base2d

W, H, FPS = 1920, 1080, 30
DUR = 18.0
N_FRAMES = int(round(DUR * FPS))  # 540 frames exact

# Shot boundaries (seconds)
SHOTS = [
    ("01_approche", 0.00, 2.40),
    ("02_revelation", 2.40, 5.00),
    ("03_reaction", 5.00, 7.40),
    ("04_immersion", 7.40, 10.20),
    ("05_rencontre", 10.20, 13.20),
    ("06_butinage", 13.20, 15.60),
    ("07_contemplation", 15.60, 18.00),
]

QWEN_LINE = REPO / "tts-audio-suite-studio" / "outputs_abeille_voyageuse" / "02_lili_coquelicots_emerveillement_qwen3_vd.wav"
VOICE_START = 10.28  # Lands cleanly inside Plan 5 (10.20..13.20s), ends at 13.06s


def compute_rms_lipsync(wav_path: Path, fps: int = 30) -> list[float]:
    with wave.open(str(wav_path), "rb") as wf:
        sr = wf.getframerate()
        ch = wf.getnchannels()
        nf = wf.getnframes()
        raw = wf.readframes(nf)
    arr = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    if ch == 2:
        arr = arr.reshape(-1, 2).mean(axis=1)
    hop = max(1, sr // fps)
    env = [float(np.sqrt(np.mean(arr[i : i + hop] ** 2))) for i in range(0, len(arr) - hop, hop)]
    mx = max(env) if env else 1.0
    return [min(1.0, e / (mx * 0.62)) for e in env]


def build_pilot_audio(out_wav: Path, variant: str = "v1") -> None:
    chime_reveal = TMP_DIR / "sfx_chime_reveal.wav"
    chime_pollen = TMP_DIR / "sfx_chime_pollen.wav"
    v3.synthesize_wonder_chime(chime_reveal, [
        (0.00, 523.25, 0.16), (0.18, 659.25, 0.18), (0.36, 783.99, 0.20),
        (0.58, 1046.50, 0.22), (0.85, 1318.51, 0.16),
    ], dur=3.0)
    v3.synthesize_wonder_chime(chime_pollen, [
        (0.00, 783.99, 0.15), (0.11, 987.77, 0.16), (0.22, 1174.66, 0.18),
        (0.35, 1567.98, 0.21), (0.50, 1975.53, 0.17), (0.68, 2349.32, 0.14),
    ], dur=2.6)

    audio_dir = ROOT / "assets" / "audio"
    bgm = audio_dir / "bgm_meadow.mp3"
    buzz = audio_dir / "sfx_buzz.mp3"
    breeze = audio_dir / "sfx_breeze.mp3"

    voice_ms = int(round(VOICE_START * 1000))
    # Dynamic gentle BGM curve: dips smoothly under Lili's French line (10.0–13.3s), blooms at reveal (2.4–5.0) & contemplation (15.0–17.5)
    if variant == "v3":
        # Smooth, linear-safe theatrical mix (NO single-pass loudnorm pumping!)
        bgm_expr = "1.15*(1-0.46*between(t,9.95,13.35))"
        vo_gain = "1.55"
        breeze_gain = "0.28"
        buzz_gain = "0.24"
        chime_gain = "0.52"
        mix_wav_pre = TMP_DIR / "pilote_coquelicots_v3_pre.wav"
        filter_parts = [
            f"[0:a]aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,"
            f"atrim=0:{DUR:.3f},lowpass=f=10000,afade=t=in:st=0:d=0.55,afade=t=out:st={DUR-1.25:.3f}:d=1.25,"
            f"volume='{bgm_expr}':eval=frame[bgm]",
            f"[1:a]aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,"
            f"adelay={voice_ms}|{voice_ms},highpass=f=85,"
            f"acompressor=threshold=-20dB:ratio=2.4:attack=12:release=140:makeup=1.0,"
            f"volume={vo_gain}[vo]",
            f"[2:a]aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,"
            f"atrim=0:{DUR:.3f},lowpass=f=3600,afade=t=in:st=0:d=0.7,afade=t=out:st={DUR-1.25:.3f}:d=1.25,volume={breeze_gain}[breeze]",
            f"[3:a]aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,"
            f"adelay=300|300,volume={buzz_gain}[buzz1]",
            f"[4:a]aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,"
            f"adelay=7500|7500,volume={buzz_gain}[buzz2]",
            f"[5:a]aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,"
            f"adelay=2550|2550,volume={chime_gain}[ch1]",
            f"[6:a]aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,"
            f"adelay=13350|13350,volume={chime_gain}[ch2]",
            "[bgm][vo][breeze][buzz1][buzz2][ch1][ch2]amix=inputs=7:duration=first:dropout_transition=1.0:normalize=0,"
            "acompressor=threshold=-16dB:ratio=2.0:attack=20:release=220:makeup=1.0,"
            "alimiter=limit=0.87:level=false[aout]",
        ]
        subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error",
                "-stream_loop", "-1", "-ss", "12.0", "-i", str(bgm),
                "-i", str(QWEN_LINE),
                "-stream_loop", "-1", "-i", str(breeze),
                "-i", str(buzz),
                "-i", str(buzz),
                "-i", str(chime_reveal),
                "-i", str(chime_pollen),
                "-filter_complex", ";".join(filter_parts),
                "-map", "[aout]",
                "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le",
                "-t", f"{DUR:.3f}",
                str(mix_wav_pre),
            ],
            check=True,
        )
        # True 2-pass LINEAR loudnorm (exact constant gain, zero pumping/drop!)
        meas = subprocess.run(
            ["ffmpeg", "-hide_banner", "-i", str(mix_wav_pre),
             "-af", "loudnorm=I=-16.0:TP=-1.2:LRA=11:print_format=json",
             "-f", "null", "NUL"],
            capture_output=True, text=True, check=True,
        ).stderr
        jtxt = meas[meas.rfind("{"):meas.rfind("}") + 1]
        m = json.loads(jtxt)
        ln_af = (
            f"loudnorm=I=-16.0:TP=-1.2:LRA=11:linear=true:"
            f"measured_I={m['input_i']}:measured_TP={m['input_tp']}:"
            f"measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}:"
            f"offset={m['target_offset']},alimiter=limit=0.87:level=false"
        )
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-i", str(mix_wav_pre),
             "-af", ln_af, "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le",
             "-t", f"{DUR:.3f}", str(out_wav)],
            check=True,
        )
        return
    elif variant == "v2":
        bgm_expr = "0.42*(1-0.52*between(t,9.9,13.35))"
        vo_gain = "3.40"
        breeze_gain = "0.24"
        buzz_gain = "0.22"
        chime_gain = "0.42"
        final_af = "loudnorm=I=-15.8:TP=-1.2:LRA=9,alimiter=limit=0.87:level=false"
    else:
        bgm_expr = "0.19"
        vo_gain = "1.35"
        breeze_gain = "0.14"
        buzz_gain = "0.13"
        chime_gain = "0.22"
        final_af = "alimiter=limit=0.88:level=false"

    filter_parts = [
        f"[0:a]aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,"
        f"atrim=0:{DUR:.3f},lowpass=f=9500,afade=t=in:st=0:d=0.6,afade=t=out:st={DUR-1.2:.3f}:d=1.2,"
        f"volume='{bgm_expr}':eval=frame[bgm]",
        f"[1:a]aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,"
        f"adelay={voice_ms}|{voice_ms},highpass=f=85,volume={vo_gain}[vo]",
        f"[2:a]aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,"
        f"atrim=0:{DUR:.3f},lowpass=f=3600,afade=t=in:st=0:d=0.7,afade=t=out:st={DUR-1.2:.3f}:d=1.2,volume={breeze_gain}[breeze]",
        f"[3:a]aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,"
        f"adelay=300|300,volume={buzz_gain}[buzz1]",
        f"[4:a]aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,"
        f"adelay=7500|7500,volume={buzz_gain}[buzz2]",
        f"[5:a]aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,"
        f"adelay=2550|2550,volume={chime_gain}[ch1]",
        f"[6:a]aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,"
        f"adelay=13350|13350,volume={chime_gain}[ch2]",
        f"[bgm][vo][breeze][buzz1][buzz2][ch1][ch2]amix=inputs=7:duration=first:dropout_transition=1.0:normalize=0,"
        f"{final_af}[aout]",
    ]
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-stream_loop", "-1", "-ss", "12.0", "-i", str(bgm),
            "-i", str(QWEN_LINE),
            "-stream_loop", "-1", "-i", str(breeze),
            "-i", str(buzz),
            "-i", str(buzz),
            "-i", str(chime_reveal),
            "-i", str(chime_pollen),
            "-filter_complex", ";".join(filter_parts),
            "-map", "[aout]",
            "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le",
            "-t", f"{DUR:.3f}",
            str(out_wav),
        ],
        check=True,
    )


def build_foreground_poppy_sprite(size: int = 440, tint: tuple[float, float, float] = (0.88, 0.22, 0.16), blur: float = 11.0) -> np.ndarray:
    """Painterly translucent blurred foreground poppy silhouette for genuine 7-layer multiplane immersion."""
    canvas = np.zeros((size, size, 4), dtype=np.float32)
    cx, cy = size // 2, int(size * 0.44)
    # Soft dark green stem swaying downward
    stem_pts = np.array([[cx, cy + 20], [cx - 10, int(size * 0.72)], [cx + 8, size]], dtype=np.int32)
    cv2.polylines(canvas, [stem_pts], False, (0.20, 0.38, 0.16, 0.90), thickness=max(6, size // 28), lineType=cv2.LINE_AA)
    # 5 overlapping translucent crimson petals
    for k in range(5):
        ang = k * (2.0 * math.pi / 5.0) - math.pi / 2.0
        px = int(cx + math.cos(ang) * size * 0.18)
        py = int(cy + math.sin(ang) * size * 0.14)
        shade = 0.85 + 0.18 * math.sin(k * 1.9)
        col = (min(1.0, tint[0] * shade), min(1.0, tint[1] * shade), min(1.0, tint[2] * shade), 0.86)
        cv2.ellipse(canvas, (px, py), (int(size * 0.21), int(size * 0.16)), math.degrees(ang), 0, 360, col, -1, cv2.LINE_AA)
    # Warm sunlit center rim + dark seed core
    cv2.circle(canvas, (cx, cy), int(size * 0.08), (0.18, 0.10, 0.08, 0.92), -1, cv2.LINE_AA)
    cv2.circle(canvas, (cx - 4, cy - 4), int(size * 0.045), (0.98, 0.78, 0.32, 0.55), -1, cv2.LINE_AA)
    # Bokeh optical blur for foreground depth-of-field
    rgb = cv2.GaussianBlur(canvas[:, :, :3], (0, 0), blur)
    alpha = cv2.GaussianBlur(canvas[:, :, 3], (0, 0), blur)
    return np.concatenate([rgb, alpha[:, :, None]], axis=2)


def gentle_unsharp(rgb: np.ndarray, amount: float = 0.28, sigma: float = 1.2) -> np.ndarray:
    blur = cv2.GaussianBlur(rgb, (0, 0), sigma)
    return np.clip(rgb + (rgb - blur) * amount, 0.0, 1.0)


def balance_exposure_sat(rgb: np.ndarray, luma_gain: float = 1.06, lift: float = 0.015, sat_scale: float = 0.90) -> np.ndarray:
    u8 = np.clip(rgb * 255.0, 0, 255).astype(np.uint8)
    hsv = cv2.cvtColor(u8, cv2.COLOR_RGB2HSV).astype(np.float32)
    hsv[:, :, 1] = np.clip(hsv[:, :, 1] * sat_scale, 0.0, 255.0)
    hsv[:, :, 2] = np.clip(hsv[:, :, 2] * luma_gain + lift * 255.0, 0.0, 255.0)
    out = cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2RGB).astype(np.float32) / 255.0
    return out


def extract_painterly_fg_poppy(bg_rgb: np.ndarray, box_norm: tuple[float, float, float, float], blur: float = 10.5) -> np.ndarray:
    """Extract a REAL painted Studio Ghibli poppy cluster from the plate itself with feathered radial alpha + optical bokeh!"""
    x0, y0, x1, y1 = int(box_norm[0] * W), int(box_norm[1] * H), int(box_norm[2] * W), int(box_norm[3] * H)
    patch = bg_rgb[y0:y1, x0:x1].copy()
    ph, pw = patch.shape[:2]
    # Red dominance mask so only the gorgeous painted poppy petals float in foreground!
    r, g, b = patch[:, :, 0], patch[:, :, 1], patch[:, :, 2]
    red_score = np.clip((r - np.maximum(g, b) - 0.14) / 0.25, 0.0, 1.0)
    yy, xx = np.mgrid[0:ph, 0:pw].astype(np.float32)
    ell = 1.0 - (((xx - pw * 0.5) / (pw * 0.44)) ** 2 + ((yy - ph * 0.5) / (ph * 0.44)) ** 2)
    ell_mask = np.clip(ell * 2.2, 0.0, 1.0)
    alpha = cv2.GaussianBlur(red_score * ell_mask, (0, 0), 5.0)
    # Soft backlit crimson glow + optical foreground blur
    rgb_b = cv2.GaussianBlur(np.clip(patch * 1.08 + np.array([0.06, 0.01, 0.0], dtype=np.float32), 0.0, 1.0), (0, 0), blur)
    alpha_b = cv2.GaussianBlur(alpha, (0, 0), blur * 0.85) * 0.88
    return np.concatenate([rgb_b, alpha_b[:, :, None]], axis=2)


def draw_golden_pollen_burst(frame: np.ndarray, t: float, t0: float, cx: float, cy: float, count: int = 58, seed: int = 707) -> None:
    """Luminous rising swirl of golden pollen particles with delicate bokeh halos (Plan 6 magic)."""
    if t < t0:
        return
    dt = t - t0
    rng = np.random.default_rng(seed)
    for i in range(count):
        ang = rng.uniform(-math.pi * 0.94, -math.pi * 0.06) + 0.42 * math.sin(dt * 1.8 + i)
        spd = rng.uniform(60.0, 235.0)
        delay = rng.uniform(0.0, 0.78)
        age = dt - delay
        if age <= 0.0 or age > 2.3:
            continue
        fade = math.sin(min(1.0, age / 2.3) * math.pi)
        px = cx + math.cos(ang) * spd * age + 28.0 * math.sin(age * 3.1 + i * 0.7)
        py = cy + math.sin(ang) * spd * age * 0.72 + 16.0 * age * age - 48.0 * age
        rad = rng.uniform(3.5, 11.0)
        ix, iy = int(px), int(py)
        rg = int(rad * 3.0)
        x0, y0 = max(0, ix - rg), max(0, iy - rg)
        x1, y1 = min(W, ix + rg + 1), min(H, iy + rg + 1)
        if x1 <= x0 or y1 <= y0:
            continue
        yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
        d2 = (xx - px) ** 2 + (yy - py) ** 2
        glow = np.exp(-d2 / (rad * rad * 1.6)) * 0.65 + np.exp(-d2 / (max(1.0, rad * 0.35) ** 2)) * 0.92
        col = np.array([1.0, 0.92, 0.48], dtype=np.float32)
        frame[y0:y1, x0:x1] = np.clip(frame[y0:y1, x0:x1] + (glow * fade * 0.85)[:, :, None] * col, 0.0, 1.0)


def apply_cross_dissolve(prev_frame: np.ndarray | None, cur_frame: np.ndarray, t_in_shot: float, dur: float = 0.28) -> np.ndarray:
    if prev_frame is None or t_in_shot >= dur:
        return cur_frame
    w = v2.smoothstep(0.0, dur, t_in_shot)
    return prev_frame * (1.0 - w) + cur_frame * w


def extract_contact_sheet(mp4_path: Path, out_jpg: Path, label: str) -> None:
    cap = cv2.VideoCapture(str(mp4_path))
    samples = []
    for name, s0, s1 in SHOTS:
        for frac, tag in [(0.30, "A"), (0.76, "B")]:
            ts = s0 + (s1 - s0) * frac
            fi = min(N_FRAMES - 1, int(round(ts * FPS)))
            cap.set(cv2.CAP_PROP_POS_FRAMES, fi)
            ok, bgr = cap.read()
            if ok:
                rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
                samples.append((f"{name} ({ts:.2f}s)", rgb))
    cap.release()

    cols = 2
    rows = len(SHOTS)
    tw, th = 640, 360
    sheet = Image.new("RGB", (cols * tw + 30, rows * th + 90), (20, 18, 16))
    draw = ImageDraw.Draw(sheet)
    try:
        fnt_h = ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", 30)
        fnt_l = ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", 18)
    except Exception:
        fnt_h = fnt_l = ImageFont.load_default()
    draw.text((22, 20), f"PILOTE 7 PLANS — DÉCOUVERTE DES COQUELICOTS ({label})", font=fnt_h, fill=(255, 240, 200))
    for i, (cap_lbl, rgb) in enumerate(samples):
        c, r = i % cols, i // cols
        x0 = 15 + c * tw
        y0 = 72 + r * th
        im = Image.fromarray(rgb).resize((tw - 10, th - 10), Image.Resampling.LANCZOS)
        sheet.paste(im, (x0 + 5, y0 + 5))
        draw.rectangle([x0 + 10, y0 + 10, x0 + 300, y0 + 38], fill=(0, 0, 0))
        draw.text((x0 + 18, y0 + 14), cap_lbl, font=fnt_l, fill=(255, 245, 214))
    sheet.save(out_jpg, quality=92)


def run_qa(mp4_path: Path, variant: str) -> dict:
    probe = json.loads(subprocess.check_output([
        "ffprobe", "-v", "error", "-print_format", "json",
        "-show_format", "-show_streams", str(mp4_path),
    ], text=True))
    v_stream = next(s for s in probe["streams"] if s["codec_type"] == "video")
    a_stream = next(s for s in probe["streams"] if s["codec_type"] == "audio")

    # Audio loudness
    vol_out = subprocess.run(
        ["ffmpeg", "-i", str(mp4_path), "-af", "volumedetect", "-f", "null", "NUL"],
        capture_output=True, text=True,
    ).stderr
    mean_db = max_db = None
    for line in vol_out.splitlines():
        if "mean_volume:" in line:
            mean_db = float(line.split("mean_volume:")[1].split("dB")[0].strip())
        if "max_volume:" in line:
            max_db = float(line.split("max_volume:")[1].split("dB")[0].strip())

    # Frame-by-frame analysis (blacks, duplicates, flashes, mean luma per shot)
    cap = cv2.VideoCapture(str(mp4_path))
    prev = None
    black_mid = 0
    dups = 0
    flashes = 0
    shot_luma: dict[str, list[float]] = {s[0]: [] for s in SHOTS}
    total = 0
    while True:
        ok, bgr = cap.read()
        if not ok:
            break
        gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY).astype(np.float32) / 255.0
        luma = float(gray.mean())
        t = total / float(FPS)
        for sname, s0, s1 in SHOTS:
            if s0 <= t < s1:
                shot_luma[sname].append(luma)
                break
        if 0.6 < t < DUR - 0.6 and luma < 0.03:
            black_mid += 1
        if prev is not None:
            diff = float(np.abs(gray - prev).mean()) * 255.0
            if diff < 0.08:
                dups += 1
            if diff > 42.0 and not any(abs(t - s0) < 0.12 for _, s0, _ in SHOTS):
                flashes += 1
        prev = gray
        total += 1
    cap.release()

    report = {
        "variant": variant,
        "file": str(mp4_path),
        "size_mb": round(mp4_path.stat().st_size / 1e6, 2),
        "width": int(v_stream["width"]),
        "height": int(v_stream["height"]),
        "r_frame_rate": v_stream["r_frame_rate"],
        "pix_fmt": v_stream["pix_fmt"],
        "nb_frames": total,
        "duration_s": round(float(probe["format"]["duration"]), 3),
        "audio_sr": int(a_stream["sample_rate"]),
        "audio_ch": int(a_stream["channels"]),
        "mean_volume_db": mean_db,
        "max_volume_db": max_db,
        "mid_black_frames": black_mid,
        "duplicate_frame_pct": round(100.0 * dups / max(1, total - 1), 2),
        "unexpected_flashes": flashes,
        "shot_mean_luma": {k: round(float(np.mean(v)), 3) for k, v in shot_luma.items() if v},
    }
    (VAL_DIR / f"qa_pilote_{variant}.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return report


def render_pilot(variant: str = "v1") -> Path:
    print(f"\n=== RENDERING PILOTE COQUELICOTS [{variant.upper()}] ({DUR:.1f}s, {N_FRAMES}f, 1080p30 CFR) ===", flush=True)
    actors = v2.load_all_actors()
    bg_hills, dp_hills = v2.load_ghibli_plate("ghibli_bg_02", ROOT / "assets" / "bgs" / "bg_02.jpg")
    # Gentle warm exposure lift on hills (matches golden poppy world)
    bg_hills = np.clip(bg_hills * np.array([1.07, 1.055, 1.02], dtype=np.float32) + 0.015, 0.0, 1.0)
    river_mask = v3.detect_water_mask(bg_hills, kind="river")

    bg_pop_closed, dp_pop = v2.load_ghibli_plate("ghibli_bg_03", ROOT / "assets" / "bgs" / "bg_03.jpg")
    bg_pop_closed, bg_pop_talk = base2d.build_bg_lipsync_pair(
        "pilot_coquelicots_ch03",
        ROOT / "ghibli_film" / "keyframes" / "ghibli_bg_03.png",
        ROOT / "ghibli_film" / "keyframes" / "ghibli_bg_03_open.png",
        roi_norm=(0.20, 0.48, 0.72, 0.88),
        max_components=4,
    )
    # Distinct horizon sunset rainbow poppy vista for Plan 7 Contemplation in V2/V3!
    bg_horizon, dp_horizon = v2.load_ghibli_plate("ghibli_bg_08", ROOT / "assets" / "bgs" / "bg_08.jpg")
    # Distinct close-up crop of right-side poppy ocean (NO repeated giant faces!) for Plan 4 Immersion!
    bg_ocean = cv2.resize(bg_pop_closed[int(H * 0.14):int(H * 0.88), int(W * 0.30):int(W * 0.98)], (W, H), interpolation=cv2.INTER_CUBIC)
    dp_ocean = cv2.resize(dp_pop[int(H * 0.14):int(H * 0.88), int(W * 0.30):int(W * 0.98)], (W, H), interpolation=cv2.INTER_CUBIC)
    # Tight macro crop centered on giant sunlit poppy for Plan 6 Butinage!
    bg_butinage = cv2.resize(bg_pop_closed[int(H * 0.24):int(H * 0.98), int(W * 0.18):int(W * 0.78)], (W, H), interpolation=cv2.INTER_CUBIC)
    dp_butinage = cv2.resize(dp_pop[int(H * 0.24):int(H * 0.98), int(W * 0.18):int(W * 0.78)], (W, H), interpolation=cv2.INTER_CUBIC)

    if variant == "v3":
        # Fix 2 & 3: crisp detail lift on Plan 4 & 7 + exposure/saturation harmony on Plan 6!
        bg_ocean = gentle_unsharp(bg_ocean, amount=0.38, sigma=1.3)
        bg_horizon = gentle_unsharp(bg_horizon, amount=0.35, sigma=1.2)
        bg_butinage = balance_exposure_sat(bg_butinage, luma_gain=1.08, lift=0.022, sat_scale=0.86)

    bokeh_pop = base2d.make_bokeh_bg(
        bg_pop_closed, crop_norm=(0.12, 0.14, 0.88, 0.88), blur_sigma=12.5 if variant in ("v2", "v3") else 9.0,
        warm_sun=(0.17, 0.12, 0.04),
    )

    # Genuine painterly foreground depth layers extracted from the real painted Ghibli poppy plate!
    if variant in ("v2", "v3"):
        fg_poppy_l = extract_painterly_fg_poppy(bg_pop_closed, (0.04, 0.45, 0.32, 0.95), blur=12.0)
        fg_poppy_r = extract_painterly_fg_poppy(bg_pop_closed, (0.64, 0.48, 0.98, 0.98), blur=10.0)
        fg_poppy_m = extract_painterly_fg_poppy(bg_pop_closed, (0.36, 0.44, 0.62, 0.90), blur=7.5)
    else:
        fg_poppy_l = build_foreground_poppy_sprite(500, (0.90, 0.21, 0.15), blur=12.5)
        fg_poppy_r = build_foreground_poppy_sprite(430, (0.86, 0.18, 0.14), blur=9.5)
        fg_poppy_m = build_foreground_poppy_sprite(340, (0.94, 0.26, 0.18), blur=7.5)

    # Audio + exact 30fps RMS lip-sync envelope for Qwen3-TTS line
    mix_wav = TMP_DIR / f"pilote_coquelicots_{variant}.wav"
    build_pilot_audio(mix_wav, variant=variant)
    vo_env = compute_rms_lipsync(QWEN_LINE, FPS)

    out_mp4 = RENDERS_DIR / f"pilote_coquelicots_{variant}.mp4"
    tmp_mp4 = TMP_DIR / f"pilote_coquelicots_{variant}_tmp.mp4"
    proc = v3.open_ffmpeg_30fps(tmp_mp4, mix_wav)

    trail: list[tuple[float, float, float]] = []
    last_shot = -1
    prev_shot_tail: np.ndarray | None = None
    last_frame: np.ndarray | None = None

    for fi in range(N_FRAMES):
        t = fi / float(FPS)
        t_cel = v3.quant_cel(fi, 2)

        # Determine current shot
        shot_idx = 0
        for idx, (_, s0, s1) in enumerate(SHOTS):
            if s0 <= t < s1 or (idx == len(SHOTS) - 1 and t >= s0):
                shot_idx = idx
                break
        sname, s0, s1 = SHOTS[shot_idx]
        t_in = t - s0
        u = max(0.0, min(1.0, t_in / max(1e-4, s1 - s0)))

        if shot_idx != last_shot:
            prev_shot_tail = last_frame.copy() if last_frame is not None else None
            trail.clear()
            last_shot = shot_idx

        # Compute Lili lip-sync from REAL Qwen3-TTS audio!
        vo_fi = int(round((t - VOICE_START) * FPS))
        lili_mouth = vo_env[vo_fi] if 0 <= vo_fi < len(vo_env) else 0.0
        # Subtle poppy giggle/response between 10.65s–12.9s synced organically to Lili's wonder
        poppy_open = 1.0 if (10.55 <= t <= 12.95 and math.sin((t - 10.55) * 6.5) > 0.25) else 0.0

        is_v2p = variant in ("v2", "v3")

        # ---- PLAN 1 : APPROCHE (0.00–2.40s) ----
        if shot_idx == 0:
            frame = v2.multiplane_camera_frame(bg_hills, dp_hills, t, pan_x=-38.0 + u * 78.0, pan_y=10.0 - 12.0 * u, zoom=1.03 + 0.045 * u, breeze_amp=0.55)
            v3.add_water_shimmer(frame, river_mask, t, warm=False)
            v2.draw_sunbeams(frame, t, origin_x=0.80, strength=0.14)
            if is_v2p:
                wps = [(s0, 420.0, 455.0), (s0 + 0.85, 790.0, 390.0), (s0 + 1.6, 1180.0, 445.0), (s1, 1580.0, 370.0)]
            else:
                wps = [(s0, 260.0, 560.0), (s0 + 0.9, 690.0, 445.0), (s0 + 1.6, 1060.0, 490.0), (s1, 1480.0, 390.0)]
            lx, ly, vx, vy = v2.eval_flight_spline(wps, t)
            ly += 14.0 * math.sin(t * 4.4)
            if fi % 2 == 0:
                trail.append((lx - 55.0, ly + 22.0, t))
            v2.draw_pollen_slipstream(frame, trail, t)
            v2.composite_animated_lili(frame, actors["lili_fly"], 0.0, t, t_cel, lx, ly, 305.0 if is_v2p else 310.0, v2.bee_pitch_from_velocity(vx, vy, t), facing=1.0, wing_hz=14.5)
            v2.draw_particles_24fps(frame, t, kind="pollen", count=30, seed=710)
            frame = v2.apply_ghibli_film_grade(frame, fi, mood="spring")

        # ---- PLAN 2 : RÉVÉLATION (2.40–5.00s) ----
        elif shot_idx == 1:
            ue = v2.smootherstep(u)
            frame = v2.multiplane_camera_frame(bg_pop_closed, dp_pop, t, pan_x=34.0 - ue * 68.0, pan_y=-28.0 + ue * 38.0, zoom=1.02 + 0.06 * ue, breeze_amp=0.85)
            v2.draw_sunbeams(frame, t, origin_x=0.18, strength=0.18 if is_v2p else 0.14)
            wps = [(s0, 210.0, 375.0), (s0 + 1.3, 620.0, 330.0), (s1, 1020.0, 395.0)]
            lx, ly, vx, vy = v2.eval_flight_spline(wps, t)
            ly += 10.0 * math.sin(t * 4.0)
            if fi % 2 == 0:
                trail.append((lx - 38.0, ly + 15.0, t))
            v2.draw_pollen_slipstream(frame, trail, t)
            v2.composite_animated_lili(frame, actors["lili_fly"], 0.0, t, t_cel, lx, ly, 215.0 if is_v2p else 235.0, v2.bee_pitch_from_velocity(vx, vy, t), facing=1.0, wing_hz=14.0)
            v2.draw_particles_24fps(frame, t, kind="petals", count=38 if is_v2p else 22, seed=720)
            v2.draw_particles_24fps(frame, t, kind="pollen", count=30, seed=721)
            sway = 14.0 * math.sin(t * 2.2)
            base2d.composite_sprite(frame, fg_poppy_l, 165.0 - ue * 140.0 + sway, H - 90.0, 490.0, -5.0 + 3.0 * math.sin(t * 1.9))
            base2d.composite_sprite(frame, fg_poppy_r, W - 125.0 - ue * 115.0 - sway, H - 75.0, 440.0, 6.0 + 3.0 * math.cos(t * 1.8))
            frame = v2.apply_ghibli_film_grade(frame, fi, mood="poppy")

        # ---- PLAN 3 : RÉACTION (5.00–7.40s) ----
        elif shot_idx == 2:
            ue = v2.smootherstep(u)
            frame = base2d.camera_transform(bokeh_pop, scale=1.02 + 0.05 * ue, pan_x=(ue - 0.5) * 18.0, pan_y=-6.0 * ue)
            v2.draw_sunbeams(frame, t, origin_x=0.14, strength=0.16)
            lx = W * 0.50 + 18.0 * (1.0 - ue) * (-1.0) + 8.0 * math.sin(t * 1.4)
            ly = H * 0.53 + 12.0 * math.sin(t * 2.1)
            awe_mouth = 0.55 if (0.50 <= t_in <= 1.85) else 0.0
            ang = 4.0 * math.sin(t_in * 1.3) - 2.0 * ue
            wing_hz = 13.0 - 3.5 * ue
            v2.composite_animated_lili(
                frame, actors["lili_pollen"], awe_mouth, t, t_cel, lx, ly, 730.0 if is_v2p else 655.0, ang,
                facing=1.0, wing_hz=wing_hz, blink_period=2.8,
            )
            if is_v2p:
                draw_golden_pollen_burst(frame, t, s0 + 0.35, lx + 120.0, ly - 155.0, count=22, seed=733)
            v2.draw_particles_24fps(frame, t, kind="petals", count=18, seed=730)
            v2.draw_particles_24fps(frame, t, kind="pollen", count=34, seed=731)
            frame = v2.apply_ghibli_film_grade(frame, fi, mood="poppy")

        # ---- PLAN 4 : IMMERSION (7.40–10.20s) ----
        elif shot_idx == 3:
            ue = v2.smootherstep(u)
            if is_v2p:
                frame = v2.multiplane_camera_frame(bg_ocean, dp_ocean, t, pan_x=-52.0 + ue * 104.0, pan_y=12.0 - 8.0 * ue, zoom=1.05 + 0.05 * ue, breeze_amp=1.05)
            else:
                frame = v2.multiplane_camera_frame(bg_pop_closed, dp_pop, t, pan_x=-46.0 + ue * 92.0, pan_y=18.0 - 12.0 * ue, zoom=1.10 + 0.04 * ue, breeze_amp=1.0)
            v2.draw_sunbeams(frame, t, origin_x=0.22, strength=0.17)
            wps = [(s0, 260.0, 560.0), (s0 + 0.9, 690.0, 405.0), (s0 + 1.8, 1110.0, 585.0), (s1, 1500.0, 435.0)]
            lx, ly, vx, vy = v2.eval_flight_spline(wps, t)
            ly += 16.0 * math.sin(t * 3.8)
            if fi % 2 == 0:
                trail.append((lx - 58.0, ly + 25.0, t))
            v2.draw_pollen_slipstream(frame, trail, t)
            if variant == "v3":
                # Keep central smiling poppy unobstructed (shift blurred mid/foreground petals cleaner toward edges!)
                base2d.composite_sprite(frame, fg_poppy_m, 1160.0 - ue * 260.0 + 12.0 * math.sin(t * 2.5), H - 135.0, 360.0, -4.0 + 4.0 * math.sin(t * 2.3))
                v2.composite_animated_lili(frame, actors["lili_pollen"], 0.0, t, t_cel, lx, ly, 380.0, v2.bee_pitch_from_velocity(vx, vy, t), facing=1.0, wing_hz=13.5)
                base2d.composite_sprite(frame, fg_poppy_l, 220.0 - ue * 380.0 + 16.0 * math.sin(t * 2.8), H - 35.0, 470.0, 5.0 * math.sin(t * 2.0))
                base2d.composite_sprite(frame, fg_poppy_r, 1790.0 - ue * 420.0 - 14.0 * math.cos(t * 2.4), H - 30.0, 470.0, -5.0 * math.cos(t * 2.2))
            else:
                base2d.composite_sprite(frame, fg_poppy_m, 920.0 - ue * 260.0 + 12.0 * math.sin(t * 2.5), H - 155.0, 410.0, -4.0 + 4.0 * math.sin(t * 2.3))
                v2.composite_animated_lili(frame, actors["lili_pollen"], 0.0, t, t_cel, lx, ly, 380.0 if is_v2p else 365.0, v2.bee_pitch_from_velocity(vx, vy, t), facing=1.0, wing_hz=13.5)
                base2d.composite_sprite(frame, fg_poppy_l, 420.0 - ue * 490.0 + 18.0 * math.sin(t * 2.8), H - 60.0, 540.0, 5.0 * math.sin(t * 2.0))
                base2d.composite_sprite(frame, fg_poppy_r, 1580.0 - ue * 520.0 - 16.0 * math.cos(t * 2.4), H - 45.0, 500.0, -5.0 * math.cos(t * 2.2))
            v2.draw_particles_24fps(frame, t, kind="petals", count=40 if is_v2p else 36, seed=740)
            v2.draw_particles_24fps(frame, t, kind="pollen", count=30, seed=741)
            frame = v2.apply_ghibli_film_grade(frame, fi, mood="poppy")

        # ---- PLAN 5 : RENCONTRE (10.20–13.20s) — REAL Qwen3-TTS 1.7B VOICE! ----
        elif shot_idx == 4:
            active_bg = bg_pop_talk if poppy_open > 0.2 else bg_pop_closed
            frame = v2.multiplane_camera_frame(active_bg, dp_pop, t, pan_x=-14.0 + u * 24.0, pan_y=12.0, zoom=1.10 + 0.03 * u if is_v2p else 1.08 + 0.03 * u, breeze_amp=0.65)
            v2.draw_sunbeams(frame, t, origin_x=0.16, strength=0.14)
            lx = (495.0 if is_v2p else 520.0) + 16.0 * math.sin(t * 1.6)
            ly = (325.0 if is_v2p else 435.0) + 16.0 * math.sin(t * 2.5)
            ang = 2.8 * math.sin(t * 1.9) + lili_mouth * 4.5 + (6.0 if is_v2p else 0.0)
            v2.composite_animated_lili(
                frame, actors["lili_pollen"], lili_mouth, t, t_cel, lx, ly, 435.0 if is_v2p else 400.0, ang,
                facing=1.0, wing_hz=11.5, blink_period=3.2,
            )
            v2.draw_particles_24fps(frame, t, kind="petals", count=20, seed=750)
            v2.draw_particles_24fps(frame, t, kind="pollen", count=28, seed=751)
            frame = v2.apply_ghibli_film_grade(frame, fi, mood="poppy")

        # ---- PLAN 6 : BUTINAGE (13.20–15.60s) ----
        elif shot_idx == 5:
            ue = v2.smootherstep(u)
            if is_v2p:
                frame = v2.multiplane_camera_frame(bg_butinage, dp_butinage, t, pan_x=10.0 - ue * 18.0, pan_y=12.0 + ue * 10.0, zoom=1.04 + 0.055 * ue, breeze_amp=0.50)
                lx = 980.0 + 20.0 * math.sin(t_in * 2.2)
                ly = 375.0 + 80.0 * v2.smoothstep(0.0, 0.45, u) + 12.0 * math.sin(t_in * 4.2)
            else:
                frame = v2.multiplane_camera_frame(bg_pop_closed, dp_pop, t, pan_x=10.0 - ue * 18.0, pan_y=14.0 + ue * 14.0, zoom=1.10 + 0.05 * ue, breeze_amp=0.50)
                lx = 860.0 + 22.0 * math.sin(t_in * 2.2)
                ly = 420.0 + 95.0 * v2.smoothstep(0.0, 0.45, u) + 12.0 * math.sin(t_in * 4.2)
            v2.draw_sunbeams(frame, t, origin_x=0.26, strength=0.17)
            draw_golden_pollen_burst(frame, t, s0 + 0.08, lx + 42.0, ly + 72.0, count=82 if is_v2p else 46, seed=760)
            v2.composite_animated_lili(
                frame, actors["lili_pollen"], 0.0, t, t_cel, lx, ly, 495.0 if is_v2p else 445.0, 5.0 + 3.0 * math.sin(t_in * 3.0),
                facing=1.0, wing_hz=12.0, blink_period=2.9,
            )
            v2.draw_particles_24fps(frame, t, kind="pollen", count=50 if is_v2p else 46, seed=761)
            frame = v2.apply_ghibli_film_grade(frame, fi, mood="poppy")

        # ---- PLAN 7 : CONTEMPLATION (15.60–18.00s) ----
        else:
            ue = v2.smootherstep(u)
            if is_v2p:
                frame = v2.multiplane_camera_frame(bg_horizon, dp_horizon, t, pan_x=18.0 - ue * 38.0, pan_y=4.0 - ue * 14.0, zoom=1.08 - 0.05 * ue, breeze_amp=0.65)
                v2.draw_sunbeams(frame, t, origin_x=0.52, strength=0.16)
            else:
                frame = v2.multiplane_camera_frame(bg_pop_closed, dp_pop, t, pan_x=22.0 - ue * 44.0, pan_y=4.0 - ue * 16.0, zoom=1.09 - 0.06 * ue, breeze_amp=0.70)
                v2.draw_sunbeams(frame, t, origin_x=0.45, strength=0.19)
            wps = [(s0, 820.0, 505.0), (s0 + 0.9, 1280.0, 355.0), (s0 + 1.75, 2060.0, 240.0), (s1 + 0.5, 2240.0, 210.0)]
            lx, ly, vx, vy = v2.eval_flight_spline(wps, t)
            ly += 12.0 * math.sin(t * 4.2)
            l_scale = 340.0 * max(0.42, 1.0 - 0.45 * ue)
            if fi % 2 == 0 and lx < W + 60:
                trail.append((lx - 48.0, ly + 22.0, t))
            v2.draw_pollen_slipstream(frame, trail, t)
            if lx < W + 180:
                v2.composite_animated_lili(frame, actors["lili_fly"], 0.0, t, t_cel, lx, ly, l_scale, v2.bee_pitch_from_velocity(vx, vy, t), facing=1.0, wing_hz=15.0)
            if not is_v2p:
                base2d.composite_sprite(frame, fg_poppy_l, 150.0 + ue * 55.0 + 10.0 * math.sin(t * 2.0), H - 105.0, 470.0, -5.0 + 3.0 * math.sin(t * 1.6))
            v2.draw_particles_24fps(frame, t, kind="petals", count=26, seed=770)
            v2.draw_particles_24fps(frame, t, kind="pollen", count=40, seed=771)
            frame = v2.apply_ghibli_film_grade(frame, fi, mood="dawn" if is_v2p else "poppy")

        # Gentle poetic cross-dissolves in V2/V3
        if is_v2p and shot_idx in (1, 6):
            frame = apply_cross_dissolve(prev_shot_tail, frame, t_in, dur=0.30)

        # Smooth poetic fade-out (0.95s silky smootherstep in V3 vs 0.45s in V2)
        if variant == "v3":
            if t > DUR - 0.95:
                frame *= (1.0 - v2.smootherstep(max(0.0, min(1.0, (t - (DUR - 0.95)) / 0.95))))
        else:
            fade_len = 0.45 if variant == "v2" else 0.75
            if t > DUR - fade_len:
                frame *= (1.0 - v2.smoothstep(DUR - fade_len, DUR, t))

        last_frame = frame
        v3.write_frame(proc, frame)

    proc.stdin.close()
    rc = proc.wait()
    if rc != 0:
        raise RuntimeError(f"FFmpeg pilot {variant} failed (rc={rc})")
    shutil.move(str(tmp_mp4), str(out_mp4))

    cs_path = VAL_DIR / f"contact_sheet_pilote_{variant}.jpg"
    extract_contact_sheet(out_mp4, cs_path, variant.upper())
    qa = run_qa(out_mp4, variant)
    print(f"[DONE {variant.upper()}] {out_mp4.name} ({qa['size_mb']} MB, {qa['nb_frames']}f, dups={qa['duplicate_frame_pct']}%, blacks={qa['mid_black_frames']}, flashes={qa['unexpected_flashes']}, mean={qa['mean_volume_db']} dB, max={qa['max_volume_db']} dB)", flush=True)
    return out_mp4


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--variant", choices=["v1", "v2", "v3"], default="v1")
    args = ap.parse_args()
    render_pilot(args.variant)
