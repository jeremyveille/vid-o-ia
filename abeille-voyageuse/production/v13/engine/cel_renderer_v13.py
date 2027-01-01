#!/usr/bin/env python3
"""
cel_renderer_v13.py — Genuine Frame-by-Frame Traditional 2D Cel Ink-and-Paint Renderer (V13).

Draws every unique cel pose geometrically via SVG/Catmull-Rom/tapered G-pen ink strokes,
flat cel fills, and directional cel shadows (NEVER translating static PNG cutouts!):
  - Dynamic Lili cel rig (squash & stretch, multi-phase wing flaps + smear strokes,
    antennae & hat-flower follow-through, blink 2f/2f/3f, 8 French visemes,
    physical directional lantern lighting in S19)
  - S05/S06 interactive cel poppies (wind sway, >=12 px petal landing flex & takeoff rebound,
    talking poppy cel faces + lip-sync, falling pollen & basket fill 0->1)
  - S13 continuous frame-by-frame organic flower healing (wilted droop -> straightening stem ->
    unfurling leaves -> blooming bright pink petals, ZERO luminous fade/flash)
  - S19 starry night (hand-drawn twinkling stars, swaying night grass, firefly wake-up,
    real directional warm lantern illumination, full-canvas watercolor dream & lantern flight)
  - Parallel Playwright Chromium SVG->PNG rasterization (<=5 workers).
"""

from __future__ import annotations

import math
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

V13_DIR = Path(__file__).resolve().parents[1]
if str(V13_DIR) not in sys.path:
    sys.path.insert(0, str(V13_DIR))

from sheets.lili.cel_svg_core import (
    PALETTE,
    Point,
    SvgRasterizer,
    catmull_rom_path,
    cel_shape,
    ellipse_points,
    fmt,
    svg_wrap,
    tapered_bezier,
    tapered_polyline,
    var_ink_closed,
)
from sheets.lili.lili_cel_art import (
    _draw_arm,
    _draw_backpack,
    _draw_basket,
    _draw_brow,
    _draw_collar,
    _draw_eye,
    _draw_flower_5petal,
    _draw_leg,
    _draw_mouth,
    _draw_straw_hat,
)
from sheets.secondary.secondary_cel_art import _simple_face

from engine.animation_cadence_v13 import (
    HEIGHT,
    WIDTH,
    cel_blink_state,
    clamp,
    cubic_bezier_pt,
    cubic_bezier_tangent,
    ease_in_out_cubic,
    ease_out_cubic,
    impact_dip_curve,
    impact_squash_stretch,
    lerp,
    rebound_curve,
    smoothstep,
    smootherstep,
)

# ---------------------------------------------------------------------------
# Color Interpolation Helpers
# ---------------------------------------------------------------------------
def _hex_to_rgb(h: str) -> Tuple[int, int, int]:
    h = h.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def _rgb_to_hex(rgb: Tuple[float, float, float]) -> str:
    r = int(round(clamp(rgb[0], 0, 255)))
    g = int(round(clamp(rgb[1], 0, 255)))
    b = int(round(clamp(rgb[2], 0, 255)))
    return f"#{r:02X}{g:02X}{b:02X}"


def lerp_hex(c1: str, c2: str, t: float) -> str:
    t = clamp(t)
    r1, g1, b1 = _hex_to_rgb(c1)
    r2, g2, b2 = _hex_to_rgb(c2)
    return _rgb_to_hex((lerp(r1, r2, t), lerp(g1, g2, t), lerp(b1, b2, t)))


def _rot(pt: Point, cx: float, cy: float, deg: float) -> Point:
    r = math.radians(deg)
    c, s = math.cos(r), math.sin(r)
    dx, dy = pt[0] - cx, pt[1] - cy
    return (cx + dx * c - dy * s, cy + dx * s + dy * c)


# ---------------------------------------------------------------------------
# Dynamic Cel Lili Rig (Per-Frame Geometric Redrawing)
# ---------------------------------------------------------------------------
@dataclass
class LiliPose:
    x: float = 960.0
    y: float = 540.0
    scale: float = 1.0
    facing: str = "three_quarter_r"
    body_pitch_deg: float = 0.0
    head_pitch_deg: float = 0.0
    squash_x: float = 1.0
    squash_y: float = 1.0
    wing_u_deg: float = -18.0
    wing_l_deg: float = 10.0
    wing_scale_y: float = 1.0
    wing_smear: float = 0.0  # 0..1 translucent motion arc on fast On-1s beats
    ant_droop: float = 0.0
    ant_lag_deg: float = 0.0
    hat_lag_deg: float = 0.0
    arm_pose: str = "default"  # fly, brake, wonder_cheeks, heart, basket_hold, forage_reach, basket_pour, hold_lantern, read_map, sleep_curl
    action_t: float = 0.0      # sub-pose progress 0..1
    pollen_fill: float = 0.0   # 0..1 pollen mound inside basket
    lantern_swing_deg: float = 0.0
    blink: str = "open"        # open, half, closed
    look_dx: float = 0.0
    expression: str = "joie"
    viseme: str = "REST"
    is_speaking: bool = False
    light_mode: str = "day"    # day, night_lantern
    lantern_pos_local: Tuple[float, float] = (88.0, 48.0)
    winter_mode: bool = False  # S20_P03 snow ONLY


def _draw_dynamic_wings(
    cx: float,
    cy: float,
    u_rot: float,
    l_rot: float,
    scale_y: float,
    facing: str,
    flip_x: bool,
    smear: float = 0.0,
) -> str:
    parts: List[str] = []
    sx = -1.0 if flip_x else 1.0

    def single_wing(ox: float, oy: float, w_len: float, w_ht: float, rot: float, alpha: float) -> None:
        raw = [
            (0, 0),
            (-w_len * 0.35, -w_ht * 0.58),
            (-w_len * 0.85, -w_ht * 0.54),
            (-w_len * 1.04, -w_ht * 0.12),
            (-w_len * 0.92, w_ht * 0.34),
            (-w_len * 0.42, w_ht * 0.42),
            (-w_len * 0.08, w_ht * 0.18),
        ]
        pts = [_rot((ox + px * sx, oy + py * scale_y), ox, oy, rot * sx) for px, py in raw]
        parts.append(f'<path d="{catmull_rom_path(pts, closed=True)}" fill="{PALETTE["wing"]}" fill-opacity="{fmt(alpha)}"/>')
        band_raw = [
            (-w_len * 0.25, w_ht * 0.20),
            (-w_len * 0.88, w_ht * 0.28),
            (-w_len * 0.98, 0.0),
            (-w_len * 0.40, w_ht * 0.39),
        ]
        b_pts = [_rot((ox + px * sx, oy + py * scale_y), ox, oy, rot * sx) for px, py in band_raw]
        parts.append(f'<path d="{catmull_rom_path(b_pts, closed=True)}" fill="{PALETTE["wing_tint"]}" fill-opacity="0.46"/>')
        veins = [
            [(0, 0), (-w_len * 0.45, -w_ht * 0.18), (-w_len * 0.88, -w_ht * 0.16)],
            [(-w_len * 0.35, -w_ht * 0.14), (-w_len * 0.68, -w_ht * 0.38)],
            [(-w_len * 0.28, 0.0), (-w_len * 0.78, w_ht * 0.14)],
        ]
        for v in veins:
            v_pts = [_rot((ox + px * sx, oy + py * scale_y), ox, oy, rot * sx) for px, py in v]
            parts.append(tapered_polyline(v_pts, 1.5, 1.0, 0.35, color=PALETTE["wing_vein"], opacity=0.72))
        parts.append(var_ink_closed(pts, base_w=1.8, shadow_boost=0.65, color=PALETTE["ink_soft"]))

        # Traditional cel drybrush smear arc during rapid flight beats
        if smear > 0.15:
            arc_r = w_len * 0.86
            p_a = _rot((ox - arc_r * sx, oy - w_ht * 0.35), ox, oy, (rot - 16) * sx)
            p_b = _rot((ox - arc_r * sx, oy + w_ht * 0.25), ox, oy, (rot + 16) * sx)
            parts.append(
                f'<path d="M {fmt(p_a[0])},{fmt(p_a[1])} Q {fmt(ox - arc_r * 1.12 * sx)},{fmt(oy)} {fmt(p_b[0])},{fmt(p_b[1])}" '
                f'fill="none" stroke="{PALETTE["wing"]}" stroke-width="{fmt(5.0 * smear)}" stroke-linecap="round" opacity="{fmt(0.45 * smear)}"/>'
            )

    if facing in ("front", "back"):
        for side_sx in (-1.0, 1.0):
            sx = side_sx
            single_wing(cx - 26 * sx, cy - 18, 104, 66, u_rot, 0.74)
            single_wing(cx - 20 * sx, cy + 12, 74, 48, l_rot, 0.68)
    else:
        single_wing(cx - 12 * sx, cy - 28, 104, 64, u_rot - 10, 0.52)
        single_wing(cx - 22 * sx, cy - 18, 128, 80, u_rot, 0.78)
        single_wing(cx - 20 * sx, cy + 12, 90, 56, l_rot, 0.72)
    return "\n".join(parts)


def _draw_dynamic_eye(
    cx: float,
    cy: float,
    rx: float,
    ry: float,
    expression: str,
    blink: str,
    is_left_eye: bool,
    look_dx: float,
) -> str:
    ink = PALETTE["ink"]
    if blink == "closed" or expression in ("sleep", "serenite"):
        curve_dir = 4.5 if (expression == "sleep" or blink == "closed") else -5.0
        return tapered_bezier(
            (cx - rx * 0.95, cy + 2),
            (cx - rx * 0.35, cy + 2 + curve_dir),
            (cx + rx * 0.35, cy + 2 + curve_dir),
            (cx + rx * 0.95, cy + 2),
            0.8,
            2.7,
            0.8,
            color=ink,
        )
    if blink == "half":
        # Half-closed cel blink eyelid (opaque skin lid covering upper 60% of eye)
        base = _draw_eye(cx, cy, rx, ry * 0.55, expression="calme", is_left_eye=is_left_eye, look_dx=look_dx)
        lid = tapered_bezier(
            (cx - rx * 1.05, cy - 2),
            (cx - rx * 0.35, cy + 4),
            (cx + rx * 0.35, cy + 4),
            (cx + rx * 1.05, cy - 2),
            1.0,
            2.8,
            1.0,
            color=ink,
        )
        return base + "\n" + lid
    return _draw_eye(cx, cy, rx, ry, expression=expression, is_left_eye=is_left_eye, look_dx=look_dx)


def _draw_dynamic_basket(
    cx: float,
    cy: float,
    tilt_deg: float = 0.0,
    pollen_fill: float = 0.0,
    pour_t: float = 0.0,
    pouring: bool = False,
    uid: str = "bsk",
) -> Tuple[str, str]:
    defs: List[str] = []
    parts: List[str] = []
    parts.append(
        f'<path d="M {fmt(cx - 28)},{fmt(cy - 10)} C {fmt(cx - 26)},{fmt(cy - 44)} {fmt(cx + 26)},{fmt(cy - 44)} {fmt(cx + 28)},{fmt(cy - 10)}" '
        f'fill="none" stroke="{PALETTE["ink"]}" stroke-width="7.0" stroke-linecap="round"/>'
        f'<path d="M {fmt(cx - 28)},{fmt(cy - 10)} C {fmt(cx - 26)},{fmt(cy - 44)} {fmt(cx + 26)},{fmt(cy - 44)} {fmt(cx + 28)},{fmt(cy - 10)}" '
        f'fill="none" stroke="{PALETTE["basket"]}" stroke-width="4.2" stroke-linecap="round"/>'
    )
    if pollen_fill > 0.04:
        h_mound = 16.0 * clamp(pollen_fill)
        pol_pts = [
            (cx - 26, cy - 8),
            (cx - 16, cy - 8 - h_mound * 0.85),
            (cx, cy - 8 - h_mound),
            (cx + 16, cy - 8 - h_mound * 0.85),
            (cx + 26, cy - 8),
        ]
        parts.append(f'<path d="{catmull_rom_path(pol_pts)}" fill="{PALETTE["pollen"]}" stroke="{PALETTE["ink"]}" stroke-width="1.6"/>')
        if pollen_fill > 0.35:
            for px, py, pr in [(-11, -12, 3.0), (0, -14, 3.5), (10, -12, 3.0)]:
                parts.append(f'<circle cx="{fmt(cx + px)}" cy="{fmt(cy + py - h_mound * 0.25)}" r="{pr}" fill="{PALETTE["pollen_shadow"]}" opacity="0.75"/>')

    b_pts = [(cx - 32, cy - 10), (cx + 32, cy - 10), (cx + 24, cy + 28), (cx, cy + 33), (cx - 24, cy + 28)]
    sh = f'<path d="M {fmt(cx - 32)},{fmt(cy + 10)} L {fmt(cx + 32)},{fmt(cy + 10)} L {fmt(cx + 32)},{fmt(cy + 36)} L {fmt(cx - 32)},{fmt(cy + 36)} Z" fill="{PALETTE["basket_shadow"]}" opacity="0.65"/>'
    weave = [
        f'<path d="M {fmt(cx - 30)},{fmt(wy)} Q {fmt(cx)},{fmt(wy + 5)} {fmt(cx + 30)},{fmt(wy)}" fill="none" stroke="{PALETTE["ink_soft"]}" stroke-width="1.2" opacity="0.65"/>'
        for wy in (cy - 1, cy + 9, cy + 19)
    ]
    d1, b1 = cel_shape(f"{uid}_body", b_pts, PALETTE["basket"], shadow_svg=sh, extra_inside_svg="\n".join(weave), base_w=2.1, shadow_boost=1.0)
    defs.append(d1)
    parts.append(b1)
    parts.append(f'<rect x="{fmt(cx - 34)}" y="{fmt(cy - 14)}" width="68" height="8" rx="4" fill="{PALETTE["straw_highlight"]}" stroke="{PALETTE["ink"]}" stroke-width="1.8"/>')

    out_g = f'<g transform="rotate({fmt(tilt_deg)} {fmt(cx)} {fmt(cy)})">\n' + "\n".join(parts) + "\n</g>"
    if pouring:
        # Falling pollen grains animated smoothly by pour_t
        for gi in range(11):
            phase = (pour_t * 1.9 + gi * 0.13) % 1.0
            gx = cx + 26 + 38 * phase + math.sin(gi * 2.1 + pour_t * 8.0) * 6.0
            gy = cy + 16 + 105 * (phase ** 1.35)
            gr = 2.6 + (gi % 3) * 0.85
            op = 1.0 - max(0.0, (phase - 0.75) / 0.25)
            out_g += f'\n<circle cx="{fmt(gx)}" cy="{fmt(gy)}" r="{fmt(gr)}" fill="{PALETTE["pollen"]}" stroke="{PALETTE["ink_soft"]}" stroke-width="1.1" opacity="{fmt(op)}"/>'
    return "\n".join(defs), out_g


def _draw_dynamic_lantern(cx: float, cy: float, swing_deg: float = 0.0, lit: float = 1.0) -> str:
    """Brass lantern swinging physically around handle pivot at (cx, cy - 34)."""
    ink = PALETTE["ink"]
    piv_x, piv_y = cx, cy - 34
    glow_col = lerp_hex("#6E655A", PALETTE["lantern_glow"], lit)
    core_col = lerp_hex("#998E7A", PALETTE["lantern_core"], lit)
    parts = [
        f'<path d="M {fmt(cx - 14)},{fmt(cy - 24)} C {fmt(cx - 16)},{fmt(cy - 44)} {fmt(cx + 16)},{fmt(cy - 44)} {fmt(cx + 14)},{fmt(cy - 24)}" fill="none" stroke="{ink}" stroke-width="3.2"/>',
        f'<path d="M {fmt(cx - 17)},{fmt(cy - 10)} L {fmt(cx + 17)},{fmt(cy - 10)} L {fmt(cx + 21)},{fmt(cy + 18)} L {fmt(cx + 14)},{fmt(cy + 34)} L {fmt(cx - 14)},{fmt(cy + 34)} L {fmt(cx - 21)},{fmt(cy + 18)} Z" fill="{glow_col}" fill-opacity="0.90" stroke="{ink}" stroke-width="1.9"/>',
    ]
    if lit > 0.1:
        parts.append(
            f'<path d="M {fmt(cx)},{fmt(cy - 2)} C {fmt(cx + 8)},{fmt(cy + 10)} {fmt(cx + 6)},{fmt(cy + 26)} {fmt(cx)},{fmt(cy + 26)} C {fmt(cx - 6)},{fmt(cy + 26)} {fmt(cx - 8)},{fmt(cy + 10)} {fmt(cx)},{fmt(cy - 2)} Z" fill="{core_col}" opacity="{fmt(lit)}"/>'
        )
    parts.extend([
        f'<path d="M {fmt(cx - 22)},{fmt(cy - 10)} C {fmt(cx - 28)},{fmt(cy + 8)} {fmt(cx - 24)},{fmt(cy + 28)} {fmt(cx - 18)},{fmt(cy + 36)}" fill="none" stroke="{ink}" stroke-width="2.4"/>',
        f'<path d="M {fmt(cx + 22)},{fmt(cy - 10)} C {fmt(cx + 28)},{fmt(cy + 8)} {fmt(cx + 24)},{fmt(cy + 28)} {fmt(cx + 18)},{fmt(cy + 36)}" fill="none" stroke="{ink}" stroke-width="2.4"/>',
        f'<path d="M {fmt(cx - 22)},{fmt(cy - 10)} L {fmt(cx - 11)},{fmt(cy - 24)} L {fmt(cx + 11)},{fmt(cy - 24)} L {fmt(cx + 22)},{fmt(cy - 10)} Z" fill="{PALETTE["brass"]}" stroke="{ink}" stroke-width="2.0" stroke-linejoin="round"/>',
        f'<path d="M {fmt(cx - 20)},{fmt(cy + 35)} L {fmt(cx + 20)},{fmt(cy + 35)} L {fmt(cx + 24)},{fmt(cy + 44)} L {fmt(cx - 24)},{fmt(cy + 44)} Z" fill="{PALETTE["brass_shadow"]}" stroke="{ink}" stroke-width="2.0" stroke-linejoin="round"/>',
    ])
    return f'<g transform="rotate({fmt(swing_deg)} {fmt(piv_x)} {fmt(piv_y)})">\n' + "\n".join(parts) + "\n</g>"


