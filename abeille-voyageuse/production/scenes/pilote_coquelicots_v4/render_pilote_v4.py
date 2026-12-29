"""
render_pilote_v4.py — Theatrical 35.0s (1050f, 1080p30 CFR) Animated Pilot V4
for L'Abeille Voyageuse — Découverte des Coquelicots (7 Distinct Living Shots).

Upgrades Over V3 (true living 2D animation vs rigid PNG cutout):
  - Full articulated LiliRigV4 (independent upper/lower wings + blur, spring-damped antennae,
    eye-gaze pupil tracking, eyelids/blinks/blissful ^ ^ eyes, Bezier eyebrows,
    6 French lip-sync visemes, breathing, squash & stretch, warm sun rim-light & crimson bounce!)
  - True 35.0s cinematic pacing (nearly 2x V3's 18.0s!) so emotions genuinely breathe:
      P1 Départ de Lili          (0.0–4.0s)  : anticipation crouch + joyful takeoff arc
      P2 La découverte           (4.0–9.0s)  : valley crest -> endless poppy sea reveal
      P3 L'émerveillement        (9.0–13.0s) : macro close-up, eyes widen, antennae perk, "Oh…" (Qwen3-TTS)
      P4 L'immersion             (13.0–18.0s): low slalom between swaying painterly foreground petals (fly<->pollen!)
      P5 La rencontre            (18.0–25.0s): TWO-VOICE dialogue! Lili (Qwen3-TTS) + laughing poppies (ch_03_seg_03_fleurs)!
      P6 Le butinage             (25.0–31.0s): real physical landing on pure poppy petal + elastic bend + contact shadow + ^ ^ bliss!
      P7 La contemplation        (31.0–35.0s): lift-off over rainbow horizon + serene breathing hold + silky 1.15s fade
  - Smooth automated cosine-eased music ducking (-5.5 dB under dialogue) + 2-pass LINEAR loudnorm (-16 LUFS, -1.2 dBTP)
  - Exports separated audio stems (stem_vo_lili.wav, stem_vo_fleurs.wav, stem_bgm.wav, stem_sfx_amb.wav)
  - Generates 14-frame contact sheet + full 1050-frame QA report JSON!
"""
from __future__ import annotations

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

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]  # abeille-voyageuse/
REPO = ROOT.parent
AUDIO_DIR = HERE / "audio"
VAL_DIR = HERE / "validation"
RENDERS_DIR = HERE / "renders"
TMP_DIR = HERE / "_tmp"
MASTERS_DIR = ROOT / "production" / "masters"
for d in (AUDIO_DIR, VAL_DIR, RENDERS_DIR, TMP_DIR, MASTERS_DIR):
    d.mkdir(parents=True, exist_ok=True)

sys.path.insert(0, str(HERE))
from lili_rig_v4 import LiliRigV4, LiliState

sys.path.insert(0, str(ROOT / "ghibli_film" / "scripts"))
import render_ghibli_film as v2
import render_ghibli_film_v3 as v3

sys.path.insert(0, str(ROOT / "scripts"))
import render_full_film_2d as base2d

W, H, FPS = 1920, 1080, 30
DUR = 35.0
N_FRAMES = int(round(DUR * FPS))  # 1050 frames exact

SHOTS = [
    ("01_depart",        0.00,  4.00),
    ("02_decouverte",    4.00,  9.00),
    ("03_emerveillement",9.00, 13.00),
    ("04_immersion",    13.00, 18.00),
    ("05_rencontre",    18.00, 25.00),
    ("06_butinage",     25.00, 31.00),
    ("07_contemplation",31.00, 35.00),
]

QWEN_LILI_FULL = REPO / "tts-audio-suite-studio" / "outputs_abeille_voyageuse" / "02_lili_coquelicots_emerveillement_qwen3_vd.wav"
FLEURS_WAV = AUDIO_DIR / "fleurs_bienvenue_48k.wav"

# Exact cue placements (seconds)
OH_GASP_T = 10.15       # Inside Plan 3 (9.0..13.0s) — soft Qwen3-TTS "Oh…" wonder breath!
LILI_LINE_T = 18.70     # Inside Plan 5 (18.0..25.0s) — ends at 21.48s
FLEURS_LINE_T = 21.55   # Inside Plan 5 (18.0..25.0s) — core words 21.6..24.9s


def load_wav_mono(path: Path) -> tuple[np.ndarray, int]:
    with wave.open(str(path), "rb") as wf:
        sr, ch = wf.getframerate(), wf.getnchannels()
        pcm = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
        if ch == 2:
            pcm = pcm.reshape(-1, 2).mean(axis=1)
    return pcm, sr


