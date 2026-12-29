"""
verify_baselines_readonly_v8.py — Strictly Non-Destructive / Read-Only Baseline & Legacy QA Verifier.

Guarantees zero mutations to production/v6/, production/v7/, production/masters/,
production/pose_library/, assets/, or scripts/ (including __pycache__ via dont_write_bytecode).
All redirected legacy QA outputs go exclusively under production/v8/qa/legacy_checks/
and the consolidated JSON report is written to production/v8/qa/legacy_preservation_check.json.
"""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import hashlib
import importlib.util
import json
import os
import subprocess
import time
import wave
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
V8_DIR = HERE.parent
PRODUCTION_DIR = V8_DIR.parent
PROJECT_DIR = PRODUCTION_DIR.parent
WORKSPACE_ROOT = PROJECT_DIR.parent

LEGACY_CHECKS_DIR = HERE / "legacy_checks"
REPORT_PATH = HERE / "legacy_preservation_check.json"

BASELINE_JSON = PRODUCTION_DIR / "v6" / "validation_reports" / "baseline_preservation.json"
VOICES_DIR = PRODUCTION_DIR / "audio_v6" / "voices"
VOICE_MANIFEST = PRODUCTION_DIR / "audio_v6" / "voice_manifest.json"
TTS_OUTPUTS_DIR = WORKSPACE_ROOT / "tts-audio-suite-studio" / "outputs_abeille_voyageuse"

EXPECTED_TTS_WAVS = [
    "01_lili_pollen_magique_qwen3_vd.wav",
    "02_lili_coquelicots_emerveillement_qwen3_vd.wav",
    "03_vieux_tournesol_sagesse_qwen3_vd.wav",
    "04_narratrice_conte_prairie_qwen3_vd.wav",
    "05_fleurs_merci_chatterbox23l_v3.wav",
]

EXPECTED_MASTERS = {
    "V6": {
        "path": PRODUCTION_DIR / "masters" / "L_Abeille_Voyageuse_Film_Animation_2D_1080p30_V6.mp4",
        "expected_bytes": 1786956045,
        "min_chapters": 21,
    },
    "V6_Partage": {
        "path": PRODUCTION_DIR / "masters" / "L_Abeille_Voyageuse_Film_Animation_2D_1080p30_V6_Partage.mp4",
        "expected_bytes": 336812216,
        "min_chapters": 21,
    },
    "V7": {
        "path": PRODUCTION_DIR / "masters" / "L_Abeille_Voyageuse_Film_Animation_2D_Cinema_V7_1080p30.mp4",
        "expected_bytes": 715928635,
        "min_chapters": 21,
    },
}

FAST_HASH_CHUNK = 4 * 1024 * 1024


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
    if mode == "head_mid_tail_4mb_sha256":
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


def snapshot_tree(root: Path) -> dict[str, tuple[int, int]]:
    snap: dict[str, tuple[int, int]] = {}
    if not root.exists():
        return snap
    for p in sorted(root.rglob("*")):
        if p.is_file():
            st = p.stat()
            snap[str(p.relative_to(root))] = (st.st_size, st.st_mtime_ns)
    return snap


def diff_snapshots(before: dict[str, tuple[int, int]], after: dict[str, tuple[int, int]]) -> dict[str, Any]:
    added = sorted(k for k in after if k not in before)
    removed = sorted(k for k in before if k not in after)
    modified = sorted(k for k in before if k in after and before[k] != after[k])
    return {
        "untouched": not added and not removed and not modified,
        "added": added,
        "removed": removed,
        "modified": modified,
    }


def load_module_from_path(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot load {path}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def check_baseline_hashes_in_memory() -> dict[str, Any]:
    if not BASELINE_JSON.exists():
        return {"pass": False, "error": f"Missing {BASELINE_JSON}"}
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

    git_head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=WORKSPACE_ROOT, text=True).strip()
    git_status_sb = subprocess.check_output(["git", "status", "-sb"], cwd=WORKSPACE_ROOT, text=True).splitlines()[0]
    git_status_s = subprocess.check_output(["git", "status", "-s"], cwd=WORKSPACE_ROOT, text=True)
    preserved_set = {e["relpath"] for e in baseline["files"]}
    git_modified_preserved = []
    for ln in git_status_s.splitlines():
        if len(ln) > 3:
            st_code = ln[:2]
            rel_p = ln[3:].strip().strip('"')
            if rel_p in preserved_set and st_code.strip() != "??":
                git_modified_preserved.append(ln)

    passed = (
        not missing
        and not size_mismatch
        and not hash_mismatch
        and not git_modified_preserved
        and git_head == baseline["baseline_git"]["head"]
        and "ahead" not in git_status_sb.lower()
    )
    return {
        "pass": passed,
        "file_count": baseline["file_count"],
        "verified_count": verified,
        "missing": missing,
        "size_mismatch": size_mismatch,
        "hash_mismatch": hash_mismatch,
        "mtime_changed_count": len(mtime_changed),
        "git_head_match": git_head == baseline["baseline_git"]["head"],
        "git_status_branch": git_status_sb,
        "git_modified_preserved": git_modified_preserved,
    }


