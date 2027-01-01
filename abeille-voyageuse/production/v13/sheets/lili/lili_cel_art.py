"""Hand-crafted traditional 2D cel animation SVG art generator for Lili (V13)."""

from __future__ import annotations

import math
from typing import Dict, List, Optional, Tuple

from .cel_svg_core import (
    PALETTE,
    Point,
    catmull_rom_path,
    cel_shape,
    ellipse_points,
    fmt,
    svg_wrap,
    tapered_bezier,
    tapered_polyline,
    var_ink_closed,
)


def _rot(pt: Point, cx: float, cy: float, deg: float) -> Point:
    r = math.radians(deg)
    c, s = math.cos(r), math.sin(r)
    dx, dy = pt[0] - cx, pt[1] - cy
    return (cx + dx * c - dy * s, cy + dx * s + dy * c)


def _shift_pts(pts: List[Point], dx: float, dy: float) -> List[Point]:
    return [(x + dx, y + dy) for x, y in pts]


def _draw_flower_5petal(cx: float, cy: float, scale: float = 1.0, rot_deg: float = 0.0, squash_x: float = 1.0) -> str:
    """Draw canonical 5-petal pink flower + 2 green leaves in cel 2D."""
    ink = PALETTE["ink"]
    parts: List[str] = []

    def tf(x: float, y: float) -> Point:
        px, py = x * scale * squash_x, y * scale
        return _rot((cx + px, cy + py), cx, cy, rot_deg)

    # Two green leaves behind flower
    for l_ang, lx, ly in [(-135, -18, -8), (38, 18, 12)]:
        rad = math.radians(l_ang)
        ca, sa = math.cos(rad), math.sin(rad)

        def lp(u: float, v: float) -> Point:
            return tf(lx + (u * ca - v * sa), ly + (u * sa + v * ca))

        leaf_pts = [lp(0, 0), lp(11, -9), lp(25, -4), lp(31, 0), lp(23, 7), lp(10, 8)]
        d_leaf = catmull_rom_path(leaf_pts, closed=True)
        d_mid = f"M {fmt(lp(1, 0)[0])},{fmt(lp(1, 0)[1])} L {fmt(lp(26, 0)[0])},{fmt(lp(26, 0)[1])}"
        parts.append(f'<path d="{d_leaf}" fill="{PALETTE["leaf"]}"/>')
        # Cel shadow half on leaf
        sh_pts = [lp(0, 0), lp(31, 0), lp(23, 7), lp(10, 8)]
        parts.append(f'<path d="{catmull_rom_path(sh_pts, closed=True)}" fill="{PALETTE["leaf_shadow"]}" opacity="0.55"/>')
        parts.append(f'<path d="{d_mid}" fill="none" stroke="{ink}" stroke-width="1.2" stroke-linecap="round"/>')
        parts.append(var_ink_closed(leaf_pts, base_w=1.8, shadow_boost=0.8))

    # 5 pink petals
    for k in range(5):
        ang = math.radians(-90 + k * 72)
        ca, sa = math.cos(ang), math.sin(ang)

        def pp(u: float, v: float) -> Point:
            return tf(u * ca - v * sa, u * sa + v * ca)

        petal_pts = [
            pp(4, -3),
            pp(16, -12),
            pp(27, -7),
            pp(29, 0),
            pp(27, 7),
            pp(16, 12),
            pp(4, 3),
        ]
        d_p = catmull_rom_path(petal_pts, closed=True)
        parts.append(f'<path d="{d_p}" fill="{PALETTE["pink_flower"]}"/>')
        # Cel shadow near center
        sh_p = [pp(4, 0), pp(14, 2), pp(16, 10), pp(5, 4)]
        parts.append(f'<path d="{catmull_rom_path(sh_p, closed=True)}" fill="{PALETTE["pink_flower_shadow"]}" opacity="0.6"/>')
        parts.append(var_ink_closed(petal_pts, base_w=1.7, shadow_boost=0.7))
        # Delicate petal vein tick
        v0, v1 = pp(8, 0), pp(19, 0)
        parts.append(tapered_polyline([v0, v1], w_start=1.1, w_mid=0.9, w_end=0.3, color=PALETTE["pink_flower_shadow"]))

    # Yellow pollen center
    c_pts = ellipse_points(cx, cy, 7.2 * scale * squash_x, 7.2 * scale, n=12, rot_deg=rot_deg)
    parts.append(f'<path d="{catmull_rom_path(c_pts)}" fill="{PALETTE["pollen"]}"/>')
    parts.append(var_ink_closed(c_pts, base_w=1.6, shadow_boost=0.6))
    return "\n".join(parts)


def _draw_wings(
    cx: float,
    cy: float,
    wing_mode: str = "mid",
    facing: str = "three_quarter_r",
    flip_x: bool = False,
) -> str:
    """Draw canonical translucent veined bee wings with expressive cel linework."""
    parts: List[str] = []
    sx = -1.0 if flip_x else 1.0

    # Wing angle presets (angle in degrees relative to upper-left behind back)
    if wing_mode == "up":
        u_rot, l_rot, scale_y = -34, -8, 1.05
    elif wing_mode == "down":
        u_rot, l_rot, scale_y = 14, 34, 0.94
    elif wing_mode == "brake":
        u_rot, l_rot, scale_y = -42, -16, 1.08
    elif wing_mode == "folded":
        u_rot, l_rot, scale_y = 22, 38, 0.78
    elif wing_mode == "sleep":
        u_rot, l_rot, scale_y = 32, 46, 0.68
    else:  # mid / default
        u_rot, l_rot, scale_y = -18, 10, 1.02

    def draw_single_wing(ox: float, oy: float, w_len: float, w_ht: float, rot: float, alpha: float = 0.74) -> None:
        # Organic teardrop/bee-wing contour pointing backward (-sx)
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
        d = catmull_rom_path(pts, closed=True)
        parts.append(f'<path d="{d}" fill="{PALETTE["wing"]}" fill-opacity="{fmt(alpha)}"/>')
        # Subtle cel tint band along trailing edge
        band_raw = [
            (-w_len * 0.25, w_ht * 0.20),
            (-w_len * 0.88, w_ht * 0.28),
            (-w_len * 0.98, 0.0),
            (-w_len * 0.40, w_ht * 0.39),
        ]
        b_pts = [_rot((ox + px * sx, oy + py * scale_y), ox, oy, rot * sx) for px, py in band_raw]
        parts.append(f'<path d="{catmull_rom_path(b_pts, closed=True)}" fill="{PALETTE["wing_tint"]}" fill-opacity="0.48"/>')
        # Delicate branching veins
        veins = [
            [(0, 0), (-w_len * 0.45, -w_ht * 0.18), (-w_len * 0.88, -w_ht * 0.16)],
            [(-w_len * 0.35, -w_ht * 0.14), (-w_len * 0.68, -w_ht * 0.38)],
            [(-w_len * 0.28, 0.0), (-w_len * 0.78, w_ht * 0.14)],
        ]
        for v in veins:
            v_pts = [_rot((ox + px * sx, oy + py * scale_y), ox, oy, rot * sx) for px, py in v]
            parts.append(tapered_polyline(v_pts, w_start=1.6, w_mid=1.1, w_end=0.4, color=PALETTE["wing_vein"], opacity=0.75))
        parts.append(var_ink_closed(pts, base_w=1.8, shadow_boost=0.7, color=PALETTE["ink_soft"]))

    if facing in ("front", "back"):
        # Symmetric left & right wings
        for side_sx in (-1.0, 1.0):
            sx = side_sx
            draw_single_wing(cx + 26 * sx * -1, cy - 18, 102, 66, u_rot, alpha=0.74)
            draw_single_wing(cx + 20 * sx * -1, cy + 12, 74, 48, l_rot, alpha=0.68)
    else:
        # Far-side subtle wing peeking behind
        draw_single_wing(cx - 12 * sx, cy - 28, 104, 64, u_rot - 10, alpha=0.55)
        # Main near-side upper + lower wings
        draw_single_wing(cx - 22 * sx, cy - 18, 128, 80, u_rot, alpha=0.78)
        draw_single_wing(cx - 20 * sx, cy + 12, 90, 56, l_rot, alpha=0.72)

    return "\n".join(parts)


