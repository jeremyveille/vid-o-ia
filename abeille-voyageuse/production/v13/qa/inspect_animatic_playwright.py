#!/usr/bin/env python3
"""
inspect_animatic_playwright.py — Offline Playwright Chromium verification for
L'Abeille Voyageuse V13 animatic inspector (`animatic/animatic_inspector.html`).
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

QA_DIR = Path(__file__).resolve().parent
V13_DIR = QA_DIR.parent
ANIMATIC_DIR = V13_DIR / "animatic"
INSPECTOR_HTML = ANIMATIC_DIR / "animatic_inspector.html"
SCREENSHOT_DIR = ANIMATIC_DIR / "_qa_screenshots"


def main() -> int:
    if not INSPECTOR_HTML.exists():
        print(f"[FAIL] Missing inspector HTML: {INSPECTOR_HTML}")
        return 1

    SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)
    os.chdir(ANIMATIC_DIR)
    console_errors: list[str] = []
    page_errors: list[str] = []

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(args=["--disable-logging", "--log-level=3"])
            page = browser.new_page(viewport={"width": 1600, "height": 960})
            page.on("console", lambda msg: console_errors.append(msg.text) if msg.type == "error" else None)
            page.on("pageerror", lambda err: page_errors.append(str(err)))

            page.goto(INSPECTOR_HTML.as_uri(), wait_until="load")
            page.wait_for_selector(".scene-item")

            scene_count = page.locator(".scene-item").count()
            if scene_count != 23:
                print(f"[FAIL] Expected 23 scenes in inspector sidebar, got {scene_count}")
                browser.close()
                return 1

            data_summary = page.evaluate(
                "() => ({ scenes: DATA.total_scenes, shots: DATA.total_shots, lines: DATA.total_dialogue_lines, dur: DATA.total_duration_s })"
            )
            if data_summary["scenes"] != 23 or data_summary["shots"] != 59:
                print(f"[FAIL] Unexpected embedded timings summary: {data_summary}")
                browser.close()
                return 1

            probe_scenes = [
                ("S01", "S01_P02", "inspector_s01.png"),
                ("S06", "S06_P01", None),
                ("S09", "S09_P02", None),
                ("S12", "S12_P02", None),
                ("S13", "S13_P03", "inspector_s13.png"),
                ("S19", "S19_P02", None),
                ("S20", "S20_P03", "inspector_s20.png"),
                ("S21", "S21_P02", None),
                ("S23", "S23_P01", None),
            ]

            checked_panels = 0
            for sid, shid, shot_png in probe_scenes:
                page.locator(f'.scene-item[data-scene-id="{sid}"]').click()
                page.locator(f'.shot-tab[data-shot-id="{shid}"]').click()
                page.wait_for_function(
                    "() => { const im = document.getElementById('panelImg'); return im && im.complete && im.naturalWidth === 1920 && im.naturalHeight === 1080; }"
                )
                checked_panels += 1

                beat_count = page.locator("#beatBtns button").count()
                if beat_count >= 2:
                    page.locator("#beatBtns button").nth(beat_count - 1).click()
                    page.wait_for_function(
                        "() => { const im = document.getElementById('panelImg'); return im && im.complete && im.naturalWidth === 1920 && im.naturalHeight === 1080; }"
                    )
                    checked_panels += 1

                if shot_png:
                    page.screenshot(path=str(SCREENSHOT_DIR / shot_png))

            page.locator("#fMa").click()
            ma_count = page.locator(".scene-item").count()
            page.locator("#fAdj").click()
            adj_count = page.locator(".scene-item").count()
            page.locator("#fAll").click()
            all_count = page.locator(".scene-item").count()

            browser.close()
    finally:
        dbg = ANIMATIC_DIR / "debug.log"
        if dbg.exists():
            dbg.unlink()

    if console_errors or page_errors:
        print(f"[FAIL] Browser errors detected: console={console_errors} page={page_errors}")
        return 1
    if ma_count < 5 or adj_count < 5 or all_count != 23:
        print(f"[FAIL] Filter check failed: ma={ma_count} adj={adj_count} all={all_count}")
        return 1

    print(
        json.dumps(
            {
                "status": "PASS",
                "scenes": data_summary["scenes"],
                "shots": data_summary["shots"],
                "dialogue_lines": data_summary["lines"],
                "duration_s": data_summary["dur"],
                "checked_panel_loads": checked_panels,
                "ma_filter_count": ma_count,
                "adj_filter_count": adj_count,
                "console_errors": 0,
                "page_errors": 0,
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
