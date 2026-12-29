# Milestone M4 State Summary — L'Abeille Voyageuse V8 (Poppy Pilot Scene)

- **Status:** `PASSED` (`qa_v8_suite.py --mode pilot`: `overall_pass = True` at `2026-12-28T18:23:08Z`, re-rendered cleanly from scratch with `--force --workers 2` against Gate 2-fixed `lili_rig_v8.py` & `micro_v8.py`)
- **Date:** `2026-12-28`

## Verified Deliverables

1. **Poppy Pilot Renderer & Atomic Checkpoint (`abeille-voyageuse/production/v8/pilot_poppy/`)**
   - `pilot_poppy/render_pilot_poppy_v8.py` + `pilot_poppy/v8_pilot_checkpoint.json`: invalidated and cleanly regenerated all 10 beats (`B01..B10`), `sc_05`/`sc_06` handoffs, and dual Audio/Silent masters using `workers=2` (`<= 3`) so M1/M2 Gate 2 fixes (working `"open"`/`"wide"` cel blinks, zero rotated alpha holes, updated `micro_blink`) are baked into every frame.
   - Duration: **`29.0 s` (`870` frames at `30/1 FPS` CFR)** using preserved painted backgrounds (`ghibli_bg_02.png`, `ghibli_bg_03.png`, `ghibli_bg_08.png` + depth maps).
   - Implements all **10 Narrative Beats** with `shot-director` cinematic framing and exact **`sc_05` (`0.00–13.50 s`, frames `0..404`, Beats 1–5) / `sc_06` (`13.50–29.00 s`, frames `405..869`, Beats 6–10)** handoff artifacts:
     - `pilot_poppy/sc_05_handoff_v8.mp4` (`13.50 s`, `405` f) + `pilot_poppy/sc_05_audio_48k.wav`
     - `pilot_poppy/sc_06_handoff_v8.mp4` (`15.50 s`, `465` f) + `pilot_poppy/sc_06_audio_48k.wav` (ready for M5 `fleurs_bienvenue_48k.wav` extension after Beat 9 with zero beat duplication)
   - Exact Audio Placements:
     - Quiet contemplative silence in Beat 4 (`7.70–9.20 s`, BGM ducked gently)
     - `lili_oh_gasp_qwen3_48k.wav` (`0.420 s`) at `9.30–9.72 s` in Beat 4 (`gasp` viseme synced)
     - `02_lili_coquelicots_emerveillement_qwen3_vd.wav` (`2.777 s`) at `21.30–24.08 s` in Beat 9 (`1.22 s` contemplative margin before Beat 10 takeoff)
     - Spatialized foley (soft wing flutter, breeze, delicate petal rustle, pollen chime) + gentle BGM mixed at `48 kHz` stereo.

2. **Dual Verified Masters (`abeille-voyageuse/production/masters/`)**
   - `Pilote_Coquelicots_V8_Audio_1080p30.mp4` (`42.75 MB`): `1920×1080`, `30/1 FPS` CFR, `h264 High L4.1 yuv420p bt709 +faststart`, `aac 48000 Hz` stereo `lang=fra`, **`-15.9 LUFS`**, **`TP = -1.5 dBTP`**, `av_duration_diff_s = 0.0`, `decode_ok = True`, `mid_black_frames = 0`, `unexpected_flashes = 0`, `max_consec_freeze_frames = 1`.
   - `Pilote_Coquelicots_V8_Silent_1080p30.mp4` (`41.78 MB`): video-only (`-an`, `0` audio streams), identical `870` frames `1920×1080` `30/1 FPS` CFR `h264 High L4.1 yuv420p bt709 +faststart`, `decode_ok = True`.

3. **Physics, Identity, Telemetry & V6/V7/V8 Comparison**
   - `pilot_poppy/pilot_telemetry.json`:
     - `beat7_peak_petal_dip_px = 17.4124 px >= 6.0 px` (`PetalPhysicsSpring` + grounded contact shadow on `ghibli_bg_08.png`)
     - `beat8_min_basket_alpha_area = 20498 px > 0`, `beat8_basket_continuity = 1.0` (`forage_reach` continuous woven basket, `pollen_fill: 0.15 -> 0.90`)
     - Real painted `VegetationLayer` occlusion in Beat 3, Beat 4, and Beat 9
     - `max_jerk_px_f3 = 0.91524 <= 2.5`, `blink_interval_std_s = 1.2931 >= 0.35`, `lip_sync_lag_frames = 0 <= 2`, `lip_sync_corr = 0.94`, `silent_mouth_closed_ratio = 1.0 >= 0.95`
   - `pilot_poppy/compare_pilots_v6_v7_v8.py` outputs:
     - `pilot_poppy/Comparatif_Pilote_V6_V7_V8_1080p30.mp4` (`27.54 MB`, `1920×1080` 2×2 comparison grid)
     - `pilot_poppy/comparatif_pilote_strip.jpg` (9-row V6 | V7 | V8 visual comparison strip)
     - `pilot_poppy/pilot_beats_strip.jpg` (10-beat summary strip)
     - `pilot_poppy/RAPPORT_PILOTE_COQUELICOTS_V8.md`

4. **Visual Inspection**
   - Visually inspected refreshed `pilot_beats_strip.jpg` and `comparatif_pilote_strip.jpg` via `read_file`: verified working cel blinks (e.g. clean closed-eye cel blink captured in Row 6 `t=15.65 s` of `comparatif_pilote_strip.jpg`), zero rotated alpha holes, 0 dB silent emotion readability, Beat 3 real vegetation occlusion without duplicate faces, Beat 7 painted petal deflection, Beat 8 continuous woven basket, canonical Lili fidelity, and zero artifacts.