def render_lili_dynamic_fragment(p: LiliPose, uid: str = "lili") -> Tuple[str, str]:
    """
    Generate a complete, freshly drawn cel Lili SVG `<g>` placed at `(p.x, p.y)` at `p.scale`.
    Local anchor (264, 214) is head center, (264, 332) is body center.
    """
    defs: List[str] = []
    layers: List[str] = []
    sx = -1.0 if p.facing in ("three_quarter_l", "profile_l") else 1.0
    show_eyes = (p.facing != "back")
    hx, hy = 264.0, 214.0
    if p.facing in ("front", "back"):
        hx = 260.0
    elif p.facing in ("three_quarter_l", "profile_l"):
        hx = 256.0
    bx = hx - 22.0 * sx if p.facing not in ("front", "back") else hx
    by = hy + 118.0

    wing_flip = (p.facing in ("three_quarter_l", "profile_l"))
    wing_ax = bx - 8 * sx if p.facing not in ("front", "back") else bx
    layers.append(
        _draw_dynamic_wings(
            wing_ax,
            by - 28,
            u_rot=p.wing_u_deg,
            l_rot=p.wing_l_deg,
            scale_y=p.wing_scale_y,
            facing=p.facing,
            flip_x=wing_flip,
            smear=p.wing_smear,
        )
    )

    # Far arm
    if p.facing not in ("front", "back") and p.arm_pose != "sleep_curl":
        far_elbow = (bx + 56 * sx, by - 18)
        if p.arm_pose == "fly":
            far_hand = (bx + 72 * sx, by - 34)
        elif p.arm_pose == "brake":
            far_hand = (bx + 84 * sx, by - 44)
        elif p.arm_pose == "stretch":
            far_elbow = (bx + 84 * sx, by - 54)
            far_hand = (bx + 116 * sx, hy - 38)
        elif p.arm_pose == "wave":
            wv = math.sin(p.action_t * 14.0) * 14.0
            far_elbow = (bx + 94 * sx, by - 36)
            far_hand = (bx + 128 * sx + wv * 0.65, by - 72)
        elif p.arm_pose == "wonder_cheeks":
            far_hand = (bx + 54 * sx, hy + 28)
        elif p.arm_pose == "forage_reach":
            reach = math.sin(p.action_t * math.pi)
            far_hand = (bx + (68 + 26 * reach) * sx, by - 8 + 18 * reach)
        elif p.arm_pose == "hold_lantern":
            far_elbow = (bx + 66 * sx, by - 6)
            far_hand = (bx + 88 * sx, by + 12)
        elif p.arm_pose == "read_map":
            far_hand = (bx + 78 * sx, by - 8)
        else:
            far_hand = (bx + 62 * sx, by - 12)
        layers.append(_draw_arm((bx + 36 * sx, by - 26), far_elbow, far_hand, w=13.5))

    if p.facing != "back":
        bp_d, bp_s = _draw_backpack(bx, by - 8, facing=p.facing, flip_x=wing_flip)
        defs.append(bp_d)
        layers.append(bp_s)

    # Legs (articulated per pose)
    if p.arm_pose == "sleep_curl":
        layers.append(_draw_leg((bx - 22, by + 56), (bx - 24, by + 76), -1.0))
        layers.append(_draw_leg((bx + 18, by + 56), (bx + 26, by + 76), 1.0))
    elif p.arm_pose == "brake":
        # Legs kicked forward to brace landing on petal
        layers.append(_draw_leg((bx - 16, by + 58), (bx + 6 * sx, by + 94), sx))
        layers.append(_draw_leg((bx + 14, by + 58), (bx + 34 * sx, by + 90), sx))
    else:
        layers.append(_draw_leg((bx - 18, by + 54), (bx - 24, by + 84), sx))
        layers.append(_draw_leg((bx + 12, by + 56), (bx + 8, by + 88), sx))

    # Abdomen with squash & stretch
    ab_rx = (72.0 if p.facing not in ("front", "back") else 68.0) * p.squash_x
    ab_ry = 76.0 * p.squash_y
    ab_pts = ellipse_points(bx, by + 4, ab_rx, ab_ry, n=18, rot_deg=-8 * sx if p.facing not in ("front", "back") else 0.0)
    sh_col = "#302847" if p.light_mode == "night_lantern" else PALETTE["velvet_shadow"]
    stripe_svg = [
        f'<path d="M {fmt(bx - 105)},{fmt(by - 92)} L {fmt(bx + 105)},{fmt(by - 92)} L {fmt(bx + 105)},{fmt(by - 20)} Q {fmt(bx)},{fmt(by - 6)} {fmt(bx - 105)},{fmt(by - 20)} Z" fill="{PALETTE["velvet_brown"]}"/>',
        f'<path d="M {fmt(bx - 105)},{fmt(by + 12)} Q {fmt(bx)},{fmt(by + 28)} {fmt(bx + 105)},{fmt(by + 12)} L {fmt(bx + 105)},{fmt(by + 44)} Q {fmt(bx)},{fmt(by + 60)} {fmt(bx - 105)},{fmt(by + 44)} Z" fill="{PALETTE["velvet_brown"]}"/>',
        f'<path d="M {fmt(bx - 105)},{fmt(by + 64)} Q {fmt(bx)},{fmt(by + 74)} {fmt(bx + 105)},{fmt(by + 64)} L {fmt(bx + 105)},{fmt(by + 105)} L {fmt(bx - 105)},{fmt(by + 105)} Z" fill="{PALETTE["velvet_brown"]}"/>',
        f'<path d="M {fmt(bx - 105)},{fmt(by - 80)} C {fmt(bx - 25)},{fmt(by - 20)} {fmt(bx - 20)},{fmt(by + 60)} {fmt(bx + 90)},{fmt(by + 68)} L {fmt(bx + 90)},{fmt(by + 105)} L {fmt(bx - 105)},{fmt(by + 105)} Z" fill="{sh_col}" opacity="0.32"/>',
    ]
    if p.light_mode == "night_lantern":
        # Warm directional rim highlight from lantern side (+sx)
        stripe_svg.append(
            f'<ellipse cx="{fmt(bx + 52 * sx)}" cy="{fmt(by + 6)}" rx="36" ry="58" fill="{PALETTE["lantern_glow"]}" opacity="0.28"/>'
        )
    if p.facing in ("front", "three_quarter_r", "three_quarter_l"):
        stripe_svg.append(
            f'<path d="M {fmt(bx - 42 * sx)},{fmt(by - 58)} Q {fmt(bx - 6 * sx)},{fmt(by - 8)} {fmt(bx - 48 * sx)},{fmt(by + 40)}" fill="none" stroke="{PALETTE["ink"]}" stroke-width="9.5" stroke-linecap="round"/>'
            f'<path d="M {fmt(bx - 42 * sx)},{fmt(by - 58)} Q {fmt(bx - 6 * sx)},{fmt(by - 8)} {fmt(bx - 48 * sx)},{fmt(by + 40)}" fill="none" stroke="{PALETTE["leather"]}" stroke-width="6.0" stroke-linecap="round"/>'
        )

    ab_d, ab_s = cel_shape(f"{uid}_ab", ab_pts, PALETTE["honey"], extra_inside_svg="\n".join(stripe_svg), base_w=2.4, shadow_boost=1.3)
    defs.append(ab_d)
    layers.append(ab_s)

    if p.facing == "back":
        bp_d, bp_s = _draw_backpack(bx, by - 4, facing="back")
        defs.append(bp_d)
        layers.append(bp_s)

    if p.winter_mode:
        scarf_pts = [(hx - 64, hy + 56), (hx + 64, hy + 56), (hx + 70, hy + 78), (hx, hy + 88), (hx - 70, hy + 78)]
        sc_d, sc_b = cel_shape(f"{uid}_scarf", scarf_pts, PALETTE["winter_blue"], base_w=2.1, shadow_boost=1.0)
        defs.append(sc_d)
        layers.append(sc_b)
        tail_pts = [(hx - 36, hy + 74), (hx - 14, hy + 74), (hx - 18, hy + 114), (hx - 40, hy + 110)]
        t_d, t_b = cel_shape(f"{uid}_sc_tail", tail_pts, PALETTE["winter_blue_light"], base_w=2.0, shadow_boost=0.8)
        defs.append(t_d)
        layers.append(t_b)
    else:
        col_d, col_s = _draw_collar(hx - 4 * sx if p.facing not in ("front", "back") else hx, hy + 68, width_scale=0.98 * p.squash_x, uid=uid)
        defs.append(col_d)
        layers.append(col_s)

    # Head
    head_rx = (88.0 if p.facing in ("front", "back") else (84.0 if p.facing in ("three_quarter_r", "three_quarter_l") else 78.0)) * (1.0 + 0.35 * (p.squash_x - 1.0))
    head_ry = 77.0 * (1.0 + 0.35 * (p.squash_y - 1.0))
    head_pts = [
        (hx, hy - head_ry),
        (hx + head_rx * 0.68, hy - head_ry * 0.72),
        (hx + head_rx * 0.98, hy - head_ry * 0.08),
        (hx + head_rx * 1.02, hy + head_ry * 0.36),
        (hx + head_rx * 0.72, hy + head_ry * 0.84),
        (hx, hy + head_ry * 0.98),
        (hx - head_rx * 0.72, hy + head_ry * 0.84),
        (hx - head_rx * 1.02, hy + head_ry * 0.36),
        (hx - head_rx * 0.98, hy - head_ry * 0.08),
        (hx - head_rx * 0.68, hy - head_ry * 0.72),
    ]
    head_inside: List[str] = []
    if p.facing == "back":
        head_base_fill = PALETTE["velvet_brown"]
        head_inside.append(
            f'<path d="M {fmt(hx - 95)},{fmt(hy + 15)} Q {fmt(hx)},{fmt(hy + 40)} {fmt(hx + 95)},{fmt(hy + 15)} L {fmt(hx + 95)},{fmt(hy + 90)} L {fmt(hx - 95)},{fmt(hy + 90)} Z" fill="{PALETTE["velvet_shadow"]}" opacity="0.45"/>'
        )
        if p.light_mode == "night_lantern":
            head_inside.append(f'<ellipse cx="{fmt(hx + 58)}" cy="{fmt(hy + 10)}" rx="32" ry="52" fill="{PALETTE["lantern_glow"]}" opacity="0.22"/>')
    else:
        head_base_fill = PALETTE["honey"]
        if p.facing in ("three_quarter_r", "profile_r"):
            shift_back = -head_rx * (0.34 if p.facing == "three_quarter_r" else 0.08)
            head_inside.append(
                f'<path d="M {fmt(hx - 110)},{fmt(hy - 95)} L {fmt(hx + shift_back + 12)},{fmt(hy - 95)} '
                f'C {fmt(hx + shift_back - 36)},{fmt(hy - 32)} {fmt(hx + shift_back - 34)},{fmt(hy + 28)} {fmt(hx + shift_back + 14)},{fmt(hy + 95)} '
                f'L {fmt(hx - 110)},{fmt(hy + 95)} Z" fill="{PALETTE["velvet_brown"]}"/>'
            )
        elif p.facing in ("three_quarter_l", "profile_l"):
            shift_back = head_rx * (0.34 if p.facing == "three_quarter_l" else 0.08)
            head_inside.append(
                f'<path d="M {fmt(hx + 110)},{fmt(hy - 95)} L {fmt(hx + shift_back - 12)},{fmt(hy - 95)} '
                f'C {fmt(hx + shift_back + 36)},{fmt(hy - 32)} {fmt(hx + shift_back + 34)},{fmt(hy + 28)} {fmt(hx + shift_back - 14)},{fmt(hy + 95)} '
                f'L {fmt(hx + 110)},{fmt(hy + 95)} Z" fill="{PALETTE["velvet_brown"]}"/>'
            )
        # Hat-brim shadow
        head_inside.append(
            f'<path d="M {fmt(hx - 100)},{fmt(hy - 90)} L {fmt(hx + 100)},{fmt(hy - 90)} L {fmt(hx + 100)},{fmt(hy - 26)} '
            f'Q {fmt(hx)},{fmt(hy - 42)} {fmt(hx - 100)},{fmt(hy - 26)} Z" fill="{PALETTE["honey_shadow"]}" opacity="0.80"/>'
        )
        if p.light_mode == "night_lantern":
            # Night mode: curved cel shadow crescent on back/far side of head, warm lantern crescent on lantern-facing side
            head_inside.append(
                f'<path d="M {fmt(hx - 105)},{fmt(hy - 95)} L {fmt(hx - 4 * sx)},{fmt(hy - 95)} '
                f'C {fmt(hx - 28 * sx)},{fmt(hy - 25)} {fmt(hx - 28 * sx)},{fmt(hy + 25)} {fmt(hx - 6 * sx)},{fmt(hy + 95)} '
                f'L {fmt(hx - 105)},{fmt(hy + 95)} Z" fill="#463E62" opacity="0.42"/>'
            )
            head_inside.append(
                f'<ellipse cx="{fmt(hx + 52 * sx)}" cy="{fmt(hy + 24)}" rx="44" ry="52" fill="{PALETTE["lantern_glow"]}" opacity="0.34"/>'
            )
        else:
            head_inside.append(
                f'<path d="M {fmt(hx - 75)},{fmt(hy + 55)} Q {fmt(hx + 10)},{fmt(hy + 74)} {fmt(hx + 85)},{fmt(hy + 15)} '
                f'L {fmt(hx + 95)},{fmt(hy + 95)} L {fmt(hx - 95)},{fmt(hy + 95)} Z" fill="{PALETTE["honey_shadow"]}" opacity="0.50"/>'
            )

    h_d, h_s = cel_shape(f"{uid}_head", head_pts, head_base_fill, extra_inside_svg="\n".join(head_inside), base_w=2.4, shadow_boost=1.3)
    defs.append(h_d)

    face_parts: List[str] = [h_s]
    if show_eyes:
        look_dx = p.look_dx + (2.5 * sx if p.facing != "front" else 0.0)
        if p.facing == "front":
            e1x, e2x = hx - 34, hx + 34
            e1r, e2r = (14.5, 18.0), (14.5, 18.0)
            mx, my = hx, hy + 38
            ch_l, ch_r = (hx - 50, hy + 30), (hx + 50, hy + 30)
            b1, b2 = (e1x - 2, hy - 32), (e2x + 2, hy - 32)
        elif p.facing in ("three_quarter_r", "three_quarter_l"):
            e_near_x = hx + 38 * sx
            e_far_x = hx - 12 * sx
            e1x, e2x = (e_far_x, e_near_x) if sx > 0 else (e_near_x, e_far_x)
            e1r = (11.5, 17.5) if sx > 0 else (15.0, 18.5)
            e2r = (15.0, 18.5) if sx > 0 else (11.5, 17.5)
            mx, my = hx + 18 * sx, hy + 36
            ch_l = (hx - 24 * sx, hy + 30)
            ch_r = (hx + 56 * sx, hy + 28)
            b1, b2 = (e1x, hy - 32), (e2x, hy - 32)
        else:
            ex = hx + 46 * sx
            e1x, e2x = ex, None
            e1r = (10.5, 17.5)
            mx, my = hx + 62 * sx, hy + 36
            ch_l, ch_r = (hx + 28 * sx, hy + 28), None
            b1, b2 = (ex - 2 * sx, hy - 32), None

        for ch_pt in (ch_l, ch_r):
            if ch_pt is None:
                continue
            cx_c, cy_c = ch_pt
            face_parts.append(f'<ellipse cx="{fmt(cx_c)}" cy="{fmt(cy_c)}" rx="15" ry="9.5" fill="{PALETTE["blush"]}" opacity="0.65"/>')
            for tk in (-5, 0, 5):
                face_parts.append(
                    f'<line x1="{fmt(cx_c + tk - 2)}" y1="{fmt(cy_c + 2)}" x2="{fmt(cx_c + tk + 1)}" y2="{fmt(cy_c - 3)}" stroke="{PALETTE["pink_flower_shadow"]}" stroke-width="1.2" stroke-linecap="round" opacity="0.8"/>'
                )

        face_parts.append(_draw_dynamic_eye(e1x, hy + 6, e1r[0], e1r[1], p.expression, p.blink, True, look_dx))
        face_parts.append(_draw_brow(b1[0], b1[1], 10.5, expression=p.expression, is_left=True))
        if e2x is not None:
            face_parts.append(_draw_dynamic_eye(e2x, hy + 6, e2r[0], e2r[1], p.expression, p.blink, False, look_dx))
        if b2 is not None:
            face_parts.append(_draw_brow(b2[0], b2[1], 10.5, expression=p.expression, is_left=False))

        mouth_vis = p.viseme if p.is_speaking else ("EXPR" if p.expression in ("emerveillement", "fou_rire", "tristesse", "inquietude") else "REST")
        face_parts.append(_draw_mouth(mx, my, viseme=mouth_vis, expression=p.expression, sx=sx))

    # Straw Hat (or S20_P03 winter wool bonnet ONLY) with antennae droop & lag
    hat_d, hat_s = _draw_straw_hat(
        hx,
        hy - 14,
        facing=p.facing,
        tilt_deg=p.hat_lag_deg,
        hat_scale=1.0,
        uid=uid,
        show_antennae=True,
        antenna_droop=p.ant_droop,
        winter_mode=p.winter_mode,
    )
    defs.append(hat_d)
    face_parts.append(hat_s)

    head_grp = f'<g transform="rotate({fmt(p.head_pitch_deg)} {fmt(hx)} {fmt(hy + 40)})">\n' + "\n".join(face_parts) + "\n</g>"
    layers.append(head_grp)

    # Near Arm & Context Props
    if p.facing == "back":
        if p.arm_pose == "hold_lantern":
            layers.append(_draw_dynamic_lantern(bx + 78, by + 34, swing_deg=p.lantern_swing_deg, lit=1.0))
            layers.append(_draw_arm((bx + 50, by - 22), (bx + 70, by - 10), (bx + 78, by), w=13.5))
            layers.append(f'<ellipse cx="{fmt(bx + 78)}" cy="{fmt(by - 1)}" rx="8.5" ry="6.5" fill="{PALETTE["velvet_brown"]}" stroke="{PALETTE["ink"]}" stroke-width="1.6"/>')
            layers.append(_draw_arm((bx - 52, by - 22), (bx - 68, by - 6), (bx - 62, by + 16), w=14))
        else:
            layers.append(_draw_arm((bx - 52, by - 22), (bx - 68, by - 6), (bx - 62, by + 16), w=14))
            layers.append(_draw_arm((bx + 52, by - 22), (bx + 68, by - 6), (bx + 62, by + 16), w=14))
    elif p.facing == "front":
        if p.arm_pose == "laugh_belly":
            layers.append(_draw_arm((bx - 52, by - 22), (bx - 42, by + 6), (bx - 16, by + 18), w=14))
            layers.append(_draw_arm((bx + 52, by - 22), (bx + 42, by + 6), (bx + 16, by + 18), w=14))
        elif p.arm_pose == "wave":
            wv = math.sin(p.action_t * 14.0) * 16.0
            layers.append(_draw_arm((bx - 54, by - 22), (bx - 76, by - 2), (bx - 80, by + 18), w=14))
            layers.append(_draw_arm((bx + 54, by - 22), (bx + 88, by - 50), (bx + 108 + wv, by - 86), w=14))
        elif p.arm_pose == "stretch":
            layers.append(_draw_arm((bx - 54, by - 22), (bx - 92, by - 54), (bx - 114, hy - 36), w=14))
            layers.append(_draw_arm((bx + 54, by - 22), (bx + 92, by - 54), (bx + 114, hy - 36), w=14))
        elif p.arm_pose == "adjust_hat":
            layers.append(_draw_arm((bx - 54, by - 22), (bx - 76, by - 2), (bx - 82, by + 18), w=14))
            layers.append(_draw_arm((bx + 54, by - 22), (bx + 102, hy + 22), (bx + 98, hy - 22), w=13.5))
        elif p.arm_pose == "read_map":
            mx_c, my_c = bx, by + 12
            map_pts = [(mx_c - 38, my_c - 24), (mx_c, my_c - 18), (mx_c + 38, my_c - 24), (mx_c + 36, my_c + 24), (mx_c, my_c + 28), (mx_c - 38, my_c + 24)]
            m_d, m_s = cel_shape(f"{uid}_fmap", map_pts, PALETTE["map_paper"], base_w=1.8, shadow_boost=0.8)
            defs.append(m_d)
            layers.append(m_s)
            layers.append(_draw_arm((bx - 52, by - 22), (bx - 60, by - 4), (mx_c - 34, my_c + 4), w=13.5))
            layers.append(_draw_arm((bx + 52, by - 22), (bx + 60, by - 4), (mx_c + 34, my_c + 4), w=13.5))
        else:
            layers.append(_draw_arm((bx - 54, by - 22), (bx - 76, by - 2), (bx - 82, by + 18), w=14))
            layers.append(_draw_arm((bx + 54, by - 22), (bx + 76, by - 2), (bx + 82, by + 18), w=14))
    else:
        if p.arm_pose == "fly":
            layers.append(_draw_arm((bx - 16 * sx, by - 20), (bx - 42 * sx, by - 8), (bx - 64 * sx, by - 14), w=14))
        elif p.arm_pose == "brake":
            layers.append(_draw_arm((bx - 14 * sx, by - 20), (bx - 48 * sx, by - 28), (bx - 74 * sx, by - 44), w=14))
        elif p.arm_pose == "stretch":
            layers.append(_draw_arm((bx - 22 * sx, by - 20), (bx - 64 * sx, by - 52), (bx - 92 * sx, hy - 38), w=13.5))
        elif p.arm_pose == "adjust_hat":
            layers.append(_draw_arm((bx - 22 * sx, by - 18), (bx - 78 * sx, hy + 24), (bx - 84 * sx, hy - 22), w=13.5))
        elif p.arm_pose == "wave":
            # Far arm waves high clear of head; near arm rests naturally at torso side (NEVER crosses face!)
            layers.append(_draw_arm((bx - 14 * sx, by - 18), (bx - 28 * sx, by + 2), (bx - 20 * sx, by + 24), w=13.5))
        elif p.arm_pose == "hug":
            layers.append(_draw_arm((bx - 12 * sx, by - 18), (bx + 30 * sx, by - 14), (bx + 74 * sx, by - 10), w=14))
        elif p.arm_pose == "honey_pot":
            px_c, py_c = bx + 48 * sx, by + 18
            pot_pts = [(px_c - 20, py_c - 14), (px_c + 20, py_c - 14), (px_c + 28, py_c + 10), (px_c + 20, py_c + 30), (px_c - 20, py_c + 30), (px_c - 28, py_c + 10)]
            p_d, p_s = cel_shape(f"{uid}_pot", pot_pts, PALETTE["honey_liquid"], shadow_svg=f'<path d="M {fmt(px_c)},{fmt(py_c - 16)} L {fmt(px_c + 30)},{fmt(py_c - 16)} L {fmt(px_c + 30)},{fmt(py_c + 32)} L {fmt(px_c)},{fmt(py_c + 32)} Z" fill="{PALETTE["honey_shadow"]}" opacity="0.6"/>', base_w=2.0, shadow_boost=0.9)
            defs.append(p_d)
            layers.append(p_s)
            layers.append(f'<ellipse cx="{fmt(px_c)}" cy="{fmt(py_c - 14)}" rx="21" ry="6" fill="{PALETTE["straw_highlight"]}" stroke="{PALETTE["ink"]}" stroke-width="1.8"/>')
            layers.append(_draw_arm((bx - 12 * sx, by - 16), (bx + 8 * sx, by + 6), (px_c - 18 * sx, py_c + 6), w=13.5))
        elif p.arm_pose == "white_beacon":
            fx, fy = bx + 84 * sx, by - 22
            layers.append(f'<circle cx="{fmt(fx)}" cy="{fmt(fy)}" r="34" fill="{PALETTE["lantern_core"]}" opacity="0.28"/>')
            layers.append(tapered_polyline([(bx + 42 * sx, by + 12), (fx, fy + 6)], 5.0, 4.0, 3.0, color=PALETTE["leaf"]))
            for k in range(5):
                ang = math.radians(-90 + k * 72)
                p_pts = ellipse_points(fx + math.cos(ang) * 14, fy + math.sin(ang) * 14, 12, 8, n=10, rot_deg=-90 + k * 72)
                layers.append(f'<path d="{catmull_rom_path(p_pts)}" fill="{PALETTE["daisy_white"]}" stroke="{PALETTE["ink"]}" stroke-width="1.5"/>')
            layers.append(f'<circle cx="{fmt(fx)}" cy="{fmt(fy)}" r="7" fill="{PALETTE["pollen"]}" stroke="{PALETTE["ink"]}" stroke-width="1.4"/>')
            layers.append(_draw_arm((bx - 12 * sx, by - 18), (bx + 22 * sx, by - 6), (bx + 54 * sx, by + 4), w=13.5))
        elif p.arm_pose == "wonder_cheeks":
            layers.append(_draw_arm((bx - 14 * sx, by - 18), (bx - 26 * sx, by - 36), (bx - 18 * sx, hy + 52), w=13.0))
        elif p.arm_pose == "heart":
            layers.append(_draw_arm((bx - 12 * sx, by - 18), (bx + 10 * sx, by - 14), (bx + 26 * sx, by - 22), w=13.5))
        elif p.arm_pose == "basket_hold":
            b_d, b_s = _draw_dynamic_basket(bx + 26 * sx, by + 56, tilt_deg=0, pollen_fill=p.pollen_fill, uid=f"{uid}_bh")
            defs.append(b_d)
            layers.append(b_s)
            layers.append(_draw_arm((bx - 12 * sx, by - 18), (bx + 6 * sx, by + 2), (bx + 24 * sx, by + 18), w=14))
        elif p.arm_pose == "forage_reach":
            b_d, b_s = _draw_dynamic_basket(bx + 14 * sx, by + 58, tilt_deg=-8 * sx, pollen_fill=p.pollen_fill, uid=f"{uid}_bf")
            defs.append(b_d)
            layers.append(b_s)
            layers.append(_draw_arm((bx - 12 * sx, by - 18), (bx - 2 * sx, by + 4), (bx + 14 * sx, by + 20), w=14))
            reach = math.sin(p.action_t * math.pi)
            layers.append(f'<circle cx="{fmt(bx + (72 + 26 * reach) * sx)}" cy="{fmt(by - 6 + 18 * reach)}" r="6" fill="{PALETTE["pollen"]}" stroke="{PALETTE["ink_soft"]}" stroke-width="1.2"/>')
        elif p.arm_pose == "basket_pour":
            tilt_pour = lerp(8.0, 52.0, smoothstep(clamp(p.action_t * 2.2))) * sx
            b_d, b_s = _draw_dynamic_basket(
                bx + 54 * sx,
                by + 24,
                tilt_deg=tilt_pour,
                pollen_fill=max(0.2, 1.0 - p.action_t * 0.6),
                pour_t=p.action_t,
                pouring=(p.action_t > 0.12),
                uid=f"{uid}_bp",
            )
            defs.append(b_d)
            layers.append(b_s)
            layers.append(_draw_arm((bx - 12 * sx, by - 18), (bx + 12 * sx, by - 10), (bx + 36 * sx, by - 8), w=14))
        elif p.arm_pose == "hold_lantern":
            # Far arm extends to (bx + 88*sx, by + 12) directly gripping handle pivot; near arm rests naturally
            layers.append(_draw_dynamic_lantern(bx + 88 * sx, by + 46, swing_deg=p.lantern_swing_deg, lit=1.0))
            layers.append(f'<ellipse cx="{fmt(bx + 88 * sx)}" cy="{fmt(by + 11)}" rx="9" ry="7" fill="{PALETTE["velvet_brown"]}" stroke="{PALETTE["ink"]}" stroke-width="1.7"/>')
            layers.append(_draw_arm((bx - 12 * sx, by - 18), (bx - 24 * sx, by + 4), (bx - 14 * sx, by + 22), w=13.5))
        elif p.arm_pose == "read_map":
            mx_c, my_c = bx + 52 * sx, by + 8
            map_pts = [(mx_c - 38, my_c - 26), (mx_c, my_c - 20), (mx_c + 38, my_c - 28), (mx_c + 36, my_c + 24), (mx_c, my_c + 30), (mx_c - 40, my_c + 22)]
            m_d, m_s = cel_shape(
                f"{uid}_map",
                map_pts,
                PALETTE["map_paper"],
                extra_inside_svg=(
                    f'<line x1="{fmt(mx_c)}" y1="{fmt(my_c - 18)}" x2="{fmt(mx_c)}" y2="{fmt(my_c + 26)}" stroke="{PALETTE["map_shadow"]}" stroke-width="1.8"/>'
                    f'<path d="M {fmt(mx_c - 24)},{fmt(my_c + 10)} Q {fmt(mx_c - 6)},{fmt(my_c - 6)} {fmt(mx_c + 20)},{fmt(my_c - 8)}" fill="none" stroke="{PALETTE["poppy_red"]}" stroke-width="1.8" stroke-dasharray="4 3"/>'
                ),
                base_w=1.8,
                shadow_boost=0.8,
            )
            defs.append(m_d)
            layers.append(m_s)
            layers.append(_draw_arm((bx - 12 * sx, by - 16), (bx + 4 * sx, by + 4), (mx_c - 34 * sx, my_c + 4), w=13.5))
        elif p.arm_pose == "sleep_curl":
            layers.append(_draw_arm((bx - 12 * sx, by - 16), (bx + 12 * sx, by + 4), (bx + 28 * sx, by + 10), w=13.5))
        else:
            layers.append(_draw_arm((bx - 14 * sx, by - 18), (bx + 8 * sx, by), (bx + 22 * sx, by + 8), w=14))

    # Wrap in world transform: translate(p.x, p.y) scale(p.scale) rotate(body_pitch) translate(-bx, -by)
    char_body = (
        f'<g transform="translate({fmt(p.x)}, {fmt(p.y)}) scale({fmt(p.scale)}) '
        f'rotate({fmt(p.body_pitch_deg)}) translate({fmt(-bx)}, {fmt(-by)})">\n'
        + "\n".join(layers)
        + "\n</g>"
    )
    return "\n".join(defs), char_body


# ---------------------------------------------------------------------------
# Interactive Hero Poppies (S05 & S06)
# ---------------------------------------------------------------------------
def _draw_dynamic_poppy(
    uid: str,
    base_x: float,
    base_y: float,
    head_x: float,
    head_y: float,
    scale: float = 1.0,
    petal_dip_px: float = 0.0,
    sway_deg: float = 0.0,
    mood: str = "smile",
    viseme: str = "REST",
    is_speaking: bool = False,
    has_face: bool = True,
) -> Tuple[str, str]:
    """
    Draw a cel poppy whose stem curves physically to `(head_x, head_y + petal_dip_px)`
    and whose left/lower petal visibly flexes downward under Lili's weight (`petal_dip_px`).
    """
    defs: List[str] = []
    parts: List[str] = []
    ink = PALETTE["ink"]
    hy = head_y + petal_dip_px * 0.72
    hx = head_x + petal_dip_px * 0.25

    mid_x = lerp(base_x, hx, 0.5) + sway_deg * 2.2
    mid_y = lerp(base_y, hy, 0.5)
    stem_pts = [
        cubic_bezier_pt(
            (base_x, base_y),
            (base_x + sway_deg * 0.8, lerp(base_y, hy, 0.33)),
            (mid_x, lerp(base_y, hy, 0.66)),
            (hx, hy + 20 * scale),
            i / 14.0,
        )
        for i in range(15)
    ]
    parts.append(tapered_polyline(stem_pts, 13.5 * scale, 11.5 * scale, 8.5 * scale, color=ink))
    parts.append(tapered_polyline(stem_pts, 9.5 * scale, 7.8 * scale, 5.5 * scale, color=PALETTE["leaf"]))

    # Two articulated stem leaves
    for l_idx, (t_u, ang_l) in enumerate([(0.38, -32.0 + sway_deg * 0.8), (0.64, 148.0 + sway_deg * 0.6)]):
        bx_l = lerp(base_x, hx, t_u)
        by_l = lerp(base_y, hy, t_u)
        rad = math.radians(ang_l)
        ca, sa = math.cos(rad), math.sin(rad)

        def lp(u: float, v: float) -> Point:
            return (bx_l + (u * ca - v * sa) * scale, by_l + (u * sa + v * ca) * scale)

        l_pts = [lp(0, 0), lp(28, -20), lp(68, -14), lp(90, 0), lp(64, 18), lp(24, 16)]
        ld, lb = cel_shape(
            f"{uid}_lf{l_idx}",
            l_pts,
            PALETTE["leaf"],
            shadow_svg=f'<path d="{catmull_rom_path([lp(0, 0), lp(90, 0), lp(64, 18), lp(24, 16)])}" fill="{PALETTE["leaf_shadow"]}" opacity="0.55"/>',
            extra_inside_svg=tapered_polyline([lp(3, 0), lp(74, 0)], 1.6, 1.1, 0.3, color=ink),
            base_w=1.8,
            shadow_boost=0.8,
        )
        defs.append(ld)
        parts.append(lb)

    # Corolla (4 broad crinkled petals; front-left petal bends down by `petal_dip_px`!)
    corolla: List[str] = []
    # Back petals
    for pid, (ang, dx_o, dy_o, rx, ry) in enumerate([
        (-132, -40, -30, 68, 52),
        (-42, 42, -28, 70, 52),
        (36, 46, 26, 72, 54),
    ]):
        p_pts = ellipse_points(hx + dx_o * scale, hy + dy_o * scale, rx * scale, ry * scale, n=14, rot_deg=ang + sway_deg * 0.4, wobble=0.06)
        sh = f'<ellipse cx="{fmt(hx + 16 * scale)}" cy="{fmt(hy + 16 * scale)}" rx="{fmt(62 * scale)}" ry="{fmt(46 * scale)}" fill="{PALETTE["poppy_shadow"]}" opacity="0.55"/>'
        pd, pb = cel_shape(f"{uid}_p{pid}", p_pts, PALETTE["poppy_red"], shadow_svg=sh, base_w=2.3, shadow_boost=1.1)
        defs.append(pd)
        corolla.append(pb)

    # Landing petal (left-front) — flexes organically downward under Lili's weight!
    lp_pts = ellipse_points(
        hx - 54 * scale,
        hy + 22 * scale + petal_dip_px * 1.15,
        74 * scale,
        (52 - min(12.0, petal_dip_px * 0.35)) * scale,
        n=14,
        rot_deg=155.0 - petal_dip_px * 0.95,
        wobble=0.05,
    )
    l_sh = f'<ellipse cx="{fmt(hx - 48 * scale)}" cy="{fmt(hy + 38 * scale + petal_dip_px)}" rx="{fmt(66 * scale)}" ry="{fmt(42 * scale)}" fill="{PALETTE["poppy_shadow"]}" opacity="0.60"/>'
    lpd, lpb = cel_shape(f"{uid}_pland", lp_pts, PALETTE["poppy_red"], shadow_svg=l_sh, base_w=2.4, shadow_boost=1.2)
    defs.append(lpd)
    corolla.append(lpb)

    # Velvet dark center + golden stamens
    c_pts = ellipse_points(hx, hy, 29 * scale, 23 * scale, n=14)
    corolla.append(f'<path d="{catmull_rom_path(c_pts)}" fill="{PALETTE["poppy_center"]}" stroke="{ink}" stroke-width="2.0"/>')
    for k in range(10):
        a = 2 * math.pi * k / 10
        corolla.append(f'<circle cx="{fmt(hx + math.cos(a) * 34 * scale)}" cy="{fmt(hy + math.sin(a) * 26 * scale)}" r="{fmt(3.5 * scale)}" fill="{PALETTE["pollen"]}" stroke="{ink}" stroke-width="1.0"/>')

    if has_face:
        # Draw eyes/brows/blush cleanly; when speaking, replace mouth cleanly via _draw_mouth
        if is_speaking and viseme != "REST":
            face_svg = _simple_face(hx, hy + 2 * scale, mood=mood, scale=0.88 * scale)
            # Mask mouth zone cleanly with center velvet color before drawing calibrated viseme
            corolla.append(face_svg)
            corolla.append(
                f'<ellipse cx="{fmt(hx)}" cy="{fmt(hy + 12 * scale)}" rx="{fmt(15 * scale)}" ry="{fmt(10 * scale)}" fill="{PALETTE["poppy_center"]}"/>'
                + _draw_mouth(hx, hy + 8 * scale, viseme=viseme, expression="joie")
            )
        else:
            corolla.append(_simple_face(hx, hy - 2 * scale, mood=mood, scale=0.88 * scale))

    parts.append(f'<g transform="rotate({fmt(sway_deg * 0.5)} {fmt(hx)} {fmt(hy)})">' + "\n".join(corolla) + "</g>")
    return "\n".join(defs), "\n".join(parts)


# ---------------------------------------------------------------------------
# S13 Continuous Organic Healing Flower (fleur_rose_fatiguee) — ZERO FLASH!
# ---------------------------------------------------------------------------
def _draw_organic_healing_flower(
    uid: str,
    base_x: float,
    base_y: float,
    heal_p: float,
    scale: float = 1.35,
    mood: str = "tired",
    viseme: str = "REST",
    is_speaking: bool = False,
    tremble: float = 0.0,
) -> Tuple[str, str]:
    """
    Continuous frame-by-frame geometric transformation (heal_p in [0.0 .. 1.0]):
      0.00..0.38: stem straightens smoothly from wilted 48° S-bend to upright
      0.28..0.68: leaves unfold, widen, and shift cel color olive -> sage green
      0.48..1.00: 5 petals open outward and brighten muted mauve -> vibrant cel rose
    ZERO luminous fade or flash replacing the physical healing action!
    """
    defs: List[str] = []
    parts: List[str] = []
    ink = PALETTE["ink"]

    stem_p = smootherstep(clamp(heal_p / 0.48))
    leaf_p = smootherstep(clamp((heal_p - 0.20) / 0.48))
    petal_p = smootherstep(clamp((heal_p - 0.42) / 0.54))

    # Stem curve from drooped right-downward bow to tall proud upright arc (smoothly sampled Bezier!)
    hx = base_x + lerp(104.0, 4.0, stem_p) * scale + tremble * 3.0
    hy = base_y - lerp(190.0, 345.0, stem_p) * scale + tremble * 2.0
    c1x = base_x + lerp(-6.0, -8.0, stem_p) * scale
    c1y = base_y - lerp(165.0, 125.0, stem_p) * scale
    c2x = base_x + lerp(78.0, 8.0, stem_p) * scale
    c2y = base_y - lerp(280.0, 235.0, stem_p) * scale
    stem_pts = [
        cubic_bezier_pt((base_x, base_y), (c1x, c1y), (c2x, c2y), (hx, hy + 18 * scale), i / 16.0)
        for i in range(17)
    ]

    leaf_col = lerp_hex(PALETTE["wilted_olive"], PALETTE["leaf"], leaf_p)
    leaf_sh = lerp_hex("#696A44", PALETTE["leaf_shadow"], leaf_p)
    parts.append(tapered_polyline(stem_pts, 12.5 * scale, 10.5 * scale, 7.5 * scale, color=ink))
    parts.append(tapered_polyline(stem_pts, 8.8 * scale, 7.2 * scale, 5.0 * scale, color=leaf_col))

    # Unfolding leaves (droop downward when wilted -> lift and widen as sap flows)
    for l_idx, (pt_u, ang_wilted, ang_up) in enumerate([(0.36, 36.0, -32.0), (0.64, 104.0, 148.0)]):
        b_pt = stem_pts[min(len(stem_pts) - 1, int(round(pt_u * (len(stem_pts) - 1))))]
        lx_b, ly_b = b_pt[0], b_pt[1]
        ang = lerp(ang_wilted, ang_up, leaf_p) + tremble * 2.5
        rad = math.radians(ang)
        ca, sa = math.cos(rad), math.sin(rad)
        w_leaf = lerp(0.55, 1.15, leaf_p) * scale
        len_leaf = lerp(0.74, 1.08, leaf_p) * scale

        def lp(u: float, v: float) -> Point:
            return (lx_b + (u * len_leaf * ca - v * w_leaf * sa), ly_b + (u * len_leaf * sa + v * w_leaf * ca))

        l_pts = [lp(0, 0), lp(24, -18), lp(58, -12), lp(78, 0), lp(56, 16), lp(22, 16)]
        ld, lb = cel_shape(
            f"{uid}_lf{l_idx}",
            l_pts,
            leaf_col,
            shadow_svg=f'<path d="{catmull_rom_path([lp(0, 0), lp(78, 0), lp(56, 16), lp(22, 16)])}" fill="{leaf_sh}" opacity="0.58"/>',
            extra_inside_svg=tapered_polyline([lp(2, 0), lp(66, 0)], 1.6, 1.1, 0.3, color=ink),
            base_w=1.8,
            shadow_boost=0.8,
        )
        defs.append(ld)
        parts.append(lb)

    # Corolla tilt & petals opening
    tilt = lerp(52.0, 0.0, stem_p) + tremble * 2.0
    petal_col = lerp_hex(PALETTE["wilted_rose"], PALETTE["pink_flower"], petal_p)
    petal_sh = lerp_hex(PALETTE["wilted_rose_shadow"], PALETTE["pink_flower_shadow"], petal_p)
    open_k = lerp(0.52, 1.06, petal_p)

    head_parts: List[str] = []
    for k in range(5):
        ang = -90.0 + k * (72.0 * lerp(0.45, 1.0, petal_p))
        rad = math.radians(ang)
        px = hx + math.cos(rad) * (36.0 * open_k) * scale
        py = hy + math.sin(rad) * (36.0 * open_k) * scale
        prx = (22.0 + 10.0 * petal_p) * scale
        pry = (15.0 + 11.0 * petal_p) * scale
        p_pts = ellipse_points(px, py, prx, pry, n=12, rot_deg=ang)
        pd, pb = cel_shape(
            f"{uid}_pt{k}",
            p_pts,
            petal_col,
            shadow_svg=f'<circle cx="{fmt(hx)}" cy="{fmt(hy)}" r="{fmt(32 * scale)}" fill="{petal_sh}" opacity="0.45"/>',
            base_w=2.0,
            shadow_boost=0.9,
        )
        defs.append(pd)
        head_parts.append(pb)

    c_pts = ellipse_points(hx, hy, 27 * scale, 26 * scale, n=14)
    center_col = lerp_hex("#C9AE63", PALETTE["pollen"], petal_p)
    head_parts.append(f'<path d="{catmull_rom_path(c_pts)}" fill="{center_col}" stroke="{ink}" stroke-width="2.1"/>')
    cur_mood = "tired" if heal_p < 0.45 else ("smile" if heal_p < 0.80 else "laugh")
    if mood in ("tired", "smile", "laugh"):
        cur_mood = mood if heal_p >= 0.70 else cur_mood
    head_parts.append(_simple_face(hx, hy + 2 * scale, mood=cur_mood, scale=0.78 * scale, blush=(heal_p > 0.72)))
    if is_speaking and viseme != "REST":
        head_parts.append(
            f'<ellipse cx="{fmt(hx)}" cy="{fmt(hy + 12 * scale)}" rx="{fmt(14 * scale)}" ry="{fmt(10 * scale)}" fill="{center_col}"/>'
            + _draw_mouth(hx, hy + 8 * scale, viseme=viseme, expression="joie")
        )

    parts.append(f'<g transform="rotate({fmt(tilt)} {fmt(hx)} {fmt(hy)})">' + "\n".join(head_parts) + "</g>")
    # Grounded riverbank grass tuft & mossy contact shadow anchoring the stem root naturally
    parts.append(
        f'<ellipse cx="{fmt(base_x)}" cy="{fmt(base_y + 4)}" rx="{fmt(26 * scale)}" ry="{fmt(8 * scale)}" fill="#2C3B22" opacity="0.52"/>'
    )
    for gx, gh, glean in [(-18, 28, -14), (-8, 36, -6), (2, 32, 4), (11, 26, 12), (19, 22, 18)]:
        g_pts = [
            (base_x + (gx - 4) * scale, base_y + 6),
            (base_x + (gx + glean) * scale, base_y - gh * scale),
            (base_x + (gx + 4) * scale, base_y + 6),
        ]
        parts.append(f'<path d="{catmull_rom_path(g_pts)}" fill="{leaf_col}" stroke="{ink}" stroke-width="1.3"/>')
    return "\n".join(defs), "\n".join(parts)


