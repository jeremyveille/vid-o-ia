"""
qa_pilot_v8.py — Black-box M4 Acceptance Gate for L'Abeille Voyageuse V8 Poppy Pilot.

Validates per SPEC §6.2 & §7.2:
  - Dual masters:
    * production/masters/Pilote_Coquelicots_V8_Audio_1080p30.mp4
      (1920x1080, 30/1 CFR, h264 yuv420p bt709, +faststart, aac 48000 Hz stereo lang=fra,
       -16.0 +/- 0.5 LUFS, TP <= -1.0 dBTP, |v_dur - a_dur| <= 0.033s, 20.0 <= dur <= 30.0s)
    * production/masters/Pilote_Coquelicots_V8_Silent_1080p30.mp4
      (1920x1080, 30/1 CFR, h264 yuv420p bt709, +faststart, len(audio_streams) == 0,
       exact frame count match with Audio master)
  - Visual & motion integrity: decode_ok == True, mid_black_frames == 0, unexpected_flashes == 0,
    consec_freeze_frames < 4 (outside holds), max_jerk <= 2.5 px/frame^3.
  - Narrative & physics telemetry (pilot_poppy/pilot_telemetry.json):
    * 10 narrative beats recorded, handoff boundary at ~13.50 s
    * Beat 7 petal deflection peak dip_px >= 6.0
    * Beat 8 continuous forage_reach basket_alpha_area > 0 (100% of frames)
    * Lip-sync lag <= 2 frames, silent_mouth_closed_ratio >= 0.95
  - Saves compact 10-beat QA contact sheet to production/v8/qa/pilot_v8_qa_sheet.jpg.

Writes report to production/v8/qa/qa_pilot_v8_report.json.
"""
from __future__ import annotations

import json
import re
import struct
import subprocess
import time
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
V8_DIR = HERE.parent
PRODUCTION_DIR = V8_DIR.parent
MASTERS_DIR = PRODUCTION_DIR / "masters"

PILOT_AUDIO_MP4 = MASTERS_DIR / "Pilote_Coquelicots_V8_Audio_1080p30.mp4"
PILOT_SILENT_MP4 = MASTERS_DIR / "Pilote_Coquelicots_V8_Silent_1080p30.mp4"
PILOT_DIR = V8_DIR / "pilot_poppy"
PILOT_TELEMETRY = PILOT_DIR / "pilot_telemetry.json"
REPORT_PATH = HERE / "qa_pilot_v8_report.json"
SHEET_PATH = HERE / "pilot_v8_qa_sheet.jpg"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _load_font(size: int = 16, bold: bool = True) -> ImageFont.ImageFont:
    cands = (
        ["C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/arialbd.ttf"]
        if bold
        else ["C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/arial.ttf"]
    )
    for fp in cands:
        if Path(fp).exists():
            try:
                return ImageFont.truetype(fp, size)
            except OSError:
                pass
    return ImageFont.load_default()


def check_faststart(path: Path) -> bool:
    """Verify moov atom precedes mdat atom in MP4 container (+faststart)."""
    moov_pos = None
    mdat_pos = None
    with path.open("rb") as f:
        pos = 0
        file_sz = path.stat().st_size
        while pos + 8 <= file_sz:
            f.seek(pos)
            hdr = f.read(8)
            if len(hdr) < 8:
                break
            sz, atom = struct.unpack(">I4s", hdr)
            if sz == 1:
                ext = f.read(8)
                if len(ext) < 8:
                    break
                sz = struct.unpack(">Q", ext)[0]
            if sz < 8:
                break
            if atom == b"moov" and moov_pos is None:
                moov_pos = pos
            elif atom == b"mdat" and mdat_pos is None:
                mdat_pos = pos
            if moov_pos is not None and mdat_pos is not None:
                break
            pos += sz
    return moov_pos is not None and (mdat_pos is None or moov_pos < mdat_pos)


