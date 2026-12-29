"""
qa_v8_suite.py — Unified Black-Box QA Suite Aggregator for L'Abeille Voyageuse V8.

Modes:
  --mode preservation : Runs read-only baseline & legacy QA verification (verify_baselines_readonly_v8.py).
  --mode alpha_rig    : Runs M1 Alpha, Rig V8, Benchmark & Reference Sheet gate (qa_alpha_rig_v8.py).
  --mode lab          : Runs M3 8-Test Animation Lab & Inspector gate (qa_lab_v8.py).
  --mode pilot        : Runs M4 10-Beat Poppy Pilot Audio + Silent gate (qa_pilot_v8.py).
  --mode full_film    : Runs M5 21-Scene Rollout, Master & Preservation gate (qa_full_film_v8.py + preservation).
  --mode challenger   : Runs Gate 2 Challenger Regression Tests (test_challenger_regressions_v8.py).
  --mode all          : Runs preservation, alpha_rig, lab, pilot, full_film, and challenger.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import sys
import time
import unittest
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
QA_DIR = HERE / "qa"


def _run_module(module_name: str, script_path: Path) -> dict[str, Any]:
    if not script_path.exists():
        return {
            "module": module_name,
            "status": "PENDING_NOT_IMPLEMENTED",
            "pass": False,
            "path": str(script_path),
        }
    spec = importlib.util.spec_from_file_location(module_name, str(script_path))
    if spec is None or spec.loader is None:
        return {"module": module_name, "status": "LOAD_ERROR", "pass": False}
    mod = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = mod
    spec.loader.exec_module(mod)
    rc = int(mod.main())
    return {
        "module": module_name,
        "status": "PASS" if rc == 0 else "FAIL",
        "pass": rc == 0,
        "returncode": rc,
    }


def _run_unittest_module(module_name: str, script_path: Path) -> dict[str, Any]:
    if not script_path.exists():
        return {
            "module": module_name,
            "status": "PENDING_NOT_IMPLEMENTED",
            "pass": False,
            "path": str(script_path),
        }
    spec = importlib.util.spec_from_file_location(module_name, str(script_path))
    if spec is None or spec.loader is None:
        return {"module": module_name, "status": "LOAD_ERROR", "pass": False}
    mod = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = mod
    spec.loader.exec_module(mod)
    suite = unittest.defaultTestLoader.loadTestsFromModule(mod)
    res = unittest.TextTestRunner(verbosity=2).run(suite)
    ok = res.wasSuccessful()
    return {
        "module": module_name,
        "status": "PASS" if ok else "FAIL",
        "pass": ok,
        "tests_run": res.testsRun,
        "failures": len(res.failures),
        "errors": len(res.errors),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="L'Abeille Voyageuse V8 Unified QA Suite")
    ap.add_argument(
        "--mode",
        required=True,
        choices=["alpha_rig", "lab", "pilot", "full_film", "preservation", "challenger", "all"],
        help="QA gate mode to execute.",
    )
    args = ap.parse_args()

    dispatch: dict[str, list[tuple[str, Path, str]]] = {
        "preservation": [("verify_baselines_readonly_v8", QA_DIR / "verify_baselines_readonly_v8.py", "main")],
        "alpha_rig": [("qa_alpha_rig_v8", QA_DIR / "qa_alpha_rig_v8.py", "main")],
        "lab": [("qa_lab_v8", QA_DIR / "qa_lab_v8.py", "main")],
        "pilot": [("qa_pilot_v8", QA_DIR / "qa_pilot_v8.py", "main")],
        "full_film": [
            ("verify_baselines_readonly_v8", QA_DIR / "verify_baselines_readonly_v8.py", "main"),
            ("qa_full_film_v8", QA_DIR / "qa_full_film_v8.py", "main"),
        ],
        "challenger": [("test_challenger_regressions_v8", QA_DIR / "test_challenger_regressions_v8.py", "unittest")],
        "all": [
            ("verify_baselines_readonly_v8", QA_DIR / "verify_baselines_readonly_v8.py", "main"),
            ("qa_alpha_rig_v8", QA_DIR / "qa_alpha_rig_v8.py", "main"),
            ("qa_lab_v8", QA_DIR / "qa_lab_v8.py", "main"),
            ("qa_pilot_v8", QA_DIR / "qa_pilot_v8.py", "main"),
            ("qa_full_film_v8", QA_DIR / "qa_full_film_v8.py", "main"),
            ("test_challenger_regressions_v8", QA_DIR / "test_challenger_regressions_v8.py", "unittest"),
        ],
    }

    results = [
        _run_unittest_module(name, path) if kind == "unittest" else _run_module(name, path)
        for name, path, kind in dispatch[args.mode]
    ]
    overall_pass = all(r["pass"] for r in results)
    summary = {
        "timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "mode": args.mode,
        "overall_pass": overall_pass,
        "results": results,
    }
    out_path = QA_DIR / f"qa_suite_{args.mode}_summary.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0 if overall_pass else 1


if __name__ == "__main__":
    raise SystemExit(main())
