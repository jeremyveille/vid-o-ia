# Milestone M3 State Summary — L'Abeille Voyageuse V8

- **Status:** `PASSED` (Re-rendered fresh after M1/M2 Gate 2 fixes; `qa_lab_v8.py` `overall_pass = True` including `verify_rendered_blink_transitions`, `verify_baselines_readonly_v8.py` `overall_pass = True`, `zero_mutations = True`)
- **Date:** `2026-12-28`

## Verified Deliverables (`abeille-voyageuse/production/v8/lab/`)

1. **Animation Lab Orchestrator (`lab/run_lab_v8.py` + `lab/v8_lab_checkpoint.json`)**
   - `get_bounded_workers` capped clean `<= 4`; full fresh re-render executed with `--workers 2 --force` (`694.22 s`) after deleting `lab/v8_lab_checkpoint.json`, keeping concurrent RAM usage within budget and using worker-local cached `LiliCinemaRigV8` initialization + atomic temp-file `os.replace()` checkpointing.
   - Picks up all M1/M2 Gate 2 fixes: expanded crown/hat underpaint (zero forehead/hat alpha holes), clean handle-only `prop_lantern.png` (zero severed forearm), decoupled `"open"`/`"wide"` cel eyelid closure (`lili_rig_v8.py`), and updated stochastic `micro_blink` (`micro_v8.py`).

2. **All 8 Versioned Animation Lab Tests (`lab/test_01..test_08`)**
   Each test produced `normal.mp4` (`1920×1080`, `30/1 FPS` CFR, `h264 yuv420p bt709`), `slowmo_025x.mp4` (`4.0×` time-expanded with zero interpolation blur and inspection HUD), `loop.mp4` (`3×` seamless inspection loop with `8f` wrap bridges and frame/timecode HUD), `frame_by_frame_strip.jpg` (labeled 4×3 contact sheet), and `telemetry.json`:
   - `test_01_vol_naturel` (`5.0 s`, `150 f`): Hover, cruise, wind gust compensation, and bank turn (`three_quarter_r -> fly -> front -> three_quarter_l`), `max_jerk_px_f3 = 0.1343`, `blink_interval_std_s = 0.5278`, rendered blink check `median_eye_max_diff = 210.67`, `median_eye_px_changed = 1634.5` (`PASS`).
   - `test_02_decollage_atterrissage` (`5.0 s`, `150 f`): Ground crouch anticipation (`squash_y = 0.87`) -> spring push-off -> cruise -> air-brake flare -> `landing_prep` leg extension -> touchdown compression & settle, `max_jerk_px_f3 = 0.1215`, `blink_interval_std_s = 0.6597`, rendered blink check `median_eye_max_diff = 171.67`, `median_eye_px_changed = 1182.0` (`PASS`).
   - `test_03_expressions_visage` (`5.6 s`, `168 f`): Silent-readable (`0 dB`) transitions across `curiosity -> wonder -> joy -> worry -> compassion -> relief -> tenderness`, `max_jerk_px_f3 = 0.0120`, `blink_interval_std_s = 0.4799`, rendered blink check `median_eye_max_diff = 174.33`, `median_eye_px_changed = 1688.0` (`PASS`).
   - `test_04_yeux_originaux` (`5.0 s`, `150 f`): Quantitative pixel-lock proof + `3.0×` macro zoom inset: `hat_max_diff = 0.0`, `eye_max_diff_on_visemes = 0.0`, `outer_eye_rim_diff = 0.0`, `eye_socket_ssim = 0.92815` (`three_quarter_r`), `0.94357` (`front`), `0.96620` (`three_quarter_l`), `iris_shift_max_px = 1.573 <= 3.5`, `max_jerk_px_f3 = 0.0003`, `blink_interval_std_s = 0.4748` (`PASS`).
   - `test_05_manipulation_panier` (`5.0 s`, `150 f`): Carry acceleration/braking pendulum swing (`[-26.0, +26.0] deg`), `forage_reach` pollen scoop (`pollen_fill` `0.18 -> 0.929`), and golden pollen pour, `basket_alpha_area_min = 20498 > 0`, `max_jerk_px_f3 = 0.0911`, `blink_interval_std_s = 0.8928`, rendered blink check `median_eye_max_diff = 175.83`, `median_eye_px_changed = 1273.5` (`PASS`).
   - `test_06_interaction_fleur` (`5.0 s`, `150 f`): Approach on `ghibli_bg_08.png` behind painted foreground poppy occlusion (`VegetationLayer`), happy closed-eye scent inhale, `landing_prep` -> touchdown with `PetalPhysicsSpring` peak deflection `dip_px = 17.273 >= 6.0`, grounded `contact_shadow_max = 1.0`, and continuous basket pollen pickup (`basket_alpha_area_min = 14642`), `max_jerk_px_f3 = 0.0549`, `blink_interval_std_s = 0.5480`, rendered blink check `median_eye_max_diff = 167.33`, `median_eye_px_changed = 1522.5` (`PASS`).
   - `test_07_dialogue_lipsync` (`4.5 s`, `135 f`): French FFT spectral viseme lip-sync (`A`, `E_I`, `M_B_P`, `O_U`, `closed`) synced to `02_lili_coquelicots_emerveillement_qwen3_vd.wav` (`48 kHz`), `lip_sync_lag_frames = 1 <= 2`, `lip_sync_corr = 0.9221`, `silent_mouth_closed_ratio = 1.0 >= 0.95`, `viseme_active_coverage = 0.7037 >= 0.65`, `max_jerk_px_f3 = 0.0022`, `blink_interval_std_s = 0.4273` (`PASS`).
   - `test_08_mouvements_secondaires` (`5.0 s`, `150 f`): Impulse stress-test showing staggered `Spring1D` follow-through (`spring_lags_frames`: `ant_l=1f`, `wings=1f`, `ant_r=2f`, `hat=2f`, `hat_flower=3f`, `backpack=3f`, `basket=4f`, `collar=7f`, `lantern=7f`), `max_jerk_px_f3 = 0.3035`, `blink_interval_std_s = 0.4451`, rendered blink check `median_eye_max_diff = 130.33`, `median_eye_px_changed = 3650.0` (`PASS`).

3. **Offline HTML5 Lab Inspector (`lab/lab_inspector.html` rebuilt via `lab/lab_inspector_builder.py`)**
   - Standalone offline HTML5/CSS/JS inspector embedding fresh telemetry JSON for all 8 tests (`0` `fetch()` CORS issues on `file://`).
   - Verified via headless Playwright Chromium in `qa_lab_v8.py`: `page_errors = []`, `console_errors = []`, `tests_referenced = 8`.

4. **Visual Inspection & Black-Box QA (`qa_lab_v8.py`)**
   - Visually inspected `test_08_mouvements_secondaires/frame_by_frame_strip.jpg`, `test_01_vol_naturel/frame_by_frame_strip.jpg`, and `test_03_expressions_visage/frame_by_frame_strip.jpg` via `read_file`: confirmed zero forehead/hat alpha holes, clean handle-only brass lantern with zero severed forearm, and genuine closed cel eyelids during blinks.
   - `qa_lab_v8.py`: `overall_pass = True`, `global_blink_interval_std_s = 0.6411 >= 0.35`, `mid_black_frames = 0`, `unexpected_flashes = 0`, `consec_freeze_frames < 4`, `visual_blink_check` `PASS` across all 6 checked tests (`median_eye_max_diff` `130.33..210.67`).