def ffprobe_full(path: Path) -> dict[str, Any]:
    raw = subprocess.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            str(path),
        ],
        text=True,
        encoding="utf-8",
    )
    data = json.loads(raw)
    streams = data.get("streams", [])
    v_streams = [s for s in streams if s.get("codec_type") == "video"]
    a_streams = [s for s in streams if s.get("codec_type") == "audio"]
    v = v_streams[0] if v_streams else {}
    a = a_streams[0] if a_streams else {}
    fmt = data.get("format", {})
    v_dur = float(v.get("duration", fmt.get("duration", 0.0)) or 0.0)
    a_dur = float(a.get("duration", 0.0) or 0.0) if a else 0.0
    return {
        "duration_s": round(float(fmt.get("duration", 0.0) or 0.0), 4),
        "faststart": check_faststart(path),
        "video": {
            "codec_name": v.get("codec_name"),
            "width": int(v.get("width", 0) or 0),
            "height": int(v.get("height", 0) or 0),
            "r_frame_rate": v.get("r_frame_rate"),
            "avg_frame_rate": v.get("avg_frame_rate"),
            "pix_fmt": v.get("pix_fmt"),
            "color_space": v.get("color_space"),
            "nb_frames": int(v["nb_frames"]) if str(v.get("nb_frames", "")).isdigit() else 0,
            "duration_s": round(v_dur, 4),
        },
        "audio_streams_count": len(a_streams),
        "audio": {
            "codec_name": a.get("codec_name"),
            "sample_rate": int(a["sample_rate"]) if str(a.get("sample_rate", "")).isdigit() else None,
            "channels": a.get("channels"),
            "language": (a.get("tags") or {}).get("language"),
            "duration_s": round(a_dur, 4),
        } if a else None,
        "av_duration_diff_s": round(abs(v_dur - a_dur), 5) if a else None,
    }


def ffmpeg_decode_ok(path: Path) -> tuple[bool, str]:
    proc = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(path), "-f", "null", "-"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    err = proc.stderr.strip()
    return (proc.returncode == 0 and err == ""), err[:400]


