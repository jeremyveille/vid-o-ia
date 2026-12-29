"""
test_challenger_regressions_v8.py — Independent Gate 2 Challenger Regression Tests for V8.

Covers:
  1. LiliCinemaRigV8 boundary & invariant probes (extreme angles, squash_y extremes,
     soft_mesh_cage_warp boundaries, winter_bonnet toggle & SC19 gating,
     gaze_xy=(+/-1.0, +/-1.0) & (+/-2.5, +/-2.5) iris clamping + outer_eye_rim_diff==0.0
     across all 7 eyes_visible=True orientations).
  2. Motion clip boundary & basket continuity probes (run, stumble_recover, forage,
     handle_lantern) + forage_reach basket_alpha_area > 0 across 100% of frames.
  3. micro_blink & MotionSchedulerV8 multi-seed non-uniformity (blink_interval_std_s >= 0.35)
     and staggered channel onset invariants.
  4. Media & stream differential probes across Pilot Audio/Silent and V8 Master/Partage
     (CFR 30/1, yuv420p, bt709, +faststart, 21 chapters, 0 subtitles, EBU R128 loudness,
      Audio/Silent frame equality, sc_05 vs sc_06 non-duplication < 0.98, V6/V7 zero mutations).
  5. Interactive Playwright Chromium verification of lab/lab_inspector.html.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import struct
import subprocess
import sys
import unittest
from pathlib import Path

import cv2
import numpy as np

sys.dont_write_bytecode = True

HERE = Path(__file__).resolve().parent
V8_DIR = HERE.parent
PROD_DIR = V8_DIR.parent
AB_DIR = PROD_DIR.parent
WORKSPACE_ROOT = AB_DIR.parent

for _p in (V8_DIR / "rig", V8_DIR / "motion"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from lili_rig_v8 import (  # noqa: E402
    LIGHT_NIGHT_LANTERN,
    LIGHT_WINTER,
    LiliCinemaRigV8,
    LiliPoseV8,
    compute_ssim_rgb,
    soft_mesh_cage_warp,
)
from locomotion_v8 import generate_locomotion  # noqa: E402
from actions_v8 import generate_action  # noqa: E402
from micro_v8 import micro_blink  # noqa: E402
from scheduler_v8 import MotionSchedulerV8  # noqa: E402


def _check_faststart(path: Path) -> bool:
    moov_pos = None
    mdat_pos = None
    with path.open("rb") as f:
        pos = 0
        sz_file = path.stat().st_size
        while pos + 8 <= sz_file:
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


class TestRigAndMotionRegressionsV8(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.rig = LiliCinemaRigV8()

    def test_rig_extreme_angles_and_squash_y(self) -> None:
        for ang in (-180.0, -90.0, -45.0, 45.0, 90.0, 180.0, 360.0):
            pose = LiliPoseV8(
                pose_key="three_quarter_r",
                body_tilt_deg=ang,
                torso_lean_deg=-ang * 0.5,
                head_tilt_deg=ang,
                head_nod_deg=ang * 0.5,
                ant_l_deg=ang,
                ant_r_deg=-ang,
                wing_up_deg=ang,
                wing_lo_deg=-ang,
                leg_l_deg=ang,
                leg_r_deg=-ang,
                arm_l_deg=ang,
                arm_r_deg=-ang,
                hat_tilt_deg=ang,
                hat_flower_sway_deg=-ang,
                backpack_tilt_deg=ang,
                basket_tilt_deg=-ang,
                lantern_swing_deg=ang,
                lantern_attached=True,
                basket_attached=True,
            )
            rgba, _ = self.rig.render_rgba_with_telemetry(pose, env_light=LIGHT_NIGHT_LANTERN)
            self.assertTrue(np.all(np.isfinite(rgba)), f"Non-finite pixel at angle={ang}")
            self.assertGreaterEqual(float(rgba.min()), -1e-5)
            self.assertLessEqual(float(rgba.max()), 1.0 + 1e-5)

        for sq in (-2.0, 0.0, 0.2, 0.84, 1.0, 1.18, 2.5, 10.0):
            pose = LiliPoseV8(pose_key="three_quarter_r", squash_y=sq, breath=2.0)
            rgba, _ = self.rig.render_rgba_with_telemetry(pose)
            self.assertTrue(np.all(np.isfinite(rgba)), f"Non-finite pixel at squash_y={sq}")
            self.assertGreater(float(rgba[:, :, 3].max()), 0.5)

    def test_soft_mesh_cage_warp_boundaries(self) -> None:
        pack = self.rig.packs["three_quarter_r"]
        head = pack.parts["head"]
        bbox = pack.part_bboxes["head"]
        for bx, cy, rad in ((200.0, -200.0, 200.0), (-200.0, 200.0, 0.0), (50.0, 50.0, 1e-6)):
            warped = soft_mesh_cage_warp(head, bend_x_px=bx, camber_y_px=cy, roi_radius_px=rad, bbox_hint=bbox)
            self.assertEqual(warped.shape, head.shape)
            self.assertTrue(np.all(np.isfinite(warped)))

    def test_winter_bonnet_toggle_and_sc19_gating(self) -> None:
        rgba_straw, tel_straw = self.rig.render_rgba_with_telemetry(
            LiliPoseV8(pose_key="three_quarter_r", use_winter_bonnet=False)
        )
        rgba_bonnet, tel_bonnet = self.rig.render_rgba_with_telemetry(
            LiliPoseV8(pose_key="three_quarter_r", use_winter_bonnet=True),
            env_light=LIGHT_WINTER,
        )
        self.assertEqual(tel_straw["pose_key"], "three_quarter_r")
        self.assertEqual(tel_bonnet["pose_key"], "winter_bonnet")
        hat_diff = float(np.abs(rgba_straw[:450, :, :3] - rgba_bonnet[:450, :, :3]).max())
        self.assertGreater(hat_diff, 0.15)

        render_src = (V8_DIR / "render_film_v8.py").read_text(encoding="utf-8")
        # Every true winter_bonnet call must stay confined to SC19 snow block
        lines = render_src.splitlines()
        true_lines = [i + 1 for i, ln in enumerate(lines) if "use_winter_bonnet=True" in ln]
        self.assertEqual(len(true_lines), 1, f"Unexpected winter_bonnet=True occurrences: {true_lines}")

    def test_gaze_extremes_clamping_and_rim_lock_all_orientations(self) -> None:
        orientations = ("three_quarter_r", "front", "three_quarter_l", "profile_r", "profile_l", "high_angle", "low_angle")
        gaze_coords = ((1.0, 1.0), (1.0, -1.0), (-1.0, 1.0), (-1.0, -1.0), (2.5, -2.5), (-2.5, 2.5))
        for ori in orientations:
            pack = self.rig.packs[ori]
            h, w = pack.ref_size[1], pack.ref_size[0]
            ex0, ey0, ex1, ey1 = [int(round(v * d)) for v, d in zip(pack.eye_roi_norm, (w, h, w, h))]
            head_src = pack.parts["head"]
            base_h, _ = self.rig._apply_head_expressions(head_src, pack, "closed", 0.0, "closed_happy", 0.0, 0.0)
            outside_sock = ~(pack.eye_socket_mask[:, :, 3] > 0.51)

            for gx, gy in gaze_coords:
                cand_h, gsh = self.rig._apply_head_expressions(head_src, pack, "closed", 0.0, "closed_happy", gx, gy)
                self.assertLessEqual(math.hypot(gsh[0], gsh[1]), 3.51, f"{ori} gaze=({gx},{gy}) shift={gsh}")
                diff_g = np.abs(base_h[:, :, :3] - cand_h[:, :, :3]).max(axis=2)
                rim_diff = float(diff_g[outside_sock].max())
                self.assertLess(rim_diff, 1e-4, f"{ori} gaze=({gx},{gy}) rim_diff={rim_diff}")
                ssim_v = compute_ssim_rgb(base_h[ey0:ey1, ex0:ex1], cand_h[ey0:ey1, ex0:ex1])
                self.assertGreaterEqual(ssim_v, 0.92, f"{ori} gaze=({gx},{gy}) ssim={ssim_v}")

    def test_forage_reach_basket_continuity_and_extreme_clips(self) -> None:
        for kind, name in (("loco", "run"), ("loco", "stumble_recover"), ("act", "forage"), ("act", "handle_lantern")):
            clip = generate_locomotion(name) if kind == "loco" else generate_action(name)
            self.assertLessEqual(clip.max_jerk_px_f3, 2.5, f"{name} jerk exceeded 2.5")
            step = 1 if name == "forage" else 6
            for idx in range(0, len(clip), step):
                rgba, telem = self.rig.render_rgba_with_telemetry(clip[idx])
                self.assertTrue(np.all(np.isfinite(rgba)), f"{name} frame {idx} non-finite")
                if name == "forage" or telem["pose_key"] == "forage_reach":
                    self.assertGreater(telem["basket_alpha_area"], 0, f"{name} frame {idx} lost basket")

    def test_micro_blink_and_scheduler_seed_non_uniformity(self) -> None:
        # Probe diverse seeds across short-to-long durations (105..870 frames)
        bad_blinks = []
        for seed in range(100, 145):
            for n_frames in (105, 120, 150, 180, 300, 870):
                mb = micro_blink(n_frames, fps=30.0, mean_interval_s=2.35, seed=seed)
                if mb["blink_interval_std_s"] < 0.35:
                    bad_blinks.append((seed, n_frames, mb["blink_interval_std_s"], mb["intervals_s"]))
        self.assertEqual(
            bad_blinks,
            [],
            f"micro_blink produced near-uniform blink intervals (std < 0.35s): {bad_blinks[:5]}",
        )

        # Scheduler beat staggering and multi-seed composition
        for seed in (1, 7, 10, 42, 101, 555, 808):
            for lead in (2, 3, 4):
                sched = MotionSchedulerV8(fps=30.0, head_lead_frames=lead)
                ev = sched.schedule_beat(f"beat_{seed}_{lead}", start_frame=10)
                vals = list(ev.channel_onsets.values())
                self.assertEqual(len(set(vals)), len(vals), f"Simultaneous channel onset: {ev.channel_onsets}")
                self.assertEqual(ev.channel_onsets["body"] - ev.channel_onsets["head"], lead)
                comp = sched.compose(180, base_locomotion=generate_locomotion("hover_natural", n_frames=180), seed=seed)
                self.assertGreaterEqual(
                    comp["blink_stats"]["blink_interval_std_s"],
                    0.35,
                    f"Scheduler compose seed={seed} lead={lead} blink std < 0.35: {comp['blink_stats']}",
                )

    def test_zero_interior_alpha_holes_extreme_combined_rotations(self) -> None:
        for ori in ("three_quarter_r", "front", "three_quarter_l"):
            pose = LiliPoseV8(
                pose_key=ori,
                hat_tilt_deg=-18.0,
                hat_flower_sway_deg=-26.0,
                body_tilt_deg=14.0,
            )
            rgba, _ = self.rig.render_rgba_with_telemetry(pose)
            self.assertTrue(np.all(np.isfinite(rgba)))
            fg = (rgba[:, :, 3] > 0.25).astype(np.uint8)
            n_cc, labels, stats, _ = cv2.connectedComponentsWithStats(1 - fg)
            ext_lbl = int(labels[0, 0])
            large_core_holes = []
            for cid in range(1, n_cc):
                if cid == ext_lbl:
                    continue
                x, y, w, h, area = [
                    int(stats[cid, k])
                    for k in (
                        cv2.CC_STAT_LEFT,
                        cv2.CC_STAT_TOP,
                        cv2.CC_STAT_WIDTH,
                        cv2.CC_STAT_HEIGHT,
                        cv2.CC_STAT_AREA,
                    )
                ]
                if 360 <= x <= 640 and 240 <= y <= 680 and area >= 25:
                    large_core_holes.append((area, x, y, w, h))
            self.assertEqual(
                large_core_holes,
                [],
                f"{ori} had interior alpha holes under extreme combined rotation: {large_core_holes}",
            )

    def test_active_blink_closure_for_open_and_wide_eyelids(self) -> None:
        for ori in ("three_quarter_r", "front", "three_quarter_l", "profile_r", "profile_l", "high_angle", "low_angle"):
            pack = self.rig.packs[ori]
            head = pack.parts["head"]
            h, w = pack.ref_size[1], pack.ref_size[0]
            ex0, ey0, ex1, ey1 = [int(round(v * d)) for v, d in zip(pack.eye_roi_norm, (w, h, w, h))]

            base_open, _ = self.rig._apply_head_expressions(head, pack, "closed", 0.0, "open", 0.0, 0.0)
            closed_ref, _ = self.rig._apply_head_expressions(head, pack, "closed", 1.0, "closed_happy", 0.0, 0.0)
            for state in ("open", "wide"):
                blink_closed, _ = self.rig._apply_head_expressions(head, pack, "closed", 1.0, state, 0.0, 0.0)
                eye_change = float(np.abs(blink_closed[ey0:ey1, ex0:ex1, :3] - base_open[ey0:ey1, ex0:ex1, :3]).max())
                self.assertGreater(
                    eye_change,
                    0.25,
                    f"{ori} eyelid_state='{state}' failed to close eyes when blink_amt=1.0 (delta={eye_change})",
                )
                ref_diff = float(np.abs(blink_closed[ey0:ey1, ex0:ex1, :3] - closed_ref[ey0:ey1, ex0:ex1, :3]).max())
                self.assertLess(
                    ref_diff,
                    1e-4,
                    f"{ori} eyelid_state='{state}' at blink_amt=1.0 differed from closed_happy reference ({ref_diff})",
                )


class TestMediaAndInspectorRegressionsV8(unittest.TestCase):
    def test_media_masters_and_chapter_differential(self) -> None:
        masters = PROD_DIR / "masters"
        pilot_a = masters / "Pilote_Coquelicots_V8_Audio_1080p30.mp4"
        pilot_s = masters / "Pilote_Coquelicots_V8_Silent_1080p30.mp4"
        film_m = masters / "L_Abeille_Voyageuse_Film_Animation_2D_Cinema_V8_1080p30.mp4"
        film_p = masters / "L_Abeille_Voyageuse_Film_Animation_2D_Cinema_V8_1080p30_Partage.mp4"

        probes = {}
        for mp in (pilot_a, pilot_s, film_m, film_p):
            self.assertTrue(mp.exists(), f"Missing master: {mp}")
            self.assertTrue(_check_faststart(mp), f"Missing +faststart on {mp.name}")
            raw = subprocess.check_output(
                ["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", "-show_chapters", str(mp)],
                text=True,
                encoding="utf-8",
            )
            data = json.loads(raw)
            vs = [s for s in data["streams"] if s["codec_type"] == "video"][0]
            aus = [s for s in data["streams"] if s["codec_type"] == "audio"]
            subs = [s for s in data["streams"] if s["codec_type"] == "subtitle"]
            self.assertEqual(len(subs), 0, f"{mp.name} has subtitle streams")
            self.assertEqual((int(vs["width"]), int(vs["height"])), (1920, 1080))
            self.assertEqual(vs["r_frame_rate"], "30/1")
            self.assertEqual(vs["avg_frame_rate"], "30/1")
            self.assertEqual(vs["pix_fmt"], "yuv420p")
            self.assertEqual(vs["color_space"], "bt709")
            dec = subprocess.run(["ffmpeg", "-v", "error", "-i", str(mp), "-f", "null", "-"], capture_output=True, text=True)
            self.assertEqual(dec.returncode, 0, f"{mp.name} decode failed: {dec.stderr}")
            self.assertEqual(dec.stderr.strip(), "", f"{mp.name} decode stderr non-empty: {dec.stderr}")
            if aus:
                v_dur = float(vs.get("duration", 0.0) or 0.0)
                a_dur = float(aus[0].get("duration", 0.0) or 0.0)
                self.assertLessEqual(abs(v_dur - a_dur), 0.033, f"{mp.name} av_diff={abs(v_dur - a_dur)}")
                eb = subprocess.run(
                    ["ffmpeg", "-i", str(mp), "-af", "ebur128=peak=true", "-f", "null", "-"],
                    capture_output=True,
                    text=True,
                )
                mi = re.findall(r"I:\s*(-?[\d.]+)\s*LUFS", eb.stderr)
                mtp = re.findall(r"Peak:\s*(-?[\d.]+)\s*dBFS", eb.stderr)
                self.assertTrue(mi and mtp, f"{mp.name} missing ebur128 stats")
                lufs, tp = float(mi[-1]), float(mtp[-1])
                self.assertGreaterEqual(lufs, -16.5, f"{mp.name} LUFS={lufs}")
                self.assertLessEqual(lufs, -15.5, f"{mp.name} LUFS={lufs}")
                self.assertLessEqual(tp, -1.0, f"{mp.name} TP={tp}")
            probes[mp.name] = (data, vs, aus)

        # Pilot Audio vs Silent differential
        _, va, aua = probes[pilot_a.name]
        _, vs_p, aus_p = probes[pilot_s.name]
        self.assertEqual(len(aua), 1)
        self.assertEqual(aua[0]["sample_rate"], "48000")
        self.assertEqual(len(aus_p), 0)
        self.assertEqual(int(va["nb_frames"]), 870)
        self.assertEqual(int(vs_p["nb_frames"]), 870)

        # Film Master & Partage 21 continuous chapters & 0 subtitles
        for fn in (film_m.name, film_p.name):
            data, vf, auf = probes[fn]
            self.assertEqual(len(auf), 1)
            self.assertEqual(auf[0]["sample_rate"], "48000")
            self.assertEqual(len(data["chapters"]), 21)
            self.assertEqual(int(vf["nb_frames"]), 17026)

    def test_sc05_sc06_non_duplication_differential(self) -> None:
        def sample(p: Path):
            cap = cv2.VideoCapture(str(p))
            n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
            out = []
            for fi in range(15, n, 30):
                cap.set(cv2.CAP_PROP_POS_FRAMES, fi)
                ok, bgr = cap.read()
                if ok:
                    out.append(cv2.resize(bgr, (320, 180), interpolation=cv2.INTER_AREA))
            cap.release()
            return out

        f5 = sample(V8_DIR / "scenes" / "sc_05.mp4")
        f6 = sample(V8_DIR / "scenes" / "sc_06.mp4")
        max_corr = -1.0
        for a in f5:
            ha = cv2.calcHist([a], [0, 1, 2], None, [8, 8, 8], [0, 256, 0, 256, 0, 256]).flatten()
            cv2.normalize(ha, ha)
            for b in f6:
                hb = cv2.calcHist([b], [0, 1, 2], None, [8, 8, 8], [0, 256, 0, 256, 0, 256]).flatten()
                cv2.normalize(hb, hb)
                max_corr = max(max_corr, float(cv2.compareHist(ha, hb, cv2.HISTCMP_CORREL)))
        self.assertLess(max_corr, 0.98)

    def test_v6_v7_preservation_zero_mutations(self) -> None:
        base_json = PROD_DIR / "v6" / "validation_reports" / "baseline_preservation.json"
        data = json.loads(base_json.read_text(encoding="utf-8"))
        chunk_sz = 4 * 1024 * 1024
        for entry in data["files"]:
            p = WORKSPACE_ROOT / entry["relpath"]
            self.assertTrue(p.exists(), f"Missing preserved file: {entry['relpath']}")
            sz = p.stat().st_size
            self.assertEqual(sz, entry["size"], f"Size changed: {entry['relpath']}")
            h = hashlib.sha256()
            if entry["hash_mode"] == "full_sha256":
                with p.open("rb") as f:
                    while buf := f.read(1024 * 1024):
                        h.update(buf)
            else:
                h.update(str(sz).encode("ascii"))
                with p.open("rb") as f:
                    h.update(f.read(chunk_sz))
                    f.seek(max(0, (sz // 2) - (chunk_sz // 2)))
                    h.update(f.read(chunk_sz))
                    f.seek(max(0, sz - chunk_sz))
                    h.update(f.read(chunk_sz))
            self.assertEqual(h.hexdigest(), entry["sha256"], f"Hash changed: {entry['relpath']}")

        v6_latest = max(p.stat().st_mtime for p in (PROD_DIR / "v6").rglob("*") if p.is_file())
        v7_latest = max(p.stat().st_mtime for p in (PROD_DIR / "v7").rglob("*") if p.is_file())
        v8_earliest = min(p.stat().st_mtime for p in V8_DIR.rglob("*") if p.is_file())
        self.assertLess(v6_latest, v8_earliest)
        self.assertLess(v7_latest, v8_earliest)

    def test_lab_inspector_playwright_interactive(self) -> None:
        from playwright.sync_api import sync_playwright

        url = (V8_DIR / "lab" / "lab_inspector.html").resolve().as_uri()
        js_errors: list[str] = []
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            page = browser.new_page(viewport={"width": 1440, "height": 900})
            page.on("pageerror", lambda exc: js_errors.append(str(exc)))
            page.goto(url, wait_until="load")
            page.wait_for_timeout(300)

            btns = page.locator("#testList .test-btn")
            self.assertEqual(btns.count(), 8)
            titles = set()
            for i in range(8):
                btns.nth(i).click()
                page.wait_for_timeout(80)
                titles.add(page.locator("#activeTitle").inner_text())
            self.assertEqual(len(titles), 8)

            btns.nth(0).click()
            for mid, suf in (
                ("#modeSlowmo", "slowmo_025x.mp4"),
                ("#modeLoop", "loop.mp4"),
                ("#modeFrame", "normal.mp4"),
                ("#modeNormal", "normal.mp4"),
            ):
                page.locator(mid).click()
                page.wait_for_timeout(80)
                self.assertTrue((page.locator("#labVideo").get_attribute("src") or "").endswith(suf))

            r0 = page.locator("#frameReadout").inner_text()
            page.locator("#btnNextFrame").click()
            page.wait_for_timeout(100)
            r1 = page.locator("#frameReadout").inner_text()
            page.locator("#btnPrevFrame").click()
            page.wait_for_timeout(100)
            r_back = page.locator("#frameReadout").inner_text()
            self.assertNotEqual(r0, r1)
            self.assertEqual(r0, r_back)
            browser.close()
        self.assertEqual(js_errors, [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
