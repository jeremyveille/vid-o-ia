"""
qa_v6_suite.py — Black-box Automated Acceptance & Regression QA Suite for L'Abeille Voyageuse V6.

Modes:
  --mode preservation : Verify all 205+ preserved baseline assets match baseline_preservation.json
                        and verify git HEAD/status has no unrequested edits/pushes + R5 local-only guard.
  --mode rig_check    : Static AST/regex guard (zero _make_blank_face / PIL geometric eyes / forbidden libs),
                        pose_library/manifest.json schema + 16-part coverage, hat_max_diff < 1e-4,
                        eye-ROI SSIM on eyes_visible==True, decoupled On 1s vs On 2s/3s clock tests,
                        and LivingSceneStage smoke verification.
  --mode test5s       : Gate 1 (Test_Animation_5s_Butinage_1080p30.mp4) full ffprobe, ffmpeg decode,
                        loudness/TP, mid_black==0, cuts.json-aware flash & dual freeze checks,
                        and <=250KB contact sheet + face/eye/petal close-up strip.
  --mode pilot_v6     : Gate 2 (Pilote_Coquelicots_7Plans_1080p30_V6.mp4) full technical QA,
                        living multiplane depth-band motion check, handoff/ validation
                        (sc_05_raw, sc_06_raw, stem_*_v6.wav, handoff_timings.json),
                        lip-sync correlation (lag<=1f, silent<5%), and <=250KB visual sheets.
  --mode full_film    : Full V6 master + sc_01..sc_20 + credits_final QA: preservation check,
                        per-scene A/V duration lock (<=1/30s), Scenes 05-06 non-duplication check,
                        multi-scene A/V sync offset at Scenes 01, 06, 15, 20, lip-sync correlation,
                        loudness/clipping/decode integrity, and <=250KB multi-scene contact sheets.

Constraint: Uses ONLY .venv-installed packages (cv2, PIL, numpy, wave, ast, hashlib, json, stdlib).
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import re
import subprocess
import sys
import wave
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
PRODUCTION_DIR = HERE.parent
PROJECT_DIR = PRODUCTION_DIR.parent
WORKSPACE_ROOT = PROJECT_DIR.parent

REPORTS_DIR = HERE / "validation_reports"
REPORTS_DIR.mkdir(parents=True, exist_ok=True)
BASELINE_JSON = REPORTS_DIR / "baseline_preservation.json"

POSE_LIB_DIR = PRODUCTION_DIR / "pose_library"
POSE_MANIFEST = POSE_LIB_DIR / "manifest.json"
DECOUPAGE_JSON = PRODUCTION_DIR / "scenario" / "DECOUPAGE_20_SCENES_FINAL.json"

TEST5S_DIR = PRODUCTION_DIR / "scenes" / "test_5s_butinage"
TEST5S_VIDEO = PRODUCTION_DIR / "masters" / "Test_Animation_5s_Butinage_1080p30.mp4"

PILOT_V6_DIR = PRODUCTION_DIR / "scenes" / "pilote_coquelicots_v6"
PILOT_V6_HANDOFF = PILOT_V6_DIR / "handoff"
PILOT_V6_VIDEO = PRODUCTION_DIR / "masters" / "Pilote_Coquelicots_7Plans_1080p30_V6.mp4"

FILM_V6_DIR = PRODUCTION_DIR / "scenes" / "film_v6"
FILM_V6_VIDEO = PRODUCTION_DIR / "masters" / "L_Abeille_Voyageuse_Film_Animation_2D_1080p30_V6.mp4"

FAST_HASH_CHUNK = 4 * 1024 * 1024
FORBIDDEN_IMPORTS = {"scipy", "torch", "librosa", "soundfile", "pydub"}
REQUIRED_ORIENTATIONS = [
    "front",
    "three_quarter_r",
    "three_quarter_l",
    "profile_r",
    "profile_l",
    "three_quarter_back_r",
    "three_quarter_back_l",
    "back",
    "high_angle",
    "low_angle",
]
REQUIRED_BASE_PARTS = [
    "torso",
    "head",
    "arm_l",
    "arm_r",
    "leg_l",
    "leg_r",
    "wing_up",
    "wing_lo",
    "ant_l",
    "ant_r",
    "hat",
    "hat_flower",
    "collar",
    "backpack",
    "basket",
]


# ---------------------------------------------------------------------------
# Generic Helpers
# ---------------------------------------------------------------------------

def _load_font(size: int = 16, bold: bool = False) -> ImageFont.ImageFont:
    candidates = (
        ["C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/arialbd.ttf"]
        if bold
        else ["C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/arial.ttf"]
    )
    for fp in candidates:
        if Path(fp).exists():
            try:
                return ImageFont.truetype(fp, size)
            except OSError:
                pass
    return ImageFont.load_default()


def compute_file_hash(path: Path, mode: str) -> str:
    sz = path.stat().st_size
    h = hashlib.sha256()
    if mode == "full_sha256":
        with path.open("rb") as f:
            while True:
                buf = f.read(1024 * 1024)
                if not buf:
                    break
                h.update(buf)
        return h.hexdigest()
    elif mode == "head_mid_tail_4mb_sha256":
        h.update(str(sz).encode("ascii"))
        with path.open("rb") as f:
            h.update(f.read(FAST_HASH_CHUNK))
            mid = max(0, (sz // 2) - (FAST_HASH_CHUNK // 2))
            f.seek(mid)
            h.update(f.read(FAST_HASH_CHUNK))
            tail = max(0, sz - FAST_HASH_CHUNK)
            f.seek(tail)
            h.update(f.read(FAST_HASH_CHUNK))
        return h.hexdigest()
    raise ValueError(f"Unsupported hash_mode: {mode}")


def save_compressed_sheet(img: Image.Image, out_path: Path, max_kb: int = 250) -> float:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    cur = img.convert("RGB")
    max_bytes = max_kb * 1024
    for scale in (1.0, 0.85, 0.72, 0.60):
        work = cur if scale == 1.0 else cur.resize(
            (max(320, int(cur.width * scale)), max(180, int(cur.height * scale))),
            Image.Resampling.LANCZOS,
        )
        for q in (86, 78, 70, 62, 54, 46, 38):
            work.save(out_path, format="JPEG", quality=q, optimize=True)
            if out_path.stat().st_size <= max_bytes:
                return round(out_path.stat().st_size / 1024.0, 2)
    return round(out_path.stat().st_size / 1024.0, 2)


def compute_ssim_np(img_a: np.ndarray, img_b: np.ndarray) -> float:
    """Pure NumPy/OpenCV SSIM on float32 images in [0, 1]."""
    if img_a.ndim == 3:
        a = cv2.cvtColor(img_a.astype(np.float32), cv2.COLOR_RGB2GRAY) if img_a.shape[2] >= 3 else img_a[:, :, 0].astype(np.float32)
    else:
        a = img_a.astype(np.float32)
    if img_b.ndim == 3:
        b = cv2.cvtColor(img_b.astype(np.float32), cv2.COLOR_RGB2GRAY) if img_b.shape[2] >= 3 else img_b[:, :, 0].astype(np.float32)
    else:
        b = img_b.astype(np.float32)
    if a.shape != b.shape:
        b = cv2.resize(b, (a.shape[1], a.shape[0]), interpolation=cv2.INTER_AREA)
    if a.max() > 1.5:
        a = a / 255.0
    if b.max() > 1.5:
        b = b / 255.0
    c1 = 0.01 ** 2
    c2 = 0.03 ** 2
    ksize = (11, 11)
    sigma = 1.5
    mu_a = cv2.GaussianBlur(a, ksize, sigma)
    mu_b = cv2.GaussianBlur(b, ksize, sigma)
    mu_a2 = mu_a * mu_a
    mu_b2 = mu_b * mu_b
    mu_ab = mu_a * mu_b
    sigma_a2 = cv2.GaussianBlur(a * a, ksize, sigma) - mu_a2
    sigma_b2 = cv2.GaussianBlur(b * b, ksize, sigma) - mu_b2
    sigma_ab = cv2.GaussianBlur(a * b, ksize, sigma) - mu_ab
    num = (2.0 * mu_ab + c1) * (2.0 * sigma_ab + c2)
    den = (mu_a2 + mu_b2 + c1) * (sigma_a2 + sigma_b2 + c2)
    ssim_map = num / np.maximum(den, 1e-8)
    return float(np.mean(ssim_map))


def ffprobe_inspect(path: Path) -> dict[str, Any]:
    raw = subprocess.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            "-show_chapters",
            str(path),
        ],
        text=True,
    )
    data = json.loads(raw)
    v = next((s for s in data.get("streams", []) if s.get("codec_type") == "video"), {})
    a = next((s for s in data.get("streams", []) if s.get("codec_type") == "audio"), {})
    fmt = data.get("format", {})
    v_dur = float(v.get("duration", fmt.get("duration", 0.0)) or 0.0)
    a_dur = float(a.get("duration", fmt.get("duration", 0.0)) or 0.0) if a else 0.0
    return {
        "path": str(path),
        "size_bytes": int(fmt.get("size", path.stat().st_size)),
        "format_duration_s": float(fmt.get("duration", 0.0) or 0.0),
        "video": {
            "codec_name": v.get("codec_name"),
            "width": v.get("width"),
            "height": v.get("height"),
            "r_frame_rate": v.get("r_frame_rate"),
            "avg_frame_rate": v.get("avg_frame_rate"),
            "pix_fmt": v.get("pix_fmt"),
            "color_space": v.get("color_space"),
            "color_primaries": v.get("color_primaries"),
            "color_transfer": v.get("color_transfer"),
            "nb_frames": int(v["nb_frames"]) if str(v.get("nb_frames", "")).isdigit() else None,
            "duration_s": v_dur,
        },
        "audio": {
            "present": bool(a),
            "codec_name": a.get("codec_name"),
            "sample_rate": int(a["sample_rate"]) if str(a.get("sample_rate", "")).isdigit() else None,
            "channels": a.get("channels"),
            "bit_rate": int(a["bit_rate"]) if str(a.get("bit_rate", "")).isdigit() else None,
            "duration_s": a_dur,
        },
        "av_duration_diff_s": abs(v_dur - a_dur) if a else None,
        "chapters_count": len(data.get("chapters", [])),
        "chapters": data.get("chapters", []),
    }


def ffmpeg_decode_check(path: Path) -> tuple[bool, str]:
    proc = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(path), "-f", "null", "-"],
        capture_output=True,
        text=True,
    )
    err = proc.stderr.strip()
    return (proc.returncode == 0 and err == ""), err


def ffmpeg_audio_analysis(path: Path) -> dict[str, Any]:
    vol = subprocess.run(
        ["ffmpeg", "-i", str(path), "-af", "volumedetect", "-f", "null", "-"],
        capture_output=True,
        text=True,
    ).stderr
    m_mean = re.search(r"mean_volume:\s*([-\d.]+)\s*dB", vol)
    m_max = re.search(r"max_volume:\s*([-\d.]+)\s*dB", vol)

    ebur = subprocess.run(
        ["ffmpeg", "-i", str(path), "-af", "ebur128=peak=true", "-f", "null", "-"],
        capture_output=True,
        text=True,
    ).stderr
    m_i = re.findall(r"I:\s*([-\d.]+)\s*LUFS", ebur)
    m_lra = re.findall(r"LRA:\s*([-\d.]+)\s*LU", ebur)
    m_tp = re.findall(r"Peak:\s*([-\d.]+)\s*dBFS", ebur)

    return {
        "mean_volume_db": float(m_mean.group(1)) if m_mean else None,
        "max_volume_db": float(m_max.group(1)) if m_max else None,
        "integrated_lufs": float(m_i[-1]) if m_i else None,
        "lra_lu": float(m_lra[-1]) if m_lra else None,
        "true_peak_dbtp": float(m_tp[-1]) if m_tp else None,
    }


def inspect_wav_pcm(path: Path) -> dict[str, Any]:
    with wave.open(str(path), "rb") as wf:
        sr = wf.getframerate()
        ch = wf.getnchannels()
        sw = wf.getsampwidth()
        nf = wf.getnframes()
        dur = nf / float(sr) if sr else 0.0
    return {
        "path": str(path),
        "sample_rate": sr,
        "channels": ch,
        "sampwidth_bytes": sw,
        "n_frames": nf,
        "duration_s": dur,
    }


def load_wav_rms_per_frame(path: Path, n_frames: int, fps: int = 30) -> np.ndarray:
    with wave.open(str(path), "rb") as wf:
        sr = wf.getframerate()
        ch = wf.getnchannels()
        sw = wf.getsampwidth()
        raw = wf.readframes(wf.getnframes())
    dtype = np.int16 if sw == 2 else np.int32
    scale = 32768.0 if sw == 2 else 2147483648.0
    pcm = np.frombuffer(raw, dtype=dtype).astype(np.float32) / scale
    if ch > 1:
        pcm = pcm.reshape(-1, ch).mean(axis=1)
    hop = max(1, sr // fps)
    out = np.zeros(n_frames, dtype=np.float32)
    for i in range(n_frames):
        seg = pcm[i * hop : (i + 1) * hop]
        if seg.size:
            out[i] = float(np.sqrt(np.mean(seg * seg)))
    return out


def load_cuts_manifest(cuts_path: Path | None) -> dict[str, Any]:
    if not cuts_path or not cuts_path.exists():
        return {}
    return json.loads(cuts_path.read_text(encoding="utf-8"))


def _frame_in_ranges(idx: int, ranges: list[dict[str, Any]], pad: int = 0) -> bool:
    for r in ranges:
        s = int(r.get("start_frame", 0)) - pad
        e = int(r.get("end_frame", -1)) + pad
        if s <= idx <= e:
            return True
    return False


def analyze_video_frames(
    video_path: Path,
    cuts: dict[str, Any] | None = None,
    check_multiplane_bands: bool = False,
    collect_frames_at: list[int] | None = None,
    compute_mouth_roi_deltas: bool = False,
) -> dict[str, Any]:
    cuts = cuts or {}
    hard_cuts = set(int(c) for c in cuts.get("hard_cuts", []))
    fade_windows = cuts.get("fade_windows", [])
    holds = cuts.get("intentional_holds", cuts.get("still_holds", []))
    roi_map = {int(e["frame"]): e for e in cuts.get("subject_roi_timeline", []) if "frame" in e}

    collect_set = set(collect_frames_at or [])
    collected: dict[int, np.ndarray] = {}

    cap = cv2.VideoCapture(str(video_path))
    total_est = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0

    prev_small = None
    prev_full = None
    prev_roi_gray = None

    mid_black_frames: list[int] = []
    unexpected_flashes: list[dict[str, Any]] = []
    full_diffs: list[float] = []

    consec_full_freeze = 1
    max_full_freeze = 1
    full_freeze_violations: list[dict[str, int]] = []

    consec_roi_freeze = 1
    max_roi_freeze = 1
    roi_freeze_violations: list[dict[str, int]] = []

    band_sky_diffs: list[float] = []
    band_mid_diffs: list[float] = []
    band_fg_diffs: list[float] = []

    mouth_roi_deltas: list[float] = []

    idx = 0
    while True:
        ok, bgr = cap.read()
        if not ok:
            break
        if idx in collect_set:
            collected[idx] = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)

        small = cv2.resize(bgr, (320, 180), interpolation=cv2.INTER_AREA).astype(np.float32)
        luma = float(small.mean())

        in_fade = _frame_in_ranges(idx, fade_windows, pad=2)
        in_hold = _frame_in_ranges(idx, holds, pad=0)
        at_cut = any(abs(idx - hc) <= 1 for hc in hard_cuts)

        if 15 <= idx <= max(15, total_est - 16) and not in_fade and luma < 4.0:
            mid_black_frames.append(idx)

        if prev_small is not None:
            fd = float(np.abs(small - prev_small).mean())
            full_diffs.append(fd)
            if fd > 28.0 and not at_cut and not in_fade:
                unexpected_flashes.append({"frame": idx, "delta": round(fd, 2)})

            if fd < 0.05 and not in_hold and not in_fade:
                consec_full_freeze += 1
                if consec_full_freeze > max_full_freeze:
                    max_full_freeze = consec_full_freeze
                if consec_full_freeze == 4:
                    full_freeze_violations.append({"start_frame": idx - 3, "frame": idx})
            else:
                consec_full_freeze = 1

            if check_multiplane_bands:
                # Top 20% sky/clouds, mid 40% flora/water, bottom 25% foreground
                band_sky_diffs.append(float(np.abs(small[:36, :] - prev_small[:36, :]).mean()))
                band_mid_diffs.append(float(np.abs(small[54:126, :] - prev_small[54:126, :]).mean()))
                band_fg_diffs.append(float(np.abs(small[135:, :] - prev_small[135:, :]).mean()))

        # Subject ROI & mouth ROI telemetry checks
        roi_entry = roi_map.get(idx)
        if roi_entry and "bbox" in roi_entry:
            x0, y0, x1, y1 = [int(v) for v in roi_entry["bbox"]]
            x0, y0 = max(0, x0), max(0, y0)
            x1, y1 = min(bgr.shape[1], x1), min(bgr.shape[0], y1)
            if x1 > x0 + 8 and y1 > y0 + 8:
                cur_roi = cv2.cvtColor(bgr[y0:y1, x0:x1], cv2.COLOR_BGR2GRAY).astype(np.float32)
                if prev_roi_gray is not None and prev_roi_gray.shape == cur_roi.shape and roi_entry.get("active_acting", False) and not in_hold and not at_cut:
                    rd = float(np.abs(cur_roi - prev_roi_gray).mean())
                    if rd < 0.08:
                        consec_roi_freeze += 1
                        if consec_roi_freeze > max_roi_freeze:
                            max_roi_freeze = consec_roi_freeze
                        if consec_roi_freeze == 4:
                            roi_freeze_violations.append({"start_frame": idx - 3, "frame": idx})
                    else:
                        consec_roi_freeze = 1
                else:
                    consec_roi_freeze = 1
                prev_roi_gray = cur_roi

            if compute_mouth_roi_deltas and prev_full is not None and "mouth_roi" in roi_entry and roi_entry["mouth_roi"]:
                mx0, my0, mx1, my1 = [int(v) for v in roi_entry["mouth_roi"]]
                mx0, my0 = max(0, mx0), max(0, my0)
                mx1, my1 = min(bgr.shape[1], mx1), min(bgr.shape[0], my1)
                if mx1 > mx0 + 4 and my1 > my0 + 4:
                    md = float(np.abs(bgr[my0:my1, mx0:mx1].astype(np.float32) - prev_full[my0:my1, mx0:mx1].astype(np.float32)).mean())
                    mouth_roi_deltas.append(md)
                else:
                    mouth_roi_deltas.append(0.0)
            elif compute_mouth_roi_deltas:
                mouth_roi_deltas.append(0.0)
        else:
            prev_roi_gray = None
            consec_roi_freeze = 1
            if compute_mouth_roi_deltas:
                mouth_roi_deltas.append(0.0)

        prev_small = small
        if compute_mouth_roi_deltas:
            prev_full = bgr
        idx += 1

    cap.release()

    arr = np.array(full_diffs, dtype=np.float32) if full_diffs else np.zeros(1, dtype=np.float32)
    res: dict[str, Any] = {
        "frames_decoded": idx,
        "fps_reported": fps,
        "mid_black_frames": len(mid_black_frames),
        "mid_black_indices": mid_black_frames[:20],
        "unexpected_flashes": len(unexpected_flashes),
        "unexpected_flash_details": unexpected_flashes[:20],
        "max_consecutive_full_freeze_frames": max_full_freeze,
        "full_freeze_violations": full_freeze_violations[:20],
        "max_consecutive_roi_freeze_frames": max_roi_freeze,
        "roi_freeze_violations": roi_freeze_violations[:20],
        "frame_diff_mean": round(float(arr.mean()), 3),
        "frame_diff_p95": round(float(np.percentile(arr, 95)), 3),
        "frame_diff_max": round(float(arr.max()), 3),
        "collected_frames": collected,
    }
    if check_multiplane_bands:
        res["multiplane_bands"] = {
            "sky_mean_diff": round(float(np.mean(band_sky_diffs)) if band_sky_diffs else 0.0, 4),
            "midground_mean_diff": round(float(np.mean(band_mid_diffs)) if band_mid_diffs else 0.0, 4),
            "foreground_mean_diff": round(float(np.mean(band_fg_diffs)) if band_fg_diffs else 0.0, 4),
            "band_sky_series": band_sky_diffs,
            "band_mid_series": band_mid_diffs,
            "band_fg_series": band_fg_diffs,
        }
    if compute_mouth_roi_deltas:
        res["mouth_roi_deltas"] = mouth_roi_deltas
    return res


def check_lipsync_correlation(
    audio_rms: np.ndarray,
    mouth_activity: np.ndarray,
    dialogue_windows: list[dict[str, Any]],
) -> dict[str, Any]:
    """
    Checks lip-sync lag <= 1 frame during speech windows and silent < 5% open outside speech.
    """
    n = min(len(audio_rms), len(mouth_activity))
    if n < 6:
        return {"evaluated": False, "reason": "insufficient_frames"}

    a = audio_rms[:n].astype(np.float32)
    m = mouth_activity[:n].astype(np.float32)

    speech_mask = np.zeros(n, dtype=bool)
    for w in dialogue_windows:
        s = max(0, int(w.get("start_frame", 0)))
        e = min(n, int(w.get("end_frame", 0)) + 1)
        speech_mask[s:e] = True

    if not speech_mask.any():
        # Fallback: infer speech where RMS > 15% of max
        speech_mask = a > (float(a.max()) * 0.15 if a.max() > 0 else 1.0)

    # Cross-correlation over lags -5..+5 during speech windows
    a_sp = a[speech_mask]
    m_sp = m[speech_mask]
    best_lag = 0
    best_corr = -1.0
    if a_sp.std() > 1e-6 and m_sp.std() > 1e-6:
        a_n = (a - a.mean()) / (a.std() + 1e-6)
        m_n = (m - m.mean()) / (m.std() + 1e-6)
        for lag in range(-5, 6):
            if lag >= 0:
                aa = a_n[: n - lag]
                mm = m_n[lag:]
                mask = speech_mask[: n - lag]
            else:
                aa = a_n[-lag:]
                mm = m_n[: n + lag]
                mask = speech_mask[-lag:]
            if mask.sum() < 4:
                continue
            corr = float(np.mean(aa[mask] * mm[mask]))
            if corr > best_corr:
                best_corr = corr
                best_lag = lag

    silent_mask = ~speech_mask
    if silent_mask.any():
        # Mouth considered open if > 0.15 normalized mouth_open
        silent_open_pct = float((m[silent_mask] > 0.15).mean() * 100.0)
    else:
        silent_open_pct = 0.0

    passed = abs(best_lag) <= 1 and silent_open_pct < 5.0
    return {
        "evaluated": True,
        "best_lag_frames": best_lag,
        "peak_correlation": round(best_corr, 4),
        "silent_mouth_open_pct": round(silent_open_pct, 2),
        "pass": passed,
    }


def make_contact_sheet_image(
    frames_with_labels: list[tuple[str, np.ndarray]],
    title: str,
    cols: int = 4,
    thumb_w: int = 420,
    thumb_h: int = 236,
) -> Image.Image:
    rows = max(1, (len(frames_with_labels) + cols - 1) // cols)
    pad_top = 48
    cell_label_h = 24
    canvas = Image.new("RGB", (cols * thumb_w + 20, pad_top + rows * (thumb_h + cell_label_h) + 12), (20, 20, 24))
    dr = ImageDraw.Draw(canvas)
    f_title = _load_font(20, bold=True)
    f_lbl = _load_font(13, bold=False)
    dr.text((14, 12), title, font=f_title, fill=(250, 232, 185))
    for i, (lbl, rgb) in enumerate(frames_with_labels):
        r, c = i // cols, i % cols
        x0 = 10 + c * thumb_w
        y0 = pad_top + r * (thumb_h + cell_label_h)
        dr.text((x0 + 4, y0 + 2), lbl, font=f_lbl, fill=(225, 225, 230))
        im = Image.fromarray(rgb).resize((thumb_w - 8, thumb_h - 4), Image.Resampling.LANCZOS)
        canvas.paste(im, (x0 + 4, y0 + cell_label_h))
    return canvas


def build_closeup_strip(
    frames: dict[int, np.ndarray],
    cuts: dict[str, Any],
    sample_indices: list[int],
    title: str,
) -> Image.Image:
    roi_map = {int(e["frame"]): e for e in cuts.get("subject_roi_timeline", []) if "frame" in e}
    crops: list[tuple[str, np.ndarray]] = []
    for fidx in sample_indices:
        rgb = frames.get(fidx)
        if rgb is None:
            continue
        h, w = rgb.shape[:2]
        entry = roi_map.get(fidx, {})
        bbox = entry.get("bbox")
        if bbox and len(bbox) == 4:
            x0, y0, x1, y1 = [int(v) for v in bbox]
            bw, bh = max(80, x1 - x0), max(80, y1 - y0)
            cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
            pad_w, pad_h = int(bw * 0.75), int(bh * 0.75)
            cx0, cy0 = max(0, cx - pad_w), max(0, cy - pad_h)
            cx1, cy1 = min(w, cx + pad_w), min(h, cy + pad_h)
        else:
            cx0, cy0, cx1, cy1 = int(w * 0.28), int(h * 0.18), int(w * 0.72), int(h * 0.85)
        crop = rgb[cy0:cy1, cx0:cx1]
        crops.append((f"f={fidx} ({fidx/30.0:.2f}s)", crop))
        petal_roi = entry.get("petal_contact_roi")
        if petal_roi and len(petal_roi) == 4:
            px0, py0, px1, py1 = [max(0, int(v)) for v in petal_roi]
            px1, py1 = min(w, px1), min(h, py1)
            if px1 > px0 + 16 and py1 > py0 + 16:
                crops.append((f"f={fidx} petal/contact", rgb[py0:py1, px0:px1]))

    if not crops:
        crops = [("no_frames", np.zeros((240, 320, 3), dtype=np.uint8))]
    return make_contact_sheet_image(crops, title, cols=min(4, len(crops)), thumb_w=360, thumb_h=270)


# ---------------------------------------------------------------------------
# Mode 1: Preservation & R5 Safety Check
# ---------------------------------------------------------------------------

def run_preservation_mode() -> dict[str, Any]:
    print("=== MODE: PRESERVATION & R5 REPO SAFETY ===")
    if not BASELINE_JSON.exists():
        return {"mode": "preservation", "pass": False, "error": f"Missing {BASELINE_JSON}"}

    baseline = json.loads(BASELINE_JSON.read_text(encoding="utf-8"))
    missing: list[str] = []
    size_mismatch: list[dict[str, Any]] = []
    hash_mismatch: list[dict[str, Any]] = []
    mtime_changed: list[str] = []
    verified = 0

    for entry in baseline["files"]:
        rel = entry["relpath"]
        p = WORKSPACE_ROOT / rel
        if not p.exists():
            missing.append(rel)
            continue
        st = p.stat()
        if st.st_size != entry["size"]:
            size_mismatch.append({"relpath": rel, "expected": entry["size"], "actual": st.st_size})
            continue
        actual_hash = compute_file_hash(p, entry["hash_mode"])
        if actual_hash != entry["sha256"]:
            hash_mismatch.append({"relpath": rel, "expected": entry["sha256"], "actual": actual_hash})
            continue
        if st.st_mtime_ns != entry["mtime_ns"]:
            mtime_changed.append(rel)
        verified += 1

    # Git checks
    git_head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=WORKSPACE_ROOT, text=True).strip()
    git_log1 = subprocess.check_output(["git", "log", "-1", "--oneline"], cwd=WORKSPACE_ROOT, text=True).strip()
    git_status_s = subprocess.check_output(["git", "status", "-s"], cwd=WORKSPACE_ROOT, text=True)
    git_status_sb = subprocess.check_output(["git", "status", "-sb"], cwd=WORKSPACE_ROOT, text=True).splitlines()[0]

    preserved_set = {e["relpath"] for e in baseline["files"]}
    git_modified_preserved = []
    for ln in git_status_s.splitlines():
        if len(ln) > 3:
            st_code = ln[:2]
            rel_p = ln[3:].strip().strip('"')
            if rel_p in preserved_set and st_code.strip() != "??":
                git_modified_preserved.append(ln)

    head_unchanged = git_head == baseline["baseline_git"]["head"]
    ahead_clean = "ahead" not in git_status_sb.lower()

    # R5 static check: no flow_* MCP calls or cloud URLs in V6 scripts
    r5_violations: list[dict[str, Any]] = []
    v6_py_files = list((PRODUCTION_DIR / "v6").glob("*.py")) + list((PRODUCTION_DIR / "scripts").glob("*v6*.py"))
    for pyf in v6_py_files:
        if pyf.name == "qa_v6_suite.py":
            continue
        txt = pyf.read_text(encoding="utf-8", errors="ignore")
        if re.search(r"\bflow_(generate|assemble|edit|extend|narrate|new_project|presenter)\b", txt):
            r5_violations.append({"file": str(pyf), "reason": "forbidden flow_* call"})

    passed = (
        not missing
        and not size_mismatch
        and not hash_mismatch
        and not git_modified_preserved
        and head_unchanged
        and ahead_clean
        and not r5_violations
    )
    report = {
        "mode": "preservation",
        "pass": passed,
        "baseline_file_count": baseline["file_count"],
        "verified_count": verified,
        "missing": missing,
        "size_mismatch": size_mismatch,
        "hash_mismatch": hash_mismatch,
        "mtime_changed_count": len(mtime_changed),
        "mtime_changed_sample": mtime_changed[:10],
        "git": {
            "head_expected": baseline["baseline_git"]["head"],
            "head_actual": git_head,
            "head_unchanged": head_unchanged,
            "log_1": git_log1,
            "status_branch": git_status_sb,
            "ahead_clean": ahead_clean,
            "modified_preserved_files": git_modified_preserved,
        },
        "r5_violations": r5_violations,
    }
    (REPORTS_DIR / "qa_preservation_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"  Verified {verified}/{baseline['file_count']} preserved files | head_unchanged={head_unchanged} | pass={passed}")
    return report


# ---------------------------------------------------------------------------
# Mode 2: Rig Check (Static AST Guard + Manifest + Pixel-Lock + Clocks + Stage)
# ---------------------------------------------------------------------------

def _ast_guard_v6_scripts() -> dict[str, Any]:
    violations: list[dict[str, Any]] = []
    checked_files: list[str] = []
    v6_files = sorted(HERE.glob("*.py"))
    for pyf in v6_files:
        if pyf.name == "qa_v6_suite.py":
            continue
        checked_files.append(pyf.name)
        src = pyf.read_text(encoding="utf-8")
        tree = ast.parse(src, filename=str(pyf))

        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) and node.name == "_make_blank_face":
                violations.append({"file": pyf.name, "line": node.lineno, "rule": "forbidden _make_blank_face definition"})
            elif isinstance(node, ast.Name) and node.id == "_make_blank_face":
                violations.append({"file": pyf.name, "line": node.lineno, "rule": "forbidden _make_blank_face reference"})
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    root_mod = alias.name.split(".")[0]
                    if root_mod in FORBIDDEN_IMPORTS:
                        violations.append({"file": pyf.name, "line": node.lineno, "rule": f"forbidden import {root_mod}"})
            elif isinstance(node, ast.ImportFrom):
                root_mod = (node.module or "").split(".")[0]
                if root_mod in FORBIDDEN_IMPORTS:
                    violations.append({"file": pyf.name, "line": node.lineno, "rule": f"forbidden import {root_mod}"})
            elif isinstance(node, ast.Call):
                fn = node.func
                if isinstance(fn, ast.Name) and fn.id == "_make_blank_face":
                    violations.append({"file": pyf.name, "line": node.lineno, "rule": "forbidden _make_blank_face call"})
                elif isinstance(fn, ast.Attribute):
                    if fn.attr == "_make_blank_face":
                        violations.append({"file": pyf.name, "line": node.lineno, "rule": "forbidden _make_blank_face call"})
                    if pyf.name in ("pose_library_v6.py", "lili_rig_v6.py") and fn.attr in ("ellipse", "arc"):
                        violations.append({"file": pyf.name, "line": node.lineno, "rule": f"forbidden geometric eye call .{fn.attr}()"})

    return {"checked_files": checked_files, "violations": violations, "pass": len(violations) == 0}


def _crop_norm_roi(img: np.ndarray, roi_norm: list[float]) -> np.ndarray:
    h, w = img.shape[:2]
    x0 = max(0, min(w - 1, int(round(roi_norm[0] * w))))
    y0 = max(0, min(h - 1, int(round(roi_norm[1] * h))))
    x1 = max(x0 + 2, min(w, int(round(roi_norm[2] * w))))
    y1 = max(y0 + 2, min(h, int(round(roi_norm[3] * h))))
    return img[y0:y1, x0:x1]


def _tight_alpha_crop(rgba: np.ndarray) -> np.ndarray:
    if rgba.shape[2] < 4:
        return rgba
    ys, xs = np.where(rgba[:, :, 3] > 0.05)
    if ys.size == 0 or xs.size == 0:
        return rgba
    return rgba[ys.min() : ys.max() + 1, xs.min() : xs.max() + 1]


def _check_secondary_sprite_alphas(render_script: Path | None = None, max_corner_alpha: int = 10) -> dict[str, Any]:
    script_path = render_script or (HERE / "render_film_v6.py")
    if not script_path.exists():
        return {"pass": False, "checked_count": 0, "violations": [{"error": f"Missing {script_path}"}]}

    tree = ast.parse(script_path.read_text(encoding="utf-8"), filename=str(script_path))
    sprite_rels: set[str] = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        fn = node.func
        fname = fn.id if isinstance(fn, ast.Name) else (fn.attr if isinstance(fn, ast.Attribute) else "")
        if fname == "get_sec":
            cand_nodes = list(node.args[1:]) + [kw.value for kw in node.keywords]
        elif fname == "SecondaryAnimatedActor":
            cand_nodes = list(node.args) + [kw.value for kw in node.keywords]
        else:
            continue
        for arg in cand_nodes:
            if isinstance(arg, ast.Constant) and isinstance(arg.value, str) and arg.value.lower().endswith(".png"):
                sprite_rels.add(arg.value)

    violations: list[dict[str, Any]] = []
    checked: list[str] = sorted(sprite_rels)
    for rel in checked:
        fp = PROJECT_DIR / rel
        if not fp.exists():
            violations.append({"path": rel, "reason": "missing_file"})
            continue
        with Image.open(fp) as im:
            w, h = im.size
            if im.mode != "RGBA":
                violations.append({"path": rel, "reason": f"non_rgba_mode:{im.mode}"})
                continue
            corners = {
                "tl": int(im.getpixel((0, 0))[3]),
                "tr": int(im.getpixel((w - 1, 0))[3]),
                "bl": int(im.getpixel((0, h - 1))[3]),
                "br": int(im.getpixel((w - 1, h - 1))[3]),
            }
        bad = {k: v for k, v in corners.items() if v > max_corner_alpha}
        if bad:
            violations.append({"path": rel, "reason": f"opaque_corners>{max_corner_alpha}", "corners": corners})

    return {
        "pass": len(violations) == 0,
        "checked_count": len(checked),
        "checked_paths": checked,
        "violations": violations,
    }


def _check_basket_fill_guard(render_script: Path | None = None) -> dict[str, Any]:
    script_path = render_script or (HERE / "render_film_v6.py")
    if not script_path.exists():
        return {"pass": False, "checked_calls": 0, "violations": [{"error": f"Missing {script_path}"}]}

    tree = ast.parse(script_path.read_text(encoding="utf-8"), filename=str(script_path))
    checked_calls = 0
    violations: list[dict[str, Any]] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        fn = node.func
        fname = fn.id if isinstance(fn, ast.Name) else (fn.attr if isinstance(fn, ast.Attribute) else "")
        if fname != "LiliArticulatedPoseV6":
            continue
        checked_calls += 1
        if len(node.args) > 18:
            violations.append({"line": node.lineno, "reason": "positional_pollen_fill_arg_not_allowed"})
        for kw in node.keywords:
            if kw.arg is None:
                violations.append({"line": node.lineno, "reason": "kwargs_unpack_in_LiliArticulatedPoseV6"})
            elif kw.arg == "pollen_fill":
                val = kw.value
                is_zero = (
                    isinstance(val, ast.Constant)
                    and isinstance(val.value, (int, float))
                    and not isinstance(val.value, bool)
                    and float(val.value) == 0.0
                )
                if not is_zero:
                    violations.append({"line": node.lineno, "reason": f"non_zero_or_dynamic_pollen_fill:{ast.unparse(val)}"})

    return {
        "pass": len(violations) == 0,
        "checked_calls": checked_calls,
        "violations": violations,
    }


def _check_lili_viseme_coverage(
    dt_data: dict[str, Any],
    min_gate_frames: int = 10,
    min_ratio: float = 0.60,
) -> dict[str, Any]:
    frame_map = {int(f["frame"]): f for f in dt_data.get("frames", []) if "frame" in f}
    intervals_checked: list[dict[str, Any]] = []
    violations: list[dict[str, Any]] = []

    for iv in dt_data.get("dialogue_intervals", []):
        if iv.get("speaker") != "Lili":
            continue
        sf = int(iv.get("start_frame", 0))
        ef = int(iv.get("end_frame", 0))
        gate_frames = [
            frame_map[fi]
            for fi in range(sf, ef)
            if fi in frame_map and frame_map[fi].get("gate_open") is True
        ]
        gate_cnt = len(gate_frames)
        if gate_cnt < min_gate_frames:
            continue
        non_closed_cnt = sum(
            1
            for f in gate_frames
            if f.get("mouth_viseme", f.get("viseme", "closed")) != "closed"
        )
        ratio = non_closed_cnt / float(gate_cnt)
        entry = {
            "start_frame": sf,
            "end_frame": ef,
            "audio": Path(iv.get("audio_path", "")).name,
            "gate_open_count": gate_cnt,
            "non_closed_count": non_closed_cnt,
            "coverage_ratio": round(ratio, 4),
        }
        intervals_checked.append(entry)
        if ratio < min_ratio:
            violations.append(entry)

    return {
        "evaluated": True,
        "pass": len(violations) == 0,
        "min_gate_frames": min_gate_frames,
        "min_ratio": min_ratio,
        "checked_intervals_count": len(intervals_checked),
        "intervals": intervals_checked,
        "violations": violations,
    }


def run_rig_check_mode() -> dict[str, Any]:
    print("=== MODE: RIG_CHECK ===")
    ast_res = _ast_guard_v6_scripts()
    sec_alpha_res = _check_secondary_sprite_alphas()
    basket_guard_res = _check_basket_fill_guard()
    errors: list[str] = []
    if not ast_res["pass"]:
        errors.append(f"AST guard failed: {ast_res['violations']}")
    if not sec_alpha_res["pass"]:
        errors.append(f"Secondary sprite alpha regression failed: {sec_alpha_res['violations']}")
    if not basket_guard_res["pass"]:
        errors.append(f"Basket fill guard failed: {basket_guard_res['violations']}")

    if not POSE_MANIFEST.exists():
        report = {"mode": "rig_check", "pass": False, "ast_guard": ast_res, "errors": errors + [f"Missing {POSE_MANIFEST}"]}
        (REPORTS_DIR / "qa_rig_check_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
        return report

    manifest = json.loads(POSE_MANIFEST.read_text(encoding="utf-8"))
    schema_errors: list[str] = []
    if manifest.get("version") != "6.0":
        schema_errors.append(f"Expected version '6.0', got {manifest.get('version')}")
    if not isinstance(manifest.get("scale_ref_px"), int) or manifest.get("scale_ref_px", 0) <= 0:
        schema_errors.append("Invalid scale_ref_px")

    orientations = manifest.get("orientations", {})
    missing_orients = [o for o in REQUIRED_ORIENTATIONS if o not in orientations]
    if missing_orients:
        schema_errors.append(f"Missing orientations in manifest: {missing_orients}")

    part_coverage_issues: list[str] = []
    missing_part_files: list[str] = []
    for oname, odata in orientations.items():
        if not isinstance(odata.get("eyes_visible"), bool):
            schema_errors.append(f"{oname}: missing bool eyes_visible")
        if not isinstance(odata.get("z_order"), list) or not odata["z_order"]:
            schema_errors.append(f"{oname}: invalid z_order")
        parts = odata.get("parts", {})
        for pkey in REQUIRED_BASE_PARTS:
            if pkey not in parts:
                part_coverage_issues.append(f"{oname}: missing part '{pkey}'")
        for pkey, pmeta in parts.items():
            fp = POSE_LIB_DIR / pmeta.get("file", "")
            if not fp.is_file():
                missing_part_files.append(f"{oname}.{pkey}: {fp}")
            if not isinstance(pmeta.get("pivot"), list) or len(pmeta["pivot"]) != 2:
                schema_errors.append(f"{oname}.{pkey}: invalid pivot")
        if odata.get("eyes_visible"):
            if not odata.get("canonical_eye_ref"):
                schema_errors.append(f"{oname}: eyes_visible=True requires canonical_eye_ref")
            if not odata.get("eye_roi_norm") or not odata.get("mouth_roi_norm"):
                schema_errors.append(f"{oname}: eyes_visible=True requires eye_roi_norm and mouth_roi_norm")
            for grp in ("eyelids", "mouth_visemes"):
                gdict = odata.get(grp, {})
                if not gdict:
                    part_coverage_issues.append(f"{oname}: missing {grp}")
                for k, rel in gdict.items():
                    if not (POSE_LIB_DIR / rel).is_file():
                        missing_part_files.append(f"{oname}.{grp}.{k}: {rel}")

    if schema_errors or part_coverage_issues or missing_part_files:
        errors.extend(schema_errors + part_coverage_issues + missing_part_files)

    # Runtime tests on PoseBankV6, LiliRigV6, LivingSceneStage
    rig_results: dict[str, Any] = {}
    clock_results: dict[str, Any] = {}
    stage_results: dict[str, Any] = {}

    if str(HERE) not in sys.path:
        sys.path.insert(0, str(HERE))
    try:
        from pose_library_v6 import PoseBankV6  # type: ignore
        from lili_rig_v6 import LiliRigV6, LiliArticulatedPoseV6, quantize_acting_clock  # type: ignore
        from multiplane_v6 import LivingSceneStage, BendingPoppyFlower  # type: ignore

        bank = PoseBankV6(POSE_MANIFEST)
        rig = LiliRigV6(bank)

        for oname, odata in orientations.items():
            o_assets = bank.get_orientation(oname)
            p_base = LiliArticulatedPoseV6(orientation=oname, mouth_open=0.0, blink_amt=0.0, scale_px=420.0)
            p_talk = LiliArticulatedPoseV6(orientation=oname, mouth_open=1.0, blink_amt=0.0, scale_px=420.0)
            p_blink = LiliArticulatedPoseV6(orientation=oname, mouth_open=0.0, blink_amt=1.0, scale_px=420.0)

            rgba_base = rig.render_rgba(p_base)
            rgba_talk = rig.render_rgba(p_talk)
            rgba_blink = rig.render_rgba(p_blink)
            assert rgba_base.ndim == 3 and rgba_base.shape[2] == 4

            # Hat region check: top 22% of tight character bbox (outside face)
            ys, xs = np.where(rgba_base[:, :, 3] > 0.1)
            y_top, y_bot = int(ys.min()), int(ys.max())
            hat_end = y_top + max(8, int((y_bot - y_top) * 0.22))
            hat_diff_talk = float(np.abs(rgba_base[y_top:hat_end, :, :3] - rgba_talk[y_top:hat_end, :, :3]).max())
            hat_diff_blink = float(np.abs(rgba_base[y_top:hat_end, :, :3] - rgba_blink[y_top:hat_end, :, :3]).max())
            hat_max_diff = max(hat_diff_talk, hat_diff_blink)
            if hat_max_diff >= 1e-4:
                errors.append(f"{oname}: hat_max_diff={hat_max_diff:.6f} >= 1e-4")

            o_res: dict[str, Any] = {"hat_max_diff": round(hat_max_diff, 6), "eyes_visible": odata["eyes_visible"]}
            if odata.get("eyes_visible"):
                mouth_delta = float(np.abs(rgba_base[:, :, :3] - rgba_talk[:, :, :3]).max())
                eye_delta = float(np.abs(rgba_base[:, :, :3] - rgba_blink[:, :, :3]).max())
                o_res["mouth_delta"] = round(mouth_delta, 4)
                o_res["eye_delta"] = round(eye_delta, 4)
                if mouth_delta < 0.12:
                    errors.append(f"{oname}: mouth_delta too small ({mouth_delta:.4f})")
                if eye_delta < 0.12:
                    errors.append(f"{oname}: eye_delta too small ({eye_delta:.4f})")

                # Eye-ROI SSIM against canonical_eye_ref
                ref_path = Path(odata["canonical_eye_ref"])
                if not ref_path.is_absolute():
                    cand1 = POSE_LIB_DIR / ref_path
                    cand2 = PROJECT_DIR / ref_path
                    ref_path = cand1 if cand1.exists() else cand2
                if ref_path.exists():
                    ref_im = np.array(Image.open(ref_path).convert("RGBA"), dtype=np.float32) / 255.0
                    if ref_im.shape[:2] == rgba_base.shape[:2]:
                        ref_eye = _crop_norm_roi(ref_im[:, :, :3], odata["eye_roi_norm"])
                        ren_eye = _crop_norm_roi(rgba_base[:, :, :3], odata["eye_roi_norm"])
                    else:
                        ref_tight = _tight_alpha_crop(ref_im)
                        ref_eye = _crop_norm_roi(ref_tight[:, :, :3], odata["eye_roi_norm"])
                        ren_tight = _tight_alpha_crop(rgba_base)
                        ren_eye = _crop_norm_roi(ren_tight[:, :, :3], odata["eye_roi_norm"])
                    ren_eye_rs = cv2.resize(ren_eye, (ref_eye.shape[1], ref_eye.shape[0]), interpolation=cv2.INTER_AREA)
                    ssim_val = compute_ssim_np(ren_eye_rs, ref_eye)
                    o_res["eye_roi_ssim"] = round(ssim_val, 4)
                    if ssim_val < 0.65:
                        errors.append(f"{oname}: eye_roi_ssim={ssim_val:.4f} < 0.65")
                else:
                    errors.append(f"{oname}: missing canonical_eye_ref {ref_path}")

            rig_results[oname] = o_res

        # Decoupled On 1s vs On 2s/3s Clock Tests
        first_orient = "front" if "front" in orientations else next(iter(orientations.keys()))
        def _acting_fn(q_idx: int) -> tuple[float, float]:
            return (0.0, 0.0) if q_idx == 0 else (18.0, 25.0)

        # (a) Static On 1s wings/blink + stepped torso_lean/arm_l via quantize_acting_clock(..., 2)
        p_clock = []
        for fi in (0, 1, 2):
            qi = quantize_acting_clock(fi, 2)
            tl, al = _acting_fn(qi)
            p_clock.append(
                rig.render_rgba(
                    LiliArticulatedPoseV6(
                        orientation=first_orient,
                        frame_idx=fi,
                        acting_step_frames=2,
                        torso_lean_deg=tl,
                        arm_l_deg=al,
                        wing_up_deg=5.0,
                        blink_amt=0.0,
                    )
                )
            )
        f0, f1, f2 = p_clock
        hold_diff = float(np.abs(f0[:, :, :3] - f1[:, :, :3]).max())
        step_diff = float(np.abs(f2[:, :, :3] - f1[:, :, :3]).max())

        # (b) On 3s stepped body fixed (qi=0 across f=0,1,2) vs changing On 1s wing + blink every frame
        tl3, al3 = _acting_fn(quantize_acting_clock(0, 3))
        g0 = rig.render_rgba(LiliArticulatedPoseV6(orientation=first_orient, frame_idx=0, acting_step_frames=3, torso_lean_deg=tl3, arm_l_deg=al3, wing_up_deg=0.0, blink_amt=0.0))
        g1 = rig.render_rgba(LiliArticulatedPoseV6(orientation=first_orient, frame_idx=1, acting_step_frames=3, torso_lean_deg=tl3, arm_l_deg=al3, wing_up_deg=20.0, blink_amt=0.5))
        g2 = rig.render_rgba(LiliArticulatedPoseV6(orientation=first_orient, frame_idx=2, acting_step_frames=3, torso_lean_deg=tl3, arm_l_deg=al3, wing_up_deg=-18.0, blink_amt=1.0))
        on1s_d01 = float(np.abs(g1[:, :, :3] - g0[:, :, :3]).max())
        on1s_d12 = float(np.abs(g2[:, :, :3] - g1[:, :, :3]).max())

        q_ok = (quantize_acting_clock(0, 2) == 0 and quantize_acting_clock(1, 2) == 0 and quantize_acting_clock(2, 2) == 2 and quantize_acting_clock(5, 3) == 3)
        clock_results = {
            "quantize_acting_clock_ok": q_ok,
            "on2s_hold_max_diff": round(hold_diff, 6),
            "on2s_step_max_diff": round(step_diff, 4),
            "on1s_under_on3s_d01": round(on1s_d01, 4),
            "on1s_under_on3s_d12": round(on1s_d12, 4),
        }
        if not q_ok or hold_diff > 1e-4 or step_diff < 0.05 or on1s_d01 < 0.05 or on1s_d12 < 0.05:
            errors.append(f"Decoupled clock check failed: {clock_results}")

        # LivingSceneStage & audio_v6 smoke check
        import audio_v6  # type: ignore

        dummy_bg = np.full((1080, 1920, 3), 0.45, dtype=np.float32)
        stage = LivingSceneStage(bg_rgb=dummy_bg, mood="spring")
        canvas_0 = stage.render_foreground_and_grade(stage.render_backdrop(t=0.0, pan_x=0.0), frame_idx=0, t=0.0, pan_x=0.0)
        canvas_1 = stage.render_foreground_and_grade(stage.render_backdrop(t=0.5, pan_x=25.0), frame_idx=15, t=0.5, pan_x=25.0)
        assert canvas_0.shape == (1080, 1920, 3)
        stage_delta = float(np.abs(canvas_1 - canvas_0).mean())
        flower = BendingPoppyFlower()
        f_img0 = np.zeros((1080, 1920, 3), dtype=np.float32)
        f_img1 = np.zeros((1080, 1920, 3), dtype=np.float32)
        flower.draw_flower_body(f_img0, bend_px=0.0, sway_px=0.0)
        flower.draw_flower_body(f_img1, bend_px=24.0, sway_px=5.0)
        bend_delta = float(np.abs(f_img1 - f_img0).max())
        stage_results = {
            "shape": list(canvas_0.shape),
            "stage_motion_delta": round(stage_delta, 4),
            "poppy_bend_delta": round(bend_delta, 4),
            "audio_v6_loaded": hasattr(audio_v6, "load_smooth_amp") and hasattr(audio_v6, "hysteresis_gate"),
        }
        if bend_delta < 0.05:
            errors.append(f"BendingPoppyFlower bend_delta too small: {bend_delta}")
        if not stage_results["audio_v6_loaded"]:
            errors.append("audio_v6 missing load_smooth_amp or hysteresis_gate")

    except Exception as exc:
        errors.append(f"Rig runtime check error: {type(exc).__name__}: {exc}")

    passed = len(errors) == 0
    report = {
        "mode": "rig_check",
        "pass": passed,
        "ast_guard": ast_res,
        "secondary_sprite_alpha": sec_alpha_res,
        "basket_fill_guard": basket_guard_res,
        "manifest_orientations": list(orientations.keys()),
        "rig_results": rig_results,
        "clock_results": clock_results,
        "stage_results": stage_results,
        "errors": errors,
    }
    (REPORTS_DIR / "qa_rig_check_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"  AST files={len(ast_res['checked_files'])} | orientations={len(orientations)} | errors={len(errors)} | pass={passed}")
    return report


# ---------------------------------------------------------------------------
# Mode 3: Gate 1 — 5-Second Reference Test
# ---------------------------------------------------------------------------

def _validate_common_mp4_specs(probe: dict[str, Any], errors: list[str], label: str) -> None:
    v = probe["video"]
    a = probe["audio"]
    if v["width"] != 1920 or v["height"] != 1080:
        errors.append(f"{label}: resolution {v['width']}x{v['height']} != 1920x1080")
    if v["r_frame_rate"] != "30/1" or v["avg_frame_rate"] != "30/1":
        errors.append(f"{label}: fps r={v['r_frame_rate']} avg={v['avg_frame_rate']} != 30/1 CFR")
    if v["codec_name"] != "h264" or v["pix_fmt"] != "yuv420p":
        errors.append(f"{label}: codec={v['codec_name']} pix_fmt={v['pix_fmt']} expected h264 yuv420p")
    if v.get("color_space") and v["color_space"] != "bt709":
        errors.append(f"{label}: color_space={v['color_space']} != bt709")
    if not a["present"]:
        errors.append(f"{label}: missing audio stream")
    else:
        if a["codec_name"] != "aac" or a["sample_rate"] != 48000 or a["channels"] != 2:
            errors.append(f"{label}: audio {a['codec_name']} {a['sample_rate']}Hz ch={a['channels']} != aac 48000Hz ch=2")
        if probe["av_duration_diff_s"] is not None and probe["av_duration_diff_s"] > (1.0 / 30.0 + 0.005):
            errors.append(f"{label}: A/V duration diff {probe['av_duration_diff_s']:.4f}s > 1/30s")


def run_test5s_mode() -> dict[str, Any]:
    print("=== MODE: TEST5S (GATE 1) ===")
    errors: list[str] = []
    if not TEST5S_VIDEO.exists():
        rep = {"mode": "test5s", "pass": False, "errors": [f"Missing {TEST5S_VIDEO}"]}
        (REPORTS_DIR / "qa_test5s_report.json").write_text(json.dumps(rep, indent=2), encoding="utf-8")
        return rep

    probe = ffprobe_inspect(TEST5S_VIDEO)
    _validate_common_mp4_specs(probe, errors, "test5s")
    if probe["format_duration_s"] < 5.0:
        errors.append(f"test5s duration {probe['format_duration_s']:.3f}s < 5.0s")

    dec_ok, dec_err = ffmpeg_decode_check(TEST5S_VIDEO)
    if not dec_ok:
        errors.append(f"ffmpeg decode errors: {dec_err}")

    loud = ffmpeg_audio_analysis(TEST5S_VIDEO)
    if loud["mean_volume_db"] is None or not (-21.0 <= loud["mean_volume_db"] <= -14.0):
        errors.append(f"mean_volume_db={loud['mean_volume_db']} out of [-21.0, -14.0]")
    if loud["max_volume_db"] is None or loud["max_volume_db"] > -0.5:
        errors.append(f"max_volume_db={loud['max_volume_db']} > -0.5 dB")
    if loud["true_peak_dbtp"] is not None and loud["true_peak_dbtp"] > -1.0:
        errors.append(f"true_peak_dbtp={loud['true_peak_dbtp']} > -1.0 dBTP")

    cuts = load_cuts_manifest(TEST5S_DIR / "cuts.json")
    n_est = probe["video"]["nb_frames"] or int(round(probe["format_duration_s"] * 30))
    sheet_indices = [int(round(p * max(1, n_est - 1))) for p in (0.04, 0.14, 0.28, 0.40, 0.52, 0.66, 0.80, 0.94)]
    strip_indices = [int(round(p * max(1, n_est - 1))) for p in (0.12, 0.30, 0.46, 0.68, 0.88)]
    collect = sorted(set(sheet_indices + strip_indices))

    fa = analyze_video_frames(TEST5S_VIDEO, cuts=cuts, collect_frames_at=collect)
    if fa["mid_black_frames"] != 0:
        errors.append(f"mid_black_frames={fa['mid_black_frames']} != 0")
    if fa["unexpected_flashes"] != 0:
        errors.append(f"unexpected_flashes={fa['unexpected_flashes']} != 0")
    if fa["max_consecutive_full_freeze_frames"] > 3:
        errors.append(f"full-frame freeze > 3f ({fa['max_consecutive_full_freeze_frames']}f)")
    if fa["max_consecutive_roi_freeze_frames"] > 3:
        errors.append(f"subject-ROI active-acting freeze > 3f ({fa['max_consecutive_roi_freeze_frames']}f)")

    frames = fa.pop("collected_frames")
    cs_path = REPORTS_DIR / "test5s_contact_sheet.jpg"
    strip_path = REPORTS_DIR / "face_eye_petal_contact_strip.jpg"
    cs_kb = save_compressed_sheet(
        make_contact_sheet_image(
            [(f"f={i} ({i/30.0:.2f}s)", frames[i]) for i in sheet_indices if i in frames],
            "Gate 1 — Test 5s Butinage Contact Sheet",
        ),
        cs_path,
        max_kb=250,
    )
    strip_kb = save_compressed_sheet(
        build_closeup_strip(frames, cuts, strip_indices, "Gate 1 — Face / Eye / Petal Contact Close-Up Strip"),
        strip_path,
        max_kb=250,
    )

    rep = {
        "mode": "test5s",
        "pass": len(errors) == 0,
        "probe": probe,
        "decode_ok": dec_ok,
        "loudness": loud,
        "frame_audit": fa,
        "artifacts": {
            "contact_sheet": str(cs_path),
            "contact_sheet_kb": cs_kb,
            "closeup_strip": str(strip_path),
            "closeup_strip_kb": strip_kb,
        },
        "errors": errors,
    }
    (REPORTS_DIR / "qa_test5s_report.json").write_text(json.dumps(rep, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"  Duration={probe['format_duration_s']:.2f}s | mean={loud['mean_volume_db']}dB | errors={len(errors)} | pass={rep['pass']}")
    return rep


# ---------------------------------------------------------------------------
# Mode 4: Gate 2 — Pilote Coquelicots V6
# ---------------------------------------------------------------------------

def run_pilot_v6_mode() -> dict[str, Any]:
    print("=== MODE: PILOT_V6 (GATE 2) ===")
    errors: list[str] = []
    if not PILOT_V6_VIDEO.exists():
        rep = {"mode": "pilot_v6", "pass": False, "errors": [f"Missing {PILOT_V6_VIDEO}"]}
        (REPORTS_DIR / "qa_pilot_v6_report.json").write_text(json.dumps(rep, indent=2), encoding="utf-8")
        return rep

    probe = ffprobe_inspect(PILOT_V6_VIDEO)
    _validate_common_mp4_specs(probe, errors, "pilot_v6")
    if not (33.5 <= probe["format_duration_s"] <= 36.5):
        errors.append(f"pilot_v6 duration {probe['format_duration_s']:.2f}s outside [33.5, 36.5]")

    dec_ok, dec_err = ffmpeg_decode_check(PILOT_V6_VIDEO)
    if not dec_ok:
        errors.append(f"ffmpeg decode errors: {dec_err}")

    loud = ffmpeg_audio_analysis(PILOT_V6_VIDEO)
    if loud["mean_volume_db"] is None or not (-21.0 <= loud["mean_volume_db"] <= -14.0):
        errors.append(f"mean_volume_db={loud['mean_volume_db']} out of [-21.0, -14.0]")
    if loud["integrated_lufs"] is not None and not (-18.5 <= loud["integrated_lufs"] <= -14.5):
        errors.append(f"integrated_lufs={loud['integrated_lufs']} out of [-18.5, -14.5]")
    if loud["true_peak_dbtp"] is not None and loud["true_peak_dbtp"] > -1.0:
        errors.append(f"true_peak_dbtp={loud['true_peak_dbtp']} > -1.0 dBTP")

    cuts = load_cuts_manifest(PILOT_V6_DIR / "cuts.json")
    n_est = probe["video"]["nb_frames"] or int(round(probe["format_duration_s"] * 30))
    # Sample 12 frames covering all 7 plans (0-4, 4-9, 9-13, 13-18, 18-25, 25-31, 31-35s)
    sheet_times = [1.5, 3.2, 5.5, 7.8, 10.5, 12.2, 15.0, 17.0, 20.5, 23.0, 27.5, 33.0]
    sheet_indices = [min(n_est - 1, max(0, int(round(t * 30)))) for t in sheet_times]
    strip_indices = [min(n_est - 1, max(0, int(round(t * 30)))) for t in (10.5, 20.5, 22.5, 27.0, 28.5, 30.0)]
    collect = sorted(set(sheet_indices + strip_indices))

    fa = analyze_video_frames(
        PILOT_V6_VIDEO,
        cuts=cuts,
        check_multiplane_bands=True,
        collect_frames_at=collect,
        compute_mouth_roi_deltas=True,
    )
    if fa["mid_black_frames"] != 0:
        errors.append(f"mid_black_frames={fa['mid_black_frames']} != 0")
    if fa["unexpected_flashes"] != 0:
        errors.append(f"unexpected_flashes={fa['unexpected_flashes']} != 0")
    if fa["max_consecutive_full_freeze_frames"] > 3:
        errors.append(f"full-frame freeze > 3f ({fa['max_consecutive_full_freeze_frames']}f)")
    if fa["max_consecutive_roi_freeze_frames"] > 3:
        errors.append(f"subject-ROI freeze > 3f ({fa['max_consecutive_roi_freeze_frames']}f)")

    mb = fa["multiplane_bands"]
    if mb["sky_mean_diff"] <= 0.02 or mb["midground_mean_diff"] <= 0.05 or mb["foreground_mean_diff"] <= 0.05:
        errors.append(f"Living multiplane motion too low: sky={mb['sky_mean_diff']}, mid={mb['midground_mean_diff']}, fg={mb['foreground_mean_diff']}")

    # Handoff verification
    handoff_res: dict[str, Any] = {}
    req_handoff = [
        "sc_05_raw.mp4",
        "sc_06_raw.mp4",
        "stem_bgm_v6.wav",
        "stem_vo_lili_v6.wav",
        "stem_vo_fleurs_v6.wav",
        "stem_sfx_amb_v6.wav",
        "handoff_timings.json",
    ]
    missing_h = [f for f in req_handoff if not (PILOT_V6_HANDOFF / f).exists()]
    if missing_h:
        errors.append(f"Missing handoff files: {missing_h}")
        handoff_res["missing"] = missing_h
    else:
        pr5 = ffprobe_inspect(PILOT_V6_HANDOFF / "sc_05_raw.mp4")
        pr6 = ffprobe_inspect(PILOT_V6_HANDOFF / "sc_06_raw.mp4")
        for lbl, pr in (("sc_05_raw", pr5), ("sc_06_raw", pr6)):
            if pr["video"]["width"] != 1920 or pr["video"]["height"] != 1080 or pr["video"]["r_frame_rate"] != "30/1":
                errors.append(f"{lbl}: invalid resolution/fps")
            dok, derr = ffmpeg_decode_check(Path(pr["path"]))
            if not dok:
                errors.append(f"{lbl} decode error: {derr}")
            # Confirm unfaded boundaries
            c = cv2.VideoCapture(pr["path"])
            ok0, f_start = c.read()
            nf_c = int(c.get(cv2.CAP_PROP_FRAME_COUNT))
            c.set(cv2.CAP_PROP_POS_FRAMES, max(0, nf_c - 1))
            ok1, f_end = c.read()
            c.release()
            if lbl == "sc_05_raw" and ok1 and float(f_end.mean()) < 15.0:
                errors.append(f"sc_05_raw end frame faded to black (luma={float(f_end.mean()):.1f})")
            if lbl == "sc_06_raw":
                if ok0 and float(f_start.mean()) < 15.0:
                    errors.append(f"sc_06_raw start frame faded to black (luma={float(f_start.mean()):.1f})")
                if ok1 and float(f_end.mean()) < 15.0:
                    errors.append(f"sc_06_raw end frame faded to black (luma={float(f_end.mean()):.1f})")

        total_vid_dur = pr5["video"]["duration_s"] + pr6["video"]["duration_s"]
        stems = {}
        for st_name in ("stem_bgm_v6.wav", "stem_vo_lili_v6.wav", "stem_vo_fleurs_v6.wav", "stem_sfx_amb_v6.wav"):
            wi = inspect_wav_pcm(PILOT_V6_HANDOFF / st_name)
            if wi["sample_rate"] != 48000 or wi["sampwidth_bytes"] != 2:
                errors.append(f"{st_name}: expected 48kHz 16-bit PCM, got {wi['sample_rate']}Hz {wi['sampwidth_bytes']*8}bit")
            if abs(wi["duration_s"] - total_vid_dur) > (1.0 / 30.0 + 0.01):
                errors.append(f"{st_name}: duration {wi['duration_s']:.3f}s != sc05+sc06 {total_vid_dur:.3f}s")
            stems[st_name] = wi

        ht = json.loads((PILOT_V6_HANDOFF / "handoff_timings.json").read_text(encoding="utf-8"))
        handoff_res = {"sc_05": pr5["video"], "sc_06": pr6["video"], "stems": stems, "timings_keys": list(ht.keys())}

    # Lip-sync correlation check
    lipsync_res: dict[str, Any] = {"evaluated": False}
    mouth_deltas = np.array(fa.pop("mouth_roi_deltas", []), dtype=np.float32)
    mb.pop("band_sky_series", None)
    mb.pop("band_mid_series", None)
    mb.pop("band_fg_series", None)

    diag_tel_path = PILOT_V6_DIR / "dialogue_telemetry.json"
    vo_lili_wav = PILOT_V6_HANDOFF / "stem_vo_lili_v6.wav"
    if vo_lili_wav.exists() and (diag_tel_path.exists() or len(mouth_deltas) == fa["frames_decoded"]):
        nf_dec = fa["frames_decoded"]
        a_rms = load_wav_rms_per_frame(vo_lili_wav, nf_dec, fps=30)
        if diag_tel_path.exists():
            dt_data = json.loads(diag_tel_path.read_text(encoding="utf-8"))
            m_act = np.array([1.0 if f.get("gate_open") else 0.0 for f in dt_data.get("frames", [])], dtype=np.float32)
            d_wins = dt_data.get("dialogue_intervals", cuts.get("dialogue_windows", []))
        else:
            mx_m = float(mouth_deltas.max()) if mouth_deltas.max() > 0 else 1.0
            m_act = np.clip(mouth_deltas / mx_m, 0.0, 1.0)
            d_wins = cuts.get("dialogue_windows", [])
        lipsync_res = check_lipsync_correlation(a_rms, m_act, d_wins)
        if lipsync_res.get("evaluated") and not lipsync_res.get("pass"):
            errors.append(f"Lip-sync check failed: {lipsync_res}")

    frames = fa.pop("collected_frames")
    cs_path = REPORTS_DIR / "pilot_v6_contact_sheet.jpg"
    strip_path = REPORTS_DIR / "pilot_v6_closeup_strip.jpg"
    cs_kb = save_compressed_sheet(
        make_contact_sheet_image(
            [(f"f={i} ({i/30.0:.1f}s)", frames[i]) for i in sheet_indices if i in frames],
            "Gate 2 — Pilote Coquelicots V6 (7 Plans) Contact Sheet",
        ),
        cs_path,
        max_kb=250,
    )
    strip_kb = save_compressed_sheet(
        build_closeup_strip(frames, cuts, strip_indices, "Gate 2 — Pilote V6 Face / Eye / Petal Close-Up Strip"),
        strip_path,
        max_kb=250,
    )

    rep = {
        "mode": "pilot_v6",
        "pass": len(errors) == 0,
        "probe": probe,
        "decode_ok": dec_ok,
        "loudness": loud,
        "frame_audit": fa,
        "handoff": handoff_res,
        "lipsync": lipsync_res,
        "artifacts": {
            "contact_sheet": str(cs_path),
            "contact_sheet_kb": cs_kb,
            "closeup_strip": str(strip_path),
            "closeup_strip_kb": strip_kb,
        },
        "errors": errors,
    }
    (REPORTS_DIR / "qa_pilot_v6_report.json").write_text(json.dumps(rep, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"  Duration={probe['format_duration_s']:.2f}s | LUFS={loud['integrated_lufs']} | errors={len(errors)} | pass={rep['pass']}")
    return rep


# ---------------------------------------------------------------------------
# Mode 5: Full Film (Scenes 01..20 + Credits)
# ---------------------------------------------------------------------------

def _sampled_frame_ssim(vid_a: Path, vid_b: Path, n_samples: int = 8) -> float:
    ca = cv2.VideoCapture(str(vid_a))
    cb = cv2.VideoCapture(str(vid_b))
    na = int(ca.get(cv2.CAP_PROP_FRAME_COUNT))
    nb = int(cb.get(cv2.CAP_PROP_FRAME_COUNT))
    if na <= 0 or nb <= 0:
        ca.release(); cb.release()
        return 0.0
    indices = np.linspace(0, min(na, nb) - 1, n_samples, dtype=int)
    vals = []
    for idx in indices:
        ca.set(cv2.CAP_PROP_POS_FRAMES, int(idx))
        cb.set(cv2.CAP_PROP_POS_FRAMES, int(idx))
        oka, fa = ca.read()
        okb, fb = cb.read()
        if oka and okb:
            sa = cv2.resize(fa, (320, 180), interpolation=cv2.INTER_AREA)
            sb = cv2.resize(fb, (320, 180), interpolation=cv2.INTER_AREA)
            vals.append(compute_ssim_np(sa, sb))
    ca.release(); cb.release()
    return float(np.mean(vals)) if vals else 0.0


def run_full_film_mode() -> dict[str, Any]:
    print("=== MODE: FULL_FILM (SCENES 01..20 + CREDITS) ===")
    errors: list[str] = []

    pres_rep = run_preservation_mode()
    if not pres_rep["pass"]:
        errors.append("Preservation check failed!")

    sec_alpha_res = _check_secondary_sprite_alphas()
    if not sec_alpha_res["pass"]:
        errors.append(f"Secondary sprite alpha regression failed: {sec_alpha_res['violations']}")

    if not FILM_V6_VIDEO.exists():
        rep = {"mode": "full_film", "pass": False, "preservation": pres_rep, "errors": errors + [f"Missing {FILM_V6_VIDEO}"]}
        (REPORTS_DIR / "qa_full_film_report.json").write_text(json.dumps(rep, indent=2), encoding="utf-8")
        return rep

    probe = ffprobe_inspect(FILM_V6_VIDEO)
    _validate_common_mp4_specs(probe, errors, "full_film")
    if probe["chapters_count"] < 20:
        errors.append(f"full_film chapters_count={probe['chapters_count']} < 20")

    dec_ok, dec_err = ffmpeg_decode_check(FILM_V6_VIDEO)
    if not dec_ok:
        errors.append(f"full_film decode error: {dec_err}")

    loud = ffmpeg_audio_analysis(FILM_V6_VIDEO)
    if loud["integrated_lufs"] is not None and not (-17.5 <= loud["integrated_lufs"] <= -14.5):
        errors.append(f"full_film integrated_lufs={loud['integrated_lufs']} out of [-17.5, -14.5]")
    if loud["mean_volume_db"] is None or not (-21.0 <= loud["mean_volume_db"] <= -14.0):
        errors.append(f"full_film mean_volume_db={loud['mean_volume_db']} out of [-21.0, -14.0]")
    if loud["true_peak_dbtp"] is not None and loud["true_peak_dbtp"] > -1.0:
        errors.append(f"full_film true_peak_dbtp={loud['true_peak_dbtp']} > -1.0 dBTP")

    # Per-scene checks sc_01..sc_20 + credits_final
    scene_ids = [f"sc_{i:02d}" for i in range(1, 21)] + ["credits_final"]
    per_scene: dict[str, Any] = {}
    sum_scene_frames = 0
    for sid in scene_ids:
        sp = FILM_V6_DIR / f"{sid}.mp4"
        if not sp.exists():
            errors.append(f"Missing scene {sp}")
            continue
        spr = ffprobe_inspect(sp)
        s_errs: list[str] = []
        _validate_common_mp4_specs(spr, s_errs, sid)
        sdok, sderr = ffmpeg_decode_check(sp)
        if not sdok:
            s_errs.append(f"{sid} decode error: {sderr}")
        errors.extend(s_errs)
        nf_s = spr["video"]["nb_frames"] or int(round(spr["video"]["duration_s"] * 30))
        sum_scene_frames += nf_s
        per_scene[sid] = {
            "duration_s": spr["video"]["duration_s"],
            "av_diff_s": spr["av_duration_diff_s"],
            "nb_frames": nf_s,
            "decode_ok": sdok,
            "pass": len(s_errs) == 0,
        }

    # Scenes 05-06 non-duplication check against DECOUPAGE_20_SCENES_FINAL.json and handoff/
    non_dup_res: dict[str, Any] = {}
    if DECOUPAGE_JSON.exists():
        decoupage = json.loads(DECOUPAGE_JSON.read_text(encoding="utf-8"))
        scenes_list = decoupage.get("scenes", decoupage) if isinstance(decoupage, dict) else decoupage
        sc05_meta = [s for s in scenes_list if str(s.get("scene_id", s.get("id", ""))).endswith("05") or s.get("scene_number") == 5 or s.get("index") == 5]
        sc06_meta = [s for s in scenes_list if str(s.get("scene_id", s.get("id", ""))).endswith("06") or s.get("scene_number") == 6 or s.get("index") == 6]
        other_pilot_dups = []
        for s in scenes_list:
            sid_val = str(s.get("scene_id", s.get("id", "")))
            snum = s.get("scene_number", s.get("index"))
            if snum in (5, 6) or sid_val in ("sc_05", "sc_06"):
                continue
            s_payload = json.dumps({k: v for k, v in s.items() if k != "continuity_notes"}).lower()
            if (
                s.get("source_mode") == "pilote_v6_handoff"
                or "pilote_coquelicots_v6" in s_payload
                or "sc_05_raw" in s_payload
                or "sc_06_raw" in s_payload
            ):
                other_pilot_dups.append(s)
        if not sc05_meta or not sc06_meta or other_pilot_dups:
            errors.append(f"DECOUPAGE non-duplication failed: sc05={len(sc05_meta)}, sc06={len(sc06_meta)}, dups={len(other_pilot_dups)}")
        non_dup_res["decoupage_scene_count"] = len(scenes_list)
        non_dup_res["other_pilot_dups"] = len(other_pilot_dups)

    for sid, raw_name in (("sc_05", "sc_05_raw.mp4"), ("sc_06", "sc_06_raw.mp4")):
        sp = FILM_V6_DIR / f"{sid}.mp4"
        rp = PILOT_V6_HANDOFF / raw_name
        if sp.exists() and rp.exists():
            ssim_h = _sampled_frame_ssim(sp, rp, n_samples=8)
            non_dup_res[f"{sid}_vs_{raw_name}_ssim"] = round(ssim_h, 4)
            if ssim_h < 0.95:
                errors.append(f"{sid} diverges from handoff {raw_name}: SSIM={ssim_h:.4f} < 0.95")

    cuts = load_cuts_manifest(FILM_V6_DIR / "cuts.json")
    n_master = probe["video"]["nb_frames"] or int(round(probe["format_duration_s"] * 30))

    # Build representative sample indices across all 21 entries
    scenes_cuts = cuts.get("scenes", [])
    scene_mids: list[tuple[str, int]] = []
    if scenes_cuts:
        for se in scenes_cuts:
            mid = (int(se["start_frame"]) + int(se["end_frame"])) // 2
            scene_mids.append((se.get("scene_id", f"f={mid}"), mid))
    else:
        for k, sid in enumerate(scene_ids):
            f_m = int(round((k + 0.5) / len(scene_ids) * max(1, n_master - 1)))
            scene_mids.append((sid, f_m))

    closeup_targets = [m for sid, m in scene_mids if sid in ("sc_01", "sc_06", "sc_13", "sc_15", "sc_16", "sc_18", "sc_19", "sc_20")]
    collect = sorted(set([m for _, m in scene_mids] + closeup_targets))

    fa = analyze_video_frames(FILM_V6_VIDEO, cuts=cuts, collect_frames_at=collect, compute_mouth_roi_deltas=True)
    if fa["mid_black_frames"] != 0:
        errors.append(f"full_film mid_black_frames={fa['mid_black_frames']} != 0")
    if fa["unexpected_flashes"] != 0:
        errors.append(f"full_film unexpected_flashes={fa['unexpected_flashes']} != 0")
    if fa["max_consecutive_full_freeze_frames"] > 3:
        errors.append(f"full_film full-frame freeze > 3f ({fa['max_consecutive_full_freeze_frames']}f)")
    if fa["max_consecutive_roi_freeze_frames"] > 3:
        errors.append(f"full_film subject-ROI freeze > 3f ({fa['max_consecutive_roi_freeze_frames']}f)")

    # Multi-scene A/V sync offset at Scenes 01, 06, 15, 20 using chapter boundaries + per-scene durations
    sync_checks: dict[str, Any] = {}
    chapters = probe.get("chapters", [])
    cum_t = 0.0
    for idx_s, sid in enumerate(scene_ids):
        if sid not in per_scene:
            continue
        if idx_s in (0, 5, 14, 19) and idx_s < len(chapters):
            ch_start = float(chapters[idx_s].get("start_time", cum_t))
            offset_frames = abs(ch_start - cum_t) * 30.0
            av_lock = per_scene[sid]["av_diff_s"] or 0.0
            sync_checks[sid] = {
                "chapter_start_s": round(ch_start, 4),
                "expected_cum_s": round(cum_t, 4),
                "boundary_offset_frames": round(offset_frames, 3),
                "scene_av_diff_ms": round(av_lock * 1000.0, 2),
            }
            if offset_frames > 1.0:
                errors.append(f"Sync drift at {sid}: boundary_offset={offset_frames:.2f} frames > 1.0")
        cum_t += per_scene[sid]["duration_s"]

    # Lip-sync correlation & per-scene Lili viseme coverage if dialogue_telemetry.json exists
    lipsync_res: dict[str, Any] = {"evaluated": False}
    viseme_cov_res: dict[str, Any] = {"evaluated": False}
    mouth_deltas = np.array(fa.pop("mouth_roi_deltas", []), dtype=np.float32)
    film_diag_tel = FILM_V6_DIR / "dialogue_telemetry.json"
    master_wav = FILM_V6_DIR / "master_audio_48k.wav"
    if film_diag_tel.exists():
        dt_data = json.loads(film_diag_tel.read_text(encoding="utf-8"))
        viseme_cov_res = _check_lili_viseme_coverage(dt_data)
        if not viseme_cov_res["pass"]:
            errors.append(f"Lili lip-sync viseme coverage failed (<60%): {viseme_cov_res['violations']}")
        if master_wav.exists():
            nf_dec = fa["frames_decoded"]
            a_rms = load_wav_rms_per_frame(master_wav, nf_dec, fps=30)
            m_act = np.array([1.0 if f.get("gate_open") else 0.0 for f in dt_data.get("frames", [])], dtype=np.float32)
            d_wins = dt_data.get("dialogue_intervals", cuts.get("dialogue_windows", []))
            lipsync_res = check_lipsync_correlation(a_rms, m_act, d_wins)
            if lipsync_res.get("evaluated") and not lipsync_res.get("pass"):
                errors.append(f"Full film lip-sync failed: {lipsync_res}")
    else:
        errors.append(f"Missing {film_diag_tel} for Lili viseme coverage check")

    frames = fa.pop("collected_frames")
    p1_items = [(f"{sid} ({m/30.0:.1f}s)", frames[m]) for sid, m in scene_mids[:10] if m in frames]
    p2_items = [(f"{sid} ({m/30.0:.1f}s)", frames[m]) for sid, m in scene_mids[10:] if m in frames]

    cs1 = REPORTS_DIR / "full_film_contact_sheet_part1.jpg"
    cs2 = REPORTS_DIR / "full_film_contact_sheet_part2.jpg"
    strip_p = REPORTS_DIR / "full_film_closeup_strip.jpg"
    cs1_kb = save_compressed_sheet(make_contact_sheet_image(p1_items, "Full Film V6 — Scenes 01–10", cols=5), cs1, max_kb=250)
    cs2_kb = save_compressed_sheet(make_contact_sheet_image(p2_items, "Full Film V6 — Scenes 11–20 + Credits", cols=4), cs2, max_kb=250)
    strip_kb = save_compressed_sheet(build_closeup_strip(frames, cuts, closeup_targets, "Full Film V6 — Key Scenes Close-Up Strip"), strip_p, max_kb=250)

    rep = {
        "mode": "full_film",
        "pass": len(errors) == 0,
        "preservation_pass": pres_rep["pass"],
        "probe": probe,
        "decode_ok": dec_ok,
        "loudness": loud,
        "frame_audit": fa,
        "sum_scene_frames": sum_scene_frames,
        "per_scene": per_scene,
        "non_duplication_sc05_sc06": non_dup_res,
        "sync_checks_01_06_15_20": sync_checks,
        "secondary_sprite_alpha": sec_alpha_res,
        "lili_viseme_coverage": viseme_cov_res,
        "lipsync": lipsync_res,
        "artifacts": {
            "sheet_part1": str(cs1),
            "sheet_part1_kb": cs1_kb,
            "sheet_part2": str(cs2),
            "sheet_part2_kb": cs2_kb,
            "closeup_strip": str(strip_p),
            "closeup_strip_kb": strip_kb,
        },
        "errors": errors,
    }
    (REPORTS_DIR / "qa_full_film_report.json").write_text(json.dumps(rep, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"  Duration={probe['format_duration_s']:.2f}s | scenes={len(per_scene)}/21 | LUFS={loud['integrated_lufs']} | errors={len(errors)} | pass={rep['pass']}")
    return rep


def main() -> int:
    parser = argparse.ArgumentParser(description="L'Abeille Voyageuse V6 Automated QA Suite")
    parser.add_argument(
        "--mode",
        required=True,
        choices=["preservation", "rig_check", "test5s", "pilot_v6", "full_film"],
        help="QA suite mode to run.",
    )
    args = parser.parse_args()

    dispatch = {
        "preservation": run_preservation_mode,
        "rig_check": run_rig_check_mode,
        "test5s": run_test5s_mode,
        "pilot_v6": run_pilot_v6_mode,
        "full_film": run_full_film_mode,
    }
    report = dispatch[args.mode]()
    print(json.dumps({"mode": args.mode, "pass": report.get("pass"), "errors": report.get("errors", [])}, indent=2, ensure_ascii=False))
    return 0 if report.get("pass") else 1


if __name__ == "__main__":
    raise SystemExit(main())
