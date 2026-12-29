# Milestone M5 State Summary — L'Abeille Voyageuse V8 (21-Scene Rollout & Final Master)

- **Status:** `PASSED` (`qa_v8_suite.py --mode full_film`: `overall_pass = True`; `verify_baselines_readonly_v8.py`: `overall_pass = True`, `zero_mutations = True`)
- **Date:** `2026-12-28`

## Verified Deliverables

1. **Full 21-Scene Renderer & Atomic Checkpoint (`abeille-voyageuse/production/v8/render_film_v8.py`, `checkpoints/v8_film.json`)**
   - Bounded `ProcessPoolExecutor` (`<= 5` CPU workers per `rig/hw_profile_v8.json`, `gc.collect()` between scenes, atomic temp-file + `os.replace()` checkpointing at `checkpoints/v8_film.json`).
   - All `21/21` scenes (`sc_01`..`sc_20` + `credits_final`) validated in `scenes/{sid}.mp4` + `scenes/{sid}_telemetry.json`: `1920×1080`, `30/1 FPS` CFR, `h264 High L4.1 yuv420p bt709 +faststart`, `aac 48000 Hz stereo lang=fra`, `av_duration_diff_s = 0.0 s`, `decode_ok = True`, `mid_black_frames = 0`, `unexpected_flashes = 0`, `max_consec_freeze_frames = 1`, `lip_sync_lag_frames <= 1`, `viseme_active_coverage >= 0.901`, `silent_mouth_closed_ratio = 1.0`.
   - Upgraded across all scenes with `LiliCinemaRigV8` (`13+` independent articulated parts, `soft_mesh_cage_warp`, orientation & variant pose switching, bounded iris gaze `<= 3.5 px`, 2f/2f/3f Poisson cel blinks, 9 French FFT spectral visemes), `motion/` (`HermiteArc`, `velocity_squash_stretch`, `micro_*`, `LanternLightField` flickering 2D point light in `sc_18`, `LIGHT_GOLDEN_HOUR` in `sc_16`, rainbow dusk in `sc_17`/`sc_19`), and secondary cast V8 upgrades (`sway_flower_blooms_v8` per-bloom sway in `sc_07`/`sc_08`/`sc_09`, `apply_secondary_mouth_blink_roi` with `top_roi_diff == 0.0`, `compute_eyeline_gaze_toward_lili` across reverse-shots).
   - **Strict Continuity & Non-Duplication (`SPEC §7.1`):**
     - `sc_05` (`13.50 s`, `405` f): integrated from `pilot_poppy/sc_05_handoff_v8.mp4` + `sc_05_audio_48k.wav` (Beats 1–5).
     - `sc_06` (`21.00 s`, `630` f): integrated from `pilot_poppy/sc_06_handoff_v8.mp4` + `sc_06_audio_48k.wav` (Beats 6–10) with `5.50 s` shot/reverse-shot dialogue extension (`ghibli_bg_03.png` / `bg_03_poppies_talk.png`, pixel-locked mouth ROI + Lili listening reaction) carrying `fleurs_bienvenue_48k.wav` (`4.152 s`) inserted right after Beat 9 before Beat 10 takeoff (`max_cross_scene_hist_ssim(sc_05, sc_06) = 0.4897 < 0.98`).
     - `sc_13`: clean localized petal revival + golden pollen sprinkle stream without ghost double-exposure.
     - `sc_14`: `shot4_bg_clean.png` (zero human `"honeybee girl"` artwork).
     - `sc_19`: `winter_bonnet` strictly gated ONLY to snow vignette; straw hat + pink flower restored for dusk poppy `"Bzzz..."`.
     - `credits_final`: verbatim p.15 BD credits cleanly masked on night sky with moonlit BD p.15 Lili harmonized.

2. **Final Masters (`abeille-voyageuse/production/masters/`)**
   - `L_Abeille_Voyageuse_Film_Animation_2D_Cinema_V8_1080p30.mp4` (`CRF 16`, `665.5 MB`): `17,026` frames (`567.5333 s`), `1920×1080`, `30/1 FPS` CFR, `h264 High L4.1 yuv420p bt709 +faststart`, `aac 48000 Hz stereo lang=fra`, **`-16.0 LUFS`**, **`TP = -1.4 dBTP`**, `LRA = 7.7 LU`, `av_duration_diff_s = 0.0`, **`21` MP4 chapters**, `decode_ok = True`, `mid_black_frames = 0`, `unexpected_flashes = 0`.
   - `L_Abeille_Voyageuse_Film_Animation_2D_Cinema_V8_1080p30_Partage.mp4` (`CRF 21`, `315.7 MB`): identical `17,026` frames (`567.5333 s`), `av_duration_diff_s = 0.0`, `-16.0 LUFS`, `TP = -1.4 dBTP`, `21` chapters, `decode_ok = True`.

3. **V6 vs V8 Comparison & Final 10-Criteria QA Report**
   - `abeille-voyageuse/production/v8/Comparatif_Film_V6_vs_V8_1080p30.mp4` (`21.78 MB`, `40.0 s`, `1920×1080`, `30/1 FPS` CFR) + `comparatif_v6_v8_strip.jpg` (`1,567.0 KB`).
   - `abeille-voyageuse/production/v8/RAPPORT_QA_FINAL_V8.md`: complete 10-criteria qualitative/quantitative evaluation + V6 vs V7 vs V8 delta + 21-scene verified telemetry table.
   - `qa/full_film_v8_part1.jpg` & `qa/full_film_v8_part2.jpg` + `comparatif_v6_v8_strip.jpg` visually inspected via `read_file`.

4. **Preservation & Black-Box Verification**
   - `qa_v8_suite.py --mode full_film`: `overall_pass = True` (`verify_baselines_readonly_v8 = PASS`, `qa_full_film_v8 = PASS`).
   - `205/205` baseline hashes intact, V6/V7 masters & `50+5` voice WAVs untouched, `zero_mutations = True`.
