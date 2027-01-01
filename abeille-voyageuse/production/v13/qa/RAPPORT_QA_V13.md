# QA Report V13 — Stage `ALL`

- **Overall Status:** `PASS` (30/30 checks passed)
- **Timestamp (UTC):** 2027-01-01T16:12:02.671687+00:00
- **Elapsed:** 521.4 s

| Check | Status | Summary |
|---|---|---|
| `m0_preservation_fast` | **PASS** | status=PASS files=2145/2145 added=0 deleted=0 modified=0 |
| `m0_artifacts_and_checkpoint` | **PASS** | missing=[], m0_baseline_status=validated |
| `m0_storyboard_23x12` | **PASS** | scenes=23/23 shots=59/59 lines=67/67 r1_failures=0 |
| `m0_r4_required_scenes` | **PASS** | matched=14/14 missing=[] |
| `m1_checkpoint` | **PASS** | exists=True status=validated |
| `m1_png_integrity` | **PASS** | total_pngs=77 invalid=0 |
| `m1_lili_model_sheet` | **PASS** | missing_views=[] missing_poses=[] expr_count=8 missing_visemes=[] |
| `m1_secondary_sheets` | **PASS** | present=18/18 missing=[] |
| `m1_zero_legacy_sprite_sha256` | **PASS** | checked=77 legacy_sprite_pool=343 collisions=0 |
| `m1_winter_bonnet_cuff_geometry` | **PASS** | d4_violations=0 |
| `m2_manifests_and_checkpoint` | **PASS** | missing=[] status=validated |
| `m2_dialogue_67_wavs` | **PASS** | total=67 missing=0 invalid=0 |
| `m2_start_edge_no_clipping` | **PASS** | checked=67 clipped_start_edge(>=0.015)=0 |
| `m2_sfx_wavs` | **PASS** | expected_sfx=94 sfx_files=94 missing=0 invalid=0 |
| `m2_zero_legacy_audio_sha256` | **PASS** | checked=187 legacy_audio_pool=247 collisions=0 |
| `m2_music_map_approved_only` | **PASS** | referenced=30 unauthorized_or_missing=[] |
| `m3_required_artifacts` | **PASS** | missing=[] |
| `m3_animatic_video_audio_tech` | **PASS** | res=1920x1080 fps=30/1/30/1 audio=aac@48000 av_diff=0.0000s mid_blacks=0 freezes>=12s=0 |
| `m3_timings_locked_coverage` | **PASS** | scenes=23/23 shots=59/59 locked_dur=566.60s video_dur=566.60s |
| `m3_playwright_audit` | **PASS** | returncode=0 |
| `m4_checkpoint` | **PASS** | exists=True status=validated missing_in_cp=[] |
| `m4_all_59_shots_outputs` | **PASS** | total_scenes=23 total_shots=59 failed_shots=0 |
| `m4_anti_png_translation_metric` | **PASS** | passed=59/59 failed=0 |
| `m4_zero_legacy_render_sha256` | **PASS** | checked=1060 legacy_render_pool=894 collisions=0 |
| `m4_strict_on3s_freeze_cadence` | **PASS** | scenes_checked=23 freeze_gt_0.14s_scenes=0 |
| `m4_lili_arm_face_clearance` | **PASS** | d3_face_overlap_violations=0 |
| `m5_master_files_exist` | **PASS** | masters=['L_Abeille_Voyageuse_Film_Animation_2D_Traditionnelle_V13_1080p30.mp4', 'L_Abeille_Voyageuse_Film_Animation_2D_Traditionnelle_V13_1080p30_Partage.mp4'] checkpoint_status=validated |
| `m5_master_technical_specs` | **PASS** | checked=2 all_passed=True |
| `m5_preservation_full` | **PASS** | status=PASS files=2145/2145 added=0 deleted=0 modified=0 |
| `m5_contact_sheets_23_scenes` | **PASS** | generated=3 sheets under qa/contact_sheets/ |