# ---------------------------------------------------------------------------
# Dynamic Secondary Cast Cel Helpers (Per-Frame Geometric Motion + Lip-Sync)
# ---------------------------------------------------------------------------
def _draw_dynamic_tulip(
    uid: str,
    variant: int,
    base_x: float,
    base_y: float,
    head_x: float,
    head_y: float,
    scale: float = 1.0,
    sway_deg: float = 0.0,
    mood: str = "smile",
    viseme: str = "REST",
    is_speaking: bool = False,
) -> Tuple[str, str]:
    defs: List[str] = []
    parts: List[str] = []
    ink = PALETTE["ink"]
    if variant == 1:
        fill, sh_col = PALETTE["tulip_pink"], PALETTE["tulip_pink_shadow"]
    elif variant == 2:
        fill, sh_col = PALETTE["tulip_gold"], PALETTE["tulip_gold_shadow"]
    else:
        fill, sh_col = PALETTE["tulip_coral"], PALETTE["tulip_coral_shadow"]

    hx = head_x + sway_deg * 2.2
    hy = head_y
    stem_pts = [
        cubic_bezier_pt((base_x, base_y), (base_x + sway_deg * 0.9, lerp(base_y, hy, 0.35)), (lerp(base_x, hx, 0.6), lerp(base_y, hy, 0.7)), (hx, hy + 36 * scale), i / 12.0)
        for i in range(13)
    ]
    parts.append(tapered_polyline(stem_pts, 13.0 * scale, 10.5 * scale, 7.5 * scale, color=ink))
    parts.append(tapered_polyline(stem_pts, 9.0 * scale, 7.0 * scale, 4.8 * scale, color=PALETTE["leaf"]))
    for l_idx, (tu, ang) in enumerate([(0.36, -42 + sway_deg), (0.58, 212 + sway_deg)]):
        bp = stem_pts[int(tu * 12)]
        rad = math.radians(ang)
        ca, sa = math.cos(rad), math.sin(rad)
        lp = lambda u, v: (bp[0] + (u * ca - v * sa) * scale, bp[1] + (u * sa + v * ca) * scale)
        l_pts = [lp(0, 0), lp(26, -18), lp(64, -12), lp(84, 0), lp(60, 16), lp(22, 16)]
        ld, lb = cel_shape(f"{uid}_lf{l_idx}", l_pts, PALETTE["leaf"], base_w=1.8, shadow_boost=0.8)
        defs.append(ld)
        parts.append(lb)

    cup: List[str] = []
    p_mid = [(hx - 24 * scale, hy + 28 * scale), (hx - 22 * scale, hy - 34 * scale), (hx, hy - 58 * scale), (hx + 22 * scale, hy - 34 * scale), (hx + 24 * scale, hy + 28 * scale)]
    d0, b0 = cel_shape(f"{uid}_pm", p_mid, sh_col, base_w=2.0, shadow_boost=0.8)
    p_l = [(hx, hy + 46 * scale), (hx - 48 * scale, hy + 24 * scale), (hx - 54 * scale, hy - 32 * scale), (hx - 22 * scale, hy - 48 * scale), (hx + 4 * scale, hy - 8 * scale), (hx + 8 * scale, hy + 42 * scale)]
    p_r = [(hx - 4 * scale, hy + 42 * scale), (hx - 4 * scale, hy - 12 * scale), (hx + 24 * scale, hy - 48 * scale), (hx + 54 * scale, hy - 30 * scale), (hx + 48 * scale, hy + 26 * scale), (hx, hy + 46 * scale)]
    d1, b1 = cel_shape(f"{uid}_pl", p_l, fill, base_w=2.2, shadow_boost=1.0)
    d2, b2 = cel_shape(f"{uid}_pr", p_r, fill, base_w=2.2, shadow_boost=1.1)
    defs.extend([d0, d1, d2])
    cup.extend([b0, b1, b2])
    cup.append(_simple_face(hx, hy + 10 * scale, mood=mood, scale=0.82 * scale, blush=(variant == 1)))
    if is_speaking and viseme != "REST":
        cup.append(f'<ellipse cx="{fmt(hx)}" cy="{fmt(hy + 22 * scale)}" rx="{fmt(13 * scale)}" ry="{fmt(9 * scale)}" fill="{fill}"/>' + _draw_mouth(hx, hy + 18 * scale, viseme=viseme))
    parts.append(f'<g transform="rotate({fmt(sway_deg * 0.8)} {fmt(hx)} {fmt(hy + 42 * scale)})">' + "\n".join(cup) + "</g>")
    return "\n".join(defs), "\n".join(parts)


def _draw_dynamic_daisy(
    uid: str,
    base_x: float,
    base_y: float,
    head_x: float,
    head_y: float,
    scale: float = 1.0,
    sway_deg: float = 0.0,
    blush_alpha: float = 0.25,
    mood: str = "shy",
    viseme: str = "REST",
    is_speaking: bool = False,
    wilt_p: float = 0.0,  # 0=healthy, 1=wilted (for S14_P01)
) -> Tuple[str, str]:
    defs: List[str] = []
    parts: List[str] = []
    ink = PALETTE["ink"]
    hx = head_x + lerp(sway_deg * 2.0, 82.0 * scale, wilt_p)
    hy = head_y + lerp(0.0, 118.0 * scale, wilt_p)
    l_col = lerp_hex(PALETTE["leaf"], PALETTE["wilted_olive"], wilt_p)
    stem_pts = [
        cubic_bezier_pt((base_x, base_y), (base_x, lerp(base_y, hy, 0.38)), (lerp(base_x, hx, 0.65), lerp(base_y, hy, 0.72)), (hx, hy + 20 * scale), i / 12.0)
        for i in range(13)
    ]
    parts.append(tapered_polyline(stem_pts, 11.0 * scale, 9.0 * scale, 6.8 * scale, color=ink))
    parts.append(tapered_polyline(stem_pts, 7.6 * scale, 6.0 * scale, 4.4 * scale, color=l_col))
    for l_idx, (tu, ang) in enumerate([(0.38, -32 + wilt_p * 65 + sway_deg), (0.65, 148 - wilt_p * 45 + sway_deg)]):
        bp = stem_pts[int(tu * 12)]
        rad = math.radians(ang)
        ca, sa = math.cos(rad), math.sin(rad)
        lp = lambda u, v: (bp[0] + (u * ca - v * sa) * scale, bp[1] + (u * sa + v * ca) * scale)
        l_pts = [lp(0, 0), lp(24, -17), lp(58, -11), lp(78, 0), lp(56, 15), lp(20, 15)]
        ld, lb = cel_shape(f"{uid}_lf{l_idx}", l_pts, l_col, base_w=1.8, shadow_boost=0.8)
        defs.append(ld)
        parts.append(lb)

    head_parts: List[str] = []
    for k in range(12):
        ang = k * 30.0
        rad = math.radians(ang)
        px = hx + math.cos(rad) * 52 * scale
        py = hy + math.sin(rad) * 52 * scale + (14.0 * wilt_p * scale if math.sin(rad) > 0 else 0.0)
        p_pts = ellipse_points(px, py, 30 * scale, 12.5 * scale, n=12, rot_deg=ang)
        head_parts.append(f'<path d="{catmull_rom_path(p_pts)}" fill="{PALETTE["daisy_white"]}" stroke="{ink}" stroke-width="1.9"/>')
    c_pts = ellipse_points(hx, hy, 35 * scale, 34 * scale, n=16)
    cd, cb = cel_shape(f"{uid}_c", c_pts, PALETTE["pollen"], base_w=2.2, shadow_boost=1.0)
    defs.append(cd)
    head_parts.append(cb)
    head_parts.append(_simple_face(hx, hy + 2 * scale, mood=("tired" if wilt_p > 0.5 else mood), scale=0.86 * scale, blush=False))
    if blush_alpha > 0.05:
        for bsx in (-1.0, 1.0):
            head_parts.append(f'<ellipse cx="{fmt(hx + bsx * 20 * scale)}" cy="{fmt(hy + 9 * scale)}" rx="{fmt(11 * scale)}" ry="{fmt(6.5 * scale)}" fill="{PALETTE["blush"]}" opacity="{fmt(clamp(blush_alpha))}"/>')
    if is_speaking and viseme != "REST":
        head_parts.append(f'<ellipse cx="{fmt(hx)}" cy="{fmt(hy + 14 * scale)}" rx="{fmt(12 * scale)}" ry="{fmt(8 * scale)}" fill="{PALETTE["pollen"]}"/>' + _draw_mouth(hx, hy + 11 * scale, viseme=viseme))
    tilt = lerp(sway_deg * 0.7, 50.0, wilt_p)
    parts.append(f'<g transform="rotate({fmt(tilt)} {fmt(hx)} {fmt(hy)})">' + "\n".join(head_parts) + "</g>")
    return "\n".join(defs), "\n".join(parts)


def _draw_dynamic_rose_with_jar(
    uid: str,
    hx: float,
    hy: float,
    base_x: float,
    base_y: float,
    scale: float = 1.0,
    bow_deg: float = 0.0,
    viseme: str = "REST",
    is_speaking: bool = False,
    show_jar: bool = True,
) -> Tuple[str, str]:
    defs: List[str] = []
    parts: List[str] = []
    ink = PALETTE["ink"]
    stem_pts = [cubic_bezier_pt((base_x, base_y), (base_x - 10, lerp(base_y, hy, 0.4)), (hx + bow_deg * 1.5, lerp(base_y, hy, 0.75)), (hx, hy + 30 * scale), i / 10.0) for i in range(11)]
    parts.append(tapered_polyline(stem_pts, 12.0 * scale, 10.0 * scale, 7.5 * scale, color=ink))
    parts.append(tapered_polyline(stem_pts, 8.2 * scale, 6.8 * scale, 5.0 * scale, color=PALETTE["leaf"]))
    rose_grp: List[str] = []
    for k, (ang, rx, ry, col) in enumerate([(-135, 58, 44, PALETTE["rose_pink"]), (-45, 58, 44, PALETTE["rose_pink"]), (140, 56, 46, PALETTE["rose_shadow"]), (40, 56, 46, PALETTE["rose_shadow"]), (90, 54, 40, PALETTE["rose_pink"])]):
        pts = ellipse_points(hx + math.cos(math.radians(ang)) * 34 * scale, hy + math.sin(math.radians(ang)) * 28 * scale, rx * scale, ry * scale, n=14, rot_deg=ang)
        d, b = cel_shape(f"{uid}_rp{k}", pts, col, base_w=2.1, shadow_boost=1.0)
        defs.append(d)
        rose_grp.append(b)
    in_pts = ellipse_points(hx, hy - 4 * scale, 42 * scale, 36 * scale, n=14)
    d_in, b_in = cel_shape(f"{uid}_in", in_pts, PALETTE["rose_pink"], base_w=2.1, shadow_boost=0.9)
    defs.append(d_in)
    rose_grp.append(b_in)
    rose_grp.append(_simple_face(hx, hy + 2 * scale, mood="smile", scale=0.80 * scale, blush=True))
    if is_speaking and viseme != "REST":
        rose_grp.append(f'<ellipse cx="{fmt(hx)}" cy="{fmt(hy + 12 * scale)}" rx="{fmt(12 * scale)}" ry="{fmt(8 * scale)}" fill="{PALETTE["rose_pink"]}"/>' + _draw_mouth(hx, hy + 10 * scale, viseme=viseme))
    parts.append(f'<g transform="rotate({fmt(bow_deg)} {fmt(hx)} {fmt(hy + 30 * scale)})">' + "\n".join(rose_grp) + "</g>")
    if show_jar:
        jx, jy = base_x + 175 * scale, base_y - 48 * scale
        # Painted mossy stone base & grassy contact shadow anchoring the Confiture de Roses jar
        parts.append(f'<ellipse cx="{fmt(jx)}" cy="{fmt(jy + 66)}" rx="74" ry="18" fill="#23321F" opacity="0.52"/>')
        stone_pts = [(jx - 68, jy + 54), (jx - 32, jy + 46), (jx + 36, jy + 46), (jx + 68, jy + 56), (jx + 60, jy + 74), (jx - 60, jy + 74)]
        sd, sb = cel_shape(f"{uid}_stn", stone_pts, "#7B8270", shadow_svg=f'<ellipse cx="{fmt(jx)}" cy="{fmt(jy + 62)}" rx="64" ry="10" fill="#51584A" opacity="0.65"/>', base_w=2.0, shadow_boost=0.9)
        defs.append(sd)
        parts.append(sb)
        jar_pts = [(jx - 44, jy - 36), (jx + 44, jy - 36), (jx + 52, jy - 10), (jx + 48, jy + 56), (jx, jy + 62), (jx - 48, jy + 56), (jx - 52, jy - 10)]
        jd, jb = cel_shape(
            f"{uid}_jar", jar_pts, PALETTE["rose_shadow"],
            extra_inside_svg=(
                f'<rect x="{fmt(jx - 38)}" y="{fmt(jy - 6)}" width="76" height="44" rx="4" fill="{PALETTE["paper"]}" stroke="{ink}" stroke-width="1.6"/>'
                f'<text x="{fmt(jx)}" y="{fmt(jy + 14)}" text-anchor="middle" font-family="Georgia, serif" font-size="11.5" font-weight="bold" fill="{ink}">Confiture</text>'
                f'<text x="{fmt(jx)}" y="{fmt(jy + 29)}" text-anchor="middle" font-family="Georgia, serif" font-size="11" fill="{PALETTE["rose_deep"]}">de Roses</text>'
            ),
            base_w=2.2, shadow_boost=1.0,
        )
        defs.append(jd)
        parts.append(jb)
        parts.append(f'<path d="M {fmt(jx - 48)},{fmt(jy - 38)} Q {fmt(jx)},{fmt(jy - 62)} {fmt(jx + 48)},{fmt(jy - 38)} L {fmt(jx + 52)},{fmt(jy - 24)} Q {fmt(jx)},{fmt(jy - 18)} {fmt(jx - 52)},{fmt(jy - 24)} Z" fill="{PALETTE["cream_collar"]}" stroke="{ink}" stroke-width="2.0"/>')
        for gx, gh, glean in [(-64, 34, -12), (-46, 26, -6), (48, 28, 8), (64, 36, 14)]:
            parts.append(f'<path d="{catmull_rom_path([(jx + gx - 5, jy + 74), (jx + gx + glean, jy + 74 - gh), (jx + gx + 5, jy + 74)])}" fill="{PALETTE["leaf"]}" stroke="{ink}" stroke-width="1.3"/>')
    return "\n".join(defs), "\n".join(parts)


def _draw_dynamic_sunflower(
    uid: str,
    cx: float,
    cy: float,
    scale: float = 1.0,
    nod_deg: float = 0.0,
    leaf_lift: float = 0.0,  # 0..1 raised toward sky
    blink: str = "open",
    viseme: str = "REST",
    is_speaking: bool = False,
) -> Tuple[str, str]:
    defs: List[str] = []
    parts: List[str] = []
    ink = PALETTE["ink"]
    # Sturdy stem
    stem_pts = [(cx, cy + 420 * scale), (cx - 6 * scale, cy + 280 * scale), (cx + 4 * scale, cy + 140 * scale), (cx, cy + 30 * scale)]
    parts.append(tapered_polyline(stem_pts, 28 * scale, 24 * scale, 18 * scale, color=ink))
    parts.append(tapered_polyline(stem_pts, 21 * scale, 17 * scale, 13 * scale, color=PALETTE["leaf"]))
    # Expressive leaf-as-hand raising dynamically with leaf_lift (0=down/crossed, 1=raised toward sun)
    hand_ang = lerp(18.0, -58.0, clamp(leaf_lift))
    hand_pts = [(cx, cy + 210 * scale), (cx - 80 * scale, cy + 160 * scale), (cx - 145 * scale, cy + 100 * scale), (cx - 165 * scale, cy + 65 * scale), (cx - 115 * scale, cy + 62 * scale), (cx - 65 * scale, cy + 115 * scale), (cx, cy + 185 * scale)]
    hd, hb = cel_shape(f"{uid}_lh", hand_pts, PALETTE["leaf"], base_w=2.3, shadow_boost=1.0)
    defs.append(hd)
    parts.append(f'<g transform="rotate({fmt(hand_ang)} {fmt(cx)} {fmt(cy + 200 * scale)})">{hb}</g>')

    head_grp: List[str] = []
    for i in range(18):
        ang = i * 20.0
        rad = math.radians(ang)
        px = cx + math.cos(rad) * 144 * scale
        py = cy + math.sin(rad) * 144 * scale
        p_pts = ellipse_points(px, py, 56 * scale, 20 * scale, n=12, rot_deg=ang, wobble=0.05)
        col = PALETTE["sunflower_gold"] if i % 2 == 0 else PALETTE["sunflower_shadow"]
        head_grp.append(f'<path d="{catmull_rom_path(p_pts)}" fill="{col}" stroke="{ink}" stroke-width="2.0"/>')
    face_pts = ellipse_points(cx, cy, 114 * scale, 110 * scale, n=20)
    fd, fb = cel_shape(f"{uid}_fc", face_pts, PALETTE["sunflower_center"], base_w=2.8, shadow_boost=1.3)
    defs.append(fd)
    head_grp.append(fb)
    for sx in (-1.0, 1.0):
        ex, ey = cx + sx * 38 * scale, cy - 16 * scale
        head_grp.append(tapered_bezier((ex - 20 * scale, ey - 24 * scale), (ex - 6 * scale, ey - 32 * scale), (ex + 6 * scale, ey - 32 * scale), (ex + 20 * scale, ey - 24 * scale), 1.8, 5.5, 1.8, color=PALETTE["cream_collar"]))
        if blink == "closed":
            head_grp.append(tapered_bezier((ex - 10 * scale, ey), (ex - 3 * scale, ey + 5 * scale), (ex + 3 * scale, ey + 5 * scale), (ex + 10 * scale, ey), 0.8, 2.5, 0.8, color=PALETTE["cream_collar"]))
        else:
            head_grp.append(f'<ellipse cx="{fmt(ex)}" cy="{fmt(ey)}" rx="{fmt(10.5 * scale)}" ry="{fmt(12.5 * scale)}" fill="{PALETTE["cream_collar"]}" stroke="{ink}" stroke-width="1.6"/>')
            head_grp.append(f'<circle cx="{fmt(ex)}" cy="{fmt(ey + 1 * scale)}" r="{fmt(6.2 * scale)}" fill="{PALETTE["eye_dark"]}"/>')
            head_grp.append(f'<circle cx="{fmt(ex - 2 * scale)}" cy="{fmt(ey - 2 * scale)}" r="{fmt(2.2 * scale)}" fill="{PALETTE["eye_highlight"]}"/>')
        head_grp.append(f'<circle cx="{fmt(ex)}" cy="{fmt(ey + 2 * scale)}" r="{fmt(27 * scale)}" fill="{PALETTE["wing"]}" fill-opacity="0.22" stroke="{PALETTE["brass"]}" stroke-width="{fmt(4.8 * scale)}"/>')
        head_grp.append(f'<circle cx="{fmt(ex)}" cy="{fmt(ey + 2 * scale)}" r="{fmt(27 * scale)}" fill="none" stroke="{ink}" stroke-width="1.4"/>')
    head_grp.append(f'<path d="M {fmt(cx - 11 * scale)},{fmt(cy - 14 * scale)} Q {fmt(cx)},{fmt(cy - 22 * scale)} {fmt(cx + 11 * scale)},{fmt(cy - 14 * scale)}" fill="none" stroke="{PALETTE["brass"]}" stroke-width="{fmt(4.2 * scale)}"/>')
    # Mouth below moustache (moves cleanly during speech!)
    my_m = cy + 52 * scale
    if is_speaking and viseme != "REST":
        head_grp.append(f'<g transform="translate({fmt(cx)}, {fmt(my_m)}) scale({fmt(1.3 * scale)})">{_draw_mouth(0, -2, viseme=viseme)}</g>')
    else:
        head_grp.append(tapered_bezier((cx - 18 * scale, my_m), (cx - 6 * scale, my_m + 10 * scale), (cx + 6 * scale, my_m + 10 * scale), (cx + 18 * scale, my_m), 1.0, 2.8, 1.0, color=PALETTE["cream_collar"]))
    m_pts = [(cx, cy + 16 * scale), (cx - 26 * scale, cy + 10 * scale), (cx - 64 * scale, cy + 24 * scale), (cx - 72 * scale, cy + 44 * scale), (cx - 38 * scale, cy + 46 * scale), (cx, cy + 32 * scale), (cx + 38 * scale, cy + 46 * scale), (cx + 72 * scale, cy + 44 * scale), (cx + 64 * scale, cy + 24 * scale), (cx + 26 * scale, cy + 10 * scale)]
    md, mb = cel_shape(f"{uid}_mst", m_pts, PALETTE["cream_collar"], base_w=2.1, shadow_boost=1.0)
    defs.append(md)
    head_grp.append(mb)
    parts.append(f'<g transform="rotate({fmt(nod_deg)} {fmt(cx)} {fmt(cy + 80 * scale)})">' + "\n".join(head_grp) + "</g>")
    return "\n".join(defs), "\n".join(parts)


def _draw_dynamic_butterfly(
    uid: str,
    cx: float,
    cy: float,
    scale: float = 0.78,
    kind: str = "violet",
    wing_flap: float = 0.85,
    tilt_deg: float = 0.0,
    mood: str = "smile",
    viseme: str = "REST",
    is_speaking: bool = False,
) -> Tuple[str, str]:
    defs: List[str] = []
    parts: List[str] = []
    ink = PALETTE["ink"]
    pal_map = {
        "orange": (PALETTE["butterfly_orange"], PALETTE["butterfly_orange_shadow"], PALETTE["cream_collar"]),
        "violet": (PALETTE["butterfly_violet"], PALETTE["butterfly_violet_shadow"], PALETTE["wing"]),
        "pastel_blue": (PALETTE["butterfly_pastel_blue"], PALETTE["bird_blue"], PALETTE["cream_collar"]),
        "pastel_pink": (PALETTE["butterfly_pastel_pink"], PALETTE["pink_flower_shadow"], PALETTE["cream_collar"]),
        "pastel_yellow": (PALETTE["butterfly_pastel_yellow"], PALETTE["honey_shadow"], PALETTE["cream_collar"]),
    }
    w_col, w_sh, spot = pal_map.get(kind, pal_map["violet"])
    wf = clamp(wing_flap, 0.25, 1.15)
    grp: List[str] = []
    for sx, sc in [(-1.0, 0.86 * wf), (1.0, 1.0 * wf)]:
        uw = [(0, -6), (48 * sx * sc, -78), (106 * sx * sc, -68), (114 * sx * sc, -18), (76 * sx * sc, 10), (0, 4)]
        lw = [(0, 4), (82 * sx * sc, 14), (88 * sx * sc, 64), (42 * sx * sc, 78), (8 * sx * sc, 42)]
        d1, b1 = cel_shape(f"{uid}_u{int(sx)}", uw, w_col, shadow_svg=f'<circle cx="{fmt(68 * sx * sc)}" cy="-38" r="14" fill="{spot}" opacity="0.82"/>', base_w=2.0, shadow_boost=0.9)
        d2, b2 = cel_shape(f"{uid}_l{int(sx)}", lw, w_sh, base_w=1.9, shadow_boost=0.8)
        defs.extend([d1, d2])
        grp.extend([b2, b1])
    b_pts = ellipse_points(0, 14, 12, 42, n=14)
    grp.append(f'<path d="{catmull_rom_path(b_pts)}" fill="{PALETTE["velvet_brown"]}" stroke="{ink}" stroke-width="2.0"/>')
    h_pts = ellipse_points(0, -34, 24, 22, n=14)
    grp.append(f'<path d="{catmull_rom_path(h_pts)}" fill="{PALETTE["cream_collar"]}" stroke="{ink}" stroke-width="2.0"/>')
    for sx in (-1.0, 1.0):
        grp.append(tapered_bezier((6 * sx, -52), (18 * sx, -82), (32 * sx, -88), (36 * sx, -86), 1.8, 1.4, 1.0, color=ink))
        grp.append(f'<circle cx="{fmt(36 * sx)}" cy="-86" r="3.5" fill="{ink}"/>')
    grp.append(_simple_face(0, -34, mood=mood, scale=0.62, blush=(mood == "smile")))
    if is_speaking and viseme != "REST":
        grp.append(f'<ellipse cx="0" cy="-26" rx="8" ry="6" fill="{PALETTE["cream_collar"]}"/>' + _draw_mouth(0, -28, viseme=viseme))
    parts.append(f'<g transform="translate({fmt(cx)}, {fmt(cy)}) scale({fmt(scale)}) rotate({fmt(tilt_deg)})">' + "\n".join(grp) + "</g>")
    return "\n".join(defs), "\n".join(parts)


def _draw_dynamic_abeille_amie(
    uid: str,
    cx: float,
    cy: float,
    scale: float = 0.65,
    tilt_deg: float = 0.0,
    wing_flap: float = 0.0,
    flip_x: bool = False,
    wave_arm: bool = False,
    viseme: str = "REST",
    is_speaking: bool = False,
) -> Tuple[str, str]:
    defs: List[str] = []
    parts: List[str] = []
    ink = PALETTE["ink"]
    sx_dir = -1.0 if flip_x else 1.0
    grp: List[str] = []
    for w_rot, wy, wl, wh in [(-24 + wing_flap * 22, -26, 72, 42), (8 + wing_flap * 16, -8, 52, 32)]:
        w_pts = [_rot((-12 + px, wy + py), -12, wy, w_rot) for px, py in [(0, 0), (-wl * 0.4, -wh * 0.6), (-wl, -wh * 0.1), (-wl * 0.85, wh * 0.38), (-wl * 0.25, wh * 0.3)]]
        grp.append(f'<path d="{catmull_rom_path(w_pts)}" fill="{PALETTE["wing"]}" fill-opacity="0.76" stroke="{PALETTE["ink_soft"]}" stroke-width="1.6"/>')
    ab_pts = ellipse_points(-14, 36, 42, 44, n=16, rot_deg=-10)
    stripes = (
        f'<path d="M -70,-15 L 50,-15 L 50,15 L -70,15 Z" fill="{PALETTE["velvet_brown"]}"/>'
        f'<path d="M -70,36 L 50,36 L 50,58 L -70,58 Z" fill="{PALETTE["velvet_brown"]}"/>'
    )
    d1, b1 = cel_shape(f"{uid}_ab", ab_pts, PALETTE["bee_friend_yellow"], extra_inside_svg=stripes, base_w=2.1, shadow_boost=1.0)
    c_pts = ellipse_points(0, -2, 42, 14, n=14, wobble=0.12)
    d2, b2 = cel_shape(f"{uid}_col", c_pts, PALETTE["cream_collar"], base_w=1.8, shadow_boost=0.8)
    hx, hy = 6.0, -46.0
    h_pts = ellipse_points(hx, hy, 48, 44, n=16)
    h_back = f'<path d="M {fmt(hx - 60)},{fmt(hy - 55)} L {fmt(hx - 14)},{fmt(hy - 55)} C {fmt(hx - 30)},{fmt(hy)} {fmt(hx - 18)},{fmt(hy + 40)} {fmt(hx + 4)},{fmt(hy + 55)} L {fmt(hx - 60)},{fmt(hy + 55)} Z" fill="{PALETTE["velvet_brown"]}"/>'
    d3, b3 = cel_shape(f"{uid}_hd", h_pts, PALETTE["bee_friend_yellow"], extra_inside_svg=h_back, base_w=2.1, shadow_boost=1.0)
    defs.extend([d1, d2, d3])
    grp.extend([b1, b2, b3])
    for b_p, m_p, t_p in [((hx - 2, hy - 42), (hx + 10, hy - 74), (hx + 22, hy - 80)), ((hx + 18, hy - 38), (hx + 34, hy - 66), (hx + 46, hy - 70))]:
        grp.append(tapered_bezier(b_p, m_p, t_p, t_p, 2.2, 1.8, 1.4, color=PALETTE["velvet_brown"]))
        grp.append(f'<circle cx="{fmt(t_p[0])}" cy="{fmt(t_p[1])}" r="5.5" fill="{PALETTE["velvet_brown"]}" stroke="{ink}" stroke-width="1.4"/>')
    grp.append(_simple_face(hx + 12, hy + 4, mood="smile", scale=0.82, blush=True))
    if is_speaking and viseme != "REST":
        grp.append(f'<ellipse cx="{fmt(hx + 12)}" cy="{fmt(hy + 14)}" rx="12" ry="8" fill="{PALETTE["bee_friend_yellow"]}"/>' + _draw_mouth(hx + 12, hy + 11, viseme=viseme))
    if wave_arm:
        grp.append(_draw_arm((18, 18), (44, -6), (56 + wing_flap * 8, -28), w=11.0))
    parts.append(f'<g transform="translate({fmt(cx)}, {fmt(cy)}) scale({fmt(scale * sx_dir)}, {fmt(scale)}) rotate({fmt(tilt_deg)})">' + "\n".join(grp) + "</g>")
    return "\n".join(defs), "\n".join(parts)