def _draw_backpack(cx: float, cy: float, facing: str = "three_quarter_r", flip_x: bool = False) -> Tuple[str, str]:
    """Draw canonical brown leather backpack with flap & brass buckles."""
    sx = -1.0 if flip_x else 1.0
    defs: List[str] = []
    parts: List[str] = []

    if facing == "front":
        return "", ""  # Only straps visible from front

    if facing == "back":
        # Centered full backpack on Lili's back
        pack_pts = [
            (cx - 38, cy - 36),
            (cx + 38, cy - 36),
            (cx + 44, cy + 4),
            (cx + 40, cy + 42),
            (cx, cy + 48),
            (cx - 40, cy + 42),
            (cx - 44, cy + 4),
        ]
        sh = f'<path d="{catmull_rom_path([(cx - 42, cy + 10), (cx + 42, cy + 10), (cx + 40, cy + 45), (cx, cy + 50), (cx - 40, cy + 45)])}" fill="{PALETTE["leather_shadow"]}"/>'
        d1, b1 = cel_shape("bp_main_back", pack_pts, PALETTE["leather"], shadow_svg=sh, base_w=2.3, shadow_boost=1.2)
        defs.append(d1)
        parts.append(b1)
        # Top flap
        flap_pts = [(cx - 38, cy - 36), (cx + 38, cy - 36), (cx + 41, cy - 2), (cx, cy + 6), (cx - 41, cy - 2)]
        d2, b2 = cel_shape("bp_flap_back", flap_pts, PALETTE["leather_light"], base_w=2.0, shadow_boost=0.8)
        defs.append(d2)
        parts.append(b2)
        # Two vertical leather straps & brass buckles
        for bx in (cx - 20, cx + 20):
            s_pts = [(bx - 5, cy - 34), (bx + 5, cy - 34), (bx + 5, cy + 28), (bx - 5, cy + 28)]
            parts.append(f'<path d="{catmull_rom_path(s_pts)}" fill="{PALETTE["leather_shadow"]}" stroke="{PALETTE["ink"]}" stroke-width="1.6"/>')
            parts.append(f'<rect x="{fmt(bx - 7)}" y="{fmt(cy + 2)}" width="14" height="10" rx="2" fill="{PALETTE["brass"]}" stroke="{PALETTE["ink"]}" stroke-width="1.5"/>')
        return "\n".join(defs), "\n".join(parts)

    # 3/4 or profile view: backpack tucked on back side (-sx)
    ox = cx - 44 * sx
    oy = cy + 4
    pack_pts = [
        (ox - 24 * sx, oy - 32),
        (ox + 16 * sx, oy - 30),
        (ox + 22 * sx, oy + 14),
        (ox + 12 * sx, oy + 42),
        (ox - 22 * sx, oy + 40),
        (ox - 30 * sx, oy + 6),
    ]
    sh_pts = [(ox - 26 * sx, oy + 12), (ox + 22 * sx, oy + 8), (ox + 14 * sx, oy + 44), (ox - 24 * sx, oy + 42)]
    d1, b1 = cel_shape(
        f"bp_side_{'l' if flip_x else 'r'}",
        pack_pts,
        PALETTE["leather"],
        shadow_svg=f'<path d="{catmull_rom_path(sh_pts)}" fill="{PALETTE["leather_shadow"]}"/>',
        base_w=2.2,
        shadow_boost=1.1,
    )
    defs.append(d1)
    parts.append(b1)
    # Flap
    flap_pts = [(ox - 24 * sx, oy - 32), (ox + 14 * sx, oy - 30), (ox + 16 * sx, oy - 2), (ox - 10 * sx, oy + 4), (ox - 27 * sx, oy - 6)]
    d2, b2 = cel_shape(f"bp_flap_{'l' if flip_x else 'r'}", flap_pts, PALETTE["leather_light"], base_w=1.8, shadow_boost=0.8)
    defs.append(d2)
    parts.append(b2)
    # Strap + brass buckle on side
    bx = ox - 5 * sx
    parts.append(
        f'<path d="M {fmt(bx - 4)},{fmt(oy - 28)} L {fmt(bx + 4)},{fmt(oy - 28)} L {fmt(bx + 4)},{fmt(oy + 22)} L {fmt(bx - 4)},{fmt(oy + 22)} Z" fill="{PALETTE["leather_shadow"]}" stroke="{PALETTE["ink"]}" stroke-width="1.4"/>'
    )
    parts.append(
        f'<rect x="{fmt(bx - 6)}" y="{fmt(oy - 2)}" width="12" height="9" rx="2" fill="{PALETTE["brass"]}" stroke="{PALETTE["ink"]}" stroke-width="1.4"/>'
    )
    return "\n".join(defs), "\n".join(parts)


def _draw_mouth(cx: float, cy: float, viseme: str = "REST", expression: str = "joie", sx: float = 1.0) -> str:
    """Draw expressive 2D cel mouth matching the 8 French phonemes or expression."""
    ink = PALETTE["ink"]
    # Expression overrides if viseme is default
    if viseme == "EXPR":
        if expression == "joie":
            viseme = "A"
        elif expression == "fou_rire":
            return (
                f'<path d="M {fmt(cx - 16)},{fmt(cy - 4)} Q {fmt(cx)},{fmt(cy + 2)} {fmt(cx + 16)},{fmt(cy - 4)} '
                f'C {fmt(cx + 15)},{fmt(cy + 18)} {fmt(cx - 15)},{fmt(cy + 18)} {fmt(cx - 16)},{fmt(cy - 4)} Z" '
                f'fill="{PALETTE["mouth_inside"]}" stroke="{ink}" stroke-width="2.0" stroke-linejoin="round"/>'
                f'<path d="M {fmt(cx - 10)},{fmt(cy + 8)} Q {fmt(cx)},{fmt(cy + 2)} {fmt(cx + 10)},{fmt(cy + 8)} '
                f'Q {fmt(cx)},{fmt(cy + 16)} {fmt(cx - 10)},{fmt(cy + 8)} Z" fill="{PALETTE["tongue"]}"/>'
            )
        elif expression == "surprise":
            viseme = "O"
        elif expression == "emerveillement":
            return (
                f'<ellipse cx="{fmt(cx)}" cy="{fmt(cy + 3)}" rx="9" ry="10.5" fill="{PALETTE["mouth_inside"]}" stroke="{ink}" stroke-width="2.0"/>'
                f'<ellipse cx="{fmt(cx)}" cy="{fmt(cy + 9)}" rx="5.5" ry="3.8" fill="{PALETTE["tongue"]}"/>'
            )
        elif expression == "tristesse":
            return tapered_bezier((cx - 11, cy + 7), (cx - 4, cy + 1), (cx + 4, cy + 1), (cx + 11, cy + 7), 1.0, 2.3, 1.0, color=ink)
        elif expression == "inquietude":
            return tapered_bezier((cx - 10, cy + 5), (cx - 3, cy + 1), (cx + 3, cy + 7), (cx + 10, cy + 3), 1.0, 2.2, 1.0, color=ink)
        elif expression == "serenite":
            return tapered_bezier((cx - 10, cy + 1), (cx - 4, cy + 6), (cx + 4, cy + 6), (cx + 10, cy + 1), 0.9, 2.1, 0.9, color=ink)

    if viseme == "M_B_P":
        return (
            tapered_bezier((cx - 11, cy + 2), (cx - 4, cy + 4), (cx + 4, cy + 4), (cx + 11, cy + 2), 0.9, 2.5, 0.9, color=ink)
            + f'<path d="M {fmt(cx - 12)},{fmt(cy)} L {fmt(cx - 11)},{fmt(cy + 4)}" stroke="{ink}" stroke-width="1.3" stroke-linecap="round"/>'
            + f'<path d="M {fmt(cx + 12)},{fmt(cy)} L {fmt(cx + 11)},{fmt(cy + 4)}" stroke="{ink}" stroke-width="1.3" stroke-linecap="round"/>'
        )
    if viseme == "A":
        return (
            f'<path d="M {fmt(cx - 13)},{fmt(cy - 2)} Q {fmt(cx)},{fmt(cy - 1)} {fmt(cx + 13)},{fmt(cy - 2)} '
            f'C {fmt(cx + 12)},{fmt(cy + 16)} {fmt(cx - 12)},{fmt(cy + 16)} {fmt(cx - 13)},{fmt(cy - 2)} Z" '
            f'fill="{PALETTE["mouth_inside"]}" stroke="{ink}" stroke-width="2.0" stroke-linejoin="round"/>'
            f'<path d="M {fmt(cx - 8)},{fmt(cy + 9)} Q {fmt(cx)},{fmt(cy + 4)} {fmt(cx + 8)},{fmt(cy + 9)} '
            f'Q {fmt(cx)},{fmt(cy + 15)} {fmt(cx - 8)},{fmt(cy + 9)} Z" fill="{PALETTE["tongue"]}"/>'
        )
    if viseme == "E_I":
        return (
            f'<path d="M {fmt(cx - 15)},{fmt(cy)} Q {fmt(cx)},{fmt(cy - 3)} {fmt(cx + 15)},{fmt(cy)} '
            f'Q {fmt(cx + 12)},{fmt(cy + 8)} {fmt(cx)},{fmt(cy + 8)} Q {fmt(cx - 12)},{fmt(cy + 8)} {fmt(cx - 15)},{fmt(cy)} Z" '
            f'fill="{PALETTE["mouth_inside"]}" stroke="{ink}" stroke-width="1.9" stroke-linejoin="round"/>'
            f'<path d="M {fmt(cx - 11)},{fmt(cy + 1.5)} Q {fmt(cx)},{fmt(cy + 3)} {fmt(cx + 11)},{fmt(cy + 1.5)}" stroke="{PALETTE["eye_highlight"]}" stroke-width="2.2" stroke-linecap="round"/>'
        )
    if viseme == "O":
        return (
            f'<ellipse cx="{fmt(cx)}" cy="{fmt(cy + 4)}" rx="8.5" ry="10" fill="{PALETTE["mouth_inside"]}" stroke="{ink}" stroke-width="2.0"/>'
            f'<ellipse cx="{fmt(cx)}" cy="{fmt(cy + 10)}" rx="4.5" ry="2.8" fill="{PALETTE["tongue"]}"/>'
        )
    if viseme == "U_OU":
        return f'<ellipse cx="{fmt(cx)}" cy="{fmt(cy + 4)}" rx="5.4" ry="6.2" fill="{PALETTE["mouth_inside"]}" stroke="{ink}" stroke-width="2.0"/>'
    if viseme == "F_V":
        return (
            f'<path d="M {fmt(cx - 12)},{fmt(cy)} Q {fmt(cx)},{fmt(cy - 2)} {fmt(cx + 12)},{fmt(cy)} '
            f'Q {fmt(cx + 9)},{fmt(cy + 5.5)} {fmt(cx)},{fmt(cy + 5.5)} Q {fmt(cx - 9)},{fmt(cy + 5.5)} {fmt(cx - 12)},{fmt(cy)} Z" '
            f'fill="{PALETTE["eye_highlight"]}" stroke="{ink}" stroke-width="1.6" stroke-linejoin="round"/>'
            + tapered_bezier((cx - 11, cy + 5.5), (cx - 4, cy + 8.5), (cx + 4, cy + 8.5), (cx + 11, cy + 5.5), 0.8, 2.1, 0.8, color=ink)
        )
    if viseme == "L_N_T":
        return (
            f'<path d="M {fmt(cx - 11)},{fmt(cy)} Q {fmt(cx)},{fmt(cy - 1)} {fmt(cx + 11)},{fmt(cy)} '
            f'Q {fmt(cx + 9)},{fmt(cy + 10)} {fmt(cx)},{fmt(cy + 10)} Q {fmt(cx - 9)},{fmt(cy + 10)} {fmt(cx - 11)},{fmt(cy)} Z" '
            f'fill="{PALETTE["mouth_inside"]}" stroke="{ink}" stroke-width="1.9" stroke-linejoin="round"/>'
            f'<path d="M {fmt(cx - 6)},{fmt(cy + 3)} Q {fmt(cx)},{fmt(cy - 0.5)} {fmt(cx + 6)},{fmt(cy + 3)}" fill="none" stroke="{PALETTE["tongue"]}" stroke-width="2.6" stroke-linecap="round"/>'
        )
    # REST
    return tapered_bezier((cx - 10, cy + 1), (cx - 4, cy + 6.5), (cx + 4, cy + 6.5), (cx + 10, cy + 1), 0.9, 2.2, 0.9, color=ink)


