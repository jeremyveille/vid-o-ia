"""
build_pilots_v10.py — Render & assemble both 7-shot theatrical V10 pilots:
  1. Pilote_Coquelicots_V10_Cinema_1080p30.mp4 (+ Silent) — 24.60 s (738 f)
  2. Pilote_Fleur_Fatiguee_V10_Cinema_1080p30.mp4 (+ Silent) — 24.60 s (738 f)

Key V10 breakthroughs:
  - STRICT 1.0x native LTX-2 speed (NO sluggish 1.6x–2.0x setpts stretching!).
  - Exact 7 complementary shots per scene matching Sections 6 & 7 of the V10 mission.
  - Pixel-locked original eyes & Parisian French spectral lip-sync on EVERY dialogue & reaction CU.
  - Warm honey-gold pollen & 4-stage progressive botanical awakening (ZERO neon green, ZERO head/stem clipping!).
  - Rich spatialized 48 kHz foley & EBU R128 -16.0 LUFS mastering.
"""
from __future__ import annotations

import json
import math
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
V10_DIR = HERE.parent
PROD_DIR = V10_DIR.parent
AB_DIR = PROD_DIR.parent
REPO_DIR = AB_DIR.parent
V9_DIR = PROD_DIR / "v9"
MASTERS_DIR = PROD_DIR / "masters"
TMP_DIR = HERE / "_tmp"
OUT_DIR = HERE

for _p in (V10_DIR / "engine", V9_DIR / "engine", PROD_DIR / "v8" / "rig", PROD_DIR / "v8" / "motion", PROD_DIR / "v7"):
    if _p.exists() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from animator_v9 import SecondaryChainV9, WingDriverV9, clamp, pre_speech_inhale  # noqa: E402
from audio_cinema_v7 import (  # noqa: E402
    SR_48K,
    analyze_french_visemes,
    apply_fades,
    get_audio_duration_s,
    master_loudnorm_two_pass,
    pan_stereo,
    place_in_mix,
    read_audio_f32,
    synth_meadow_breeze_v7,
    synth_petal_rustle_v7,
    synth_soft_chime_v7,
    synth_wing_flutter_v7,
    write_wav_pcm16,
)
from botanical_v10 import animate_flower_renaissance_v10, draw_warm_honey_pollen_arc_v10  # noqa: E402
from clips_v10 import normalize_ltx2_natural, normalize_mkv_shot  # noqa: E402
from lili_rig_v8 import (  # noqa: E402
    FPS,
    H,
    LIGHT_GOLDEN_HOUR,
    LIGHT_MORNING_HILLS,
    LIGHT_POPPY_CLOSEUP,
    LiliCinemaRigV8,
    LiliPoseV8,
    W,
)
from living_world_v7 import (  # noqa: E402
    SoftCloud,
    apply_cinema_grade,
    draw_soft_clouds,
    draw_subtle_petals_and_pollen,
    draw_swallows,
    load_depth_map,
    load_rgb_1080p,
    make_soft_bokeh_plate,
    smootherstep,
    smoothstep,
)
from micro_v8 import micro_antennae, micro_blink, micro_breath, micro_head_tilt  # noqa: E402
from physics_world_v8 import PetalPhysicsSpring, VegetationLayer, composite_with_vegetation_occlusion, compute_contact_shadow  # noqa: E402
from scheduler_v8 import HermiteArc, velocity_squash_stretch  # noqa: E402
from world_v9 import (  # noqa: E402
    add_directional_sun_haze_v9,
    add_riverside_water_shimmer_v9,
    apply_hero_petal_bend_v9,
    detect_riverside_water_mask_v9,
    draw_downwash_burst_v9,
    extract_red_poppy_sprite_v9,
    extract_reed_grass_sprite_v9,
    render_multiplane_camera_v9,
    warp_drooping_flower_breath_v9,
)

KF_DIR = AB_DIR / "ghibli_film" / "keyframes"
DP_DIR = AB_DIR / "ghibli_film" / "depth_maps"
PLATES_DIR = PROD_DIR / "scenes" / "new_plates"
LTX_DIR = V9_DIR / "comfy" / "outputs_ltx2"
VOICES_DIR = PROD_DIR / "audio_v6" / "voices"
BROOK_WAV = PROD_DIR / "scenes" / "film_v6" / "_sfx_cache" / "brook.wav"
BGM_SRC = AB_DIR / "assets" / "audio" / "bgm_meadow.mp3"

OH_GASP_WAV = PROD_DIR / "scenes" / "pilote_coquelicots_v4" / "audio" / "lili_oh_gasp_qwen3_48k.wav"
LILI_WONDER_WAV = REPO_DIR / "tts-audio-suite-studio" / "outputs_abeille_voyageuse" / "02_lili_coquelicots_emerveillement_qwen3_vd.wav"
V_NARR = VOICES_DIR / "tts_s13_narratrice_1.wav"
V_TIRED = VOICES_DIR / "tts_s13_fleur_fatiguee.wav"
V_LILI = VOICES_DIR / "tts_s13_lili_aide.wav"
V_THANKS = VOICES_DIR / "tts_s13_fleur_merci.wav"


def _open_h264_writer(out_mp4: Path) -> subprocess.Popen:
    return subprocess.Popen([
        "ffmpeg", "-y", "-v", "error",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
        "-c:v", "libx264", "-profile:v", "high", "-level", "4.1",
        "-crf", "16", "-preset", "medium", "-pix_fmt", "yuv420p",
        "-r", "30", "-fps_mode", "cfr",
        "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
        "-an", "-movflags", "+faststart", str(out_mp4),
    ], stdin=subprocess.PIPE)


def _concat_and_mux(parts: list[Path], silent_out: Path, audio_wav: Path, audio_out: Path, tag: str) -> None:
    ct = TMP_DIR / f"concat_{tag}.txt"
    ct.write_text("\n".join(f"file '{p.as_posix()}'" for p in parts), encoding="utf-8")
    subprocess.run([
        "ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(ct),
        "-c:v", "copy", "-movflags", "+faststart", str(silent_out),
    ], check=True)
    subprocess.run([
        "ffmpeg", "-y", "-v", "error", "-i", str(silent_out), "-i", str(audio_wav),
        "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy",
        "-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-ac", "2",
        "-metadata:s:a:0", "language=fra", "-shortest", "-movflags", "+faststart", str(audio_out),
    ], check=True)


