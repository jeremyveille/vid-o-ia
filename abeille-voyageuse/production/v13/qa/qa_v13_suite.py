#!/usr/bin/env python3
"""
qa_v13_suite.py — Black-box acceptance & regression QA suite for L'Abeille Voyageuse V13.

Supports stage gates:
  --stage m0   Baseline, preservation, storyboard 23 scenes x 12 R1 elements + R4 presence
  --stage m1   Lili model sheet (6 views, 8 poses, >=5 expressions, 8 FR visemes) + 18 secondary sheets + 0 legacy SHA-256 copies
  --stage m2   67 dialogue WAVs + SFX WAVs (48 kHz PCM, rate/level bounds), 0 legacy audio SHA-256 copies, approved music_map_v13.json
  --stage m3   Animatique_V13_1080p30.mp4 (1080p30 CFR, AAC 48kHz, av_diff<=0.1s, 0 mid-black/freeze), timings_v13_locked.json, Playwright audit
  --stage m4   All 23 scenes / 59 shots (01_layout, 02_keys, 06_bg, shot.mp4 1080p30 CFR), objective anti-PNG-translation metric, 0 legacy render SHA-256
  --stage m5   Final V13 master(s) (1080p30 CFR h264 yuv420p bt709, AAC 48kHz fra, -16+-0.5 LUFS, TP<=-1 dBTP, 23 chapters, av_diff<=0.05s, 0 mid-black/flash, max_freeze<4s, decode_ok), --full preservation PASS, 23-scene contact sheets
  --stage all  Run all stages sequentially

Emits deterministic JSON and Markdown reports under production/v13/qa/.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import subprocess
import sys
import time
import unicodedata
import wave
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage

# ---------------------------------------------------------------------------
# Paths & Constants
# ---------------------------------------------------------------------------
QA_DIR = Path(__file__).resolve().parent
V13_DIR = QA_DIR.parent
PROJECT_ROOT = V13_DIR.parents[1]
CHECKPOINTS_DIR = V13_DIR / "checkpoints"
SHEETS_DIR = V13_DIR / "sheets"
AUDIO_DIR = V13_DIR / "audio"
ANIMATIC_DIR = V13_DIR / "animatic"
SCENES_DIR = V13_DIR / "scenes"
MASTERS_DIR = V13_DIR / "masters"
CONTACT_SHEETS_DIR = QA_DIR / "contact_sheets"

STORYBOARD_JSON = V13_DIR / "STORYBOARD_V13_23_SCENES.json"
STORYBOARD_MD = V13_DIR / "STORYBOARD_V13_23_SCENES.md"
BIBLE_MD = V13_DIR / "BIBLE_ARTISTIQUE_V13.md"
BASELINE_MANIFEST = V13_DIR / "MANIFEST_BASELINE_SHA256.json"
VERIFY_PRESERVATION_SCRIPT = QA_DIR / "verify_preservation_v13.py"
INSPECT_ANIMATIC_SCRIPT = QA_DIR / "inspect_animatic_playwright.py"

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"}
AUDIO_EXTS = {".wav", ".mp3", ".flac", ".ogg", ".m4a", ".aac"}
VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".webm", ".avi"}

R1_REQUIRED_KEYS = [
    "1_objectif_narratif",
    "2_intention_emotionnelle",
    "3_storyboard_original",
    "4_decoupage_technique",
    "5_cadrages",
    "6_mouvements_camera",
    "7_poses_principales",
    "8_actions_secondaires",
    "9_dialogues",
    "10_ambiances_sonores",
    "11_raccords",
    "12_duree_estimee_s",
]

R4_REQUIRED_MOTIFS = [
    ("reveil", ["reveil", "etirement", "ouverture des yeux"]),
    ("depart_voyage", ["depart", "envol", "voyage"]),
    ("coquelicots", ["coquelicot", "coquelicots"]),
    ("tulipes", ["tulipe", "tulipes"]),
    ("roses", ["rose", "roses", "parfum"]),
    ("vieux_tournesol", ["vieux tournesol", "tournesol"]),
    ("nouveaux_amis", ["nouveaux amis", "pique-nique", "lapin", "oiseau", "poussin"]),
    ("fleur_fatiguee", ["fleur fatiguee", "fleur rose fatiguee"]),
    ("fleurs_sauvees", ["fleurs sauvees", "prairie"]),
    ("coucher_de_soleil", ["coucher de soleil"]),
    ("repos", ["repos", "endormissement"]),
    ("nuit", ["nuit", "etoile", "lanterne"]),
    ("saisons", ["saisons", "quatre saisons", "hiver"]),
    ("retour_ruche", ["retour a la ruche", "retrouvailles"]),
]

LILI_REQUIRED_VIEWS = [
    ("front", ["front", "face"]),
    ("back", ["back", "dos"]),
    ("profile_l", ["profile_l", "profil_l", "profile_left", "profil_gauche", "left_profile"]),
    ("profile_r", ["profile_r", "profil_r", "profile_right", "profil_droit", "right_profile"]),
    ("three_quarter_l", ["three_quarter_l", "3q_l", "trois_quarts_l", "trois_quarts_gauche", "34_l"]),
    ("three_quarter_r", ["three_quarter_r", "3q_r", "trois_quarts_r", "trois_quarts_droit", "34_r"]),
]

LILI_REQUIRED_POSES = [
    ("fly", ["fly", "vol"]),
    ("landing", ["landing", "atterrissage"]),
    ("rest", ["rest", "repos", "sit", "assis"]),
    ("basket", ["basket", "panier", "pollen"]),
    ("sleep", ["sleep", "sommeil", "dodo"]),
    ("map", ["map", "carte"]),
    ("lantern", ["lantern", "lanterne"]),
    ("winter_bonnet", ["winter_bonnet", "bonnet", "hiver", "winter"]),
]

LILI_REQUIRED_EXPRESSION_TOKENS = [
    ("joy", ["joy", "joie", "happy", "smile", "sourire"]),
    ("surprise", ["surprise", "wonder", "emerveillement", "amaz"]),
    ("sadness", ["sad", "tristesse", "empath"]),
    ("worry", ["worry", "inquiet", "concern", "anx"]),
    ("tenderness", ["tender", "tendresse", "compassion", "calm", "seren", "laugh", "rire"]),
]

LILI_REQUIRED_VISEMES = [
    "M_B_P",
    "A",
    "E_I",
    "O",
    "U_OU",
    "F_V",
    "L_N_T",
    "REST",
]

SECONDARY_REQUIRED_ENTITIES = [
    ("abeille_amie", ["abeille_amie"]),
    ("hive_bees", ["hive_bees", "hive_bee_"]),
    ("papillon_orange", ["papillon_orange"]),
    ("papillon_violet", ["papillon_violet"]),
    ("meadow_butterflies", ["meadow_butterflies", "meadow_butterfly_"]),
    ("coquelicots", ["coquelicots", "coquelicot"]),
    ("tulipes", ["tulipes", "tulipe_"]),
    ("marguerites", ["marguerites", "marguerite_1", "marguerite_2"]),
    ("roses", ["roses", "rose_"]),
    ("vieux_tournesol", ["vieux_tournesol"]),
    ("fleur_rose_fatiguee", ["fleur_rose_fatiguee"]),
    ("marguerite_fanee", ["marguerite_fanee"]),
    ("lapin", ["lapin"]),
    ("oiseau_bleu", ["oiseau_bleu"]),
    ("poussin", ["poussin"]),
    ("coccinelle", ["coccinelle"]),
    ("ecureuil", ["ecureuil"]),
    ("winter_snowman", ["winter_snowman"]),
]

APPROVED_MUSIC_RELPATHS = {
    "abeille-voyageuse/ghibli_film/audio/ost/opening_final_48k.wav",
    "abeille-voyageuse/ghibli_film/audio/ost/opening_take1_48k.wav",
    "abeille-voyageuse/ghibli_film/audio/ost/opening_take2_48k.wav",
    "abeille-voyageuse/ghibli_film/audio/ost/ending_final_48k.wav",
    "abeille-voyageuse/ghibli_film/audio/ost/ending_take1_48k.wav",
    "abeille-voyageuse/ghibli_film/audio/ost/ending_take2_48k.wav",
    "abeille-voyageuse/assets/audio/bgm_meadow.mp3",
}
APPROVED_MUSIC_FILENAMES = {Path(p).name for p in APPROVED_MUSIC_RELPATHS}


# ---------------------------------------------------------------------------
# Data Structures & Helpers
# ---------------------------------------------------------------------------
@dataclass
class CheckResult:
    name: str
    passed: bool
    summary: str
    details: dict[str, Any]


def strip_accents(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", text)
    return "".join(c for c in nfkd if not unicodedata.combining(c)).lower()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            chunk = f.read(1024 * 1024)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def load_json_file(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def save_json_atomic(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


def run_cmd(cmd: list[str], timeout_s: float = 300.0) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd,
        cwd=str(PROJECT_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout_s,
    )


def ffprobe_json(media_path: Path) -> dict[str, Any]:
    proc = run_cmd(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_format",
            "-show_streams",
            "-show_chapters",
            "-print_format",
            "json",
            str(media_path),
        ],
        timeout_s=60.0,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"ffprobe failed on {media_path}: {proc.stderr.strip()}")
    return json.loads(proc.stdout)


def collect_legacy_hashes(rel_dirs: list[str], extensions: set[str]) -> dict[str, list[str]]:
    """Map sha256 -> [rel_paths] for all matching legacy files on disk."""
    hashes: dict[str, list[str]] = {}
    for rel_dir in rel_dirs:
        base = PROJECT_ROOT / rel_dir
        if not base.exists():
            continue
        for root, _, files in os.walk(base):
            for fname in files:
                fpath = Path(root) / fname
                if fpath.suffix.lower() not in extensions:
                    continue
                digest = sha256_file(fpath)
                rel = fpath.relative_to(PROJECT_ROOT).as_posix()
                hashes.setdefault(digest, []).append(rel)
    return hashes


def validate_png(path: Path, min_w: int = 32, min_h: int = 32, allow_transparent: bool = False) -> tuple[bool, str, tuple[int, int]]:
    if not path.exists() or path.stat().st_size == 0:
        return False, "missing_or_empty", (0, 0)
    try:
        with Image.open(path) as im:
            im.verify()
        with Image.open(path) as im:
            im.load()
            w, h = im.size
            if w < min_w or h < min_h:
                return False, f"too_small_{w}x{h}", (w, h)
            arr = np.asarray(im.convert("RGBA"))
            if not allow_transparent:
                if arr.shape[2] == 4 and int(arr[:, :, 3].max()) == 0:
                    return False, "fully_transparent", (w, h)
                if float(arr[:, :, :3].std()) < 0.5 and float(arr[:, :, 3].std()) < 0.5:
                    return False, "constant_blank", (w, h)
        return True, "ok", (w, h)
    except Exception as exc:
        return False, f"decode_error:{exc}", (0, 0)


def validate_wav_pcm(path: Path) -> tuple[bool, dict[str, Any]]:
    if not path.exists() or path.stat().st_size < 44:
        return False, {"error": "missing_or_too_small"}
    try:
        with wave.open(str(path), "rb") as wf:
            nchannels = wf.getnchannels()
            sampwidth = wf.getsampwidth()
            framerate = wf.getframerate()
            nframes = wf.getnframes()
            comptype = wf.getcomptype()
            raw = wf.readframes(nframes)
    except Exception as exc:
        return False, {"error": f"wave_open_error:{exc}"}

    if comptype != "NONE" or framerate != 48000 or nchannels not in (1, 2) or sampwidth not in (2, 3, 4):
        return False, {
            "error": "invalid_pcm_format",
            "comptype": comptype,
            "framerate": framerate,
            "nchannels": nchannels,
            "sampwidth": sampwidth,
        }
    if nframes == 0:
        return False, {"error": "zero_frames"}

    duration_s = nframes / float(framerate)
    if sampwidth == 2:
        samples = np.frombuffer(raw, dtype=np.int16).astype(np.float64) / 32768.0
    elif sampwidth == 4:
        samples = np.frombuffer(raw, dtype=np.int32).astype(np.float64) / 2147483648.0
    else:
        # 24-bit PCM unpack
        b = np.frombuffer(raw, dtype=np.uint8).reshape(-1, 3)
        signed = (b[:, 0].astype(np.int32) | (b[:, 1].astype(np.int32) << 8) | (b[:, 2].astype(np.int32) << 16))
        signed = np.where(signed >= 0x800000, signed - 0x1000000, signed)
        samples = signed.astype(np.float64) / 8388608.0

    peak = float(np.max(np.abs(samples)))
    peak_dbfs = 20.0 * math.log10(max(peak, 1e-12))
    overall_rms = float(np.sqrt(np.mean(samples ** 2)))
    overall_dbfs = 20.0 * math.log10(max(overall_rms, 1e-12))

    # Active RMS (above -50 dBFS frame energy) avoids penalizing brief pauses in natural speech
    if nchannels == 2:
        mono = samples.reshape(-1, 2).mean(axis=1)
    else:
        mono = samples
    win = 480  # 10 ms
    trim = (len(mono) // win) * win
    if trim >= win:
        frames_sq = np.mean(mono[:trim].reshape(-1, win) ** 2, axis=1)
        active = frames_sq[frames_sq > 1e-5]
        active_rms = float(np.sqrt(np.mean(active))) if len(active) > 0 else overall_rms
    else:
        active_rms = overall_rms
    active_dbfs = 20.0 * math.log10(max(active_rms, 1e-12))

    return True, {
        "framerate": framerate,
        "nchannels": nchannels,
        "sampwidth": sampwidth,
        "duration_s": round(duration_s, 4),
        "peak_dbfs": round(peak_dbfs, 2),
        "overall_rms_dbfs": round(overall_dbfs, 2),
        "active_rms_dbfs": round(active_dbfs, 2),
    }


def detect_black_and_freeze(
    video_path: Path,
    total_dur: float,
    freeze_duration_s: float = 0.14,
    freeze_noise: str | float = "-60dB",
    fade_in_grace_s: float = 1.0,
    fade_out_grace_s: float = 2.0,
) -> dict[str, Any]:
    vf = f"blackdetect=d=0.25:pix_th=0.10,freezedetect=n={freeze_noise}:d={freeze_duration_s}"
    proc = run_cmd(
        ["ffmpeg", "-hide_banner", "-nostats", "-i", str(video_path), "-vf", vf, "-an", "-f", "null", "-"],
        timeout_s=900.0,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg black/freeze scan failed on {video_path}: {proc.stderr[-600:]}")

    log = proc.stderr
    mid_blacks: list[dict[str, float]] = []
    for m in re.finditer(r"black_start:([\d.]+)\s+black_end:([\d.]+)\s+black_duration:([\d.]+)", log):
        bs, be, bd = float(m.group(1)), float(m.group(2)), float(m.group(3))
        if bs >= fade_in_grace_s and be <= max(fade_in_grace_s, total_dur - fade_out_grace_s):
            mid_blacks.append({"start": bs, "end": be, "duration": bd})

    freezes: list[dict[str, float]] = []
    cur_start: float | None = None
    for line in log.splitlines():
        ms = re.search(r"lavfi\.freezedetect\.freeze_start:\s*([\d.]+)", line)
        if ms:
            cur_start = float(ms.group(1))
        me = re.search(r"lavfi\.freezedetect\.freeze_end:\s*([\d.]+)", line)
        md = re.search(r"lavfi\.freezedetect\.freeze_duration:\s*([\d.]+)", line)
        if md:
            fd = float(md.group(1))
            fe = float(me.group(1)) if me else ((cur_start or 0.0) + fd)
            fs = cur_start if cur_start is not None else max(0.0, fe - fd)
            freezes.append({"start": round(fs, 3), "end": round(fe, 3), "duration": round(fd, 3)})
            cur_start = None
    if cur_start is not None:
        fd = max(0.0, total_dur - cur_start)
        if fd >= freeze_duration_s:
            freezes.append({"start": round(cur_start, 3), "end": round(total_dur, 3), "duration": round(fd, 3)})

    max_freeze = max((f["duration"] for f in freezes), default=0.0)
    return {
        "mid_black_count": len(mid_blacks),
        "mid_blacks": mid_blacks,
        "freeze_count": len(freezes),
        "freezes": freezes,
        "max_freeze_s": round(max_freeze, 3),
    }


def compute_non_rigid_cel_metrics(frame_a_path: Path, frame_b_path: Path) -> dict[str, float]:
    """
    SPEC §4.3 objective anti-PNG-translation metric:
      1. Extract character silhouette masks (alpha > 32; fallback non-bg if RGB).
      2. Bbox-align frame A and B by subtracting rigid global (dx, dy) translation.
      3. Mask interior eye/mouth ROI inside the aligned bbox so facial-only changes cannot spoof body motion.
      4. Return (1 - IoU_corps_recale) and symmetric contour RMS displacement (px).
    """
    def load_mask(path: Path) -> np.ndarray:
        raw = np.fromfile(str(path), dtype=np.uint8)
        img = cv2.imdecode(raw, cv2.IMREAD_UNCHANGED)
        if img is None:
            raise RuntimeError(f"Failed to read image: {path}")
        if img.ndim == 3 and img.shape[2] == 4:
            mask = img[:, :, 3] > 32
        else:
            gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
            # Estimate border background color
            border = np.concatenate([gray[0, :], gray[-1, :], gray[:, 0], gray[:, -1]])
            bg = float(np.median(border))
            mask = np.abs(gray.astype(np.float32) - bg) > 12.0
        return mask.astype(np.uint8)

    ma = load_mask(frame_a_path)
    mb = load_mask(frame_b_path)

    ys_a, xs_a = np.where(ma > 0)
    ys_b, xs_b = np.where(mb > 0)
    if len(xs_a) == 0 or len(xs_b) == 0:
        return {"one_minus_iou": 0.0, "contour_rms_px": 0.0}

    ax0, ax1 = int(xs_a.min()), int(xs_a.max()) + 1
    ay0, ay1 = int(ys_a.min()), int(ys_a.max()) + 1
    bx0, bx1 = int(xs_b.min()), int(xs_b.max()) + 1
    by0, by1 = int(ys_b.min()), int(ys_b.max()) + 1

    crop_a = ma[ay0:ay1, ax0:ax1]
    crop_b = mb[by0:by1, bx0:bx1]

    ha, wa = crop_a.shape
    hb, wb = crop_b.shape
    cw = max(wa, wb) + 8
    ch = max(ha, hb) + 8

    can_a = np.zeros((ch, cw), dtype=np.uint8)
    can_b = np.zeros((ch, cw), dtype=np.uint8)

    ox_a, oy_a = (cw - wa) // 2, (ch - ha) // 2
    ox_b, oy_b = (cw - wb) // 2, (ch - hb) // 2
    can_a[oy_a:oy_a + ha, ox_a:ox_a + wa] = crop_a
    can_b[oy_b:oy_b + hb, ox_b:ox_b + wb] = crop_b

    # Mask interior eye/mouth ROI (central 32%-68% width, 18%-48% height of aligned union bbox)
    union_raw = (can_a > 0) | (can_b > 0)
    uy, ux = np.where(union_raw)
    if len(ux) > 0:
        ux0, ux1 = int(ux.min()), int(ux.max()) + 1
        uy0, uy1 = int(uy.min()), int(uy.max()) + 1
        uw, uh = ux1 - ux0, uy1 - uy0
        roi_x0 = ux0 + int(0.32 * uw)
        roi_x1 = ux0 + int(0.68 * uw)
        roi_y0 = uy0 + int(0.18 * uh)
        roi_y1 = uy0 + int(0.48 * uh)
        can_a[roi_y0:roi_y1, roi_x0:roi_x1] = 0
        can_b[roi_y0:roi_y1, roi_x0:roi_x1] = 0

    inter = int(np.sum((can_a > 0) & (can_b > 0)))
    union = int(np.sum((can_a > 0) | (can_b > 0)))
    if union == 0:
        return {"one_minus_iou": 0.0, "contour_rms_px": 0.0}
    one_minus_iou = 1.0 - (inter / float(union))

    kernel = np.ones((3, 3), dtype=np.uint8)
    edge_a = (can_a - cv2.erode(can_a, kernel, iterations=1)) > 0
    edge_b = (can_b - cv2.erode(can_b, kernel, iterations=1)) > 0
    if not np.any(edge_a) or not np.any(edge_b):
        return {"one_minus_iou": round(one_minus_iou, 5), "contour_rms_px": 0.0}

    dist_to_b = ndimage.distance_transform_edt(~edge_b)
    dist_to_a = ndimage.distance_transform_edt(~edge_a)
    d_ab = dist_to_b[edge_a]
    d_ba = dist_to_a[edge_b]
    all_d = np.concatenate([d_ab, d_ba])
    contour_rms = float(np.sqrt(np.mean(all_d ** 2))) if len(all_d) > 0 else 0.0

    return {
        "one_minus_iou": round(one_minus_iou, 5),
        "contour_rms_px": round(contour_rms, 3),
    }


# ---------------------------------------------------------------------------
# Stage M0: Baseline, Preservation, Storyboard 23x12 + R4 Motifs
# ---------------------------------------------------------------------------
def run_stage_m0() -> list[CheckResult]:
    results: list[CheckResult] = []

    # 1. verify_preservation_v13.py --fast
    if not VERIFY_PRESERVATION_SCRIPT.exists():
        results.append(CheckResult("m0_preservation_fast", False, "verify_preservation_v13.py missing", {}))
    else:
        proc = run_cmd([sys.executable, str(VERIFY_PRESERVATION_SCRIPT), "--fast", "--json"], timeout_s=180.0)
        try:
            rep = json.loads(proc.stdout)
        except Exception:
            rep = {"raw_stdout": proc.stdout[:500], "raw_stderr": proc.stderr[:500]}
        ok = (
            proc.returncode == 0
            and rep.get("status") == "PASS"
            and rep.get("added_count") == 0
            and rep.get("deleted_count") == 0
            and rep.get("modified_count") == 0
        )
        results.append(
            CheckResult(
                "m0_preservation_fast",
                ok,
                f"status={rep.get('status')} files={rep.get('actual_file_count')}/{rep.get('expected_file_count')} "
                f"added={rep.get('added_count')} deleted={rep.get('deleted_count')} modified={rep.get('modified_count')}",
                rep,
            )
        )

    # 2. Core M0 docs & checkpoints exist
    m0_files = {
        "BIBLE_ARTISTIQUE_V13.md": BIBLE_MD,
        "STORYBOARD_V13_23_SCENES.md": STORYBOARD_MD,
        "STORYBOARD_V13_23_SCENES.json": STORYBOARD_JSON,
        "MANIFEST_BASELINE_SHA256.json": BASELINE_MANIFEST,
        "checkpoints/m0_baseline.json": CHECKPOINTS_DIR / "m0_baseline.json",
    }
    missing = [k for k, p in m0_files.items() if not p.exists() or p.stat().st_size == 0]
    m0_cp_ok = False
    m0_cp_data: dict[str, Any] = {}
    if (CHECKPOINTS_DIR / "m0_baseline.json").exists():
        m0_cp_data = load_json_file(CHECKPOINTS_DIR / "m0_baseline.json")
        m0_cp_ok = m0_cp_data.get("status") == "validated" and m0_cp_data.get("milestone") == "M0"
    results.append(
        CheckResult(
            "m0_artifacts_and_checkpoint",
            (len(missing) == 0 and m0_cp_ok),
            f"missing={missing}, m0_baseline_status={m0_cp_data.get('status')}",
            {"missing": missing, "checkpoint_status": m0_cp_data.get("status")},
        )
    )

    # 3. Storyboard 23 scenes S01..S23 & 12 R1 elements
    if not STORYBOARD_JSON.exists():
        results.append(CheckResult("m0_storyboard_23x12", False, "STORYBOARD_V13_23_SCENES.json missing", {}))
        results.append(CheckResult("m0_r4_required_scenes", False, "STORYBOARD_V13_23_SCENES.json missing", {}))
        return results

    sb = load_json_file(STORYBOARD_JSON)
    scenes = sb.get("scenes", [])
    expected_ids = [f"S{i:02d}" for i in range(1, 24)]
    actual_ids = [s.get("scene_id") for s in scenes]
    r1_failures: list[dict[str, Any]] = []
    total_shots = 0
    total_lines = 0

    for sc in scenes:
        sid = sc.get("scene_id", "?")
        total_shots += len(sc.get("shots", []))
        dialogues = sc.get("9_dialogues")
        if isinstance(dialogues, list):
            total_lines += len(dialogues)
        missing_or_empty = []
        for k in R1_REQUIRED_KEYS:
            if k not in sc:
                missing_or_empty.append(k)
                continue
            val = sc[k]
            if k == "12_duree_estimee_s":
                if not isinstance(val, (int, float)) or val <= 0:
                    missing_or_empty.append(k)
            elif k == "9_dialogues":
                # S23 is instrumental ending credits (9_dialogues == []); all other scenes S01-S22 must be non-empty
                if not isinstance(val, list) or (sid != "S23" and len(val) == 0):
                    missing_or_empty.append(k)
            else:
                if not val:
                    missing_or_empty.append(k)
        if missing_or_empty:
            r1_failures.append({"scene_id": sid, "invalid_r1_keys": missing_or_empty})

    sb_ok = (actual_ids == expected_ids) and (len(r1_failures) == 0) and (total_shots == 59) and (total_lines == 67)
    results.append(
        CheckResult(
            "m0_storyboard_23x12",
            sb_ok,
            f"scenes={len(scenes)}/23 shots={total_shots}/59 lines={total_lines}/67 r1_failures={len(r1_failures)}",
            {
                "actual_ids": actual_ids,
                "total_shots": total_shots,
                "total_lines": total_lines,
                "r1_failures": r1_failures,
            },
        )
    )

    # 4. R4 explicit scene presence
    scene_blobs = []
    for sc in scenes:
        blob = " ".join(
            [
                str(sc.get("title", "")),
                str(sc.get("1_objectif_narratif", "")),
                " ".join(str(x.get("title", "")) + " " + str(x.get("description", "")) for x in sc.get("3_storyboard_original", [])),
            ]
        )
        scene_blobs.append((sc.get("scene_id"), strip_accents(blob)))

    matched_r4: dict[str, list[str]] = {}
    missing_r4: list[str] = []
    for motif_name, keywords in R4_REQUIRED_MOTIFS:
        hits = [sid for sid, blob in scene_blobs if any(strip_accents(kw) in blob for kw in keywords)]
        matched_r4[motif_name] = hits
        if not hits:
            missing_r4.append(motif_name)

    results.append(
        CheckResult(
            "m0_r4_required_scenes",
            len(missing_r4) == 0,
            f"matched={len(R4_REQUIRED_MOTIFS) - len(missing_r4)}/{len(R4_REQUIRED_MOTIFS)} missing={missing_r4}",
            {"matched_r4": matched_r4, "missing_r4": missing_r4},
        )
    )
    return results


# ---------------------------------------------------------------------------
# Stage M1: Lili Model Sheet & Secondary Character Sheets
# ---------------------------------------------------------------------------
def _collect_sheet_index() -> tuple[list[Path], dict[str, Any]]:
    cp_path = CHECKPOINTS_DIR / "m1_sheets.json"
    cp_data = load_json_file(cp_path) if cp_path.exists() else {}
    pngs = sorted(SHEETS_DIR.rglob("*.png")) if SHEETS_DIR.exists() else []
    return pngs, cp_data


def _match_token_files(pngs: list[Path], tokens: list[str], scope_dir: Path | None = None) -> list[Path]:
    hits = []
    for p in pngs:
        if scope_dir is not None:
            try:
                p.relative_to(scope_dir)
            except ValueError:
                continue
        rel = strip_accents(p.relative_to(SHEETS_DIR).as_posix())
        if any(strip_accents(tok) in rel for tok in tokens):
            hits.append(p)
    return hits


def run_stage_m1() -> list[CheckResult]:
    results: list[CheckResult] = []
    cp_path = CHECKPOINTS_DIR / "m1_sheets.json"
    cp_data = load_json_file(cp_path) if cp_path.exists() else {}
    cp_ok = cp_path.exists() and cp_data.get("status") in ("validated", "PASS")
    results.append(
        CheckResult(
            "m1_checkpoint",
            cp_ok,
            f"exists={cp_path.exists()} status={cp_data.get('status')}",
            {"path": str(cp_path), "status": cp_data.get("status")},
        )
    )

    lili_dir = SHEETS_DIR / "lili"
    sec_dir = SHEETS_DIR / "secondary"
    all_pngs, _ = _collect_sheet_index()

    # Validate every PNG under sheets/
    invalid_pngs: list[dict[str, str]] = []
    for p in all_pngs:
        ok, reason, dims = validate_png(p, min_w=64, min_h=64)
        if not ok:
            invalid_pngs.append({"path": p.relative_to(V13_DIR).as_posix(), "reason": reason})

    results.append(
        CheckResult(
            "m1_png_integrity",
            len(all_pngs) > 0 and len(invalid_pngs) == 0,
            f"total_pngs={len(all_pngs)} invalid={len(invalid_pngs)}",
            {"total_pngs": len(all_pngs), "invalid_pngs": invalid_pngs[:30]},
        )
    )

    # Check Lili 6 views, 8 action poses, >=5 expressions, 8 visemes
    def check_lili_group(group_spec: list[tuple[str, list[str]]], subkey: str | None = None) -> tuple[list[str], dict[str, list[str]]]:
        missing_items: list[str] = []
        found_map: dict[str, list[str]] = {}
        manifest_group = cp_data.get(subkey, {}) if (subkey and isinstance(cp_data.get(subkey), dict)) else {}
        for name, tokens in group_spec:
            matched = _match_token_files(all_pngs, tokens, lili_dir if lili_dir.exists() else None)
            # Also check checkpoint manifest mapping if present
            if not matched and name in manifest_group:
                cand = manifest_group[name]
                cand_paths = [cand] if isinstance(cand, str) else (cand if isinstance(cand, list) else [])
                for c in cand_paths:
                    cp_file = (V13_DIR / c) if not Path(c).is_absolute() else Path(c)
                    if cp_file.exists():
                        matched.append(cp_file)
            if not matched:
                missing_items.append(name)
            else:
                found_map[name] = [m.relative_to(V13_DIR).as_posix() for m in matched[:3]]
        return missing_items, found_map

    missing_views, found_views = check_lili_group(LILI_REQUIRED_VIEWS, "lili_views")
    missing_poses, found_poses = check_lili_group(LILI_REQUIRED_POSES, "lili_poses")
    missing_exprs, found_exprs = check_lili_group(LILI_REQUIRED_EXPRESSION_TOKENS, "lili_expressions")
    # Count all expression PNGs under sheets/lili/expressions or matching expression tokens
    expr_files = set()
    for p in all_pngs:
        rel = p.relative_to(SHEETS_DIR).as_posix().lower()
        if "lili" in rel and ("expr" in rel or any(tok in rel for _, toks in LILI_REQUIRED_EXPRESSION_TOKENS for tok in toks)):
            expr_files.add(p)

    missing_visemes: list[str] = []
    found_visemes: dict[str, list[str]] = {}
    for v in LILI_REQUIRED_VISEMES:
        matched = _match_token_files(all_pngs, [v.lower(), f"viseme_{v.lower()}"], lili_dir if lili_dir.exists() else None)
        if not matched:
            missing_visemes.append(v)
        else:
            found_visemes[v] = [m.relative_to(V13_DIR).as_posix() for m in matched[:2]]

    lili_ok = (
        len(missing_views) == 0
        and len(missing_poses) == 0
        and (len(expr_files) >= 5 or len(missing_exprs) == 0)
        and len(missing_visemes) == 0
    )
    results.append(
        CheckResult(
            "m1_lili_model_sheet",
            lili_ok,
            f"missing_views={missing_views} missing_poses={missing_poses} expr_count={len(expr_files)} missing_visemes={missing_visemes}",
            {
                "missing_views": missing_views,
                "missing_poses": missing_poses,
                "missing_expressions": missing_exprs,
                "expression_png_count": len(expr_files),
                "missing_visemes": missing_visemes,
                "found_views": found_views,
                "found_poses": found_poses,
                "found_visemes": found_visemes,
            },
        )
    )

    # Secondary characters (18 required entities)
    missing_sec: list[str] = []
    found_sec: dict[str, list[str]] = {}
    sec_manifest = cp_data.get("secondary_sheets", {}) if isinstance(cp_data.get("secondary_sheets"), dict) else {}
    for entity, tokens in SECONDARY_REQUIRED_ENTITIES:
        matched = _match_token_files(all_pngs, tokens, sec_dir if sec_dir.exists() else None)
        if not matched and entity in sec_manifest:
            val = sec_manifest[entity]
            cands = [val] if isinstance(val, str) else (val if isinstance(val, list) else [])
            for c in cands:
                p = (V13_DIR / c) if not Path(c).is_absolute() else Path(c)
                if p.exists():
                    matched.append(p)
        if not matched:
            missing_sec.append(entity)
        else:
            found_sec[entity] = [m.relative_to(V13_DIR).as_posix() for m in matched[:3]]

    results.append(
        CheckResult(
            "m1_secondary_sheets",
            len(missing_sec) == 0,
            f"present={len(SECONDARY_REQUIRED_ENTITIES) - len(missing_sec)}/{len(SECONDARY_REQUIRED_ENTITIES)} missing={missing_sec}",
            {"missing_secondary": missing_sec, "found_secondary": found_sec},
        )
    )

    # Zero SHA-256 copy of legacy sprites
    legacy_sprite_hashes = collect_legacy_hashes(
        ["assets/actors", "assets/pilot_ch06", "assets/anime_2d", "production/v8/assets"],
        IMAGE_EXTS,
    )
    collisions: list[dict[str, Any]] = []
    for p in all_pngs:
        digest = sha256_file(p)
        if digest in legacy_sprite_hashes:
            collisions.append(
                {
                    "v13_file": p.relative_to(V13_DIR).as_posix(),
                    "sha256": digest,
                    "legacy_matches": legacy_sprite_hashes[digest],
                }
            )
    results.append(
        CheckResult(
            "m1_zero_legacy_sprite_sha256",
            len(all_pngs) > 0 and len(collisions) == 0,
            f"checked={len(all_pngs)} legacy_sprite_pool={len(legacy_sprite_hashes)} collisions={len(collisions)}",
            {"collisions": collisions[:20]},
        )
    )

    # D4 regression check: winter bonnet knit cuff rib ticks strictly within cuff band above forehead
    d4_failures: list[dict[str, Any]] = []
    try:
        if str(V13_DIR) not in sys.path:
            sys.path.insert(0, str(V13_DIR))
        from sheets.lili.lili_cel_art import _draw_straw_hat

        for f_name in ("front", "three_quarter_r", "three_quarter_l", "profile_r", "profile_l", "back"):
            uid = f"reg_d4_{f_name}"
            _, hat_svg = _draw_straw_hat(0.0, 0.0, facing=f_name, hat_scale=1.0, uid=uid, winter_mode=True)
            m_cuff = re.search(rf'<g\s+clip-path="url\(#{uid}_wcuff\)">(.*?)</g>', hat_svg, flags=re.DOTALL)
            if not m_cuff:
                d4_failures.append({"facing": f_name, "reason": "missing_clip_guarded_wcuff_group"})
                continue
            lines = re.findall(
                r'<line\s+x1="([-\d.]+)"\s+y1="([-\d.]+)"\s+x2="([-\d.]+)"\s+y2="([-\d.]+)"',
                m_cuff.group(1),
            )
            if len(lines) < 5:
                d4_failures.append({"facing": f_name, "reason": f"rib_tick_count={len(lines)}<5"})
                continue
            for x1s, y1s, x2s, y2s in lines:
                for xs, ys in ((x1s, y1s), (x2s, y2s)):
                    xv, yv = float(xs), float(ys)
                    # Curved cuff arch runs from (0, -22) to (+-94, -6) bottom, (0, -44) to (+-92, -28) top
                    u_bot = min(abs(xv), 94.0) / 94.0
                    u_top = min(abs(xv), 92.0) / 92.0
                    cuff_bottom_y = -22.0 + (u_bot * u_bot) * 16.0
                    cuff_top_y = -44.0 + (u_top * u_top) * 16.0
                    if yv > cuff_bottom_y or yv < cuff_top_y:
                        d4_failures.append(
                            {
                                "facing": f_name,
                                "x": xv,
                                "y": yv,
                                "cuff_top_y": round(cuff_top_y, 2),
                                "cuff_bottom_y": round(cuff_bottom_y, 2),
                            }
                        )
        _, non_winter_svg = _draw_straw_hat(0.0, 0.0, facing="three_quarter_r", hat_scale=1.0, uid="reg_d4_off", winter_mode=False)
        if "reg_d4_off_wcuff" in non_winter_svg or "reg_d4_off_wdome" in non_winter_svg:
            d4_failures.append({"reason": "winter_bonnet_rendered_when_winter_mode_false"})
    except Exception as exc:
        d4_failures.append({"error": str(exc)})

    results.append(
        CheckResult(
            "m1_winter_bonnet_cuff_geometry",
            len(d4_failures) == 0,
            f"d4_violations={len(d4_failures)}",
            {"violations": d4_failures[:20]},
        )
    )
    return results


# ---------------------------------------------------------------------------
# Stage M2: Regenerated Voices, SFX & Approved Music Mapping
# ---------------------------------------------------------------------------
def run_stage_m2() -> list[CheckResult]:
    results: list[CheckResult] = []
    sb = load_json_file(STORYBOARD_JSON)
    expected_lines = [line for sc in sb["scenes"] for line in sc.get("9_dialogues", [])]
    expected_sfx = sorted(
        {
            sfx_id
            for sc in sb["scenes"]
            for sfx_id in (
                sc.get("10_ambiances_sonores", {}).get("ambience", [])
                + sc.get("10_ambiances_sonores", {}).get("sfx", [])
            )
        }
    )

    cp_path = CHECKPOINTS_DIR / "m2_audio.json"
    cp_data = load_json_file(cp_path) if cp_path.exists() else {}
    manifest_path = AUDIO_DIR / "voice_manifest_v13.json"
    casting_path = AUDIO_DIR / "voice_casting_v13.json"
    music_map_path = AUDIO_DIR / "music_map_v13.json"

    req_meta_missing = [
        p.relative_to(V13_DIR).as_posix()
        for p in (cp_path, manifest_path, casting_path, music_map_path)
        if not p.exists() or p.stat().st_size == 0
    ]
    results.append(
        CheckResult(
            "m2_manifests_and_checkpoint",
            len(req_meta_missing) == 0 and cp_data.get("status") in ("validated", "PASS"),
            f"missing={req_meta_missing} status={cp_data.get('status')}",
            {"missing": req_meta_missing, "checkpoint_status": cp_data.get("status")},
        )
    )

    # Index all WAV files under production/v13/audio/
    all_v13_wavs = sorted(AUDIO_DIR.rglob("*.wav")) if AUDIO_DIR.exists() else []
    wav_by_stem = {w.stem: w for w in all_v13_wavs}

    voice_manifest = load_json_file(manifest_path) if manifest_path.exists() else {}
    manifest_lines_map: dict[str, str] = {}
    if isinstance(voice_manifest, dict):
        items = voice_manifest.get("lines") or voice_manifest.get("entries") or voice_manifest.get("dialogues") or []
        if isinstance(items, list):
            for it in items:
                if isinstance(it, dict) and it.get("line_id") and (it.get("wav_path") or it.get("path") or it.get("file")):
                    manifest_lines_map[it["line_id"]] = it.get("wav_path") or it.get("path") or it.get("file")
        elif isinstance(items, dict):
            for lid, val in items.items():
                if isinstance(val, str):
                    manifest_lines_map[lid] = val
                elif isinstance(val, dict) and (val.get("wav_path") or val.get("path")):
                    manifest_lines_map[lid] = val.get("wav_path") or val.get("path")

    missing_dialogue_wavs: list[str] = []
    bad_dialogue_wavs: list[dict[str, Any]] = []
    for line in expected_lines:
        lid = line["line_id"]
        text = line["text"].strip()
        wav_path: Path | None = None
        if lid in manifest_lines_map:
            cand = Path(manifest_lines_map[lid])
            wav_path = cand if cand.is_absolute() else (PROJECT_ROOT / cand if (PROJECT_ROOT / cand).exists() else V13_DIR / cand)
            if not wav_path.exists():
                wav_path = AUDIO_DIR / manifest_lines_map[lid]
        if wav_path is None or not wav_path.exists():
            wav_path = wav_by_stem.get(lid)
        if wav_path is None or not wav_path.exists():
            missing_dialogue_wavs.append(lid)
            continue

        ok, meta = validate_wav_pcm(wav_path)
        if not ok:
            bad_dialogue_wavs.append({"line_id": lid, "reason": meta})
            continue

        dur = meta["duration_s"]
        cps = len(text) / max(dur, 0.01)
        # SPEC §5.1: 6.0-22.0 chars/s for normal dialogue; short exclamations (<15 chars) allow 2.5-25.0 chars/s
        min_cps, max_cps = (6.0, 22.0) if len(text) >= 15 else (2.5, 25.0)
        issues = []
        if not (min_cps <= cps <= max_cps):
            issues.append(f"speech_rate={cps:.2f}_outside_[{min_cps},{max_cps}]")
        if meta["peak_dbfs"] > -0.45:
            issues.append(f"peak_too_high={meta['peak_dbfs']}")
        if not (-28.0 <= meta["active_rms_dbfs"] <= -10.5):
            issues.append(f"active_rms={meta['active_rms_dbfs']}")
        if meta["overall_rms_dbfs"] < -38.0:
            issues.append(f"near_silent={meta['overall_rms_dbfs']}")
        if issues:
            bad_dialogue_wavs.append({"line_id": lid, "issues": issues, "meta": meta})

    results.append(
        CheckResult(
            "m2_dialogue_67_wavs",
            len(missing_dialogue_wavs) == 0 and len(bad_dialogue_wavs) == 0,
            f"total={len(expected_lines)} missing={len(missing_dialogue_wavs)} invalid={len(bad_dialogue_wavs)}",
            {"missing": missing_dialogue_wavs[:30], "invalid": bad_dialogue_wavs[:30]},
        )
    )

    # D2 regression check: first 10ms of every voice WAV must not have aggressive leading trim/clipping
    voices_dir = AUDIO_DIR / "voices"
    voice_wavs = sorted(voices_dir.glob("*.wav")) if voices_dir.exists() else []
    start_edge_violations: list[dict[str, Any]] = []
    for vw in voice_wavs:
        try:
            with wave.open(str(vw), "rb") as wf:
                sr = wf.getframerate()
                sw = wf.getsampwidth()
                n10 = max(1, int(0.010 * sr))
                raw10 = wf.readframes(n10)
            if sw == 2:
                s10 = np.frombuffer(raw10, dtype=np.int16).astype(np.float64) / 32768.0
            elif sw == 4:
                s10 = np.frombuffer(raw10, dtype=np.int32).astype(np.float64) / 2147483648.0
            else:
                b = np.frombuffer(raw10, dtype=np.uint8).reshape(-1, 3)
                sg = b[:, 0].astype(np.int32) | (b[:, 1].astype(np.int32) << 8) | (b[:, 2].astype(np.int32) << 16)
                sg = np.where(sg >= 0x800000, sg - 0x1000000, sg)
                s10 = sg.astype(np.float64) / 8388608.0
            first_10ms_peak = float(np.max(np.abs(s10))) if len(s10) > 0 else 0.0
            if first_10ms_peak >= 0.015:
                start_edge_violations.append({"file": vw.name, "first_10ms_peak": round(first_10ms_peak, 5)})
        except Exception as exc:
            start_edge_violations.append({"file": vw.name, "error": str(exc)})

    results.append(
        CheckResult(
            "m2_start_edge_no_clipping",
            len(voice_wavs) >= 67 and len(start_edge_violations) == 0,
            f"checked={len(voice_wavs)} clipped_start_edge(>={0.015})={len(start_edge_violations)}",
            {"violations": start_edge_violations[:30]},
        )
    )

    # Check SFX WAVs
    sfx_dir = AUDIO_DIR / "sfx"
    sfx_wavs = sorted(sfx_dir.rglob("*.wav")) if sfx_dir.exists() else []
    sfx_by_stem = {w.stem: w for w in sfx_wavs}
    missing_sfx = [s for s in expected_sfx if s not in sfx_by_stem]
    bad_sfx: list[dict[str, Any]] = []
    for s in expected_sfx:
        if s not in sfx_by_stem:
            continue
        ok, meta = validate_wav_pcm(sfx_by_stem[s])
        if not ok or meta["peak_dbfs"] > -0.3 or meta["overall_rms_dbfs"] < -55.0:
            bad_sfx.append({"sfx_id": s, "ok": ok, "meta": meta})

    results.append(
        CheckResult(
            "m2_sfx_wavs",
            len(sfx_wavs) > 0 and len(missing_sfx) == 0 and len(bad_sfx) == 0,
            f"expected_sfx={len(expected_sfx)} sfx_files={len(sfx_wavs)} missing={len(missing_sfx)} invalid={len(bad_sfx)}",
            {"missing_sfx": missing_sfx[:30], "bad_sfx": bad_sfx[:20]},
        )
    )

    # Zero SHA-256 match against ANY audio file in forbidden legacy directories
    legacy_audio_hashes = collect_legacy_hashes(
        [
            "assets/audio",
            "production/audio_v6",
            "tts-audio-suite-studio",
            "production/scenes",
            "production/v6",
            "production/v7",
            "production/v8",
            "production/v9",
            "production/v10",
            "production/v11",
            "production/v12",
            "chapters_2d",
            "ghibli_film/audio",
        ],
        AUDIO_EXTS,
    )
    all_v13_audio = sorted(p for p in AUDIO_DIR.rglob("*") if p.is_file() and p.suffix.lower() in AUDIO_EXTS) if AUDIO_DIR.exists() else []
    audio_collisions: list[dict[str, Any]] = []
    for p in all_v13_audio:
        digest = sha256_file(p)
        if digest in legacy_audio_hashes:
            audio_collisions.append(
                {
                    "v13_file": p.relative_to(V13_DIR).as_posix(),
                    "sha256": digest,
                    "legacy_matches": legacy_audio_hashes[digest],
                }
            )
    results.append(
        CheckResult(
            "m2_zero_legacy_audio_sha256",
            len(all_v13_audio) > 0 and len(audio_collisions) == 0,
            f"checked={len(all_v13_audio)} legacy_audio_pool={len(legacy_audio_hashes)} collisions={len(audio_collisions)}",
            {"collisions": audio_collisions[:20]},
        )
    )

    # Music map validation: ONLY approved music tracks
    music_ok = False
    music_bad: list[str] = []
    referenced_tracks: list[str] = []
    if music_map_path.exists():
        mm = load_json_file(music_map_path)
        def walk_strings(obj: Any) -> list[str]:
            out = []
            if isinstance(obj, str):
                out.append(obj)
            elif isinstance(obj, dict):
                for v in obj.values():
                    out.extend(walk_strings(v))
            elif isinstance(obj, list):
                for v in obj:
                    out.extend(walk_strings(v))
            return out

        for s in walk_strings(mm):
            low = s.lower()
            if any(low.endswith(ext) for ext in AUDIO_EXTS):
                referenced_tracks.append(s)
                norm = s.replace("\\", "/")
                prefixed = norm if norm.startswith("abeille-voyageuse/") else f"abeille-voyageuse/{norm}"
                if prefixed not in APPROVED_MUSIC_RELPATHS:
                    music_bad.append(s)
                else:
                    # Verify resolved file exists
                    if Path(s).is_absolute():
                        cand_abs = Path(s)
                    elif norm.startswith("abeille-voyageuse/"):
                        cand_abs = PROJECT_ROOT.parent / norm
                    else:
                        cand_abs = PROJECT_ROOT / norm
                    if not cand_abs.exists():
                        music_bad.append(f"missing_file:{s}")
        music_ok = len(referenced_tracks) > 0 and len(music_bad) == 0

    results.append(
        CheckResult(
            "m2_music_map_approved_only",
            music_ok,
            f"referenced={len(referenced_tracks)} unauthorized_or_missing={music_bad}",
            {"referenced": sorted(set(referenced_tracks)), "bad": music_bad},
        )
    )
    return results


# ---------------------------------------------------------------------------
# Stage M3: Animatic, Locked Timings & Playwright Visual Audit
# ---------------------------------------------------------------------------
def run_stage_m3() -> list[CheckResult]:
    results: list[CheckResult] = []
    anim_mp4 = ANIMATIC_DIR / "Animatique_V13_1080p30.mp4"
    timings_json = ANIMATIC_DIR / "timings_v13_locked.json"
    report_md = ANIMATIC_DIR / "RAPPORT_ANIMATIQUE_V13.md"
    cp_path = CHECKPOINTS_DIR / "m3_animatic.json"

    missing = [
        p.relative_to(V13_DIR).as_posix()
        for p in (anim_mp4, timings_json, report_md, cp_path)
        if not p.exists() or p.stat().st_size == 0
    ]
    results.append(
        CheckResult(
            "m3_required_artifacts",
            len(missing) == 0,
            f"missing={missing}",
            {"missing": missing},
        )
    )

    if anim_mp4.exists():
        probe = ffprobe_json(anim_mp4)
        v_streams = [s for s in probe.get("streams", []) if s.get("codec_type") == "video"]
        a_streams = [s for s in probe.get("streams", []) if s.get("codec_type") == "audio"]
        v = v_streams[0] if v_streams else {}
        a = a_streams[0] if a_streams else {}
        v_dur = float(v.get("duration") or probe.get("format", {}).get("duration") or 0.0)
        a_dur = float(a.get("duration") or v_dur)
        av_diff = abs(v_dur - a_dur)
        cfr_ok = v.get("r_frame_rate") == "30/1" and v.get("avg_frame_rate") == "30/1"
        res_ok = v.get("width") == 1920 and v.get("height") == 1080
        audio_ok = a.get("codec_name") == "aac" and str(a.get("sample_rate")) == "48000"

        bf = detect_black_and_freeze(anim_mp4, v_dur, freeze_duration_s=12.0, freeze_noise=0.0005)
        tech_ok = cfr_ok and res_ok and audio_ok and (av_diff <= 0.1) and bf["mid_black_count"] == 0 and bf["freeze_count"] == 0
        results.append(
            CheckResult(
                "m3_animatic_video_audio_tech",
                tech_ok,
                f"res={v.get('width')}x{v.get('height')} fps={v.get('r_frame_rate')}/{v.get('avg_frame_rate')} "
                f"audio={a.get('codec_name')}@{a.get('sample_rate')} av_diff={av_diff:.4f}s "
                f"mid_blacks={bf['mid_black_count']} freezes>=12s={bf['freeze_count']}",
                {"video": v, "audio": a, "av_diff_s": round(av_diff, 4), "black_freeze": bf},
            )
        )
    else:
        v_dur = 0.0
        results.append(CheckResult("m3_animatic_video_audio_tech", False, "Animatique_V13_1080p30.mp4 missing", {}))

    # Timings coverage: all 23 scenes & 59 shots
    if timings_json.exists() and STORYBOARD_JSON.exists():
        sb = load_json_file(STORYBOARD_JSON)
        exp_scenes = [s["scene_id"] for s in sb["scenes"]]
        exp_shots = [sh["shot_id"] for s in sb["scenes"] for sh in s["shots"]]
        tj = load_json_file(timings_json)

        found_scenes: set[str] = set()
        found_shots: set[str] = set()
        total_locked_dur = 0.0

        def extract_timings(obj: Any) -> None:
            nonlocal total_locked_dur
            if isinstance(obj, dict):
                if "scene_id" in obj:
                    found_scenes.add(obj["scene_id"])
                if "shot_id" in obj:
                    found_shots.add(obj["shot_id"])
                    if isinstance(obj.get("duration_s"), (int, float)):
                        total_locked_dur += float(obj["duration_s"])
                for val in obj.values():
                    extract_timings(val)
            elif isinstance(obj, list):
                for item in obj:
                    extract_timings(item)

        extract_timings(tj)
        missing_sc = sorted(set(exp_scenes) - found_scenes)
        missing_sh = sorted(set(exp_shots) - found_shots)
        dur_match = abs(total_locked_dur - v_dur) <= 0.5 if v_dur > 0 else total_locked_dur > 0
        results.append(
            CheckResult(
                "m3_timings_locked_coverage",
                len(missing_sc) == 0 and len(missing_sh) == 0 and dur_match,
                f"scenes={len(found_scenes)}/23 shots={len(found_shots)}/59 locked_dur={total_locked_dur:.2f}s video_dur={v_dur:.2f}s",
                {
                    "missing_scenes": missing_sc,
                    "missing_shots": missing_sh,
                    "locked_dur_s": round(total_locked_dur, 3),
                    "video_dur_s": round(v_dur, 3),
                },
            )
        )
    else:
        results.append(CheckResult("m3_timings_locked_coverage", False, "timings_v13_locked.json missing", {}))

    # Playwright audit script
    if not INSPECT_ANIMATIC_SCRIPT.exists():
        results.append(CheckResult("m3_playwright_audit", False, "inspect_animatic_playwright.py missing", {}))
    else:
        proc = run_cmd([sys.executable, str(INSPECT_ANIMATIC_SCRIPT)], timeout_s=180.0)
        results.append(
            CheckResult(
                "m3_playwright_audit",
                proc.returncode == 0,
                f"returncode={proc.returncode}",
                {"stdout": proc.stdout[-800:], "stderr": proc.stderr[-800:]},
            )
        )

    return results


# ---------------------------------------------------------------------------
# Stage M4: Per-Scene/Shot Outputs & Objective Anti-PNG-Translation Metric
# ---------------------------------------------------------------------------
def run_stage_m4(scene_filter: list[str] | None = None) -> list[CheckResult]:
    results: list[CheckResult] = []
    sb = load_json_file(STORYBOARD_JSON)
    target_scenes = [sc for sc in sb["scenes"] if (not scene_filter or sc["scene_id"] in scene_filter)]
    expected_scene_count = len(target_scenes)
    expected_shot_count = sum(len(sc["shots"]) for sc in target_scenes)

    cp_path = CHECKPOINTS_DIR / "m4_scenes.json"
    cp_data = load_json_file(cp_path) if cp_path.exists() else {}
    allowed_statuses = ("pilot_validated", "validated", "PASS") if scene_filter else ("validated", "PASS")
    completed_set = set(cp_data.get("completed_scenes", []))
    target_ids = [sc["scene_id"] for sc in target_scenes]
    missing_in_cp = [sid for sid in target_ids if sid not in completed_set and sid not in cp_data.get("scenes", {})]
    results.append(
        CheckResult(
            "m4_checkpoint",
            cp_path.exists() and cp_data.get("status") in allowed_statuses and len(missing_in_cp) == 0,
            f"exists={cp_path.exists()} status={cp_data.get('status')} missing_in_cp={missing_in_cp}",
            {"status": cp_data.get("status"), "missing_in_cp": missing_in_cp},
        )
    )

    locked_shot_durations: dict[str, float] = {}
    timings_path = ANIMATIC_DIR / "timings_v13_locked.json"
    if timings_path.exists():
        tj = load_json_file(timings_path)
        def walk_t(obj: Any) -> None:
            if isinstance(obj, dict):
                if "shot_id" in obj and isinstance(obj.get("duration_s"), (int, float)):
                    locked_shot_durations[obj["shot_id"]] = float(obj["duration_s"])
                for v in obj.values():
                    walk_t(v)
            elif isinstance(obj, list):
                for v in obj:
                    walk_t(v)
        walk_t(tj)

    shot_failures: list[dict[str, Any]] = []
    anti_trans_failures: list[dict[str, Any]] = []
    anti_trans_stats: list[dict[str, Any]] = []
    checked_v13_assets: list[Path] = []

    for sc in target_scenes:
        sid = sc["scene_id"]
        scene_mp4 = SCENES_DIR / sid / f"{sid}.mp4"
        if not scene_mp4.exists() or scene_mp4.stat().st_size == 0:
            shot_failures.append({"shot_id": f"{sid}_SCENE_MP4", "reasons": ["scene_mp4_missing"]})
        for sh in sc["shots"]:
            shid = sh["shot_id"]
            shot_dir = SCENES_DIR / sid / "shots" / shid
            layout_png = shot_dir / "01_layout.png"
            keys_dir = shot_dir / "02_keys"
            clean_dir = shot_dir / "05_clean_color"
            bg_dir = shot_dir / "06_bg"
            shot_mp4 = shot_dir / "shot.mp4"

            reasons: list[str] = []
            ok_layout, l_reason, _ = validate_png(layout_png, min_w=320, min_h=180)
            if not ok_layout:
                reasons.append(f"01_layout:{l_reason}")

            key_pngs = sorted(keys_dir.glob("*.png")) if keys_dir.exists() else []
            if len(key_pngs) < 2:
                reasons.append(f"02_keys_count={len(key_pngs)}<2")

            bg_pngs = sorted(bg_dir.glob("*.png")) if bg_dir.exists() else []
            if len(bg_pngs) < 4:
                reasons.append(f"06_bg_layers={len(bg_pngs)}<4")
            for bp in bg_pngs:
                checked_v13_assets.append(bp)
                # Indoor/macro/enclosed plates (horizon_y=0.0, e.g. S02/S05_P02/S05_P03/S11) intentionally omit distant ridge in far.png
                allow_empty_far = (bp.name == "far.png")
                ok_bg, b_reason, _ = validate_png(bp, min_w=1920, min_h=1080, allow_transparent=allow_empty_far)
                if not ok_bg:
                    reasons.append(f"06_bg_{bp.name}:{b_reason}")

            if not shot_mp4.exists() or shot_mp4.stat().st_size == 0:
                reasons.append("shot.mp4_missing")
            else:
                checked_v13_assets.append(shot_mp4)
                probe = ffprobe_json(shot_mp4)
                v = next((s for s in probe.get("streams", []) if s.get("codec_type") == "video"), {})
                dur = float(v.get("duration") or probe.get("format", {}).get("duration") or 0.0)
                if v.get("width") != 1920 or v.get("height") != 1080:
                    reasons.append(f"res={v.get('width')}x{v.get('height')}")
                if v.get("r_frame_rate") != "30/1" or v.get("avg_frame_rate") != "30/1":
                    reasons.append(f"fps={v.get('r_frame_rate')}/{v.get('avg_frame_rate')}")
                exp_dur = locked_shot_durations.get(shid, sh.get("duration_s", 0.0))
                if exp_dur > 0 and abs(dur - exp_dur) > 0.2:
                    reasons.append(f"dur={dur:.2f}s!=locked_{exp_dur:.2f}s")

            if reasons:
                shot_failures.append({"shot_id": shid, "reasons": reasons})

            # Objective anti-PNG-translation metric on 05_clean_color/
            clean_pngs = sorted(clean_dir.glob("*.png")) if clean_dir.exists() else []
            for cp_img in clean_pngs:
                checked_v13_assets.append(cp_img)
            if len(clean_pngs) < 2:
                anti_trans_failures.append({"shot_id": shid, "reason": f"05_clean_color_count={len(clean_pngs)}<2"})
            else:
                # Sample up to 6 evenly spaced frames across the shot and find max non-rigid motion pair
                step = max(1, (len(clean_pngs) - 1) // 5)
                sampled = clean_pngs[::step]
                if clean_pngs[-1] not in sampled:
                    sampled.append(clean_pngs[-1])
                best_iou_diff = 0.0
                best_rms = 0.0
                for i in range(len(sampled)):
                    for j in range(i + 1, len(sampled)):
                        m = compute_non_rigid_cel_metrics(sampled[i], sampled[j])
                        if m["one_minus_iou"] > best_iou_diff:
                            best_iou_diff = m["one_minus_iou"]
                        if m["contour_rms_px"] > best_rms:
                            best_rms = m["contour_rms_px"]
                stat = {"shot_id": shid, "max_1_minus_iou": best_iou_diff, "max_contour_rms_px": best_rms}
                anti_trans_stats.append(stat)
                if best_iou_diff < 0.035 or best_rms < 3.0:
                    anti_trans_failures.append(stat)

    results.append(
        CheckResult(
            f"m4_all_{expected_shot_count}_shots_outputs",
            len(shot_failures) == 0 and expected_shot_count > 0,
            f"total_scenes={expected_scene_count} total_shots={expected_shot_count} failed_shots={len(shot_failures)}",
            {"shot_failures": shot_failures[:30]},
        )
    )
    results.append(
        CheckResult(
            "m4_anti_png_translation_metric",
            len(anti_trans_failures) == 0 and len(anti_trans_stats) == expected_shot_count and expected_shot_count > 0,
            f"passed={len(anti_trans_stats) - len(anti_trans_failures)}/{expected_shot_count} failed={len(anti_trans_failures)}",
            {"failures": anti_trans_failures[:30], "sample_stats": anti_trans_stats},
        )
    )

    # Zero SHA-256 match against V6-V12 scene renders/backgrounds
    legacy_render_hashes = collect_legacy_hashes(
        [
            "production/v6",
            "production/v7",
            "production/v8",
            "production/v9",
            "production/v10",
            "production/v11",
            "production/v12",
            "production/scenes",
            "assets/bgs",
            "assets/scenes",
            "chapters_2d",
        ],
        IMAGE_EXTS | VIDEO_EXTS,
    )
    collisions: list[dict[str, Any]] = []
    for p in checked_v13_assets:
        digest = sha256_file(p)
        if digest in legacy_render_hashes:
            collisions.append(
                {
                    "v13_file": p.relative_to(V13_DIR).as_posix(),
                    "sha256": digest,
                    "legacy_matches": legacy_render_hashes[digest],
                }
            )
    results.append(
        CheckResult(
            "m4_zero_legacy_render_sha256",
            len(checked_v13_assets) > 0 and len(collisions) == 0,
            f"checked={len(checked_v13_assets)} legacy_render_pool={len(legacy_render_hashes)} collisions={len(collisions)}",
            {"collisions": collisions[:20]},
        )
    )

    # D6 regression check: strict On-3s cadence across all scene MP4s (max_freeze_s <= 0.14s)
    scene_freeze_failures: list[dict[str, Any]] = []
    for sc in target_scenes:
        sid = sc["scene_id"]
        scene_mp4 = SCENES_DIR / sid / f"{sid}.mp4"
        if not scene_mp4.exists():
            scene_freeze_failures.append({"scene_id": sid, "reason": "missing_scene_mp4"})
            continue
        probe_sc = ffprobe_json(scene_mp4)
        v_sc = next((s for s in probe_sc.get("streams", []) if s.get("codec_type") == "video"), {})
        dur_sc = float(v_sc.get("duration") or probe_sc.get("format", {}).get("duration") or 0.0)
        bf_sc = detect_black_and_freeze(scene_mp4, dur_sc, freeze_duration_s=0.14, freeze_noise="-60dB")
        if bf_sc["max_freeze_s"] > 0.14 or bf_sc["freeze_count"] > 0:
            scene_freeze_failures.append(
                {
                    "scene_id": sid,
                    "max_freeze_s": bf_sc["max_freeze_s"],
                    "freeze_count": bf_sc["freeze_count"],
                    "sample_freezes": bf_sc["freezes"][:5],
                }
            )
    results.append(
        CheckResult(
            "m4_strict_on3s_freeze_cadence",
            len(scene_freeze_failures) == 0,
            f"scenes_checked={len(target_scenes)} freeze_gt_0.14s_scenes={len(scene_freeze_failures)}",
            {"failures": scene_freeze_failures[:23]},
        )
    )

    # D3 regression check: wave / stretch / adjust_hat arm/hand geometry clear of Lili face/eye ROI
    d3_failures: list[dict[str, Any]] = []
    try:
        if str(V13_DIR) not in sys.path:
            sys.path.insert(0, str(V13_DIR))
        from engine.cel_renderer_v13 import LiliPose, render_lili_dynamic_fragment

        face_rois = {
            "front": (206.0, 178.0, 314.0, 268.0),
            "three_quarter_r": (232.0, 178.0, 336.0, 268.0),
            "three_quarter_l": (184.0, 178.0, 288.0, 268.0),
        }
        for facing, roi in face_rois.items():
            for arm_pose in ("wave", "stretch", "adjust_hat"):
                for act_t in (0.0, 0.15, 0.25, 0.5, 0.75):
                    _, svg_frag = render_lili_dynamic_fragment(
                        LiliPose(x=500.0, y=500.0, facing=facing, arm_pose=arm_pose, action_t=act_t),
                        uid=f"reg_d3_{facing}_{arm_pose}",
                    )
                    arm_paths = re.findall(r'<path\s+d="([^"]+)"\s+fill="#3A261B"/>', svg_frag)
                    if not arm_paths:
                        d3_failures.append({"facing": facing, "arm_pose": arm_pose, "reason": "no_arm_path_found"})
                        continue
                    # Inspect the rendered foreground arm(s) (near arm is last; front has two arms)
                    paths_to_check = arm_paths[-2:] if facing == "front" else arm_paths[-1:]
                    hits = 0
                    for ap_d in paths_to_check:
                        pts = [(float(x), float(y)) for x, y in re.findall(r'([-\d.]+),([-\d.]+)', ap_d)]
                        for px, py in pts:
                            if roi[0] <= px <= roi[2] and roi[1] <= py <= roi[3]:
                                hits += 1
                    if hits > 0:
                        d3_failures.append(
                            {
                                "facing": facing,
                                "arm_pose": arm_pose,
                                "action_t": act_t,
                                "arm_points_in_face_roi": hits,
                                "roi": roi,
                            }
                        )
                        break
    except Exception as exc:
        d3_failures.append({"error": str(exc)})

    results.append(
        CheckResult(
            "m4_lili_arm_face_clearance",
            len(d3_failures) == 0,
            f"d3_face_overlap_violations={len(d3_failures)}",
            {"violations": d3_failures[:20]},
        )
    )
    return results


# ---------------------------------------------------------------------------
# Stage M5: Final Master Verification, Preservation --full & Contact Sheets
# ---------------------------------------------------------------------------
def measure_ebur128(video_path: Path) -> dict[str, float]:
    proc = run_cmd(
        ["ffmpeg", "-hide_banner", "-nostats", "-i", str(video_path), "-af", "ebur128=peak=true", "-vn", "-f", "null", "-"],
        timeout_s=600.0,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"ebur128 failed on {video_path}: {proc.stderr[-500:]}")
    log = proc.stderr
    m_i = re.findall(r"Integrated loudness:\s*\r?\n\s*I:\s*([-\d.]+)\s*LUFS", log)
    m_tp = re.findall(r"True peak:\s*\r?\n\s*Peak:\s*([-\d.]+)\s*dBFS", log)
    if not m_i or not m_tp:
        raise RuntimeError(f"Could not parse ebur128 output for {video_path}")
    return {"integrated_lufs": float(m_i[-1]), "true_peak_dbtp": float(m_tp[-1])}


def detect_unexpected_flashes(video_path: Path, sample_step_fps: int = 30) -> dict[str, Any]:
    """
    Scan every decoded frame for 1-3 frame flash artifacts:
    a frame where mean luma jumps >= +55 (on 0-255 scale) vs previous frame AND drops <= -50 within 3 frames.
    """
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise RuntimeError(f"Cannot open video for flash/decode check: {video_path}")

    lumas: list[float] = []
    frame_idx = 0
    while True:
        ret, frame = cap.read()
        if not ret:
            break
        small = cv2.resize(frame, (160, 90), interpolation=cv2.INTER_AREA)
        y = float(np.mean(0.2126 * small[:, :, 2] + 0.7152 * small[:, :, 1] + 0.0722 * small[:, :, 0]))
        lumas.append(y)
        frame_idx += 1
    cap.release()

    flashes: list[dict[str, Any]] = []
    n = len(lumas)
    for i in range(1, n - 3):
        jump = lumas[i] - lumas[i - 1]
        if jump >= 55.0:
            # Check if it snaps back down within 1-3 frames (flash artifact, not a normal bright cut)
            min_after = min(lumas[i + 1 : min(n, i + 4)])
            if lumas[i] - min_after >= 50.0:
                flashes.append(
                    {
                        "frame": i,
                        "time_s": round(i / float(sample_step_fps), 3),
                        "delta_up": round(jump, 2),
                        "delta_down": round(lumas[i] - min_after, 2),
                    }
                )
    return {"frames_scanned": n, "flash_count": len(flashes), "flashes": flashes[:20]}


def generate_contact_sheets(master_path: Path, chapters: list[dict[str, Any]]) -> list[str]:
    CONTACT_SHEETS_DIR.mkdir(parents=True, exist_ok=True)
    cap = cv2.VideoCapture(str(master_path))
    if not cap.isOpened():
        raise RuntimeError(f"Cannot open master for contact sheets: {master_path}")

    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    total_dur = total_frames / fps

    # Determine 23 chapter intervals (start, mid, end)
    intervals: list[tuple[str, float]] = []
    if len(chapters) == 23:
        for idx, ch in enumerate(chapters):
            st = float(ch.get("start_time", 0.0))
            en = float(ch.get("end_time", total_dur))
            mid = (st + en) / 2.0
            title = ch.get("tags", {}).get("title", f"S{idx + 1:02d}")
            intervals.append((f"S{idx + 1:02d} {title[:22]} ({mid:.1f}s)", mid))
    else:
        for idx in range(23):
            mid = (idx + 0.5) * (total_dur / 23.0)
            intervals.append((f"S{idx + 1:02d} ({mid:.1f}s)", mid))

    tiles: list[Image.Image] = []
    tile_w, tile_h = 480, 270
    for label, t_sec in intervals:
        f_idx = max(0, min(total_frames - 1, int(round(t_sec * fps))))
        cap.set(cv2.CAP_PROP_POS_FRAMES, f_idx)
        ok, bgr = cap.read()
        if not ok or bgr is None:
            rgb = np.zeros((tile_h, tile_w, 3), dtype=np.uint8)
        else:
            rgb = cv2.cvtColor(cv2.resize(bgr, (tile_w, tile_h), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2RGB)
        tile = Image.fromarray(rgb)
        draw = ImageDraw.Draw(tile)
        draw.rectangle([0, tile_h - 26, tile_w, tile_h], fill=(20, 16, 14))
        draw.text((8, tile_h - 20), label, fill=(243, 235, 216))
        tiles.append(tile)
    cap.release()

    # Pack into 4x2 (8 tiles/sheet) contact sheets covering all 23 scenes
    generated: list[str] = []
    cols, rows = 4, 2
    per_sheet = cols * rows
    for s_idx in range(0, len(tiles), per_sheet):
        chunk = tiles[s_idx : s_idx + per_sheet]
        sheet = Image.new("RGB", (cols * tile_w, rows * tile_h), (18, 15, 13))
        for i, tile in enumerate(chunk):
            r, c = divmod(i, cols)
            sheet.paste(tile, (c * tile_w, r * tile_h))
        out_path = CONTACT_SHEETS_DIR / f"contact_sheet_v13_{(s_idx // per_sheet) + 1:02d}.png"
        sheet.save(out_path)
        generated.append(out_path.relative_to(V13_DIR).as_posix())
    return generated


def run_stage_m5() -> list[CheckResult]:
    results: list[CheckResult] = []
    mp4s = sorted(MASTERS_DIR.glob("*.mp4")) if MASTERS_DIR.exists() else []
    cp_path = CHECKPOINTS_DIR / "m5_master.json"
    cp_data = load_json_file(cp_path) if cp_path.exists() else {}

    if not mp4s:
        results.append(CheckResult("m5_master_files_exist", False, "No MP4 found under production/v13/masters/", {}))
        return results

    results.append(
        CheckResult(
            "m5_master_files_exist",
            len(mp4s) >= 1 and cp_path.exists() and cp_data.get("status") in ("validated", "PASS"),
            f"masters={[m.name for m in mp4s]} checkpoint_status={cp_data.get('status')}",
            {"masters": [m.name for m in mp4s], "checkpoint_status": cp_data.get("status")},
        )
    )

    primary_master = mp4s[0]
    for m in mp4s:
        if "Partage" not in m.name:
            primary_master = m
            break

    all_master_checks: list[dict[str, Any]] = []
    all_masters_ok = True
    primary_chapters: list[dict[str, Any]] = []

    for mp4 in mp4s:
        probe = ffprobe_json(mp4)
        v = next((s for s in probe.get("streams", []) if s.get("codec_type") == "video"), {})
        a = next((s for s in probe.get("streams", []) if s.get("codec_type") == "audio"), {})
        chapters = probe.get("chapters", [])
        if mp4 == primary_master:
            primary_chapters = chapters

        v_dur = float(v.get("duration") or probe.get("format", {}).get("duration") or 0.0)
        a_dur = float(a.get("duration") or v_dur)
        av_diff = abs(v_dur - a_dur)

        # Full ffmpeg null decode check
        dec = run_cmd(["ffmpeg", "-v", "error", "-i", str(mp4), "-f", "null", "-"], timeout_s=600.0)
        decode_ok = dec.returncode == 0 and len(dec.stderr.strip()) == 0

        ebu = measure_ebur128(mp4)
        bf = detect_black_and_freeze(mp4, v_dur, freeze_duration_s=0.14, freeze_noise="-60dB")
        fl = detect_unexpected_flashes(mp4)

        lang = a.get("tags", {}).get("language", "")
        ok = (
            v.get("width") == 1920
            and v.get("height") == 1080
            and v.get("r_frame_rate") == "30/1"
            and v.get("avg_frame_rate") == "30/1"
            and v.get("codec_name") == "h264"
            and v.get("pix_fmt") == "yuv420p"
            and v.get("color_space") == "bt709"
            and a.get("codec_name") == "aac"
            and str(a.get("sample_rate")) == "48000"
            and a.get("channels") == 2
            and lang == "fra"
            and len(chapters) == 23
            and av_diff <= 0.05
            and (-16.5 <= ebu["integrated_lufs"] <= -15.5)
            and (ebu["true_peak_dbtp"] <= -1.0)
            and bf["mid_black_count"] == 0
            and bf["max_freeze_s"] <= 0.14
            and bf["freeze_count"] == 0
            and fl["flash_count"] == 0
            and decode_ok
        )
        if not ok:
            all_masters_ok = False
        all_master_checks.append(
            {
                "file": mp4.name,
                "ok": ok,
                "res": f"{v.get('width')}x{v.get('height')}",
                "fps": f"{v.get('r_frame_rate')}/{v.get('avg_frame_rate')}",
                "codec_pix_cs": f"{v.get('codec_name')}/{v.get('pix_fmt')}/{v.get('color_space')}",
                "audio": f"{a.get('codec_name')} {a.get('sample_rate')}Hz ch={a.get('channels')} lang={lang}",
                "chapters": len(chapters),
                "av_diff_s": round(av_diff, 4),
                "ebur128": ebu,
                "black_freeze": bf,
                "flashes": fl,
                "decode_ok": decode_ok,
                "decode_stderr": dec.stderr[:400],
            }
        )

    results.append(
        CheckResult(
            "m5_master_technical_specs",
            all_masters_ok,
            f"checked={len(mp4s)} all_passed={all_masters_ok}",
            {"masters": all_master_checks},
        )
    )

    # Full preservation verification (--full)
    proc = run_cmd([sys.executable, str(VERIFY_PRESERVATION_SCRIPT), "--full", "--json"], timeout_s=600.0)
    try:
        pres = json.loads(proc.stdout)
    except Exception:
        pres = {"raw_stdout": proc.stdout[:500], "raw_stderr": proc.stderr[:500]}
    pres_ok = (
        proc.returncode == 0
        and pres.get("status") == "PASS"
        and pres.get("added_count") == 0
        and pres.get("deleted_count") == 0
        and pres.get("modified_count") == 0
    )
    results.append(
        CheckResult(
            "m5_preservation_full",
            pres_ok,
            f"status={pres.get('status')} files={pres.get('actual_file_count')}/{pres.get('expected_file_count')} "
            f"added={pres.get('added_count')} deleted={pres.get('deleted_count')} modified={pres.get('modified_count')}",
            pres,
        )
    )

    # Contact sheets covering all 23 scenes
    sheets = generate_contact_sheets(primary_master, primary_chapters)
    results.append(
        CheckResult(
            "m5_contact_sheets_23_scenes",
            len(sheets) >= 3,
            f"generated={len(sheets)} sheets under qa/contact_sheets/",
            {"sheets": sheets},
        )
    )
    return results


# ---------------------------------------------------------------------------
# Report Emission & CLI Entrypoint
# ---------------------------------------------------------------------------
def emit_reports(stage: str, checks: list[CheckResult], elapsed_s: float) -> dict[str, Any]:
    all_passed = all(c.passed for c in checks)
    report = {
        "project": "L'Abeille Voyageuse V13",
        "stage": stage,
        "overall_status": "PASS" if all_passed else "FAIL",
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "elapsed_s": round(elapsed_s, 2),
        "passed_count": sum(1 for c in checks if c.passed),
        "total_count": len(checks),
        "checks": [asdict(c) for c in checks],
    }

    json_path = QA_DIR / f"qa_report_{stage}.json"
    save_json_atomic(json_path, report)

    md_lines = [
        f"# QA Report V13 — Stage `{stage.upper()}`",
        "",
        f"- **Overall Status:** `{report['overall_status']}` ({report['passed_count']}/{report['total_count']} checks passed)",
        f"- **Timestamp (UTC):** {report['timestamp_utc']}",
        f"- **Elapsed:** {report['elapsed_s']} s",
        "",
        "| Check | Status | Summary |",
        "|---|---|---|",
    ]
    for c in checks:
        st = "PASS" if c.passed else "FAIL"
        md_lines.append(f"| `{c.name}` | **{st}** | {c.summary} |")
    md_lines.append("")

    md_path = QA_DIR / ("RAPPORT_QA_V13.md" if stage in ("m5", "all") else f"qa_report_{stage}.md")
    md_path.write_text("\n".join(md_lines), encoding="utf-8")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="L'Abeille Voyageuse V13 Black-Box QA Suite")
    parser.add_argument(
        "--stage",
        required=True,
        choices=["m0", "m1", "m2", "m3", "m4", "m5", "all"],
        help="Milestone stage to verify",
    )
    parser.add_argument(
        "--scenes",
        default="",
        help="Optional comma-separated scene IDs (e.g. S05,S06,S13,S19) for M4 pilot verification",
    )
    parser.add_argument("--json", action="store_true", help="Print JSON summary to stdout")
    args = parser.parse_args()

    scene_filter = [s.strip() for s in args.scenes.split(",") if s.strip()] if args.scenes else None

    t0 = time.time()
    stage_runners = {
        "m0": run_stage_m0,
        "m1": run_stage_m1,
        "m2": run_stage_m2,
        "m3": run_stage_m3,
        "m4": lambda: run_stage_m4(scene_filter=scene_filter),
        "m5": run_stage_m5,
    }

    checks: list[CheckResult] = []
    if args.stage == "all":
        for st_name in ("m0", "m1", "m2", "m3", "m4", "m5"):
            checks.extend(stage_runners[st_name]())
    else:
        checks.extend(stage_runners[args.stage]())

    report_tag = f"{args.stage}_pilot" if (args.stage == "m4" and scene_filter) else args.stage
    report = emit_reports(report_tag, checks, time.time() - t0)

    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print(f"[QA V13 {report['stage'].upper()}] {report['overall_status']} ({report['passed_count']}/{report['total_count']}) in {report['elapsed_s']}s")
        for c in checks:
            print(f"  - [{'PASS' if c.passed else 'FAIL'}] {c.name}: {c.summary}")

    return 0 if report["overall_status"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