def _draw_eye(cx: float, cy: float, rx: float, ry: float, expression: str = "joie", is_left_eye: bool = True, look_dx: float = 0.0) -> str:
    """Draw canonical warm brown cel eye (NO oversized mobile-game plastic blobs)."""
    ink = PALETTE["ink"]
    if expression in ("serenite", "sleep"):
        # Serene closed curved eyelid
        curve_dir = 4.5 if expression == "sleep" else -5.0
        return tapered_bezier(
            (cx - rx * 0.95, cy + 2),
            (cx - rx * 0.35, cy + 2 + curve_dir),
            (cx + rx * 0.35, cy + 2 + curve_dir),
            (cx + rx * 0.95, cy + 2),
            0.8, 2.6, 0.8, color=ink,
        )
    if expression == "fou_rire":
        # Happy laughing arched eyes (^ ^)
        return tapered_bezier(
            (cx - rx * 0.95, cy + 4),
            (cx - rx * 0.35, cy - 11),
            (cx + rx * 0.35, cy - 11),
            (cx + rx * 0.95, cy + 4),
            0.9, 3.0, 0.9, color=ink,
        )

    erx, ery = rx, ry
    if expression == "surprise":
        erx *= 1.08
        ery *= 1.12
    elif expression == "emerveillement":
        erx *= 1.06
        ery *= 1.08
    elif expression == "tristesse":
        ery *= 0.90

    pts = ellipse_points(cx, cy, erx, ery, n=16)
    d = catmull_rom_path(pts)
    out = [f'<path d="{d}" fill="{PALETTE["eye_dark"]}"/>']
    # Warm chestnut lower iris crescent (crisp cel separation)
    iris_cx = cx + look_dx
    iris_cy = cy + ery * 0.34
    out.append(
        f'<ellipse cx="{fmt(iris_cx)}" cy="{fmt(iris_cy)}" rx="{fmt(erx * 0.72)}" ry="{fmt(ery * 0.44)}" fill="{PALETTE["eye_iris"]}"/>'
    )
    # Small pupil center
    out.append(
        f'<ellipse cx="{fmt(cx + look_dx)}" cy="{fmt(cy - ery * 0.05)}" rx="{fmt(erx * 0.44)}" ry="{fmt(ery * 0.48)}" fill="{PALETTE["eye_dark"]}"/>'
    )
    # Single subtle natural catchlight (no generic plastic giant multi-blobs)
    hl_r = max(2.8, erx * 0.24)
    out.append(
        f'<circle cx="{fmt(cx - erx * 0.32 + look_dx * 0.4)}" cy="{fmt(cy - ery * 0.34)}" r="{fmt(hl_r)}" fill="{PALETTE["eye_highlight"]}"/>'
    )
    if expression == "emerveillement":
        out.append(
            f'<circle cx="{fmt(cx + erx * 0.28)}" cy="{fmt(cy + ery * 0.22)}" r="{fmt(hl_r * 0.45)}" fill="{PALETTE["eye_highlight"]}" opacity="0.85"/>'
        )
    # Soft outer upper lid + single delicate eyelash tick
    out.append(var_ink_closed(pts, base_w=1.8, shadow_boost=0.8))
    lash_dir = -1.0 if is_left_eye else 1.0
    lx0 = cx + lash_dir * erx * 0.88
    ly0 = cy - ery * 0.28
    out.append(
        tapered_bezier(
            (lx0, ly0),
            (lx0 + lash_dir * 4.5, ly0 - 4.0),
            (lx0 + lash_dir * 6.5, ly0 - 6.5),
            (lx0 + lash_dir * 8.0, ly0 - 8.0),
            2.2, 1.4, 0.3, color=ink,
        )
    )
    # Sad tear glint if tristesse
    if expression == "tristesse":
        out.append(
            f'<ellipse cx="{fmt(cx + lash_dir * erx * 0.38)}" cy="{fmt(cy + ery * 0.68)}" rx="{fmt(erx * 0.24)}" ry="{fmt(ery * 0.14)}" fill="{PALETTE["wing"]}" opacity="0.85"/>'
        )
    return "\n".join(out)


def _draw_brow(cx: float, cy: float, w: float, expression: str = "joie", is_left: bool = True) -> str:
    ink = PALETTE["ink"]
    sign = -1.0 if is_left else 1.0
    if expression == "tristesse":
        return tapered_bezier((cx - w, cy + 2), (cx - w * 0.3, cy - 3 * sign), (cx + w * 0.3, cy + 3 * sign), (cx + w, cy - 2), 0.7, 2.1, 0.7, color=ink)
    if expression == "inquietude":
        return tapered_bezier((cx - w, cy + 3 * (-sign)), (cx - w * 0.3, cy - 2), (cx + w * 0.3, cy - 2), (cx + w, cy + 3 * sign), 0.7, 2.1, 0.7, color=ink)
    if expression in ("surprise", "emerveillement"):
        return tapered_bezier((cx - w, cy - 3), (cx - w * 0.3, cy - 10), (cx + w * 0.3, cy - 10), (cx + w, cy - 3), 0.7, 2.0, 0.7, color=ink)
    # Gentle cheerful arch
    return tapered_bezier((cx - w, cy + 2), (cx - w * 0.3, cy - 5), (cx + w * 0.3, cy - 5), (cx + w, cy + 2), 0.7, 2.0, 0.7, color=ink)


