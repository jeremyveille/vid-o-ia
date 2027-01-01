# QA Report V13 — Stage `M2`

- **Overall Status:** `PASS` (6/6 checks passed)
- **Timestamp (UTC):** 2027-01-01T15:42:40.352343+00:00
- **Elapsed:** 2.13 s

| Check | Status | Summary |
|---|---|---|
| `m2_manifests_and_checkpoint` | **PASS** | missing=[] status=validated |
| `m2_dialogue_67_wavs` | **PASS** | total=67 missing=0 invalid=0 |
| `m2_start_edge_no_clipping` | **PASS** | checked=67 clipped_start_edge(>=0.015)=0 |
| `m2_sfx_wavs` | **PASS** | expected_sfx=94 sfx_files=94 missing=0 invalid=0 |
| `m2_zero_legacy_audio_sha256` | **PASS** | checked=187 legacy_audio_pool=247 collisions=0 |
| `m2_music_map_approved_only` | **PASS** | referenced=30 unauthorized_or_missing=[] |
