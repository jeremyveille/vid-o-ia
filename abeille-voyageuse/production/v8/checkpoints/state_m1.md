# Milestone M1 State Summary — L'Abeille Voyageuse V8

- **Status:** `PASSED` (`qa_alpha_rig_v8.py` `overall_pass = True`, `verify_baselines_readonly_v8.py` `overall_pass = True`)
- **Date:** `2026-12-28`

## Verified Deliverables

1. **Hardware & Resource Probe (`rig/hw_probe_v8.py`, `rig/hw_profile_v8.json`)**
   - OS/CPU: Windows 11, Intel Core i7-13700K (24 logical CPUs).
   - RAM: `47.77 GB` physical (`30.3 GB` free) via `GlobalMemoryStatusEx`, conservatively budgeted at `<= 16.0 GB` working RAM (`5` CPU render workers).
   - GPU: `AMD Radeon RX 6700 XT` (RDNA 2) with `11.98 GB` dedicated GDDR6 VRAM (active budget `<= 9.98 GB`) strictly separated from `16.0 GB` shared GPU memory (`treat_shared_as_fast_vram = false`).
   - ComfyUI `127.0.0.1:8188` verified offline; all M1 pipelines operate 100% deterministically offline.

2. **Alpha Audit, Non-Destructive Repairs & Clean Overlapping Extraction (`rig/audit_alpha_v8.py`, `assets/`)**
   - Audited `278` legacy Lili PNGs (logging `9` legacy failures untouched in `pose_library/`) and `32` secondary cast RGBA files (`28/28` deliverable secondary sprites clean).
   - Non-destructively repaired `three_quarter_r/full_closed.png` and `three_quarter_r/full_blink.png` into `production/v8/assets/repaired/three_quarter_r/` (`white_opaque_box_pct = 0.0%`, `corner_alpha = 0`, `white_fringe_px <= 2`).
   - Extracted clean overlapping 15-part layers (zero `cv2.inpaint` smear blobs, acyclic `z_order` occlusion + Voronoi gap closure: `rest_mae <= 0.00070`, `missing_fg <= 0.048%`) for all `10` orientations into `production/v8/assets/parts/` + `assets/manifest_v8.json`.
   - Extracted `eye_socket_mask.png`, `iris_highlight_patch.png`, and `sclera_underpaint.png` into `production/v8/assets/eyes/` for all `7` `eyes_visible=True` orientations.
   - Decomposed all `9` action variants into `production/v8/assets/variants_rig/` (`forage_reach` permanently carrying articulated woven `basket`, `hold_lantern` with clean brass lantern & paw grip, `read_map` with segmented map prop, `landing_prep` cleanly stripped of white daisy with brown boots intact).
   - `333/333` V8 assets pass `audit_alpha_v8.py` and `326/326` + `28/28` pass `qa_alpha_rig_v8.py`.

3. **4-Way (+ WebGL2 Bonus) Comparative 2D Benchmark (`bench/`, `RAPPORT_BENCHMARK_TECHNIQUES_V8.md`, `rig/RIG_ARCHITECTURE_V8.md`)**
   - Rendered and visually inspected `1080p30` CFR clips on identical Lili + poppy prompt: `tech_a_articulated.mp4` (`2.89 FPS`), `tech_b_mesh_cage.mp4` (`19.78 FPS`), `tech_c_frame_by_frame.mp4` (`3.72 FPS`), `tech_d_hybrid.mp4` (`2.63 FPS` single-process / `~12+ FPS` multi-worker), and bonus `tech_e_hyperframes_webgl.mp4` (`1.91 FPS` Playwright Canvas).
   - Locked **Tech D — Hybrid V8** (`13+` overlapping independent parts + `Spring1D` + localized `17×17` soft-mesh cage warp + frame-by-frame pose switching) in `rig/RIG_ARCHITECTURE_V8.md`.

4. **Canonical Rig (`rig/lili_rig_v8.py`)**
   - Implemented `LiliCinemaRigV8` and `LiliPoseV8` with independent control of all `13+` required components (`torso`, `head`, `eyes`, `eyelids`, `mouth` 9 French visemes, `ant_l`/`ant_r`, `wing_up`/`wing_lo`, `leg_l`/`leg_r`, `arm_l`/`arm_r`, `hat` with `winter_bonnet` strictly gated, `hat_flower`, `backpack`, `basket` with `pollen_fill`, `lantern` with flicker & 2D point light).
   - Verified `hat_max_diff = 0.0`, `eye_max_diff_on_visemes = 0.0`, `outer_eye_rim_diff = 0.0`, `eye_socket_ssim >= 0.9277` across all `7` `eyes_visible=True` orientations (`0.936` on `qa_alpha_rig_v8.py` with `iris_shift_px = 1.278`), `forage_reach` `basket_alpha_area = 20604`, and `ast_guard = True`.

5. **Canonical Reference Sheets (`sheets/`)**
   - Generated and visually inspected `PLANCHE_POSES_CANONIQUES_V8.png/.jpg` (`2560×1600`) and `PLANCHE_EXPRESSIONS_CANONIQUES_V8.png/.jpg` (`2560×1600`) covering all `10` orientations, `9` action variants, `13+`-part breakdown + proportion grid, `12` silent-readable emotions, `9` French visemes, `5+` eyelid states, and directional gaze shifts.

6. **Preservation & Baseline Verification**
   - `verify_baselines_readonly_v8.py` passed (`205/205` baseline hashes, V6/V7 masters, `50` voices + `5` TTS WAVs, `zero_mutations = True`).

7. **Gate 2 Targeted Repairs Verified (`qa_alpha_rig_v8.py` `overall_pass = True`)**
   - **Interior Alpha-Seam Holes (`extreme_rotation_alpha_holes = True`):** Expanded solid underpaint overlaps (`head`/`torso` `90–95 px` with smooth rounded `head_hat_union` crown dome, `hat` `95 px` bridged straw dome behind `hat_flower`/`ant_l/r`, `wing_up/lo` `50 px`, `collar` `65 px`, `backpack` `60 px`) plus safe relative `hat_tilt_deg` clamp (`±12°`) in `lili_rig_v8.py`. Verified `interior_holes = []` (`0` holes) on both `extreme_combined_tilt` and `extreme_hat_flower_tilt`.
   - **Active Blink Override (`active_blink_eyelid_override = True`):** Decoupled `blink_amt > 0.12` from resting `eyelid_state` so `"open"` and `"wide"` both wipe smoothly through `"half"` (`0.12..0.55`) to `"closed_happy"` (`>= 0.55`) (`eye_diff_vs_open = 0.9787`, `eye_ssim_vs_closed_happy = 1.0`).
   - **Handle-Only `prop_lantern.png` (`prop_lantern_clean_check = True`):** Stripped dark-brown forearm/paw pixels (`y < 684`) and completed the top brass bail arc cleanly via `cv2.polylines` (`ast_guard = True`, `left_forearm_alpha_px = 41`, `lantern_body_alpha_px = 30542`). Regenerated `sheets/` and re-verified `verify_baselines_readonly_v8.py` (`overall_pass = True`).