def _draw_straw_hat(
    cx: float,
    cy: float,
    facing: str = "three_quarter_r",
    tilt_deg: float = 0.0,
    hat_scale: float = 1.0,
    uid: str = "hat",
    show_antennae: bool = True,
    antenna_droop: float = 0.0,
    winter_mode: bool = False,
) -> Tuple[str, str]:
    """
    Draw Lili's canonical straw hat (with flower strictly on Lili's RIGHT side)
    OR winter blue wool bonnet (S20 snow ONLY). Zero human hair!
    """
    defs: List[str] = []
    parts: List[str] = []
    ink = PALETTE["ink"]

    if facing == "three_quarter_l":
        sx = -1.0
        brim_tilt = -8.0
    elif facing == "profile_l":
        sx = -1.0
        brim_tilt = -6.0
    elif facing == "profile_r":
        sx = 1.0
        brim_tilt = 6.0
    elif facing == "front":
        sx = 1.0
        brim_tilt = 0.0
    elif facing == "back":
        sx = 1.0
        brim_tilt = 0.0
    else:  # three_quarter_r
        sx = 1.0
        brim_tilt = 8.0

    # Antennae positions (graceful curved S-arcs emerging smoothly from crown/forehead area)
    if facing == "front":
        ant_specs = [((-22, -74), (-34, -124), (-52, -144), (-64, -146)), ((22, -74), (34, -124), (52, -144), (64, -146))]
    elif facing == "back":
        ant_specs = [((-20, -72), (-32, -120), (-48, -140), (-58, -142)), ((20, -72), (32, -120), (48, -140), (58, -142))]
    elif facing in ("profile_r", "profile_l"):
        ps = 1.0 if facing == "profile_r" else -1.0
        ant_specs = [((18 * ps, -74), (32 * ps, -122), (52 * ps, -142), (66 * ps, -142)), ((2 * ps, -78), (12 * ps, -126), (28 * ps, -146), (42 * ps, -148))]
    else:
        ant_specs = [
            ((4 * sx, -72), (16 * sx, -124), (36 * sx, -144), (52 * sx, -144)),
            ((36 * sx, -64), (54 * sx, -110), (78 * sx, -122), (96 * sx, -120)),
        ]

    # Antennae rendered behind/through hat top
    ant_svg_parts: List[str] = []
    if show_antennae:
        for base, c1, c2, tip in ant_specs:
            b = (cx + base[0] * hat_scale, cy + base[1] * hat_scale)
            p1 = (cx + c1[0] * hat_scale, cy + (c1[1] + antenna_droop * 14) * hat_scale)
            p2 = (cx + c2[0] * hat_scale, cy + (c2[1] + antenna_droop * 22) * hat_scale)
            t = (cx + tip[0] * hat_scale, cy + (tip[1] + antenna_droop * 28) * hat_scale)
            ant_svg_parts.append(
                tapered_bezier(b, p1, p2, t, 2.8, 2.2, 1.9, color=PALETTE["velvet_brown"])
            )
            bulb = ellipse_points(t[0], t[1], 11.5 * hat_scale, 8.2 * hat_scale, n=12, rot_deg=12 * sx)
            ant_svg_parts.append(f'<path d="{catmull_rom_path(bulb)}" fill="{PALETTE["velvet_brown"]}"/>')
            ant_svg_parts.append(
                f'<ellipse cx="{fmt(t[0] - 2.5)}" cy="{fmt(t[1] - 2.2)}" rx="{fmt(4.2 * hat_scale)}" ry="{fmt(2.2 * hat_scale)}" fill="{PALETTE["ink_soft"]}" opacity="0.6"/>'
            )
            ant_svg_parts.append(var_ink_closed(bulb, base_w=1.8, shadow_boost=0.8))

    if winter_mode:
        # S20 Snow ONLY: Blue knitted wool bonnet + pompom (no straw hat, no flower)
        dome_pts = [
            (cx - 88 * hat_scale, cy - 18 * hat_scale),
            (cx - 78 * hat_scale, cy - 72 * hat_scale),
            (cx - 32 * hat_scale, cy - 96 * hat_scale),
            (cx + 32 * hat_scale, cy - 96 * hat_scale),
            (cx + 78 * hat_scale, cy - 72 * hat_scale),
            (cx + 88 * hat_scale, cy - 18 * hat_scale),
            (cx + 42 * hat_scale, cy - 32 * hat_scale),
            (cx - 42 * hat_scale, cy - 32 * hat_scale),
        ]
        sh = f'<path d="M {fmt(cx + 15)},{fmt(cy - 98)} L {fmt(cx + 95)},{fmt(cy - 98)} L {fmt(cx + 95)},{fmt(cy - 10)} L {fmt(cx + 18)},{fmt(cy - 10)} Z" fill="{PALETTE["winter_blue_shadow"]}" opacity="0.7"/>'
        d1, b1 = cel_shape(f"{uid}_wdome", dome_pts, PALETTE["winter_blue"], shadow_svg=sh, base_w=2.3, shadow_boost=1.2)
        defs.append(d1)
        parts.append(b1)
        # Knit cuff (arch-curved + clip-guarded knit rib ticks strictly inside cuff)
        cuff_pts = [
            (cx - 92 * hat_scale, cy - 28 * hat_scale),
            (cx, cy - 44 * hat_scale),
            (cx + 92 * hat_scale, cy - 28 * hat_scale),
            (cx + 94 * hat_scale, cy - 6 * hat_scale),
            (cx, cy - 22 * hat_scale),
            (cx - 94 * hat_scale, cy - 6 * hat_scale),
        ]
        rib_ticks: List[str] = []
        for kx in range(-72, 76, 18):
            u = kx / 92.0
            arch_dy = -16.0 * max(0.0, 1.0 - u * u)
            y_top = cy + (-25.0 + arch_dy) * hat_scale
            y_bot = cy + (-9.0 + arch_dy) * hat_scale
            x_top = cx + kx * hat_scale
            x_bot = cx + (kx * 1.02) * hat_scale
            rib_ticks.append(
                f'<line x1="{fmt(x_top)}" y1="{fmt(y_top)}" x2="{fmt(x_bot)}" y2="{fmt(y_bot)}" '
                f'stroke="{PALETTE["winter_blue_shadow"]}" stroke-width="1.6" stroke-linecap="round"/>'
            )
        d2, b2 = cel_shape(
            f"{uid}_wcuff",
            cuff_pts,
            PALETTE["winter_blue_light"],
            extra_inside_svg="\n".join(rib_ticks),
            base_w=2.0,
            shadow_boost=0.9,
        )
        defs.append(d2)
        parts.append(b2)
        # Fluffy pompom
        pom_pts = ellipse_points(cx, cy - 104 * hat_scale, 20 * hat_scale, 18 * hat_scale, n=14, wobble=0.09)
        d3, b3 = cel_shape(f"{uid}_wpom", pom_pts, PALETTE["cream_collar"], base_w=2.0, shadow_boost=0.9)
        defs.append(d3)
        parts.append(b3)
        parts.extend(ant_svg_parts)
        hat_group = f'<g transform="rotate({fmt(tilt_deg)} {fmt(cx)} {fmt(cy)})">\n' + "\n".join(parts) + "\n</g>"
        return "\n".join(defs), hat_group

    # Canonical Straw Hat
    # Brim underside (visible curving smoothly over brow, cleanly hiding ribbon base)
    if facing in ("front", "back"):
        brim_pts = [
            (cx - 114 * hat_scale, cy - 12 * hat_scale),
            (cx - 80 * hat_scale, cy - 36 * hat_scale),
            (cx, cy - 45 * hat_scale),
            (cx + 80 * hat_scale, cy - 36 * hat_scale),
            (cx + 114 * hat_scale, cy - 12 * hat_scale),
            (cx + 76 * hat_scale, cy - 22 * hat_scale),
            (cx, cy - 28 * hat_scale),
            (cx - 76 * hat_scale, cy - 22 * hat_scale),
        ]
    else:
        brim_pts = [
            (cx - 110 * sx * hat_scale, cy + 4 * hat_scale),
            (cx - 74 * sx * hat_scale, cy - 34 * hat_scale),
            (cx + 18 * sx * hat_scale, cy - 46 * hat_scale),
            (cx + 98 * sx * hat_scale, cy - 26 * hat_scale),
            (cx + 116 * sx * hat_scale, cy - 8 * hat_scale),
            (cx + 66 * sx * hat_scale, cy - 14 * hat_scale),
            (cx - 16 * sx * hat_scale, cy - 22 * hat_scale),
            (cx - 88 * sx * hat_scale, cy + 16 * hat_scale),
        ]

    # Dome crown
    dome_pts = [
        (cx - 84 * hat_scale, cy - 22 * hat_scale),
        (cx - 74 * hat_scale, cy - 68 * hat_scale),
        (cx - 28 * hat_scale, cy - 92 * hat_scale),
        (cx + 28 * hat_scale, cy - 92 * hat_scale),
        (cx + 74 * hat_scale, cy - 68 * hat_scale),
        (cx + 84 * hat_scale, cy - 22 * hat_scale),
        (cx, cy - 34 * hat_scale),
    ]
    dome_sh = f'<path d="M {fmt(cx + 18 * sx)},{fmt(cy - 95)} L {fmt(cx + 95 * sx)},{fmt(cy - 95)} L {fmt(cx + 95 * sx)},{fmt(cy - 15)} L {fmt(cx + 28 * sx)},{fmt(cy - 15)} Z" fill="{PALETTE["straw_shadow"]}" opacity="0.65"/>'
    # Straw weave ticks inside dome
    weave = [
        f'<path d="M {fmt(cx - 48)},{fmt(cy - 68)} Q {fmt(cx)},{fmt(cy - 76)} {fmt(cx + 48)},{fmt(cy - 66)}" fill="none" stroke="{PALETTE["straw_shadow"]}" stroke-width="1.3" stroke-linecap="round" opacity="0.7"/>',
        f'<path d="M {fmt(cx - 60)},{fmt(cy - 52)} Q {fmt(cx)},{fmt(cy - 62)} {fmt(cx + 60)},{fmt(cy - 50)}" fill="none" stroke="{PALETTE["straw_shadow"]}" stroke-width="1.3" stroke-linecap="round" opacity="0.7"/>',
        f'<path d="M {fmt(cx - 22)},{fmt(cy - 82)} L {fmt(cx - 12)},{fmt(cy - 76)}" stroke="{PALETTE["ink_soft"]}" stroke-width="1.1" opacity="0.5"/>',
        f'<path d="M {fmt(cx + 24)},{fmt(cy - 78)} L {fmt(cx + 34)},{fmt(cy - 72)}" stroke="{PALETTE["ink_soft"]}" stroke-width="1.1" opacity="0.5"/>',
    ]
    d_dome, b_dome = cel_shape(
        f"{uid}_dome",
        dome_pts,
        PALETTE["straw"],
        shadow_svg=dome_sh,
        extra_inside_svg="\n".join(weave),
        base_w=2.3,
        shadow_boost=1.2,
    )
    defs.append(d_dome)
    parts.append(b_dome)

    # Coral-pink ribbon band snugly above brim (visibly wrapping crown base)
    rib_pts = [
        (cx - 81 * hat_scale, cy - 38 * hat_scale),
        (cx, cy - 52 * hat_scale),
        (cx + 81 * hat_scale, cy - 38 * hat_scale),
        (cx + 83 * hat_scale, cy - 26 * hat_scale),
        (cx, cy - 41 * hat_scale),
        (cx - 83 * hat_scale, cy - 26 * hat_scale),
    ]
    d_rib, b_rib = cel_shape(f"{uid}_rib", rib_pts, PALETTE["hat_ribbon"], base_w=1.7, shadow_boost=0.7)
    defs.append(d_rib)
    parts.append(b_rib)

    # Brim rendered over ribbon base
    d_brim, b_brim = cel_shape(
        f"{uid}_brim",
        brim_pts,
        PALETTE["straw_highlight"],
        shadow_svg=f'<path d="{catmull_rom_path(brim_pts)}" fill="{PALETTE["straw_shadow"]}" opacity="0.28"/>',
        base_w=2.3,
        shadow_boost=1.1,
    )
    defs.append(d_brim)
    parts.append(b_brim)

    # Pink 5-petal flower strictly on Lili's RIGHT side of hat (consistent 3D!)
    if facing == "front":
        parts.append(_draw_flower_5petal(cx - 64 * hat_scale, cy - 34 * hat_scale, scale=0.88 * hat_scale, rot_deg=-12, squash_x=0.92))
    elif facing == "three_quarter_r":
        parts.append(_draw_flower_5petal(cx - 56 * hat_scale, cy - 36 * hat_scale, scale=0.96 * hat_scale, rot_deg=-14))
    elif facing == "profile_r":
        parts.append(_draw_flower_5petal(cx - 8 * hat_scale, cy - 40 * hat_scale, scale=0.98 * hat_scale, rot_deg=-4))
    elif facing == "three_quarter_l":
        # Lili's right side is on far/viewer-left crown edge, foreshortened
        parts.append(_draw_flower_5petal(cx - 68 * hat_scale, cy - 44 * hat_scale, scale=0.74 * hat_scale, rot_deg=-24, squash_x=0.58))
    elif facing == "profile_l":
        # Lili's right side is on far side of hat; just subtle edge peek on back crown
        parts.append(_draw_flower_5petal(cx + 68 * hat_scale, cy - 42 * hat_scale, scale=0.56 * hat_scale, rot_deg=20, squash_x=0.45))
    elif facing == "back":
        # Viewed from behind: Lili's right side is on viewer's RIGHT
        parts.append(_draw_flower_5petal(cx + 64 * hat_scale, cy - 34 * hat_scale, scale=0.90 * hat_scale, rot_deg=14, squash_x=0.92))

    # Antennae on top
    parts.extend(ant_svg_parts)

    hat_group = f'<g transform="rotate({fmt(tilt_deg + brim_tilt * 0.2)} {fmt(cx)} {fmt(cy)})">\n' + "\n".join(parts) + "\n</g>"
    return "\n".join(defs), hat_group