def check_masters_and_audio() -> dict[str, Any]:
    masters_res: dict[str, Any] = {}
    masters_ok = True
    for key, spec in EXPECTED_MASTERS.items():
        p: Path = spec["path"]
        if not p.exists():
            masters_res[key] = {"pass": False, "exists": False, "path": str(p)}
            masters_ok = False
            continue
        sz = p.stat().st_size
        raw = subprocess.check_output(
            ["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", "-show_chapters", str(p)],
            text=True,
            encoding="utf-8",
        )
        pr = json.loads(raw)
        vs = next((s for s in pr.get("streams", []) if s.get("codec_type") == "video"), {})
        aus = next((s for s in pr.get("streams", []) if s.get("codec_type") == "audio"), {})
        chapters = len(pr.get("chapters", []))
        ok = (
            sz == spec["expected_bytes"]
            and int(vs.get("width", 0)) == 1920
            and int(vs.get("height", 0)) == 1080
            and vs.get("r_frame_rate") == "30/1"
            and vs.get("codec_name") == "h264"
            and vs.get("pix_fmt") == "yuv420p"
            and aus.get("codec_name") == "aac"
            and int(aus.get("sample_rate", 0)) == 48000
            and chapters >= spec["min_chapters"]
        )
        if not ok:
            masters_ok = False
        masters_res[key] = {
            "pass": ok,
            "size_bytes": sz,
            "expected_bytes": spec["expected_bytes"],
            "width": vs.get("width"),
            "height": vs.get("height"),
            "r_frame_rate": vs.get("r_frame_rate"),
            "pix_fmt": vs.get("pix_fmt"),
            "audio_sample_rate": aus.get("sample_rate"),
            "chapters": chapters,
            "duration_s": round(float(pr.get("format", {}).get("duration", 0.0)), 3),
        }

    # 50 voice WAVs
    voice_wavs = sorted(VOICES_DIR.glob("*.wav")) if VOICES_DIR.exists() else []
    bad_voices: list[dict[str, Any]] = []
    for w in voice_wavs:
        try:
            with wave.open(str(w), "rb") as wf:
                if wf.getframerate() != 48000 or wf.getnframes() == 0:
                    bad_voices.append({"file": w.name, "sr": wf.getframerate(), "frames": wf.getnframes()})
        except Exception as exc:
            bad_voices.append({"file": w.name, "error": str(exc)})
    voices_ok = len(voice_wavs) == 50 and VOICE_MANIFEST.exists() and not bad_voices

    # 5 tts-audio-suite-studio WAVs
    tts_details: list[dict[str, Any]] = []
    tts_ok = True
    for name in EXPECTED_TTS_WAVS:
        p = TTS_OUTPUTS_DIR / name
        if not p.exists():
            tts_details.append({"file": name, "exists": False})
            tts_ok = False
            continue
        with wave.open(str(p), "rb") as wf:
            sr = wf.getframerate()
            nf = wf.getnframes()
            ch = wf.getnchannels()
        ok = sr == 48000 and nf > 0
        if not ok:
            tts_ok = False
        tts_details.append({"file": name, "exists": True, "sample_rate": sr, "channels": ch, "duration_s": round(nf / float(sr), 3)})

    return {
        "pass": masters_ok and voices_ok and tts_ok,
        "masters": masters_res,
        "voices_50_wavs": {
            "pass": voices_ok,
            "count": len(voice_wavs),
            "manifest_exists": VOICE_MANIFEST.exists(),
            "bad_wavs": bad_voices,
        },
        "tts_5_wavs": {
            "pass": tts_ok,
            "count": len([d for d in tts_details if d.get("exists")]),
            "files": tts_details,
        },
    }


