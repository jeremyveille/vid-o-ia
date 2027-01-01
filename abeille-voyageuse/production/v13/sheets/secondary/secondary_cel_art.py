"""Hand-crafted traditional 2D cel animation SVG art for all Secondary Characters, Flowers & Props (V13)."""

from __future__ import annotations

import math
from typing import Dict, List, Tuple

from ..lili.cel_svg_core import (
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


def _stem_with_leaves(
    uid: str,
    pts: List[Point],
    stem_w: float = 9.0,
    leaves: List[Tuple[int, float, float]] | None = None,
    leaf_color: str | None = None,
    leaf_shadow: str | None = None,
) -> Tuple[str, str]:
    """Draw an organic tapered flower stem + veined cel leaves."""
    defs: List[str] = []
    out: List[str] = []
    lc = leaf_color or PALETTE["leaf"]
    ls = leaf_shadow or PALETTE["leaf_shadow"]
    ink = PALETTE["ink"]

    # Stem body (base thick tapered line + sepia outline)
    out.append(tapered_polyline(pts, w_start=stem_w * 1.15, w_mid=stem_w, w_end=stem_w * 0.72, color=ink))
    out.append(tapered_polyline(pts, w_start=stem_w * 0.80, w_mid=stem_w * 0.65, w_end=stem_w * 0.42, color=lc))

    for idx, (pt_idx, ang_deg, scale) in enumerate(leaves or []):
        base = pts[min(pt_idx, len(pts) - 1)]
        rad = math.radians(ang_deg)
        ca, sa = math.cos(rad), math.sin(rad)

        def lp(u: float, v: float) -> Point:
            return (base[0] + (u * ca - v * sa) * scale, base[1] + (u * sa + v * ca) * scale)

        l_pts = [lp(0, 0), lp(24, -18), lp(58, -12), lp(78, 0), lp(56, 16), lp(22, 16)]
        sh_pts = [lp(0, 0), lp(78, 0), lp(56, 16), lp(22, 16)]
        d_l, b_l = cel_shape(
            f"{uid}_lf_{idx}",
            l_pts,
            lc,
            shadow_svg=f'<path d="{catmull_rom_path(sh_pts)}" fill="{ls}" opacity="0.58"/>',
            extra_inside_svg=tapered_polyline([lp(2, 0), lp(66, 0)], 1.6, 1.1, 0.3, color=ink),
            base_w=1.8,
            shadow_boost=0.8,
        )
        defs.append(d_l)
        out.append(b_l)
    return "\n".join(defs), "\n".join(out)


def _simple_face(cx: float, cy: float, mood: str = "smile", scale: float = 1.0, blush: bool = False) -> str:
    """Cute expressive cel face for talking flowers/fauna."""
    ink = PALETTE["ink"]
    parts: List[str] = []
    ex = 16.0 * scale
    ey = cy - 4.0 * scale

    if blush:
        parts.append(f'<ellipse cx="{fmt(cx - ex - 6 * scale)}" cy="{fmt(ey + 11 * scale)}" rx="{fmt(9 * scale)}" ry="{fmt(5.5 * scale)}" fill="{PALETTE["blush"]}" opacity="0.65"/>')
        parts.append(f'<ellipse cx="{fmt(cx + ex + 6 * scale)}" cy="{fmt(ey + 11 * scale)}" rx="{fmt(9 * scale)}" ry="{fmt(5.5 * scale)}" fill="{PALETTE["blush"]}" opacity="0.65"/>')

    for side in (-1.0, 1.0):
        px = cx + side * ex
        if mood in ("tired", "wilted"):
            parts.append(tapered_bezier((px - 7 * scale, ey), (px - 2 * scale, ey + 5 * scale), (px + 2 * scale, ey + 5 * scale), (px + 7 * scale, ey), 0.7, 2.0, 0.7, color=ink))
        elif mood == "laugh":
            parts.append(tapered_bezier((px - 7 * scale, ey + 2 * scale), (px - 2 * scale, ey - 6 * scale), (px + 2 * scale, ey - 6 * scale), (px + 7 * scale, ey + 2 * scale), 0.7, 2.1, 0.7, color=ink))
        elif mood == "shy":
            parts.append(f'<ellipse cx="{fmt(px)}" cy="{fmt(ey)}" rx="{fmt(4.8 * scale)}" ry="{fmt(6.2 * scale)}" fill="{ink}"/>')
            parts.append(f'<circle cx="{fmt(px - 1.4 * scale)}" cy="{fmt(ey - 2.0 * scale)}" r="{fmt(1.6 * scale)}" fill="{PALETTE["eye_highlight"]}"/>')
            parts.append(tapered_bezier((px - 6 * scale, ey - 10 * scale), (px, ey - 12 * scale), (px + 4 * scale, ey - 9 * scale), (px + 7 * scale, ey - 7 * scale), 0.6, 1.4, 0.6, color=ink))
        elif mood == "crying":
            parts.append(f'<ellipse cx="{fmt(px)}" cy="{fmt(ey)}" rx="{fmt(5.5 * scale)}" ry="{fmt(6.5 * scale)}" fill="{ink}"/>')
            parts.append(f'<ellipse cx="{fmt(px + side * 2 * scale)}" cy="{fmt(ey + 7 * scale)}" rx="{fmt(3.2 * scale)}" ry="{fmt(4.8 * scale)}" fill="{PALETTE["wing"]}" stroke="{PALETTE["construct"]}" stroke-width="1"/>')
        else:
            parts.append(f'<ellipse cx="{fmt(px)}" cy="{fmt(ey)}" rx="{fmt(5.2 * scale)}" ry="{fmt(6.8 * scale)}" fill="{ink}"/>')
            parts.append(f'<circle cx="{fmt(px - 1.6 * scale)}" cy="{fmt(ey - 2.2 * scale)}" r="{fmt(1.8 * scale)}" fill="{PALETTE["eye_highlight"]}"/>')

    my = cy + 12.0 * scale
    if mood in ("tired", "wilted", "crying"):
        parts.append(tapered_bezier((cx - 8 * scale, my + 4 * scale), (cx - 2 * scale, my), (cx + 2 * scale, my), (cx + 8 * scale, my + 4 * scale), 0.7, 1.9, 0.7, color=ink))
    elif mood == "laugh":
        parts.append(f'<path d="M {fmt(cx - 10 * scale)},{fmt(my - 2 * scale)} Q {fmt(cx)},{fmt(my + 2 * scale)} {fmt(cx + 10 * scale)},{fmt(my - 2 * scale)} C {fmt(cx + 9 * scale)},{fmt(my + 12 * scale)} {fmt(cx - 9 * scale)},{fmt(my + 12 * scale)} {fmt(cx - 10 * scale)},{fmt(my - 2 * scale)} Z" fill="{PALETTE["mouth_inside"]}" stroke="{ink}" stroke-width="1.6"/>')
    else:
        parts.append(tapered_bezier((cx - 9 * scale, my - 1 * scale), (cx - 3 * scale, my + 5 * scale), (cx + 3 * scale, my + 5 * scale), (cx + 9 * scale, my - 1 * scale), 0.7, 2.0, 0.7, color=ink))
    return "\n".join(parts)


# ==============================================================================
# FLOWERS
# ==============================================================================

def render_coquelicot_svg(uid: str = "poppy", width: int = 440, height: int = 560, show_construction: bool = False) -> str:
    defs: List[str] = []
    parts: List[str] = []
    stem_pts = [(220, 520), (212, 430), (226, 330), (216, 235), (214, 175)]
    sd, sb = _stem_with_leaves(uid, stem_pts, stem_w=10.5, leaves=[(1, -35, 1.1), (2, 145, 1.0)], leaf_color=PALETTE["leaf"])
    defs.append(sd)
    parts.append(sb)

    # Secondary bud stem
    bud_stem = [(216, 385), (268, 340), (305, 285), (318, 240)]
    parts.append(tapered_polyline(bud_stem, 7.5, 6.2, 4.5, color=PALETTE["ink"]))
    parts.append(tapered_polyline(bud_stem, 5.0, 4.0, 2.8, color=PALETTE["leaf"]))
    bud_pts = [(306, 246), (312, 212), (326, 206), (334, 230), (322, 250)]
    bd, bb = cel_shape(f"{uid}_bud", bud_pts, PALETTE["poppy_red"], base_w=2.0, shadow_boost=0.9)
    defs.append(bd)
    parts.append(bb)

    # Monumental Poppy Corolla (4 broad crinkled gouache petals + dark center)
    cx, cy = 212.0, 152.0
    for idx, (ang, rx, ry) in enumerate([(-130, 62, 48), (-42, 66, 48), (150, 64, 52), (35, 68, 52)]):
        p_pts = ellipse_points(cx + math.cos(math.radians(ang)) * 48, cy + math.sin(math.radians(ang)) * 36, rx, ry, n=14, rot_deg=ang, wobble=0.06)
        sh = f'<ellipse cx="{fmt(cx + 14)}" cy="{fmt(cy + 14)}" rx="58" ry="44" fill="{PALETTE["poppy_shadow"]}" opacity="0.58"/>'
        d, b = cel_shape(f"{uid}_p{idx}", p_pts, PALETTE["poppy_red"], shadow_svg=sh, base_w=2.3, shadow_boost=1.1)
        defs.append(d)
        parts.append(b)
    # Dark velvet center + golden pollen ring
    c_pts = ellipse_points(cx, cy, 26, 21, n=14)
    parts.append(f'<path d="{catmull_rom_path(c_pts)}" fill="{PALETTE["poppy_center"]}" stroke="{PALETTE["ink"]}" stroke-width="2.0"/>')
    for k in range(10):
        a = 2 * math.pi * k / 10
        parts.append(f'<circle cx="{fmt(cx + math.cos(a) * 30)}" cy="{fmt(cy + math.sin(a) * 23)}" r="3.2" fill="{PALETTE["pollen"]}" stroke="{PALETTE["ink"]}" stroke-width="1.0"/>')
    parts.append(_simple_face(cx, cy - 2, mood="smile", scale=0.82))
    if show_construction:
        parts.append(f'<circle cx="{fmt(cx)}" cy="{fmt(cy)}" r="96" fill="none" stroke="{PALETTE["construct"]}" stroke-width="1.4" stroke-dasharray="5 4"/>')
    return svg_wrap(defs, parts, width=width, height=height, viewbox=(0, 0, 440, 560))


def render_tulipe_svg(variant: int = 1, uid: str = "tulip", width: int = 340, height: int = 520) -> str:
    """3 distinct tulip personalities: 1=rose élancée, 2=jaune d'or rieuse inclinée, 3=corail petite sautillante."""
    defs: List[str] = []
    parts: List[str] = []
    if variant == 1:
        fill, sh_col, mood = PALETTE["tulip_pink"], PALETTE["tulip_pink_shadow"], "smile"
        stem_pts = [(170, 490), (166, 380), (174, 265), (170, 175)]
        hx, hy, tilt, sc = 170.0, 138.0, -4.0, 1.0
    elif variant == 2:
        fill, sh_col, mood = PALETTE["tulip_gold"], PALETTE["tulip_gold_shadow"], "laugh"
        stem_pts = [(160, 490), (175, 395), (200, 300), (186, 200)]
        hx, hy, tilt, sc = 184.0, 160.0, 16.0, 0.96
    else:
        fill, sh_col, mood = PALETTE["tulip_coral"], PALETTE["tulip_coral_shadow"], "smile"
        stem_pts = [(170, 490), (162, 415), (176, 330), (170, 245)]
        hx, hy, tilt, sc = 170.0, 205.0, -6.0, 0.92

    sd, sb = _stem_with_leaves(uid, stem_pts, stem_w=11.0, leaves=[(1, -48, 1.15), (1, 215, 1.05)])
    defs.append(sd)
    parts.append(sb)

    # Tulip goblet petals
    cup_parts: List[str] = []
    # Back center petal
    p_mid = [(hx - 24 * sc, hy + 28 * sc), (hx - 22 * sc, hy - 34 * sc), (hx, hy - 58 * sc), (hx + 22 * sc, hy - 34 * sc), (hx + 24 * sc, hy + 28 * sc)]
    d0, b0 = cel_shape(f"{uid}_pm", p_mid, sh_col, base_w=2.0, shadow_boost=0.8)
    defs.append(d0)
    cup_parts.append(b0)
    # Left & right enveloping petals
    p_l = [(hx, hy + 46 * sc), (hx - 48 * sc, hy + 24 * sc), (hx - 54 * sc, hy - 32 * sc), (hx - 22 * sc, hy - 48 * sc), (hx + 4 * sc, hy - 8 * sc), (hx + 8 * sc, hy + 42 * sc)]
    p_r = [(hx - 4 * sc, hy + 42 * sc), (hx - 4 * sc, hy - 12 * sc), (hx + 24 * sc, hy - 48 * sc), (hx + 54 * sc, hy - 30 * sc), (hx + 48 * sc, hy + 26 * sc), (hx, hy + 46 * sc)]
    d1, b1 = cel_shape(f"{uid}_pl", p_l, fill, shadow_svg=f'<path d="M {fmt(hx - 60)},{fmt(hy + 12)} L {fmt(hx + 20)},{fmt(hy + 12)} L {fmt(hx + 20)},{fmt(hy + 55)} L {fmt(hx - 60)},{fmt(hy + 55)} Z" fill="{sh_col}" opacity="0.55"/>', base_w=2.2, shadow_boost=1.0)
    d2, b2 = cel_shape(f"{uid}_pr", p_r, fill, shadow_svg=f'<path d="M {fmt(hx + 16)},{fmt(hy - 55)} L {fmt(hx + 65)},{fmt(hy - 55)} L {fmt(hx + 65)},{fmt(hy + 55)} L {fmt(hx + 12)},{fmt(hy + 55)} Z" fill="{sh_col}" opacity="0.52"/>', base_w=2.2, shadow_boost=1.1)
    defs.extend([d1, d2])
    cup_parts.extend([b1, b2])
    cup_parts.append(_simple_face(hx, hy + 10 * sc, mood=mood, scale=0.82 * sc, blush=(variant == 1)))

    parts.append(f'<g transform="rotate({fmt(tilt)} {fmt(hx)} {fmt(hy + 45 * sc)})">' + "\n".join(cup_parts) + "</g>")
    return svg_wrap(defs, parts, width=width, height=height, viewbox=(0, 0, 340, 520))


def render_marguerite_svg(variant: int = 1, state: str = "normal", uid: str = "daisy", width: int = 340, height: int = 480) -> str:
    """Marguerite: variant 1/2 (timide/rougissante) OR state='wilted'/'recovered' for S14."""
    defs: List[str] = []
    parts: List[str] = []
    if state == "wilted":
        stem_pts = [(170, 450), (168, 340), (186, 240), (225, 225), (240, 275)]
        hx, hy, tilt, mood, blush, lc = 242.0, 286.0, 54.0, "tired", False, PALETTE["wilted_olive"]
    else:
        stem_pts = [(170, 450), (164, 355), (174, 260), (168, 175)]
        hx, hy = 168.0, 152.0
        tilt = -8.0 if variant == 1 else 6.0
        mood = "shy" if variant == 1 else "smile"
        blush = (variant == 2)
        lc = PALETTE["leaf"]

    sd, sb = _stem_with_leaves(uid, stem_pts, stem_w=9.0, leaves=[(1, -35, 0.95), (2, 150, 0.9)], leaf_color=lc)
    defs.append(sd)
    parts.append(sb)

    head_parts: List[str] = []
    n_petals = 12
    for i in range(n_petals):
        ang = i * (360.0 / n_petals)
        rad = math.radians(ang)
        droop = 16.0 if state == "wilted" else 0.0
        px = hx + math.cos(rad) * 52
        py = hy + math.sin(rad) * 52 + (droop if math.sin(rad) > 0 else 0)
        p_pts = ellipse_points(px, py, 30, 12.5, n=12, rot_deg=ang)
        head_parts.append(f'<path d="{catmull_rom_path(p_pts)}" fill="{PALETTE["daisy_white"]}" stroke="{PALETTE["ink"]}" stroke-width="1.9"/>')
        head_parts.append(f'<path d="{catmull_rom_path(ellipse_points(px, py + 2, 20, 6, n=10, rot_deg=ang))}" fill="{PALETTE["daisy_shadow"]}" opacity="0.45"/>')

    c_pts = ellipse_points(hx, hy, 35, 34, n=16)
    cd, cb = cel_shape(f"{uid}_c", c_pts, PALETTE["pollen"], shadow_svg=f'<ellipse cx="{fmt(hx + 10)}" cy="{fmt(hy + 12)}" rx="34" ry="26" fill="{PALETTE["pollen_shadow"]}" opacity="0.5"/>', base_w=2.2, shadow_boost=1.0)
    defs.append(cd)
    head_parts.append(cb)
    head_parts.append(_simple_face(hx, hy + 2, mood=mood, scale=0.86, blush=blush))
    parts.append(f'<g transform="rotate({fmt(tilt)} {fmt(hx)} {fmt(hy)})">' + "\n".join(head_parts) + "</g>")
    return svg_wrap(defs, parts, width=width, height=height, viewbox=(0, 0, 340, 480))


def render_roses_svg(uid: str = "roses", width: int = 460, height: int = 520) -> str:
    """Layered spiraled rose + 'Confiture de roses' jar (S09)."""
    defs: List[str] = []
    parts: List[str] = []
    stem_pts = [(190, 490), (182, 390), (195, 290), (185, 200)]
    sd, sb = _stem_with_leaves(uid, stem_pts, stem_w=10.0, leaves=[(1, -38, 1.05), (2, 148, 1.0)])
    defs.append(sd)
    parts.append(sb)

    cx, cy = 185.0, 160.0
    # Outer petals
    for k, (ang, rx, ry, col) in enumerate([
        (-135, 58, 44, PALETTE["rose_pink"]), (-45, 58, 44, PALETTE["rose_pink"]),
        (140, 56, 46, PALETTE["rose_shadow"]), (40, 56, 46, PALETTE["rose_shadow"]),
        (90, 54, 40, PALETTE["rose_pink"]),
    ]):
        px = cx + math.cos(math.radians(ang)) * 34
        py = cy + math.sin(math.radians(ang)) * 28
        pts = ellipse_points(px, py, rx, ry, n=14, rot_deg=ang, wobble=0.05)
        d, b = cel_shape(f"{uid}_rp{k}", pts, col, base_w=2.1, shadow_boost=1.0)
        defs.append(d)
        parts.append(b)
    # Inner spiral bud
    in_pts = ellipse_points(cx, cy - 4, 42, 36, n=14)
    d_in, b_in = cel_shape(
        f"{uid}_in",
        in_pts,
        PALETTE["rose_pink"],
        extra_inside_svg=(
            f'<path d="M {fmt(cx - 24)},{fmt(cy - 18)} C {fmt(cx - 20)},{fmt(cy - 34)} {fmt(cx + 22)},{fmt(cy - 34)} {fmt(cx + 24)},{fmt(cy - 16)}" '
            f'fill="none" stroke="{PALETTE["rose_deep"]}" stroke-width="2.2" stroke-linecap="round"/>'
        ),
        base_w=2.1,
        shadow_boost=0.9,
    )
    defs.append(d_in)
    parts.append(b_in)
    parts.append(_simple_face(cx, cy + 2, mood="smile", scale=0.80, blush=True))
    # Dew beads
    parts.append(f'<circle cx="{fmt(cx - 48)}" cy="{fmt(cy + 20)}" r="4.5" fill="{PALETTE["wing"]}" stroke="{PALETTE["ink_soft"]}" stroke-width="1.2"/>')
    parts.append(f'<circle cx="{fmt(cx + 46)}" cy="{fmt(cy - 18)}" r="3.8" fill="{PALETTE["wing"]}" stroke="{PALETTE["ink_soft"]}" stroke-width="1.2"/>')

    # Confiture de roses jar beside stem
    jx, jy = 338.0, 424.0
    jar_pts = [(jx - 44, jy - 36), (jx + 44, jy - 36), (jx + 52, jy - 10), (jx + 48, jy + 56), (jx, jy + 62), (jx - 48, jy + 56), (jx - 52, jy - 10)]
    jd, jb = cel_shape(
        f"{uid}_jar",
        jar_pts,
        PALETTE["rose_shadow"],
        shadow_svg=f'<path d="M {fmt(jx + 14)},{fmt(jy - 40)} L {fmt(jx + 58)},{fmt(jy - 40)} L {fmt(jx + 58)},{fmt(jy + 66)} L {fmt(jx + 14)},{fmt(jy + 66)} Z" fill="{PALETTE["rose_deep"]}" opacity="0.5"/>',
        extra_inside_svg=(
            f'<rect x="{fmt(jx - 38)}" y="{fmt(jy - 6)}" width="76" height="44" rx="4" fill="{PALETTE["paper"]}" stroke="{PALETTE["ink"]}" stroke-width="1.6"/>'
            f'<text x="{fmt(jx)}" y="{fmt(jy + 14)}" text-anchor="middle" font-family="Georgia, serif" font-size="11.5" font-weight="bold" fill="{PALETTE["ink"]}">Confiture</text>'
            f'<text x="{fmt(jx)}" y="{fmt(jy + 29)}" text-anchor="middle" font-family="Georgia, serif" font-size="11" fill="{PALETTE["rose_deep"]}">de Roses</text>'
        ),
        base_w=2.2,
        shadow_boost=1.0,
    )
    defs.append(jd)
    parts.append(jb)
    # Cloth lid
    parts.append(f'<path d="M {fmt(jx - 48)},{fmt(jy - 38)} Q {fmt(jx)},{fmt(jy - 62)} {fmt(jx + 48)},{fmt(jy - 38)} L {fmt(jx + 52)},{fmt(jy - 24)} Q {fmt(jx)},{fmt(jy - 18)} {fmt(jx - 52)},{fmt(jy - 24)} Z" fill="{PALETTE["cream_collar"]}" stroke="{PALETTE["ink"]}" stroke-width="2.0"/>')
    parts.append(f'<path d="M {fmt(jx - 44)},{fmt(jy - 28)} Q {fmt(jx)},{fmt(jy - 22)} {fmt(jx + 44)},{fmt(jy - 28)}" fill="none" stroke="{PALETTE["hat_ribbon"]}" stroke-width="3.2"/>')
    return svg_wrap(defs, parts, width=width, height=height, viewbox=(0, 0, 460, 520))


def render_vieux_tournesol_svg(uid: str = "sunflower", width: int = 540, height: int = 680, show_construction: bool = False) -> str:
    """Vieux Tournesol (4.50x Lili): giant paternal sunflower, round brass glasses, white moustache, leaf-hand."""
    defs: List[str] = []
    parts: List[str] = []
    ink = PALETTE["ink"]
    cx, cy = 270.0, 224.0

    # Thick sturdy stem
    stem_pts = [(270, 650), (264, 520), (274, 380), (270, 260)]
    sd, sb = _stem_with_leaves(uid, stem_pts, stem_w=24.0, leaves=[(1, 165, 1.5)])
    defs.append(sd)
    parts.append(sb)

    # Welcoming Leaf-as-Hand raised on viewer's left
    hand_pts = [(266, 440), (188, 395), (132, 342), (108, 304), (156, 300), (206, 344), (266, 412)]
    hd, hb = cel_shape(
        f"{uid}_lhand",
        hand_pts,
        PALETTE["leaf"],
        shadow_svg=f'<path d="{catmull_rom_path([(266, 440), (188, 395), (108, 304), (206, 360)])}" fill="{PALETTE["leaf_shadow"]}" opacity="0.55"/>',
        extra_inside_svg=tapered_polyline([(262, 424), (188, 365), (124, 312)], 2.2, 1.5, 0.5, color=ink),
        base_w=2.3,
        shadow_boost=1.0,
    )
    defs.append(hd)
    parts.append(hb)

    # Crown of 18 golden sunflower petals
    for i in range(18):
        ang = i * 20.0
        rad = math.radians(ang)
        px = cx + math.cos(rad) * 144
        py = cy + math.sin(rad) * 144
        p_pts = ellipse_points(px, py, 56, 20, n=12, rot_deg=ang, wobble=0.05)
        col = PALETTE["sunflower_gold"] if i % 2 == 0 else PALETTE["sunflower_shadow"]
        parts.append(f'<path d="{catmull_rom_path(p_pts)}" fill="{col}" stroke="{ink}" stroke-width="2.0"/>')

    # Large dark brown paternal seed face
    face_pts = ellipse_points(cx, cy, 114, 110, n=20)
    fd, fb = cel_shape(
        f"{uid}_face",
        face_pts,
        PALETTE["sunflower_center"],
        shadow_svg=f'<path d="M {fmt(cx + 30)},{fmt(cy - 115)} L {fmt(cx + 125)},{fmt(cy - 115)} L {fmt(cx + 125)},{fmt(cy + 115)} L {fmt(cx + 20)},{fmt(cy + 115)} Z" fill="{PALETTE["sunflower_center_shadow"]}" opacity="0.55"/>',
        base_w=2.8,
        shadow_boost=1.3,
    )
    defs.append(fd)
    parts.append(fb)

    # Kind paternal eyes & white bushy brows behind glasses
    for sx in (-1.0, 1.0):
        ex, ey = cx + sx * 38, cy - 16
        parts.append(tapered_bezier((ex - 20, ey - 24), (ex - 6, ey - 32), (ex + 6, ey - 32), (ex + 20, ey - 24), 1.8, 5.5, 1.8, color=PALETTE["cream_collar"]))
        parts.append(f'<ellipse cx="{fmt(ex)}" cy="{fmt(ey)}" rx="10.5" ry="12.5" fill="{PALETTE["cream_collar"]}" stroke="{ink}" stroke-width="1.6"/>')
        parts.append(f'<circle cx="{fmt(ex)}" cy="{fmt(ey + 1)}" r="6.2" fill="{PALETTE["eye_dark"]}"/>')
        parts.append(f'<circle cx="{fmt(ex - 2)}" cy="{fmt(ey - 2)}" r="2.2" fill="{PALETTE["eye_highlight"]}"/>')

    # Round Brass Spectacles (canonical!)
    for sx in (-1.0, 1.0):
        ex, ey = cx + sx * 38, cy - 14
        parts.append(f'<circle cx="{fmt(ex)}" cy="{fmt(ey)}" r="27" fill="{PALETTE["wing"]}" fill-opacity="0.22" stroke="{PALETTE["brass"]}" stroke-width="4.8"/>')
        parts.append(f'<circle cx="{fmt(ex)}" cy="{fmt(ey)}" r="27" fill="none" stroke="{ink}" stroke-width="1.4"/>')
    parts.append(f'<path d="M {fmt(cx - 11)},{fmt(cy - 14)} Q {fmt(cx)},{fmt(cy - 22)} {fmt(cx + 11)},{fmt(cy - 14)}" fill="none" stroke="{PALETTE["brass"]}" stroke-width="4.2"/>')

    # Thick White Moustache (canonical!)
    m_pts = [
        (cx, cy + 16),
        (cx - 26, cy + 10),
        (cx - 64, cy + 24),
        (cx - 72, cy + 44),
        (cx - 38, cy + 46),
        (cx, cy + 32),
        (cx + 38, cy + 46),
        (cx + 72, cy + 44),
        (cx + 64, cy + 24),
        (cx + 26, cy + 10),
    ]
    md, mb = cel_shape(
        f"{uid}_moust",
        m_pts,
        PALETTE["cream_collar"],
        shadow_svg=f'<path d="M {fmt(cx - 75)},{fmt(cy + 30)} L {fmt(cx + 75)},{fmt(cy + 30)} L {fmt(cx + 75)},{fmt(cy + 55)} L {fmt(cx - 75)},{fmt(cy + 55)} Z" fill="{PALETTE["cream_shadow"]}" opacity="0.65"/>',
        base_w=2.1,
        shadow_boost=1.0,
        tension=0.5,
    )
    defs.append(md)
    parts.append(mb)
    # Gentle smile below moustache
    parts.append(tapered_bezier((cx - 18, cy + 48), (cx - 6, cy + 58), (cx + 6, cy + 58), (cx + 18, cy + 48), 1.0, 2.8, 1.0, color=PALETTE["cream_collar"]))

    if show_construction:
        parts.append(f'<circle cx="{fmt(cx)}" cy="{fmt(cy)}" r="186" fill="none" stroke="{PALETTE["construct"]}" stroke-width="1.5" stroke-dasharray="6 4"/>')
    return svg_wrap(defs, parts, width=width, height=height, viewbox=(0, 0, 540, 680))


def render_fleur_rose_fatiguee_svg(state: str = "wilted", uid: str = "frf", width: int = 340, height: int = 480) -> str:
    """3 continuous geometric states for S13: 'wilted', 'mid_recovery', 'bloomed'."""
    defs: List[str] = []
    parts: List[str] = []
    if state == "wilted":
        stem_pts = [(170, 450), (168, 345), (186, 248), (222, 224), (236, 266)]
        hx, hy, tilt, mood, open_k, col, sh, lc = 238.0, 282.0, 46.0, "tired", 0.58, PALETTE["wilted_rose"], PALETTE["wilted_rose_shadow"], PALETTE["wilted_olive"]
    elif state == "mid_recovery":
        stem_pts = [(170, 450), (166, 355), (176, 265), (196, 195), (192, 185)]
        hx, hy, tilt, mood, open_k, col, sh, lc = 192.0, 174.0, 18.0, "smile", 0.80, PALETTE["pink_flower"], PALETTE["pink_flower_shadow"], PALETTE["leaf"]
    else:  # bloomed
        stem_pts = [(170, 450), (164, 350), (174, 250), (170, 165)]
        hx, hy, tilt, mood, open_k, col, sh, lc = 170.0, 146.0, 0.0, "laugh", 1.05, PALETTE["pink_flower"], PALETTE["pink_flower_shadow"], PALETTE["leaf"]

    sd, sb = _stem_with_leaves(uid, stem_pts, stem_w=9.5, leaves=[(1, -35 if state != "wilted" else 22, 1.0), (2, 150 if state != "wilted" else 115, 0.95)], leaf_color=lc)
    defs.append(sd)
    parts.append(sb)

    head_parts: List[str] = []
    for k in range(5):
        ang = -90 + k * (72 * open_k)
        rad = math.radians(ang)
        px = hx + math.cos(rad) * 34 * open_k
        py = hy + math.sin(rad) * 34 * open_k
        p_pts = ellipse_points(px, py, 28 * max(0.75, open_k), 22 * max(0.7, open_k), n=12, rot_deg=ang)
        d, b = cel_shape(f"{uid}_p{k}", p_pts, col, shadow_svg=f'<circle cx="{fmt(hx)}" cy="{fmt(hy)}" r="28" fill="{sh}" opacity="0.45"/>', base_w=2.0, shadow_boost=0.9)
        defs.append(d)
        head_parts.append(b)
    c_pts = ellipse_points(hx, hy, 25, 24, n=14)
    head_parts.append(f'<path d="{catmull_rom_path(c_pts)}" fill="{PALETTE["pollen"]}" stroke="{PALETTE["ink"]}" stroke-width="2.0"/>')
    head_parts.append(_simple_face(hx, hy + 2, mood=mood, scale=0.72, blush=(state == "bloomed")))
    parts.append(f'<g transform="rotate({fmt(tilt)} {fmt(hx)} {fmt(hy)})">' + "\n".join(head_parts) + "</g>")
    return svg_wrap(defs, parts, width=width, height=height, viewbox=(0, 0, 340, 480))


# ==============================================================================
# FAUNA & FRIENDS
# ==============================================================================

def render_abeille_amie_svg(uid: str = "ab_amie", pose: str = "main", width: int = 340, height: int = 340) -> str:
    """Friendly worker bee (0.62x Lili) — NO hat, NO backpack."""
    defs: List[str] = []
    parts: List[str] = []
    cx, cy = 175.0, 185.0
    tilt = -12.0 if pose == "left" else (14.0 if pose == "right" else 4.0)

    # Translucent wings
    for w_rot, wy, wl, wh in [(-24, cy - 26, 72, 42), (8, cy - 8, 52, 32)]:
        w_pts = [_rot((cx - 12 + px, wy + py), cx - 12, wy, w_rot) for px, py in [(0, 0), (-wl * 0.4, -wh * 0.6), (-wl, -wh * 0.1), (-wl * 0.85, wh * 0.38), (-wl * 0.25, wh * 0.3)]]
        parts.append(f'<path d="{catmull_rom_path(w_pts)}" fill="{PALETTE["wing"]}" fill-opacity="0.76" stroke="{PALETTE["ink_soft"]}" stroke-width="1.6"/>')

    # Striped round bee body
    ab_pts = ellipse_points(cx - 14, cy + 36, 42, 44, n=16, rot_deg=-10)
    stripes = (
        f'<path d="M {fmt(cx - 70)},{fmt(cy - 15)} L {fmt(cx + 50)},{fmt(cy - 15)} L {fmt(cx + 50)},{fmt(cy + 15)} L {fmt(cx - 70)},{fmt(cy + 15)} Z" fill="{PALETTE["velvet_brown"]}"/>'
        f'<path d="M {fmt(cx - 70)},{fmt(cy + 36)} L {fmt(cx + 50)},{fmt(cy + 36)} L {fmt(cx + 50)},{fmt(cy + 58)} L {fmt(cx - 70)},{fmt(cy + 58)} Z" fill="{PALETTE["velvet_brown"]}"/>'
    )
    d1, b1 = cel_shape(f"{uid}_ab", ab_pts, PALETTE["bee_friend_yellow"], extra_inside_svg=stripes, base_w=2.1, shadow_boost=1.0)
    defs.append(d1)
    parts.append(b1)

    # Cream neck tuft
    c_pts = ellipse_points(cx, cy - 2, 42, 14, n=14, wobble=0.12)
    d2, b2 = cel_shape(f"{uid}_col", c_pts, PALETTE["cream_collar"], base_w=1.8, shadow_boost=0.8)
    defs.append(d2)
    parts.append(b2)

    # Head (yellow face + brown back, NO hat)
    hx, hy = cx + 6, cy - 46
    h_pts = ellipse_points(hx, hy, 48, 44, n=16)
    h_back = f'<path d="M {fmt(hx - 60)},{fmt(hy - 55)} L {fmt(hx - 14)},{fmt(hy - 55)} C {fmt(hx - 30)},{fmt(hy)} {fmt(hx - 18)},{fmt(hy + 40)} {fmt(hx + 4)},{fmt(hy + 55)} L {fmt(hx - 60)},{fmt(hy + 55)} Z" fill="{PALETTE["velvet_brown"]}"/>'
    d3, b3 = cel_shape(f"{uid}_hd", h_pts, PALETTE["bee_friend_yellow"], extra_inside_svg=h_back, base_w=2.1, shadow_boost=1.0)
    defs.append(d3)
    parts.append(b3)

    # Antennae
    for b_p, m_p, t_p in [((hx - 2, hy - 42), (hx + 10, hy - 74), (hx + 22, hy - 80)), ((hx + 18, hy - 38), (hx + 34, hy - 66), (hx + 46, hy - 70))]:
        parts.append(tapered_bezier(b_p, m_p, t_p, t_p, 2.2, 1.8, 1.4, color=PALETTE["velvet_brown"]))
        parts.append(f'<circle cx="{fmt(t_p[0])}" cy="{fmt(t_p[1])}" r="5.5" fill="{PALETTE["velvet_brown"]}" stroke="{PALETTE["ink"]}" stroke-width="1.4"/>')

    parts.append(_simple_face(hx + 12, hy + 4, mood="smile", scale=0.82, blush=True))
    return svg_wrap(defs, [f'<g transform="rotate({fmt(tilt)} {fmt(cx)} {fmt(cy)})">' + "\n".join(parts) + "</g>"], width=width, height=height, viewbox=(0, 0, 340, 340))


def render_papillon_svg(kind: str = "orange", state: str = "smiling", uid: str = "but", width: int = 340, height: int = 320) -> str:
    """Orange butterfly (0.58x), Violet butterfly crying/smiling (0.78x), or pastel meadow butterfly."""
    defs: List[str] = []
    parts: List[str] = []
    cx, cy = 170.0, 165.0
    if kind == "orange":
        w_col, w_sh, spot = PALETTE["butterfly_orange"], PALETTE["butterfly_orange_shadow"], PALETTE["cream_collar"]
    elif kind == "violet":
        w_col, w_sh, spot = PALETTE["butterfly_violet"], PALETTE["butterfly_violet_shadow"], PALETTE["wing"]
    elif kind == "pastel_blue":
        w_col, w_sh, spot = PALETTE["butterfly_pastel_blue"], PALETTE["bird_blue"], PALETTE["cream_collar"]
    elif kind == "pastel_pink":
        w_col, w_sh, spot = PALETTE["butterfly_pastel_pink"], PALETTE["pink_flower_shadow"], PALETTE["cream_collar"]
    else:
        w_col, w_sh, spot = PALETTE["butterfly_pastel_yellow"], PALETTE["honey_shadow"], PALETTE["cream_collar"]

    # Symmetrical upper + lower wings (angled 3/4 butterfly grace + delicate veins)
    for sx, sc in [(-1.0, 0.86), (1.0, 1.0)]:
        uw = [(cx, cy - 6), (cx + 48 * sx * sc, cy - 78), (cx + 106 * sx * sc, cy - 68), (cx + 114 * sx * sc, cy - 18), (cx + 76 * sx * sc, cy + 10), (cx, cy + 4)]
        lw = [(cx, cy + 4), (cx + 82 * sx * sc, cy + 14), (cx + 88 * sx * sc, cy + 64), (cx + 42 * sx * sc, cy + 78), (cx + 8 * sx * sc, cy + 42)]
        u_veins = (
            f'<circle cx="{fmt(cx + 68 * sx * sc)}" cy="{fmt(cy - 38)}" r="16" fill="{spot}" opacity="0.82"/>'
            f'<path d="M {fmt(cx + 8 * sx * sc)},{fmt(cy - 6)} Q {fmt(cx + 52 * sx * sc)},{fmt(cy - 44)} {fmt(cx + 96 * sx * sc)},{fmt(cy - 54)}" fill="none" stroke="{PALETTE["ink_soft"]}" stroke-width="1.3" opacity="0.55"/>'
            f'<path d="M {fmt(cx + 8 * sx * sc)},{fmt(cy - 2)} Q {fmt(cx + 58 * sx * sc)},{fmt(cy - 18)} {fmt(cx + 98 * sx * sc)},{fmt(cy - 22)}" fill="none" stroke="{PALETTE["ink_soft"]}" stroke-width="1.2" opacity="0.5"/>'
        )
        l_veins = (
            f'<circle cx="{fmt(cx + 52 * sx * sc)}" cy="{fmt(cy + 46)}" r="10" fill="{spot}" opacity="0.75"/>'
            f'<path d="M {fmt(cx + 8 * sx * sc)},{fmt(cy + 12)} Q {fmt(cx + 42 * sx * sc)},{fmt(cy + 34)} {fmt(cx + 72 * sx * sc)},{fmt(cy + 56)}" fill="none" stroke="{PALETTE["ink_soft"]}" stroke-width="1.2" opacity="0.5"/>'
        )
        d1, b1 = cel_shape(f"{uid}_u{int(sx)}", uw, w_col, shadow_svg=u_veins, base_w=2.0, shadow_boost=0.9)
        d2, b2 = cel_shape(f"{uid}_l{int(sx)}", lw, w_sh, shadow_svg=l_veins, base_w=1.9, shadow_boost=0.8)
        defs.extend([d1, d2])
        parts.extend([b2, b1])

    # Slender butterfly body & cute head
    b_pts = ellipse_points(cx, cy + 14, 12, 42, n=14)
    parts.append(f'<path d="{catmull_rom_path(b_pts)}" fill="{PALETTE["velvet_brown"]}" stroke="{PALETTE["ink"]}" stroke-width="2.0"/>')
    h_pts = ellipse_points(cx, cy - 34, 24, 22, n=14)
    parts.append(f'<path d="{catmull_rom_path(h_pts)}" fill="{PALETTE["cream_collar"]}" stroke="{PALETTE["ink"]}" stroke-width="2.0"/>')
    for sx in (-1.0, 1.0):
        parts.append(tapered_bezier((cx + 6 * sx, cy - 52), (cx + 18 * sx, cy - 82), (cx + 32 * sx, cy - 88), (cx + 36 * sx, cy - 86), 1.8, 1.4, 1.0, color=PALETTE["ink"]))
        parts.append(f'<circle cx="{fmt(cx + 36 * sx)}" cy="{fmt(cy - 86)}" r="3.5" fill="{PALETTE["ink"]}"/>')
    mood = "crying" if state == "crying" else "smile"
    parts.append(_simple_face(cx, cy - 34, mood=mood, scale=0.62, blush=(state == "smiling")))
    return svg_wrap(defs, parts, width=width, height=height, viewbox=(0, 0, 340, 320))


def render_lapin_svg(uid: str = "lapin", width: int = 380, height: int = 460) -> str:
    """Cream-taupe rabbit (1.50x Lili) with long articulated ears."""
    defs: List[str] = []
    parts: List[str] = []
    ink = PALETTE["ink"]
    cx, cy = 190.0, 290.0

    # Fluffy tail behind
    t_pts = ellipse_points(cx - 58, cy + 62, 24, 22, n=12, wobble=0.1)
    parts.append(f'<path d="{catmull_rom_path(t_pts)}" fill="{PALETTE["cream_collar"]}" stroke="{ink}" stroke-width="2.0"/>')

    # Plump seated rabbit body
    b_pts = [(cx, cy - 28), (cx + 58, cy + 10), (cx + 62, cy + 88), (cx + 24, cy + 114), (cx - 48, cy + 112), (cx - 64, cy + 54), (cx - 44, cy - 10)]
    d1, b1 = cel_shape(
        f"{uid}_body",
        b_pts,
        PALETTE["rabbit_cream"],
        shadow_svg=f'<path d="M {fmt(cx - 70)},{fmt(cy + 44)} L {fmt(cx + 70)},{fmt(cy + 44)} L {fmt(cx + 70)},{fmt(cy + 125)} L {fmt(cx - 70)},{fmt(cy + 125)} Z" fill="{PALETTE["rabbit_shadow"]}" opacity="0.58"/>',
        base_w=2.3,
        shadow_boost=1.2,
    )
    defs.append(d1)
    parts.append(b1)
    # Soft cream belly
    parts.append(f'<ellipse cx="{fmt(cx + 16)}" cy="{fmt(cy + 58)}" rx="32" ry="44" fill="{PALETTE["cream_collar"]}" opacity="0.88"/>')

    # Long articulated ears
    for ex, erot, eid in [(cx - 18, -16, "el"), (cx + 24, 14, "er")]:
        e_pts = ellipse_points(ex, cy - 134, 18, 64, n=14, rot_deg=erot)
        in_e = ellipse_points(ex, cy - 128, 9, 44, n=12, rot_deg=erot)
        ed, eb = cel_shape(f"{uid}_{eid}", e_pts, PALETTE["rabbit_cream"], extra_inside_svg=f'<path d="{catmull_rom_path(in_e)}" fill="{PALETTE["rabbit_ear_pink"]}"/>', base_w=2.1, shadow_boost=0.9)
        defs.append(ed)
        parts.append(eb)

    # Head
    hx, hy = cx + 8, cy - 46
    h_pts = ellipse_points(hx, hy, 58, 52, n=16)
    hd, hb = cel_shape(f"{uid}_head", h_pts, PALETTE["rabbit_cream"], shadow_svg=f'<path d="M {fmt(hx - 65)},{fmt(hy + 22)} L {fmt(hx + 65)},{fmt(hy + 22)} L {fmt(hx + 65)},{fmt(hy + 65)} L {fmt(hx - 65)},{fmt(hy + 65)} Z" fill="{PALETTE["rabbit_shadow"]}" opacity="0.48"/>', base_w=2.3, shadow_boost=1.1)
    defs.append(hd)
    parts.append(hb)

    parts.append(_simple_face(hx + 8, hy + 4, mood="smile", scale=0.92, blush=True))
    # Cute pink nose + whisker ticks
    parts.append(f'<ellipse cx="{fmt(hx + 16)}" cy="{fmt(hy + 8)}" rx="5.5" ry="4.0" fill="{PALETTE["pink_flower"]}" stroke="{ink}" stroke-width="1.3"/>')
    for wy in (-2, 4):
        parts.append(f'<line x1="{fmt(hx + 34)}" y1="{fmt(hy + 8 + wy)}" x2="{fmt(hx + 56)}" y2="{fmt(hy + 5 + wy * 1.4)}" stroke="{ink}" stroke-width="1.3" stroke-linecap="round"/>')
        parts.append(f'<line x1="{fmt(hx - 16)}" y1="{fmt(hy + 8 + wy)}" x2="{fmt(hx - 38)}" y2="{fmt(hy + 5 + wy * 1.4)}" stroke="{ink}" stroke-width="1.3" stroke-linecap="round"/>')

    # Front & hind paws with delicate toe ticks
    for px in (cx - 14, cx + 38):
        p_pts = ellipse_points(px, cy + 46, 13, 21, n=12, rot_deg=14)
        parts.append(f'<path d="{catmull_rom_path(p_pts)}" fill="{PALETTE["rabbit_cream"]}" stroke="{ink}" stroke-width="2.0"/>')
        parts.append(f'<line x1="{fmt(px - 3)}" y1="{fmt(cy + 58)}" x2="{fmt(px - 3)}" y2="{fmt(cy + 65)}" stroke="{ink}" stroke-width="1.3" stroke-linecap="round"/>')
        parts.append(f'<line x1="{fmt(px + 3)}" y1="{fmt(cy + 58)}" x2="{fmt(px + 3)}" y2="{fmt(cy + 65)}" stroke="{ink}" stroke-width="1.3" stroke-linecap="round"/>')
    for hx_f in (cx - 26, cx + 26):
        f_pts = ellipse_points(hx_f, cy + 106, 22, 11, n=12)
        parts.append(f'<path d="{catmull_rom_path(f_pts)}" fill="{PALETTE["rabbit_cream"]}" stroke="{ink}" stroke-width="2.0"/>')
    return svg_wrap(defs, parts, width=width, height=height, viewbox=(0, 0, 380, 460))


def render_oiseau_bleu_svg(uid: str = "bird", width: int = 340, height: int = 340) -> str:
    """Sky-blue songbird (0.90x Lili) with cream belly."""
    defs: List[str] = []
    parts: List[str] = []
    ink = PALETTE["ink"]
    cx, cy = 166.0, 185.0

    # Tail feathers
    t_pts = [(cx - 48, cy + 20), (cx - 106, cy + 4), (cx - 112, cy + 28), (cx - 52, cy + 44)]
    td, tb = cel_shape(f"{uid}_tail", t_pts, PALETTE["bird_blue_shadow"], base_w=2.0, shadow_boost=0.8)
    defs.append(td)
    parts.append(tb)

    # Plump songbird body
    b_pts = [(cx - 18, cy - 58), (cx + 34, cy - 54), (cx + 56, cy - 12), (cx + 48, cy + 44), (cx - 12, cy + 58), (cx - 58, cy + 32), (cx - 48, cy - 22)]
    belly = f'<ellipse cx="{fmt(cx + 22)}" cy="{fmt(cy + 20)}" rx="34" ry="38" fill="{PALETTE["bird_belly"]}"/>'
    bd, bb = cel_shape(f"{uid}_body", b_pts, PALETTE["bird_blue"], extra_inside_svg=belly, base_w=2.2, shadow_boost=1.1)
    defs.append(bd)
    parts.append(bb)

    # Folded/perched wing
    w_pts = [(cx - 38, cy - 10), (cx + 12, cy - 14), (cx + 4, cy + 24), (cx - 56, cy + 32)]
    wd, wb = cel_shape(f"{uid}_wing", w_pts, PALETTE["bird_blue_shadow"], base_w=2.0, shadow_boost=0.9)
    defs.append(wd)
    parts.append(wb)

    # Beak + eye + legs
    parts.append(f'<path d="M {fmt(cx + 48)},{fmt(cy - 26)} L {fmt(cx + 76)},{fmt(cy - 18)} L {fmt(cx + 48)},{fmt(cy - 10)} Z" fill="{PALETTE["tulip_gold"]}" stroke="{ink}" stroke-width="1.9" stroke-linejoin="round"/>')
    parts.append(f'<circle cx="{fmt(cx + 26)}" cy="{fmt(cy - 28)}" r="8.2" fill="{ink}"/>')
    parts.append(f'<circle cx="{fmt(cx + 23.5)}" cy="{fmt(cy - 31)}" r="2.8" fill="{PALETTE["eye_highlight"]}"/>')
    for lx in (cx - 6, cx + 18):
        parts.append(f'<path d="M {fmt(lx)},{fmt(cy + 56)} L {fmt(lx)},{fmt(cy + 84)} M {fmt(lx)},{fmt(cy + 84)} L {fmt(lx + 14)},{fmt(cy + 86)} M {fmt(lx)},{fmt(cy + 84)} L {fmt(lx - 8)},{fmt(cy + 88)}" stroke="{ink}" stroke-width="2.4" stroke-linecap="round"/>')
    return svg_wrap(defs, parts, width=width, height=height, viewbox=(0, 0, 340, 340))


def render_poussin_svg(uid: str = "chick", width: int = 320, height: int = 320) -> str:
    """Fluffy pale-yellow chick (0.75x Lili)."""
    defs: List[str] = []
    parts: List[str] = []
    ink = PALETTE["ink"]
    cx, cy = 160.0, 176.0

    # Round fluffy body + head merged
    b_pts = [(cx, cy - 66), (cx + 44, cy - 52), (cx + 56, cy - 8), (cx + 52, cy + 48), (cx, cy + 68), (cx - 52, cy + 48), (cx - 56, cy - 8), (cx - 44, cy - 52)]
    bd, bb = cel_shape(
        f"{uid}_body",
        b_pts,
        PALETTE["chick_yellow"],
        shadow_svg=f'<path d="M {fmt(cx - 60)},{fmt(cy + 26)} L {fmt(cx + 60)},{fmt(cy + 26)} L {fmt(cx + 60)},{fmt(cy + 75)} L {fmt(cx - 60)},{fmt(cy + 75)} Z" fill="{PALETTE["chick_shadow"]}" opacity="0.52"/>',
        base_w=2.2,
        shadow_boost=1.0,
    )
    defs.append(bd)
    parts.append(bb)
    # Head fluff tuft
    parts.append(f'<path d="M {fmt(cx - 4)},{fmt(cy - 64)} Q {fmt(cx - 12)},{fmt(cy - 88)} {fmt(cx + 2)},{fmt(cy - 82)} Q {fmt(cx + 10)},{fmt(cy - 92)} {fmt(cx + 10)},{fmt(cy - 64)}" fill="{PALETTE["chick_yellow"]}" stroke="{ink}" stroke-width="2.0"/>')
    # Short wing buds
    for sx in (-1.0, 1.0):
        w_pts = ellipse_points(cx + sx * 54, cy + 12, 16, 26, n=12, rot_deg=-22 * sx)
        parts.append(f'<path d="{catmull_rom_path(w_pts)}" fill="{PALETTE["chick_yellow"]}" stroke="{ink}" stroke-width="1.9"/>')
    # Cute beak & eyes
    parts.append(_simple_face(cx, cy - 16, mood="smile", scale=0.88, blush=True))
    parts.append(f'<path d="M {fmt(cx - 10)},{fmt(cy - 6)} L {fmt(cx + 10)},{fmt(cy - 6)} L {fmt(cx)},{fmt(cy + 9)} Z" fill="{PALETTE["carrot"]}" stroke="{ink}" stroke-width="1.8" stroke-linejoin="round"/>')
    for lx in (cx - 18, cx + 18):
        parts.append(f'<path d="M {fmt(lx)},{fmt(cy + 66)} L {fmt(lx)},{fmt(cy + 88)} M {fmt(lx - 8)},{fmt(cy + 90)} L {fmt(lx + 10)},{fmt(cy + 90)}" stroke="{PALETTE["carrot"]}" stroke-width="3.2" stroke-linecap="round"/>')
    return svg_wrap(defs, parts, width=width, height=height, viewbox=(0, 0, 320, 320))


def render_coccinelle_svg(uid: str = "ladybug", width: int = 260, height: int = 260) -> str:
    """Gouache-red ladybug (0.30x Lili) with sepia spots & articulated legs."""
    defs: List[str] = []
    parts: List[str] = []
    ink = PALETTE["ink"]
    cx, cy = 130.0, 140.0

    # 6 articulated legs
    for sx in (-1.0, 1.0):
        for ly, dy in [(-18, -14), (6, 4), (30, 18)]:
            parts.append(f'<path d="M {fmt(cx + 38 * sx)},{fmt(cy + ly)} L {fmt(cx + 62 * sx)},{fmt(cy + ly + dy - 6)} L {fmt(cx + 68 * sx)},{fmt(cy + ly + dy + 8)}" fill="none" stroke="{ink}" stroke-width="3.0" stroke-linecap="round" stroke-linejoin="round"/>')

    # Head
    h_pts = ellipse_points(cx, cy - 44, 28, 20, n=12)
    parts.append(f'<path d="{catmull_rom_path(h_pts)}" fill="{PALETTE["velvet_brown"]}" stroke="{ink}" stroke-width="2.0"/>')
    for sx in (-1.0, 1.0):
        parts.append(tapered_bezier((cx + 8 * sx, cy - 60), (cx + 18 * sx, cy - 78), (cx + 26 * sx, cy - 82), (cx + 26 * sx, cy - 82), 1.8, 1.2, 1.0, color=ink))
        parts.append(f'<circle cx="{fmt(cx + 10 * sx)}" cy="{fmt(cy - 48)}" r="4.0" fill="{PALETTE["eye_highlight"]}"/>')
        parts.append(f'<circle cx="{fmt(cx + 10 * sx)}" cy="{fmt(cy - 48)}" r="2.2" fill="{ink}"/>')

    # Red spotted carapace
    sh_pts = ellipse_points(cx, cy + 8, 52, 54, n=16)
    spots = (
        f'<line x1="{fmt(cx)}" y1="{fmt(cy - 46)}" x2="{fmt(cx)}" y2="{fmt(cy + 64)}" stroke="{ink}" stroke-width="2.4"/>'
        f'<circle cx="{fmt(cx - 22)}" cy="{fmt(cy - 10)}" r="9.5" fill="{PALETTE["velvet_brown"]}"/>'
        f'<circle cx="{fmt(cx + 22)}" cy="{fmt(cy - 10)}" r="9.5" fill="{PALETTE["velvet_brown"]}"/>'
        f'<circle cx="{fmt(cx - 28)}" cy="{fmt(cy + 22)}" r="8.0" fill="{PALETTE["velvet_brown"]}"/>'
        f'<circle cx="{fmt(cx + 28)}" cy="{fmt(cy + 22)}" r="8.0" fill="{PALETTE["velvet_brown"]}"/>'
        f'<circle cx="{fmt(cx - 14)}" cy="{fmt(cy + 42)}" r="6.5" fill="{PALETTE["velvet_brown"]}"/>'
        f'<circle cx="{fmt(cx + 14)}" cy="{fmt(cy + 42)}" r="6.5" fill="{PALETTE["velvet_brown"]}"/>'
    )
    sd, sb = cel_shape(f"{uid}_shell", sh_pts, PALETTE["ladybug_red"], shadow_svg=f'<ellipse cx="{fmt(cx + 18)}" cy="{fmt(cy + 26)}" rx="46" ry="42" fill="{PALETTE["ladybug_shadow"]}" opacity="0.45"/>', extra_inside_svg=spots, base_w=2.4, shadow_boost=1.2)
    defs.append(sd)
    parts.append(sb)
    return svg_wrap(defs, parts, width=width, height=height, viewbox=(0, 0, 260, 260))


def render_ecureuil_svg(uid: str = "squirrel", width: int = 380, height: int = 440) -> str:
    """Hazelnut-russet squirrel (1.40x Lili) with S-wave bushy tail (S20 autumn)."""
    defs: List[str] = []
    parts: List[str] = []
    ink = PALETTE["ink"]
    cx, cy = 200.0, 260.0

    # S-wave bushy tail
    tail_pts = [(cx - 32, cy + 72), (cx - 115, cy + 54), (cx - 142, cy - 28), (cx - 102, cy - 112), (cx - 42, cy - 122), (cx - 36, cy - 72), (cx - 72, cy - 42), (cx - 58, cy + 28)]
    td, tb = cel_shape(f"{uid}_tail", tail_pts, PALETTE["squirrel_russet"], shadow_svg=f'<path d="M {fmt(cx - 150)},{fmt(cy - 10)} L {fmt(cx - 30)},{fmt(cy - 10)} L {fmt(cx - 30)},{fmt(cy + 90)} L {fmt(cx - 150)},{fmt(cy + 90)} Z" fill="{PALETTE["squirrel_shadow"]}" opacity="0.45"/>', base_w=2.4, shadow_boost=1.2)
    defs.append(td)
    parts.append(tb)

    # Body
    b_pts = ellipse_points(cx, cy + 32, 46, 56, n=16)
    bd, bb = cel_shape(f"{uid}_body", b_pts, PALETTE["squirrel_russet"], extra_inside_svg=f'<ellipse cx="{fmt(cx + 18)}" cy="{fmt(cy + 34)}" rx="26" ry="42" fill="{PALETTE["squirrel_belly"]}"/>', base_w=2.2, shadow_boost=1.1)
    defs.append(bd)
    parts.append(bb)

    # Tufted ears + head
    for ex, dx in [(cx - 16, -12), (cx + 18, 10)]:
        e_pts = [(ex - 10, cy - 68), (ex + dx, cy - 112), (ex + 12, cy - 66)]
        parts.append(f'<path d="{catmull_rom_path(e_pts)}" fill="{PALETTE["squirrel_russet"]}" stroke="{ink}" stroke-width="2.0"/>')
    h_pts = ellipse_points(cx + 12, cy - 44, 46, 42, n=16)
    hd, hb = cel_shape(f"{uid}_head", h_pts, PALETTE["squirrel_russet"], base_w=2.2, shadow_boost=1.0)
    defs.append(hd)
    parts.append(hb)
    parts.append(_simple_face(cx + 22, cy - 42, mood="smile", scale=0.80, blush=True))
    parts.append(f'<circle cx="{fmt(cx + 48)}" cy="{fmt(cy - 36)}" r="5" fill="{PALETTE["ink"]}"/>')

    # Acorn held in front paws
    ax, ay = cx + 52, cy + 16
    parts.append(f'<ellipse cx="{fmt(ax)}" cy="{fmt(ay + 8)}" rx="14" ry="17" fill="{PALETTE["straw"]}" stroke="{ink}" stroke-width="1.8"/>')
    parts.append(f'<path d="M {fmt(ax - 17)},{fmt(ay)} Q {fmt(ax)},{fmt(ay - 16)} {fmt(ax + 17)},{fmt(ay)} Z" fill="{PALETTE["leather"]}" stroke="{ink}" stroke-width="1.8"/>')
    for py in (cy + 14, cy + 28):
        parts.append(f'<ellipse cx="{fmt(cx + 34)}" cy="{fmt(py)}" rx="14" ry="8" fill="{PALETTE["squirrel_russet"]}" stroke="{ink}" stroke-width="1.8"/>')
    return svg_wrap(defs, parts, width=width, height=height, viewbox=(0, 0, 380, 440))


def render_snowman_svg(uid: str = "snowman", width: int = 380, height: int = 520) -> str:
    """Winter snowman prop (2.60x Lili, S20 winter snow only)."""
    defs: List[str] = []
    parts: List[str] = []
    ink = PALETTE["ink"]
    cx = 190.0

    # Twig arms
    for sx in (-1.0, 1.0):
        parts.append(f'<path d="M {fmt(cx + 62 * sx)},{fmt(290)} L {fmt(cx + 128 * sx)},{fmt(250)} M {fmt(cx + 108 * sx)},{fmt(262)} L {fmt(cx + 124 * sx)},{fmt(232)}" fill="none" stroke="{PALETTE["leather"]}" stroke-width="6.0" stroke-linecap="round"/>')

    # Bottom + top snowballs
    for idx, (cy, rx, ry) in enumerate([(375.0, 88.0, 82.0), (226.0, 62.0, 58.0)]):
        s_pts = ellipse_points(cx, cy, rx, ry, n=16, wobble=0.03)
        sd, sb = cel_shape(f"{uid}_s{idx}", s_pts, PALETTE["snow_white"], shadow_svg=f'<ellipse cx="{fmt(cx + rx * 0.25)}" cy="{fmt(cy + ry * 0.22)}" rx="{fmt(rx * 0.9)}" ry="{fmt(ry * 0.85)}" fill="{PALETTE["snow_shadow"]}" opacity="0.65"/>', base_w=2.3, shadow_boost=1.1)
        defs.append(sd)
        parts.append(sb)

    # Red scarf
    parts.append(f'<path d="M {fmt(cx - 56)},{fmt(274)} Q {fmt(cx)},{fmt(292)} {fmt(cx + 56)},{fmt(274)} L {fmt(cx + 58)},{fmt(298)} Q {fmt(cx)},{fmt(312)} {fmt(cx - 58)},{fmt(298)} Z" fill="{PALETTE["scarf_red"]}" stroke="{ink}" stroke-width="2.0"/>')
    parts.append(f'<path d="M {fmt(cx + 18)},{fmt(292)} L {fmt(cx + 44)},{fmt(290)} L {fmt(cx + 48)},{fmt(354)} L {fmt(cx + 22)},{fmt(350)} Z" fill="{PALETTE["scarf_red"]}" stroke="{ink}" stroke-width="2.0"/>')

    # Pebble eyes, carrot nose, pebble smile, winter hat
    for sx in (-1.0, 1.0):
        parts.append(f'<circle cx="{fmt(cx + sx * 22)}" cy="{fmt(210)}" r="6" fill="{ink}"/>')
    parts.append(f'<path d="M {fmt(cx)},{fmt(220)} L {fmt(cx + 46)},{fmt(228)} L {fmt(cx)},{fmt(236)} Z" fill="{PALETTE["carrot"]}" stroke="{ink}" stroke-width="1.8" stroke-linejoin="round"/>')
    for kx, ky in [(-22, 246), (-11, 252), (0, 254), (11, 252), (22, 246)]:
        parts.append(f'<circle cx="{fmt(cx + kx)}" cy="{fmt(ky)}" r="3.8" fill="{ink}"/>')
    # Cozy hat
    parts.append(f'<path d="M {fmt(cx - 52)},{fmt(178)} L {fmt(cx - 42)},{fmt(126)} L {fmt(cx + 42)},{fmt(126)} L {fmt(cx + 52)},{fmt(178)} Z" fill="{PALETTE["velvet_brown"]}" stroke="{ink}" stroke-width="2.0"/>')
    parts.append(f'<rect x="{fmt(cx - 68)}" y="{fmt(172)}" width="136" height="14" rx="6" fill="{PALETTE["velvet_brown"]}" stroke="{ink}" stroke-width="2.0"/>')
    parts.append(f'<rect x="{fmt(cx - 44)}" y="{fmt(158)}" width="88" height="12" fill="{PALETTE["scarf_red"]}" stroke="{ink}" stroke-width="1.5"/>')
    return svg_wrap(defs, parts, width=width, height=height, viewbox=(0, 0, 380, 520))