def _draw_collar(cx: float, cy: float, width_scale: float = 1.0, uid: str = "col") -> Tuple[str, str]:
    """Draw canonical fluffy cream neck collar with soft downy tufts."""
    pts: List[Point] = []
    n_tufts = 9
    for i in range(n_tufts * 2):
        t = i / (n_tufts * 2 - 1)
        ang = math.pi * (0.08 + 0.84 * t)  # lower arc left-to-right
        x = cx - math.cos(ang) * 76 * width_scale
        is_tip = (i % 2 == 1)
        r_y = 29 if is_tip else 20
        y = cy + math.sin(ang) * r_y
        pts.append((x, y))
    # Close along top collar under chin
    pts.append((cx + 58 * width_scale, cy - 12))
    pts.append((cx, cy - 4))
    pts.append((cx - 58 * width_scale, cy - 12))

    sh = f'<path d="M {fmt(cx - 90)},{fmt(cy + 10)} L {fmt(cx + 90)},{fmt(cy + 10)} L {fmt(cx + 90)},{fmt(cy + 40)} L {fmt(cx - 90)},{fmt(cy + 40)} Z" fill="{PALETTE["cream_shadow"]}" opacity="0.68"/>'
    ticks = "".join(
        f'<line x1="{fmt(cx + k * 14 * width_scale)}" y1="{fmt(cy + 5)}" x2="{fmt(cx + k * 16 * width_scale)}" y2="{fmt(cy + 16)}" stroke="{PALETTE["ink_soft"]}" stroke-width="1.2" stroke-linecap="round" opacity="0.55"/>'
        for k in (-3, -1.5, 0, 1.5, 3)
    )
    return cel_shape(f"{uid}_collar", pts, PALETTE["cream_collar"], shadow_svg=sh, extra_inside_svg=ticks, base_w=2.0, shadow_boost=1.0, tension=0.62)


def _draw_arm(p_shoulder: Point, p_elbow: Point, p_hand: Point, w: float = 15.0) -> str:
    """Draw short velvet-brown bee arm with 3–4 cute rounded mitten fingers."""
    ink = PALETTE["ink"]
    ang = math.atan2(p_hand[1] - p_elbow[1], p_hand[0] - p_elbow[0])
    ca, sa = math.cos(ang), math.sin(ang)
    nx, ny = -sa, ca
    # Arm tube + rounded hand contour
    pts = [
        (p_shoulder[0] + nx * w * 0.55, p_shoulder[1] + ny * w * 0.55),
        (p_elbow[0] + nx * w * 0.48, p_elbow[1] + ny * w * 0.48),
        (p_hand[0] + nx * w * 0.55, p_hand[1] + ny * w * 0.55),
        (p_hand[0] + ca * 9 + nx * w * 0.3, p_hand[1] + sa * 9 + ny * w * 0.3),
        (p_hand[0] + ca * 12, p_hand[1] + sa * 12),
        (p_hand[0] + ca * 9 - nx * w * 0.3, p_hand[1] + sa * 9 - ny * w * 0.3),
        (p_hand[0] - nx * w * 0.55, p_hand[1] - ny * w * 0.55),
        (p_elbow[0] - nx * w * 0.48, p_elbow[1] - ny * w * 0.48),
        (p_shoulder[0] - nx * w * 0.55, p_shoulder[1] - ny * w * 0.55),
    ]
    d = catmull_rom_path(pts, closed=True, tension=0.45)
    # Finger tick lines
    t1 = (p_hand[0] + ca * 3 + nx * 3, p_hand[1] + sa * 3 + ny * 3)
    t2 = (p_hand[0] + ca * 10 + nx * 2.5, p_hand[1] + sa * 10 + ny * 2.5)
    return (
        f'<path d="{d}" fill="{PALETTE["velvet_brown"]}"/>'
        + var_ink_closed(pts, base_w=2.0, shadow_boost=0.8)
        + f'<line x1="{fmt(t1[0])}" y1="{fmt(t1[1])}" x2="{fmt(t2[0])}" y2="{fmt(t2[1])}" stroke="{ink}" stroke-width="1.2" stroke-linecap="round"/>'
    )


def _draw_leg(p_hip: Point, p_foot: Point, foot_dir: float = 1.0) -> str:
    """Draw short stubby dark brown bee leg/foot."""
    pts = [
        (p_hip[0] - 9, p_hip[1]),
        (p_hip[0] + 9, p_hip[1]),
        (p_foot[0] + 9 * foot_dir + 5, p_foot[1] - 4),
        (p_foot[0] + 12 * foot_dir, p_foot[1] + 5),
        (p_foot[0] - 7 * foot_dir, p_foot[1] + 7),
        (p_foot[0] - 9, p_foot[1] - 4),
    ]
    return f'<path d="{catmull_rom_path(pts)}" fill="{PALETTE["velvet_brown"]}"/>' + var_ink_closed(pts, base_w=2.0, shadow_boost=0.8)


def _draw_basket(cx: float, cy: float, tilt_deg: float = 0.0, full: bool = True, pouring: bool = False, uid: str = "bsk") -> Tuple[str, str]:
    """Draw canonical woven pollen basket."""
    defs: List[str] = []
    parts: List[str] = []
    # Handle arc
    parts.append(
        f'<path d="M {fmt(cx - 28)},{fmt(cy - 10)} C {fmt(cx - 26)},{fmt(cy - 44)} {fmt(cx + 26)},{fmt(cy - 44)} {fmt(cx + 28)},{fmt(cy - 10)}" '
        f'fill="none" stroke="{PALETTE["ink"]}" stroke-width="7.0" stroke-linecap="round"/>'
        f'<path d="M {fmt(cx - 28)},{fmt(cy - 10)} C {fmt(cx - 26)},{fmt(cy - 44)} {fmt(cx + 26)},{fmt(cy - 44)} {fmt(cx + 28)},{fmt(cy - 10)}" '
        f'fill="none" stroke="{PALETTE["basket"]}" stroke-width="4.2" stroke-linecap="round"/>'
    )
    if full:
        # Golden pollen mound
        pol_pts = [(cx - 26, cy - 8), (cx - 16, cy - 22), (cx, cy - 24), (cx + 16, cy - 22), (cx + 26, cy - 8)]
        parts.append(f'<path d="{catmull_rom_path(pol_pts)}" fill="{PALETTE["pollen"]}" stroke="{PALETTE["ink"]}" stroke-width="1.6"/>')
        for px, py, pr in [(-12, -14, 3.2), (-2, -17, 3.8), (9, -15, 3.2), (16, -11, 2.6), (-18, -10, 2.5)]:
            parts.append(f'<circle cx="{fmt(cx + px)}" cy="{fmt(cy + py)}" r="{pr}" fill="{PALETTE["pollen_shadow"]}" opacity="0.75"/>')

    # Basket body
    b_pts = [(cx - 32, cy - 10), (cx + 32, cy - 10), (cx + 24, cy + 28), (cx, cy + 33), (cx - 24, cy + 28)]
    sh = f'<path d="M {fmt(cx - 32)},{fmt(cy + 10)} L {fmt(cx + 32)},{fmt(cy + 10)} L {fmt(cx + 32)},{fmt(cy + 36)} L {fmt(cx - 32)},{fmt(cy + 36)} Z" fill="{PALETTE["basket_shadow"]}" opacity="0.65"/>'
    weave = []
    for wy in (cy - 1, cy + 9, cy + 19):
        weave.append(f'<path d="M {fmt(cx - 30)},{fmt(wy)} Q {fmt(cx)},{fmt(wy + 5)} {fmt(cx + 30)},{fmt(wy)}" fill="none" stroke="{PALETTE["ink_soft"]}" stroke-width="1.2" opacity="0.65"/>')
    for wx in (-16, -5, 6, 17):
        weave.append(f'<line x1="{fmt(cx + wx)}" y1="{fmt(cy - 8)}" x2="{fmt(cx + wx * 0.78)}" y2="{fmt(cy + 28)}" stroke="{PALETTE["ink_soft"]}" stroke-width="1.2" opacity="0.55"/>')
    d1, b1 = cel_shape(f"{uid}_body", b_pts, PALETTE["basket"], shadow_svg=sh, extra_inside_svg="\n".join(weave), base_w=2.1, shadow_boost=1.0)
    defs.append(d1)
    parts.append(b1)
    # Rim lip
    parts.append(f'<rect x="{fmt(cx - 34)}" y="{fmt(cy - 14)}" width="68" height="8" rx="4" fill="{PALETTE["straw_highlight"]}" stroke="{PALETTE["ink"]}" stroke-width="1.8"/>')

    out_g = f'<g transform="rotate({fmt(tilt_deg)} {fmt(cx)} {fmt(cy)})">\n' + "\n".join(parts) + "\n</g>"
    if pouring:
        # Cascade of golden pollen grains falling out
        grains = [
            (cx + 28, cy + 20, 4.0), (cx + 36, cy + 32, 3.4), (cx + 24, cy + 40, 3.0),
            (cx + 42, cy + 48, 4.2), (cx + 31, cy + 56, 2.8), (cx + 48, cy + 64, 3.5),
            (cx + 36, cy + 72, 2.5), (cx + 52, cy + 80, 3.1),
        ]
        for gx, gy, gr in grains:
            out_g += f'\n<circle cx="{fmt(gx)}" cy="{fmt(gy)}" r="{gr}" fill="{PALETTE["pollen"]}" stroke="{PALETTE["ink_soft"]}" stroke-width="1.1"/>'
    return "\n".join(defs), out_g