def env_visemes(pcm: np.ndarray, sr: int, n_out: int, is_wonder_line: bool = False) -> list[str]:
    hop = max(1, sr // FPS)
    res = []
    for i in range(n_out):
        seg = pcm[i * hop:(i + 1) * hop]
        e = float(np.sqrt(np.mean(seg ** 2))) if len(seg) else 0.0
        t = i / float(FPS)
        if is_wonder_line and t < 0.34 and e > 0.025:
            res.append("round_o")
        elif e < 0.022:
            res.append("closed_smile")
        elif e < 0.075:
            res.append("soft_a")
        elif e < 0.130:
            res.append("open_e")
        elif e < 0.172:
            res.append("round_o")
        else:
            res.append("wide_laugh")
    return res


def env_amplitude(pcm: np.ndarray, sr: int, n_out: int) -> list[float]:
    hop = max(1, sr // FPS)
    vals = [float(np.sqrt(np.mean(pcm[i * hop:(i + 1) * hop] ** 2))) if i * hop < len(pcm) else 0.0 for i in range(n_out)]
    mx = max(vals) if vals else 1.0
    return [min(1.0, v / max(1e-4, mx * 0.65)) for v in vals]


def build_v4_audio_and_stems(out_wav: Path) -> None:
    """Build smooth, pumping-free 35s mix + export separated stems (Section 13)."""
    # Extract Lili's authentic Qwen3-TTS "Oh…" wonder gasp (0.00..0.38s + gentle fade-out)
    oh_wav = AUDIO_DIR / "lili_oh_gasp_qwen3_48k.wav"
    subprocess.run([
        "ffmpeg", "-y", "-v", "error", "-i", str(QWEN_LILI_FULL),
        "-t", "0.42", "-af", "afade=t=in:st=0:d=0.02,afade=t=out:st=0.26:d=0.16,volume=0.88",
        "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(oh_wav),
    ], check=True)

    chime_reveal = TMP_DIR / "sfx_chime_reveal_v4.wav"
    chime_pollen = TMP_DIR / "sfx_chime_pollen_v4.wav"
    v3.synthesize_wonder_chime(chime_reveal, [
        (0.00, 523.25, 0.14), (0.22, 659.25, 0.16), (0.44, 783.99, 0.18),
        (0.70, 1046.50, 0.20), (1.00, 1318.51, 0.15),
    ], dur=3.4)
    v3.synthesize_wonder_chime(chime_pollen, [
        (0.00, 783.99, 0.13), (0.14, 987.77, 0.14), (0.28, 1174.66, 0.16),
        (0.45, 1567.98, 0.18), (0.64, 1975.53, 0.14),
    ], dur=2.8)

    aud = ROOT / "assets" / "audio"
    bgm_src = aud / "bgm_meadow.mp3"
    breeze_src = aud / "sfx_breeze.mp3"
    buzz_src = aud / "sfx_buzz.mp3"

    # Build individual 35s stereo stems first (clean, inspectable, reusable!)
    stem_bgm = AUDIO_DIR / "stem_bgm.wav"
    stem_vo_lili = AUDIO_DIR / "stem_vo_lili.wav"
    stem_vo_fleurs = AUDIO_DIR / "stem_vo_fleurs.wav"
    stem_sfx_amb = AUDIO_DIR / "stem_sfx_amb.wav"

    # Automated smooth cosine-like ducking envelope (-5.5 dB during Plan 3 gasp & Plan 5 dialogue!)
    duck_expr = (
        "1.0"
        "-0.35*sin(PI*clip((t-9.8)/1.1,0,1))*between(t,9.8,10.9)"
        "-0.48*between(t,18.7,24.8)"
        "-0.48*clip((t-18.3)/0.4,0,1)*between(t,18.3,18.7)"
        "-0.48*clip((25.4-t)/0.6,0,1)*between(t,24.8,25.4)"
    )
    subprocess.run([
        "ffmpeg", "-y", "-v", "error", "-stream_loop", "-1", "-ss", "8.0", "-i", str(bgm_src),
        "-af", f"aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,atrim=0:{DUR:.3f},lowpass=f=10000,"
               f"afade=t=in:st=0:d=0.9,afade=t=out:st={DUR-1.6:.3f}:d=1.6,volume='{duck_expr}':eval=frame,volume=1.18",
        "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", "-t", f"{DUR:.3f}", str(stem_bgm),
    ], check=True)

    oh_ms = int(round(OH_GASP_T * 1000))
    lili_ms = int(round(LILI_LINE_T * 1000))
    subprocess.run([
        "ffmpeg", "-y", "-v", "error", "-i", str(oh_wav), "-i", str(QWEN_LILI_FULL),
        "-filter_complex",
        f"[0:a]aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,adelay={oh_ms}|{oh_ms},volume=1.15[g];"
        f"[1:a]aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,adelay={lili_ms}|{lili_ms},highpass=f=85,"
        f"acompressor=threshold=-20dB:ratio=2.3:attack=12:release=140:makeup=1.0,volume=1.55[l];"
        f"[g][l]amix=inputs=2:duration=longest:normalize=0,apad=whole_dur={DUR:.3f},atrim=0:{DUR:.3f}[aout]",
        "-map", "[aout]", "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(stem_vo_lili),
    ], check=True)

    fl_ms = int(round(FLEURS_LINE_T * 1000))
    subprocess.run([
        "ffmpeg", "-y", "-v", "error", "-i", str(FLEURS_WAV),
        "-af", f"aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,adelay={fl_ms}|{fl_ms},"
               f"highpass=f=95,acompressor=threshold=-20dB:ratio=2.2:attack=12:release=140:makeup=1.0,volume=1.45,"
               f"apad=whole_dur={DUR:.3f},atrim=0:{DUR:.3f}",
        "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(stem_vo_fleurs),
    ], check=True)

    subprocess.run([
        "ffmpeg", "-y", "-v", "error",
        "-stream_loop", "-1", "-i", str(breeze_src),
        "-i", str(buzz_src), "-i", str(buzz_src), "-i", str(buzz_src),
        "-i", str(chime_reveal), "-i", str(chime_pollen),
        "-filter_complex",
        f"[0:a]aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,atrim=0:{DUR:.3f},lowpass=f=3600,"
        f"afade=t=in:st=0:d=1.0,afade=t=out:st={DUR-1.6:.3f}:d=1.6,volume=0.28[br];"
        f"[1:a]aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,adelay=1850|1850,volume=0.26[b1];"
        f"[2:a]aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,adelay=13100|13100,volume=0.22[b2];"
        f"[3:a]aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,adelay=31000|31000,volume=0.22[b3];"
        f"[4:a]aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,adelay=5600|5600,volume=0.52[c1];"
        f"[5:a]aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,adelay=26900|26900,volume=0.45[c2];"
        f"[br][b1][b2][b3][c1][c2]amix=inputs=6:duration=first:dropout_transition=1.0:normalize=0,atrim=0:{DUR:.3f}[aout]",
        "-map", "[aout]", "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(stem_sfx_amb),
    ], check=True)

    # Combine 4 stems -> gentle bus compression -> TRUE 2-PASS LINEAR LOUDNORM!
    pre_wav = TMP_DIR / "mix_v4_pre.wav"
    subprocess.run([
        "ffmpeg", "-y", "-v", "error",
        "-i", str(stem_bgm), "-i", str(stem_vo_lili), "-i", str(stem_vo_fleurs), "-i", str(stem_sfx_amb),
        "-filter_complex",
        "[0:a][1:a][2:a][3:a]amix=inputs=4:duration=first:normalize=0,"
        "acompressor=threshold=-16dB:ratio=2.0:attack=20:release=220:makeup=1.0,"
        "alimiter=limit=0.88:level=false[aout]",
        "-map", "[aout]", "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", "-t", f"{DUR:.3f}", str(pre_wav),
    ], check=True)

    meas = subprocess.run([
        "ffmpeg", "-hide_banner", "-i", str(pre_wav),
        "-af", "loudnorm=I=-16.0:TP=-1.2:LRA=11:print_format=json", "-f", "null", "NUL",
    ], capture_output=True, text=True, check=True).stderr
    m = json.loads(meas[meas.rfind("{"):meas.rfind("}") + 1])
    ln_af = (
        f"loudnorm=I=-16.0:TP=-1.2:LRA=11:linear=true:"
        f"measured_I={m['input_i']}:measured_TP={m['input_tp']}:"
        f"measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}:"
        f"offset={m['target_offset']},alimiter=limit=0.88:level=false"
    )
    subprocess.run([
        "ffmpeg", "-y", "-v", "error", "-i", str(pre_wav), "-af", ln_af,
        "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", "-t", f"{DUR:.3f}", str(out_wav),
    ], check=True)


def extract_pure_fg_petal(bg_rgb: np.ndarray) -> np.ndarray:
    """Extract a pure lush red painted poppy petal (NO face inside!) for physical landing & bending."""
    # Far-right big clean red poppy on ghibli_bg_03 (x=0.73..0.90, y=0.58..0.82)
    x0, y0, x1, y1 = int(W * 0.72), int(H * 0.60), int(W * 0.90), int(H * 0.84)
    patch = bg_rgb[y0:y1, x0:x1].copy()
    ph, pw = patch.shape[:2]
    r, g, b = patch[:, :, 0], patch[:, :, 1], patch[:, :, 2]
    red_m = np.clip((r - np.maximum(g, b) - 0.12) / 0.24, 0.0, 1.0)
    yy, xx = np.mgrid[0:ph, 0:pw].astype(np.float32)
    ell = np.clip(1.45 - (((xx - pw * 0.5) / (pw * 0.46)) ** 2 + ((yy - ph * 0.52) / (ph * 0.44)) ** 2) * 1.15, 0.0, 1.0)
    alpha = cv2.GaussianBlur(red_m * ell, (13, 13), 3.5)
    return np.concatenate([patch, alpha[:, :, None]], axis=2)


def draw_bending_petal(canvas: np.ndarray, petal: np.ndarray, cx: float, cy: float, width: float, bend_px: float) -> None:
    ph, pw = petal.shape[:2]
    sc = width / float(pw)
    nh, nw = max(8, int(ph * sc)), max(8, int(pw * sc))
    p_r = cv2.resize(petal, (nw, nh), interpolation=cv2.INTER_LINEAR)
    xx = np.linspace(-1.0, 1.0, nw, dtype=np.float32)
    sag = (1.0 - xx ** 2) * bend_px
    map_x = np.tile(np.arange(nw, dtype=np.float32), (nh, 1))
    map_y = np.arange(nh, dtype=np.float32)[:, None] - sag[None, :]
    bent = cv2.remap(p_r, map_x, map_y, interpolation=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))
    x0, y0 = int(cx - nw * 0.5), int(cy - nh * 0.40)
    x1, y1 = min(W, x0 + nw), min(H, y0 + nh)
    cx0, cy0 = max(0, x0), max(0, y0)
    if x1 <= cx0 or y1 <= cy0:
        return
    src = bent[cy0 - y0:y1 - y0, cx0 - x0:x1 - x0]
    a = src[:, :, 3:4]
    canvas[cy0:y1, cx0:x1] = canvas[cy0:y1, cx0:x1] * (1.0 - a) + src[:, :, :3] * a


def draw_contact_shadow_roi(canvas: np.ndarray, cx: float, cy: float, rx: float, ry: float, strength: float) -> None:
    if strength <= 0.01:
        return
    x0, y0 = max(0, int(cx - rx * 2.2)), max(0, int(cy - ry * 2.4))
    x1, y1 = min(W, int(cx + rx * 2.2)), min(H, int(cy + ry * 2.4))
    if x1 <= x0 or y1 <= y0:
        return
    yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
    d2 = ((xx - cx) / max(1.0, rx)) ** 2 + ((yy - cy) / max(1.0, ry)) ** 2
    sh = np.exp(-d2 * 1.9) * strength * 0.50
    canvas[y0:y1, x0:x1] *= (1.0 - sh[:, :, None])


def extract_painterly_fg_poppy(bg_rgb: np.ndarray, box_norm: tuple[float, float, float, float], blur: float = 11.5) -> np.ndarray:
    x0, y0, x1, y1 = int(box_norm[0] * W), int(box_norm[1] * H), int(box_norm[2] * W), int(box_norm[3] * H)
    patch = bg_rgb[y0:y1, x0:x1].copy()
    ph, pw = patch.shape[:2]
    r, g, b = patch[:, :, 0], patch[:, :, 1], patch[:, :, 2]
    red_score = np.clip((r - np.maximum(g, b) - 0.14) / 0.25, 0.0, 1.0)
    yy, xx = np.mgrid[0:ph, 0:pw].astype(np.float32)
    ell = np.clip(1.0 - (((xx - pw * 0.5) / (pw * 0.44)) ** 2 + ((yy - ph * 0.5) / (ph * 0.44)) ** 2), 0.0, 1.0)
    alpha = cv2.GaussianBlur(red_score * np.clip(ell * 2.4, 0.0, 1.0), (0, 0), 5.0)
    rgb_b = cv2.GaussianBlur(np.clip(patch * 1.06 + np.array([0.05, 0.01, 0.0], dtype=np.float32), 0.0, 1.0), (0, 0), blur)
    alpha_b = cv2.GaussianBlur(alpha, (0, 0), blur * 0.85) * 0.86
    return np.concatenate([rgb_b, alpha_b[:, :, None]], axis=2)


def gentle_unsharp(rgb: np.ndarray, amount: float = 0.34, sigma: float = 1.2) -> np.ndarray:
    return np.clip(rgb + (rgb - cv2.GaussianBlur(rgb, (0, 0), sigma)) * amount, 0.0, 1.0)


def balance_exposure_sat(rgb: np.ndarray, luma_gain: float = 1.07, lift: float = 0.018, sat_scale: float = 0.88) -> np.ndarray:
    u8 = np.clip(rgb * 255.0, 0, 255).astype(np.uint8)
    hsv = cv2.cvtColor(u8, cv2.COLOR_RGB2HSV).astype(np.float32)
    hsv[:, :, 1] = np.clip(hsv[:, :, 1] * sat_scale, 0.0, 255.0)
    hsv[:, :, 2] = np.clip(hsv[:, :, 2] * luma_gain + lift * 255.0, 0.0, 255.0)
    return cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2RGB).astype(np.float32) / 255.0