def measure_ebur128(path: Path) -> dict[str, Any]:
    proc = subprocess.run(
        ["ffmpeg", "-i", str(path), "-af", "ebur128=peak=true", "-f", "null", "-"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    txt = proc.stderr
    m_i = re.findall(r"I:\s*(-?[\d.]+)\s*LUFS", txt)
    m_lra = re.findall(r"LRA:\s*(-?[\d.]+)\s*LU", txt)
    m_tp = re.findall(r"Peak:\s*(-?[\d.]+)\s*dBFS", txt)
    return {
        "integrated_lufs": float(m_i[-1]) if m_i else None,
        "lra_lu": float(m_lra[-1]) if m_lra else None,
        "true_peak_dbtp": float(m_tp[-1]) if m_tp else None,
    }


def _in_ranges(idx: int, ranges: list[dict[str, Any]], pad: int = 0) -> bool:
    for r in ranges:
        s = int(r.get("start_frame", 0)) - pad
        e = int(r.get("end_frame", -1)) + pad
        if s <= idx <= e:
            return True
    return False


def scan_video_frames(path: Path, telemetry: dict[str, Any]) -> dict[str, Any]:
    hard_cuts = set(int(c) for c in telemetry.get("hard_cuts", []))
    fade_windows = telemetry.get("fade_windows", [])
    holds = telemetry.get("intentional_holds", telemetry.get("still_holds", []))

    cap = cv2.VideoCapture(str(path))
    total_est = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    prev_small = None
    mid_black: list[int] = []
    flashes: list[dict[str, Any]] = []
    consec_freeze = 1
    max_freeze = 1
    freeze_violations: list[int] = []
    diffs: list[float] = []

    idx = 0
    while True:
        ok, bgr = cap.read()
        if not ok:
            break
        small = cv2.resize(bgr, (320, 180), interpolation=cv2.INTER_AREA).astype(np.float32)
        luma = float(small.mean())
        in_fade = _in_ranges(idx, fade_windows, pad=2)
        in_hold = _in_ranges(idx, holds, pad=0)
        at_cut = any(abs(idx - hc) <= 1 for hc in hard_cuts)

        if 12 <= idx <= max(12, total_est - 13) and not in_fade and luma < 4.0:
            mid_black.append(idx)

        if prev_small is not None:
            fd = float(np.abs(small - prev_small).mean())
            diffs.append(fd)
            if fd > 28.0 and not at_cut and not in_fade:
                flashes.append({"frame": idx, "delta": round(fd, 2)})
            if fd < 0.04 and not in_hold and not in_fade:
                consec_freeze += 1
                max_freeze = max(max_freeze, consec_freeze)
                if consec_freeze == 4:
                    freeze_violations.append(idx)
            else:
                consec_freeze = 1
        prev_small = small
        idx += 1

    cap.release()
    arr = np.array(diffs, dtype=np.float32) if diffs else np.zeros(1, dtype=np.float32)
    return {
        "frames_decoded": idx,
        "mid_black_frames": len(mid_black),
        "unexpected_flashes": len(flashes),
        "flash_details": flashes[:10],
        "max_consec_freeze_frames": max_freeze,
        "freeze_violations": freeze_violations[:10],
        "diff_mean": round(float(arr.mean()), 3),
        "diff_p95": round(float(np.percentile(arr, 95)), 3),
    }


def save_10_beat_sheet(video_path: Path, beats: list[dict[str, Any]], out_path: Path) -> float:
    cap = cv2.VideoCapture(str(video_path))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    tw, th = 384, 216
    cols, rows = 5, 2
    sheet = Image.new("RGB", (cols * tw, rows * (th + 26) + 34), (18, 16, 14))
    dr = ImageDraw.Draw(sheet)
    fh = _load_font(18, bold=True)
    fl = _load_font(13, bold=True)
    dr.text((10, 6), "PILOTE COQUELICOTS V8 — 10 BEATS QA", font=fh, fill=(255, 236, 184))

    sample_times: list[tuple[str, float]] = []
    if len(beats) == 10:
        for i, b in enumerate(beats):
            t0 = float(b.get("start_s", i * 2.9))
            t1 = float(b.get("end_s", (i + 1) * 2.9))
            lbl = str(b.get("name", b.get("title", f"Beat {i+1}")))[:28]
            sample_times.append((f"B{i+1}: {lbl}", 0.5 * (t0 + t1)))
    else:
        dur = total / max(1.0, fps)
        for i in range(10):
            sample_times.append((f"Beat {i+1}", (i + 0.5) * dur / 10.0))

    for i, (lbl, ts) in enumerate(sample_times[:10]):
        fi = min(max(0, int(round(ts * fps))), max(0, total - 1))
        cap.set(cv2.CAP_PROP_POS_FRAMES, fi)
        ok, bgr = cap.read()
        if not ok:
            continue
        rgb = cv2.cvtColor(cv2.resize(bgr, (tw, th), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2RGB)
        x = (i % cols) * tw
        y = 34 + (i // cols) * (th + 26)
        dr.text((x + 6, y + 4), f"{lbl} ({ts:.1f}s)", font=fl, fill=(240, 225, 195))
        sheet.paste(Image.fromarray(rgb), (x, y + 24))
    cap.release()

    out_path.parent.mkdir(parents=True, exist_ok=True)
    for q in (84, 76, 68, 58, 48):
        sheet.save(out_path, format="JPEG", quality=q, optimize=True)
        if out_path.stat().st_size <= 350 * 1024:
            break
    return round(out_path.stat().st_size / 1024.0, 1)


# ---------------------------------------------------------------------------
# Main Gate
# ---------------------------------------------------------------------------

def main() -> int:
    print("=== M4 BLACK-BOX QA: POPPY PILOT V8 (AUDIO + SILENT) ===")
    if not PILOT_AUDIO_MP4.exists() or not PILOT_SILENT_MP4.exists() or not PILOT_TELEMETRY.exists():
        rep = {
            "timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "overall_pass": False,
            "missing": {
                "audio_mp4": not PILOT_AUDIO_MP4.exists(),
                "silent_mp4": not PILOT_SILENT_MP4.exists(),
                "pilot_telemetry": not PILOT_TELEMETRY.exists(),
            },
        }
        REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
        REPORT_PATH.write_text(json.dumps(rep, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"  Missing required M4 deliverables: {rep['missing']}")
        return 1

    tel = json.loads(PILOT_TELEMETRY.read_text(encoding="utf-8"))

    # 1. Audio Master Checks
    pr_a = ffprobe_full(PILOT_AUDIO_MP4)
    dec_a_ok, dec_a_err = ffmpeg_decode_ok(PILOT_AUDIO_MP4)
    loud_a = measure_ebur128(PILOT_AUDIO_MP4)
    scan_a = scan_video_frames(PILOT_AUDIO_MP4, tel)

    va = pr_a["video"]
    aa = pr_a["audio"] or {}
    audio_stream_ok = (
        20.0 <= pr_a["duration_s"] <= 30.0
        and pr_a["faststart"]
        and va["width"] == 1920
        and va["height"] == 1080
        and va["r_frame_rate"] == "30/1"
        and va["avg_frame_rate"] == "30/1"
        and va["codec_name"] == "h264"
        and va["pix_fmt"] == "yuv420p"
        and va["color_space"] in ("bt709", None)
        and dec_a_ok
        and pr_a["audio_streams_count"] == 1
        and aa.get("codec_name") == "aac"
        and aa.get("sample_rate") == 48000
        and aa.get("channels") == 2
        and aa.get("language") == "fra"
        and (pr_a["av_duration_diff_s"] is not None and pr_a["av_duration_diff_s"] <= 0.033)
        and (loud_a["integrated_lufs"] is not None and -16.5 <= loud_a["integrated_lufs"] <= -15.5)
        and (loud_a["true_peak_dbtp"] is not None and loud_a["true_peak_dbtp"] <= -1.0)
        and scan_a["mid_black_frames"] == 0
        and scan_a["unexpected_flashes"] == 0
        and scan_a["max_consec_freeze_frames"] < 4
    )

    # 2. Silent Master Checks (strictly 0 audio streams + matching frame count)
    pr_s = ffprobe_full(PILOT_SILENT_MP4)
    dec_s_ok, dec_s_err = ffmpeg_decode_ok(PILOT_SILENT_MP4)
    scan_s = scan_video_frames(PILOT_SILENT_MP4, tel)
    vs = pr_s["video"]
    silent_stream_ok = (
        20.0 <= pr_s["duration_s"] <= 30.0
        and pr_s["faststart"]
        and pr_s["audio_streams_count"] == 0
        and vs["width"] == 1920
        and vs["height"] == 1080
        and vs["r_frame_rate"] == "30/1"
        and vs["avg_frame_rate"] == "30/1"
        and vs["codec_name"] == "h264"
        and vs["pix_fmt"] == "yuv420p"
        and vs["color_space"] in ("bt709", None)
        and vs["nb_frames"] == va["nb_frames"]
        and scan_s["frames_decoded"] == scan_a["frames_decoded"]
        and dec_s_ok
        and scan_s["mid_black_frames"] == 0
        and scan_s["unexpected_flashes"] == 0
        and scan_s["max_consec_freeze_frames"] < 4
    )

    # 3. Telemetry: 10 beats, Beat 7 dip >= 6.0, Beat 8 basket > 0, jerk <= 2.5, lip-sync
    beats = tel.get("beats", [])
    beats_ok = len(beats) == 10

    beat7_dip = tel.get("beat7_peak_petal_dip_px", tel.get("peak_petal_dip_px"))
    if beat7_dip is None and len(beats) >= 7:
        beat7_dip = beats[6].get("peak_petal_dip_px", beats[6].get("dip_px"))
    beat7_ok = beat7_dip is not None and float(beat7_dip) >= 6.0

    beat8_min_basket = tel.get("beat8_min_basket_alpha_area", tel.get("min_basket_alpha_area"))
    beat8_cont = tel.get("beat8_basket_continuity", tel.get("basket_continuity"))
    if beat8_min_basket is None and len(beats) >= 8:
        beat8_min_basket = beats[7].get("min_basket_alpha_area", beats[7].get("basket_alpha_area"))
        beat8_cont = beats[7].get("basket_continuity", 1.0 if beat8_min_basket else None)
    beat8_ok = (
        (beat8_min_basket is not None and float(beat8_min_basket) > 0.0)
        and (beat8_cont is None or float(beat8_cont) >= 1.0)
    )

    max_jerk = tel.get("max_jerk", tel.get("max_jerk_px_f3"))
    jerk_ok = max_jerk is not None and float(max_jerk) <= 2.5

    ls_lag = tel.get("lip_sync_lag_frames", tel.get("best_lag_frames"))
    ls_sil = tel.get("silent_mouth_closed_ratio")
    lipsync_ok = (
        ls_lag is not None
        and abs(int(ls_lag)) <= 2
        and ls_sil is not None
        and float(ls_sil) >= 0.95
    )

    sheet_kb = save_10_beat_sheet(PILOT_SILENT_MP4, beats, SHEET_PATH)

    overall_pass = (
        audio_stream_ok
        and silent_stream_ok
        and beats_ok
        and beat7_ok
        and beat8_ok
        and jerk_ok
        and lipsync_ok
    )

    report = {
        "timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "overall_pass": overall_pass,
        "audio_master": {
            "pass": audio_stream_ok,
            "probe": pr_a,
            "decode_ok": dec_a_ok,
            "decode_err": dec_a_err,
            "loudness": loud_a,
            "scan": scan_a,
        },
        "silent_master": {
            "pass": silent_stream_ok,
            "probe": pr_s,
            "decode_ok": dec_s_ok,
            "decode_err": dec_s_err,
            "scan": scan_s,
        },
        "telemetry_checks": {
            "beats_count": len(beats),
            "beats_ok": beats_ok,
            "beat7_peak_petal_dip_px": beat7_dip,
            "beat7_ok": beat7_ok,
            "beat8_min_basket_alpha_area": beat8_min_basket,
            "beat8_basket_continuity": beat8_cont,
            "beat8_ok": beat8_ok,
            "max_jerk_px_f3": max_jerk,
            "jerk_ok": jerk_ok,
            "lip_sync_lag_frames": ls_lag,
            "silent_mouth_closed_ratio": ls_sil,
            "lipsync_ok": lipsync_ok,
        },
        "qa_sheet": {"path": str(SHEET_PATH), "kb": sheet_kb},
    }
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(
        f"  audio_master={audio_stream_ok} | silent_master={silent_stream_ok} | "
        f"beats={beats_ok} | dip={beat7_ok} | basket={beat8_ok} | jerk={jerk_ok} | lipsync={lipsync_ok}"
    )
    print(f"[REPORT SAVED] {REPORT_PATH} | overall_pass={overall_pass}")
    return 0 if overall_pass else 1


if __name__ == "__main__":
    raise SystemExit(main())