def _draw_lantern(cx: float, cy: float) -> str:
    """Draw canonical brass lantern with warm cel flame."""
    ink = PALETTE["ink"]
    parts = [
        # Subtle warm radial ambient aura (soft cel watercolor ring, not digital neon)
        f'<circle cx="{fmt(cx)}" cy="{fmt(cy + 14)}" r="46" fill="{PALETTE["lantern_glow"]}" opacity="0.22"/>',
        # Wire handle
        f'<path d="M {fmt(cx - 14)},{fmt(cy - 24)} C {fmt(cx - 16)},{fmt(cy - 44)} {fmt(cx + 16)},{fmt(cy - 44)} {fmt(cx + 14)},{fmt(cy - 24)}" fill="none" stroke="{ink}" stroke-width="3.2"/>',
        # Glass chamber
        f'<path d="M {fmt(cx - 17)},{fmt(cy - 10)} L {fmt(cx + 17)},{fmt(cy - 10)} L {fmt(cx + 21)},{fmt(cy + 18)} L {fmt(cx + 14)},{fmt(cy + 34)} L {fmt(cx - 14)},{fmt(cy + 34)} L {fmt(cx - 21)},{fmt(cy + 18)} Z" fill="{PALETTE["lantern_glow"]}" fill-opacity="0.88" stroke="{ink}" stroke-width="1.9"/>',
        # Inner flame teardrop
        f'<path d="M {fmt(cx)},{fmt(cy - 2)} C {fmt(cx + 8)},{fmt(cy + 10)} {fmt(cx + 6)},{fmt(cy + 26)} {fmt(cx)},{fmt(cy + 26)} C {fmt(cx - 6)},{fmt(cy + 26)} {fmt(cx - 8)},{fmt(cy + 10)} {fmt(cx)},{fmt(cy - 2)} Z" fill="{PALETTE["lantern_core"]}"/>',
        # Brass ribs & cap & base
        f'<path d="M {fmt(cx - 22)},{fmt(cy - 10)} C {fmt(cx - 28)},{fmt(cy + 8)} {fmt(cx - 24)},{fmt(cy + 28)} {fmt(cx - 18)},{fmt(cy + 36)}" fill="none" stroke="{ink}" stroke-width="2.4"/>',
        f'<path d="M {fmt(cx + 22)},{fmt(cy - 10)} C {fmt(cx + 28)},{fmt(cy + 8)} {fmt(cx + 24)},{fmt(cy + 28)} {fmt(cx + 18)},{fmt(cy + 36)}" fill="none" stroke="{ink}" stroke-width="2.4"/>',
        f'<path d="M {fmt(cx - 22)},{fmt(cy - 10)} L {fmt(cx - 11)},{fmt(cy - 24)} L {fmt(cx + 11)},{fmt(cy - 24)} L {fmt(cx + 22)},{fmt(cy - 10)} Z" fill="{PALETTE["brass"]}" stroke="{ink}" stroke-width="2.0" stroke-linejoin="round"/>',
        f'<path d="M {fmt(cx - 20)},{fmt(cy + 35)} L {fmt(cx + 20)},{fmt(cy + 35)} L {fmt(cx + 24)},{fmt(cy + 44)} L {fmt(cx - 24)},{fmt(cy + 44)} Z" fill="{PALETTE["brass_shadow"]}" stroke="{ink}" stroke-width="2.0" stroke-linejoin="round"/>',
    ]
    return "\n".join(parts)