def run_stdout_script(script_rel: str) -> dict[str, Any]:
    script_path = PROJECT_DIR / script_rel
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    t0 = time.time()
    proc = subprocess.run(
        [sys.executable, "-B", str(script_path)],
        cwd=str(PROJECT_DIR),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return {
        "script": script_rel,
        "returncode": proc.returncode,
        "pass": proc.returncode == 0,
        "elapsed_s": round(time.time() - t0, 2),
        "stdout_tail": proc.stdout.strip().splitlines()[-15:],
        "stderr_tail": proc.stderr.strip().splitlines()[-10:],
    }


def run_redirected_v6_preservation() -> dict[str, Any]:
    out_dir = LEGACY_CHECKS_DIR / "v6_preservation"
    out_dir.mkdir(parents=True, exist_ok=True)
    qa_v6 = load_module_from_path("qa_v6_suite_readonly", PRODUCTION_DIR / "v6" / "qa_v6_suite.py")
    qa_v6.REPORTS_DIR = out_dir
    res = qa_v6.run_preservation_mode()
    return {
        "pass": bool(res.get("pass")),
        "verified_count": res.get("verified_count"),
        "baseline_file_count": res.get("baseline_file_count"),
        "redirected_report": str(out_dir / "qa_preservation_report.json"),
    }


def run_redirected_qa_compare_v6_v7() -> dict[str, Any]:
    out_dir = LEGACY_CHECKS_DIR / "v7_compare"
    out_dir.mkdir(parents=True, exist_ok=True)
    mod = load_module_from_path("qa_compare_v6_v7_readonly", PRODUCTION_DIR / "v7" / "qa_compare_v6_v7.py")
    mod.QA_DIR = out_dir
    mod.OUT_CMP_MP4 = out_dir / "Comparatif_Pilote_V6_vs_V7_1080p30.mp4"
    rc = mod.main()
    rep = json.loads((out_dir / "qa_pilot_v7_report.json").read_text(encoding="utf-8"))
    return {
        "pass": rc == 0 and rep["scan"]["mid_black_frames"] == 0 and rep["scan"]["unexpected_flashes"] == 0,
        "returncode": rc,
        "redirected_dir": str(out_dir),
        "probe": rep["probe"],
        "loudness": rep["loudness"],
        "scan": rep["scan"],
    }


def run_redirected_qa_full_film_v7() -> dict[str, Any]:
    out_dir = LEGACY_CHECKS_DIR / "v7_full_film"
    out_dir.mkdir(parents=True, exist_ok=True)
    mod = load_module_from_path("qa_full_film_v7_readonly", PRODUCTION_DIR / "v7" / "qa_full_film_v7.py")
    mod.QA_DIR = out_dir
    rc = mod.main()
    rep = json.loads((out_dir / "qa_full_film_v7_report.json").read_text(encoding="utf-8"))
    return {
        "pass": rc == 0 and bool(rep.get("decode_ok")),
        "returncode": rc,
        "redirected_dir": str(out_dir),
        "probe": rep["probe"],
        "loudness": rep["loudness"],
        "decode_ok": rep["decode_ok"],
    }


def run_redirected_qa_ch06_integration() -> dict[str, Any]:
    out_dir = LEGACY_CHECKS_DIR / "ch06_integration"
    out_dir.mkdir(parents=True, exist_ok=True)
    sheet_out = out_dir / "ch06_integration_sheet.jpg"
    video_path = PROJECT_DIR / "ghibli_film" / "L_Abeille_Voyageuse_Film_Studio_Ghibli_1080p_V3.mp4"
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    proc = subprocess.run(
        [
            sys.executable,
            "-B",
            str(PROJECT_DIR / "scripts" / "qa_ch06_integration.py"),
            str(video_path),
            "--ch06-start",
            "141.587",
            "--ch06-end",
            "157.374",
            "--expect-chapters",
            "12",
            "--sheet",
            str(sheet_out),
        ],
        cwd=str(PROJECT_DIR),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    parsed: dict[str, Any] = {}
    if proc.stdout.strip():
        try:
            parsed = json.loads(proc.stdout)
        except json.JSONDecodeError:
            parsed = {"raw_stdout": proc.stdout[-500:]}
    (out_dir / "qa_ch06_integration_report.json").write_text(
        json.dumps(parsed, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return {
        "pass": proc.returncode == 0 and bool(parsed.get("all_pass", False)),
        "returncode": proc.returncode,
        "checks": parsed.get("checks"),
        "redirected_sheet": str(sheet_out),
    }


def main() -> int:
    LEGACY_CHECKS_DIR.mkdir(parents=True, exist_ok=True)

    v6_before = snapshot_tree(PRODUCTION_DIR / "v6")
    v7_before = snapshot_tree(PRODUCTION_DIR / "v7")
    masters_before = snapshot_tree(PRODUCTION_DIR / "masters")
    pose_before = snapshot_tree(PRODUCTION_DIR / "pose_library")
    assets_before = snapshot_tree(PROJECT_DIR / "assets")

    print("=== [1/6] In-Memory Baseline Preservation (205+ hashes) ===")
    baseline_res = check_baseline_hashes_in_memory()
    print(f"  pass={baseline_res['pass']} ({baseline_res.get('verified_count')}/{baseline_res.get('file_count')})")

    print("=== [2/6] V6/V7 Masters, 50 Voice WAVs & 5 TTS WAVs ===")
    masters_audio_res = check_masters_and_audio()
    print(f"  pass={masters_audio_res['pass']}")

    print("=== [3/6] Stdout-Only Legacy QA (qa_ch06_pilot.py, qa_full_film_2d.py) ===")
    ch06_pilot_res = run_stdout_script("scripts/qa_ch06_pilot.py")
    full_2d_res = run_stdout_script("scripts/qa_full_film_2d.py")
    print(f"  qa_ch06_pilot={ch06_pilot_res['pass']} | qa_full_film_2d={full_2d_res['pass']}")

    print("=== [4/6] Redirected Legacy QA (qa_v6_suite --mode preservation, qa_ch06_integration) ===")
    v6_pres_res = run_redirected_v6_preservation()
    ch06_int_res = run_redirected_qa_ch06_integration()
    print(f"  v6_preservation={v6_pres_res['pass']} | ch06_integration={ch06_int_res['pass']}")

    print("=== [5/6] Redirected V7 QA (qa_compare_v6_v7, qa_full_film_v7) ===")
    v7_cmp_res = run_redirected_qa_compare_v6_v7()
    v7_film_res = run_redirected_qa_full_film_v7()
    print(f"  qa_compare_v6_v7={v7_cmp_res['pass']} | qa_full_film_v7={v7_film_res['pass']}")

    print("=== [6/6] Zero-Mutation Guard on Protected Trees ===")
    mutations = {
        "production_v6": diff_snapshots(v6_before, snapshot_tree(PRODUCTION_DIR / "v6")),
        "production_v7": diff_snapshots(v7_before, snapshot_tree(PRODUCTION_DIR / "v7")),
        "production_masters": diff_snapshots(masters_before, snapshot_tree(PRODUCTION_DIR / "masters")),
        "production_pose_library": diff_snapshots(pose_before, snapshot_tree(PRODUCTION_DIR / "pose_library")),
        "assets": diff_snapshots(assets_before, snapshot_tree(PROJECT_DIR / "assets")),
    }
    zero_mutations = all(m["untouched"] for m in mutations.values())
    print(f"  zero_mutations={zero_mutations}")

    overall_pass = (
        baseline_res["pass"]
        and masters_audio_res["pass"]
        and ch06_pilot_res["pass"]
        and full_2d_res["pass"]
        and v6_pres_res["pass"]
        and ch06_int_res["pass"]
        and v7_cmp_res["pass"]
        and v7_film_res["pass"]
        and zero_mutations
    )

    report = {
        "timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "overall_pass": overall_pass,
        "baseline_hashes": baseline_res,
        "masters_and_audio": masters_audio_res,
        "stdout_qa": {
            "qa_ch06_pilot": ch06_pilot_res,
            "qa_full_film_2d": full_2d_res,
        },
        "redirected_qa": {
            "qa_v6_suite_preservation": v6_pres_res,
            "qa_ch06_integration": ch06_int_res,
            "qa_compare_v6_v7": v7_cmp_res,
            "qa_full_film_v7": v7_film_res,
        },
        "protected_trees_zero_mutations": {
            "pass": zero_mutations,
            "trees": mutations,
        },
    }
    REPORT_PATH.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\n[REPORT SAVED] {REPORT_PATH} | overall_pass={overall_pass}")
    return 0 if overall_pass else 1


if __name__ == "__main__":
    raise SystemExit(main())