def _draw_dynamic_lapin(uid: str, cx: float, cy: float, scale: float = 1.0, ear_wiggle: float = 0.0, wave: bool = False, viseme: str = "REST", is_speaking: bool = False) -> Tuple[str, str]:
    defs: List[str] = []
    ink = PALETTE["ink"]
    grp: List[str] = []
    t_pts = ellipse_points(-58, 62, 24, 22, n=12, wobble=0.1)
    grp.append(f'<path d="{catmull_rom_path(t_pts)}" fill="{PALETTE["cream_collar"]}" stroke="{ink}" stroke-width="2.0"/>')
    b_pts = [(0, -28), (58, 10), (62, 88), (24, 114), (-48, 112), (-64, 54), (-44, -10)]
    d1, b1 = cel_shape(f"{uid}_bd", b_pts, PALETTE["rabbit_cream"], base_w=2.3, shadow_boost=1.2)
    defs.append(d1)
    grp.append(b1)
    grp.append(f'<ellipse cx="16" cy="58" rx="32" ry="44" fill="{PALETTE["cream_collar"]}" opacity="0.88"/>')
    for ex, erot, eid in [(-18, -16 + ear_wiggle, "el"), (24, 14 - ear_wiggle * 0.7, "er")]:
        e_pts = ellipse_points(ex, -134, 18, 64, n=14, rot_deg=erot)
        in_e = ellipse_points(ex, -128, 9, 44, n=12, rot_deg=erot)
        ed, eb = cel_shape(f"{uid}_{eid}", e_pts, PALETTE["rabbit_cream"], extra_inside_svg=f'<path d="{catmull_rom_path(in_e)}" fill="{PALETTE["rabbit_ear_pink"]}"/>', base_w=2.1, shadow_boost=0.9)
        defs.append(ed)
        grp.append(eb)
    h_pts = ellipse_points(8, -46, 58, 52, n=16)
    hd, hb = cel_shape(f"{uid}_hd", h_pts, PALETTE["rabbit_cream"], base_w=2.3, shadow_boost=1.1)
    defs.append(hd)
    grp.append(hb)
    grp.append(_simple_face(16, -42, mood="smile", scale=0.92, blush=True))
    if is_speaking and viseme != "REST":
        grp.append(f'<ellipse cx="16" cy="-31" rx="13" ry="9" fill="{PALETTE["rabbit_cream"]}"/>' + _draw_mouth(16, -33, viseme=viseme))
    grp.append(f'<ellipse cx="24" cy="-38" rx="5.5" ry="4.0" fill="{PALETTE["pink_flower"]}" stroke="{ink}" stroke-width="1.3"/>')
    for px in (-14, 38):
        py_off = -34 if (wave and px > 0) else 0
        p_pts = ellipse_points(px + (12 if py_off else 0), 46 + py_off, 13, 21, n=12, rot_deg=14 - (35 if py_off else 0))
        grp.append(f'<path d="{catmull_rom_path(p_pts)}" fill="{PALETTE["rabbit_cream"]}" stroke="{ink}" stroke-width="2.0"/>')
    return "\n".join(defs), f'<g transform="translate({fmt(cx)}, {fmt(cy)}) scale({fmt(scale)})">' + "\n".join(grp) + "</g>"


def _draw_dynamic_oiseau(uid: str, cx: float, cy: float, scale: float = 0.85, hop_deg: float = 0.0, wing_open: float = 0.0, flip_x: bool = False, viseme: str = "REST", is_speaking: bool = False) -> Tuple[str, str]:
    defs: List[str] = []
    ink = PALETTE["ink"]
    sx = -1.0 if flip_x else 1.0
    grp: List[str] = []
    t_pts = [(-48, 20), (-106, 4), (-112, 28), (-52, 44)]
    td, tb = cel_shape(f"{uid}_tl", t_pts, PALETTE["bird_blue_shadow"], base_w=2.0, shadow_boost=0.8)
    b_pts = [(-18, -58), (34, -54), (56, -12), (48, 44), (-12, 58), (-58, 32), (-48, -22)]
    bd, bb = cel_shape(f"{uid}_bd", b_pts, PALETTE["bird_blue"], extra_inside_svg=f'<ellipse cx="22" cy="20" rx="34" ry="38" fill="{PALETTE["bird_belly"]}"/>', base_w=2.2, shadow_boost=1.1)
    w_rot = -32.0 * wing_open
    w_pts = [_rot((px, py), -10, -10, w_rot) for px, py in [(-38, -10), (12, -14), (4, 24), (-56, 32)]]
    wd, wb = cel_shape(f"{uid}_wg", w_pts, PALETTE["bird_blue_shadow"], base_w=2.0, shadow_boost=0.9)
    defs.extend([td, bd, wd])
    grp.extend([tb, bb, wb])
    beak_open = 6.0 if (is_speaking and viseme != "REST") else 0.0
    grp.append(f'<path d="M 48,-26 L 76,{fmt(-18 - beak_open)} L 48,-18 Z" fill="{PALETTE["tulip_gold"]}" stroke="{ink}" stroke-width="1.8" stroke-linejoin="round"/>')
    grp.append(f'<path d="M 48,-18 L 76,{fmt(-18 + beak_open)} L 48,-10 Z" fill="{PALETTE["tulip_gold_shadow"]}" stroke="{ink}" stroke-width="1.8" stroke-linejoin="round"/>')
    grp.append(f'<circle cx="26" cy="-28" r="8.2" fill="{ink}"/><circle cx="23.5" cy="-31" r="2.8" fill="{PALETTE["eye_highlight"]}"/>')
    for lx in (-6, 18):
        grp.append(f'<path d="M {lx},56 L {lx},84 M {lx},84 L {lx + 14},86" stroke="{ink}" stroke-width="2.4" stroke-linecap="round"/>')
    return "\n".join(defs), f'<g transform="translate({fmt(cx)}, {fmt(cy)}) scale({fmt(scale * sx)}, {fmt(scale)}) rotate({fmt(hop_deg)})">' + "\n".join(grp) + "</g>"


def _draw_dynamic_poussin(uid: str, cx: float, cy: float, scale: float = 0.78, wing_flap: float = 0.0, viseme: str = "REST", is_speaking: bool = False) -> Tuple[str, str]:
    defs: List[str] = []
    ink = PALETTE["ink"]
    grp: List[str] = []
    b_pts = [(0, -66), (44, -52), (56, -8), (52, 48), (0, 68), (-52, 48), (-56, -8), (-44, -52)]
    bd, bb = cel_shape(f"{uid}_bd", b_pts, PALETTE["chick_yellow"], base_w=2.2, shadow_boost=1.0)
    defs.append(bd)
    grp.append(bb)
    for sx in (-1.0, 1.0):
        w_pts = ellipse_points(sx * 54, 12 - wing_flap * 12, 16, 26, n=12, rot_deg=(-22 - wing_flap * 25) * sx)
        grp.append(f'<path d="{catmull_rom_path(w_pts)}" fill="{PALETTE["chick_yellow"]}" stroke="{ink}" stroke-width="1.9"/>')
    grp.append(_simple_face(0, -16, mood="smile", scale=0.88, blush=True))
    open_b = 5.0 if (is_speaking and viseme != "REST") else 0.0
    grp.append(f'<path d="M -10,-6 L 10,-6 L 0,{fmt(9 + open_b)} Z" fill="{PALETTE["carrot"]}" stroke="{ink}" stroke-width="1.8" stroke-linejoin="round"/>')
    for lx in (-18, 18):
        grp.append(f'<path d="M {lx},66 L {lx},88 M {lx - 8},90 L {lx + 10},90" stroke="{PALETTE["carrot"]}" stroke-width="3.2" stroke-linecap="round"/>')
    return "\n".join(defs), f'<g transform="translate({fmt(cx)}, {fmt(cy)}) scale({fmt(scale)})">' + "\n".join(grp) + "</g>"


def _draw_dynamic_coccinelle(uid: str, cx: float, cy: float, scale: float = 0.45, tilt_deg: float = 0.0, is_speaking: bool = False) -> Tuple[str, str]:
    defs: List[str] = []
    ink = PALETTE["ink"]
    grp: List[str] = []
    for sx in (-1.0, 1.0):
        for ly, dy in [(-18, -14), (6, 4), (30, 18)]:
            grp.append(f'<path d="M {fmt(38 * sx)},{ly} L {fmt(62 * sx)},{ly + dy - 6} L {fmt(68 * sx)},{ly + dy + 8}" fill="none" stroke="{ink}" stroke-width="3.0" stroke-linecap="round"/>')
    h_pts = ellipse_points(0, -44, 28, 20, n=12)
    grp.append(f'<path d="{catmull_rom_path(h_pts)}" fill="{PALETTE["velvet_brown"]}" stroke="{ink}" stroke-width="2.0"/>')
    for sx in (-1.0, 1.0):
        grp.append(f'<circle cx="{fmt(10 * sx)}" cy="-48" r="4.0" fill="{PALETTE["eye_highlight"]}"/><circle cx="{fmt(10 * sx)}" cy="-48" r="2.2" fill="{ink}"/>')
    if is_speaking:
        grp.append(f'<ellipse cx="0" cy="-36" rx="6" ry="4" fill="{PALETTE["mouth_inside"]}"/>')
    sh_pts = ellipse_points(0, 8, 52, 54, n=16)
    spots = f'<line x1="0" y1="-46" x2="0" y2="64" stroke="{ink}" stroke-width="2.4"/><circle cx="-22" cy="-10" r="9.5" fill="{PALETTE["velvet_brown"]}"/><circle cx="22" cy="-10" r="9.5" fill="{PALETTE["velvet_brown"]}"/><circle cx="-28" cy="22" r="8.0" fill="{PALETTE["velvet_brown"]}"/><circle cx="28" cy="22" r="8.0" fill="{PALETTE["velvet_brown"]}"/>'
    sd, sb = cel_shape(f"{uid}_sh", sh_pts, PALETTE["ladybug_red"], extra_inside_svg=spots, base_w=2.4, shadow_boost=1.2)
    defs.append(sd)
    grp.append(sb)
    return "\n".join(defs), f'<g transform="translate({fmt(cx)}, {fmt(cy)}) scale({fmt(scale)}) rotate({fmt(tilt_deg)})">' + "\n".join(grp) + "</g>"


def _draw_dynamic_ecureuil(uid: str, cx: float, cy: float, scale: float = 1.1, tail_sway: float = 0.0, paw_wave: float = 0.0, viseme: str = "REST", is_speaking: bool = False) -> Tuple[str, str]:
    defs: List[str] = []
    ink = PALETTE["ink"]
    grp: List[str] = []
    tail_pts = [(-32, 72), (-115 + tail_sway, 54), (-142 + tail_sway * 1.4, -28), (-102 + tail_sway * 1.2, -112), (-42 + tail_sway * 0.8, -122), (-36, -72), (-72, -42), (-58, 28)]
    td, tb = cel_shape(f"{uid}_tl", tail_pts, PALETTE["squirrel_russet"], base_w=2.4, shadow_boost=1.2)
    b_pts = ellipse_points(0, 32, 46, 56, n=16)
    bd, bb = cel_shape(f"{uid}_bd", b_pts, PALETTE["squirrel_russet"], extra_inside_svg=f'<ellipse cx="18" cy="34" rx="26" ry="42" fill="{PALETTE["squirrel_belly"]}"/>', base_w=2.2, shadow_boost=1.1)
    h_pts = ellipse_points(12, -44, 46, 42, n=16)
    hd, hb = cel_shape(f"{uid}_hd", h_pts, PALETTE["squirrel_russet"], base_w=2.2, shadow_boost=1.0)
    defs.extend([td, bd, hd])
    grp.extend([tb, bb])
    for ex, dx in [(-16, -12), (18, 10)]:
        grp.append(f'<path d="{catmull_rom_path([(ex - 10, -68), (ex + dx, -112), (ex + 12, -66)])}" fill="{PALETTE["squirrel_russet"]}" stroke="{ink}" stroke-width="2.0"/>')
    grp.append(hb)
    grp.append(_simple_face(22, -42, mood="smile", scale=0.80, blush=True))
    if is_speaking and viseme != "REST":
        grp.append(f'<ellipse cx="22" cy="-32" rx="11" ry="7" fill="{PALETTE["squirrel_russet"]}"/>' + _draw_mouth(22, -33, viseme=viseme))
    grp.append(f'<circle cx="48" cy="-36" r="5" fill="{ink}"/>')
    grp.append(f'<ellipse cx="{fmt(34 + paw_wave * 8)}" cy="{fmt(8 - paw_wave * 24)}" rx="14" ry="8" fill="{PALETTE["squirrel_russet"]}" stroke="{ink}" stroke-width="1.8"/>')
    return "\n".join(defs), f'<g transform="translate({fmt(cx)}, {fmt(cy)}) scale({fmt(scale)})">' + "\n".join(grp) + "</g>"


def _draw_dynamic_snowman(uid: str, cx: float, cy: float, scale: float = 1.1, scarf_sway: float = 0.0) -> Tuple[str, str]:
    defs: List[str] = []
    ink = PALETTE["ink"]
    grp: List[str] = []
    for sx in (-1.0, 1.0):
        grp.append(f'<path d="M {fmt(62 * sx)},0 L {fmt(128 * sx)},-40 M {fmt(108 * sx)},-28 L {fmt(124 * sx)},-58" fill="none" stroke="{PALETTE["leather"]}" stroke-width="6.0" stroke-linecap="round"/>')
    for idx, (y_off, rx, ry) in enumerate([(85.0, 88.0, 82.0), (-64.0, 62.0, 58.0)]):
        s_pts = ellipse_points(0, y_off, rx, ry, n=16, wobble=0.03)
        sd, sb = cel_shape(f"{uid}_s{idx}", s_pts, PALETTE["snow_white"], shadow_svg=f'<ellipse cx="{fmt(rx * 0.25)}" cy="{fmt(y_off + ry * 0.22)}" rx="{fmt(rx * 0.9)}" ry="{fmt(ry * 0.85)}" fill="{PALETTE["snow_shadow"]}" opacity="0.65"/>', base_w=2.3, shadow_boost=1.1)
        defs.append(sd)
        grp.append(sb)
    grp.append(f'<path d="M -56,-16 Q 0,2 56,-16 L 58,8 Q 0,22 -58,8 Z" fill="{PALETTE["scarf_red"]}" stroke="{ink}" stroke-width="2.0"/>')
    grp.append(f'<path d="M 18,2 L 44,0 L {fmt(48 + scarf_sway)},64 L {fmt(22 + scarf_sway)},60 Z" fill="{PALETTE["scarf_red"]}" stroke="{ink}" stroke-width="2.0"/>')
    for sx in (-1.0, 1.0):
        grp.append(f'<circle cx="{fmt(sx * 22)}" cy="-80" r="6" fill="{ink}"/>')
    grp.append(f'<path d="M 0,-70 L 46,-62 L 0,-54 Z" fill="{PALETTE["carrot"]}" stroke="{ink}" stroke-width="1.8" stroke-linejoin="round"/>')
    for kx, ky in [(-22, -44), (-11, -38), (0, -36), (11, -38), (22, -44)]:
        grp.append(f'<circle cx="{kx}" cy="{ky}" r="3.8" fill="{ink}"/>')
    grp.append(f'<path d="M -52,-112 L -42,-164 L 42,-164 L 52,-112 Z" fill="{PALETTE["velvet_brown"]}" stroke="{ink}" stroke-width="2.0"/>')
    grp.append(f'<rect x="-68" y="-118" width="136" height="14" rx="6" fill="{PALETTE["velvet_brown"]}" stroke="{ink}" stroke-width="2.0"/>')
    grp.append(f'<rect x="-44" y="-132" width="88" height="12" fill="{PALETTE["scarf_red"]}" stroke="{ink}" stroke-width="1.5"/>')
    return "\n".join(defs), f'<g transform="translate({fmt(cx)}, {fmt(cy)}) scale({fmt(scale)})">' + "\n".join(grp) + "</g>"


def _draw_organic_petal_bed(
    uid: str,
    cx: float,
    cy: float,
    sway: float = 0.0,
    night: bool = False,
    scale: float = 1.0,
) -> Tuple[str, str]:
    """
    Organic curled multi-petal cel blossom resting on a leafy branch tucked into shaded meadow grass
    (replaces flat geometric oval beds in S17, S18, S19_P01, S23).
    """
    defs: List[str] = []
    parts: List[str] = []
    ink = PALETTE["ink"]
    sh_ground = "#18222F" if night else "#3A2D28"
    cal_col = "#365445" if night else "#4E784E"
    cal_sh = "#23372F" if night else "#345436"
    pet_main = "#9B6D88" if night else "#C86A78"
    pet_alt = "#845A76" if night else "#B45666"
    pet_sh = "#5D4266" if night else "#8C4252"
    vein_col = "#684460" if night else "#8E4552"
    grass_col = "#2C423B" if night else "#4A7246"

    # Ground moss/grass contact shadow
    parts.append(f'<ellipse cx="{fmt(cx)}" cy="{fmt(cy + 62 * scale)}" rx="{fmt(285 * scale)}" ry="{fmt(36 * scale)}" fill="{sh_ground}" opacity="0.52"/>')
    # Branch & green calyx leaves behind petals
    parts.append(tapered_polyline([(cx - 310 * scale, cy + 72 * scale), (cx - 120 * scale, cy + 48 * scale), (cx + 150 * scale, cy + 52 * scale), (cx + 305 * scale, cy + 70 * scale)], 12.0 * scale, 10.0 * scale, 6.0 * scale, color=ink))
    parts.append(tapered_polyline([(cx - 306 * scale, cy + 70 * scale), (cx - 120 * scale, cy + 48 * scale), (cx + 150 * scale, cy + 52 * scale), (cx + 300 * scale, cy + 68 * scale)], 8.0 * scale, 6.5 * scale, 4.0 * scale, color=cal_col))
    cal_pts = [(cx - 265 * scale, cy + 28 * scale), (cx - 110 * scale, cy - 12 * scale), (cx + 115 * scale, cy - 8 * scale), (cx + 275 * scale, cy + 32 * scale), (cx + 185 * scale, cy + 84 * scale), (cx - 175 * scale, cy + 82 * scale)]
    cd, cs = cel_shape(f"{uid}_cal", cal_pts, cal_col, shadow_svg=f'<ellipse cx="{fmt(cx)}" cy="{fmt(cy + 52 * scale)}" rx="{fmt(220 * scale)}" ry="{fmt(34 * scale)}" fill="{cal_sh}" opacity="0.65"/>', base_w=2.0, shadow_boost=0.9)
    defs.append(cd)
    parts.append(cs)

    # Outer curled side & back petals
    for pidx, (ox, oy, rx, ry, rot, col) in enumerate([
        (-155, 8, 128, 62, -14, pet_alt),
        (155, 10, 128, 62, 14, pet_alt),
        (0, -18, 175, 58, 0, pet_sh),
    ]):
        p_pts = ellipse_points(cx + ox * scale, cy + oy * scale + sway * 0.4, rx * scale, ry * scale, n=14, rot_deg=rot, wobble=0.06)
        pd, ps = cel_shape(f"{uid}_p{pidx}", p_pts, col, base_w=2.0, shadow_boost=0.9)
        defs.append(pd)
        parts.append(ps)

    # Main central curled cradle petal with soft inner ribs & shadow
    main_pts = [
        (cx - 265 * scale, cy + 6 * scale + sway),
        (cx - 155 * scale, cy - 42 * scale),
        (cx, cy - 48 * scale),
        (cx + 155 * scale, cy - 40 * scale),
        (cx + 265 * scale, cy + 10 * scale - sway),
        (cx + 190 * scale, cy + 58 * scale),
        (cx, cy + 66 * scale),
        (cx - 190 * scale, cy + 56 * scale),
    ]
    md, ms = cel_shape(
        f"{uid}_pmain",
        main_pts,
        pet_main,
        shadow_svg=f'<ellipse cx="{fmt(cx)}" cy="{fmt(cy + 28 * scale)}" rx="{fmt(210 * scale)}" ry="{fmt(42 * scale)}" fill="{pet_sh}" opacity="0.54"/>',
        extra_inside_svg=(
            tapered_polyline([(cx - 195 * scale, cy + 14 * scale), (cx - 45 * scale, cy + 4 * scale), (cx + 175 * scale, cy + 16 * scale)], 2.2, 1.4, 0.5, color=vein_col)
            + "\n"
            + tapered_polyline([(cx - 115 * scale, cy + 32 * scale), (cx + 15 * scale, cy + 26 * scale), (cx + 125 * scale, cy + 34 * scale)], 1.8, 1.2, 0.5, color=vein_col)
        ),
        base_w=2.2,
        shadow_boost=1.0,
    )
    defs.append(md)
    parts.append(ms)

    # Overlapping foreground meadow grass blades tucking the petal base & branch into the earth
    for gx, gh, glean in [(-240, 56, -18), (-205, 68, -10), (-150, 48, 8), (-68, 40, -6), (72, 42, 6), (165, 52, 12), (225, 64, 18), (262, 50, 22)]:
        g_pts = [
            (cx + (gx - 7) * scale, cy + 84 * scale),
            (cx + (gx + glean) * scale, cy + (84 - gh) * scale),
            (cx + (gx + 7) * scale, cy + 84 * scale),
        ]
        parts.append(f'<path d="{catmull_rom_path(g_pts)}" fill="{grass_col}" stroke="{ink}" stroke-width="1.3"/>')
    return "\n".join(defs), "\n".join(parts)