def render_lili_svg(
    uid: str = "lili",
    facing: str = "three_quarter_r",
    pose: str = "default",
    expression: str = "joie",
    viseme: str = "EXPR",
    width: int = 520,
    height: int = 560,
    show_construction: bool = False,
) -> str:
    """
    Render a complete, crisp, hand-drawn 2D cel Lili SVG for any view, pose, expression, or viseme.
    Coordinate anchor: head center near (260, 220) in a 520x560 canvas.
    """
    defs: List[str] = []
    body_layers: List[str] = []

    # Pose kinematics
    tilt_body = 0.0
    tilt_head = 0.0
    wing_mode = "mid"
    squash_x, squash_y = 1.0, 1.0
    antenna_droop = 0.0
    winter_mode = (pose == "winter_bonnet")
    show_eyes = (facing != "back")
    sx = -1.0 if facing in ("three_quarter_l", "profile_l") else 1.0

    if pose in ("fly_up", "fly_mid", "fly_down"):
        tilt_body = 18.0 * sx
        tilt_head = 4.0 * sx
        wing_mode = pose.replace("fly_", "")
    elif pose == "landing_brake":
        tilt_body = -14.0 * sx
        tilt_head = -4.0 * sx
        wing_mode = "brake"
    elif pose == "landing_contact":
        tilt_body = 6.0 * sx
        squash_x, squash_y = 1.06, 0.94
        wing_mode = "up"
    elif pose in ("rest_sit", "honey_pot", "read_map"):
        tilt_body = 2.0 * sx
        wing_mode = "folded"
    elif pose == "sleep":
        tilt_body = 24.0 * sx
        tilt_head = 14.0 * sx
        wing_mode = "sleep"
        expression = "serenite"
        antenna_droop = 0.7
    elif pose in ("basket_hold", "basket_forage", "basket_pour"):
        tilt_body = 14.0 * sx if pose != "basket_forage" else 24.0 * sx
        tilt_head = 8.0 * sx if pose == "basket_forage" else 2.0 * sx
        wing_mode = "mid"
    elif pose == "hold_lantern":
        tilt_body = 10.0 * sx
        wing_mode = "mid"
    elif pose == "winter_bonnet":
        tilt_body = 4.0 * sx
        wing_mode = "folded"

    hx, hy = 264.0, 214.0
    # Center-align front/back slightly
    if facing in ("front", "back"):
        hx = 260.0
    elif facing in ("three_quarter_l", "profile_l"):
        hx = 256.0

    bx = hx - 22.0 * sx if facing not in ("front", "back") else hx
    by = hy + 118.0

    # 1. Wings (behind backpack & body)
    wing_flip = (facing in ("three_quarter_l", "profile_l"))
    wing_anchor_x = bx - 8 * sx if facing not in ("front", "back") else bx
    body_layers.append(_draw_wings(wing_anchor_x, by - 28, wing_mode=wing_mode, facing=facing, flip_x=wing_flip))

    # 2. Far arm (behind body when in 3/4 or profile)
    if facing not in ("front", "back"):
        if pose in ("fly_up", "fly_mid", "fly_down"):
            far_hand = (bx + 74 * sx, by - 36)
        elif pose == "read_map":
            far_hand = (bx + 78 * sx, by - 8)
        elif pose == "honey_pot":
            far_hand = (bx + 68 * sx, by - 2)
        elif pose == "basket_forage":
            far_hand = (bx + 86 * sx, by - 4)
        elif pose == "hold_lantern":
            far_hand = (bx + 86 * sx, by + 10)
        else:
            far_hand = (bx + 62 * sx, by - 12)
        if pose != "sleep":
            body_layers.append(_draw_arm((bx + 36 * sx, by - 26), (bx + 56 * sx, by - 18), far_hand, w=13.5))

    # 3. Backpack (behind body in 3/4 or profile; drawn AFTER body in back view)
    if facing != "back":
        bp_defs, bp_svg = _draw_backpack(bx, by - 8, facing=facing, flip_x=wing_flip)
        defs.append(bp_defs)
        body_layers.append(bp_svg)

    # 4. Legs
    if pose in ("rest_sit", "sleep"):
        body_layers.append(_draw_leg((bx - 22, by + 56), (bx - 24, by + 76), -1.0))
        body_layers.append(_draw_leg((bx + 18, by + 56), (bx + 26, by + 76), 1.0))
    elif pose == "landing_brake":
        body_layers.append(_draw_leg((bx - 16, by + 58), (bx - 12, by + 94), sx))
        body_layers.append(_draw_leg((bx + 14, by + 58), (bx + 26, by + 92), sx))
    else:
        body_layers.append(_draw_leg((bx - 18, by + 54), (bx - 26, by + 84), sx))
        body_layers.append(_draw_leg((bx + 12, by + 56), (bx + 6, by + 88), sx))

    # 5. Striped Bee Abdomen
    ab_rx = (72.0 if facing not in ("front", "back") else 68.0) * squash_x
    ab_ry = 76.0 * squash_y
    ab_pts = ellipse_points(bx, by + 4, ab_rx, ab_ry, n=18, rot_deg=-8 * sx if facing not in ("front", "back") else 0.0)
    # Stripes clipped inside abdomen
    stripe_svg = [
        # Dark velvet top/collar zone
        f'<path d="M {fmt(bx - 100)},{fmt(by - 88)} L {fmt(bx + 100)},{fmt(by - 88)} L {fmt(bx + 100)},{fmt(by - 20)} Q {fmt(bx)},{fmt(by - 6)} {fmt(bx - 100)},{fmt(by - 20)} Z" fill="{PALETTE["velvet_brown"]}"/>',
        # Middle broad velvet stripe
        f'<path d="M {fmt(bx - 100)},{fmt(by + 12)} Q {fmt(bx)},{fmt(by + 28)} {fmt(bx + 100)},{fmt(by + 12)} L {fmt(bx + 100)},{fmt(by + 44)} Q {fmt(bx)},{fmt(by + 60)} {fmt(bx - 100)},{fmt(by + 44)} Z" fill="{PALETTE["velvet_brown"]}"/>',
        # Tail dark tip
        f'<path d="M {fmt(bx - 100)},{fmt(by + 64)} Q {fmt(bx)},{fmt(by + 74)} {fmt(bx + 100)},{fmt(by + 64)} L {fmt(bx + 100)},{fmt(by + 100)} L {fmt(bx - 100)},{fmt(by + 100)} Z" fill="{PALETTE["velvet_brown"]}"/>',
        # Crisp cel shadow on bottom/back of abdomen
        f'<path d="M {fmt(bx - 100)},{fmt(by - 80)} C {fmt(bx - 25)},{fmt(by - 20)} {fmt(bx - 20)},{fmt(by + 60)} {fmt(bx + 90)},{fmt(by + 68)} L {fmt(bx + 90)},{fmt(by + 105)} L {fmt(bx - 100)},{fmt(by + 105)} Z" fill="{PALETTE["velvet_shadow"]}" opacity="0.28"/>',
    ]
    # Leather diagonal backpack strap over torso
    if facing in ("front", "three_quarter_r", "three_quarter_l"):
        stripe_svg.append(
            f'<path d="M {fmt(bx - 42 * sx)},{fmt(by - 58)} Q {fmt(bx - 6 * sx)},{fmt(by - 8)} {fmt(bx - 48 * sx)},{fmt(by + 40)}" '
            f'fill="none" stroke="{PALETTE["ink"]}" stroke-width="9.5" stroke-linecap="round"/>'
            f'<path d="M {fmt(bx - 42 * sx)},{fmt(by - 58)} Q {fmt(bx - 6 * sx)},{fmt(by - 8)} {fmt(bx - 48 * sx)},{fmt(by + 40)}" '
            f'fill="none" stroke="{PALETTE["leather"]}" stroke-width="6.0" stroke-linecap="round"/>'
        )

    ab_defs, ab_svg = cel_shape(
        f"{uid}_abdomen",
        ab_pts,
        PALETTE["honey"],
        extra_inside_svg="\n".join(stripe_svg),
        base_w=2.4,
        shadow_boost=1.3,
    )
    defs.append(ab_defs)
    body_layers.append(ab_svg)

    # Backpack on top of abdomen if back view
    if facing == "back":
        bp_defs, bp_svg = _draw_backpack(bx, by - 4, facing="back")
        defs.append(bp_defs)
        body_layers.append(bp_svg)

    # 6. Fluffy Cream Collar (or Winter Scarf if winter_bonnet)
    if winter_mode:
        scarf_pts = [
            (hx - 64, hy + 56), (hx + 64, hy + 56),
            (hx + 70, hy + 78), (hx, hy + 88), (hx - 70, hy + 78),
        ]
        sc_d, sc_b = cel_shape(f"{uid}_scarf", scarf_pts, PALETTE["winter_blue"], base_w=2.1, shadow_boost=1.0)
        defs.append(sc_d)
        body_layers.append(sc_b)
        # Scarf hanging tail
        tail_pts = [(hx - 36, hy + 74), (hx - 14, hy + 74), (hx - 18, hy + 114), (hx - 40, hy + 110)]
        t_d, t_b = cel_shape(f"{uid}_sc_tail", tail_pts, PALETTE["winter_blue_light"], base_w=2.0, shadow_boost=0.8)
        defs.append(t_d)
        body_layers.append(t_b)
    else:
        col_defs, col_svg = _draw_collar(hx - 4 * sx if facing not in ("front", "back") else hx, hy + 68, width_scale=0.98, uid=uid)
        defs.append(col_defs)
        body_layers.append(col_svg)

    # 7. Head (with ZERO human hair or ears!)
    head_rx = 88.0 if facing in ("front", "back") else (84.0 if facing in ("three_quarter_r", "three_quarter_l") else 78.0)
    head_ry = 77.0
    # Slight cheek fullness in lower curve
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
    if facing == "back":
        # Back of head: dark velvet brown top/back, subtle yellow cheek edges peeking
        head_base_fill = PALETTE["velvet_brown"]
        head_inside.append(
            f'<path d="M {fmt(hx - 95)},{fmt(hy + 15)} Q {fmt(hx)},{fmt(hy + 40)} {fmt(hx + 95)},{fmt(hy + 15)} L {fmt(hx + 95)},{fmt(hy + 90)} L {fmt(hx - 95)},{fmt(hy + 90)} Z" fill="{PALETTE["velvet_shadow"]}" opacity="0.45"/>'
        )
    else:
        head_base_fill = PALETTE["honey"]
        # Dark velvet brown back-of-head pattern (canonical bee coloring, curving smoothly around temple/cheek)
        if facing in ("three_quarter_r", "profile_r"):
            shift_back = -head_rx * (0.34 if facing == "three_quarter_r" else 0.08)
            head_inside.append(
                f'<path d="M {fmt(hx - 110)},{fmt(hy - 95)} L {fmt(hx + shift_back + 12)},{fmt(hy - 95)} '
                f'C {fmt(hx + shift_back - 36)},{fmt(hy - 32)} {fmt(hx + shift_back - 34)},{fmt(hy + 28)} {fmt(hx + shift_back + 14)},{fmt(hy + 95)} '
                f'L {fmt(hx - 110)},{fmt(hy + 95)} Z" fill="{PALETTE["velvet_brown"]}"/>'
            )
        elif facing in ("three_quarter_l", "profile_l"):
            shift_back = head_rx * (0.34 if facing == "three_quarter_l" else 0.08)
            head_inside.append(
                f'<path d="M {fmt(hx + 110)},{fmt(hy - 95)} L {fmt(hx + shift_back - 12)},{fmt(hy - 95)} '
                f'C {fmt(hx + shift_back + 36)},{fmt(hy - 32)} {fmt(hx + shift_back + 34)},{fmt(hy + 28)} {fmt(hx + shift_back - 14)},{fmt(hy + 95)} '
                f'L {fmt(hx + 110)},{fmt(hy + 95)} Z" fill="{PALETTE["velvet_brown"]}"/>'
            )
        # Hat-brim cast cel shadow on upper forehead
        head_inside.append(
            f'<path d="M {fmt(hx - 100)},{fmt(hy - 90)} L {fmt(hx + 100)},{fmt(hy - 90)} L {fmt(hx + 100)},{fmt(hy - 26)} '
            f'Q {fmt(hx)},{fmt(hy - 42)} {fmt(hx - 100)},{fmt(hy - 26)} Z" fill="{PALETTE["honey_shadow"]}" opacity="0.82"/>'
        )
        # Lower-right cel shadow crescent on face
        head_inside.append(
            f'<path d="M {fmt(hx - 75)},{fmt(hy + 55)} Q {fmt(hx + 10)},{fmt(hy + 74)} {fmt(hx + 85)},{fmt(hy + 15)} '
            f'L {fmt(hx + 95)},{fmt(hy + 95)} L {fmt(hx - 95)},{fmt(hy + 95)} Z" fill="{PALETTE["honey_shadow"]}" opacity="0.52"/>'
        )

    h_defs, h_svg = cel_shape(
        f"{uid}_head",
        head_pts,
        head_base_fill,
        extra_inside_svg="\n".join(head_inside),
        base_w=2.4,
        shadow_boost=1.3,
    )
    defs.append(h_defs)

    # 8. Face Features (ONLY when not facing back!)
    face_parts: List[str] = [h_svg]
    if show_eyes:
        look_dx = 3.0 * sx if facing not in ("front",) else 0.0
        if facing == "front":
            e1x, e2x = hx - 34, hx + 34
            e1r, e2r = (14.5, 18.0), (14.5, 18.0)
            mx, my = hx, hy + 38
            ch_l, ch_r = (hx - 50, hy + 30), (hx + 50, hy + 30)
            b1, b2 = (e1x - 2, hy - 32), (e2x + 2, hy - 32)
        elif facing in ("three_quarter_r", "three_quarter_l"):
            e_near_x = hx + 38 * sx
            e_far_x = hx - 12 * sx
            e1x, e2x = (e_far_x, e_near_x) if sx > 0 else (e_near_x, e_far_x)
            e1r = (11.5, 17.5) if sx > 0 else (15.0, 18.5)
            e2r = (15.0, 18.5) if sx > 0 else (11.5, 17.5)
            mx, my = hx + 18 * sx, hy + 36
            ch_l = (hx - 24 * sx, hy + 30)
            ch_r = (hx + 56 * sx, hy + 28)
            b1 = (e1x, hy - 32)
            b2 = (e2x, hy - 32)
        else:  # profile_r or profile_l
            ex = hx + 46 * sx
            e1x, e2x = ex, None
            e1r = (10.5, 17.5)
            mx, my = hx + 62 * sx, hy + 36
            ch_l = (hx + 28 * sx, hy + 28)
            ch_r = None
            b1 = (ex - 2 * sx, hy - 32)
            b2 = None

        # Rosy cheeks + 3 tiny fine ink blush ticks
        for ch_pt in (ch_l, ch_r):
            if ch_pt is None:
                continue
            cx_c, cy_c = ch_pt
            face_parts.append(
                f'<ellipse cx="{fmt(cx_c)}" cy="{fmt(cy_c)}" rx="15" ry="9.5" fill="{PALETTE["blush"]}" opacity="0.65"/>'
            )
            for tk in (-5, 0, 5):
                face_parts.append(
                    f'<line x1="{fmt(cx_c + tk - 2)}" y1="{fmt(cy_c + 2)}" x2="{fmt(cx_c + tk + 1)}" y2="{fmt(cy_c - 3)}" '
                    f'stroke="{PALETTE["pink_flower_shadow"]}" stroke-width="1.2" stroke-linecap="round" opacity="0.8"/>'
                )

        # Eyes & brows
        face_parts.append(_draw_eye(e1x, hy + 6, e1r[0], e1r[1], expression=expression, is_left_eye=True, look_dx=look_dx))
        face_parts.append(_draw_brow(b1[0], b1[1], 10.5, expression=expression, is_left=True))
        if e2x is not None:
            face_parts.append(_draw_eye(e2x, hy + 6, e2r[0], e2r[1], expression=expression, is_left_eye=False, look_dx=look_dx))
        if b2 is not None:
            face_parts.append(_draw_brow(b2[0], b2[1], 10.5, expression=expression, is_left=False))

        # Mouth / Viseme
        face_parts.append(_draw_mouth(mx, my, viseme=viseme, expression=expression, sx=sx))

    # 9. Straw Hat (or S20 winter bonnet) on top of head
    hat_defs, hat_svg = _draw_straw_hat(
        hx,
        hy - 14,
        facing=facing,
        tilt_deg=tilt_head,
        hat_scale=1.0,
        uid=uid,
        show_antennae=True,
        antenna_droop=antenna_droop,
        winter_mode=winter_mode,
    )
    defs.append(hat_defs)
    face_parts.append(hat_svg)

    head_group = f'<g transform="rotate({fmt(tilt_head)} {fmt(hx)} {fmt(hy + 40)})">\n' + "\n".join(face_parts) + "\n</g>"
    body_layers.append(head_group)

    # 10. Near Arm & Contextual Props (in front of torso)
    if facing == "back":
        # Arms slightly visible at sides in back view
        body_layers.append(_draw_arm((bx - 52, by - 22), (bx - 68, by - 6), (bx - 62, by + 16), w=14))
        body_layers.append(_draw_arm((bx + 52, by - 22), (bx + 68, by - 6), (bx + 62, by + 16), w=14))
    elif facing == "front":
        if pose == "read_map":
            body_layers.append(_draw_arm((bx - 52, by - 24), (bx - 64, by - 6), (bx - 38, by + 10), w=13.5))
            body_layers.append(_draw_arm((bx + 52, by - 24), (bx + 64, by - 6), (bx + 38, by + 10), w=13.5))
        else:
            body_layers.append(_draw_arm((bx - 54, by - 22), (bx - 76, by - 2), (bx - 82, by + 18), w=14))
            body_layers.append(_draw_arm((bx + 54, by - 22), (bx + 76, by - 2), (bx + 82, by + 18), w=14))
    else:
        # Near arm in 3/4 or profile
        if pose in ("fly_up", "fly_mid", "fly_down"):
            body_layers.append(_draw_arm((bx - 16 * sx, by - 20), (bx - 42 * sx, by - 8), (bx - 64 * sx, by - 14), w=14))
        elif pose == "landing_brake":
            body_layers.append(_draw_arm((bx - 14 * sx, by - 20), (bx - 48 * sx, by - 26), (bx - 70 * sx, by - 42), w=14))
        elif pose == "basket_hold":
            b_d, b_s = _draw_basket(bx + 26 * sx, by + 56, tilt_deg=0, full=True, uid=f"{uid}_bh")
            defs.append(b_d)
            body_layers.append(b_s)
            body_layers.append(_draw_arm((bx - 12 * sx, by - 18), (bx + 6 * sx, by + 2), (bx + 24 * sx, by + 18), w=14))
        elif pose == "basket_forage":
            b_d, b_s = _draw_basket(bx + 12 * sx, by + 58, tilt_deg=-8 * sx, full=True, uid=f"{uid}_bf")
            defs.append(b_d)
            body_layers.append(b_s)
            body_layers.append(_draw_arm((bx - 12 * sx, by - 18), (bx - 2 * sx, by + 4), (bx + 12 * sx, by + 20), w=14))
            # Golden pinch of pollen near far hand
            body_layers.append(f'<circle cx="{fmt(bx + 90 * sx)}" cy="{fmt(by - 2)}" r="6" fill="{PALETTE["pollen"]}" stroke="{PALETTE["ink_soft"]}" stroke-width="1.2"/>')
        elif pose == "basket_pour":
            b_d, b_s = _draw_basket(bx + 56 * sx, by + 26, tilt_deg=42 * sx, full=True, pouring=True, uid=f"{uid}_bp")
            defs.append(b_d)
            body_layers.append(b_s)
            body_layers.append(_draw_arm((bx - 12 * sx, by - 18), (bx + 12 * sx, by - 10), (bx + 36 * sx, by - 8), w=14))
        elif pose == "read_map":
            # Open crumpled parchment map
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
            body_layers.append(m_s)
            body_layers.append(_draw_arm((bx - 12 * sx, by - 16), (bx + 4 * sx, by + 4), (mx_c - 34 * sx, my_c + 4), w=13.5))
        elif pose == "honey_pot":
            px_c, py_c = bx + 48 * sx, by + 18
            pot_pts = [(px_c - 20, py_c - 14), (px_c + 20, py_c - 14), (px_c + 28, py_c + 10), (px_c + 20, py_c + 30), (px_c - 20, py_c + 30), (px_c - 28, py_c + 10)]
            p_d, p_s = cel_shape(
                f"{uid}_pot",
                pot_pts,
                PALETTE["honey_liquid"],
                shadow_svg=f'<path d="M {fmt(px_c)},{fmt(py_c - 16)} L {fmt(px_c + 30)},{fmt(py_c - 16)} L {fmt(px_c + 30)},{fmt(py_c + 32)} L {fmt(px_c)},{fmt(py_c + 32)} Z" fill="{PALETTE["honey_shadow"]}" opacity="0.6"/>',
                base_w=2.0,
                shadow_boost=0.9,
            )
            defs.append(p_d)
            body_layers.append(p_s)
            # Rim & honey drip
            body_layers.append(f'<ellipse cx="{fmt(px_c)}" cy="{fmt(py_c - 14)}" rx="21" ry="6" fill="{PALETTE["straw_highlight"]}" stroke="{PALETTE["ink"]}" stroke-width="1.8"/>')
            body_layers.append(f'<path d="M {fmt(px_c - 12)},{fmt(py_c - 10)} Q {fmt(px_c - 6)},{fmt(py_c + 4)} {fmt(px_c - 2)},{fmt(py_c - 10)}" fill="{PALETTE["pollen"]}" stroke="{PALETTE["ink"]}" stroke-width="1.2"/>')
            body_layers.append(_draw_arm((bx - 12 * sx, by - 16), (bx + 8 * sx, by + 6), (px_c - 18 * sx, py_c + 6), w=13.5))
        elif pose == "hold_lantern":
            body_layers.append(_draw_lantern(bx + 88 * sx, by + 48))
            body_layers.append(_draw_arm((bx - 12 * sx, by - 18), (bx + 12 * sx, by - 4), (bx + 26 * sx, by + 4), w=13.5))
        elif pose == "sleep":
            body_layers.append(_draw_arm((bx - 12 * sx, by - 16), (bx + 12 * sx, by + 4), (bx + 28 * sx, by + 10), w=13.5))
        else:
            body_layers.append(_draw_arm((bx - 14 * sx, by - 18), (bx + 8 * sx, by), (bx + 22 * sx, by + 8), w=14))

    char_group = f'<g transform="rotate({fmt(tilt_body)} {fmt(bx)} {fmt(by)})">\n' + "\n".join(body_layers) + "\n</g>"

    # Optional construction guide overlay (cyan Settei axis lines & 2-head spheres)
    const_svg = ""
    if show_construction:
        c = PALETTE["construct"]
        const_svg = f"""
        <g opacity="0.72">
          <line x1="{fmt(hx)}" y1="44" x2="{fmt(hx)}" y2="480" stroke="{c}" stroke-width="1.4" stroke-dasharray="6 4"/>
          <ellipse cx="{fmt(hx)}" cy="{fmt(hy)}" rx="84" ry="77" fill="none" stroke="{c}" stroke-width="1.5" stroke-dasharray="5 4"/>
          <ellipse cx="{fmt(bx)}" cy="{fmt(by + 4)}" rx="70" ry="76" fill="none" stroke="{c}" stroke-width="1.5" stroke-dasharray="5 4"/>
          <line x1="80" y1="{fmt(hy - 77)}" x2="440" y2="{fmt(hy - 77)}" stroke="{c}" stroke-width="1.2" stroke-dasharray="4 4"/>
          <line x1="80" y1="{fmt(hy + 6)}" x2="440" y2="{fmt(hy + 6)}" stroke="{c}" stroke-width="1.2" stroke-dasharray="4 4"/>
          <line x1="80" y1="{fmt(hy + 75)}" x2="440" y2="{fmt(hy + 75)}" stroke="{c}" stroke-width="1.2" stroke-dasharray="4 4"/>
          <line x1="80" y1="{fmt(by + 80)}" x2="440" y2="{fmt(by + 80)}" stroke="{c}" stroke-width="1.2" stroke-dasharray="4 4"/>
        </g>
        """

    return svg_wrap(defs, [char_group, const_svg], width=width, height=height, viewbox=(0, 0, 520, 560))


