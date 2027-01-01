#!/usr/bin/env python3
"""
verify_preservation_v13.py — Read-only preservation & integrity verifier for L'Abeille Voyageuse V13.

Inventories all files in `abeille-voyageuse/` outside `production/v13/` into
`abeille-voyageuse/production/v13/MANIFEST_BASELINE_SHA256.json` and verifies that
no file outside `production/v13/` has been added, deleted, or modified.

Usage:
  python verify_preservation_v13.py --init
  python verify_preservation_v13.py --fast
  python verify_preservation_v13.py --full
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

V13_DIR = Path(__file__).resolve().parents[1]
PROJECT_ROOT = V13_DIR.parents[1]
MANIFEST_PATH = V13_DIR / "MANIFEST_BASELINE_SHA256.json"
LARGE_FILE_THRESHOLD_BYTES = 50 * 1024 * 1024  # 50 MiB
PARTIAL_CHUNK_BYTES = 1024 * 1024  # 1 MiB head/mid/tail


def is_excluded(rel_posix: str) -> bool:
    return rel_posix == "production/v13" or rel_posix.startswith("production/v13/")


def compute_full_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            chunk = f.read(4 * 1024 * 1024)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def compute_partial_sha256(path: Path, size: int) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        head = f.read(PARTIAL_CHUNK_BYTES)
        h.update(head)
        if size > 2 * PARTIAL_CHUNK_BYTES:
            mid_pos = max(0, (size // 2) - (PARTIAL_CHUNK_BYTES // 2))
            f.seek(mid_pos)
            h.update(f.read(PARTIAL_CHUNK_BYTES))
        if size > PARTIAL_CHUNK_BYTES:
            tail_pos = max(0, size - PARTIAL_CHUNK_BYTES)
            f.seek(tail_pos)
            h.update(f.read(PARTIAL_CHUNK_BYTES))
    return h.hexdigest()


def scan_project_files() -> list[tuple[str, Path]]:
    files: list[tuple[str, Path]] = []
    for root, dirs, filenames in os.walk(PROJECT_ROOT):
        root_path = Path(root)
        rel_dir = root_path.relative_to(PROJECT_ROOT).as_posix()
        if rel_dir == ".":
            rel_dir = ""
        # Prune production/v13 cleanly during walk
        pruned_dirs = []
        for d in sorted(dirs):
            cand = f"{rel_dir}/{d}" if rel_dir else d
            if not is_excluded(cand):
                pruned_dirs.append(d)
        dirs[:] = pruned_dirs
        for fname in sorted(filenames):
            rel_file = f"{rel_dir}/{fname}" if rel_dir else fname
            if not is_excluded(rel_file):
                files.append((rel_file, root_path / fname))
    files.sort(key=lambda item: item[0])
    return files


def build_manifest() -> dict:
    t0 = time.time()
    scanned = scan_project_files()
    entries: dict[str, dict] = {}
    total_bytes = 0
    large_count = 0
    for rel_posix, fpath in scanned:
        st = fpath.stat()
        size = st.st_size
        mtime_ns = st.st_mtime_ns
        total_bytes += size
        full_sha = compute_full_sha256(fpath)
        entry = {
            "size": size,
            "mtime_ns": mtime_ns,
            "sha256": full_sha,
        }
        if size > LARGE_FILE_THRESHOLD_BYTES:
            large_count += 1
            entry["partial_sha256"] = compute_partial_sha256(fpath, size)
        entries[rel_posix] = entry

    return {
        "schema_version": "1.0",
        "project_root": str(PROJECT_ROOT),
        "excluded_prefix": "production/v13/",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "large_file_threshold_bytes": LARGE_FILE_THRESHOLD_BYTES,
        "partial_chunk_bytes": PARTIAL_CHUNK_BYTES,
        "file_count": len(entries),
        "large_file_count": large_count,
        "total_bytes": total_bytes,
        "generation_elapsed_s": round(time.time() - t0, 2),
        "files": entries,
    }


def write_json_atomic(path: Path, data: dict) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


def verify_manifest(mode: str) -> dict:
    if not MANIFEST_PATH.exists():
        raise FileNotFoundError(f"Baseline manifest missing: {MANIFEST_PATH}. Run with --init first.")
    t0 = time.time()
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    expected: dict[str, dict] = manifest["files"]
    scanned = scan_project_files()
    actual_map = {rel: fpath for rel, fpath in scanned}

    added = sorted(set(actual_map.keys()) - set(expected.keys()))
    deleted = sorted(set(expected.keys()) - set(actual_map.keys()))
    modified: list[dict] = []
    fast_checked_large = 0
    full_checked = 0

    for rel in sorted(set(actual_map.keys()) & set(expected.keys())):
        fpath = actual_map[rel]
        exp = expected[rel]
        st = fpath.stat()
        size = st.st_size
        mtime_ns = st.st_mtime_ns

        if size != exp["size"]:
            modified.append({"path": rel, "reason": "size_mismatch", "expected": exp["size"], "actual": size})
            continue

        is_large = size > LARGE_FILE_THRESHOLD_BYTES
        if mode == "fast" and is_large:
            fast_checked_large += 1
            if mtime_ns != exp["mtime_ns"]:
                modified.append({"path": rel, "reason": "mtime_mismatch_large", "expected": exp["mtime_ns"], "actual": mtime_ns})
                continue
            actual_partial = compute_partial_sha256(fpath, size)
            if actual_partial != exp.get("partial_sha256"):
                modified.append({"path": rel, "reason": "partial_sha256_mismatch"})
                continue
        else:
            full_checked += 1
            actual_sha = compute_full_sha256(fpath)
            if actual_sha != exp["sha256"]:
                modified.append({"path": rel, "reason": "sha256_mismatch", "expected": exp["sha256"], "actual": actual_sha})
                continue

    passed = (len(added) == 0) and (len(deleted) == 0) and (len(modified) == 0)
    return {
        "status": "PASS" if passed else "FAIL",
        "mode": mode,
        "manifest_path": str(MANIFEST_PATH),
        "expected_file_count": len(expected),
        "actual_file_count": len(actual_map),
        "full_sha256_checked": full_checked,
        "fast_large_checked": fast_checked_large,
        "added_count": len(added),
        "deleted_count": len(deleted),
        "modified_count": len(modified),
        "added": added[:50],
        "deleted": deleted[:50],
        "modified": modified[:50],
        "elapsed_s": round(time.time() - t0, 2),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify read-only preservation outside production/v13/.")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--init", action="store_true", help="Create/overwrite MANIFEST_BASELINE_SHA256.json")
    group.add_argument("--fast", action="store_true", help="Full SHA-256 for small files; size+mtime+partial SHA-256 for >50MB files")
    group.add_argument("--full", action="store_true", help="Full SHA-256 for all files (default)")
    parser.add_argument("--json", action="store_true", help="Print JSON output only")
    args = parser.parse_args()

    if args.init:
        manifest = build_manifest()
        write_json_atomic(MANIFEST_PATH, manifest)
        summary = {
            "status": "INITIALIZED",
            "manifest_path": str(MANIFEST_PATH),
            "file_count": manifest["file_count"],
            "large_file_count": manifest["large_file_count"],
            "total_bytes": manifest["total_bytes"],
            "generation_elapsed_s": manifest["generation_elapsed_s"],
        }
        print(json.dumps(summary, indent=2, ensure_ascii=False))
        return 0

    mode = "fast" if args.fast else "full"
    report = verify_manifest(mode)
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print(
            f"[PRESERVATION {report['status']}] mode={report['mode']} "
            f"files={report['actual_file_count']}/{report['expected_file_count']} "
            f"full_sha256={report['full_sha256_checked']} fast_large={report['fast_large_checked']} "
            f"added={report['added_count']} deleted={report['deleted_count']} modified={report['modified_count']} "
            f"({report['elapsed_s']}s)"
        )
        if report["status"] != "PASS":
            print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
