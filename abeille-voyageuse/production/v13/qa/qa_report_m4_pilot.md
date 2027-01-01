# QA Report V13 — Stage `M4_PILOT`

- **Overall Status:** `FAIL` (4/6 checks passed)
- **Timestamp (UTC):** 2027-01-01T10:32:11.318326+00:00
- **Elapsed:** 51.7 s

| Check | Status | Summary |
|---|---|---|
| `m4_checkpoint` | **PASS** | exists=True status=validated missing_in_cp=[] |
| `m4_all_12_shots_outputs` | **PASS** | total_scenes=4 total_shots=12 failed_shots=0 |
| `m4_anti_png_translation_metric` | **PASS** | passed=12/12 failed=0 |
| `m4_zero_legacy_render_sha256` | **PASS** | checked=218 legacy_render_pool=894 collisions=0 |
| `m4_strict_on3s_freeze_cadence` | **FAIL** | scenes_checked=4 freeze_gt_0.14s_scenes=2 |
| `m4_lili_arm_face_clearance` | **FAIL** | d3_face_overlap_violations=4 |