def render_lili_head_portrait_svg(
    uid: str = "expr",
    expression: str = "joie",
    viseme: str = "EXPR",
    width: int = 340,
    height: int = 340,
) -> str:
    """Render zoomed bust/head portrait for crisp Expression & French Viseme model sheet."""
    defs: List[str] = []
    hx, hy = 170.0, 198.0
    head_rx, head_ry = 84.0, 76.0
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
    inside = [
        f'<path d="M {fmt(hx - 110)},{fmt(hy - 95)} L {fmt(hx - 24)},{fmt(hy - 95)} C {fmt(hx - 58)},{fmt(hy - 20)} {fmt(hx - 32)},{fmt(hy + 45)} {fmt(hx - 14)},{fmt(hy + 95)} L {fmt(hx - 110)},{fmt(hy + 95)} Z" fill="{PALETTE["velvet_brown"]}"/>',
        f'<path d="M {fmt(hx - 100)},{fmt(hy - 90)} L {fmt(hx + 100)},{fmt(hy - 90)} L {fmt(hx + 100)},{fmt(hy - 26)} Q {fmt(hx)},{fmt(hy - 42)} {fmt(hx - 100)},{fmt(hy - 26)} Z" fill="{PALETTE["honey_shadow"]}" opacity="0.82"/>',
        f'<path d="M {fmt(hx - 75)},{fmt(hy + 55)} Q {fmt(hx + 10)},{fmt(hy + 74)} {fmt(hx + 85)},{fmt(hy + 15)} L {fmt(hx + 95)},{fmt(hy + 95)} L {fmt(hx - 95)},{fmt(hy + 95)} Z" fill="{PALETTE["honey_shadow"]}" opacity="0.52"/>',
    ]
    c_defs, c_svg = _draw_collar(hx - 4, hy + 68, width_scale=0.92, uid=uid)
    h_defs, h_svg = cel_shape(f"{uid}_h", head_pts, PALETTE["honey"], extra_inside_svg="\n".join(inside), base_w=2.4, shadow_boost=1.3)
    hat_defs, hat_svg = _draw_straw_hat(
        hx,
        hy - 14,
        facing="three_quarter_r",
        tilt_deg=0.0,
        hat_scale=0.98,
        uid=uid,
        show_antennae=True,
        antenna_droop=0.45 if expression in ("tristesse", "inquietude") else 0.0,
    )
    defs.extend([c_defs, h_defs, hat_defs])

    # Face elements
    e1x, e2x = hx - 12, hx + 38
    face = [
        f'<ellipse cx="{fmt(hx - 24)}" cy="{fmt(hy + 30)}" rx="15" ry="9.5" fill="{PALETTE["blush"]}" opacity="0.65"/>',
        f'<ellipse cx="{fmt(hx + 56)}" cy="{fmt(hy + 28)}" rx="15" ry="9.5" fill="{PALETTE["blush"]}" opacity="0.65"/>',
        _draw_eye(e1x, hy + 6, 11.5, 17.5, expression=expression, is_left_eye=True, look_dx=2.5),
        _draw_eye(e2x, hy + 6, 15.0, 18.5, expression=expression, is_left_eye=False, look_dx=2.5),
        _draw_brow(e1x, hy - 32, 10.5, expression=expression, is_left=True),
        _draw_brow(e2x, hy - 32, 10.5, expression=expression, is_left=False),
        _draw_mouth(hx + 18, hy + 36, viseme=viseme, expression=expression),
    ]
    return svg_wrap(defs, [c_svg, h_svg] + face + [hat_svg], width=width, height=height, viewbox=(0, 0, 340, 340))


def render_mouth_zoom_svg(viseme: str, width: int = 180, height: int = 120) -> str:
    """Render zoomed mouth shape callout for French phoneme lip-sync chart."""
    bg = f'<rect x="6" y="6" width="168" height="108" rx="14" fill="{PALETTE["honey"]}" stroke="{PALETTE["ink"]}" stroke-width="2.0"/>'
    mouth = f'<g transform="translate(90, 56) scale(2.6)">{_draw_mouth(0, -2, viseme=viseme)}</g>'
    return svg_wrap([], [bg, mouth], width=width, height=height, viewbox=(0, 0, 180, 120))