# ---------------------------------------------------------------------------
# Shot Frame Choreographies (All 23 Scenes / 59 Shots)
# ---------------------------------------------------------------------------
def build_shot_cel_svg(
    shot_id: str,
    frame_idx: int,
    frame_count: int,
    t_s: float,
    viseme_fn,
    rough_mode: bool = False,
) -> Tuple[str, Dict[str, Any]]:
    """
    Build the full 1920x1080 RGBA cel SVG for a given `(shot_id, frame_idx)` AND return
    scene lighting / camera metadata dict for multiplane compositing:
      - cam_pan_x, cam_pan_y, cam_zoom
      - lantern_world_xy (if night_lantern)
      - dream_blend (0..1 for S19_P03 full-canvas watercolor dream washes)
    """
    dur_s = frame_count / 30.0
    u = clamp(t_s / max(0.033, dur_s))
    defs: List[str] = []
    layers: List[str] = []
    meta: Dict[str, Any] = {
        "cam_pan_x": 0.0,
        "cam_pan_y": 0.0,
        "cam_zoom": 1.0,
        "lantern_world_xy": None,
        "dream_blend": 0.0,
        "fade_black": 0.0,
    }

    # Helper for wing oscillation
    def wing_angles(t: float, hz: float = 11.0, mode: str = "fly") -> Tuple[float, float, float, float]:
        if mode == "folded":
            return (20.0 + math.sin(t * 2.0) * 1.5, 36.0, 0.80, 0.0)
        if mode == "sleep":
            return (32.0 + math.sin(t * 1.2) * 1.0, 46.0, 0.68, 0.0)
        if mode == "brake":
            flap = math.sin(t * 2 * math.pi * 13.0)
            return (-38.0 + flap * 18.0, -10.0 + flap * 14.0, 1.08, 0.75)
        flap = math.sin(t * 2 * math.pi * hz)
        return (-12.0 + flap * 28.0, 14.0 + flap * 22.0, 1.0 + 0.07 * flap, 0.65 if hz > 8.0 else 0.0)

    # =========================================================================
    # S05 — Découverte du Champ de Coquelicots
    # =========================================================================
    if shot_id == "S05_P01":
        # Push-in camera over crest + Lili soaring then braking sharply at t=3.8..5.2s
        meta["cam_zoom"] = lerp(1.0, 1.12, smoothstep(u))
        meta["cam_pan_x"] = lerp(-28.0, 26.0, smoothstep(u))

        # Foreground swaying cel poppy clusters along lower margin
        for pidx, (px, sc, ph) in enumerate([(340, 0.72, 0.0), (1480, 0.78, 1.4), (1710, 0.62, 2.7)]):
            sw = math.sin(t_s * 2.1 + ph) * 8.0
            d, b = _draw_dynamic_poppy(f"p{pidx}", px, 1140, px + sw * 2.0, 880 - pidx * 15, scale=sc, sway_deg=sw, has_face=False)
            defs.append(d)
            layers.append(b)

        # Drifting petals in wind
        for k in range(5):
            pt = (u * 1.3 + k * 0.21) % 1.0
            px = lerp(-60, 1980, pt)
            py = 240 + k * 115 + math.sin(pt * 9.0 + k) * 48
            rot = pt * 260 + k * 40
            p_pts = ellipse_points(px, py, 16, 10, n=10, rot_deg=rot)
            layers.append(f'<path d="{catmull_rom_path(p_pts)}" fill="{PALETTE["poppy_red"]}" stroke="{PALETTE["ink"]}" stroke-width="1.4" opacity="0.88"/>')

        # Lili trajectory: fast entry -> sharp air brake at t=3.8s -> hover awe
        brake_t = smoothstep((t_s - 3.6) / 1.4)
        fly_u = clamp(t_s / 4.2)
        lx, ly = cubic_bezier_pt((180, 520), (540, 320), (880, 460), (1040, 410), ease_out_cubic(fly_u))
        ly += math.sin(t_s * 3.0) * 10.0 * brake_t
        pitch = lerp(18.0, -18.0, smoothstep((t_s - 3.4) / 0.8))
        pitch = lerp(pitch, 3.0, smoothstep((t_s - 4.8) / 1.0))
        wu, wl, wsy, wsm = wing_angles(t_s, hz=12.0, mode=("brake" if 3.4 <= t_s <= 5.2 else "fly"))
        sx_q, sy_q = impact_squash_stretch(t_s, 3.9, 0.5, 0.07)
        pose = LiliPose(
            x=lx,
            y=ly,
            scale=lerp(0.62, 1.06, ease_out_cubic(fly_u)),
            facing="three_quarter_r",
            body_pitch_deg=pitch,
            head_pitch_deg=-pitch * 0.35,
            squash_x=sx_q,
            squash_y=sy_q,
            wing_u_deg=wu,
            wing_l_deg=wl,
            wing_scale_y=wsy,
            wing_smear=wsm,
            ant_droop=lerp(0.15, -0.25, brake_t),
            hat_lag_deg=-pitch * 0.45,
            arm_pose="brake" if 3.5 <= t_s <= 5.3 else "fly",
            blink=cel_blink_state(frame_idx, [38, 128]),
            expression="emerveillement" if t_s > 3.7 else "joie",
        )
        ld, ls = render_lili_dynamic_fragment(pose, "lili_s05p1")
        defs.append(ld)
        layers.append(ls)

    elif shot_id == "S05_P02":
        # Macro awe close-up "Wow..."
        meta["cam_zoom"] = lerp(1.0, 1.07, smoothstep(u))
        vis = viseme_fn("lili", frame_idx, 2)
        wu, wl, wsy, wsm = wing_angles(t_s, hz=9.5, mode="fly")
        hover_y = math.sin(t_s * 2.4) * 14.0
        pose = LiliPose(
            x=940.0,
            y=565.0 + hover_y,
            scale=1.62,
            facing="three_quarter_r",
            body_pitch_deg=math.sin(t_s * 1.6) * 3.5,
            head_pitch_deg=-4.0 + math.sin(t_s * 1.6) * 2.0,
            squash_x=1.0 + 0.02 * math.sin(t_s * 2.4),
            squash_y=1.0 - 0.02 * math.sin(t_s * 2.4),
            wing_u_deg=wu,
            wing_l_deg=wl,
            wing_scale_y=wsy,
            wing_smear=0.35,
            ant_droop=-0.22,
            hat_lag_deg=math.sin(t_s * 2.4 - 0.5) * 4.5,
            arm_pose="wonder_cheeks",
            blink=cel_blink_state(frame_idx, [22, 92]),
            look_dx=4.0,
            expression="emerveillement",
            viseme=vis.viseme,
            is_speaking=vis.is_speaking,
        )
        ld, ls = render_lili_dynamic_fragment(pose, "lili_s05p2")
        defs.append(ld)
        layers.append(ls)

    elif shot_id == "S05_P03":
        # Low-angle slalom between towering waving poppy stems
        meta["cam_pan_x"] = lerp(-55.0, 55.0, smoothstep(u))
        meta["cam_pan_y"] = math.sin(u * math.pi) * -18.0

        # Draw back stems (behind Lili) and front stems (in front of Lili)
        def add_giant_stem(idx: int, sx_base: float, bend_amp: float, phase: float, front: bool) -> None:
            sw = math.sin(t_s * 2.3 + phase) * bend_amp
            d, b = _draw_dynamic_poppy(f"st{idx}", sx_base, 1140, sx_base + sw * 2.5, 160 + (idx % 2) * 80, scale=1.35 if front else 1.05, sway_deg=sw, has_face=False)
            defs.append(d)
            layers.append(b)

        add_giant_stem(0, 420, 9.0, 0.2, front=False)
        add_giant_stem(1, 1020, 12.0, 1.3, front=False)
        add_giant_stem(2, 1540, 10.0, 2.4, front=False)

        # Lili S-curve dodge around center stem
        lx, ly = cubic_bezier_pt((160, 740), (620, 320), (1220, 820), (1740, 420), u)
        tx, ty = cubic_bezier_tangent((160, 740), (620, 320), (1220, 820), (1740, 420), u)
        bank_deg = clamp(ty * 0.032, -26.0, 26.0)
        sc_dyn = 0.85 + 0.30 * math.sin(u * math.pi)
        wu, wl, wsy, wsm = wing_angles(t_s, hz=13.0, mode="fly")
        pose = LiliPose(
            x=lx,
            y=ly,
            scale=sc_dyn,
            facing="three_quarter_r",
            body_pitch_deg=bank_deg,
            head_pitch_deg=-bank_deg * 0.3,
            squash_x=1.03,
            squash_y=0.97,
            wing_u_deg=wu,
            wing_l_deg=wl,
            wing_scale_y=wsy,
            wing_smear=wsm,
            hat_lag_deg=-bank_deg * 0.4,
            arm_pose="fly",
            blink=cel_blink_state(frame_idx, [54, 148]),
            expression="joie",
        )
        ld, ls = render_lili_dynamic_fragment(pose, "lili_s05p3")
        defs.append(ld)
        layers.append(ls)

        add_giant_stem(3, 740, 13.5, 0.8, front=True)
        add_giant_stem(4, 1320, 11.0, 2.9, front=True)

    # =========================================================================
    # S06 — Rencontre, Atterrissage & Butinage Coquelicots
    # =========================================================================
    elif shot_id == "S06_P01":
        # Approach, brake, physical landing on petal (t=2.40s) with >=12px dip & bounce
        t_impact = 2.40
        dip = impact_dip_curve(t_s, t_impact, dip_px=26.0)
        sw1 = math.sin(t_s * 1.7) * 4.5
        sw2 = math.sin(t_s * 1.5 + 1.4) * 5.0
        meta["cam_pan_x"] = lerp(-24.0, 0.0, clamp(t_s / 2.6))
        meta["cam_pan_y"] = dip * 0.25

        # Coquelicot 2 (companion on right)
        d2, b2 = _draw_dynamic_poppy("pop2", 1500, 1140, 1470 + sw2, 430, scale=1.18, sway_deg=sw2, mood="smile")
        defs.append(d2)
        layers.append(b2)

        # Hero Coquelicot 1 (center-right)
        p1_x, p1_y = 1140.0 + sw1, 510.0
        d1, b1 = _draw_dynamic_poppy("pop1", 1180, 1140, p1_x, p1_y, scale=1.35, petal_dip_px=dip, sway_deg=sw1, mood="smile")
        defs.append(d1)
        layers.append(b1)

        # Lili flight -> landing on hero left petal near (p1_x - 102, p1_y - 26 + dip)
        land_x = p1_x - 102.0
        land_y = p1_y - 28.0 + dip * 1.12
        if t_s < t_impact:
            ft = ease_out_cubic(t_s / t_impact)
            lx, ly = cubic_bezier_pt((240, 340), (620, 260), (880, 410), (land_x, land_y), ft)
            pitch = lerp(14.0, -18.0, smoothstep((t_s - 1.3) / 1.0))
            wu, wl, wsy, wsm = wing_angles(t_s, hz=12.0, mode=("brake" if t_s > 1.3 else "fly"))
            arm_p = "brake" if t_s > 1.2 else "fly"
            sx_q, sy_q = 1.03, 0.97
        else:
            dt_land = t_s - t_impact
            lx = land_x
            ly = land_y
            # Wobble balance settling into happy perch
            pitch = math.exp(-dt_land * 2.2) * math.sin(dt_land * 11.0) * 12.0
            sx_q, sy_q = impact_squash_stretch(t_s, t_impact, duration=0.55, max_squash=0.10)
            wu, wl, wsy, wsm = wing_angles(t_s, hz=4.0, mode=("fly" if dt_land < 1.3 else "folded"))
            arm_p = "brake" if dt_land < 1.1 else "default"

        pose = LiliPose(
            x=lx,
            y=ly,
            scale=0.92,
            facing="three_quarter_r",
            body_pitch_deg=pitch,
            head_pitch_deg=-pitch * 0.4,
            squash_x=sx_q,
            squash_y=sy_q,
            wing_u_deg=wu,
            wing_l_deg=wl,
            wing_scale_y=wsy,
            wing_smear=wsm,
            hat_lag_deg=-pitch * 0.5,
            arm_pose=arm_p,
            blink=cel_blink_state(frame_idx, [52, 138]),
            expression="joie",
        )
        ld, ls = render_lili_dynamic_fragment(pose, "lili_s06p1")
        defs.append(ld)
        layers.append(ls)

    elif shot_id == "S06_P02":
        # Stable 180° rule dialogue: Lili perched left third, Coquelicot 1 & 2 right
        v_lili = viseme_fn("lili", frame_idx, 2)
        v_c1 = viseme_fn("coquelicot_1", frame_idx, 2)
        v_c2 = viseme_fn("coquelicot_2", frame_idx, 2)

        sw1 = math.sin(t_s * 1.8) * 5.0 + (4.0 * math.sin(t_s * 6.0) if v_c1.is_speaking else 0.0)
        sw2 = math.sin(t_s * 1.6 + 1.5) * 5.5 + (4.0 * math.sin(t_s * 6.5) if v_c2.is_speaking else 0.0)

        d2, b2 = _draw_dynamic_poppy(
            "pop2", 1520, 1140, 1485 + sw2, 435, scale=1.22, sway_deg=sw2,
            mood=("laugh" if v_c2.is_speaking else "smile"), viseme=v_c2.viseme, is_speaking=v_c2.is_speaking,
        )
        defs.append(d2)
        layers.append(b2)

        p1_x, p1_y = 1090.0 + sw1 * 0.6, 515.0
        d1, b1 = _draw_dynamic_poppy(
            "pop1", 1130, 1140, p1_x, p1_y, scale=1.35, petal_dip_px=13.0, sway_deg=sw1,
            mood=("laugh" if v_c1.is_speaking else "smile"), viseme=v_c1.viseme, is_speaking=v_c1.is_speaking,
        )
        defs.append(d1)
        layers.append(b1)

        bob = math.sin(t_s * 4.5) * 3.0 if v_lili.is_speaking else math.sin(t_s * 1.8) * 1.5
        wu, wl, wsy, _ = wing_angles(t_s, mode="folded")
        pose = LiliPose(
            x=p1_x - 106.0,
            y=p1_y - 24.0 + bob,
            scale=0.95,
            facing="three_quarter_r",
            body_pitch_deg=math.sin(t_s * 2.2) * 3.5,
            head_pitch_deg=math.sin(t_s * 3.1) * 3.0 if v_lili.is_speaking else 2.0,
            wing_u_deg=wu,
            wing_l_deg=wl,
            wing_scale_y=wsy,
            arm_pose="heart" if v_lili.is_speaking else "basket_hold",
            pollen_fill=0.0,
            blink=cel_blink_state(frame_idx, [44, 156, 282, 358]),
            expression="joie",
            viseme=v_lili.viseme,
            is_speaking=v_lili.is_speaking,
        )
        ld, ls = render_lili_dynamic_fragment(pose, "lili_s06p2")
        defs.append(ld)
        layers.append(ls)

    elif shot_id == "S06_P03":
        # Careful pollen harvest (pollen_fill 0->1) -> push-off takeoff & petal rebound (t=5.60s)
        t_takeoff = 5.60
        dip = rebound_curve(t_s, t_takeoff, initial_dip=14.0)
        sw = math.sin(t_s * 1.7) * 4.0
        meta["cam_zoom"] = lerp(1.0, 1.09, smoothstep(clamp(t_s / 4.8))) - 0.08 * smoothstep((t_s - t_takeoff) / 2.0)

        p1_x, p1_y = 1040.0 + sw, 520.0
        d1, b1 = _draw_dynamic_poppy("pop1", 1080, 1140, p1_x, p1_y, scale=1.45, petal_dip_px=dip, sway_deg=sw, mood="smile")
        defs.append(d1)
        layers.append(b1)

        # Floating golden pollen motes on takeoff
        if t_s >= t_takeoff - 0.1:
            dt_t = t_s - (t_takeoff - 0.1)
            for k in range(10):
                px = p1_x - 60 + k * 22 + math.sin(dt_t * 4.0 + k) * 18
                py = p1_y - 20 - dt_t * (55 + k * 9)
                op = clamp(1.0 - dt_t / 2.1)
                layers.append(f'<circle cx="{fmt(px)}" cy="{fmt(py)}" r="{fmt(3.2 + (k % 3))}" fill="{PALETTE["pollen"]}" stroke="{PALETTE["ink_soft"]}" stroke-width="1.0" opacity="{fmt(op)}"/>')

        pol_fill = clamp(t_s / 5.0)
        if t_s < t_takeoff:
            # Foraging on petal
            forage_u = clamp(t_s / 5.0)
            lx = p1_x - 100.0 + math.sin(forage_u * math.pi) * 20.0
            ly = p1_y - 26.0 + dip * 0.95
            pitch = 16.0 * math.sin(forage_u * math.pi)
            sx_q, sy_q = (1.06, 0.94) if t_s > t_takeoff - 0.18 else (1.0, 1.0)
            wu, wl, wsy, wsm = wing_angles(t_s, hz=6.0, mode="fly")
            arm_p = "forage_reach" if t_s < 5.1 else "basket_hold"
            act_t = (t_s * 0.7) % 1.0
        else:
            # Energetic takeoff up-right
            ft = ease_in_out_cubic(clamp((t_s - t_takeoff) / (dur_s - t_takeoff)))
            lx, ly = cubic_bezier_pt((p1_x - 76, p1_y - 24), (p1_x + 40, p1_y - 200), (1440, 260), (1880, 180), ft)
            pitch = lerp(-8.0, 20.0, clamp(ft * 2.0))
            sx_q, sy_q = impact_squash_stretch(t_s, t_takeoff, 0.4, 0.08)
            wu, wl, wsy, wsm = wing_angles(t_s, hz=13.0, mode="fly")
            arm_p = "basket_hold"
            act_t = 0.0

        pose = LiliPose(
            x=lx,
            y=ly,
            scale=1.02,
            facing="three_quarter_r",
            body_pitch_deg=pitch,
            squash_x=sx_q,
            squash_y=sy_q,
            wing_u_deg=wu,
            wing_l_deg=wl,
            wing_scale_y=wsy,
            wing_smear=wsm,
            arm_pose=arm_p,
            action_t=act_t,
            pollen_fill=pol_fill,
            blink=cel_blink_state(frame_idx, [62, 134]),
            expression="joie",
        )
        ld, ls = render_lili_dynamic_fragment(pose, "lili_s06p3")
        defs.append(ld)
        layers.append(ls)

    # =========================================================================
    # S13 — La Fleur Fatiguée (Fleur Rose) — ZERO LUMINOUS FADE!
    # =========================================================================
    elif shot_id == "S13_P01":
        # Discovery of wilted pink flower rooted on the sunlit green grassy riverbank (NOT river water!)
        meta["cam_pan_x"] = lerp(-24.0, 10.0, smoothstep(u))
        v_fl = viseme_fn("fleur_rose_fatiguee", frame_idx, 2)
        tremble = math.sin(t_s * 5.0) * 0.6 if v_fl.is_speaking else math.sin(t_s * 1.4) * 0.3

        fd, fb = _draw_organic_healing_flower(
            "frf1", 960, 605, heal_p=0.0, scale=1.10, mood="tired",
            viseme=v_fl.viseme, is_speaking=v_fl.is_speaking, tremble=tremble,
        )
        defs.append(fd)
        layers.append(fb)

        # Lili flies in worried -> brakes & descends to flower's wilted level over the green grass slope
        arr_u = ease_out_cubic(clamp(t_s / 3.4))
        lx, ly = cubic_bezier_pt((180, 250), (400, 310), (570, 380), (650, 410), arr_u)
        ly += math.sin(t_s * 2.3) * 8.0
        wu, wl, wsy, wsm = wing_angles(t_s, hz=9.5, mode=("brake" if 2.0 <= t_s <= 3.5 else "fly"))
        pose = LiliPose(
            x=lx,
            y=ly,
            scale=0.94,
            facing="three_quarter_r",
            body_pitch_deg=lerp(12.0, 4.0, arr_u),
            head_pitch_deg=8.0,
            wing_u_deg=wu,
            wing_l_deg=wl,
            wing_scale_y=wsy,
            wing_smear=wsm,
            ant_droop=0.45,
            arm_pose="heart" if t_s > 3.2 else "basket_hold",
            pollen_fill=0.75,
            blink=cel_blink_state(frame_idx, [74, 210, 304]),
            expression="inquietude",
        )
        ld, ls = render_lili_dynamic_fragment(pose, "lili_s13p1")
        defs.append(ld)
        layers.append(ls)

    elif shot_id == "S13_P02":
        # Close-up scoop from basket & physical pouring of golden pollen grains onto grassy bank flower
        v_lili = viseme_fn("lili", frame_idx, 2)
        heal_stir = clamp((t_s - 5.4) / 1.2) * 0.08  # Slight stirring only as pollen touches
        fd, fb = _draw_organic_healing_flower("frf2", 960, 610, heal_p=heal_stir, scale=1.18, mood="tired")
        defs.append(fd)
        layers.append(fb)

        # Lili reaches into basket (t=1.8..3.4s) then pours pollen onto pistil (t=3.4..6.6s)
        if t_s < 2.2:
            arm_p, act_t, lx, ly = "basket_hold", 0.0, 635.0, 365.0
        elif t_s < 3.6:
            arm_p = "forage_reach"
            act_t = clamp((t_s - 2.2) / 1.4)
            lx, ly = 655.0, 360.0
        else:
            arm_p = "basket_pour"
            act_t = clamp((t_s - 3.6) / 3.0)
            lx, ly = lerp(655.0, 740.0, smoothstep(act_t)), lerp(360.0, 330.0, smoothstep(act_t))

        ly += math.sin(t_s * 2.8) * 7.0
        wu, wl, wsy, _ = wing_angles(t_s, hz=9.5, mode="fly")
        pose = LiliPose(
            x=lx,
            y=ly,
            scale=1.10,
            facing="three_quarter_r",
            body_pitch_deg=12.0 if arm_p == "basket_pour" else 4.0,
            head_pitch_deg=10.0 if arm_p == "basket_pour" else 2.0,
            wing_u_deg=wu,
            wing_l_deg=wl,
            wing_scale_y=wsy,
            wing_smear=0.4,
            ant_droop=0.10,
            arm_pose=arm_p,
            action_t=act_t,
            pollen_fill=0.75,
            blink=cel_blink_state(frame_idx, [64, 152]),
            expression="tendresse" if t_s > 2.5 else "inquietude",
            viseme=v_lili.viseme,
            is_speaking=v_lili.is_speaking,
        )
        ld, ls = render_lili_dynamic_fragment(pose, "lili_s13p2")
        defs.append(ld)
        layers.append(ls)

    elif shot_id == "S13_P03":
        # Continuous organic cel transformation (t=0..5.6s silent Ma): stem -> leaves -> petals -> thank you!
        v_fl = viseme_fn("fleur_rose_fatiguee", frame_idx, 2)
        heal_p = clamp((t_s + 0.35) / 5.5)  # Reaches 1.0 right before flower speaks at t=5.6s!
        meta["cam_pan_y"] = lerp(24.0, -24.0, smoothstep(clamp(t_s / 5.5)))

        fd, fb = _draw_organic_healing_flower(
            "frf3", 960, 608, heal_p=heal_p, scale=1.14,
            mood=("laugh" if heal_p > 0.85 else "smile"),
            viseme=v_fl.viseme, is_speaking=v_fl.is_speaking,
        )
        defs.append(fd)
        layers.append(fb)

        # Lili pulls back in amazed joy as flower rises
        back_u = smoothstep((t_s - 1.5) / 3.5)
        lx = lerp(690.0, 560.0, back_u)
        ly = lerp(360.0, 310.0, back_u) + math.sin(t_s * 3.0) * 10.0
        wu, wl, wsy, _ = wing_angles(t_s, hz=10.0, mode="fly")
        pose = LiliPose(
            x=lx,
            y=ly,
            scale=1.02,
            facing="three_quarter_r",
            body_pitch_deg=lerp(6.0, -8.0, back_u),
            wing_u_deg=wu,
            wing_l_deg=wl,
            wing_scale_y=wsy,
            wing_smear=0.45,
            arm_pose="wonder_cheeks" if 2.6 < t_s < 5.6 else "basket_hold",
            pollen_fill=0.42,
            blink=cel_blink_state(frame_idx, [58, 184]),
            expression="emerveillement" if heal_p < 0.85 else "joie",
        )
        ld, ls = render_lili_dynamic_fragment(pose, "lili_s13p3")
        defs.append(ld)
        layers.append(ls)

    # =========================================================================
    # S19 — La Nuit Étoilée & Lanterne (ZERO FLAT MEDALLIONS!)
    # =========================================================================
    elif shot_id == "S19_P01":
        # Hand-drawn twinkling stars + firefly wake-up + night swaying petal/grass
        meta["cam_pan_x"] = lerp(0.0, 26.0, smoothstep((t_s - 2.0) / 4.2))
        for si, (sx_p, sy_p, freq, ph) in enumerate([
            (220, 110, 1.4, 0.2), (480, 72, 1.9, 1.1), (740, 140, 1.2, 2.3),
            (1160, 88, 1.7, 0.7), (1440, 155, 1.5, 1.8), (1710, 96, 2.1, 2.9),
            (360, 210, 1.3, 1.6), (1600, 230, 1.8, 0.4),
        ]):
            tw = 0.45 + 0.55 * (0.5 + 0.5 * math.sin(t_s * freq * math.pi + ph))
            r = 4.0 + 4.5 * tw
            layers.append(
                f'<path d="M {fmt(sx_p)},{fmt(sy_p - r)} Q {fmt(sx_p + 1)},{fmt(sy_p - 1)} {fmt(sx_p + r)},{fmt(sy_p)} '
                f'Q {fmt(sx_p + 1)},{fmt(sy_p + 1)} {fmt(sx_p)},{fmt(sy_p + r)} '
                f'Q {fmt(sx_p - 1)},{fmt(sy_p + 1)} {fmt(sx_p - r)},{fmt(sy_p)} '
                f'Q {fmt(sx_p - 1)},{fmt(sy_p - 1)} {fmt(sx_p)},{fmt(sy_p - r)} Z" fill="#FFF4C8" opacity="{fmt(tw)}"/>'
            )

        # Resting moonlit organic multi-petal blossom tucked softly into meadow grass
        sw = math.sin(t_s * 1.4) * 3.0
        bd, bs = _draw_organic_petal_bed("nbed", 860, 845, sway=sw, night=True, scale=1.0)
        defs.append(bd)
        layers.append(bs)

        # Lili wakes from sleep_curl -> sits up following firefly
        wake_u = smoothstep((t_s - 2.4) / 2.2)
        lx = lerp(840.0, 860.0, wake_u)
        ly = lerp(765.0, 735.0, wake_u)
        blink_s = "closed" if t_s < 2.8 else cel_blink_state(frame_idx, [88, 146])
        wu, wl, wsy, _ = wing_angles(t_s, mode=("sleep" if wake_u < 0.4 else "folded"))
        pose = LiliPose(
            x=lx,
            y=ly,
            scale=1.06,
            facing="three_quarter_r",
            body_pitch_deg=lerp(22.0, 2.0, wake_u),
            head_pitch_deg=lerp(12.0, -4.0, wake_u),
            wing_u_deg=wu,
            wing_l_deg=wl,
            wing_scale_y=wsy,
            ant_droop=lerp(0.65, 0.0, wake_u),
            arm_pose="sleep_curl" if wake_u < 0.4 else "default",
            blink=blink_s,
            look_dx=math.sin(t_s * 1.5) * 4.5,
            expression="sleep" if wake_u < 0.35 else "joie",
        )
        ld, ls = render_lili_dynamic_fragment(pose, "lili_s19p1")
        defs.append(ld)
        layers.append(ls)

        # Firefly curve waking Lili
        ff_x, ff_y = cubic_bezier_pt((280, 560), (760, 460), (1120, 620), (1680, 410), smoothstep(u))
        ff_y += math.sin(t_s * 5.2) * 28.0
        layers.append(f'<circle cx="{fmt(ff_x)}" cy="{fmt(ff_y)}" r="16" fill="{PALETTE["lantern_glow"]}" opacity="0.28"/>')
        layers.append(f'<circle cx="{fmt(ff_x)}" cy="{fmt(ff_y)}" r="5.5" fill="{PALETTE["lantern_core"]}" stroke="{PALETTE["ink"]}" stroke-width="1.2"/>')
        meta["lantern_world_xy"] = (ff_x, ff_y, 0.35)

    elif shot_id == "S19_P02":
        # Lantern ignite + back view river & shooting star + map inspection under physical lantern light
        v_lili = viseme_fn("lili", frame_idx, 2)
        meta["cam_zoom"] = lerp(1.06, 1.0, smoothstep(u))

        # Twinkling stars + shooting star arc at t=2.2..3.8s
        for si, (sx_p, sy_p, ph) in enumerate([(260, 120, 0.3), (580, 88, 1.2), (1040, 102, 2.0), (1490, 130, 0.9), (1740, 84, 1.7)]):
            tw = 0.5 + 0.5 * math.sin(t_s * 3.0 + ph)
            r = 4.0 + 3.5 * tw
            layers.append(f'<circle cx="{fmt(sx_p)}" cy="{fmt(sy_p)}" r="{fmt(r * 0.55)}" fill="#FFF4C8" opacity="{fmt(tw)}"/>')

        if 2.1 <= t_s <= 3.9:
            su = clamp((t_s - 2.1) / 1.8)
            st_x = lerp(1380.0, 920.0, su)
            st_y = lerp(90.0, 260.0, su)
            tail_x = lerp(st_x + 120, st_x, 0.1)
            tail_y = lerp(st_y - 45, st_y, 0.1)
            layers.append(
                f'<line x1="{fmt(tail_x)}" y1="{fmt(tail_y)}" x2="{fmt(st_x)}" y2="{fmt(st_y)}" stroke="#FFF7D8" stroke-width="3.2" stroke-linecap="round" opacity="{fmt(math.sin(su * math.pi))}"/>'
            )

        # View transition: three_quarter_r ignite (0..3.6s) -> back contemplation (3.6..7.2s) -> three_quarter_r map/speech (7.2..10.2s)
        if t_s < 3.6:
            facing = "three_quarter_r"
            arm_p = "hold_lantern"
            lx, ly = 720.0, 620.0
            lan_wx, lan_wy = lx + 88, ly + 46
        elif t_s < 7.2:
            facing = "back"
            arm_p = "hold_lantern"
            lx, ly = lerp(720.0, 780.0, smoothstep((t_s - 3.6) / 3.6)), 615.0
            lan_wx, lan_wy = lx + 78, ly + 34
        else:
            facing = "three_quarter_r"
            arm_p = "read_map" if v_lili.is_speaking else "hold_lantern"
            lx, ly = 780.0, 615.0
            lan_wx, lan_wy = lx + 88, ly + 46

        swing = math.sin(t_s * 2.3) * 7.0
        lit_pow = smoothstep(t_s / 1.4)
        meta["lantern_world_xy"] = (lan_wx, lan_wy, 0.95 * lit_pow)
        wu, wl, wsy, _ = wing_angles(t_s, mode="folded")
        pose = LiliPose(
            x=lx,
            y=ly,
            scale=1.08,
            facing=facing,
            body_pitch_deg=math.sin(t_s * 1.4) * 2.5,
            wing_u_deg=wu,
            wing_l_deg=wl,
            wing_scale_y=wsy,
            lantern_swing_deg=swing,
            arm_pose=arm_p,
            blink=cel_blink_state(frame_idx, [42, 168, 254]),
            expression="joie" if not v_lili.is_speaking else "joie",
            viseme=v_lili.viseme,
            is_speaking=v_lili.is_speaking,
            light_mode="night_lantern",
        )
        ld, ls = render_lili_dynamic_fragment(pose, "lili_s19p2")
        defs.append(ld)
        layers.append(ls)

        # If reading map, also draw physical lantern perched beside her illuminating the map!
        if arm_p == "read_map":
            layers.append(_draw_dynamic_lantern(lx + 148, ly + 72, swing_deg=swing * 0.3, lit=1.0))

    elif shot_id == "S19_P03":
        # Full-canvas dreamy watercolor sequence (NO glued medallions!) + still life + lantern flight
        meta["cam_pan_x"] = lerp(-20.0, 35.0, smoothstep(u))
        if t_s < 3.0:
            # Nocturnal dreaming look
            wu, wl, wsy, _ = wing_angles(t_s, mode="folded")
            pose = LiliPose(
                x=740.0, y=620.0, scale=1.12, facing="three_quarter_r",
                wing_u_deg=wu, wing_l_deg=wl, wing_scale_y=wsy,
                arm_pose="hold_lantern", lantern_swing_deg=math.sin(t_s * 2.0) * 5.0,
                blink=cel_blink_state(frame_idx, [38]), expression="serenite",
                light_mode="night_lantern",
            )
            ld, ls = render_lili_dynamic_fragment(pose, "lili_s19p3a")
            defs.append(ld)
            layers.append(ls)
            meta["lantern_world_xy"] = (832.0, 666.0, 0.90)
            meta["dream_blend"] = smoothstep((t_s - 2.0) / 1.0) * 0.5
        elif t_s < 10.8:
            # Full-canvas watercolor dream (sunflowers / lily-of-the-valley / sakura) with drifting cel petals & pastel butterfly
            meta["dream_blend"] = 1.0 - smoothstep((t_s - 9.8) / 1.0)
            du = (t_s - 3.0) / 7.8
            # Drifting sakura & sunflower petals across entire screen
            for k in range(12):
                px = (k * 175 + du * (420 + (k % 3) * 140)) % 2040 - 60
                py = ((k * 97 + du * 360) % 1140) - 30 + math.sin(du * 12.0 + k) * 32
                col = PALETTE["pink_flower"] if k % 2 == 0 else PALETTE["pollen"]
                p_pts = ellipse_points(px, py, 14, 9, n=10, rot_deg=du * 240 + k * 30)
                layers.append(f'<path d="{catmull_rom_path(p_pts)}" fill="{col}" stroke="{PALETTE["ink"]}" stroke-width="1.3" opacity="0.88"/>')
            # Pastel blue butterfly fluttering gracefully across the dream canvas
            bx_d, by_d = cubic_bezier_pt((320, 680), (760, 340), (1180, 620), (1640, 320), smoothstep(du))
            wing_f = 0.55 + 0.45 * math.sin(t_s * 11.0)
            for sx_b in (-1.0, 1.0):
                bw_pts = ellipse_points(bx_d + sx_b * 28 * wing_f, by_d - 8, 30 * wing_f, 22, n=12, rot_deg=-20 * sx_b)
                layers.append(f'<path d="{catmull_rom_path(bw_pts)}" fill="{PALETTE["butterfly_pastel_blue"]}" stroke="{PALETTE["ink"]}" stroke-width="1.8"/>')
            layers.append(f'<ellipse cx="{fmt(bx_d)}" cy="{fmt(by_d)}" rx="5" ry="18" fill="{PALETTE["velvet_brown"]}" stroke="{PALETTE["ink"]}" stroke-width="1.5"/>')
        elif t_s < 13.8:
            # Poetic still life grounded on a full-height mossy wooden ledge extending cleanly to bottom y=1085
            meta["dream_blend"] = 0.0
            tx, ty = 960.0, 735.0
            # Grounded mossy wooden table/ledge reaching bottom edge (NEVER floating!)
            ledge_pts = [(220, ty + 34), (660, ty + 16), (1260, ty + 18), (1700, ty + 38), (1840, 1088), (80, 1088)]
            lg_d, lg_s = cel_shape(
                "st_ledge", ledge_pts, "#5B4A3E",
                shadow_svg=f'<path d="M 80,{fmt(ty + 86)} L 1840,{fmt(ty + 86)} L 1840,1095 L 80,1095 Z" fill="#32261F" opacity="0.78"/>',
                extra_inside_svg=(
                    f'<ellipse cx="{fmt(tx + 280)}" cy="{fmt(ty + 52)}" rx="185" ry="44" fill="{PALETTE["lantern_glow"]}" opacity="0.24"/>'
                    + tapered_polyline([(420, ty + 58), (880, ty + 48), (1440, ty + 58)], 2.4, 1.5, 0.7, color="#3A2D24")
                    + tapered_polyline([(360, ty + 150), (960, ty + 142), (1540, ty + 156)], 2.6, 1.6, 0.7, color="#2D221B")
                ),
                base_w=2.4, shadow_boost=1.2,
            )
            defs.append(lg_d)
            layers.append(lg_s)
            # Mossy night grass tufts grounding the bottom foreground edge of the wooden ledge
            for gx, gh, glean in [(310, 96, -16), (380, 118, -8), (470, 82, 10), (610, 68, -8), (820, 62, 6), (1120, 66, -10), (1380, 88, 12), (1510, 112, 16), (1590, 94, 22)]:
                layers.append(f'<path d="{catmull_rom_path([(gx - 9, 1086), (gx + glean, 1086 - gh), (gx + 9, 1086)])}" fill="#283C34" stroke="#182226" stroke-width="1.4"/>')
            # Soft drawn contact shadows directly on tabletop
            layers.append(f'<ellipse cx="{fmt(tx - 10)}" cy="{fmt(ty + 46)}" rx="180" ry="26" fill="#2A201B" opacity="0.48"/>')
            layers.append(f'<ellipse cx="{fmt(tx - 185)}" cy="{fmt(ty + 36)}" rx="115" ry="22" fill="#2A201B" opacity="0.52"/>')
            # Folded travel map with creases, route & compass rose
            m_pts = [(tx - 210, ty + 8), (tx - 10, ty - 14), (tx + 170, ty + 24), (tx + 10, ty + 68), (tx - 190, ty + 56)]
            md, ms = cel_shape(
                "st_map", m_pts, PALETTE["map_paper"],
                shadow_svg=f'<path d="M {fmt(tx - 10)},{fmt(ty - 14)} L {fmt(tx + 180)},{fmt(ty + 24)} L {fmt(tx + 10)},{fmt(ty + 72)} L {fmt(tx - 10)},{fmt(ty + 72)} Z" fill="{PALETTE["map_shadow"]}" opacity="0.45"/>',
                extra_inside_svg=(
                    f'<line x1="{fmt(tx - 10)}" y1="{fmt(ty - 12)}" x2="{fmt(tx + 4)}" y2="{fmt(ty + 64)}" stroke="{PALETTE["ink_soft"]}" stroke-width="1.5" opacity="0.6"/>'
                    f'<path d="M {fmt(tx - 150)},{fmt(ty + 36)} Q {fmt(tx - 40)},{fmt(ty + 8)} {fmt(tx + 95)},{fmt(ty + 24)}" fill="none" stroke="{PALETTE["poppy_red"]}" stroke-width="2.4" stroke-dasharray="6 4"/>'
                    f'<circle cx="{fmt(tx + 102)}" cy="{fmt(ty + 26)}" r="5" fill="{PALETTE["poppy_red"]}"/>'
                ),
                base_w=2.2, shadow_boost=1.0,
            )
            defs.append(md)
            layers.append(ms)
            # Straw hat seated directly ON the tabletop beside the map (brim resting flush at ty+42)
            hd, hs = _draw_straw_hat(tx - 185, ty + 42, facing="three_quarter_r", tilt_deg=-2.0, hat_scale=1.12, uid="st_hat", show_antennae=False)
            defs.append(hd)
            layers.append(hs)
            # Miel de fleurs jar on right
            jx, jy = tx + 175, ty - 14
            j_pts = [(jx - 48, jy - 44), (jx + 48, jy - 44), (jx + 56, jy - 12), (jx + 52, jy + 62), (jx, jy + 70), (jx - 52, jy + 62), (jx - 56, jy - 12)]
            jd, js = cel_shape(
                "st_jar", j_pts, PALETTE["honey_liquid"],
                extra_inside_svg=(
                    f'<rect x="{fmt(jx - 40)}" y="{fmt(jy - 8)}" width="80" height="46" rx="5" fill="{PALETTE["paper"]}" stroke="{PALETTE["ink"]}" stroke-width="1.8"/>'
                    f'<text x="{fmt(jx)}" y="{fmt(jy + 13)}" text-anchor="middle" font-family="Georgia, serif" font-size="13" font-weight="bold" fill="{PALETTE["ink"]}">Miel</text>'
                    f'<text x="{fmt(jx)}" y="{fmt(jy + 30)}" text-anchor="middle" font-family="Georgia, serif" font-size="12" fill="{PALETTE["leather"]}">de fleurs</text>'
                ),
                base_w=2.3, shadow_boost=1.1,
            )
            defs.append(jd)
            layers.append(js)
            layers.append(_draw_dynamic_lantern(tx + 288, ty + 6, swing_deg=0.0, lit=1.0))
            meta["lantern_world_xy"] = (tx + 288, ty + 6, 0.95)
        else:
            # Calm nocturnal flight G->D carrying oscillating warm lantern
            fu = clamp((t_s - 13.8) / (dur_s - 13.8))
            lx, ly = cubic_bezier_pt((340, 620), (780, 510), (1240, 560), (1760, 440), smoothstep(fu))
            swing = math.sin(t_s * 2.8) * 11.0
            wu, wl, wsy, wsm = wing_angles(t_s, hz=9.5, mode="fly")
            pose = LiliPose(
                x=lx, y=ly, scale=0.92, facing="three_quarter_r",
                body_pitch_deg=10.0, wing_u_deg=wu, wing_l_deg=wl, wing_scale_y=wsy, wing_smear=wsm,
                arm_pose="hold_lantern", lantern_swing_deg=swing,
                blink=cel_blink_state(frame_idx, [450]), expression="serenite",
                light_mode="night_lantern",
            )
            ld, ls = render_lili_dynamic_fragment(pose, "lili_s19p3b")
            defs.append(ld)
            layers.append(ls)
            meta["lantern_world_xy"] = (lx + 86, ly + 46, 0.95)

    # =========================================================================
    # S01 — Opening & Prairie des Ruches
    # =========================================================================
    elif shot_id == "S01_P01":
        meta["cam_zoom"] = lerp(1.0, 1.08, smoothstep(u))
        meta["cam_pan_x"] = lerp(-25.0, 20.0, smoothstep(u))
        # Distant morning birds V-arcs in upper-right sky (clear of upper-left calligraphic title!)
        for bi in range(4):
            bx_b = lerp(1020 + bi * 95, 1740 + bi * 70, u)
            by_b = 148 + bi * 26 + math.sin(t_s * 3.0 + bi) * 14
            flap = math.sin(t_s * 9.0 + bi * 1.1) * 9.0
            layers.append(f'<path d="M {fmt(bx_b - 18)},{fmt(by_b + flap)} Q {fmt(bx_b - 8)},{fmt(by_b - 6)} {fmt(bx_b)},{fmt(by_b)} Q {fmt(bx_b + 8)},{fmt(by_b - 6)} {fmt(bx_b + 18)},{fmt(by_b + flap)}" fill="none" stroke="{PALETTE["ink_soft"]}" stroke-width="2.2" stroke-linecap="round"/>')
        # Hive bees buzzing gently in distance
        for hi, (hx0, hy0, ph) in enumerate([(1320, 620, 0.0), (1480, 560, 1.3), (1220, 690, 2.5)]):
            d, b = _draw_dynamic_abeille_amie(f"hb{hi}", hx0 + math.sin(t_s * 2.2 + ph) * 32, hy0 + math.cos(t_s * 2.7 + ph) * 18, scale=0.36, wing_flap=math.sin(t_s * 28.0 + ph))
            defs.append(d)
            layers.append(b)
        # Lili entering in distance late in shot
        if t_s > 6.0:
            fu = clamp((t_s - 6.0) / 4.0)
            lx, ly = cubic_bezier_pt((180, 540), (420, 460), (620, 500), (760, 460), smoothstep(fu))
            wu, wl, wsy, wsm = wing_angles(t_s, hz=12.0, mode="fly")
            ld, ls = render_lili_dynamic_fragment(LiliPose(x=lx, y=ly, scale=lerp(0.32, 0.56, fu), facing="three_quarter_r", body_pitch_deg=12.0, wing_u_deg=wu, wing_l_deg=wl, wing_scale_y=wsy, wing_smear=wsm, arm_pose="fly", blink=cel_blink_state(frame_idx, [220])), "lili_s01p1")
            defs.append(ld)
            layers.append(ls)
        # Calligraphic sepia & gold title appearing cleanly in upper-left sky
        t_op = smoothstep((t_s - 1.2) / 1.4) * (1.0 - smoothstep((t_s - 8.2) / 1.2))
        if t_op > 0.02:
            layers.append(
                f'<g opacity="{fmt(t_op)}">'
                f'<text x="120" y="196" font-family="Georgia, \'Times New Roman\', serif" font-size="74" font-weight="bold" fill="{PALETTE["paper"]}" stroke="{PALETTE["ink"]}" stroke-width="2.0" letter-spacing="2">L\'Abeille Voyageuse</text>'
                f'<text x="124" y="248" font-family="Georgia, serif" font-size="27" font-style="italic" fill="{PALETTE["ink"]}" opacity="0.88">Un voyage en animation traditionnelle 2D</text>'
                f'</g>'
            )

    elif shot_id == "S01_P02":
        meta["cam_pan_x"] = lerp(-20.0, 24.0, smoothstep(u))
        # Lavender stems in foreground right
        for li, (lx_b, h_l, ph) in enumerate([(1340, 270, 0.0), (1440, 310, 0.8), (1530, 250, 1.7)]):
            sw = math.sin(t_s * 2.0 + ph) * 14.0
            s_pts = [(lx_b, 1080), (lx_b + sw * 0.5, 1080 - h_l * 0.5), (lx_b + sw, 1080 - h_l)]
            layers.append(tapered_polyline(s_pts, 7.0, 5.0, 3.0, color=PALETTE["leaf"]))
            for k in range(5):
                fy = 1080 - h_l + k * 18
                fx = lx_b + sw * (1.0 - k * 0.1)
                layers.append(f'<ellipse cx="{fmt(fx - 7)}" cy="{fmt(fy)}" rx="7" ry="11" fill="#8E6EB8" stroke="{PALETTE["ink"]}" stroke-width="1.3"/>')
                layers.append(f'<ellipse cx="{fmt(fx + 7)}" cy="{fmt(fy + 5)}" rx="7" ry="11" fill="#7656A2" stroke="{PALETTE["ink"]}" stroke-width="1.3"/>')
        # Hive bees + Abeille amie + Orange butterfly
        for hi, (x0, y0, r_x, ph) in enumerate([(420, 360, 160, 0.0), (1180, 320, 190, 1.5), (1580, 440, 140, 2.8)]):
            bx_h = x0 + math.sin(t_s * 1.4 + ph) * r_x
            by_h = y0 + math.cos(t_s * 2.1 + ph) * 42
            d, b = _draw_dynamic_abeille_amie(f"hb2_{hi}", bx_h, by_h, scale=0.45, flip_x=(math.cos(t_s * 1.4 + ph) < 0), wing_flap=math.sin(t_s * 26.0 + ph))
            defs.append(d)
            layers.append(b)
        db, bb = _draw_dynamic_butterfly("but_s01", lerp(1520, 1120, smoothstep(u)), 420 + math.sin(t_s * 3.0) * 55, scale=0.58, kind="orange", wing_flap=0.6 + 0.4 * math.sin(t_s * 11.0))
        defs.append(db)
        layers.append(bb)
        da, ba = _draw_dynamic_abeille_amie("aa_s01", 620 + math.sin(t_s * 2.0) * 24, 580 + math.cos(t_s * 2.5) * 16, scale=0.64, wing_flap=math.sin(t_s * 24.0))
        defs.append(da)
        layers.append(ba)
        # Lili hovering cheerfully near lavender
        lx, ly = cubic_bezier_pt((860, 520), (1040, 480), (1180, 610), (1290, 680), smoothstep(u))
        ly += math.sin(t_s * 3.2) * 12.0
        wu, wl, wsy, wsm = wing_angles(t_s, hz=11.0, mode="fly")
        ld, ls = render_lili_dynamic_fragment(LiliPose(x=lx, y=ly, scale=0.94, facing="three_quarter_r", body_pitch_deg=12.0, wing_u_deg=wu, wing_l_deg=wl, wing_scale_y=wsy, wing_smear=wsm, arm_pose="fly", blink=cel_blink_state(frame_idx, [64, 198, 302]), expression="joie"), "lili_s01p2")
        defs.append(ld)
        layers.append(ls)

    elif shot_id == "S01_P03":
        # Perched on a lush painted lavender sprig / blossom cluster gazing at hills, then turning 3/4
        sw = math.sin(t_s * 1.5) * 6.0
        layers.append(tapered_polyline([(920, 1086), (912 + sw * 0.5, 910), (924 + sw, 750)], 13.0, 10.5, 7.5, color=PALETTE["ink"]))
        layers.append(tapered_polyline([(920, 1086), (912 + sw * 0.5, 910), (924 + sw, 750)], 9.0, 7.2, 5.2, color=PALETTE["leaf"]))
        for lsx, ly_b, lang in [(-1.0, 960, -34), (1.0, 920, 32), (-1.0, 860, -28), (1.0, 830, 26)]:
            bx_l = 918 + sw * 0.65
            lf_pts = [(bx_l, ly_b), (bx_l + lsx * 36, ly_b - 18), (bx_l + lsx * 68, ly_b - 12), (bx_l + lsx * 34, ly_b + 8)]
            layers.append(f'<path d="{catmull_rom_path(lf_pts)}" fill="{PALETTE["leaf"]}" stroke="{PALETTE["ink"]}" stroke-width="1.6"/>')
        # Tiered purple lavender florets forming an organic blossom perch under Lili
        for fi, (fy_off, rx_f, ry_f, col_f) in enumerate([
            (100, 16, 12, "#7656A2"), (82, 19, 13, "#8E6EB8"), (64, 21, 14, "#7656A2"),
            (46, 22, 14, "#9A7BC4"), (28, 20, 13, "#8E6EB8"), (12, 16, 11, "#A688CF"),
        ]):
            fx_l = 922 + sw * (1.0 - fi * 0.04)
            fy_l = 735 + fy_off
            layers.append(f'<ellipse cx="{fmt(fx_l - 12)}" cy="{fmt(fy_l)}" rx="{rx_f}" ry="{ry_f}" fill="{col_f}" stroke="{PALETTE["ink"]}" stroke-width="1.5"/>')
            layers.append(f'<ellipse cx="{fmt(fx_l + 12)}" cy="{fmt(fy_l + 4)}" rx="{rx_f}" ry="{ry_f}" fill="#7656A2" stroke="{PALETTE["ink"]}" stroke-width="1.5"/>')
            layers.append(f'<ellipse cx="{fmt(fx_l)}" cy="{fmt(fy_l - 4)}" rx="{rx_f * 0.85}" ry="{ry_f * 0.9}" fill="{col_f}" stroke="{PALETTE["ink"]}" stroke-width="1.5"/>')
        da, ba = _draw_dynamic_abeille_amie("aa_s01p3", 720, 640 + math.sin(t_s * 2.2) * 10, scale=0.62, wing_flap=math.sin(t_s * 22.0))
        defs.append(da)
        layers.append(ba)
        facing_p3 = "back" if t_s < 6.0 else "three_quarter_r"
        wu, wl, wsy, _ = wing_angles(t_s, mode="folded")
        ld, ls = render_lili_dynamic_fragment(LiliPose(x=924 + sw, y=675 + math.sin(t_s * 1.9) * 3.0, scale=1.05, facing=facing_p3, body_pitch_deg=math.sin(t_s * 1.5) * 2.5, wing_u_deg=wu, wing_l_deg=wl, wing_scale_y=wsy, arm_pose="default", blink=cel_blink_state(frame_idx, [215]), expression="joie"), "lili_s01p3")
        defs.append(ld)
        layers.append(ls)

    # =========================================================================
    # S02 — Le Réveil de Lili & Préparation du Départ
    # =========================================================================
    elif shot_id == "S02_P01":
        # Sleep breathing -> blink open -> big morning stretch -> look out sunlit window
        if t_s < 2.6:
            br = math.sin(t_s * 2.4)
            lx, ly, pitch, arm_p, expr, bl, wu_m = 660.0 + br * 2.0, 660.0 + br * 4.0, 22.0 + br * 2.5, "sleep_curl", "sleep", "closed", "sleep"
        elif t_s < 5.4:
            st_u = math.sin(clamp((t_s - 2.6) / 2.8) * math.pi)
            lx, ly, pitch, arm_p, expr, bl, wu_m = 680.0, 650.0 - st_u * 28.0, -8.0 * st_u, "stretch", "joie", cel_blink_state(frame_idx, [82, 98]), "folded"
        else:
            wu_t = smoothstep((t_s - 5.4) / 2.8)
            lx, ly, pitch, arm_p, expr, bl, wu_m = lerp(680.0, 1080.0, wu_t), lerp(650.0, 560.0, wu_t), 4.0, "default", "joie", cel_blink_state(frame_idx, [196]), "folded"
        wu, wl, wsy, _ = wing_angles(t_s, mode=wu_m)
        ld, ls = render_lili_dynamic_fragment(LiliPose(x=lx, y=ly, scale=1.08, facing="three_quarter_r", body_pitch_deg=pitch, wing_u_deg=wu, wing_l_deg=wl, wing_scale_y=wsy, arm_pose=arm_p, blink=bl, expression=expr), "lili_s02p1")
        defs.append(ld)
        layers.append(ls)

    elif shot_id == "S02_P02":
        v_lili = viseme_fn("lili", frame_idx, 2)
        if t_s < 3.6:
            facing_p2, arm_p = "front", "adjust_hat"
        elif t_s < 6.8:
            facing_p2, arm_p = "three_quarter_r", "heart"
        else:
            facing_p2, arm_p = "front", "read_map"
        wu, wl, wsy, _ = wing_angles(t_s, mode="folded")
        ld, ls = render_lili_dynamic_fragment(LiliPose(x=960.0, y=580.0 + math.sin(t_s * 2.5) * 6.0, scale=1.18, facing=facing_p2, wing_u_deg=wu, wing_l_deg=wl, wing_scale_y=wsy, arm_pose=arm_p, blink=cel_blink_state(frame_idx, [48, 165, 282]), expression="joie"), "lili_s02p2")
        defs.append(ld)
        layers.append(ls)

    elif shot_id == "S02_P03":
        # Wooden hive doorway with carved sign "À l'aventure !", Abeille amie waving, Lili anticipation -> takeoff!
        v_lili = viseme_fn("lili", frame_idx, 2)
        layers.append(
            f'<g><rect x="520" y="190" width="380" height="72" rx="10" fill="{PALETTE["straw"]}" stroke="{PALETTE["ink"]}" stroke-width="2.6"/>'
            f'<text x="710" y="236" text-anchor="middle" font-family="Georgia, serif" font-size="30" font-weight="bold" fill="{PALETTE["ink"]}">À l\'aventure !</text></g>'
        )
        da, ba = _draw_dynamic_abeille_amie("aa_s02", 520, 620 + math.sin(t_s * 2.4) * 8, scale=0.68, wave_arm=True, wing_flap=math.sin(t_s * 22.0))
        defs.append(da)
        layers.append(ba)
        if t_s < 5.1:
            crouch = smoothstep((t_s - 4.4) / 0.7)
            lx, ly, sx_q, sy_q, pitch, arm_p, w_m = 880.0, 640.0 + crouch * 18.0, 1.0 + crouch * 0.08, 1.0 - crouch * 0.08, crouch * 10.0, "wave" if t_s < 2.2 else "basket_hold", "folded"
        else:
            fu = ease_in_out_cubic(clamp((t_s - 5.1) / 2.5))
            lx, ly = cubic_bezier_pt((880, 640), (1120, 540), (1440, 420), (1860, 260), fu)
            sx_q, sy_q, pitch, arm_p, w_m = 0.94, 1.06, 18.0, "fly", "fly"
        wu, wl, wsy, wsm = wing_angles(t_s, hz=12.5, mode=w_m)
        ld, ls = render_lili_dynamic_fragment(LiliPose(x=lx, y=ly, scale=1.02, facing="three_quarter_r", body_pitch_deg=pitch, squash_x=sx_q, squash_y=sy_q, wing_u_deg=wu, wing_l_deg=wl, wing_scale_y=wsy, wing_smear=wsm, arm_pose=arm_p, action_t=t_s, pollen_fill=0.0, blink=cel_blink_state(frame_idx, [36, 128]), expression="joie", viseme=v_lili.viseme, is_speaking=v_lili.is_speaking), "lili_s02p3")
        defs.append(ld)
        layers.append(ls)

    # =========================================================================
    # S03 — Le Départ & Envol sur les Collines
    # =========================================================================
    elif shot_id == "S03_P01":
        meta["cam_pan_x"] = lerp(-50.0, 55.0, u)
        lx, ly = cubic_bezier_pt((160, 560), (620, 340), (1240, 640), (1780, 380), u)
        tx, ty = cubic_bezier_tangent((160, 560), (620, 340), (1240, 640), (1780, 380), u)
        wu, wl, wsy, wsm = wing_angles(t_s, hz=13.0, mode="fly")
        ld, ls = render_lili_dynamic_fragment(LiliPose(x=lx, y=ly, scale=0.82, facing="profile_r", body_pitch_deg=clamp(ty * 0.025, -20, 20), wing_u_deg=wu, wing_l_deg=wl, wing_scale_y=wsy, wing_smear=wsm, arm_pose="fly", blink=cel_blink_state(frame_idx, [88, 194]), expression="joie"), "lili_s03p1")
        defs.append(ld)
        layers.append(ls)

    elif shot_id == "S03_P02":
        meta["cam_pan_x"] = lerp(-40.0, 40.0, u)
        meta["cam_pan_y"] = math.sin(u * math.pi) * 28.0
        # Bluebird crossing sky opposite direction
        bx_o = lerp(1760, 140, u)
        by_o = 340 + math.sin(t_s * 3.5) * 35
        do, bo = _draw_dynamic_oiseau("bird_s03", bx_o, by_o, scale=0.68, hop_deg=math.sin(t_s * 4.0) * 6.0, wing_open=0.5 + 0.5 * math.sin(t_s * 12.0), flip_x=True)
        defs.append(do)
        layers.append(bo)
        # Lili diving gracefully then climbing
        lx, ly = cubic_bezier_pt((220, 260), (720, 680), (1220, 620), (1740, 290), u)
        wu, wl, wsy, wsm = wing_angles(t_s, hz=13.5, mode="fly")
        ld, ls = render_lili_dynamic_fragment(LiliPose(x=lx, y=ly, scale=0.92, facing="three_quarter_r", body_pitch_deg=lerp(24.0, -16.0, smoothstep(u)), wing_u_deg=wu, wing_l_deg=wl, wing_scale_y=wsy, wing_smear=wsm, ant_droop=0.18, arm_pose="fly", blink=cel_blink_state(frame_idx, [74]), expression="joie"), "lili_s03p2")
        defs.append(ld)
        layers.append(ls)

    elif shot_id == "S03_P03":
        meta["cam_zoom"] = lerp(1.0, 1.10, smoothstep(u))
        lx, ly = cubic_bezier_pt((440, 760), (740, 560), (960, 460), (1140, 430), smoothstep(u))
        wu, wl, wsy, wsm = wing_angles(t_s, hz=11.0, mode="fly")
        ld, ls = render_lili_dynamic_fragment(LiliPose(x=lx, y=ly, scale=lerp(0.68, 1.08, smoothstep(u)), facing="three_quarter_r", body_pitch_deg=lerp(-14.0, 4.0, smoothstep(u)), wing_u_deg=wu, wing_l_deg=wl, wing_scale_y=wsy, wing_smear=wsm, arm_pose="fly", blink=cel_blink_state(frame_idx, [58]), expression="joie"), "lili_s03p3")
        defs.append(ld)
        layers.append(ls)

    # =========================================================================
    # S04 — Jardins Parfumés & Ancienne Fontaine
    # =========================================================================
    elif shot_id == "S04_P01":
        meta["cam_pan_x"] = lerp(-24.0, 18.0, smoothstep(u))
        # Animated cel water droplets splashing beside fountain basin
        for wi in range(10):
            wp = (t_s * 1.4 + wi * 0.17) % 1.0
            wx = 1180 + math.sin(wi * 1.9) * 110 * wp
            wy = 520 - 65 * math.sin(wp * math.pi) + 210 * (wp ** 2)
            layers.append(f'<ellipse cx="{fmt(wx)}" cy="{fmt(wy)}" rx="4.5" ry="6.5" fill="{PALETTE["wing"]}" stroke="{PALETTE["construct"]}" stroke-width="1.1" opacity="{fmt(1.0 - wp)}"/>')
        lx, ly = cubic_bezier_pt((220, 360), (540, 440), (780, 520), (880, 520), ease_out_cubic(u))
        ly += math.sin(t_s * 2.6) * 10.0
        wu, wl, wsy, wsm = wing_angles(t_s, hz=10.5, mode="fly")
        ld, ls = render_lili_dynamic_fragment(LiliPose(x=lx, y=ly, scale=0.96, facing="three_quarter_r", body_pitch_deg=lerp(12.0, 2.0, u), wing_u_deg=wu, wing_l_deg=wl, wing_scale_y=wsy, wing_smear=wsm, arm_pose="fly", blink=cel_blink_state(frame_idx, [88, 174]), expression="joie"), "lili_s04p1")
        defs.append(ld)
        layers.append(ls)

    elif shot_id == "S04_P02":
        v_lili = viseme_fn("lili", frame_idx, 2)
        # Orange butterfly aerial figure-8 play
        bx_f = 1280 + math.sin(t_s * 2.2) * 190
        by_f = 420 + math.sin(t_s * 4.4) * 85
        db, bb = _draw_dynamic_butterfly("but_s04", bx_f, by_f, scale=0.66, kind="orange", wing_flap=0.6 + 0.45 * math.sin(t_s * 12.0), tilt_deg=math.cos(t_s * 2.2) * 16.0)
        defs.append(db)
        layers.append(bb)
        if t_s < 3.4:
            lx = 760 + math.sin(t_s * 1.9) * 140
            ly = 490 + math.cos(t_s * 3.8) * 55
            expr, bl = "joie", cel_blink_state(frame_idx, [45])
        else:
            lx, ly = 860.0, 500.0 + math.sin(t_s * 2.4) * 8.0
            expr, bl = ("serenite" if 4.5 < t_s < 5.8 else "emerveillement"), cel_blink_state(frame_idx, [145, 250])
        wu, wl, wsy, wsm = wing_angles(t_s, hz=10.5, mode="fly")
        ld, ls = render_lili_dynamic_fragment(LiliPose(x=lx, y=ly, scale=1.02, facing="three_quarter_r", wing_u_deg=wu, wing_l_deg=wl, wing_scale_y=wsy, wing_smear=wsm, arm_pose="heart" if t_s > 5.0 else "fly", blink=bl, expression=expr, viseme=v_lili.viseme, is_speaking=v_lili.is_speaking), "lili_s04p2")
        defs.append(ld)
        layers.append(ls)

    # =========================================================================
    # S07 — Les Tulipes Ballerines
    # =========================================================================
    elif shot_id == "S07_P01":
        v_t1 = viseme_fn("tulipe_1", frame_idx, 2)
        v_t2 = viseme_fn("tulipe_2", frame_idx, 2)
        v_t3 = viseme_fn("tulipe_3", frame_idx, 2)
        # 3 distinct cel tulips dancing at unique rhythms
        sw1 = math.sin(t_s * 2.4) * 7.0 + (4.0 * math.sin(t_s * 6.0) if v_t1.is_speaking else 0.0)
        sw2 = math.sin(t_s * 3.2 + 1.2) * 9.0 + (5.0 * math.sin(t_s * 7.0) if v_t2.is_speaking else 0.0)
        sw3 = math.sin(t_s * 4.2 + 2.4) * 8.0
        jump3 = abs(math.sin(t_s * 3.6)) * 22.0 if v_t3.is_speaking else abs(math.sin(t_s * 2.2)) * 8.0
        for tid, var, bx_t, hx_t, hy_t, sc_t, sw_t, vt in [
            ("t1", 1, 980, 970, 480, 1.15, sw1, v_t1),
            ("t2", 2, 1280, 1300, 520, 1.08, sw2, v_t2),
            ("t3", 3, 1550, 1545, 590 - jump3, 0.96, sw3, v_t3),
        ]:
            dt, bt = _draw_dynamic_tulip(tid, var, bx_t, 1140, hx_t, hy_t, scale=sc_t, sway_deg=sw_t, mood=("laugh" if var == 2 else "smile"), viseme=vt.viseme, is_speaking=vt.is_speaking)
            defs.append(dt)
            layers.append(bt)
        # Subtle cel raindrops during ballerina rain story
        if t_s > 4.0:
            for ri in range(8):
                rx = 920 + ri * 95
                ry = (t_s * 540 + ri * 140) % 980
                layers.append(f'<line x1="{fmt(rx)}" y1="{fmt(ry)}" x2="{fmt(rx - 6)}" y2="{fmt(ry + 22)}" stroke="{PALETTE["wing"]}" stroke-width="2.0" opacity="0.55"/>')
        wu, wl, wsy, _ = wing_angles(t_s, hz=9.5, mode="fly")
        ld, ls = render_lili_dynamic_fragment(LiliPose(x=540.0, y=540.0 + math.sin(t_s * 2.8) * 12.0, scale=1.0, facing="three_quarter_r", wing_u_deg=wu, wing_l_deg=wl, wing_scale_y=wsy, arm_pose="heart", blink=cel_blink_state(frame_idx, [62, 188, 332]), expression="joie"), "lili_s07p1")
        defs.append(ld)
        layers.append(ls)

    elif shot_id == "S07_P02":
        v_lili = viseme_fn("lili", frame_idx, 2)
        rock = math.sin(t_s * 12.0) * 9.0
        wu, wl, wsy, _ = wing_angles(t_s, hz=10.0, mode="fly")
        ld, ls = render_lili_dynamic_fragment(LiliPose(x=960.0, y=550.0 + abs(math.sin(t_s * 6.0)) * -18.0, scale=1.42, facing="front", body_pitch_deg=rock, head_pitch_deg=-rock * 0.5, squash_x=1.04, squash_y=0.96, wing_u_deg=wu, wing_l_deg=wl, wing_scale_y=wsy, arm_pose="laugh_belly", blink=cel_blink_state(frame_idx, [145]), expression="fou_rire", viseme=v_lili.viseme, is_speaking=v_lili.is_speaking), "lili_s07p2")
        defs.append(ld)
        layers.append(ls)

    # =========================================================================
    # S08 — Les Marguerites Timides
    # =========================================================================
    elif shot_id == "S08_P01":
        v_lili = viseme_fn("lili", frame_idx, 2)
        for did, bx_d, hx_d, hy_d, sc_d, ph in [("d1", 1140, 1130, 560, 1.15, 0.0), ("d2", 1450, 1460, 595, 1.05, 1.3)]:
            dd, bd = _draw_dynamic_daisy(did, bx_d, 1140, hx_d, hy_d, scale=sc_d, sway_deg=math.sin(t_s * 1.8 + ph) * 5.0, blush_alpha=0.2, mood="shy")
            defs.append(dd)
            layers.append(bd)
        wu, wl, wsy, _ = wing_angles(t_s, hz=9.5, mode="fly")
        ld, ls = render_lili_dynamic_fragment(LiliPose(x=680.0, y=540.0 + math.sin(t_s * 2.4) * 10.0, scale=1.0, facing="three_quarter_r", body_pitch_deg=6.0, wing_u_deg=wu, wing_l_deg=wl, wing_scale_y=wsy, arm_pose="heart", blink=cel_blink_state(frame_idx, [68, 178]), expression="tendresse", viseme=v_lili.viseme, is_speaking=v_lili.is_speaking), "lili_s08p1")
        defs.append(ld)
        layers.append(ls)

    elif shot_id == "S08_P02":
        v_m1 = viseme_fn("marguerite_1", frame_idx, 2)
        v_m2 = viseme_fn("marguerite_2", frame_idx, 2)
        blush_p = lerp(0.22, 0.88, smoothstep(clamp(t_s / 3.8)))
        dd1, bd1 = _draw_dynamic_daisy("d1b", 1120, 1140, 1110, 555, scale=1.18, sway_deg=-6.0 + math.sin(t_s * 2.4) * 5.0, blush_alpha=blush_p, mood="shy", viseme=v_m1.viseme, is_speaking=v_m1.is_speaking)
        dd2, bd2 = _draw_dynamic_daisy("d2b", 1450, 1140, 1460, 590, scale=1.08, sway_deg=5.0 + math.sin(t_s * 2.1 + 1.0) * 5.0, blush_alpha=blush_p, mood="smile", viseme=v_m2.viseme, is_speaking=v_m2.is_speaking)
        defs.extend([dd1, dd2])
        layers.extend([bd1, bd2])
        wu, wl, wsy, _ = wing_angles(t_s, hz=9.0, mode="fly")
        ld, ls = render_lili_dynamic_fragment(LiliPose(x=680.0, y=545.0 + math.sin(t_s * 2.2) * 9.0, scale=1.0, facing="three_quarter_r", wing_u_deg=wu, wing_l_deg=wl, wing_scale_y=wsy, arm_pose="default", blink=cel_blink_state(frame_idx, [54, 168]), expression="joie"), "lili_s08p2")
        defs.append(ld)
        layers.append(ls)

    # =========================================================================
    # S09 — Les Roses Confiture
    # =========================================================================
    elif shot_id == "S09_P01":
        v_r = viseme_fn("roses", frame_idx, 2)
        bow = math.sin(clamp((t_s - 3.8) / 3.0) * math.pi) * -10.0
        dr, br = _draw_dynamic_rose_with_jar("ros1", 1220, 500, 1235, 1020, scale=1.22, bow_deg=bow, viseme=v_r.viseme, is_speaking=v_r.is_speaking, show_jar=True)
        defs.append(dr)
        layers.append(br)
        arr = ease_out_cubic(clamp(t_s / 3.2))
        wu, wl, wsy, wsm = wing_angles(t_s, hz=10.0, mode="fly")
        ld, ls = render_lili_dynamic_fragment(LiliPose(x=lerp(320, 760, arr), y=520 + math.sin(t_s * 2.5) * 10.0, scale=1.0, facing="three_quarter_r", body_pitch_deg=lerp(12.0, 2.0, arr), wing_u_deg=wu, wing_l_deg=wl, wing_scale_y=wsy, wing_smear=wsm, arm_pose="fly", blink=cel_blink_state(frame_idx, [92]), expression="joie"), "lili_s09p1")
        defs.append(ld)
        layers.append(ls)

    elif shot_id == "S09_P02":
        # Non-narrated silent scent discovery (0..5.4s): look -> closed-eye deep inhale -> blissful smile -> speech
        v_lili = viseme_fn("lili", frame_idx, 2)
        dr, br = _draw_dynamic_rose_with_jar("ros2", 1240, 500, 1255, 1020, scale=1.28, bow_deg=math.sin(t_s * 1.5) * 3.0, show_jar=True)
        defs.append(dr)
        layers.append(br)
        if t_s < 1.6:
            lx, expr, bl, sy_q = lerp(740, 910, smoothstep(t_s / 1.6)), "emerveillement", "open", 1.0
        elif t_s < 4.0:
            inh = math.sin(clamp((t_s - 1.6) / 2.4) * math.pi)
            lx, expr, bl, sy_q = 910.0, "serenite", "closed", 1.0 + 0.06 * inh
        else:
            lx, expr, bl, sy_q = 900.0, "joie", cel_blink_state(frame_idx, [210]), 1.0
        wu, wl, wsy, _ = wing_angles(t_s, hz=8.5, mode="fly")
        ld, ls = render_lili_dynamic_fragment(LiliPose(x=lx, y=500.0 - (sy_q - 1.0) * 140.0 + math.sin(t_s * 2.2) * 7.0, scale=1.08, facing="three_quarter_r", squash_x=1.0 / sy_q, squash_y=sy_q, wing_u_deg=wu, wing_l_deg=wl, wing_scale_y=wsy, arm_pose="heart" if t_s > 1.8 else "default", blink=bl, expression=expr, viseme=v_lili.viseme, is_speaking=v_lili.is_speaking), "lili_s09p2")
        defs.append(ld)
        layers.append(ls)

    # =========================================================================
    # S10 — Le Vieux Tournesol (Cinematic Shot / Reverse-Shot)
    # =========================================================================
    elif shot_id == "S10_P01":
        ds, bs = _draw_dynamic_sunflower("sf1", 1320, 440, scale=1.35, nod_deg=math.sin(t_s * 1.4) * 3.0, blink=cel_blink_state(frame_idx, [96]))
        defs.append(ds)
        layers.append(bs)
        wu, wl, wsy, _ = wing_angles(t_s, hz=9.5, mode="fly")
        ld, ls = render_lili_dynamic_fragment(LiliPose(x=620, y=680 + math.sin(t_s * 2.4) * 9.0, scale=0.72, facing="three_quarter_r", head_pitch_deg=-18.0, wing_u_deg=wu, wing_l_deg=wl, wing_scale_y=wsy, arm_pose="default", blink=cel_blink_state(frame_idx, [74]), expression="emerveillement"), "lili_s10p1")
        defs.append(ld)
        layers.append(ls)

    elif shot_id == "S10_P02":
        v_sf = viseme_fn("vieux_tournesol", frame_idx, 2)
        ds, bs = _draw_dynamic_sunflower("sf2", 960, 490, scale=1.85, nod_deg=math.sin(t_s * 2.2) * 3.5, leaf_lift=0.25, blink=cel_blink_state(frame_idx, [84]), viseme=v_sf.viseme, is_speaking=v_sf.is_speaking)
        defs.append(ds)
        layers.append(bs)

    elif shot_id == "S10_P03":
        v_lili = viseme_fn("lili", frame_idx, 2)
        nod = math.sin(t_s * 9.0) * 6.0 if t_s < 1.2 else math.sin(t_s * 3.0) * 2.5
        wu, wl, wsy, _ = wing_angles(t_s, hz=9.5, mode="fly")
        ld, ls = render_lili_dynamic_fragment(LiliPose(x=920, y=560 + math.sin(t_s * 2.6) * 8.0, scale=1.35, facing="three_quarter_r", head_pitch_deg=nod - 6.0, wing_u_deg=wu, wing_l_deg=wl, wing_scale_y=wsy, arm_pose="heart", blink=cel_blink_state(frame_idx, [56]), expression="joie", viseme=v_lili.viseme, is_speaking=v_lili.is_speaking), "lili_s10p3")
        defs.append(ld)
        layers.append(ls)

    elif shot_id == "S10_P04":
        v_sf = viseme_fn("vieux_tournesol", frame_idx, 2)
        meta["cam_zoom"] = lerp(1.06, 0.96, smoothstep((t_s - 8.5) / 4.5))
        lift = smoothstep(clamp((t_s - 0.8) / 3.0)) - 0.65 * smoothstep(clamp((t_s - 10.0) / 2.8))
        ds, bs = _draw_dynamic_sunflower("sf4", 1240, 460, scale=1.42, nod_deg=math.sin(t_s * 1.6) * 3.0, leaf_lift=lift, blink=cel_blink_state(frame_idx, [110, 260]), viseme=v_sf.viseme, is_speaking=v_sf.is_speaking)
        defs.append(ds)
        layers.append(bs)
        wu, wl, wsy, _ = wing_angles(t_s, hz=9.0, mode="fly")
        ld, ls = render_lili_dynamic_fragment(LiliPose(x=620, y=670 + math.sin(t_s * 2.1) * 7.0, scale=0.76, facing="three_quarter_r", head_pitch_deg=-14.0, wing_u_deg=wu, wing_l_deg=wl, wing_scale_y=wsy, arm_pose="default", blink=cel_blink_state(frame_idx, [154, 320]), expression="tendresse"), "lili_s10p4")
        defs.append(ld)
        layers.append(ls)

    # =========================================================================
    # S11 — Belles Découvertes : Cascade & Carte
    # =========================================================================
    elif shot_id == "S11_P01":
        meta["cam_pan_x"] = lerp(-24.0, 28.0, smoothstep(u))
        wu, wl, wsy, _ = wing_angles(t_s, hz=10.0, mode="fly")
        ld, ls = render_lili_dynamic_fragment(LiliPose(x=lerp(720, 1080, smoothstep(u)), y=540 + math.sin(t_s * 2.5) * 12.0, scale=1.06, facing="three_quarter_r", body_pitch_deg=8.0, head_pitch_deg=8.0 if t_s < 4.5 else -6.0, wing_u_deg=wu, wing_l_deg=wl, wing_scale_y=wsy, arm_pose="read_map", blink=cel_blink_state(frame_idx, [86, 172]), expression="joie" if t_s < 4.5 else "emerveillement"), "lili_s11p1")
        defs.append(ld)
        layers.append(ls)

    elif shot_id == "S11_P02":
        v_lili = viseme_fn("lili", frame_idx, 2)
        meta["cam_pan_y"] = lerp(32.0, -28.0, smoothstep(u))
        # Animated waterfall mist puffs + sparkling cel droplets
        for mi in range(7):
            mp = (t_s * 0.9 + mi * 0.19) % 1.0
            mx_w = 1120 + math.sin(mi * 2.3) * 180
            my_w = lerp(740, 880, mp)
            layers.append(f'<ellipse cx="{fmt(mx_w)}" cy="{fmt(my_w)}" rx="{fmt(54 + mp * 48)}" ry="{fmt(22 + mp * 18)}" fill="{PALETTE["wing"]}" opacity="{fmt(0.45 * (1.0 - mp))}"/>')
        wu, wl, wsy, _ = wing_angles(t_s, hz=9.5, mode="fly")
        ld, ls = render_lili_dynamic_fragment(LiliPose(x=620, y=620 + math.sin(t_s * 2.4) * 10.0, scale=0.98, facing="three_quarter_r" if t_s > 2.2 else "back", wing_u_deg=wu, wing_l_deg=wl, wing_scale_y=wsy, arm_pose="read_map" if t_s < 4.0 else "wonder_cheeks", blink=cel_blink_state(frame_idx, [94, 210]), expression="emerveillement", viseme=v_lili.viseme, is_speaking=v_lili.is_speaking), "lili_s11p2")
        defs.append(ld)
        layers.append(ls)

    # =========================================================================
    # S12 — Les Nouveaux Amis & Pique-Nique
    # =========================================================================
    elif shot_id in ("S12_P01", "S12_P02", "S12_P03"):
        v_lap = viseme_fn("lapin", frame_idx, 2)
        v_ois = viseme_fn("oiseau_bleu", frame_idx, 2)
        v_pou = viseme_fn("poussin", frame_idx, 2)
        v_coc = viseme_fn("coccinelle", frame_idx, 2)
        v_lil = viseme_fn("lili", frame_idx, 2)

        # Draped organic gingham picnic cloth with scalloped folds & grassy contact shadow
        layers.append('<ellipse cx="965" cy="912" rx="610" ry="44" fill="#2A4223" opacity="0.48"/>')
        cloth = [
            (515, 745), (760, 738), (965, 742), (1180, 738), (1405, 742),
            (1535, 888), (1430, 916), (1250, 902), (965, 922), (680, 904), (495, 918), (388, 892),
        ]
        gingham_svg = "".join(
            f'<polygon points="{470 + c * 98 - r * 32},{748 + r * 44} {524 + c * 98 - r * 32},{748 + r * 44} {508 + c * 98 - r * 32},{790 + r * 44} {454 + c * 98 - r * 32},{790 + r * 44}" fill="{PALETTE["poppy_red"]}" opacity="0.56"/>'
            for r in range(4) for c in range(11) if (r + c) % 2 == 0
        )
        fold_svg = (
            f'<path d="M 388,892 Q 495,918 680,904 Q 965,922 1250,902 Q 1430,916 1535,888 L 1545,930 L 380,930 Z" fill="#C9BC9C" opacity="0.65"/>'
            + tapered_polyline([(460, 888), (720, 894), (1160, 892), (1470, 886)], 2.2, 1.5, 0.7, color=PALETTE["ink_soft"])
        )
        cd, cs = cel_shape("pic_cloth", cloth, PALETTE["paper"], shadow_svg=fold_svg, extra_inside_svg=gingham_svg, base_w=2.4, shadow_boost=1.0)
        defs.append(cd)
        layers.append(cs)
        # Wooden picnic tray & grounded contact shadows under teapot, cups, and every animal
        layers.append(f'<ellipse cx="965" cy="792" rx="195" ry="28" fill="#B59B78" stroke="{PALETTE["ink"]}" stroke-width="1.8"/>')
        layers.append('<ellipse cx="960" cy="796" rx="38" ry="11" fill="#4A3828" opacity="0.45"/>')
        for cx_sh, cy_sh, rx_sh, ry_sh in [(640, 742, 62, 16), (1290, 738, 42, 13), (1110, 796, 42, 13), (830, 868, 28, 10), (870, 836, 17, 6), (1050, 836, 17, 6), (1140, 836, 17, 6)]:
            layers.append(f'<ellipse cx="{cx_sh}" cy="{cy_sh}" rx="{rx_sh}" ry="{ry_sh}" fill="#3D3127" opacity="0.42"/>')
        # Teapot & cups seated cleanly on tray/cloth
        pour_active = (shot_id == "S12_P02" and t_s < 3.5)
        tp_tilt = -28.0 * math.sin(clamp(t_s / 3.5) * math.pi) if pour_active else 0.0
        layers.append(f'<g transform="rotate({fmt(tp_tilt)} 960 770)"><ellipse cx="960" cy="775" rx="34" ry="26" fill="{PALETTE["daisy_white"]}" stroke="{PALETTE["ink"]}" stroke-width="2.0"/><path d="M 926,770 L 902,756 L 908,772 Z" fill="{PALETTE["daisy_white"]}" stroke="{PALETTE["ink"]}" stroke-width="1.8"/><path d="M 992,764 C 1012,764 1012,786 992,786" fill="none" stroke="{PALETTE["ink"]}" stroke-width="3.0"/></g>')
        if pour_active:
            layers.append(f'<path d="M 902,772 Q 875,795 872,824" fill="none" stroke="{PALETTE["honey_liquid"]}" stroke-width="4.5" stroke-linecap="round"/>')
        for cx_cup in (870, 1050, 1140):
            layers.append(f'<path d="M {cx_cup - 14},818 L {cx_cup + 14},818 L {cx_cup + 10},836 L {cx_cup - 10},836 Z" fill="{PALETTE["cream_collar"]}" stroke="{PALETTE["ink"]}" stroke-width="1.7"/>')

        # Lapin (left of cloth), Oiseau bleu (right), Poussin (center-right), Coccinelle (front edge)
        dl, bl = _draw_dynamic_lapin("lap", 640, 650, scale=0.92, ear_wiggle=math.sin(t_s * 3.0) * 6.0, wave=(shot_id == "S12_P03" or v_lap.is_speaking), viseme=v_lap.viseme, is_speaking=v_lap.is_speaking)
        do, bo = _draw_dynamic_oiseau("ois", 1290, 680 - abs(math.sin(t_s * 4.0)) * 12.0, scale=0.78, hop_deg=math.sin(t_s * 4.0) * 5.0, wing_open=0.3 + 0.4 * abs(math.sin(t_s * 6.0)), flip_x=True, viseme=v_ois.viseme, is_speaking=v_ois.is_speaking)
        dp, bp = _draw_dynamic_poussin("pou", 1110, 745, scale=0.74, wing_flap=abs(math.sin(t_s * 6.5)) if (v_pou.is_speaking or shot_id == "S12_P03") else 0.15, viseme=v_pou.viseme, is_speaking=v_pou.is_speaking)
        dc, bc = _draw_dynamic_coccinelle("coc", 830 + math.sin(t_s * 1.5) * 18.0, 845, scale=0.42, tilt_deg=math.sin(t_s * 2.5) * 6.0, is_speaking=v_coc.is_speaking)
        defs.extend([dl, do, dp, dc])
        layers.extend([bl, bo, bp, bc])

        if shot_id == "S12_P01":
            arr = ease_out_cubic(clamp(t_s / 3.0))
            lx, ly = cubic_bezier_pt((220, 340), (540, 480), (740, 620), (800, 665), arr)
            arm_p, fac = "basket_hold", "three_quarter_r"
        elif shot_id == "S12_P02":
            lx, ly, arm_p, fac = 830.0, 650.0 + math.sin(t_s * 2.5) * 8.0, ("heart" if not pour_active else "basket_hold"), "three_quarter_r"
        else:
            fu = ease_in_out_cubic(clamp((t_s - 2.6) / 3.4))
            lx, ly = cubic_bezier_pt((820, 655), (1040, 520), (1440, 380), (1860, 240), fu)
            arm_p, fac = ("wave" if t_s < 2.6 else "fly"), "three_quarter_r"
        wu, wl, wsy, wsm = wing_angles(t_s, hz=11.0 if shot_id == "S12_P03" and t_s >= 2.6 else 5.0, mode=("fly" if (shot_id == "S12_P03" and t_s >= 2.6) else "folded"))
        ld, ls = render_lili_dynamic_fragment(LiliPose(x=lx, y=ly, scale=0.88, facing=fac, wing_u_deg=wu, wing_l_deg=wl, wing_scale_y=wsy, wing_smear=wsm, arm_pose=arm_p, action_t=t_s, pollen_fill=0.85, blink=cel_blink_state(frame_idx, [68, 198, 296]), expression="joie", viseme=v_lil.viseme, is_speaking=v_lil.is_speaking), f"lili_{shot_id}")
        defs.append(ld)
        layers.append(ls)

    # =========================================================================
    # S14 — Les Fleurs Sauvées (Marguerite & Prairie)
    # =========================================================================
    elif shot_id == "S14_P01":
        v_mf = viseme_fn("marguerite_fanee", frame_idx, 2)
        v_lil = viseme_fn("lili", frame_idx, 2)
        # Recovered pink flower from S13 on left, wilted daisy straightening at t=5.4..9.4s
        f_d, f_b = _draw_organic_healing_flower("frf_s14", 660, 860, heal_p=1.0, scale=1.18, mood="smile")
        wilt_p = 1.0 - smootherstep(clamp((t_s - 5.4) / 3.8))
        d_d, d_b = _draw_dynamic_daisy("mf_s14", 1180, 870, 1180, 560, scale=1.22, sway_deg=math.sin(t_s * 2.0) * 4.0, blush_alpha=0.25 * (1.0 - wilt_p), mood="laugh" if wilt_p < 0.25 else "tired", viseme=v_mf.viseme, is_speaking=v_mf.is_speaking, wilt_p=wilt_p)
        defs.extend([f_d, d_d])
        layers.extend([f_b, d_b])
        pour_u = clamp((t_s - 3.6) / 3.0)
        arm_p = "basket_pour" if 3.6 <= t_s <= 6.8 else "basket_hold"
        wu, wl, wsy, _ = wing_angles(t_s, hz=9.5, mode="fly")
        ld, ls = render_lili_dynamic_fragment(LiliPose(x=890 + math.sin(t_s * 1.8) * 20, y=500 + math.sin(t_s * 2.8) * 10, scale=0.98, facing="three_quarter_r", wing_u_deg=wu, wing_l_deg=wl, wing_scale_y=wsy, arm_pose=arm_p, action_t=pour_u, pollen_fill=0.45 * (1.0 - pour_u), blink=cel_blink_state(frame_idx, [74, 215]), expression="joie", viseme=v_lil.viseme, is_speaking=v_lil.is_speaking), "lili_s14p1")
        defs.append(ld)
        layers.append(ls)

    elif shot_id == "S14_P02":
        v_pr = viseme_fn("fleurs_prairie", frame_idx, 2)
        # 6 staggered meadow flowers waking one by one across the meadow!
        for fi, (fx, fy, delay, kind) in enumerate([
            (380, 920, 0.4, "daisy"), (640, 900, 1.0, "tulip"), (910, 910, 1.6, "pink"),
            (1180, 905, 2.2, "daisy"), (1420, 915, 2.8, "tulip"), (1640, 925, 3.4, "pink"),
        ]):
            hp = smootherstep(clamp((t_s - delay) / 2.2))
            sw = math.sin(t_s * 3.0 + fi) * 6.0 * hp
            if kind == "daisy":
                fd, fb = _draw_dynamic_daisy(f"pr{fi}", fx, fy, fx, fy - 270, scale=0.92, sway_deg=sw, mood="laugh", viseme=v_pr.viseme, is_speaking=v_pr.is_speaking, wilt_p=1.0 - hp)
            elif kind == "tulip":
                fd, fb = _draw_dynamic_tulip(f"pr{fi}", (fi % 3) + 1, fx, fy, fx, lerp(fy - 140, fy - 290, hp), scale=0.92, sway_deg=sw, mood="laugh", viseme=v_pr.viseme, is_speaking=v_pr.is_speaking)
            else:
                fd, fb = _draw_organic_healing_flower(f"pr{fi}", fx, fy, heal_p=hp, scale=0.95, mood="laugh", viseme=v_pr.viseme, is_speaking=v_pr.is_speaking)
            defs.append(fd)
            layers.append(fb)
        # Lili soaring in joyful figure-8 sprinkling golden pollen dust
        lx = 960 + math.sin(u * 2 * math.pi) * 520
        ly = 350 + math.sin(u * 4 * math.pi) * 75
        for pi in range(10):
            px_g = lx - 120 + pi * 26
            py_g = ly + 70 + ((t_s * 160 + pi * 35) % 240)
            layers.append(f'<circle cx="{fmt(px_g)}" cy="{fmt(py_g)}" r="3.5" fill="{PALETTE["pollen"]}" opacity="0.85"/>')
        wu, wl, wsy, wsm = wing_angles(t_s, hz=12.5, mode="fly")
        ld, ls = render_lili_dynamic_fragment(LiliPose(x=lx, y=ly, scale=0.88, facing="three_quarter_r" if math.cos(u * 2 * math.pi) >= 0 else "three_quarter_l", wing_u_deg=wu, wing_l_deg=wl, wing_scale_y=wsy, wing_smear=wsm, arm_pose="fly", blink=cel_blink_state(frame_idx, [92]), expression="joie"), "lili_s14p2")
        defs.append(ld)
        layers.append(ls)

    # =========================================================================
    # S15 — Le Papillon Violet Perdu
    # =========================================================================
    elif shot_id == "S15_P01":
        v_pv = viseme_fn("papillon_violet", frame_idx, 2)
        db, bb = _draw_dynamic_butterfly("pv1", 1220, 650 + math.sin(t_s * 3.0) * 5.0, scale=0.88, kind="violet", wing_flap=0.52 + 0.1 * math.sin(t_s * 4.0), tilt_deg=8.0, mood="crying", viseme=v_pv.viseme, is_speaking=v_pv.is_speaking)
        defs.append(db)
        layers.append(bb)
        arr = ease_out_cubic(clamp(t_s / 3.0))
        wu, wl, wsy, _ = wing_angles(t_s, hz=9.5, mode="fly")
        ld, ls = render_lili_dynamic_fragment(LiliPose(x=lerp(340, 820, arr), y=590 + math.sin(t_s * 2.4) * 10.0, scale=1.0, facing="three_quarter_r", wing_u_deg=wu, wing_l_deg=wl, wing_scale_y=wsy, arm_pose="heart", blink=cel_blink_state(frame_idx, [84, 188]), expression="tendresse"), "lili_s15p1")
        defs.append(ld)
        layers.append(ls)

    elif shot_id == "S15_P02":
        v_lil = viseme_fn("lili", frame_idx, 2)
        meta["cam_pan_x"] = lerp(-35.0, 40.0, u)
        lx, ly = cubic_bezier_pt((280, 520), (680, 440), (1040, 560), (1440, 460), u)
        bx_v, by_v = lx - 240, ly + 45 + math.sin(t_s * 3.2) * 18.0
        db, bb = _draw_dynamic_butterfly("pv2", bx_v, by_v, scale=0.78, kind="violet", wing_flap=0.6 + 0.45 * math.sin(t_s * 11.0), tilt_deg=-8.0, mood="smile")
        defs.append(db)
        layers.append(bb)
        wu, wl, wsy, wsm = wing_angles(t_s, hz=11.5, mode="fly")
        ld, ls = render_lili_dynamic_fragment(LiliPose(x=lx, y=ly, scale=0.96, facing="three_quarter_l" if (2.5 < t_s < 4.5) else "three_quarter_r", wing_u_deg=wu, wing_l_deg=wl, wing_scale_y=wsy, wing_smear=wsm, arm_pose="white_beacon", blink=cel_blink_state(frame_idx, [96]), expression="joie", viseme=v_lil.viseme, is_speaking=v_lil.is_speaking), "lili_s15p2")
        defs.append(ld)
        layers.append(ls)

    elif shot_id == "S15_P03":
        v_lil = viseme_fn("lili", frame_idx, 2)
        v_pv = viseme_fn("papillon_violet", frame_idx, 2)
        # Meadow butterflies cloud rising joyfully
        for mi, knd in enumerate(["pastel_blue", "pastel_pink", "pastel_yellow", "orange", "pastel_blue", "pastel_pink"]):
            mx = 1080 + mi * 115 + math.sin(t_s * 2.1 + mi) * 45
            my = lerp(740, 290 + (mi % 3) * 85, smoothstep(clamp(t_s / 3.8))) + math.cos(t_s * 3.5 + mi) * 24
            dm, bm = _draw_dynamic_butterfly(f"mb{mi}", mx, my, scale=0.58 + (mi % 2) * 0.1, kind=knd, wing_flap=0.55 + 0.45 * math.sin(t_s * 12.0 + mi))
            defs.append(dm)
            layers.append(bm)
        pvx = lerp(780, 1260, smoothstep(clamp((t_s - 2.2) / 3.2)))
        pvy = 540 - math.sin(clamp((t_s - 2.2) / 3.2) * math.pi) * 140
        db, bb = _draw_dynamic_butterfly("pv3", pvx, pvy, scale=0.84, kind="violet", wing_flap=0.6 + 0.45 * math.sin(t_s * 13.0), mood="smile", viseme=v_pv.viseme, is_speaking=v_pv.is_speaking)
        defs.append(db)
        layers.append(bb)
        wu, wl, wsy, _ = wing_angles(t_s, hz=10.0, mode="fly")
        ld, ls = render_lili_dynamic_fragment(LiliPose(x=520, y=540 + math.sin(t_s * 2.4) * 10.0, scale=0.96, facing="three_quarter_r", wing_u_deg=wu, wing_l_deg=wl, wing_scale_y=wsy, arm_pose="wave", action_t=t_s, blink=cel_blink_state(frame_idx, [110]), expression="joie", viseme=v_lil.viseme, is_speaking=v_lil.is_speaking), "lili_s15p3")
        defs.append(ld)
        layers.append(ls)

    # =========================================================================
    # S16 — Le Secret des Coquelicots
    # =========================================================================
    elif shot_id == "S16_P01":
        v_lil = viseme_fn("lili", frame_idx, 2)
        dp, bp = _draw_dynamic_poppy("pop_s16", 1040, 1140, 1020, 520, scale=1.42, sway_deg=math.sin(t_s * 1.4) * 4.0, has_face=False)
        dc, bc = _draw_dynamic_coccinelle("coc_s16", 1360 + math.sin(t_s * 2.2) * 12, 690 + math.sin(t_s * 2.2) * 6, scale=0.45, tilt_deg=math.sin(t_s * 2.2) * 10.0)
        defs.extend([dp, dc])
        layers.extend([bp, bc])
        layers.append(tapered_polyline([(1360, 1140), (1360 + math.sin(t_s * 2.2) * 12, 700)], 7.0, 5.0, 3.0, color=PALETTE["leaf"]))
        wu, wl, wsy, _ = wing_angles(t_s, mode="folded")
        ld, ls = render_lili_dynamic_fragment(LiliPose(x=890, y=545, scale=1.02, facing="three_quarter_r", body_pitch_deg=10.0, wing_u_deg=wu, wing_l_deg=wl, wing_scale_y=wsy, arm_pose="hug", blink="closed" if t_s < 5.5 else "open", expression="serenite" if t_s < 5.5 else "tendresse", viseme=v_lil.viseme, is_speaking=v_lil.is_speaking), "lili_s16p1")
        defs.append(ld)
        layers.append(ls)

    elif shot_id == "S16_P02":
        # Soft painted watercolor rainbow arc + Lili soaring then snuggling inside poppy
        for ri, col in enumerate(["#E3859F", "#E49558", "#F2D26B", "#8DB96D", "#86B6D9"]):
            rad_r = 680 - ri * 18
            layers.append(f'<path d="M {960 - rad_r},740 A {rad_r},{rad_r} 0 0,1 {960 + rad_r},740" fill="none" stroke="{col}" stroke-width="18" opacity="0.22"/>')
        dp, bp = _draw_dynamic_poppy("pop_s16b", 1040, 1140, 1030, 620, scale=1.36, sway_deg=math.sin(t_s * 1.4) * 4.0, has_face=False)
        defs.append(dp)
        layers.append(bp)
        if t_s < 5.0:
            fu = smoothstep(t_s / 5.0)
            lx, ly = cubic_bezier_pt((320, 440), (620, 290), (880, 420), (965, 585), fu)
            arm_p, w_m = "fly", "fly"
        else:
            lx, ly, arm_p, w_m = 965.0, 585.0, "heart", "folded"
        wu, wl, wsy, wsm = wing_angles(t_s, hz=11.0, mode=w_m)
        ld, ls = render_lili_dynamic_fragment(LiliPose(x=lx, y=ly, scale=0.95, facing="front" if t_s < 4.5 else "three_quarter_r", wing_u_deg=wu, wing_l_deg=wl, wing_scale_y=wsy, wing_smear=wsm, arm_pose=arm_p, blink=cel_blink_state(frame_idx, [110, 250]), expression="joie" if t_s < 5.0 else "tendresse"), "lili_s16p2")
        defs.append(ld)
        layers.append(ls)

    elif shot_id == "S16_P03":
        meta["cam_pan_x"] = lerp(-20.0, 45.0, u)
        lx, ly = cubic_bezier_pt((380, 620), (840, 520), (1280, 440), (1760, 340), smoothstep(u))
        for ti in range(14):
            tu = max(0.0, u - ti * 0.03)
            px_t, py_t = cubic_bezier_pt((380, 620), (840, 520), (1280, 440), (1760, 340), smoothstep(tu))
            layers.append(f'<circle cx="{fmt(px_t - 30)}" cy="{fmt(py_t + 30 + math.sin(ti) * 10)}" r="{fmt(4.2 - ti * 0.2)}" fill="{PALETTE["pollen"]}" opacity="{fmt(1.0 - ti / 15.0)}"/>')
        wu, wl, wsy, wsm = wing_angles(t_s, hz=10.5, mode="fly")
        ld, ls = render_lili_dynamic_fragment(LiliPose(x=lx, y=ly, scale=lerp(0.95, 0.56, u), facing="three_quarter_r", body_pitch_deg=12.0, wing_u_deg=wu, wing_l_deg=wl, wing_scale_y=wsy, wing_smear=wsm, arm_pose="fly", blink=cel_blink_state(frame_idx, [95]), expression="serenite"), "lili_s16p3")
        defs.append(ld)
        layers.append(ls)

    # =========================================================================
    # S17 — Le Coucher de Soleil (Silence *Ma* + `back` view + Honey drop)
    # =========================================================================
    elif shot_id == "S17_P01":
        # Seated DE DOS (`back` view) on organic curled blossom petal overlooking sunset
        bd, bs = _draw_organic_petal_bed("s17_pet", 860, 845, sway=math.sin(t_s * 1.4) * 3.0, night=False, scale=1.0)
        defs.append(bd)
        layers.append(bs)
        sigh = math.sin(clamp((t_s - 3.0) / 3.2) * math.pi)
        wu, wl, wsy, _ = (-10.0 * sigh + 20.0 * (1.0 - sigh), 12.0 * sigh + 36.0 * (1.0 - sigh), 0.85 + 0.18 * sigh, 0.0)
        breath = math.sin(t_s * 1.4) * 3.5
        ld, ls = render_lili_dynamic_fragment(LiliPose(x=860, y=675 + breath, scale=1.10, facing="back", body_pitch_deg=math.sin(t_s * 0.9) * 3.5, head_pitch_deg=-6.0 * sigh, wing_u_deg=wu, wing_l_deg=wl, wing_scale_y=wsy, ant_droop=-0.25 * sigh, arm_pose="default"), "lili_s17p1")
        defs.append(ld)
        layers.append(ls)

    elif shot_id == "S17_P02":
        v_lil = viseme_fn("lili", frame_idx, 2)
        bd, bs = _draw_organic_petal_bed("s17_pet2", 860, 845, sway=math.sin(t_s * 1.4) * 3.0, night=False, scale=1.0)
        defs.append(bd)
        layers.append(bs)
        arm_p = "default" if t_s < 1.4 else ("honey_pot" if t_s < 7.4 else "heart")
        pitch = 6.0 if t_s < 1.4 else (-4.0 if t_s < 7.4 else 4.0)
        wu, wl, wsy, _ = wing_angles(t_s, mode=("fly" if 2.4 < t_s < 5.2 else "folded"))
        ld, ls = render_lili_dynamic_fragment(LiliPose(x=860, y=675 + math.sin(t_s * 1.6) * 4.0, scale=1.12, facing="three_quarter_r", body_pitch_deg=pitch, head_pitch_deg=-pitch * 0.6, wing_u_deg=wu, wing_l_deg=wl, wing_scale_y=wsy, arm_pose=arm_p, blink=("closed" if t_s > 6.4 else cel_blink_state(frame_idx, [62])), expression=("serenite" if t_s > 6.4 else "joie"), viseme=v_lil.viseme, is_speaking=v_lil.is_speaking), "lili_s17p2")
        defs.append(ld)
        layers.append(ls)

    # =========================================================================
    # S18 — Le Repos
    # =========================================================================
    elif shot_id == "S18_P01":
        bd, bs = _draw_organic_petal_bed("s18_pet", 860, 850, sway=math.sin(t_s * 1.3) * 3.0, night=True, scale=1.0)
        defs.append(bd)
        layers.append(bs)
        settle = smoothstep(clamp(t_s / 10.0))
        wu, wl, wsy, _ = wing_angles(t_s, mode=("folded" if settle < 0.6 else "sleep"))
        ld, ls = render_lili_dynamic_fragment(LiliPose(x=860, y=lerp(690, 755, settle), scale=1.08, facing="three_quarter_r", body_pitch_deg=lerp(2.0, 18.0, settle), head_pitch_deg=lerp(0.0, 12.0, settle), wing_u_deg=wu, wing_l_deg=wl, wing_scale_y=wsy, ant_droop=lerp(0.0, 0.55, settle), arm_pose=("default" if settle < 0.5 else "sleep_curl"), blink=("closed" if settle > 0.72 else cel_blink_state(frame_idx, [110, 240])), expression=("serenite" if settle < 0.72 else "sleep")), "lili_s18p1")
        defs.append(ld)
        layers.append(ls)

    elif shot_id == "S18_P02":
        for sx_p, sy_p, ph in [(240, 110, 0.2), (620, 85, 1.3), (1240, 100, 2.1), (1680, 130, 0.7)]:
            tw = 0.4 + 0.5 * math.sin(t_s * 2.0 + ph)
            layers.append(f'<circle cx="{sx_p}" cy="{sy_p}" r="3.5" fill="#FFF4C8" opacity="{fmt(tw)}"/>')
        bd, bs = _draw_organic_petal_bed("s18_pet2", 860, 850, sway=math.sin(t_s * 1.4) * 3.0, night=True, scale=1.0)
        defs.append(bd)
        layers.append(bs)
        breath = math.sin(t_s * 1.3) * 3.0
        wu, wl, wsy, _ = wing_angles(t_s, mode="sleep")
        ld, ls = render_lili_dynamic_fragment(LiliPose(x=855, y=760 + breath, scale=1.08, facing="three_quarter_r", body_pitch_deg=22.0, head_pitch_deg=14.0, squash_x=1.0 + 0.015 * math.sin(t_s * 1.3), squash_y=1.0 - 0.015 * math.sin(t_s * 1.3), wing_u_deg=wu, wing_l_deg=wl, wing_scale_y=wsy, ant_droop=0.65, arm_pose="sleep_curl", blink="closed", expression="sleep"), "lili_s18p2")
        defs.append(ld)
        layers.append(ls)

    # =========================================================================
    # S20 — Les Aventures aux Quatre Saisons (winter_bonnet ONLY on S20_P03!)
    # =========================================================================
    elif shot_id == "S20_P01":
        # Spring sakura flight (0..4.6s) -> Summer ocean beach & flower ice-cream (4.6..9.2s)
        meta["dream_blend"] = smoothstep((t_s - 4.2) / 0.8)
        if t_s < 4.6:
            # Falling cherry blossom petals
            for k in range(14):
                px = (k * 145 + t_s * (110 + (k % 3) * 35)) % 2000 - 40
                py = ((k * 85 + t_s * 170) % 1120) - 20
                p_pts = ellipse_points(px, py, 12, 7, n=10, rot_deg=t_s * 90 + k * 25)
                layers.append(f'<path d="{catmull_rom_path(p_pts)}" fill="{PALETTE["pink_flower"]}" stroke="{PALETTE["ink"]}" stroke-width="1.2" opacity="0.88"/>')
            lx, ly = cubic_bezier_pt((240, 560), (680, 380), (1160, 540), (1620, 390), clamp(t_s / 4.6))
            wu, wl, wsy, wsm = wing_angles(t_s, hz=12.0, mode="fly")
            ld, ls = render_lili_dynamic_fragment(LiliPose(x=lx, y=ly, scale=0.95, facing="three_quarter_r", body_pitch_deg=12.0, wing_u_deg=wu, wing_l_deg=wl, wing_scale_y=wsy, wing_smear=wsm, arm_pose="fly", expression="joie"), "lili_s20spr")
            defs.append(ld)
            layers.append(ls)
        else:
            # Summer flower perch + tiny strawberry/vanilla ice cream cone!
            dp, bp = _draw_dynamic_poppy("sum_fl", 960, 1140, 960, 690, scale=1.22, sway_deg=math.sin(t_s * 1.6) * 4.0, has_face=False)
            defs.append(dp)
            layers.append(bp)
            wu, wl, wsy, _ = wing_angles(t_s, mode="folded")
            ld, ls = render_lili_dynamic_fragment(LiliPose(x=890, y=640 + math.sin(t_s * 2.2) * 5.0, scale=1.0, facing="three_quarter_r", wing_u_deg=wu, wing_l_deg=wl, wing_scale_y=wsy, arm_pose="default", blink=cel_blink_state(frame_idx, [210]), expression="joie"), "lili_s20sum")
            defs.append(ld)
            layers.append(ls)
            # Cute little ice cream cone held beside Lili
            layers.append(f'<path d="M 960,640 L 992,640 L 976,690 Z" fill="{PALETTE["straw"]}" stroke="{PALETTE["ink"]}" stroke-width="1.8"/><circle cx="976" cy="628" r="18" fill="{PALETTE["pink_flower"]}" stroke="{PALETTE["ink"]}" stroke-width="1.8"/>')

    elif shot_id == "S20_P02":
        v_ec = viseme_fn("ecureuil", frame_idx, 2)
        # Drifting autumn maple leaves + cute spotted mushrooms
        for k in range(10):
            px = (k * 195 + t_s * (95 + (k % 3) * 28)) % 2000 - 40
            py = ((k * 115 + t_s * 140) % 1120) - 20
            p_pts = ellipse_points(px, py, 16, 11, n=10, rot_deg=t_s * 85 + k * 40)
            layers.append(f'<path d="{catmull_rom_path(p_pts)}" fill="{PALETTE["squirrel_russet"]}" stroke="{PALETTE["ink"]}" stroke-width="1.3" opacity="0.9"/>')
        for mx_m, my_m, sc_m in [(520, 860, 0.9), (640, 880, 0.65)]:
            layers.append(f'<rect x="{mx_m - 12 * sc_m}" y="{my_m}" width="{24 * sc_m}" height="{48 * sc_m}" rx="6" fill="{PALETTE["cream_collar"]}" stroke="{PALETTE["ink"]}" stroke-width="1.8"/>')
            layers.append(f'<path d="M {mx_m - 42 * sc_m},{my_m + 6} Q {mx_m},{my_m - 48 * sc_m} {mx_m + 42 * sc_m},{my_m + 6} Z" fill="{PALETTE["poppy_red"]}" stroke="{PALETTE["ink"]}" stroke-width="2.0"/>')
            layers.append(f'<circle cx="{mx_m - 14 * sc_m}" cy="{my_m - 12 * sc_m}" r="{5 * sc_m}" fill="{PALETTE["cream_collar"]}"/><circle cx="{mx_m + 14 * sc_m}" cy="{my_m - 10 * sc_m}" r="{4 * sc_m}" fill="{PALETTE["cream_collar"]}"/>')
        de, be = _draw_dynamic_ecureuil("ecu_s20", 1220, 740, scale=1.08, tail_sway=math.sin(t_s * 3.0) * 14.0, paw_wave=0.5 + 0.5 * math.sin(t_s * 8.0) if v_ec.is_speaking else 0.4, viseme=v_ec.viseme, is_speaking=v_ec.is_speaking)
        defs.append(de)
        layers.append(be)
        wu, wl, wsy, _ = wing_angles(t_s, hz=9.5, mode="fly")
        ld, ls = render_lili_dynamic_fragment(LiliPose(x=740, y=570 + math.sin(t_s * 2.5) * 12.0, scale=1.0, facing="three_quarter_r", wing_u_deg=wu, wing_l_deg=wl, wing_scale_y=wsy, arm_pose="wave", action_t=t_s, blink=cel_blink_state(frame_idx, [88]), expression="joie"), "lili_s20p2")
        defs.append(ld)
        layers.append(ls)

    elif shot_id == "S20_P03":
        # WINTER SNOW ONLY: winter_mode=True (blue knitted wool bonnet + scarf) + winter_snowman!
        dw, bw = _draw_dynamic_snowman("snow_s20", 1240, 730, scale=1.22, scarf_sway=math.sin(t_s * 3.2) * 12.0)
        defs.append(dw)
        layers.append(bw)
        # Falling snowflakes
        for k in range(22):
            sx_f = (k * 92 + math.sin(t_s * 1.8 + k) * 38) % 1940
            sy_f = ((k * 67 + t_s * (110 + (k % 4) * 25)) % 1100)
            layers.append(f'<circle cx="{fmt(sx_f)}" cy="{fmt(sy_f)}" r="{fmt(4.0 + (k % 3) * 1.8)}" fill="{PALETTE["snow_white"]}" stroke="{PALETTE["construct_light"]}" stroke-width="1.0" opacity="0.9"/>')
        lx = lerp(640, 960, smoothstep(clamp(t_s / 5.0)))
        ly = 590 + math.sin(t_s * 2.6) * 14.0
        wu, wl, wsy, _ = wing_angles(t_s, hz=9.5, mode="fly")
        ld, ls = render_lili_dynamic_fragment(LiliPose(x=lx, y=ly, scale=0.98, facing="three_quarter_r", body_pitch_deg=8.0, wing_u_deg=wu, wing_l_deg=wl, wing_scale_y=wsy, arm_pose="hug" if t_s > 4.5 else "fly", blink=cel_blink_state(frame_idx, [110, 260]), expression="joie", winter_mode=True), "lili_s20p3")
        defs.append(ld)
        layers.append(ls)

    elif shot_id == "S20_P04":
        # Straw hat with pink flower IMMEDIATELY restored! Golden dusk poppy flight ("Bzzz...")
        v_lil = viseme_fn("lili", frame_idx, 2)
        meta["cam_pan_x"] = lerp(-24.0, 32.0, u)
        for pidx, (px, sc, ph) in enumerate([(420, 0.78, 0.0), (1460, 0.82, 1.4)]):
            d, b = _draw_dynamic_poppy(f"pdusk{pidx}", px, 1140, px, 840, scale=sc, sway_deg=math.sin(t_s * 1.8 + ph) * 5.0, has_face=False)
            defs.append(d)
            layers.append(b)
        lx, ly = cubic_bezier_pt((240, 560), (680, 460), (1180, 540), (1740, 420), smoothstep(u))
        wu, wl, wsy, wsm = wing_angles(t_s, hz=10.5, mode="fly")
        ld, ls = render_lili_dynamic_fragment(LiliPose(x=lx, y=ly, scale=0.96, facing="three_quarter_r", body_pitch_deg=10.0, wing_u_deg=wu, wing_l_deg=wl, wing_scale_y=wsy, wing_smear=wsm, arm_pose="fly", blink=cel_blink_state(frame_idx, [74]), expression="joie", viseme=v_lil.viseme, is_speaking=v_lil.is_speaking, winter_mode=False), "lili_s20p4")
        defs.append(ld)
        layers.append(ls)

    # =========================================================================
    # S21 — Le Retour à la Ruche
    # =========================================================================
    elif shot_id == "S21_P01":
        meta["cam_zoom"] = lerp(1.0, 1.08, smoothstep(u))
        for hi, (x0, y0, ph) in enumerate([(1160, 620, 0.0), (1320, 560, 1.1), (1460, 640, 2.2)]):
            dh, bh = _draw_dynamic_abeille_amie(f"hbw{hi}", x0 + math.sin(t_s * 2.5 + ph) * 24, y0 + math.cos(t_s * 3.0 + ph) * 16, scale=0.44, flip_x=True, wave_arm=True, wing_flap=math.sin(t_s * 24.0 + ph))
            defs.append(dh)
            layers.append(bh)
        lx, ly = cubic_bezier_pt((220, 260), (540, 420), (820, 560), (960, 580), ease_out_cubic(u))
        wu, wl, wsy, wsm = wing_angles(t_s, hz=12.5, mode="fly")
        ld, ls = render_lili_dynamic_fragment(LiliPose(x=lx, y=ly, scale=lerp(0.62, 1.0, u), facing="three_quarter_r", body_pitch_deg=14.0, wing_u_deg=wu, wing_l_deg=wl, wing_scale_y=wsy, wing_smear=wsm, arm_pose="wave", action_t=t_s, blink=cel_blink_state(frame_idx, [104]), expression="joie"), "lili_s21p1")
        defs.append(ld)
        layers.append(ls)

    elif shot_id == "S21_P02":
        v_aa = viseme_fn("abeille_amie", frame_idx, 2)
        v_lil = viseme_fn("lili", frame_idx, 2)
        # Background hive bees cheering
        for hi, (x0, y0, ph) in enumerate([(440, 460, 0.4), (1480, 440, 1.6), (1380, 580, 2.5)]):
            dh, bh = _draw_dynamic_abeille_amie(f"hbr{hi}", x0, y0 + math.sin(t_s * 2.4 + ph) * 14, scale=0.48, flip_x=(x0 > 960), wave_arm=True, wing_flap=math.sin(t_s * 22.0 + ph))
            defs.append(dh)
            layers.append(bh)
        hug_u = 1.0 - smoothstep((t_s - 2.4) / 1.4)
        aax = lerp(1110, 960, hug_u)
        lx = lerp(790, 900, hug_u)
        da, ba = _draw_dynamic_abeille_amie("aa_s21", aax, 610 + math.sin(t_s * 2.2) * 7, scale=0.72, flip_x=True, wave_arm=(hug_u < 0.3), wing_flap=math.sin(t_s * 20.0), viseme=v_aa.viseme, is_speaking=v_aa.is_speaking)
        defs.append(da)
        layers.append(ba)
        wu, wl, wsy, _ = wing_angles(t_s, mode="folded")
        ld, ls = render_lili_dynamic_fragment(LiliPose(x=lx, y=590 + math.sin(t_s * 2.4) * 7, scale=1.02, facing="three_quarter_r", wing_u_deg=wu, wing_l_deg=wl, wing_scale_y=wsy, arm_pose="hug" if hug_u > 0.35 else "read_map", blink=cel_blink_state(frame_idx, [92, 240]), expression="joie", viseme=v_lil.viseme, is_speaking=v_lil.is_speaking), "lili_s21p2")
        defs.append(ld)
        layers.append(ls)

    # =========================================================================
    # S22 — Épilogue & Morale Finale
    # =========================================================================
    elif shot_id == "S22_P01":
        # Heart trajectory traced in golden pollen grains across sunset sky!
        db1, bb1 = _draw_dynamic_butterfly("ep_bo", 460 + math.sin(t_s * 1.4) * 90, 720 + math.cos(t_s * 2.2) * 35, scale=0.62, kind="orange", wing_flap=0.6 + 0.4 * math.sin(t_s * 10.0))
        db2, bb2 = _draw_dynamic_butterfly("ep_bv", 1440 + math.cos(t_s * 1.5) * 90, 700 + math.sin(t_s * 2.4) * 35, scale=0.72, kind="violet", wing_flap=0.6 + 0.4 * math.sin(t_s * 10.5))
        defs.extend([db1, db2])
        layers.extend([bb1, bb2])

        def heart_xy(ht: float) -> Tuple[float, float]:
            ang = lerp(0.0, 2.0 * math.pi, clamp(ht))
            hx_r = 16.0 * (math.sin(ang) ** 3)
            hy_r = -(13.0 * math.cos(ang) - 5.0 * math.cos(2 * ang) - 2.0 * math.cos(3 * ang) - math.cos(4 * ang))
            return (960.0 + hx_r * 19.5, 420.0 + hy_r * 16.5)

        heart_u = clamp((t_s - 2.0) / 12.5)
        n_dots = int(heart_u * 80)
        for di in range(n_dots):
            px_h, py_h = heart_xy(di / 80.0)
            layers.append(f'<circle cx="{fmt(px_h)}" cy="{fmt(py_h)}" r="{fmt(4.5 + (di % 3) * 1.2)}" fill="{PALETTE["pollen"]}" stroke="{PALETTE["honey_shadow"]}" stroke-width="0.8" opacity="0.92"/>')
        lx, ly = (lerp(360, 960, smoothstep(t_s / 2.0)), lerp(620, heart_xy(0.0)[1], smoothstep(t_s / 2.0))) if t_s < 2.0 else (heart_xy(heart_u) if t_s < 14.5 else (lerp(heart_xy(1.0)[0], 1340, smoothstep((t_s - 14.5) / 3.5)), lerp(heart_xy(1.0)[1], 320, smoothstep((t_s - 14.5) / 3.5))))
        wu, wl, wsy, wsm = wing_angles(t_s, hz=11.5, mode="fly")
        ld, ls = render_lili_dynamic_fragment(LiliPose(x=lx, y=ly, scale=0.88, facing="three_quarter_r", body_pitch_deg=8.0, wing_u_deg=wu, wing_l_deg=wl, wing_scale_y=wsy, wing_smear=wsm, arm_pose="fly", blink=cel_blink_state(frame_idx, [120, 340]), expression="joie"), "lili_s22p1")
        defs.append(ld)
        layers.append(ls)

    elif shot_id == "S22_P02":
        v_lil = viseme_fn("lili", frame_idx, 2)
        turn_back = (t_s > 17.0)
        wu, wl, wsy, _ = wing_angles(t_s, hz=9.5, mode="fly")
        ld, ls = render_lili_dynamic_fragment(LiliPose(x=960, y=540 + math.sin(t_s * 2.2) * 10.0, scale=lerp(1.18, 0.92, smoothstep((t_s - 16.8) / 1.6)), facing=("back" if turn_back else "front"), wing_u_deg=wu, wing_l_deg=wl, wing_scale_y=wsy, arm_pose=("wave" if t_s > 13.5 and not turn_back else "default"), action_t=t_s, blink=cel_blink_state(frame_idx, [94, 240, 390]), expression="joie", viseme=v_lil.viseme, is_speaking=v_lil.is_speaking), "lili_s22p2")
        defs.append(ld)
        layers.append(ls)

    # =========================================================================
    # S23 — Générique Officiel V13 (BD p. 15 verbatim + V13 credits + Fade out)
    # =========================================================================
    elif shot_id == "S23_P01":
        # Twinkling painted stars
        for si, (sx_p, sy_p, ph) in enumerate([(180, 120, 0.2), (460, 88, 1.0), (740, 140, 1.8), (1120, 96, 0.6), (1460, 130, 2.2), (1760, 92, 1.4)]):
            tw = 0.45 + 0.50 * math.sin(t_s * 2.2 + ph)
            layers.append(f'<circle cx="{sx_p}" cy="{sy_p}" r="{fmt(3.0 + tw * 2.2)}" fill="#FFF4C8" opacity="{fmt(tw)}"/>')
        # Lili waving goodbye then gently settling into serene rest on organic left petal bed
        bd, bs = _draw_organic_petal_bed("s23_pet", 420, 845, sway=math.sin(t_s * 1.4) * 3.0, night=True, scale=0.88)
        defs.append(bd)
        layers.append(bs)
        rest_u = smoothstep((t_s - 10.0) / 8.0)
        wu, wl, wsy, _ = wing_angles(t_s, hz=6.0, mode=("fly" if t_s < 9.0 else "sleep"))
        closed_sleep = (t_s > 16.5)
        arm_p = "wave" if t_s < 8.5 else ("heart" if t_s < 14.0 else "sleep_curl")
        ld, ls = render_lili_dynamic_fragment(LiliPose(x=420, y=lerp(690, 740, rest_u) + math.sin(t_s * 1.4) * 4.0, scale=0.98, facing="three_quarter_r", body_pitch_deg=lerp(-4.0, 18.0, rest_u), head_pitch_deg=lerp(0.0, 12.0, rest_u), wing_u_deg=wu, wing_l_deg=wl, wing_scale_y=wsy, ant_droop=lerp(0.0, 0.55, rest_u), arm_pose=arm_p, action_t=t_s * 0.5, blink=("closed" if closed_sleep else cel_blink_state(frame_idx, [110, 280, 420])), expression="serenite" if closed_sleep else "joie"), "lili_s23")
        defs.append(ld)
        layers.append(ls)

        # Archival parchment scroll with top/bottom rollers & soft fade mask (NEVER slices lines mid-letter!)
        scroll_op = smoothstep(clamp(t_s / 0.9))
        defs.append(
            f'<linearGradient id="cred_fade_mask" x1="0" y1="0" x2="0" y2="1">'
            f'<stop offset="0%" stop-color="black"/>'
            f'<stop offset="8%" stop-color="white"/>'
            f'<stop offset="92%" stop-color="white"/>'
            f'<stop offset="100%" stop-color="black"/>'
            f'</linearGradient>'
            f'<mask id="cred_mask"><rect x="780" y="128" width="1000" height="824" fill="url(#cred_fade_mask)"/></mask>'
        )
        layers.append(f'<g opacity="{fmt(scroll_op)}">')
        layers.append(f'<rect x="760" y="114" width="1040" height="852" rx="12" fill="{PALETTE["paper"]}" fill-opacity="0.92" stroke="{PALETTE["ink"]}" stroke-width="2.5"/>')
        cred_lines = [
            ("L'ABEILLE VOYAGEUSE", 40, True),
            ("", 22, False),
            ("... Texte intégral et inédit ...", 28, False),
            ("Illustrations de Jérémy V.", 30, True),
            ("Couverture de P. SWILLE.V", 30, True),
            ("IA", 28, False),
            ("Anjou Édition Pour Les Nuls", 30, True),
            ("http://anjou-edition-pour-les-nuls.ags49.fr", 24, False),
            ("Dépôt légal du : 6 juillet 2020", 26, False),
            ("à : 92 INPI - Courbevoie - France", 26, False),
            ("(Publication destinée à la jeunesse).", 25, False),
            ("", 32, False),
            ("— RECONSTRUCTION V13 —", 32, True),
            ("Esthétique Animation Japonaise Traditionnelle 2D", 26, False),
            ("1920x1080 · 30 FPS Constants · Audio Français Métropolitain", 24, False),
            ("Voix & Bruitages V13 : Qwen3-TTS 1.7B VoiceDesign", 24, False),
            ("Musiques Approuvées : Opening OST · Thème Prairie · Ending OST", 24, False),
            ("", 24, False),
            ("Merci d'avoir voyagé avec Lili.", 30, True),
        ]
        scroll_y = lerp(955.0, -230.0, clamp(t_s / 21.8))
        txt_svg = []
        cy_txt = scroll_y
        for line_txt, fsz, is_bold in cred_lines:
            if line_txt:
                fw = "bold" if is_bold else "normal"
                safe_t = line_txt.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
                txt_svg.append(f'<text x="1280" y="{fmt(cy_txt)}" text-anchor="middle" font-family="Georgia, \'Times New Roman\', serif" font-size="{fsz}" font-weight="{fw}" fill="{PALETTE["ink"]}">{safe_t}</text>')
            cy_txt += fsz + 24
        layers.append('<g mask="url(#cred_mask)">' + "\n".join(txt_svg) + "</g>")
        # Top & bottom parchment scroll rollers framing text boundaries cleanly
        for ry_cap in (100, 956):
            layers.append(f'<rect x="742" y="{ry_cap}" width="1076" height="24" rx="12" fill="{PALETTE["straw"]}" stroke="{PALETTE["ink"]}" stroke-width="2.2"/>')
        layers.append("</g>")
        if t_s > 22.3:
            meta["fade_black"] = smoothstep((t_s - 22.3) / 1.6)

    # Subtle ambient living motes (pollen / dust / nocturnal fireflies) so NO unique cel drawing is ever static (D6)
    if not rough_mode and meta.get("fade_black", 0.0) < 0.85:
        is_night_shot = shot_id.startswith(("S18", "S19", "S23"))
        mote_col = PALETTE["lantern_core"] if is_night_shot else PALETTE["pollen"]
        for mi in range(8):
            mx_m = (mi * 247 + t_s * (36.0 + (mi % 3) * 14.0)) % 1960 - 20
            my_m = (mi * 139 + t_s * (14.0 + (mi % 2) * 9.0) + math.sin(t_s * 1.9 + mi) * 28.0) % 1100 - 10
            mr_m = (2.8 + (mi % 3) * 0.9) * (0.75 + 0.25 * math.sin(t_s * 3.1 + mi))
            mop = 0.34 + 0.24 * math.sin(t_s * 2.4 + mi * 1.3)
            layers.append(f'<circle cx="{fmt(mx_m)}" cy="{fmt(my_m)}" r="{fmt(mr_m)}" fill="{mote_col}" opacity="{fmt(mop)}"/>')

    # Optional rough sketch conversion (03_rough/ blue-line & sepia animator sketch)
    if rough_mode:
        # Wrap cel drawing with semi-transparent sketch filter & pale blue-sepia line guide
        rough_layers = [
            f'<g opacity="0.65" style="filter: saturate(0.25) contrast(0.92);">\n' + "\n".join(layers) + "\n</g>",
            f'<text x="48" y="64" font-family="Consolas, monospace" font-size="22" fill="{PALETTE["construct"]}">ROUGH ANIMATION · {shot_id} · F{frame_idx:04d}</text>',
        ]
        return svg_wrap(defs, rough_layers, WIDTH, HEIGHT), meta

    return svg_wrap(defs, layers, WIDTH, HEIGHT), meta