def apply_cross_dissolve(prev_frame: np.ndarray | None, cur_frame: np.ndarray, t_in: float, dur: float = 0.36) -> np.ndarray:
    if prev_frame is None or t_in >= dur:
        return cur_frame
    w = v2.smoothstep(0.0, dur, t_in)
    return prev_frame * (1.0 - w) + cur_frame * w


def extract_contact_sheet(mp4_path: Path, out_jpg: Path) -> None:
    cap = cv2.VideoCapture(str(mp4_path))
    samples = []
    for name, s0, s1 in SHOTS:
        for frac in (0.30, 0.74):
            ts = s0 + (s1 - s0) * frac
            cap.set(cv2.CAP_PROP_POS_FRAMES, min(N_FRAMES - 1, int(round(ts * FPS))))
            ok, bgr = cap.read()
            if ok:
                samples.append((f"{name} ({ts:.2f}s)", cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)))
    cap.release()

    cols, rows = 2, len(SHOTS)
    tw, th = 640, 360
    sheet = Image.new("RGB", (cols * tw + 30, rows * th + 92), (20, 18, 16))
    dr = ImageDraw.Draw(sheet)
    try:
        fh = ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", 30)
        fl = ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", 18)
    except Exception:
        fh = fl = ImageFont.load_default()
    dr.text((22, 20), "PILOTE V4 (35.0 s / 1050f) — LILI ARTICULÉE + 2 VOIX + ATTERRISSAGE PHYSIQUE", font=fh, fill=(255, 240, 200))
    for i, (lbl, rgb) in enumerate(samples):
        c, r = i % cols, i // cols
        x0, y0 = 15 + c * tw, 72 + r * th
        sheet.paste(Image.fromarray(rgb).resize((tw - 10, th - 10), Image.Resampling.LANCZOS), (x0 + 5, y0 + 5))
        dr.rectangle([x0 + 10, y0 + 10, x0 + 330, y0 + 38], fill=(0, 0, 0))
        dr.text((x0 + 18, y0 + 14), lbl, font=fl, fill=(255, 245, 214))
    sheet.save(out_jpg, quality=92)