def _save_7shot_strip(mp4: Path, shots: list[tuple[str, float, float]], out_jpg: Path, title: str) -> None:
    cap = cv2.VideoCapture(str(mp4))
    nf = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    tw, th = 480, 270
    cols, rows = 4, 2
    sheet = Image.new("RGB", (cols * tw + 20, rows * (th + 34) + 52), (16, 15, 14))
    dr = ImageDraw.Draw(sheet)
    try:
        fh = ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", 21)
        fl = ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", 14)
    except OSError:
        fh = fl = ImageFont.load_default()
    dr.text((14, 10), title, font=fh, fill=(255, 232, 168))
    for i, (lbl, t0, t1) in enumerate(shots):
        ts = t0 + 0.50 * (t1 - t0)
        cap.set(cv2.CAP_PROP_POS_FRAMES, min(nf - 1, int(round(ts * FPS))))
        ok, bgr = cap.read()
        if not ok:
            continue
        im = Image.fromarray(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)).resize((tw, th), Image.Resampling.LANCZOS)
        x = 8 + (i % cols) * (tw + 2)
        y = 48 + (i // cols) * (th + 34)
        sheet.paste(im, (x, y + 22))
        dr.text((x + 4, y + 2), f"{lbl} [{ts:.1f}s]", font=fl, fill=(240, 224, 190))
    cap.release()
    sheet.save(out_jpg, quality=92)


# ---------------------------------------------------------------------------
# PILOT 1: POPPY V10 (7 complementary shots, 24.60 s, 738 frames)
# ---------------------------------------------------------------------------

def render_poppy_p2_scent_cu(rig: LiliCinemaRigV8, bg03: np.ndarray, out_mp4: Path, dur_s: float, gasp_local_t: float) -> None:
    nf = int(round(dur_s * FPS))
    vis_g, op_g = analyze_french_visemes(OH_GASP_WAV, gasp_local_t, nf, FPS, mode="gasp")
    bokeh = make_soft_bokeh_plate(bg03, (0.14, 0.16, 0.86, 0.86), blur_sigma=13.5, warm_glow=(0.09, 0.06, 0.02))
    fg_r = extract_red_poppy_sprite_v9(bg03, (0.74, 0.68, 0.99, 0.99), dof_blur=8.5, include_stems=False)
    dp_f = np.full((H, W), 0.25, dtype=np.float32)
    m_b = micro_blink(nf, fps=FPS, mean_interval_s=2.0, seed=1002)
    m_br = micro_breath(nf, fps=FPS, rate_hz=0.38, seed=1001)
    m_ant = micro_antennae(nf, fps=FPS, wind_strength=0.28, seed=1003)
    m_hd = micro_head_tilt(nf, fps=FPS, amp=0.9, seed=1004)
    wing_d = WingDriverV9()

    proc = _open_h264_writer(out_mp4)
    for fi in range(nf):
        t = fi / float(FPS)
        u = fi / float(max(1, nf - 1))
        ue = smootherstep(u)
        frame = render_multiplane_camera_v9(bokeh, dp_f, t, cam_x=(ue - 0.5) * 28.0, zoom=1.03 + 0.05 * ue, wind_amp_px=1.6, sky_cutoff_y=0.05, breath_amp=0.55)
        inh_sq, inh_nod = pre_speech_inhale(t, gasp_local_t, lead_s=0.28)
        blink_v = 0.0 if (gasp_local_t - 0.2 < t < gasp_local_t + 0.5) else float(m_b["values"][fi])
        # Scent discovery -> inhale -> Oh! -> warm eyes closed sniff smile
        if t < gasp_local_t - 0.08:
            eyelid, gx, gy, ht, ant_b = "open", 0.42, -0.25, 6.0 * smoothstep(0.2, 0.9, t), 8.0 * smoothstep(0.3, 1.1, t)
        elif t < gasp_local_t + 0.55:
            eyelid, gx, gy, ht, ant_b = "wide", 0.28, -0.52, -5.5, 17.0
        else:
            eyelid, gx, gy, ht, ant_b = "closed_happy", 0.35, -0.28, 7.5, 10.0

        w_up, w_lo, w_cam, w_bl = wing_d.step("gentle", 1.0 / FPS, t)
        pose = LiliPoseV8(
            pose_key="three_quarter_r", scale_px=555.0 + 22.0 * ue, frame_idx=fi, acting_step_frames=2,
            head_tilt_deg=m_hd["head_tilt_deg"][fi] * 0.5 + ht,
            head_nod_deg=m_hd["head_nod_deg"][fi] * 0.5 + inh_nod,
            gaze_x=gx, gaze_y=gy, blink_amt=blink_v, eyelid_state=eyelid,
            mouth_viseme=vis_g[fi] if op_g[fi] > 0.0 else "closed",
            squash_y=clamp(1.0 + inh_sq + 0.015 * math.sin(t * 2.2), 0.90, 1.10),
            breath=float(m_br[fi]),
            ant_l_deg=m_ant["ant_l_deg"][fi] + ant_b * 0.8,
            ant_r_deg=m_ant["ant_r_deg"][fi] + ant_b,
            wing_up_deg=w_up, wing_lo_deg=w_lo, wing_camber=w_cam, wing_blur=w_bl,
            basket_attached=True, pollen_fill=0.15,
        )
        veg = [VegetationLayer(rgba=fg_r, cx=W - 155.0 - ue * 38.0, cy=H - 85.0, target_w=480.0, z_depth=1.6, sway_amp_deg=2.0, phase=0.4)]
        composite_with_vegetation_occlusion(frame, rig, pose, (935.0, 558.0 - 12.0 * ue), lili_z=1.0, vegetation=veg, t=t, env_light=LIGHT_POPPY_CLOSEUP)
        add_directional_sun_haze_v9(frame, (0.14, 0.12), (1.0, 0.90, 0.68), 0.08)
        draw_subtle_petals_and_pollen(frame, t, kind="pollen", count=10, seed=1012, wind_vx=20.0)
        frame = apply_cinema_grade(frame, fi, mood="poppy_day")
        proc.stdin.write(np.clip(frame * 255.0 + 0.5, 0.0, 255.0).astype(np.uint8).tobytes())
    proc.stdin.close()
    proc.wait()


def render_poppy_p6_wonder_cu(rig: LiliCinemaRigV8, bg08: np.ndarray, out_mp4: Path, dur_s: float, speech_local_t: float) -> None:
    nf = int(round(dur_s * FPS))
    vis_w, op_w = analyze_french_visemes(LILI_WONDER_WAV, speech_local_t, nf, FPS, mode="speech")
    bokeh = make_soft_bokeh_plate(bg08, (0.16, 0.22, 0.84, 0.88), blur_sigma=14.0, warm_glow=(0.10, 0.06, 0.02))
    fg_r = extract_red_poppy_sprite_v9(bg08, (0.72, 0.70, 0.98, 0.99), dof_blur=9.5, include_stems=False)
    dp_f = np.full((H, W), 0.25, dtype=np.float32)
    m_b = micro_blink(nf, fps=FPS, mean_interval_s=2.1, seed=1008)
    m_br = micro_breath(nf, fps=FPS, rate_hz=0.36, seed=1007)
    m_ant = micro_antennae(nf, fps=FPS, wind_strength=0.26, seed=1009)
    wing_d = WingDriverV9()

    proc = _open_h264_writer(out_mp4)
    for fi in range(nf):
        t = fi / float(FPS)
        u = fi / float(max(1, nf - 1))
        ue = smootherstep(u)
        frame = render_multiplane_camera_v9(bokeh, dp_f, t, cam_x=-16.0 + 34.0 * ue, zoom=1.03 + 0.05 * ue, wind_amp_px=1.6, sky_cutoff_y=0.05, breath_amp=0.5)
        inh_sq, inh_nod = pre_speech_inhale(t, speech_local_t, lead_s=0.28)
        op_now = op_w[fi]
        eyelid = "wide" if (speech_local_t <= t <= speech_local_t + 2.85 and op_now > 0.18) else ("closed_happy" if t > speech_local_t + 2.85 else "open")
        w_up, w_lo, w_cam, w_bl = wing_d.step("gentle", 1.0 / FPS, t)
        pose = LiliPoseV8(
            pose_key="three_quarter_r", scale_px=575.0 + 20.0 * ue, frame_idx=fi, acting_step_frames=2,
            head_tilt_deg=-5.0 + 3.0 * math.sin(t * 2.8) * max(0.2, op_now),
            head_nod_deg=inh_nod - 4.5 * max(0.2, op_now),
            gaze_x=0.22 + 0.12 * math.sin(t * 2.0), gaze_y=-0.28 if t >= speech_local_t else 0.55,
            blink_amt=float(m_b["values"][fi]), eyelid_state=eyelid,
            mouth_viseme=vis_w[fi] if op_now > 0.0 else "closed",
            squash_y=clamp(1.0 + inh_sq + 0.015 * math.sin(t * 2.4), 0.92, 1.10),
            breath=float(m_br[fi]),
            ant_l_deg=m_ant["ant_l_deg"][fi] + 10.0 * max(0.3, op_now),
            ant_r_deg=m_ant["ant_r_deg"][fi] + 13.0 * max(0.3, op_now),
            wing_up_deg=w_up, wing_lo_deg=w_lo, wing_camber=w_cam, wing_blur=w_bl,
            basket_attached=True, pollen_fill=0.90,
        )
        veg = [VegetationLayer(rgba=fg_r, cx=W - 145.0 - ue * 34.0, cy=H - 85.0, target_w=460.0, z_depth=1.6, sway_amp_deg=1.8, phase=0.5)]
        composite_with_vegetation_occlusion(frame, rig, pose, (945.0, 558.0 - 10.0 * ue), lili_z=1.0, vegetation=veg, t=t, env_light=LIGHT_POPPY_CLOSEUP)
        add_directional_sun_haze_v9(frame, (0.14, 0.12), (1.0, 0.90, 0.66), 0.082)
        draw_subtle_petals_and_pollen(frame, t, kind="pollen", count=11, seed=1018, wind_vx=18.0)
        frame = apply_cinema_grade(frame, fi, mood="poppy_day")
        proc.stdin.write(np.clip(frame * 255.0 + 0.5, 0.0, 255.0).astype(np.uint8).tobytes())
    proc.stdin.close()
    proc.wait()


def render_poppy_p7_takeoff(rig: LiliCinemaRigV8, bg08: np.ndarray, dp08: np.ndarray, out_mp4: Path, dur_s: float) -> None:
    """Clean canonical rainbow takeoff (NO distant face distortion!): crouch -> wing clap -> rebound -> S-arc glide."""
    nf = int(round(dur_s * FPS))
    arc = HermiteArc([(0.00, 770.0, 610.0), (0.48, 770.0, 628.0), (1.35, 1110.0, 420.0), (2.35, 1590.0, 240.0), (3.40, 2060.0, 125.0), (4.40, 2220.0, 100.0)])
    petal_sp = PetalPhysicsSpring(omega=11.4, zeta=0.38, rest_weight_dip_px=15.0, contact_threshold_px=45.0)
    chain = SecondaryChainV9(initial_fill=0.90)
    wing_d = WingDriverV9()
    clouds = [SoftCloud(240.0, 132.0, 400.0, 88.0, 15.0, 0.16, tint=(1.0, 0.92, 0.78)), SoftCloud(1080.0, 115.0, 430.0, 94.0, 12.0, 0.14, tint=(1.0, 0.89, 0.74))]
    swallows = [(310.0, 165.0, 36.0, 0.82, 0.2), (372.0, 190.0, 31.0, 0.68, 1.5)]
    m_br = micro_breath(nf, fps=FPS, rate_hz=0.38, seed=1021)

    proc = _open_h264_writer(out_mp4)
    for fi in range(nf):
        t = fi / float(FPS)
        u = fi / float(max(1, nf - 1))
        ue = smootherstep(u)
        wx, wy, vx, vy, ax, ay = arc.eval(t)
        crouch = math.exp(-((t - 0.34) / 0.14) ** 2)
        push = math.exp(-((t - 0.62) / 0.12) ** 2)
        fly_u = smoothstep(0.50, 2.95, t)
        dist_up = 0.0 if t < 0.50 else (t - 0.50) * 320.0
        p_res = petal_sp.step(dist_up, 0.0, 0.0, weight_factor=1.0, dt=1.0 / FPS)
        w_mode = "rest" if t < 0.34 else ("clap" if t < 1.10 else ("fast" if t < 2.20 else "glide"))
        sec = chain.step(1.0 / FPS, t, vx, vy, ax, ay, 8.0 * crouch + clamp(vy * 0.028, -15.0, 12.0) * smoothstep(0.50, 1.0, t), 0.0, 0.0, 0.0, 0.0, 20.0)
        w_up, w_lo, w_cam, w_bl = wing_d.step(w_mode, 1.0 / FPS, t)

        cam_x = 26.0 - ue * 52.0
        zoom_cur = 1.15 - 0.12 * ue
        frame = render_multiplane_camera_v9(bg08, dp08, t, cam_x=cam_x, cam_y=10.0 - ue * 18.0, zoom=zoom_cur, wind_amp_px=4.0, sky_cutoff_y=0.38, parallax_strength=1.45)
        draw_soft_clouds(frame, t, clouds, pan_x=cam_x * 0.5)
        draw_swallows(frame, t, swallows)
        frame = apply_hero_petal_bend_v9(frame, (0.42 * W + cam_x * 0.55, 0.78 * H), dip_px=float(p_res["dip_px"]), sway_px=float(p_res["sway_px"]), radius_x=185.0, radius_y=92.0)
        if 0.48 <= t <= 1.55:
            draw_downwash_burst_v9(frame, (770.0, 628.0), (t - 0.48) / 1.07, t, seed=1012, n_particles=26)
        if wx < W + 160.0:
            shd = compute_contact_shadow(vy, dist_up, max_dist_px=180.0)
            pose = LiliPoseV8(
                pose_key="three_quarter_r" if t < 1.35 else "profile_r",
                scale_px=max(76.0, 224.0 * (1.0 - 0.62 * fly_u)), frame_idx=fi, acting_step_frames=2,
                body_tilt_deg=sec["body_tilt_deg"], squash_y=clamp(1.0 - 0.17 * crouch + 0.12 * push, 0.80, 1.15),
                breath=float(m_br[fi]), gaze_x=0.68, gaze_y=-0.35 * smoothstep(0.50, 1.25, t),
                eyelid_state="closed_happy" if t < 0.80 else "open",
                ant_l_deg=sec["ant_l_deg"], ant_r_deg=sec["ant_r_deg"],
                wing_up_deg=w_up, wing_lo_deg=w_lo, wing_camber=w_cam, wing_blur=w_bl,
                hat_bounce_dy=sec["hat_bounce_dy"], hat_tilt_deg=sec["hat_tilt_deg"], hat_flower_sway_deg=sec["hat_flower_sway_deg"],
                backpack_bounce_dy=sec["backpack_bounce_dy"], backpack_tilt_deg=sec["backpack_tilt_deg"],
                basket_attached=True, basket_tilt_deg=sec["basket_tilt_deg"], basket_dy=sec["basket_dy"], pollen_fill=0.90,
            )
            rig.composite_onto(frame, pose, wx, wy + float(p_res["dip_px"]) * (1.0 - smoothstep(0.50, 1.0, t)), contact_shadow_strength=float(shd["strength"]), contact_shadow_rx=float(shd["rx"]), contact_shadow_ry=float(shd["ry"]), env_light=LIGHT_GOLDEN_HOUR)
        add_directional_sun_haze_v9(frame, (0.72, 0.30), (1.0, 0.86, 0.58), 0.088)
        draw_subtle_petals_and_pollen(frame, t, kind="petals", count=14, seed=1010, wind_vx=36.0)
        frame = apply_cinema_grade(frame, fi, mood="golden_hour")
        proc.stdin.write(np.clip(frame * 255.0 + 0.5, 0.0, 255.0).astype(np.uint8).tobytes())
    proc.stdin.close()
    proc.wait()


def build_poppy_v10_audio(out_wav: Path, dur_s: float = 24.60) -> None:
    n_tot = int(round(dur_s * SR_48K))
    vo = np.zeros((n_tot, 2), dtype=np.float32)
    ga, _ = read_audio_f32(OH_GASP_WAV, SR_48K)
    wa, _ = read_audio_f32(LILI_WONDER_WAV, SR_48K)
    place_in_mix(vo, pan_stereo(apply_fades(ga, SR_48K, 0.015, 0.05), -0.04), 4.65, gain=0.98)
    place_in_mix(vo, pan_stereo(apply_fades(wa, SR_48K, 0.02, 0.06), -0.06), 15.40, gain=1.08)

    sfx = np.zeros((n_tot, 2), dtype=np.float32)
    place_in_mix(sfx, apply_fades(synth_meadow_breeze_v7(dur_s, SR_48K, seed=1001), SR_48K, 0.4, 0.9), 0.0, gain=0.38)
    place_in_mix(sfx, pan_stereo(synth_wing_flutter_v7(2.8, 134.0, 118.0, seed=1011), np.linspace(-0.6, 0.4, int(2.8 * SR_48K))), 0.15, gain=0.60)
    place_in_mix(sfx, pan_stereo(synth_wing_flutter_v7(2.6, 146.0, 128.0, seed=1013), np.linspace(-0.5, 0.5, int(2.6 * SR_48K))), 6.20, gain=0.68)
    place_in_mix(sfx, pan_stereo(synth_wing_flutter_v7(1.6, 132.0, 102.0, seed=1014), 0.0), 9.10, gain=0.56)
    place_in_mix(sfx, pan_stereo(synth_petal_rustle_v7(0.55, seed=1025), 0.0), 10.65, gain=0.88)
    place_in_mix(sfx, pan_stereo(synth_petal_rustle_v7(1.25, seed=1026), 0.08), 12.60, gain=0.48)
    place_in_mix(sfx, pan_stereo(synth_soft_chime_v7(1.5, [(0.0, 880.0, 0.45), (0.28, 1174.66, 0.35)]), 0.10), 13.10, gain=0.18)
    place_in_mix(sfx, pan_stereo(synth_petal_rustle_v7(0.55, seed=1028), -0.08), 20.68, gain=0.84)
    w_out = synth_wing_flutter_v7(2.8, 146.0, 126.0, seed=1019)
    place_in_mix(sfx, pan_stereo(w_out, np.linspace(-0.2, 0.72, w_out.shape[0])), 20.65, gain=0.76)

    bgm_raw, _ = read_audio_f32(BGM_SRC, SR_48K)
    bgm = apply_fades(np.tile(bgm_raw, (int(math.ceil(n_tot / float(bgm_raw.shape[0]))), 1))[:n_tot].copy(), SR_48K, 0.55, 1.40)
    t_ax = np.arange(n_tot, dtype=np.float32) / float(SR_48K)
    env = np.full(n_tot, 0.24, dtype=np.float32)
    for s0, s1, tgt in ((3.4, 5.2, 0.08), (15.2, 18.4, 0.10)):
        m = np.clip((t_ax - (s0 - 0.35)) / 0.35, 0.0, 1.0) * np.clip(((s1 + 0.45) - t_ax) / 0.45, 0.0, 1.0)
        env = np.minimum(env, 0.24 - (0.24 - tgt) * m)
    bgm *= env[:, None]

    raw_w = TMP_DIR / "poppy_v10_raw.wav"
    write_wav_pcm16(raw_w, np.clip(vo + sfx + bgm, -0.98, 0.98), SR_48K)
    master_loudnorm_two_pass(raw_w, out_wav, target_i=-16.0, target_tp=-1.5, target_lra=9.0)


# ---------------------------------------------------------------------------
# PILOT 2: TIRED FLOWER V10 (7 complementary shots, 24.60 s, 738 frames)
# ---------------------------------------------------------------------------

def render_flower_f2_worry_cu(rig: LiliCinemaRigV8, tired: np.ndarray, out_mp4: Path, dur_s: float) -> None:
    nf = int(round(dur_s * FPS))
    bokeh = make_soft_bokeh_plate(tired, (0.28, 0.14, 0.96, 0.82), blur_sigma=13.0, warm_glow=(0.06, 0.05, 0.02))
    reeds_l = extract_reed_grass_sprite_v9(tired, (0.00, 0.04, 0.26, 0.99), dof_blur=2.6)
    dp_f = np.full((H, W), 0.28, dtype=np.float32)
    m_b = micro_blink(nf, fps=FPS, mean_interval_s=1.9, seed=2002)
    m_br = micro_breath(nf, fps=FPS, rate_hz=0.33, seed=2001)
    m_ant = micro_antennae(nf, fps=FPS, wind_strength=0.22, seed=2003)
    wing_d = WingDriverV9()

    proc = _open_h264_writer(out_mp4)
    for fi in range(nf):
        t = fi / float(FPS)
        u = fi / float(max(1, nf - 1))
        ue = smootherstep(u)
        frame = render_multiplane_camera_v9(bokeh, dp_f, t, cam_x=-10.0 + 20.0 * ue, zoom=1.03 + 0.04 * ue, wind_amp_px=1.4, sky_cutoff_y=0.05, breath_amp=0.45)
        w_up, w_lo, w_cam, w_bl = wing_d.step("gentle", 1.0 / FPS, t)
        nod = 6.5 * math.sin(smoothstep(0.32, 0.82, u) * math.pi)
        pose = LiliPoseV8(
            pose_key="three_quarter_l", scale_px=545.0 + 20.0 * ue, frame_idx=fi, acting_step_frames=2,
            torso_lean_deg=-5.5 * ue, head_tilt_deg=-8.5 * smoothstep(0.0, 0.5, u), head_nod_deg=nod,
            gaze_x=-0.68, gaze_y=0.22, eyelid_state="soft_concern", blink_amt=float(m_b["values"][fi]),
            breath=float(m_br[fi]), ant_l_deg=m_ant["ant_l_deg"][fi] - 12.0 * smoothstep(0.05, 0.55, u),
            ant_r_deg=m_ant["ant_r_deg"][fi] - 14.0 * smoothstep(0.05, 0.55, u),
            wing_up_deg=w_up, wing_lo_deg=w_lo, wing_camber=w_cam, wing_blur=w_bl,
            basket_attached=True, pollen_fill=0.90,
        )
        veg = [VegetationLayer(rgba=reeds_l, cx=155.0 - ue * 26.0, cy=H - 180.0, target_w=460.0, z_depth=1.55, sway_amp_deg=1.8, phase=0.5)]
        composite_with_vegetation_occlusion(frame, rig, pose, (985.0, 556.0), lili_z=1.0, vegetation=veg, t=t, env_light=LIGHT_POPPY_CLOSEUP)
        add_directional_sun_haze_v9(frame, (0.80, 0.18), (1.0, 0.94, 0.78), 0.072)
        draw_subtle_petals_and_pollen(frame, t, kind="pollen", count=9, seed=2012, wind_vx=14.0)
        frame = apply_cinema_grade(frame, fi, mood="morning_hills")
        proc.stdin.write(np.clip(frame * 255.0 + 0.5, 0.0, 255.0).astype(np.uint8).tobytes())
    proc.stdin.close()
    proc.wait()


def render_flower_f5_give_pollen(rig: LiliCinemaRigV8, tired: np.ndarray, dp: np.ndarray, water_m: np.ndarray, out_mp4: Path, dur_s: float, speech_local_t: float) -> None:
    nf = int(round(dur_s * FPS))
    vis_l, op_l = analyze_french_visemes(V_LILI, speech_local_t, nf, FPS, mode="speech")
    m_b = micro_blink(nf, fps=FPS, mean_interval_s=2.0, seed=2006)
    m_br = micro_breath(nf, fps=FPS, rate_hz=0.35, seed=2005)
    m_ant = micro_antennae(nf, fps=FPS, wind_strength=0.22, seed=2007)
    wing_d = WingDriverV9()

    proc = _open_h264_writer(out_mp4)
    for fi in range(nf):
        t = fi / float(FPS)
        u = fi / float(max(1, nf - 1))
        ue = smootherstep(u)
        base = warp_drooping_flower_breath_v9(tired, (785.0, 420.0), droop_px=10.0 * math.sin(t * 1.4), sway_px=4.0 * math.sin(t * 1.1))
        frame = render_multiplane_camera_v9(base, dp, t, cam_x=-12.0 + 24.0 * ue, cam_y=-10.0, zoom=1.14 + 0.04 * ue, wind_amp_px=2.2, sky_cutoff_y=0.18, breath_amp=0.35)
        add_riverside_water_shimmer_v9(frame, water_m, t)

        inh_sq, inh_nod = pre_speech_inhale(t, speech_local_t, lead_s=0.26)
        op_now = op_l[fi]
        w_up, w_lo, w_cam, w_bl = wing_d.step("gentle", 1.0 / FPS, t)
        pour_u = (u - 0.35) / 0.65 if u >= 0.35 else -1.0
        p_fill = 0.90 - 0.22 * smoothstep(0.35, 1.0, u)
        pose = LiliPoseV8(
            pose_key="three_quarter_l", scale_px=355.0 + 14.0 * ue, frame_idx=fi, acting_step_frames=2,
            torso_lean_deg=-6.5 * smoothstep(0.25, 0.85, u),
            body_tilt_deg=-4.0 * smoothstep(0.25, 0.85, u),
            head_tilt_deg=-3.5 + 3.0 * math.sin(t * 2.8) * max(0.2, op_now),
            head_nod_deg=inh_nod, gaze_x=-0.68, gaze_y=0.16,
            eyelid_state="open" if op_now > 0.16 else "closed_happy",
            blink_amt=float(m_b["values"][fi]), mouth_viseme=vis_l[fi] if op_now > 0.0 else "closed",
            squash_y=clamp(1.0 + inh_sq, 0.92, 1.08), breath=float(m_br[fi]),
            ant_l_deg=m_ant["ant_l_deg"][fi] + 6.0 * max(0.2, op_now),
            ant_r_deg=m_ant["ant_r_deg"][fi] + 8.0 * max(0.2, op_now),
            wing_up_deg=w_up, wing_lo_deg=w_lo, wing_camber=w_cam, wing_blur=w_bl,
            arm_r_deg=-15.0 * smoothstep(0.35, 0.85, u), arm_r_extend=0.45 * smoothstep(0.35, 0.85, u),
            basket_attached=True, pollen_fill=p_fill,
        )
        lx, ly = 1130.0 - 40.0 * ue, 478.0 + 8.0 * math.sin(t * 2.0)
        telem = rig.composite_onto(frame, pose, lx, ly, env_light=LIGHT_MORNING_HILLS)
        if pour_u >= 0.0:
            sb = telem.get("subject_bbox", [lx - 90, ly - 90, lx + 90, ly + 90])
            draw_warm_honey_pollen_arc_v10(frame, (sb[0] + 38.0, (sb[1] + sb[3]) * 0.5 + 28.0), (745.0, 420.0), pour_u, t, n_grains=28)

        add_directional_sun_haze_v9(frame, (0.76, 0.18), (1.0, 0.93, 0.76), 0.072)
        draw_subtle_petals_and_pollen(frame, t, kind="pollen", count=11, seed=2015, wind_vx=15.0)
        frame = apply_cinema_grade(frame, fi, mood="morning_hills")
        proc.stdin.write(np.clip(frame * 255.0 + 0.5, 0.0, 255.0).astype(np.uint8).tobytes())
    proc.stdin.close()
    proc.wait()


def render_flower_f6_renaissance(rig: LiliCinemaRigV8, tired: np.ndarray, awake: np.ndarray, dp: np.ndarray, water_m: np.ndarray, out_mp4: Path, dur_s: float) -> None:
    nf = int(round(dur_s * FPS))
    m_b = micro_blink(nf, fps=FPS, mean_interval_s=2.0, seed=2010)
    m_br = micro_breath(nf, fps=FPS, rate_hz=0.35, seed=2009)
    wing_d = WingDriverV9()

    proc = _open_h264_writer(out_mp4)
    for fi in range(nf):
        t = fi / float(FPS)
        u = fi / float(max(1, nf - 1))
        rev_u = smoothstep(0.08, 0.88, u)
        pollen_u = (u - 0.0) / 0.58 if u <= 0.58 else -1.0

        base = animate_flower_renaissance_v10(tired, awake, rev_u, t, stem_base_xy=(655.0, 610.0))
        frame = render_multiplane_camera_v9(base, dp, t, cam_x=-8.0 + 18.0 * u, zoom=1.08 + 0.03 * u, wind_amp_px=2.6, sky_cutoff_y=0.22, breath_amp=0.3)
        add_riverside_water_shimmer_v9(frame, water_m, t)

        w_up, w_lo, w_cam, w_bl = wing_d.step("gentle", 1.0 / FPS, t)
        lx, ly = 1135.0 + 50.0 * smoothstep(0.15, 0.85, u), 472.0 + 9.0 * math.sin(t * 2.0)
        pose = LiliPoseV8(
            pose_key="three_quarter_l", scale_px=312.0, frame_idx=fi, acting_step_frames=2,
            torso_lean_deg=-6.5 * (1.0 - smoothstep(0.45, 0.90, u)),
            body_tilt_deg=-3.5 + 3.5 * smoothstep(0.45, 0.90, u),
            head_tilt_deg=-4.0 + 9.5 * smoothstep(0.50, 0.92, u),
            gaze_x=-0.72, gaze_y=0.16 - 0.34 * smoothstep(0.35, 0.85, u),
            eyelid_state="open" if u < 0.70 else "closed_happy",
            blink_amt=float(m_b["values"][fi]), breath=float(m_br[fi]),
            wing_up_deg=w_up, wing_lo_deg=w_lo, wing_camber=w_cam, wing_blur=w_bl,
            basket_attached=True, pollen_fill=0.68 - 0.23 * smoothstep(0.0, 0.58, u),
        )
        telem = rig.composite_onto(frame, pose, lx, ly, env_light=LIGHT_MORNING_HILLS)
        if pollen_u >= 0.0:
            sb = telem.get("subject_bbox", [lx - 90, ly - 90, lx + 90, ly + 90])
            draw_warm_honey_pollen_arc_v10(frame, (sb[0] + 40.0, (sb[1] + sb[3]) * 0.5 + 28.0), (725.0, 415.0 - 110.0 * rev_u), pollen_u, t, n_grains=30)

        add_directional_sun_haze_v9(frame, (0.42, 0.22), (1.0, 0.92, 0.64), 0.07 + 0.05 * math.sin(rev_u * math.pi))
        draw_subtle_petals_and_pollen(frame, t, kind="pollen", count=14, seed=2016, wind_vx=18.0)
        frame = apply_cinema_grade(frame, fi, mood="morning_hills")
        proc.stdin.write(np.clip(frame * 255.0 + 0.5, 0.0, 255.0).astype(np.uint8).tobytes())
    proc.stdin.close()
    proc.wait()


def build_flower_v10_audio(out_wav: Path, dur_s: float = 24.60) -> None:
    n_tot = int(round(dur_s * SR_48K))
    vo = np.zeros((n_tot, 2), dtype=np.float32)
    na, _ = read_audio_f32(V_NARR, SR_48K)
    ta, _ = read_audio_f32(V_TIRED, SR_48K)
    la, _ = read_audio_f32(V_LILI, SR_48K)
    ha, _ = read_audio_f32(V_THANKS, SR_48K)
    place_in_mix(vo, pan_stereo(apply_fades(na, SR_48K, 0.03, 0.08), 0.0), 0.35, gain=0.96)
    place_in_mix(vo, pan_stereo(apply_fades(ta, SR_48K, 0.03, 0.08), -0.26), 6.55, gain=0.98)
    place_in_mix(vo, pan_stereo(apply_fades(la, SR_48K, 0.02, 0.06), 0.22), 12.65, gain=1.06)
    place_in_mix(vo, pan_stereo(apply_fades(ha, SR_48K, 0.02, 0.06), -0.24), 20.60, gain=1.02)

    sfx = np.zeros((n_tot, 2), dtype=np.float32)
    place_in_mix(sfx, apply_fades(synth_meadow_breeze_v7(dur_s, SR_48K, seed=2001), SR_48K, 0.5, 1.0), 0.0, gain=0.34)
    if BROOK_WAV.exists():
        bk, _ = read_audio_f32(BROOK_WAV, SR_48K)
        bk = np.tile(bk, (int(math.ceil(n_tot / float(bk.shape[0]))), 1))[:n_tot]
        place_in_mix(sfx, apply_fades(bk, SR_48K, 0.6, 1.1), 0.0, gain=0.26)
    w_app = synth_wing_flutter_v7(2.6, 126.0, 108.0, seed=2011)
    place_in_mix(sfx, pan_stereo(w_app, np.linspace(0.65, 0.22, w_app.shape[0])), 9.65, gain=0.45)
    place_in_mix(sfx, pan_stereo(synth_petal_rustle_v7(0.50, seed=2025), -0.18), 11.40, gain=0.42)
    place_in_mix(sfx, pan_stereo(synth_soft_chime_v7(2.2, [(0.0, 783.99, 0.52), (0.35, 987.77, 0.40)]), -0.05), 17.30, gain=0.32)
    place_in_mix(sfx, pan_stereo(synth_soft_chime_v7(2.0, [(0.0, 1046.50, 0.50), (0.32, 1318.51, 0.36)]), -0.18), 18.20, gain=0.26)

    bgm_raw, _ = read_audio_f32(BGM_SRC, SR_48K)
    bgm = apply_fades(np.tile(bgm_raw, (int(math.ceil(n_tot / float(bgm_raw.shape[0]))), 1))[:n_tot].copy(), SR_48K, 0.70, 1.50)
    t_ax = np.arange(n_tot, dtype=np.float32) / float(SR_48K)
    env = np.full(n_tot, 0.18, dtype=np.float32)
    for s0, s1, tgt in ((0.35, 5.25, 0.10), (6.50, 11.45, 0.08), (12.60, 17.00, 0.09), (20.55, 22.95, 0.11)):
        m = np.clip((t_ax - (s0 - 0.35)) / 0.35, 0.0, 1.0) * np.clip(((s1 + 0.35) - t_ax) / 0.35, 0.0, 1.0)
        env = np.minimum(env, 0.18 - (0.18 - tgt) * m)
    bgm *= env[:, None]

    raw_w = TMP_DIR / "flower_v10_raw.wav"
    write_wav_pcm16(raw_w, np.clip(vo + sfx + bgm, -0.98, 0.98), SR_48K)
    master_loudnorm_two_pass(raw_w, out_wav, target_i=-16.0, target_tp=-1.5, target_lra=9.5)


def main() -> None:
    TMP_DIR.mkdir(parents=True, exist_ok=True)
    MASTERS_DIR.mkdir(parents=True, exist_ok=True)
    rig = LiliCinemaRigV8()

    bg03 = load_rgb_1080p(KF_DIR / "ghibli_bg_03.png")
    bg08 = load_rgb_1080p(KF_DIR / "ghibli_bg_08.png")
    dp08 = load_depth_map(DP_DIR / "ghibli_bg_08_depth.png")
    tired = load_rgb_1080p(PLATES_DIR / "bg_s15_fleur_rose_fatiguee.png")
    awake = load_rgb_1080p(PLATES_DIR / "bg_s15_fleur_rose_eveillee.png")
    yy = np.linspace(0.0, 1.0, H, dtype=np.float32)[:, None]
    xx = np.linspace(0.0, 1.0, W, dtype=np.float32)[None, :]
    dp_riv = cv2.GaussianBlur(np.clip(0.08 + 0.72 * (yy ** 1.35) + 0.25 * (1.0 - xx) * (yy > 0.25), 0.0, 1.0), (0, 0), 18.0)
    water_m = detect_riverside_water_mask_v9(tired)

    # ---- PILOT 1: POPPY V10 (7 complementary shots = 24.60 s) ----
    print("[V10 POPPY] Rendering 7 complementary shots...")
    p1 = TMP_DIR / "P1_establish.mp4"
    p2 = TMP_DIR / "P2_scent_cu.mp4"
    p3 = TMP_DIR / "P3_fly_ltx1x.mp4"
    p4 = TMP_DIR / "P4_land_ltx1x.mp4"
    p5 = TMP_DIR / "P5_forage_ltx1x.mp4"
    p6 = TMP_DIR / "P6_wonder_cu.mp4"
    p7 = TMP_DIR / "P7_takeoff_clean.mp4"

    normalize_mkv_shot(V9_DIR / "pilots" / "poppy" / "_cache" / "S01.mkv", p1, 0.0, 3.20)
    render_poppy_p2_scent_cu(rig, bg03, p2, 2.90, gasp_local_t=1.45)  # 4.65 - 3.20 = 1.45s
    normalize_ltx2_natural(LTX_DIR / "ltx2_poppy_fly.mp4", p3, 0.0, 2.92)
    normalize_ltx2_natural(LTX_DIR / "ltx2_poppy_land.mp4", p4, 0.0, 2.92)
    normalize_ltx2_natural(LTX_DIR / "ltx2_poppy_forage.mp4", p5, 0.0, 2.92)
    render_poppy_p6_wonder_cu(rig, bg08, p6, 5.34, speech_local_t=0.54)  # 15.40 - 14.86 = 0.54s
    render_poppy_p7_takeoff(rig, bg08, dp08, p7, 4.40)

    p_wav = TMP_DIR / "poppy_v10_master_48k.wav"
    build_poppy_v10_audio(p_wav, dur_s=24.60)
    p_sil = MASTERS_DIR / "Pilote_Coquelicots_V10_Silent_1080p30.mp4"
    p_aud = MASTERS_DIR / "Pilote_Coquelicots_V10_Cinema_1080p30.mp4"
    _concat_and_mux([p1, p2, p3, p4, p5, p6, p7], p_sil, p_wav, p_aud, "poppy_v10")
    _save_7shot_strip(p_aud, [
        ("P1 Etablissement prairie", 0.00, 3.20),
        ("P2 Decouverte parfum", 3.20, 6.10),
        ("P3 Vol LTX-2 1.0x", 6.10, 9.02),
        ("P4 Atterrissage LTX-2 1.0x", 9.02, 11.94),
        ("P5 Recolte LTX-2 1.0x", 11.94, 14.86),
        ("P6 Emerveillement CU FR", 14.86, 20.20),
        ("P7 Decollage arc-en-ciel", 20.20, 24.60),
    ], OUT_DIR / "pilote_coquelicots_v10_7plans_strip.jpg",
       "PILOTE COQUELICOTS V10 CINEMA — 7 PLANS COMPLEMENTAIRES (24.60 s, LTX-2 1.0x + Yeux Verrouilles)")
    print(f"[DONE] {p_aud.name}")

    # ---- PILOT 2: TIRED FLOWER V10 (7 complementary shots = 24.60 s) ----
    print("[V10 FLOWER] Rendering 7 complementary shots...")
    f1 = TMP_DIR / "F1_river_discover.mp4"
    f2 = TMP_DIR / "F2_worry_cu.mp4"
    f3 = TMP_DIR / "F3_flower_weak_cu.mp4"
    f4 = TMP_DIR / "F4_comfort_ltx1x.mp4"
    f5 = TMP_DIR / "F5_give_pollen.mp4"
    f6 = TMP_DIR / "F6_renaissance.mp4"
    f7 = TMP_DIR / "F7_happy_poetic.mp4"

    normalize_mkv_shot(V9_DIR / "pilots" / "tired_flower" / "_cache" / "S01.mkv", f1, 0.0, 3.30)
    normalize_mkv_shot(V9_DIR / "pilots" / "tired_flower" / "_cache" / "S03.mkv", f3, 0.0, 2.70)
    render_flower_f2_worry_cu(rig, tired, f2, 3.10)  # 3.30->6.40s
    normalize_ltx2_natural(LTX_DIR / "ltx2_tired_approach.mp4", f4, 0.0, 2.92)  # 9.10->12.02s
    render_flower_f5_give_pollen(rig, tired, dp_riv, water_m, f5, 5.08, speech_local_t=0.63)  # 12.02->17.10s (speech @12.65s)
    render_flower_f6_renaissance(rig, tired, awake, dp_riv, water_m, f6, 3.20)  # 17.10->20.30s
    normalize_mkv_shot(V9_DIR / "pilots" / "tired_flower" / "_cache" / "S07.mkv", f7, 0.0, 2.80)
    f7b = TMP_DIR / "F7b_hold.mp4"
    normalize_mkv_shot(V9_DIR / "pilots" / "tired_flower" / "_cache" / "S08.mkv", f7b, 0.0, 1.50)

    f_wav = TMP_DIR / "flower_v10_master_48k.wav"
    build_flower_v10_audio(f_wav, dur_s=24.60)
    f_sil = MASTERS_DIR / "Pilote_Fleur_Fatiguee_V10_Silent_1080p30.mp4"
    f_aud = MASTERS_DIR / "Pilote_Fleur_Fatiguee_V10_Cinema_1080p30.mp4"
    _concat_and_mux([f1, f2, f3, f4, f5, f6, f7, f7b], f_sil, f_wav, f_aud, "flower_v10")
    _save_7shot_strip(f_aud, [
        ("F1 Decouverte riviere", 0.00, 3.30),
        ("F2 Inquietude Lili CU", 3.30, 6.40),
        ("F3 Fleur affaiblie CU", 6.40, 9.10),
        ("F4 Reconfort LTX-2 1.0x", 9.10, 12.02),
        ("F5 Don pollen or chaud FR", 12.02, 17.10),
        ("F6 Renaissance progressive", 17.10, 20.30),
        ("F7 Reaction & conclusion", 20.30, 24.60),
    ], OUT_DIR / "pilote_fleur_fatiguee_v10_7plans_strip.jpg",
       "PILOTE FLEUR FATIGUEE V10 CINEMA — 7 PLANS COMPLEMENTAIRES (24.60 s, Zero Neon/Clip)")
    print(f"[DONE] {f_aud.name}")


if __name__ == "__main__":
    main()