def render_layout_png(
    shot_id: str,
    shot_meta: Dict[str, Any],
    bg_mid_path: Path,
    out_path: Path,
) -> None:
    """Create traditional 01_layout.png (framing box, rule of thirds, trajectory arrows, camera note)."""
    import cv2
    import numpy as np

    buf = np.fromfile(str(bg_mid_path), dtype=np.uint8) if bg_mid_path.exists() else None
    bg = cv2.imdecode(buf, cv2.IMREAD_UNCHANGED) if buf is not None else None
    if bg is None:
        canvas = np.full((HEIGHT, WIDTH, 3), 235, dtype=np.uint8)
    else:
        if bg.shape[2] == 4:
            # Blend onto soft cream paper
            alpha = bg[:, :, 3:4].astype(np.float32) / 255.0
            paper = np.full((HEIGHT, WIDTH, 3), (216, 235, 243), dtype=np.float32)
            canvas = (bg[:, :, :3].astype(np.float32) * alpha + paper * (1.0 - alpha)).astype(np.uint8)
        else:
            canvas = bg[:, :, :3].copy()
        canvas = cv2.resize(canvas, (WIDTH, HEIGHT), interpolation=cv2.INTER_AREA)

    # Desaturate layout plate slightly + add sepia/cyan traditional layout markings
    canvas = (canvas.astype(np.float32) * 0.65 + 240.0 * 0.35).astype(np.uint8)
    cyan = (156, 135, 90)
    sepia = (22, 30, 46)

    # Safe frame + rule of thirds
    cv2.rectangle(canvas, (72, 48), (WIDTH - 72, HEIGHT - 48), sepia, 2)
    for rx in (WIDTH // 3, (2 * WIDTH) // 3):
        cv2.line(canvas, (rx, 48), (rx, HEIGHT - 48), cyan, 1, cv2.LINE_AA)
    for ry in (HEIGHT // 3, (2 * HEIGHT) // 3):
        cv2.line(canvas, (72, ry), (WIDTH - 72, ry), cyan, 1, cv2.LINE_AA)

    # Action arc arrow
    cv2.arrowedLine(canvas, (340, 560), (1460, 440), (52, 62, 201), 4, tipLength=0.04)
    cv2.circle(canvas, (340, 560), 42, cyan, 2, cv2.LINE_AA)
    cv2.circle(canvas, (1460, 440), 54, cyan, 2, cv2.LINE_AA)

    title = f"LAYOUT {shot_id} | {shot_meta.get('framing', {}).get('scale', '')} | {shot_meta.get('cadence', '')}"
    cam_txt = f"CAM: {shot_meta.get('camera_movement', '')[:88]}"
    cv2.rectangle(canvas, (72, 48), (WIDTH - 72, 118), (235, 228, 214), -1)
    cv2.putText(canvas, title, (92, 82), cv2.FONT_HERSHEY_SIMPLEX, 0.78, sepia, 2, cv2.LINE_AA)
    cv2.putText(canvas, cam_txt, (92, 108), cv2.FONT_HERSHEY_SIMPLEX, 0.56, (60, 64, 90), 1, cv2.LINE_AA)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    ok, enc = cv2.imencode(".png", canvas)
    if not ok:
        raise RuntimeError(f"Failed to encode layout PNG: {out_path}")
    tmp = out_path.with_suffix(".tmp.png")
    tmp.write_bytes(enc.tobytes())
    os.replace(tmp, out_path)


# ---------------------------------------------------------------------------
# Multiprocessing Persistent Playwright Pool (<= 5 CPU workers)
# ---------------------------------------------------------------------------
_WORKER_RAST: Optional[SvgRasterizer] = None


def _init_worker() -> None:
    import atexit

    global _WORKER_RAST
    _WORKER_RAST = SvgRasterizer()
    atexit.register(lambda: _WORKER_RAST.close() if _WORKER_RAST is not None else None)


def _render_worker_task(task: Tuple[str, str, int, int, bool]) -> str:
    svg_text, out_path_str, w, h, transparent = task
    assert _WORKER_RAST is not None
    _WORKER_RAST.render_svg_to_png(svg_text, Path(out_path_str), w, h, transparent=transparent)
    return out_path_str


def render_svg_batch_parallel(
    tasks: List[Tuple[str, Path, int, int, bool]],
    max_workers: int = 5,
) -> None:
    """Rasterize a batch of SVGs using <= 5 persistent Chromium workers."""
    import atexit
    from concurrent.futures import ProcessPoolExecutor

    workers = max(1, min(5, max_workers))
    payloads = [(svg, str(p), w, h, tr) for svg, p, w, h, tr in tasks]
    if workers == 1 or len(payloads) <= 4:
        with SvgRasterizer() as r:
            for svg, p, w, h, tr in tasks:
                r.render_svg_to_png(svg, p, w, h, transparent=tr)
        return

    with ProcessPoolExecutor(max_workers=workers, initializer=_init_worker) as pool:
        list(pool.map(_render_worker_task, payloads, chunksize=4))