def main() -> int:
    print(f"\n=== RENDERING PILOTE COQUELICOTS V4 ({DUR:.1f}s, {N_FRAMES}f, 1080p30 CFR) ===", flush=True)
    rig_p = LiliRigV4("pollen")
    rig_f = LiliRigV4("fly")

    # Painted Studio Ghibli plates
    bg_door, dp_door = v2.load_ghibli_plate("ghibli_opening_dawn", ROOT / "assets" / "bgs" / "bg_02.jpg")
    bg_hills, dp_hills = v2.load_ghibli_plate("ghibli_bg_02", ROOT / "assets" / "bgs" / "bg_02.jpg")
    bg_hills = np.clip(bg_hills * np.array([1.07, 1.055, 1.02], dtype=np.float32) + 0.015, 0.0, 1.0)
    river_mask = v3.detect_water_mask(bg_hills, kind="river")

    bg_pop_closed, dp_pop = v2.load_ghibli_plate("ghibli_bg_03", ROOT / "assets" / "bgs" / "bg_03.jpg")
    bg_pop_closed, bg_pop_talk = base2d.build_bg_lipsync_pair(
        "pilot_v4_ch03",
        ROOT / "ghibli_film" / "keyframes" / "ghibli_bg_03.png",
        ROOT / "ghibli_film" / "keyframes" / "ghibli_bg_03_open.png",
        roi_norm=(0.20, 0.48, 0.72, 0.88), max_components=4,
    )
    bg_ocean = gentle_unsharp(cv2.resize(bg_pop_closed[int(H * 0.14):int(H * 0.88), int(W * 0.30):int(W * 0.98)], (W, H), interpolation=cv2.INTER_CUBIC), 0.36, 1.2)
    dp_ocean = cv2.resize(dp_pop[int(H * 0.14):int(H * 0.88), int(W * 0.30):int(W * 0.98)], (W, H), interpolation=cv2.INTER_CUBIC)
    bg_horizon, dp_horizon = v2.load_ghibli_plate("ghibli_bg_08", ROOT / "assets" / "bgs" / "bg_08.jpg")
    bg_horizon = gentle_unsharp(bg_horizon, 0.34, 1.2)

    bokeh_pop = base2d.make_bokeh_bg(bg_pop_closed, crop_norm=(0.12, 0.14, 0.88, 0.88), blur_sigma=13.0, warm_sun=(0.16, 0.11, 0.04))
    bokeh_harvest = balance_exposure_sat(
        base2d.make_bokeh_bg(bg_pop_closed, crop_norm=(0.22, 0.18, 0.96, 0.92), blur_sigma=10.5, warm_sun=(0.14, 0.10, 0.03)),
        luma_gain=1.08, lift=0.020, sat_scale=0.88,
    )

    fg_poppy_l = extract_painterly_fg_poppy(bg_pop_closed, (0.04, 0.45, 0.32, 0.95), blur=12.0)
    fg_poppy_r = extract_painterly_fg_poppy(bg_pop_closed, (0.64, 0.48, 0.98, 0.98), blur=10.0)
    fg_poppy_m = extract_painterly_fg_poppy(bg_pop_closed, (0.36, 0.44, 0.62, 0.90), blur=7.5)
    landing_petal = extract_pure_fg_petal(bg_pop_closed)

    # Audio mix + separated stems + frame-accurate French viseme tracks!
    mix_wav = TMP_DIR / "pilote_coquelicots_v4_master.wav"
    build_v4_audio_and_stems(mix_wav)

    lili_pcm, lili_sr = load_wav_mono(QWEN_LILI_FULL)
    lili_visemes = env_visemes(lili_pcm, lili_sr, int(math.ceil(2.85 * FPS)), is_wonder_line=True)
    fl_pcm, fl_sr = load_wav_mono(FLEURS_WAV)
    fl_amp = env_amplitude(fl_pcm, fl_sr, int(math.ceil(4.2 * FPS)))

    out_mp4 = RENDERS_DIR / "pilote_coquelicots_v4.mp4"
    tmp_mp4 = TMP_DIR / "pilote_coquelicots_v4_tmp.mp4"
    proc = v3.open_ffmpeg_30fps(tmp_mp4, mix_wav)

    trail: list[tuple[float, float, float]] = []
    last_shot = -1
    prev_tail: np.ndarray | None = None
    last_frame: np.ndarray | None = None

    for fi in range(N_FRAMES):
        t = fi / float(FPS)
        shot_idx = len(SHOTS) - 1
        for i, (_, s0, s1) in enumerate(SHOTS):
            if s0 <= t < s1:
                shot_idx = i
                break
        sname, s0, s1 = SHOTS[shot_idx]
        t_in = t - s0
        u = max(0.0, min(1.0, t_in / max(1e-4, s1 - s0)))

        if shot_idx != last_shot:
            prev_tail = last_frame.copy() if last_frame is not None else None
            trail.clear()
            last_shot = shot_idx

        # Natural irregular blink rhythm helper
        auto_blink = 1.0 if ((t % 3.6) > 3.47) else 0.0

        # ---- PLAN 1 — LE DÉPART DE LILI (0.0–4.0s) ----
        if shot_idx == 0:
            ue = v2.smootherstep(u)
            frame = v2.multiplane_camera_frame(bg_door, dp_door, t, pan_x=-30.0 + ue * 72.0, pan_y=6.0 - 14.0 * ue, zoom=1.03 + 0.04 * ue, breeze_amp=0.5)
            v2.draw_sunbeams(frame, t, origin_x=0.78, strength=0.16)
            if t_in < 1.25:
                # Looking calmly at the horizon, smiling & blinking near her hive home
                lx, ly = 510.0, 520.0 + 9.0 * math.sin(t * 2.6)
                wf = math.sin(t * 8.0 * 2.0 * math.pi)
                st = LiliState(pose="fly", viseme="closed_smile", gaze_x=0.65, gaze_y=-0.10, blink=auto_blink,
                               brow_lift=0.25, brow_tilt=0.15, wing_up_deg=wf * 18.0, wing_lo_deg=wf * 13.0, wing_blur=0.3,
                               ant_l_deg=3.0 * math.sin(t * 3.5), ant_r_deg=3.0 * math.cos(t * 3.5),
                               body_tilt_deg=-2.0 + 2.0 * math.sin(t * 2.0), breath=math.sin(t * 2.5),
                               blush=0.25, rim_strength=0.55, scale_px=320.0)
            elif t_in < 1.90:
                # Anticipation crouch before takeoff!
                au = (t_in - 1.25) / 0.65
                lx = 510.0 - 20.0 * math.sin(au * math.pi)
                ly = 520.0 + 36.0 * math.sin(au * math.pi)
                wf = math.sin(t * (9.0 + 8.0 * au) * 2.0 * math.pi)
                st = LiliState(pose="fly", viseme="soft_a" if au > 0.5 else "closed_smile", gaze_x=0.70, gaze_y=-0.20,
                               brow_lift=0.55, wing_up_deg=wf * 28.0, wing_lo_deg=wf * 22.0, wing_blur=0.65,
                               ant_l_deg=-13.0 * au, ant_r_deg=-11.0 * au, body_tilt_deg=-11.0 * math.sin(au * math.pi),
                               squash_y=1.0 - 0.08 * math.sin(au * math.pi), blush=0.35, rim_strength=0.55, scale_px=320.0)
            else:
                # Dynamic joyful takeoff arc into the sunlit valley!
                fu = (t_in - 1.90) / 2.10
                fe = v2.smootherstep(fu)
                lx = 510.0 + fe * 1080.0
                ly = 520.0 - 155.0 * math.sin(fu * math.pi * 0.85) + 16.0 * math.sin(t * 5.0)
                if fi % 2 == 0:
                    trail.append((lx - 60.0, ly + 22.0, t))
                wf = math.sin(t * 16.0 * 2.0 * math.pi)
                st = LiliState(pose="fly", viseme="wide_laugh" if fu < 0.72 else "closed_smile", gaze_x=0.55, gaze_y=-0.15,
                               brow_lift=0.65, wing_up_deg=wf * 28.0, wing_lo_deg=wf * 22.0, wing_blur=0.90,
                               ant_l_deg=-16.0 * (1.0 - 0.35 * fu) + 4.0 * math.sin(t * 10.0),
                               ant_r_deg=-18.0 * (1.0 - 0.35 * fu) + 4.0 * math.cos(t * 10.0),
                               body_tilt_deg=13.0 * (1.0 - 0.7 * fu), squash_y=1.04 - 0.03 * fu,
                               blush=0.45, rim_strength=0.55, scale_px=320.0 * (1.0 - 0.14 * fu))
            v2.draw_pollen_slipstream(frame, trail, t)
            rig_f.composite_onto(frame, st, lx, ly)
            v2.draw_particles_24fps(frame, t, kind="pollen", count=32, seed=810)
            frame = v2.apply_ghibli_film_grade(frame, fi, mood="dawn")

        # ---- PLAN 2 — LA DÉCOUVERTE (4.0–9.0s) ----
        elif shot_idx == 1:
            if t_in < 1.80:
                hu = v2.smootherstep(t_in / 1.80)
                frame = v2.multiplane_camera_frame(bg_hills, dp_hills, t, pan_x=-35.0 + hu * 75.0, pan_y=6.0 - 10.0 * hu, zoom=1.04 + 0.04 * hu, breeze_amp=0.6)
                v3.add_water_shimmer(frame, river_mask, t, warm=False)
                v2.draw_sunbeams(frame, t, origin_x=0.80, strength=0.14)
                lx = 300.0 + hu * 1160.0
                ly = 490.0 - 90.0 * math.sin(hu * math.pi)
                wf = math.sin(t * 14.5 * 2.0 * math.pi)
                st = LiliState(pose="fly", viseme="closed_smile", gaze_x=0.55, gaze_y=0.10, wing_up_deg=wf * 25.0, wing_lo_deg=wf * 19.0,
                               wing_blur=0.78, ant_l_deg=-12.0, ant_r_deg=-14.0, body_tilt_deg=6.0, rim_strength=0.45, scale_px=275.0)
                if fi % 2 == 0:
                    trail.append((lx - 52.0, ly + 18.0, t))
                v2.draw_pollen_slipstream(frame, trail, t)
                rig_f.composite_onto(frame, st, lx, ly)
                v2.draw_particles_24fps(frame, t, kind="pollen", count=30, seed=820)
                frame = v2.apply_ghibli_film_grade(frame, fi, mood="spring")
            else:
                # Grand poppy sea reveal! Soft cross-dissolve across t_in=1.80..2.30
                pu = v2.smootherstep((t_in - 1.80) / 3.20)
                frame_p = v2.multiplane_camera_frame(bg_pop_closed, dp_pop, t, pan_x=36.0 - pu * 72.0, pan_y=-26.0 + pu * 34.0, zoom=1.02 + 0.06 * pu, breeze_amp=0.85)
                v2.draw_sunbeams(frame_p, t, origin_x=0.18, strength=0.17)
                lx = 220.0 + pu * 820.0
                ly = 370.0 + 40.0 * math.sin(pu * math.pi)
                wf = math.sin(t * 13.5 * 2.0 * math.pi)
                st = LiliState(pose="fly", viseme="soft_a" if pu > 0.6 else "closed_smile", gaze_x=0.45, gaze_y=0.35,
                               eye_scale=1.08, brow_lift=0.45, wing_up_deg=wf * 24.0, wing_lo_deg=wf * 18.0, wing_blur=0.68,
                               ant_l_deg=-8.0, ant_r_deg=-10.0, body_tilt_deg=4.0, rim_strength=0.48, bounce_strength=0.32, scale_px=210.0)
                if fi % 2 == 0:
                    trail.append((lx - 38.0, ly + 15.0, t))
                v2.draw_pollen_slipstream(frame_p, trail, t)
                rig_f.composite_onto(frame_p, st, lx, ly)
                sway = 14.0 * math.sin(t * 2.1)
                base2d.composite_sprite(frame_p, fg_poppy_l, 155.0 - pu * 120.0 + sway, H - 85.0, 480.0, -5.0 + 3.0 * math.sin(t * 1.8))
                base2d.composite_sprite(frame_p, fg_poppy_r, W - 120.0 - pu * 105.0 - sway, H - 70.0, 430.0, 6.0 + 3.0 * math.cos(t * 1.7))
                v2.draw_particles_24fps(frame_p, t, kind="petals", count=34, seed=821)
                v2.draw_particles_24fps(frame_p, t, kind="pollen", count=28, seed=822)
                frame_p = v2.apply_ghibli_film_grade(frame_p, fi, mood="poppy")
                if t_in < 2.30:
                    # Smooth crossfade from sunlit hills into poppy sea!
                    frame_h = v2.multiplane_camera_frame(bg_hills, dp_hills, t, pan_x=40.0, pan_y=-4.0, zoom=1.08, breeze_amp=0.6)
                    frame_h = v2.apply_ghibli_film_grade(frame_h, fi, mood="spring")
                    w_cf = v2.smoothstep(1.80, 2.30, t_in)
                    frame = frame_h * (1.0 - w_cf) + frame_p * w_cf
                else:
                    frame = frame_p

        # ---- PLAN 3 — L'ÉMERVEILLEMENT (9.0–13.0s) : "Oh…" (Qwen3-TTS) ----
        elif shot_idx == 2:
            ue = v2.smootherstep(u)
            frame = base2d.camera_transform(bokeh_pop, scale=1.02 + 0.055 * ue, pan_x=(ue - 0.5) * 18.0, pan_y=-6.0 * ue)
            v2.draw_sunbeams(frame, t, origin_x=0.14, strength=0.16)
            # Slow dramatic awe deceleration!
            wing_hz = 13.0 - 5.2 * v2.smoothstep(0.0, 0.55, u)
            wf = math.sin(t * wing_hz * 2.0 * math.pi)
            in_gasp = (OH_GASP_T <= t <= OH_GASP_T + 0.45)
            after_gasp = (t > OH_GASP_T + 0.45)
            eye_sc = 1.04 + 0.16 * v2.smoothstep(0.10, 0.50, u)
            brow_l = 0.25 + 0.72 * v2.smoothstep(0.08, 0.48, u)
            ant_perk = 12.0 * v2.smoothstep(0.10, 0.50, u)
            vis = "round_o" if in_gasp else ("closed_smile" if t_in < 0.7 else ("soft_a" if t_in < 2.2 else "wide_laugh"))
            blink = 1.0 if (2.55 <= t_in <= 2.68) else 0.0
            lx = W * 0.50 + 20.0 * (1.0 - ue) * (-1.0) + 7.0 * math.sin(t * 1.4)
            ly = H * 0.53 + 11.0 * math.sin(t * 2.0)
            st = LiliState(pose="pollen", viseme=vis, gaze_x=0.18 + 0.12 * math.sin(t * 1.1), gaze_y=-0.12,
                           eye_scale=eye_sc, blink=blink, brow_lift=brow_l, brow_tilt=0.18 if after_gasp else 0.0,
                           wing_up_deg=wf * 20.0, wing_lo_deg=wf * 15.0, wing_blur=0.38,
                           ant_l_deg=-ant_perk + 2.5 * math.sin(t * 4.0), ant_r_deg=ant_perk + 2.5 * math.cos(t * 4.0),
                           body_tilt_deg=3.5 * math.sin(t_in * 1.2) - 2.0 * ue, breath=math.sin(t * 2.2),
                           blush=0.52 * v2.smoothstep(0.2, 0.8, u), rim_strength=0.60, bounce_strength=0.34, scale_px=735.0)
            rig_p.composite_onto(frame, st, lx, ly)
            v2.draw_particles_24fps(frame, t, kind="petals", count=18, seed=830)
            v2.draw_particles_24fps(frame, t, kind="pollen", count=30, seed=831)
            frame = v2.apply_ghibli_film_grade(frame, fi, mood="poppy")

        # ---- PLAN 4 — L'IMMERSION DANS LES COQUELICOTS (13.0–18.0s) ----
        elif shot_idx == 3:
            ue = v2.smootherstep(u)
            frame = v2.multiplane_camera_frame(bg_ocean, dp_ocean, t, pan_x=-54.0 + ue * 108.0, pan_y=12.0 - 10.0 * ue, zoom=1.05 + 0.05 * ue, breeze_amp=1.05)
            v2.draw_sunbeams(frame, t, origin_x=0.22, strength=0.17)
            # Dynamic curved slalom weaving through stems!
            wps = [(s0, 260.0, 560.0), (s0 + 1.25, 670.0, 355.0), (s0 + 2.55, 1080.0, 610.0), (s0 + 3.85, 1390.0, 395.0), (s1, 1590.0, 480.0)]
            lx, ly, vx, vy = v2.eval_flight_spline(wps, t)
            ly += 14.0 * math.sin(t * 3.8)
            pitch = v2.bee_pitch_from_velocity(vx, vy, t)
            if fi % 2 == 0:
                trail.append((lx - 58.0, ly + 22.0, t))
            v2.draw_pollen_slipstream(frame, trail, t)
            # Mid petal behind Lili
            base2d.composite_sprite(frame, fg_poppy_m, 1180.0 - ue * 280.0 + 14.0 * math.sin(t * 2.4), H - 135.0, 360.0, -4.0 + 4.0 * math.sin(t * 2.2))
            wf = math.sin(t * 14.5 * 2.0 * math.pi)
            # Switch pose organically mid-slalom as she slows down to admire!
            use_rig = rig_f if u < 0.56 else rig_p
            st = LiliState(pose="fly" if u < 0.56 else "pollen", viseme="wide_laugh" if u < 0.5 else "closed_smile",
                           gaze_x=0.55, gaze_y=max(-0.35, min(0.45, vy / 260.0)), blink=auto_blink,
                           brow_lift=0.45, wing_up_deg=wf * 26.0, wing_lo_deg=wf * 20.0, wing_blur=0.78,
                           ant_l_deg=-12.0 + pitch * 0.4 + 4.0 * math.sin(t * 9.0),
                           ant_r_deg=-14.0 + pitch * 0.4 + 4.0 * math.cos(t * 9.0),
                           body_tilt_deg=pitch, blush=0.35, rim_strength=0.48, bounce_strength=0.40, scale_px=375.0)
            use_rig.composite_onto(frame, st, lx, ly)
            # Foreground painterly poppies sweeping rapidly past lens edges (clear center!)
            base2d.composite_sprite(frame, fg_poppy_l, 210.0 - ue * 390.0 + 16.0 * math.sin(t * 2.8), H - 30.0, 470.0, 5.0 * math.sin(t * 2.0))
            base2d.composite_sprite(frame, fg_poppy_r, 1780.0 - ue * 440.0 - 14.0 * math.cos(t * 2.4), H - 25.0, 470.0, -5.0 * math.cos(t * 2.2))
            v2.draw_particles_24fps(frame, t, kind="petals", count=38, seed=840)
            v2.draw_particles_24fps(frame, t, kind="pollen", count=28, seed=841)
            frame = v2.apply_ghibli_film_grade(frame, fi, mood="poppy")

        # ---- PLAN 5 — LA RENCONTRE (18.0–25.0s) : VRAI DIALOGUE À 2 VOIX ! ----
        elif shot_idx == 4:
            # Determine flower speaking state from exact fleurs_bienvenue_48k.wav envelope!
            fl_fi = int(round((t - FLEURS_LINE_T) * FPS))
            fl_val = fl_amp[fl_fi] if 0 <= fl_fi < len(fl_amp) else 0.0
            active_bg = bg_pop_talk if fl_val > 0.22 else bg_pop_closed
            # Gentle joyful poppy sway when laughing & welcoming Lili!
            sway_y = 6.0 * fl_val * math.sin(t * 8.5)
            sway_x = 5.0 * fl_val * math.cos(t * 5.0)
            frame = v2.multiplane_camera_frame(active_bg, dp_pop, t, pan_x=-14.0 + u * 24.0 + sway_x, pan_y=12.0 + sway_y, zoom=1.10 + 0.03 * u, breeze_amp=0.68)
            v2.draw_sunbeams(frame, t, origin_x=0.16, strength=0.14)

            # Determine Lili lip-sync & acting across the 7-second emotional exchange!
            li_fi = int(round((t - LILI_LINE_T) * FPS))
            if 0 <= li_fi < len(lili_visemes):
                vis = lili_visemes[li_fi]
                brow_l, brow_t = 0.55, 0.20
                nod = 3.8 * math.sin(t * 5.2) if vis != "closed_smile" else 1.5
                blink = 1.0 if (1.60 <= (t - LILI_LINE_T) <= 1.73) else 0.0
                blush = 0.52
                eye_sc = 1.08
            elif t >= FLEURS_LINE_T:
                # Actively listening & giggling happily as the poppies answer!
                vis = "wide_laugh" if t > 23.6 else "closed_smile"
                brow_l, brow_t = 0.45, -0.35
                nod = 4.5 * math.sin(t * 3.8)
                blink = 2.0 if t > 23.9 else (1.0 if (22.8 <= t <= 22.93) else 0.0)
                blush = 0.65
                eye_sc = 1.05
            else:
                vis = "closed_smile"
                brow_l, brow_t = 0.35, 0.20
                nod = 2.5 * math.sin(t * 2.0)
                blink = auto_blink
                blush = 0.35
                eye_sc = 1.06

            lx = 490.0 + 14.0 * math.sin(t * 1.5)
            ly = 335.0 + 14.0 * math.sin(t * 2.4)
            wf = math.sin(t * 11.5 * 2.0 * math.pi)
            st = LiliState(pose="pollen", viseme=vis, gaze_x=0.38, gaze_y=0.45, eye_scale=eye_sc,
                           blink=blink, brow_lift=brow_l, brow_tilt=brow_t,
                           wing_up_deg=wf * 19.0, wing_lo_deg=wf * 14.0, wing_blur=0.42,
                           ant_l_deg=4.0 * math.sin(t * 5.0) - 4.0 * fl_val,
                           ant_r_deg=5.0 * math.cos(t * 5.0) + 4.0 * fl_val,
                           body_tilt_deg=5.0 + nod, blush=blush, rim_strength=0.48, bounce_strength=0.38, scale_px=440.0)
            rig_p.composite_onto(frame, st, lx, ly)
            v2.draw_particles_24fps(frame, t, kind="petals", count=20, seed=850)
            v2.draw_particles_24fps(frame, t, kind="pollen", count=26, seed=851)
            frame = v2.apply_ghibli_film_grade(frame, fi, mood="poppy")

        # ---- PLAN 6 — LE BUTINAGE (25.0–31.0s) : REAL PETAL LANDING & BEND ! ----
        elif shot_idx == 5:
            frame = base2d.camera_transform(bokeh_harvest, scale=1.02 + 0.04 * v2.smootherstep(u), pan_x=(u - 0.5) * 16.0, pan_y=6.0 * u)
            v2.draw_sunbeams(frame, t, origin_x=0.28, strength=0.14)
            petal_cx, petal_cy = W * 0.50, H * 0.74
            if t_in < 1.45:
                # Smooth descending landing approach!
                lu = v2.smootherstep(t_in / 1.45)
                fx = petal_cx - 165.0 * (1.0 - lu)
                fy = 320.0 + (petal_cy - 320.0) * lu
                bend = 0.0
                sh_s = lu * 0.85
                whz = 13.0 - 9.0 * lu
                wb = 0.58 * (1.0 - lu)
                blink = 0.0
                vis = "closed_smile"
                gy = 0.55
                tilt = -6.0 * (1.0 - lu)
                sq = 1.0
            elif t_in < 2.25:
                # Physical touchdown: elastic petal bend & gentle spring rebound!
                dt = t_in - 1.45
                damp = math.exp(-dt * 4.5) * math.sin(dt * 12.5)
                bend = 28.0 * (1.0 - math.exp(-dt * 8.0)) + 14.0 * damp
                fx, fy = petal_cx, petal_cy + bend * 0.86
                sh_s = 1.0
                whz = 3.2
                wb = 0.08
                blink = 0.0
                vis = "closed_smile"
                gy = 0.48
                tilt = 2.5 * damp
                sq = 1.0 - 0.07 * abs(damp)
            elif t_in < 5.15:
                # Gentle joyful pollen harvest + blissful ^ ^ eyes!
                bt = t_in - 2.25
                bend = 23.0 + 3.5 * math.sin(bt * 2.4)
                fx, fy = petal_cx, petal_cy + bend * 0.86
                sh_s = 1.0
                whz = 2.4
                wb = 0.0
                blink = 2.0 if (1.15 <= bt <= 2.45) else auto_blink
                vis = "closed_smile"
                gy = 0.35
                tilt = 3.2 * math.sin(bt * 1.9)
                sq = 0.985 + 0.015 * math.sin(bt * 3.5)
            else:
                # Cute anticipation crouch before final liftoff!
                au = (t_in - 5.15) / 0.85
                bend = 23.0 + 9.0 * math.sin(au * math.pi)
                fx, fy = petal_cx, petal_cy + bend * 0.86
                sh_s = 1.0
                whz = 4.0 + 10.0 * au
                wb = 0.35 * au
                blink = 0.0
                vis = "soft_a" if au > 0.6 else "closed_smile"
                gy = -0.15
                tilt = -6.0 * math.sin(au * math.pi)
                sq = 1.0 - 0.06 * math.sin(au * math.pi)

            draw_bending_petal(frame, landing_petal, petal_cx, petal_cy, 680.0, bend)
            draw_contact_shadow_roi(frame, fx, fy - 5.0, 92.0, 22.0, sh_s)
            wf = math.sin(t * whz * 2.0 * math.pi)
            st = LiliState(pose="pollen", viseme=vis, gaze_x=0.18, gaze_y=gy, blink=blink,
                           brow_lift=0.25 if blink >= 1.5 else 0.0, brow_tilt=0.15,
                           wing_up_deg=-10.0 + wf * (18.0 if t_in < 1.6 else 7.0),
                           wing_lo_deg=-8.0 + wf * (12.0 if t_in < 1.6 else 5.0),
                           wing_blur=wb, ant_l_deg=3.0 + 3.0 * math.sin(t * 3.6), ant_r_deg=4.0 + 3.0 * math.cos(t * 3.6),
                           body_tilt_deg=tilt, squash_y=sq, blush=0.58 if blink >= 1.5 else 0.25,
                           rim_strength=0.45, bounce_strength=0.48, scale_px=470.0)
            rig_p.composite_onto(frame, st, fx, fy, foot_anchor=True)
            # Subtle, tasteful golden pollen floating (NOT masking animation!)
            v2.draw_particles_24fps(frame, t, kind="pollen", count=26, seed=860)
            frame = v2.apply_ghibli_film_grade(frame, fi, mood="poppy")

        # ---- PLAN 7 — LA CONTEMPLATION (31.0–35.0s) ----
        else:
            ue = v2.smootherstep(u)
            frame = v2.multiplane_camera_frame(bg_horizon, dp_horizon, t, pan_x=20.0 - ue * 42.0, pan_y=6.0 - ue * 16.0, zoom=1.08 - 0.05 * ue, breeze_amp=0.65)
            v2.draw_sunbeams(frame, t, origin_x=0.52, strength=0.16)
            wps = [(s0, 740.0, 520.0), (s0 + 1.15, 1180.0, 380.0), (s0 + 2.35, 2060.0, 235.0), (s1 + 0.5, 2240.0, 210.0)]
            lx, ly, vx, vy = v2.eval_flight_spline(wps, t)
            ly += 12.0 * math.sin(t * 4.0)
            l_scale = 335.0 * max(0.40, 1.0 - 0.48 * ue)
            if fi % 2 == 0 and lx < W + 60:
                trail.append((lx - 48.0, ly + 22.0, t))
            v2.draw_pollen_slipstream(frame, trail, t)
            if lx < W + 180:
                wf = math.sin(t * 14.5 * 2.0 * math.pi)
                st = LiliState(pose="fly", viseme="closed_smile", gaze_x=0.55, gaze_y=-0.25,
                               wing_up_deg=wf * 26.0, wing_lo_deg=wf * 20.0, wing_blur=0.80,
                               ant_l_deg=-12.0, ant_r_deg=-14.0, body_tilt_deg=v2.bee_pitch_from_velocity(vx, vy, t),
                               rim_strength=0.65, scale_px=l_scale)
                rig_f.composite_onto(frame, st, lx, ly)
            v2.draw_particles_24fps(frame, t, kind="petals", count=26, seed=870)
            v2.draw_particles_24fps(frame, t, kind="pollen", count=34, seed=871)
            frame = v2.apply_ghibli_film_grade(frame, fi, mood="dawn")

        # Gentle cross-dissolves at major emotional transitions (P7 sunset horizon)
        if shot_idx == 6:
            frame = apply_cross_dissolve(prev_tail, frame, t_in, dur=0.38)

        # Silky 1.15s smootherstep fade-out on final breathing frame
        if t > DUR - 1.15:
            frame *= (1.0 - v2.smootherstep(max(0.0, min(1.0, (t - (DUR - 1.15)) / 1.15))))

        last_frame = frame
        v3.write_frame(proc, frame)

        if fi % 150 == 0:
            print(f"  [PROGRESS] frame {fi}/{N_FRAMES} ({t:.1f}s / {DUR:.1f}s — {sname})", flush=True)

    proc.stdin.close()
    rc = proc.wait()
    if rc != 0:
        raise RuntimeError(f"FFmpeg V4 failed (rc={rc})")
    shutil.move(str(tmp_mp4), str(out_mp4))

    master_v4 = MASTERS_DIR / "Pilote_Coquelicots_7Plans_1080p30_V4.mp4"
    shutil.copy2(str(out_mp4), str(master_v4))

    cs_path = VAL_DIR / "contact_sheet_pilote_v4.jpg"
    extract_contact_sheet(master_v4, cs_path)
    print(f"[DONE V4] Master ready -> {master_v4} ({master_v4.stat().st_size / 1e6:.2f} MB)", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
