"""
qa_full_film_v8.py — Black-box M5 Acceptance Gate for L'Abeille Voyageuse V8 Full Film.

Validates per SPEC §7.2:
  - Checkpoint production/v8/checkpoints/v8_film.json (all 21 scenes validated_v8, qa_passed)
  - All 21 scenes (sc_01..sc_20 + credits_final) under production/v8/scenes/:
    * 1920x1080, 30/1 CFR, h264 High L4.1 yuv420p bt709 +faststart, decode_ok == True
    * aac 48000 Hz stereo lang=fra, |v_dur - a_dur| <= 0.033 s, 0 subtitle streams
    * mid_black_frames == 0, unexpected_flashes == 0, consec_freeze_frames < 4
    * lip-sync lag <= 2 frames, viseme_active_coverage >= 0.65, silent_mouth_closed_ratio >= 0.95
  - sc_05 / sc_06 non-duplication check (max_cross_scene_hist_ssim < 0.98)
  - Final master L_Abeille_Voyageuse_Film_Animation_2D_Cinema_V8_1080p30.mp4:
    * 1920x1080, 30/1 CFR, h264 High L4.1 yuv420p bt709 +faststart, 21 MP4 chapters
    * decode_ok == True, mid_black == 0, flashes == 0
    * aac 48000 Hz stereo lang=fra, -16.0 +/- 0.5 LUFS, TP <= -1.0 dBTP, |v_dur - a_dur| <= 0.033 s
  - V6 vs V8 comparison video + RAPPORT_QA_FINAL_V8.md existence & decode check
  - Generates 21-scene visual QA sheets (full_film_v8_part1.jpg, full_film_v8_part2.jpg)

Writes report to production/v8/qa/qa_full_film_v8_report.json.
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

SCENES_DIR = V8_DIR / "scenes"
CHECKPOINT_JSON = V8_DIR / "checkpoints" / "v8_film.json"
DECOUPAGE_JSON = PRODUCTION_DIR / "scenario" / "DECOUPAGE_20_SCENES_FINAL.json"
MASTER_V8_MP4 = MASTERS_DIR / "L_Abeille_Voyageuse_Film_Animation_2D_Cinema_V8_1080p30.mp4"
FINAL_REPORT_MD = V8_DIR / "RAPPORT_QA_FINAL_V8.md"
REPORT_PATH = HERE / "qa_full_film_v8_report.json"

SCENE_IDS = [f"sc_{i:02d}" for i in range(1, 21)] + ["credits_final"]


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
            "-show_chapters",
            str(path),
        ],
        text=True,
        encoding="utf-8",
    )
    data = json.loads(raw)
    streams = data.get("streams", [])
    v_streams = [s for s in streams if s.get("codec_type") == "video"]
    a_streams = [s for s in streams if s.get("codec_type") == "audio"]
    s_streams = [s for s in streams if s.get("codec_type") == "subtitle"]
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
            "profile": v.get("profile"),
            "level": v.get("level"),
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
        "subtitle_streams_count": len(s_streams),
        "audio": {
            "codec_name": a.get("codec_name"),
            "sample_rate": int(a["sample_rate"]) if str(a.get("sample_rate", "")).isdigit() else None,
            "channels": a.get("channels"),
            "language": (a.get("tags") or {}).get("language"),
            "duration_s": round(a_dur, 4),
        } if a else None,
        "av_duration_diff_s": round(abs(v_dur - a_dur), 5) if a else None,
        "chapters_count": len(data.get("chapters", [])),
        "chapters": data.get("chapters", []),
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


def scan_video_frames(
    path: Path,
    hard_cuts: set[int] | None = None,
    fade_windows: list[dict[str, Any]] | None = None,
    holds: list[dict[str, Any]] | None = None,
    check_freeze: bool = True,
) -> dict[str, Any]:
    hard_cuts = hard_cuts or set()
    fade_windows = fade_windows or []
    holds = holds or []

    cap = cv2.VideoCapture(str(path))
    total_est = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    prev_small = None
    mid_black: list[int] = []
    flashes: list[dict[str, Any]] = []
    consec_freeze = 1
    max_freeze = 1
    freeze_violations: list[int] = []

    idx = 0
    while True:
        ok, bgr = cap.read()
        if not ok:
            break
        small = cv2.resize(bgr, (320, 180), interpolation=cv2.INTER_AREA).astype(np.float32)
        luma = float(small.mean())
        in_fade = _in_ranges(idx, fade_windows, pad=2)
        in_hold = _in_ranges(idx, holds, pad=0)
        at_cut = any(abs(idx - hc) <= 2 for hc in hard_cuts)

        if 15 <= idx <= max(15, total_est - 16) and not in_fade and luma < 4.0:
            mid_black.append(idx)

        if prev_small is not None:
            fd = float(np.abs(small - prev_small).mean())
            if fd > 30.0 and not at_cut and not in_fade:
                flashes.append({"frame": idx, "delta": round(fd, 2)})
            if check_freeze:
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
    return {
        "frames_decoded": idx,
        "mid_black_frames": len(mid_black),
        "unexpected_flashes": len(flashes),
        "flash_details": flashes[:10],
        "max_consec_freeze_frames": max_freeze if check_freeze else None,
        "freeze_violations": freeze_violations[:10] if check_freeze else [],
    }


def compute_ssim_np(img_a: np.ndarray, img_b: np.ndarray) -> float:
    a = cv2.cvtColor(img_a.astype(np.float32), cv2.COLOR_BGR2GRAY) / 255.0
    b = cv2.cvtColor(img_b.astype(np.float32), cv2.COLOR_BGR2GRAY) / 255.0
    c1, c2 = 0.01 ** 2, 0.03 ** 2
    mu_a = cv2.GaussianBlur(a, (11, 11), 1.5)
    mu_b = cv2.GaussianBlur(b, (11, 11), 1.5)
    sa2 = cv2.GaussianBlur(a * a, (11, 11), 1.5) - mu_a * mu_a
    sb2 = cv2.GaussianBlur(b * b, (11, 11), 1.5) - mu_b * mu_b
    sab = cv2.GaussianBlur(a * b, (11, 11), 1.5) - mu_a * mu_b
    num = (2.0 * mu_a * mu_b + c1) * (2.0 * sab + c2)
    den = (mu_a * mu_a + mu_b * mu_b + c1) * (sa2 + sb2 + c2)
    return float(np.mean(num / np.maximum(den, 1e-8)))


def check_sc05_sc06_non_duplication(sc05_mp4: Path, sc06_mp4: Path) -> dict[str, Any]:
    """Sample frames every 1.0s across sc_05 and sc_06 and verify max cross-scene SSIM < 0.98."""
    if not sc05_mp4.exists() or not sc06_mp4.exists():
        return {"pass": False, "error": "missing sc_05 or sc_06"}

    def sample_frames(p: Path) -> list[np.ndarray]:
        cap = cv2.VideoCapture(str(p))
        fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
        n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        step = max(15, int(round(fps)))
        out = []
        for fi in range(step // 2, n, step):
            cap.set(cv2.CAP_PROP_POS_FRAMES, fi)
            ok, bgr = cap.read()
            if ok:
                out.append(cv2.resize(bgr, (320, 180), interpolation=cv2.INTER_AREA))
        cap.release()
        return out

    f5 = sample_frames(sc05_mp4)
    f6 = sample_frames(sc06_mp4)
    max_ssim = 0.0
    max_pair = None
    for i, a in enumerate(f5):
        for j, b in enumerate(f6):
            s = compute_ssim_np(a, b)
            if s > max_ssim:
                max_ssim = s
                max_pair = [i, j]
    return {
        "pass": bool(f5 and f6 and max_ssim < 0.98),
        "max_cross_scene_hist_ssim": round(max_ssim, 4),
        "max_pair_sec": max_pair,
        "sc05_samples": len(f5),
        "sc06_samples": len(f6),
    }


def make_21_scene_sheets(chapters: list[dict[str, Any]]) -> list[str]:
    if not MASTER_V8_MP4.exists() or not chapters:
        return []
    cap = cv2.VideoCapture(str(MASTER_V8_MP4))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    tw, th = 420, 236
    fnt = _load_font(15, bold=True)
    fh = _load_font(22, bold=True)

    rows = []
    for idx, ch in enumerate(chapters):
        t0, t1 = float(ch["start_time"]), float(ch["end_time"])
        title = (ch.get("tags") or {}).get("title", f"Scene {idx+1:02d}")
        imgs = []
        for frac in (0.18, 0.52, 0.85):
            fi = int(round((t0 + (t1 - t0) * frac) * fps))
            cap.set(cv2.CAP_PROP_POS_FRAMES, fi)
            ok, bgr = cap.read()
            if not ok:
                continue
            im = Image.fromarray(cv2.cvtColor(cv2.resize(bgr, (tw, th), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2RGB))
            dr = ImageDraw.Draw(im)
            dr.rectangle([0, th - 24, tw, th], fill=(20, 16, 12))
            dr.text((8, th - 21), f"SC{idx+1:02d} {int(frac*100)}% ({fi/fps:.1f}s)", font=fnt, fill=(255, 238, 190))
            imgs.append(im)
        if len(imgs) == 3:
            row = Image.new("RGB", (tw * 3, th + 28), (22, 18, 14))
            dr = ImageDraw.Draw(row)
            dr.text((10, 4), f"{title[:72]} ({t1-t0:.1f}s)", font=fnt, fill=(255, 224, 152))
            for k, im in enumerate(imgs):
                row.paste(im, (k * tw, 26))
            rows.append(row)
    cap.release()

    saved: list[str] = []
    for part, sl in ((1, rows[:11]), (2, rows[11:])):
        if not sl:
            continue
        sheet = Image.new("RGB", (tw * 3, len(sl) * (th + 28) + 40), (18, 14, 12))
        dr = ImageDraw.Draw(sheet)
        dr.text((12, 8), f"FILM COMPLET V8 CINÉMA 2D — SCÈNES {'01–11' if part == 1 else '12–21'}", font=fh, fill=(255, 238, 190))
        for i, r in enumerate(sl):
            sheet.paste(r, (0, 40 + i * (th + 28)))
        out = HERE / f"full_film_v8_part{part}.jpg"
        sheet.save(out, quality=86, optimize=True)
        saved.append(str(out))
    return saved


def _find_comparison_video() -> Path | None:
    candidates = [
        HERE / "Comparatif_Film_V6_vs_V8_1080p30.mp4",
        V8_DIR / "Comparatif_Film_V6_vs_V8_1080p30.mp4",
        MASTERS_DIR / "Comparatif_Film_V6_vs_V8_1080p30.mp4",
    ]
    for c in candidates:
        if c.exists():
            return c
    found = list(V8_DIR.rglob("*Comparatif*V6*V8*.mp4"))
    return found[0] if found else None


# ---------------------------------------------------------------------------
# Main Gate
# ---------------------------------------------------------------------------

def main() -> int:
    print("=== M5 BLACK-BOX QA: FULL 21-SCENE FILM & MASTER V8 ===")
    ckpt = json.loads(CHECKPOINT_JSON.read_text(encoding="utf-8")) if CHECKPOINT_JSON.exists() else {}
    ckpt_scenes = ckpt.get("scenes", ckpt) if isinstance(ckpt, dict) else {}

    # 1. Per-scene verification (21 scenes)
    scene_results: dict[str, Any] = {}
    scenes_ok = True
    for sid in SCENE_IDS:
        mp4 = SCENES_DIR / f"{sid}.mp4"
        if not mp4.exists():
            scene_results[sid] = {"pass": False, "exists": False}
            scenes_ok = False
            continue

        pr = ffprobe_full(mp4)
        dec_ok, dec_err = ffmpeg_decode_ok(mp4)
        tel_path = SCENES_DIR / f"{sid}_telemetry.json"
        tel = json.loads(tel_path.read_text(encoding="utf-8")) if tel_path.exists() else {}
        ck_entry = ckpt_scenes.get(sid, {}) if isinstance(ckpt_scenes, dict) else {}

        # Credits may have gentle text fade/scroll; still forbid mid_black and unexpected flashes
        scan = scan_video_frames(
            mp4,
            hard_cuts=set(int(c) for c in tel.get("hard_cuts", [])),
            fade_windows=tel.get("fade_windows", []),
            holds=tel.get("intentional_holds", tel.get("still_holds", [])),
            check_freeze=(sid != "credits_final"),
        )

        v = pr["video"]
        a = pr["audio"] or {}
        stream_ok = (
            pr["faststart"]
            and v["width"] == 1920
            and v["height"] == 1080
            and v["r_frame_rate"] == "30/1"
            and v["avg_frame_rate"] == "30/1"
            and v["codec_name"] == "h264"
            and v["pix_fmt"] == "yuv420p"
            and v["color_space"] in ("bt709", None)
            and pr["subtitle_streams_count"] == 0
            and pr["audio_streams_count"] == 1
            and a.get("codec_name") == "aac"
            and a.get("sample_rate") == 48000
            and a.get("channels") == 2
            and a.get("language") == "fra"
            and (pr["av_duration_diff_s"] is not None and pr["av_duration_diff_s"] <= 0.033)
            and dec_ok
            and scan["mid_black_frames"] == 0
            and scan["unexpected_flashes"] == 0
            and ((scan["max_consec_freeze_frames"] or 0) < 4 if sid != "credits_final" else True)
        )

        # Checkpoint status check
        ck_ok = True
        if ckpt:
            ck_ok = (
                ck_entry.get("status") == "validated_v8"
                and bool(ck_entry.get("qa_passed"))
                and bool(ck_entry.get("input_hash"))
            )

        # Lip-sync & viseme metrics from telemetry/checkpoint (when speech exists in scene)
        merged_tel = {**ck_entry, **tel}
        has_dialogue = merged_tel.get("has_dialogue", False) or ("lip_sync_lag_frames" in merged_tel) or ("viseme_active_coverage" in merged_tel)
        lipsync_ok = True
        if has_dialogue:
            lag = merged_tel.get("lip_sync_lag_frames", merged_tel.get("best_lag_frames"))
            cov = merged_tel.get("viseme_active_coverage")
            sil = merged_tel.get("silent_mouth_closed_ratio")
            if lag is not None:
                lipsync_ok = lipsync_ok and abs(int(lag)) <= 2
            if cov is not None:
                lipsync_ok = lipsync_ok and float(cov) >= 0.65
            if sil is not None:
                lipsync_ok = lipsync_ok and float(sil) >= 0.95
            if lag is None or cov is None or sil is None:
                lipsync_ok = False

        burned_sub_ok = not bool(merged_tel.get("subtitles_burned_in", False))
        ok = stream_ok and ck_ok and lipsync_ok and burned_sub_ok
        if not ok:
            scenes_ok = False
        scene_results[sid] = {
            "pass": ok,
            "stream_ok": stream_ok,
            "checkpoint_ok": ck_ok,
            "lipsync_ok": lipsync_ok,
            "burned_sub_ok": burned_sub_ok,
            "duration_s": pr["duration_s"],
            "av_duration_diff_s": pr["av_duration_diff_s"],
            "decode_ok": dec_ok,
            "scan": scan,
        }
        print(f"  {sid:14s}: pass={ok} dur={pr['duration_s']:.2f}s av_diff={pr['av_duration_diff_s']}")

    # 2. sc_05 / sc_06 non-duplication
    non_dup_res = check_sc05_sc06_non_duplication(SCENES_DIR / "sc_05.mp4", SCENES_DIR / "sc_06.mp4")
    print(f"  sc05/sc06 non-duplication: pass={non_dup_res['pass']} (max_ssim={non_dup_res.get('max_cross_scene_hist_ssim')})")

    # 3. Master V8 check
    master_res: dict[str, Any] = {"pass": False, "exists": MASTER_V8_MP4.exists()}
    sheets: list[str] = []
    if MASTER_V8_MP4.exists():
        m_pr = ffprobe_full(MASTER_V8_MP4)
        m_dec_ok, m_dec_err = ffmpeg_decode_ok(MASTER_V8_MP4)
        m_loud = measure_ebur128(MASTER_V8_MP4)
        chs = m_pr["chapters"]
        chapter_cuts = {int(round(float(c["start_time"]) * 30.0)) for c in chs}
        m_scan = scan_video_frames(MASTER_V8_MP4, hard_cuts=chapter_cuts, check_freeze=False)
        mv = m_pr["video"]
        ma = m_pr["audio"] or {}
        m_ok = (
            m_pr["faststart"]
            and m_pr["chapters_count"] == 21
            and m_pr["subtitle_streams_count"] == 0
            and mv["width"] == 1920
            and mv["height"] == 1080
            and mv["r_frame_rate"] == "30/1"
            and mv["avg_frame_rate"] == "30/1"
            and mv["codec_name"] == "h264"
            and str(mv.get("profile", "")).lower().startswith("high")
            and (mv.get("level") in (41, "4.1", None))
            and mv["pix_fmt"] == "yuv420p"
            and mv["color_space"] == "bt709"
            and m_dec_ok
            and m_pr["audio_streams_count"] == 1
            and ma.get("codec_name") == "aac"
            and ma.get("sample_rate") == 48000
            and ma.get("channels") == 2
            and ma.get("language") == "fra"
            and (m_pr["av_duration_diff_s"] is not None and m_pr["av_duration_diff_s"] <= 0.033)
            and (m_loud["integrated_lufs"] is not None and -16.5 <= m_loud["integrated_lufs"] <= -15.5)
            and (m_loud["true_peak_dbtp"] is not None and m_loud["true_peak_dbtp"] <= -1.0)
            and m_scan["mid_black_frames"] == 0
            and m_scan["unexpected_flashes"] == 0
        )
        sheets = make_21_scene_sheets(chs)
        master_res = {
            "pass": m_ok,
            "exists": True,
            "probe": {k: v for k, v in m_pr.items() if k != "chapters"},
            "decode_ok": m_dec_ok,
            "decode_err": m_dec_err,
            "loudness": m_loud,
            "scan": m_scan,
            "sheets": sheets,
        }
        print(f"  MASTER V8     : pass={m_ok} lufs={m_loud['integrated_lufs']} tp={m_loud['true_peak_dbtp']} chapters={m_pr['chapters_count']}")

    # 4. Comparison Video & Final Report MD
    cmp_path = _find_comparison_video()
    cmp_res: dict[str, Any] = {"pass": False, "exists": cmp_path is not None}
    if cmp_path is not None:
        c_pr = ffprobe_full(cmp_path)
        c_dec_ok, _ = ffmpeg_decode_ok(cmp_path)
        cv_s = c_pr["video"]
        c_ok = c_dec_ok and cv_s["width"] == 1920 and cv_s["height"] == 1080 and cv_s["r_frame_rate"] == "30/1"
        cmp_res = {"pass": c_ok, "path": str(cmp_path), "duration_s": c_pr["duration_s"], "decode_ok": c_dec_ok}

    final_md_ok = FINAL_REPORT_MD.exists() and FINAL_REPORT_MD.stat().st_size > 200

    overall_pass = (
        CHECKPOINT_JSON.exists()
        and scenes_ok
        and non_dup_res["pass"]
        and master_res["pass"]
        and cmp_res["pass"]
        and final_md_ok
    )

    report = {
        "timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "overall_pass": overall_pass,
        "checkpoint_exists": CHECKPOINT_JSON.exists(),
        "scenes_all_pass": scenes_ok,
        "scenes": scene_results,
        "sc05_sc06_non_duplication": non_dup_res,
        "master_v8": master_res,
        "comparison_v6_vs_v8": cmp_res,
        "rapport_qa_final_v8_ok": final_md_ok,
    }
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[REPORT SAVED] {REPORT_PATH} | overall_pass={overall_pass}")
    return 0 if overall_pass else 1


if __name__ == "__main__":
    raise SystemExit(main())
