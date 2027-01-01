"""
storyboard_art_v13.py — Original 1920x1080 sepia pencil/ink & soft watercolor wash
storyboard panel generator for L'Abeille Voyageuse V13 (Milestone M3).

Strictly adheres to:
- M1 canonical character proportions & cel silhouettes (zero V1-V12 reuse)
- Sepia ink/pencil storyboard aesthetic with soft watercolor tonal washes
- Staging arrows (camera pan/push/pull/tilt + character flight arcs) & framing boxes
"""

from __future__ import annotations

import html
import math
from typing import Any, Dict, List, Sequence, Tuple

from sheets.lili.cel_svg_core import PALETTE, Point, catmull_rom_path, fmt, svg_wrap, tapered_polyline
from sheets.lili.lili_cel_art import render_lili_svg
from sheets.secondary.secondary_cel_art import (
    render_abeille_amie_svg,
    render_coccinelle_svg,
    render_coquelicot_svg,
    render_ecureuil_svg,
    render_fleur_rose_fatiguee_svg,
    render_lapin_svg,
    render_marguerite_svg,
    render_oiseau_bleu_svg,
    render_papillon_svg,
    render_poussin_svg,
    render_roses_svg,
    render_snowman_svg,
    render_tulipe_svg,
    render_vieux_tournesol_svg,
)

W, H = 1920, 1080
CANVAS_X, CANVAS_Y, CANVAS_W, CANVAS_H = 80, 96, 1760, 864  # Inner 16:9-ish storyboard stage


def _embed_svg(svg_text: str, x: float, y: float, w: float, h: float, opacity: float = 1.0, filter_attr: str = "") -> str:
    extra = f' opacity="{fmt(opacity)}"' if opacity < 0.999 else ""
    if filter_attr:
        extra += f' filter="{filter_attr}"'
    return svg_text.replace(
        '<svg xmlns="http://www.w3.org/2000/svg"',
        f'<svg x="{fmt(x)}" y="{fmt(y)}" width="{fmt(w)}" height="{fmt(h)}"{extra}',
        1,
    )


def _wash_defs(scene_id: str, palette_hex: Sequence[str]) -> str:
    c0 = palette_hex[0] if len(palette_hex) > 0 else "#86B6D9"
    c1 = palette_hex[1] if len(palette_hex) > 1 else "#F0C04A"
    c2 = palette_hex[2] if len(palette_hex) > 2 else "#6E9C53"
    c3 = palette_hex[3] if len(palette_hex) > 3 else "#F3EBD8"
    return f"""
    <filter id="sbPaperGrain" x="0%" y="0%" width="100%" height="100%">
      <feTurbulence type="fractalNoise" baseFrequency="0.55" numOctaves="3" seed="29" result="noise"/>
      <feColorMatrix type="matrix" values="
        0 0 0 0 0.44
        0 0 0 0 0.34
        0 0 0 0 0.22
        0 0 0 0.055 0" in="noise" result="tinted"/>
      <feComposite in="tinted" in2="SourceGraphic" operator="over"/>
    </filter>
    <filter id="sbSepiaWash">
      <feColorMatrix type="saturate" values="0.58"/>
      <feComponentTransfer>
        <feFuncR type="linear" slope="0.98" intercept="0.03"/>
        <feFuncG type="linear" slope="0.92" intercept="0.02"/>
        <feFuncB type="linear" slope="0.82" intercept="0.00"/>
      </feComponentTransfer>
    </filter>
    <linearGradient id="skyWash_{scene_id}" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="{c0}" stop-opacity="0.34"/>
      <stop offset="55%" stop-color="{c1}" stop-opacity="0.22"/>
      <stop offset="100%" stop-color="{c3}" stop-opacity="0.16"/>
    </linearGradient>
    <linearGradient id="groundWash_{scene_id}" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="{c2}" stop-opacity="0.28"/>
      <stop offset="100%" stop-color="{c1}" stop-opacity="0.18"/>
    </linearGradient>
    <radialGradient id="lanternWash" cx="50%" cy="50%" r="50%">
      <stop offset="0%" stop-color="#FFF5C8" stop-opacity="0.85"/>
      <stop offset="45%" stop-color="#F6C968" stop-opacity="0.42"/>
      <stop offset="100%" stop-color="#F6C968" stop-opacity="0.0"/>
    </radialGradient>
    <radialGradient id="sunWash" cx="50%" cy="50%" r="50%">
      <stop offset="0%" stop-color="#FFE79A" stop-opacity="0.72"/>
      <stop offset="60%" stop-color="#E49558" stop-opacity="0.28"/>
      <stop offset="100%" stop-color="#E49558" stop-opacity="0.0"/>
    </radialGradient>
    <marker id="arrowCam" viewBox="0 0 12 12" refX="10" refY="6" markerWidth="9" markerHeight="9" orient="auto-start-reverse">
      <path d="M 1 2 L 11 6 L 1 10 z" fill="#B84A39"/>
    </marker>
    <marker id="arrowMotion" viewBox="0 0 12 12" refX="10" refY="6" markerWidth="8" markerHeight="8" orient="auto-start-reverse">
      <path d="M 1 2 L 11 6 L 1 10 z" fill="#2E6B73"/>
    </marker>
    <clipPath id="stageClip">
      <rect x="{CANVAS_X}" y="{CANVAS_Y}" width="{CANVAS_W}" height="{CANVAS_H}" rx="4"/>
    </clipPath>
    """


def _arrow_cam(x1: float, y1: float, x2: float, y2: float, label: str = "") -> str:
    parts = [
        f'<line x1="{fmt(x1)}" y1="{fmt(y1)}" x2="{fmt(x2)}" y2="{fmt(y2)}" '
        f'stroke="#B84A39" stroke-width="4.2" stroke-linecap="round" marker-end="url(#arrowCam)" opacity="0.88"/>'
    ]
    if label:
        mx, my = (x1 + x2) * 0.5, (y1 + y2) * 0.5 - 12
        parts.append(
            f'<rect x="{fmt(mx - 62)}" y="{fmt(my - 18)}" width="124" height="24" rx="4" fill="#F9F4E8" fill-opacity="0.88" stroke="#B84A39" stroke-width="1.2"/>'
            f'<text x="{fmt(mx)}" y="{fmt(my - 2)}" text-anchor="middle" font-family="\'Consolas\', monospace" font-size="13" font-weight="bold" fill="#9E3424">{html.escape(label)}</text>'
        )
    return "\n".join(parts)


def _motion_arc(pts: Sequence[Point], label: str = "") -> str:
    d = catmull_rom_path(pts, closed=False, tension=0.5)
    out = [
        f'<path d="{d}" fill="none" stroke="#2E6B73" stroke-width="3.4" stroke-dasharray="10 7" stroke-linecap="round" marker-end="url(#arrowMotion)" opacity="0.86"/>'
    ]
    if label and pts:
        lx, ly = pts[len(pts) // 2]
        ly_off = ly - 58
        out.append(
            f'<rect x="{fmt(lx - 76)}" y="{fmt(ly_off - 18)}" width="152" height="22" rx="4" fill="#F9F4E8" fill-opacity="0.90" stroke="#2E6B73" stroke-width="1.1"/>'
            f'<text x="{fmt(lx)}" y="{fmt(ly_off - 3)}" text-anchor="middle" font-family="\'Consolas\', monospace" font-size="12" font-weight="bold" fill="#23575E">{html.escape(label)}</text>'
        )
    return "\n".join(out)


def _framing_box(x: float, y: float, w: float, h: float, label: str = "", dashed: bool = True) -> str:
    da = ' stroke-dasharray="12 8"' if dashed else ""
    out = [
        f'<rect x="{fmt(x)}" y="{fmt(y)}" width="{fmt(w)}" height="{fmt(h)}" fill="none" stroke="#B84A39" stroke-width="2.4"{da} opacity="0.78"/>'
    ]
    if label:
        out.append(
            f'<text x="{fmt(x + 10)}" y="{fmt(y + 22)}" font-family="\'Consolas\', monospace" font-size="13" font-weight="bold" fill="#9E3424">{html.escape(label)}</text>'
        )
    return "\n".join(out)


def _pencil_hills(y_base: float, amp: float = 55.0, col: str = "#6E5440", fill: str = "#6E9C53", fill_op: float = 0.16) -> str:
    pts: List[Point] = [(CANVAS_X - 20, CANVAS_Y + CANVAS_H + 20), (CANVAS_X - 20, y_base)]
    steps = 10
    for i in range(steps + 1):
        u = i / steps
        x = CANVAS_X - 20 + u * (CANVAS_W + 40)
        y = y_base - amp * math.sin(u * math.pi * 2.2 + 0.5) - amp * 0.4 * math.cos(u * math.pi * 4.1)
        pts.append((x, y))
    pts.append((CANVAS_X + CANVAS_W + 20, CANVAS_Y + CANVAS_H + 20))
    d = catmull_rom_path(pts[1:-1], closed=False)
    poly = f"M {fmt(pts[0][0])},{fmt(pts[0][1])} L {fmt(pts[1][0])},{fmt(pts[1][1])} " + d[d.find("C"):] + f" L {fmt(pts[-1][0])},{fmt(pts[-1][1])} Z"
    return (
        f'<path d="{poly}" fill="{fill}" fill-opacity="{fmt(fill_op)}"/>'
        f'<path d="{d}" fill="none" stroke="{col}" stroke-width="2.2" stroke-linecap="round" opacity="0.72"/>'
    )


def _draw_hive(cx: float, cy: float, scale: float = 1.0) -> str:
    w, h = 120 * scale, 140 * scale
    ink = "#4A3324"
    out = [
        f'<rect x="{fmt(cx - w / 2)}" y="{fmt(cy - h)}" width="{fmt(w)}" height="{fmt(h)}" rx="{fmt(16 * scale)}" fill="#D8A95C" fill-opacity="0.38" stroke="{ink}" stroke-width="2.5"/>',
        f'<path d="M {fmt(cx - w * 0.62)},{fmt(cy - h + 10 * scale)} L {fmt(cx)},{fmt(cy - h - 34 * scale)} L {fmt(cx + w * 0.62)},{fmt(cy - h + 10 * scale)} Z" fill="#8D5B34" fill-opacity="0.45" stroke="{ink}" stroke-width="2.5" stroke-linejoin="round"/>',
    ]
    for k in range(1, 4):
        yy = cy - h + k * (h * 0.24)
        out.append(f'<line x1="{fmt(cx - w / 2 + 6)}" y1="{fmt(yy)}" x2="{fmt(cx + w / 2 - 6)}" y2="{fmt(yy)}" stroke="{ink}" stroke-width="1.6" opacity="0.7"/>')
    out.append(f'<ellipse cx="{fmt(cx)}" cy="{fmt(cy - 28 * scale)}" rx="{fmt(18 * scale)}" ry="{fmt(22 * scale)}" fill="#3A261B" fill-opacity="0.75" stroke="{ink}" stroke-width="1.8"/>')
    return "\n".join(out)


def _draw_lavender_clump(cx: float, cy: float, scale: float = 1.0) -> str:
    parts: List[str] = []
    for dx in (-26, -12, 0, 14, 28):
        tx = cx + dx * scale
        ty = cy - (65 + abs(dx) * 0.3) * scale
        parts.append(f'<path d="M {fmt(cx)},{fmt(cy)} Q {fmt((cx + tx) / 2)},{fmt(cy - 35 * scale)} {fmt(tx)},{fmt(ty)}" fill="none" stroke="#5A7648" stroke-width="2.0"/>')
        parts.append(f'<ellipse cx="{fmt(tx)}" cy="{fmt(ty)}" rx="{fmt(6 * scale)}" ry="{fmt(15 * scale)}" fill="#9274B8" fill-opacity="0.45" stroke="#4A3324" stroke-width="1.3"/>')
    return "\n".join(parts)


def _draw_grass_tufts(y_floor: float, seed: int = 1, color: str = "#5B7D46") -> str:
    parts: List[str] = []
    for i in range(16):
        x = CANVAS_X + 60 + i * 110 + ((seed * 37 + i * 19) % 45)
        h = 34 + ((seed * 13 + i * 29) % 38)
        lean = ((i % 3) - 1) * 14
        parts.append(
            f'<path d="M {fmt(x)},{fmt(y_floor)} Q {fmt(x + lean * 0.5)},{fmt(y_floor - h * 0.6)} {fmt(x + lean)},{fmt(y_floor - h)}" '
            f'fill="none" stroke="{color}" stroke-width="2.2" stroke-linecap="round" opacity="0.65"/>'
        )
    return "\n".join(parts)


def _draw_stars(seed: int = 7) -> str:
    parts: List[str] = []
    for i in range(38):
        sx = CANVAS_X + 40 + ((i * 193 + seed * 47) % (CANVAS_W - 80))
        sy = CANVAS_Y + 25 + ((i * 97 + seed * 31) % 420)
        r = 1.8 + (i % 3) * 1.1
        parts.append(f'<circle cx="{fmt(sx)}" cy="{fmt(sy)}" r="{fmt(r)}" fill="#FFF6D6" opacity="0.82"/>')
        if i % 6 == 0:
            parts.append(f'<path d="M {fmt(sx - 8)},{fmt(sy)} L {fmt(sx + 8)},{fmt(sy)} M {fmt(sx)},{fmt(sy - 8)} L {fmt(sx)},{fmt(sy + 8)}" stroke="#FFF6D6" stroke-width="1.2" opacity="0.7"/>')
    return "\n".join(parts)


def _draw_moon(cx: float, cy: float, r: float = 56.0) -> str:
    return (
        f'<circle cx="{fmt(cx)}" cy="{fmt(cy)}" r="{fmt(r * 1.9)}" fill="url(#lanternWash)" opacity="0.45"/>'
        f'<circle cx="{fmt(cx)}" cy="{fmt(cy)}" r="{fmt(r)}" fill="#FBF3D6" fill-opacity="0.88" stroke="#6E5B45" stroke-width="2.0"/>'
    )


def _scene_bg_layer(scene: Dict[str, Any], shot_id: str, beat_idx: int, beat_count: int) -> str:
    sid = scene["scene_id"]
    pal = scene.get("palette_hex", ["#86B6D9", "#F0C04A", "#6E9C53", "#F3EBD8"])
    is_night = sid in ("S19", "S23") or (sid == "S18" and beat_idx == beat_count - 1)
    parts: List[str] = []

    if is_night:
        parts.append(f'<rect x="{CANVAS_X}" y="{CANVAS_Y}" width="{CANVAS_W}" height="{CANVAS_H}" fill="#222F57" fill-opacity="0.56"/>')
        parts.append(_draw_stars(seed=int(sid[1:]) + beat_idx))
    else:
        parts.append(f'<rect x="{CANVAS_X}" y="{CANVAS_Y}" width="{CANVAS_W}" height="{CANVAS_H}" fill="url(#skyWash_{sid})"/>')

    # Scene-specific storyboard environment sketch
    if sid == "S01":
        parts.append(f'<circle cx="1460" cy="480" r="140" fill="url(#sunWash)"/>')
        parts.append(f'<circle cx="1460" cy="480" r="56" fill="#F6D478" fill-opacity="0.6" stroke="#7A5A3A" stroke-width="1.8"/>')
        parts.append(_pencil_hills(660, 50, fill="#86A4B8", fill_op=0.18))
        parts.append(_pencil_hills(770, 42, fill="#6E9C53", fill_op=0.22))
        if shot_id == "S01_P01":
            # Calligraphy title preview
            op = 0.85 if beat_idx <= 1 else 0.35
            parts.append(
                f'<text x="960" y="340" text-anchor="middle" font-family="Georgia, serif" font-size="68" font-style="italic" '
                f'fill="#3A261B" opacity="{op}">L\'Abeille Voyageuse</text>'
                f'<text x="960" y="390" text-anchor="middle" font-family="Georgia, serif" font-size="24" fill="#6E5240" opacity="{op}">— Film d\'animation 2D traditionnelle —</text>'
            )
            parts.append(_draw_hive(480, 790, 0.7))
            parts.append(_draw_hive(640, 810, 0.65))
        else:
            parts.append(_draw_hive(390, 820, 1.1))
            parts.append(_draw_hive(570, 840, 0.95))
            parts.append(_draw_lavender_clump(280, 880, 1.2))
            parts.append(_draw_lavender_clump(1520, 870, 1.3))

    elif sid == "S02":
        if shot_id in ("S02_P01", "S02_P02"):
            # Warm wooden hive interior + arched window
            parts.append(f'<rect x="{CANVAS_X}" y="{CANVAS_Y}" width="{CANVAS_W}" height="{CANVAS_H}" fill="#D8A95C" fill-opacity="0.18"/>')
            # Arched window
            parts.append('<path d="M 1280,580 L 1280,300 A 150,150 0 0 1 1580,300 L 1580,580 Z" fill="#FBE8A6" fill-opacity="0.52" stroke="#4A3324" stroke-width="3.0"/>')
            parts.append('<line x1="1430" y1="150" x2="1430" y2="580" stroke="#4A3324" stroke-width="2.2"/>')
            parts.append('<line x1="1280" y1="380" x2="1580" y2="380" stroke="#4A3324" stroke-width="2.2"/>')
            # Sunbeams
            parts.append('<polygon points="1280,260 1580,260 1120,940 620,940" fill="#FFE79A" fill-opacity="0.18"/>')
            # Wooden table or bed
            parts.append('<rect x="220" y="720" width="1420" height="44" rx="8" fill="#8C5B35" fill-opacity="0.34" stroke="#4A3324" stroke-width="2.5"/>')
            if shot_id == "S02_P02":
                # Table props: crumpled map + honey pot + basket sketch
                parts.append('<polygon points="440,700 590,685 620,720 420,725" fill="#F1E3C2" stroke="#4A3324" stroke-width="2.0"/>')
                parts.append('<ellipse cx="1280" cy="690" rx="44" ry="38" fill="#E8A82A" fill-opacity="0.55" stroke="#4A3324" stroke-width="2.2"/>')
        else:
            # Exterior wooden door with "À l'aventure !" sign
            parts.append(_pencil_hills(790, 38))
            parts.append('<path d="M 320,860 L 320,380 A 180,180 0 0 1 680,380 L 680,860 Z" fill="#8C5B35" fill-opacity="0.28" stroke="#4A3324" stroke-width="3.2"/>')
            parts.append('<rect x="375" y="270" width="250" height="58" rx="8" fill="#F3EBD8" stroke="#4A3324" stroke-width="2.5"/>')
            parts.append('<text x="500" y="307" text-anchor="middle" font-family="Georgia, serif" font-size="24" font-weight="bold" fill="#3A261B">À l\'aventure !</text>')

    elif sid == "S03":
        parts.append(_pencil_hills(620, 48, fill="#86B6D9", fill_op=0.14))
        parts.append(_pencil_hills(760, 56, fill="#6E9C53", fill_op=0.20))
        if shot_id == "S03_P02":
            # Winding sparkling river
            parts.append('<path d="M 220,940 C 600,820 1120,830 1680,720 L 1820,760 C 1220,900 720,910 380,960 Z" fill="#86B6D9" fill-opacity="0.45" stroke="#426780" stroke-width="2.2"/>')

    elif sid == "S04":
        parts.append(_pencil_hills(760, 35, fill="#6E9C53", fill_op=0.20))
        # Mossy stone fountain & garden arch
        parts.append('<path d="M 200,920 L 200,260 A 260,180 0 0 1 720,260 L 720,920" fill="none" stroke="#5A4636" stroke-width="3.0" stroke-dasharray="10 4" opacity="0.6"/>')
        parts.append('<ellipse cx="1220" cy="790" rx="220" ry="62" fill="#86B6D9" fill-opacity="0.35" stroke="#4A3324" stroke-width="2.6"/>')
        parts.append('<rect x="1185" y="540" width="70" height="220" rx="10" fill="#B6ADA0" fill-opacity="0.45" stroke="#4A3324" stroke-width="2.4"/>')
        parts.append('<ellipse cx="1220" cy="540" rx="115" ry="28" fill="#B6ADA0" fill-opacity="0.5" stroke="#4A3324" stroke-width="2.4"/>')
        parts.append('<path d="M 1130,555 Q 1100,660 1120,770 M 1310,555 Q 1340,660 1320,770" fill="none" stroke="#6DA4C8" stroke-width="2.8" stroke-dasharray="6 5"/>')

    elif sid == "S05":
        parts.append(_pencil_hills(710, 46, fill="#C93E34", fill_op=0.20))
        if shot_id == "S05_P01":
            for i in range(18):
                px = 260 + i * 86 + (i % 3) * 18
                py = 730 + (i % 4) * 32
                parts.append(f'<line x1="{px}" y1="{py + 120}" x2="{px}" y2="{py}" stroke="#496F3C" stroke-width="2.5"/>')
                parts.append(f'<circle cx="{px}" cy="{py}" r="18" fill="#C93E34" fill-opacity="0.55" stroke="#3A261B" stroke-width="1.8"/>')
        elif shot_id == "S05_P03":
            # Giant macro stems to slalom around
            for sx, curve in [(420, -35), (860, 45), (1260, -25), (1580, 30)]:
                parts.append(f'<path d="M {sx},960 Q {sx + curve},540 {sx - curve * 0.6},100" fill="none" stroke="#496F3C" stroke-width="18" opacity="0.45"/>')
                parts.append(f'<path d="M {sx},960 Q {sx + curve},540 {sx - curve * 0.6},100" fill="none" stroke="#2E1E16" stroke-width="2.4" opacity="0.7"/>')

    elif sid in ("S06", "S07", "S08", "S10", "S14", "S16"):
        parts.append(_pencil_hills(740, 36, fill="#6E9C53", fill_op=0.20))
        if sid == "S16" and shot_id == "S16_P02":
            # Watercolor rainbow arc
            for idx, rcol in enumerate(["#D95B50", "#E8A24A", "#F0D264", "#7BB068", "#74A8D2"]):
                parts.append(
                    f'<path d="M 320,860 A {660 - idx * 18},{540 - idx * 18} 0 0 1 {1640 - idx * 18},860" '
                    f'fill="none" stroke="{rcol}" stroke-width="16" opacity="0.34"/>'
                )
        if sid == "S16" and shot_id == "S16_P03":
            parts.append('<circle cx="1560" cy="420" r="130" fill="url(#sunWash)"/>')

    elif sid == "S09":
        parts.append(_pencil_hills(760, 30, fill="#D96C84", fill_op=0.14))
        # Low stone wall + jam jar "Confiture de roses"
        parts.append('<rect x="140" y="740" width="520" height="220" fill="#C4B6A2" fill-opacity="0.38" stroke="#4A3324" stroke-width="2.2"/>')
        parts.append('<rect x="290" y="590" width="120" height="150" rx="16" fill="#C9506B" fill-opacity="0.45" stroke="#4A3324" stroke-width="2.6"/>')
        parts.append('<rect x="302" y="570" width="96" height="24" rx="6" fill="#D8A95C" stroke="#4A3324" stroke-width="2.2"/>')
        parts.append('<rect x="306" y="640" width="88" height="54" rx="4" fill="#F3EBD8" stroke="#4A3324" stroke-width="1.5"/>')
        parts.append('<text x="350" y="664" text-anchor="middle" font-family="Georgia, serif" font-size="13" font-weight="bold" fill="#3A261B">Confiture</text>')
        parts.append('<text x="350" y="682" text-anchor="middle" font-family="Georgia, serif" font-size="13" fill="#3A261B">de roses</text>')

    elif sid == "S11":
        parts.append(_pencil_hills(760, 40, fill="#6E9C53", fill_op=0.22))
        if shot_id == "S11_P02":
            # Watercolor waterfall cliff + mist
            parts.append('<path d="M 1020,160 L 1660,180 L 1740,880 L 960,880 Z" fill="#8D8274" fill-opacity="0.28" stroke="#4A3324" stroke-width="2.4"/>')
            parts.append('<path d="M 1240,175 C 1220,420 1200,640 1160,860 L 1460,860 C 1430,630 1420,420 1410,175 Z" fill="#86B6D9" fill-opacity="0.52" stroke="#4A7394" stroke-width="2.2"/>')
            parts.append('<ellipse cx="1310" cy="850" rx="280" ry="56" fill="#E8F4FA" fill-opacity="0.65" stroke="#5A879C" stroke-width="2.0"/>')

    elif sid == "S12":
        parts.append(_pencil_hills(710, 32, fill="#6E9C53", fill_op=0.22))
        # Red-and-cream checkered picnic cloth + teapot/cups sketch
        parts.append('<polygon points="440,680 1460,680 1640,920 260,920" fill="#F3EBD8" stroke="#4A3324" stroke-width="2.6"/>')
        for r in range(4):
            for c in range(8):
                if (r + c) % 2 == 0:
                    x0 = 460 - r * 42 + c * (120 + r * 10)
                    y0 = 688 + r * 54
                    parts.append(f'<rect x="{x0}" y="{y0}" width="64" height="40" fill="#C94A4A" fill-opacity="0.34"/>')
        # Teapot & cups
        parts.append('<ellipse cx="960" cy="740" rx="46" ry="38" fill="#F3EBD8" stroke="#4A3324" stroke-width="2.4"/>')
        parts.append('<path d="M 1004,734 Q 1036,716 1044,704" fill="none" stroke="#4A3324" stroke-width="4.0" stroke-linecap="round"/>')

    elif sid == "S13":
        parts.append(_pencil_hills(740, 30, fill="#6E9C53", fill_op=0.20))
        parts.append('<path d="M 120,890 Q 740,800 1760,910 L 1760,960 L 120,960 Z" fill="#86B6D9" fill-opacity="0.38" stroke="#4A7394" stroke-width="2.0"/>')

    elif sid == "S15":
        parts.append(_pencil_hills(730, 42, fill="#D8A95C", fill_op=0.18))
        if shot_id == "S15_P03":
            # Soft butterfly meadow horizon
            parts.append('<circle cx="1380" cy="360" r="150" fill="url(#sunWash)"/>')

    elif sid == "S17":
        # Contemplative Sunset
        parts.append('<circle cx="1160" cy="540" r="220" fill="url(#sunWash)"/>')
        parts.append('<circle cx="1160" cy="540" r="78" fill="#E49558" fill-opacity="0.72" stroke="#7A442C" stroke-width="2.0"/>')
        parts.append(_pencil_hills(700, 38, fill="#BA5C5E", fill_op=0.22))
        # Large velvet rose petal foreground perch
        parts.append('<path d="M 380,960 Q 720,660 1120,960 Z" fill="#D96C84" fill-opacity="0.44" stroke="#4A3324" stroke-width="2.8"/>')

    elif sid == "S18":
        parts.append(_pencil_hills(740, 32, fill="#4D547A", fill_op=0.24))
        parts.append('<path d="M 420,960 Q 840,680 1380,960 Z" fill="#B85C74" fill-opacity="0.42" stroke="#3A261B" stroke-width="2.6"/>')

    elif sid == "S19":
        parts.append(_draw_moon(1480, 240, 58))
        parts.append(_pencil_hills(740, 38, fill="#1E2846", fill_op=0.55))
        if shot_id == "S19_P02":
            # Moonlit river reflection + shooting star
            parts.append('<path d="M 260,920 Q 940,790 1760,840 L 1760,950 L 260,950 Z" fill="#4B6699" fill-opacity="0.48"/>')
            parts.append('<line x1="1180" y1="180" x2="880" y2="330" stroke="#FFF6D6" stroke-width="3.2" stroke-linecap="round"/>')
        if shot_id == "S19_P03" and beat_idx == 1:
            # Dream watercolor washes full-canvas (NO flat sticker medallions!)
            parts.append('<rect x="160" y="160" width="1600" height="720" rx="28" fill="#F3EBD8" fill-opacity="0.28" stroke="#F6C968" stroke-width="2.0" stroke-dasharray="14 8"/>')
            parts.append('<text x="960" y="220" text-anchor="middle" font-family="Georgia, serif" font-size="26" font-style="italic" fill="#FFF6D6">Lavis oniriques pleine toile : Tournesols · Muguet · Cerisiers (zéro médaillon plat)</text>')

    elif sid == "S20":
        if shot_id == "S20_P01":
            if beat_idx == 0:
                # Spring cherry blossoms
                parts.append('<rect x="80" y="96" width="1760" height="864" fill="#EAB2C3" fill-opacity="0.20"/>')
                parts.append('<path d="M 180,960 Q 240,540 160,160 M 220,380 Q 480,280 680,240" fill="none" stroke="#5A3A28" stroke-width="14" stroke-linecap="round"/>')
                for px, py in [(420, 260), (620, 220), (880, 340), (1120, 280), (1380, 360), (1540, 260)]:
                    parts.append(f'<circle cx="{px}" cy="{py}" r="18" fill="#E3859F" fill-opacity="0.55" stroke="#5C4030" stroke-width="1.4"/>')
            else:
                # Summer turquoise beach + ice cream on flower
                parts.append('<rect x="80" y="540" width="1760" height="190" fill="#6EC2D2" fill-opacity="0.34"/>')
                parts.append('<rect x="80" y="730" width="1760" height="230" fill="#E8C984" fill-opacity="0.35"/>')
        elif shot_id == "S20_P02":
            # Autumn maple leaves + mushrooms
            parts.append('<rect x="80" y="96" width="1760" height="864" fill="#D98B48" fill-opacity="0.18"/>')
            parts.append(_pencil_hills(770, 36, fill="#B8622E", fill_op=0.22))
            for mx in (420, 510):
                parts.append(f'<rect x="{mx - 14}" y="780" width="28" height="68" fill="#F2E6CB" stroke="#4A3324" stroke-width="2.0"/>')
                parts.append(f'<path d="M {mx - 48},782 A 48,38 0 0 1 {mx + 48},782 Z" fill="#C94A4A" fill-opacity="0.65" stroke="#4A3324" stroke-width="2.2"/>')
        elif shot_id == "S20_P03":
            # Winter snowscape
            parts.append('<rect x="80" y="96" width="1760" height="864" fill="#AEC6DE" fill-opacity="0.28"/>')
            parts.append(_pencil_hills(740, 38, fill="#F4F6F9", fill_op=0.72))
            for sx, sy in [(260, 200), (540, 320), (880, 180), (1240, 280), (1560, 210), (1660, 420)]:
                parts.append(f'<circle cx="{sx}" cy="{sy}" r="8" fill="#FFFFFF" stroke="#8FA8C2" stroke-width="1.2"/>')
        else:
            # S20_P04 Dusk poppy return
            parts.append('<rect x="80" y="96" width="1760" height="864" fill="#E49558" fill-opacity="0.22"/>')
            parts.append(_pencil_hills(740, 40, fill="#C93E34", fill_op=0.20))

    elif sid in ("S21", "S22"):
        parts.append('<circle cx="1440" cy="420" r="160" fill="url(#sunWash)"/>')
        parts.append(_pencil_hills(740, 42, fill="#6E9C53", fill_op=0.22))
        if sid == "S21":
            parts.append(_draw_hive(1420, 820, 1.15))
            parts.append(_draw_hive(1600, 840, 0.95))
        if sid == "S22" and shot_id == "S22_P01":
            # Golden pollen heart trajectory in sunset sky
            heart_pts = [
                (960, 480), (820, 320), (660, 360), (690, 540),
                (960, 700), (1230, 540), (1260, 360), (1100, 320), (960, 480),
            ]
            hd = catmull_rom_path(heart_pts, closed=True)
            parts.append(f'<path d="{hd}" fill="none" stroke="#F2D26B" stroke-width="14" opacity="0.55"/>')
            parts.append(f'<path d="{hd}" fill="none" stroke="#D99A2E" stroke-width="3.2" stroke-dasharray="10 6"/>')

    elif sid == "S23":
        parts.append(_draw_moon(320, 240, 50))
        parts.append(_pencil_hills(790, 34, fill="#1E2846", fill_op=0.55))
        # Parchment credits panel on right side (BD p.15 verbatim + V13 credits)
        parts.append('<rect x="760" y="136" width="1010" height="780" rx="14" fill="#F3EBD8" fill-opacity="0.92" stroke="#8C765A" stroke-width="2.6"/>')
        if beat_idx == 0:
            cred_lines = [
                ("L'ABEILLE VOYAGEUSE", 34, True),
                ("Texte intégral et inédit", 22, False),
                ("Illustrations de Jérémy V.", 22, False),
                ("Couverture de P. SWILLE.V", 22, False),
                ("IA · Anjou Édition Pour Les Nuls", 20, False),
                ("Dépôt légal : 6 juillet 2020", 20, False),
                ("— Générique Officiel Verbatim (BD p. 15) —", 18, True),
            ]
        elif beat_idx == 1:
            cred_lines = [
                ("RECONSTRUCTION V13 — ANIMATION 2D TRADITIONNELLE", 24, True),
                ("Direction artistique & décors gouache/aquarelle : Équipe V13", 20, False),
                ("Animation traditionnelle cel (1s / 2s / 3s) : Moteur V13", 20, False),
                ("Voix françaises métropolitaines & bruitages : Casting V13", 20, False),
                ("Musiques approuvées : Opening OST · Prairie · Ending OST", 20, False),
                ("Format Master : 1920×1080 · 30 FPS CFR · EBU R128 -16 LUFS", 18, False),
            ]
        else:
            cred_lines = [
                ("FIN DU FILM", 34, True),
                ("Merci d'avoir voyagé avec Lili !", 24, False),
                ("Fermeture douce sur la prairie étoilée", 20, False),
                ("Extinction musicale naturelle (Ending OST 84 BPM)", 18, False),
            ]
        for idx, (txt, fs, bold) in enumerate(cred_lines):
            fw = "bold" if bold else "normal"
            parts.append(
                f'<text x="1265" y="{255 + idx * 78}" text-anchor="middle" font-family="Georgia, serif" '
                f'font-size="{fs}" font-weight="{fw}" fill="#2E1E16">{html.escape(txt)}</text>'
            )

    parts.append(_draw_grass_tufts(CANVAS_Y + CANVAS_H - 12, seed=int(sid[1:]) * 3 + beat_idx, color="#4E6B3C" if not is_night else "#2C3B5C"))
    return "\n".join(parts)


def _cast_and_staging(scene: Dict[str, Any], shot: Dict[str, Any], beat_idx: int, beat_count: int) -> Tuple[List[str], List[str]]:
    """Return (character_svgs, staging_arrows_and_framing_svgs) for a specific shot & beat."""
    sid = scene["scene_id"]
    shid = shot["shot_id"]
    chars: List[str] = []
    staging: List[str] = []

    def lili(x: float, y: float, scale: float = 0.55, facing: str = "three_quarter_r", pose: str = "default", expr: str = "joie") -> None:
        w, h = 520 * scale, 560 * scale
        svg = render_lili_svg(uid=f"{shid}_b{beat_idx}_lili", facing=facing, pose=pose, expression=expr, width=520, height=560)
        chars.append(_embed_svg(svg, x - w / 2, y - h / 2, w, h, filter_attr="url(#sbSepiaWash)"))

    def poppy(x: float, y: float, scale: float = 0.85, tag: str = "p1") -> None:
        w, h = 440 * scale, 560 * scale
        svg = render_coquelicot_svg(uid=f"{shid}_b{beat_idx}_{tag}", width=440, height=560)
        chars.append(_embed_svg(svg, x - w / 2, y - h / 2, w, h, filter_attr="url(#sbSepiaWash)"))

    def tulip(x: float, y: float, variant: int, scale: float = 0.78) -> None:
        w, h = 340 * scale, 520 * scale
        svg = render_tulipe_svg(variant=variant, uid=f"{shid}_b{beat_idx}_t{variant}", width=340, height=520)
        chars.append(_embed_svg(svg, x - w / 2, y - h / 2, w, h, filter_attr="url(#sbSepiaWash)"))

    def daisy(x: float, y: float, variant: int, state: str = "normal", scale: float = 0.75) -> None:
        w, h = 340 * scale, 480 * scale
        svg = render_marguerite_svg(variant=variant, state=state, uid=f"{shid}_b{beat_idx}_d{variant}", width=340, height=480)
        chars.append(_embed_svg(svg, x - w / 2, y - h / 2, w, h, filter_attr="url(#sbSepiaWash)"))

    def friend_bee(x: float, y: float, scale: float = 0.45, tag: str = "ab") -> None:
        w, h = 340 * scale, 340 * scale
        svg = render_abeille_amie_svg(uid=f"{shid}_b{beat_idx}_{tag}", width=340, height=340)
        chars.append(_embed_svg(svg, x - w / 2, y - h / 2, w, h, filter_attr="url(#sbSepiaWash)"))

    def butterfly(x: float, y: float, kind: str = "orange", state: str = "smiling", scale: float = 0.45, tag: str = "bf") -> None:
        w, h = 340 * scale, 320 * scale
        svg = render_papillon_svg(kind=kind, state=state, uid=f"{shid}_b{beat_idx}_{tag}", width=340, height=320)
        chars.append(_embed_svg(svg, x - w / 2, y - h / 2, w, h, filter_attr="url(#sbSepiaWash)"))

    # Rule-of-thirds light pencil grid on every storyboard
    for gx in (CANVAS_X + CANVAS_W / 3, CANVAS_X + 2 * CANVAS_W / 3):
        staging.append(f'<line x1="{fmt(gx)}" y1="{CANVAS_Y}" x2="{fmt(gx)}" y2="{CANVAS_Y + CANVAS_H}" stroke="#8C765A" stroke-width="1.0" stroke-dasharray="6 8" opacity="0.35"/>')
    for gy in (CANVAS_Y + CANVAS_H / 3, CANVAS_Y + 2 * CANVAS_H / 3):
        staging.append(f'<line x1="{CANVAS_X}" y1="{fmt(gy)}" x2="{CANVAS_X + CANVAS_W}" y2="{fmt(gy)}" stroke="#8C765A" stroke-width="1.0" stroke-dasharray="6 8" opacity="0.35"/>')

    # Per-shot staging beats
    if shid == "S01_P01":
        staging.append(_arrow_cam(960, 210, 960, 420, "CRANE DOWN"))
        friend_bee(540, 620, 0.28, "hb1")
        friend_bee(660, 560, 0.24, "hb2")
        if beat_idx >= 1:
            lx = 1120 + beat_idx * 180
            lili(lx, 460 - beat_idx * 30, 0.32, "three_quarter_r", "fly_mid")
            staging.append(_motion_arc([(980, 520), (1180, 450), (1440, 410)], "ENTRÉE VOL"))
    elif shid == "S01_P02":
        staging.append(_arrow_cam(340, 175, 1520, 175, "PAN G → D"))
        friend_bee(500, 580, 0.34, "hb1")
        friend_bee(760, 490, 0.42, "ab1")
        butterfly(1320, 520, "orange", "smiling", 0.46, "bf1")
        lx = 920 + beat_idx * 140
        lili(lx, 620 - beat_idx * 25, 0.56, "three_quarter_r", ["fly_up", "fly_mid", "fly_down"][beat_idx % 3])
        staging.append(_motion_arc([(840, 630), (1040, 580), (1260, 610)], "BUTINAGE"))
    elif shid == "S01_P03":
        staging.append(_framing_box(520, 240, 880, 540, "PUSH-IN FIN DE PLAN"))
        friend_bee(1140, 620, 0.42, "ab")
        if beat_idx < 2:
            lili(820, 640, 0.68, "back", "rest_sit")
        else:
            lili(840, 640, 0.70, "three_quarter_r", "default", "emerveillement")
        staging.append(_arrow_cam(820, 480, 1340, 430, "REGARD HORIZON"))

    elif shid == "S02_P01":
        if beat_idx == 0:
            lili(580, 650, 0.64, "three_quarter_r", "sleep", "serenite")
            staging.append(_arrow_cam(1280, 320, 740, 580, "TRAVELLING DOUX"))
        elif beat_idx == 1:
            lili(660, 600, 0.68, "three_quarter_r", "fly_up", "joie")
            staging.append(_motion_arc([(580, 650), (640, 570), (740, 540)], "ÉTIREMENT"))
        else:
            lili(1160, 530, 0.68, "three_quarter_r", "default", "emerveillement")
            staging.append(_arrow_cam(1160, 480, 1420, 400, "SOLEIL MATIN"))
    elif shid == "S02_P02":
        pose = ["default", "read_map", "honey_pot"][beat_idx % 3]
        lili(960, 560, 0.72, "front", pose, "joie")
        staging.append(_arrow_cam(460, 650, 920, 560, "PAN TABLE → LILI"))
    elif shid == "S02_P03":
        friend_bee(420, 680, 0.45, "ab")
        if beat_idx == 0:
            lili(620, 660, 0.60, "three_quarter_r", "landing_contact", "joie")
            staging.append(_motion_arc([(620, 680), (780, 640), (1080, 460)], "IMPULSION"))
        elif beat_idx == 1:
            lili(920, 540, 0.58, "three_quarter_r", "fly_up", "joie")
        else:
            lili(1380, 370, 0.52, "three_quarter_r", "fly_mid", "joie")
            staging.append(_arrow_cam(880, 220, 1480, 220, "ENVOL G → D"))

    elif shid == "S03_P01":
        lx = 520 + beat_idx * 780
        ly = 520 - beat_idx * 110
        lili(lx, ly, 0.50, "profile_r", ["fly_up", "fly_down"][beat_idx % 2], "joie")
        staging.append(_motion_arc([(320, 560), (780, 440), (1200, 500), (1580, 370)], "VOL SINUSOÏDAL"))
        staging.append(_arrow_cam(420, 180, 1480, 180, "TRAVELLING G → D"))
    elif shid == "S03_P02":
        bird = render_oiseau_bleu_svg(uid=f"{shid}_b{beat_idx}_bird", width=340, height=340)
        chars.append(_embed_svg(bird, 1180 - beat_idx * 80, 380, 220, 220, filter_attr="url(#sbSepiaWash)"))
        pts = [(480, 320), (880, 660), (1440, 420)]
        lx, ly = pts[beat_idx % 3]
        lili(lx, ly, 0.52, "three_quarter_r", "fly_mid", "emerveillement")
        staging.append(_motion_arc(pts, "VIRAGE RIVIÈRE"))
    elif shid == "S03_P03":
        lili(740 + beat_idx * 420, 540 - beat_idx * 90, 0.62 + beat_idx * 0.12, "three_quarter_r", "fly_up", "joie")
        staging.append(_framing_box(420, 210, 1080, 620, "PULL-BACK CRÊTE"))

    elif shid == "S04_P01":
        lili(580 + beat_idx * 340, 560 - beat_idx * 40, 0.56, "three_quarter_r", "fly_mid", "emerveillement")
        staging.append(_arrow_cam(460, 200, 960, 360, "PUSH-IN FONTAINE"))
    elif shid == "S04_P02":
        bx = 1080 + beat_idx * 90
        butterfly(bx, 420 + (beat_idx % 2) * 80, "orange", "smiling", 0.55, "bf")
        if beat_idx < 2:
            lili(720 + beat_idx * 160, 520, 0.60, "three_quarter_r", "fly_up", "joie")
            staging.append(_motion_arc([(640, 560), (920, 380), (1180, 460)], "JEU AÉRIEN"))
        else:
            lili(980, 500, 0.66, "three_quarter_r", "default", "surprise")
            staging.append(_arrow_cam(980, 480, 1520, 440, "PARFUM LOINTAIN"))

    elif shid == "S05_P01":
        if beat_idx == 0:
            lili(480, 540, 0.54, "three_quarter_r", "fly_mid", "joie")
        else:
            lili(780, 480, 0.58, "three_quarter_r", "landing_brake", "surprise")
            staging.append(_arrow_cam(900, 480, 1460, 480, "RÉVÉLATION COQUELICOTS"))
    elif shid == "S05_P02":
        lili(960, 540, 0.96, "three_quarter_r", "default", "emerveillement" if beat_idx == 0 else "surprise")
        staging.append(_framing_box(580, 180, 760, 680, "MACRO PUSH-IN"))
    elif shid == "S05_P03":
        pts = [(460, 520), (880, 620), (1380, 440)]
        lx, ly = pts[beat_idx % 3]
        lili(lx, ly, 0.54, "three_quarter_r", ["fly_up", "fly_mid", "fly_down"][beat_idx % 3], "joie")
        staging.append(_motion_arc([(340, 500), (660, 640), (1080, 400), (1540, 520)], "SLALOM TIGES"))

    elif shid == "S06_P01":
        poppy(1260, 650, 1.05, "p1")
        poppy(1520, 690, 0.85, "p2")
        poses = [("fly_down", 640, 340), ("landing_brake", 940, 420), ("landing_contact", 1120, 480)]
        p_name, lx, ly = poses[beat_idx % 3]
        lili(lx, ly, 0.62, "three_quarter_r", p_name, "joie")
        staging.append(_motion_arc([(580, 320), (920, 410), (1120, 490)], "FREINAGE + FLEXION"))
    elif shid == "S06_P02":
        poppy(1220, 630, 1.05, "p1")
        poppy(1500, 670, 0.92, "p2")
        lili(740, 580, 0.66, "three_quarter_r", "rest_sit", "joie")
        staging.append(_framing_box(360, 220, 1240, 680, "RÈGLE DES 180° (LILI G / FLEURS D)", dashed=False))
    elif shid == "S06_P03":
        poppy(1180, 640, 1.05, "p1")
        if beat_idx == 0:
            lili(1080, 500, 0.62, "three_quarter_r", "basket_forage", "joie")
        elif beat_idx == 1:
            lili(920, 510, 0.62, "three_quarter_r", "basket_hold", "emerveillement")
        else:
            lili(620, 360, 0.56, "three_quarter_l", "fly_up", "joie")
            staging.append(_motion_arc([(1060, 500), (840, 420), (540, 320)], "REDÉCOLLAGE + REBOND"))

    elif shid == "S07_P01":
        tulip(1040, 620, 1, 0.95)
        tulip(1290, 640, 2, 0.88)
        tulip(1520, 660, 3, 0.80)
        lili(580, 600, 0.66, "three_quarter_r", "rest_sit", "joie")
        active_x = [1040, 1290, 1520][beat_idx % 3]
        staging.append(_framing_box(active_x - 140, 310, 280, 560, f"TULIPE {beat_idx + 1}"))
    elif shid == "S07_P02":
        lili(960, 550 - beat_idx * 25, 0.88, "front", "default", "fou_rire")
        staging.append(_arrow_cam(960, 340, 960, 220, "FOU RIRE / RECUL"))

    elif shid == "S08_P01":
        daisy(1180, 640, 1, "shy", 0.95)
        daisy(1440, 660, 2, "shy", 0.88)
        lili(680 + beat_idx * 120, 590, 0.64, "three_quarter_r", "default", "serenite")
        staging.append(_arrow_cam(540, 230, 920, 230, "APPROCHE DOUCE"))
    elif shid == "S08_P02":
        daisy(1160, 640, 1, "blush", 0.96)
        daisy(1430, 655, 2, "blush", 0.90)
        lili(740, 590, 0.64, "three_quarter_r", "default", "joie")

    elif shid == "S09_P01":
        roses = render_roses_svg(uid=f"{shid}_b{beat_idx}_roses", width=460, height=520)
        chars.append(_embed_svg(roses, 1080, 330, 480, 540, filter_attr="url(#sbSepiaWash)"))
        lili(720 + beat_idx * 140, 560, 0.62, "three_quarter_r", "fly_mid", "emerveillement")
        staging.append(_arrow_cam(360, 190, 1180, 190, "PAN POT → ROSES"))
    elif shid == "S09_P02":
        roses = render_roses_svg(uid=f"{shid}_b{beat_idx}_roses", width=460, height=520)
        chars.append(_embed_svg(roses, 1120, 300, 520, 580, filter_attr="url(#sbSepiaWash)"))
        exprs = ["emerveillement", "serenite", "joie"]
        lili(840 + beat_idx * 35, 530, 0.78, "three_quarter_r", "default", exprs[beat_idx % 3])
        staging.append(_framing_box(540, 200, 920, 640, "SILENCE OLFACTIF (MA) · PUSH-IN"))

    elif shid == "S10_P01":
        sf = render_vieux_tournesol_svg(uid=f"{shid}_b{beat_idx}_sf", width=540, height=680)
        chars.append(_embed_svg(sf, 960, 160, 660, 820, filter_attr="url(#sbSepiaWash)"))
        lili(640, 720, 0.42, "three_quarter_r", "default", "emerveillement")
        staging.append(_arrow_cam(640, 760, 1180, 260, "TILT UP GÉANT"))
    elif shid == "S10_P02":
        sf = render_vieux_tournesol_svg(uid=f"{shid}_b{beat_idx}_sf", width=540, height=680)
        chars.append(_embed_svg(sf, 680, 120, 720, 900, filter_attr="url(#sbSepiaWash)"))
    elif shid == "S10_P03":
        lili(960, 540, 0.88, "three_quarter_r", "default", "emerveillement")
        staging.append(_framing_box(640, 210, 640, 640, "CONTRECHAMP ÉCOUTE"))
    elif shid == "S10_P04":
        sf = render_vieux_tournesol_svg(uid=f"{shid}_b{beat_idx}_sf", width=540, height=680)
        chars.append(_embed_svg(sf, 1020 - beat_idx * 40, 180, 620, 780, filter_attr="url(#sbSepiaWash)"))
        lili(640 + beat_idx * 25, 650, 0.56, "three_quarter_r", "default", "serenite")
        staging.append(_framing_box(340 - beat_idx * 70, 140, 1240 + beat_idx * 140, 760, "PULL-BACK LUMIÈRE D'OR"))

    elif shid == "S11_P01":
        lili(760 + beat_idx * 220, 540, 0.68, "three_quarter_r", "read_map", "emerveillement")
        staging.append(_arrow_cam(580, 210, 1340, 210, "VOL + CARTE"))
    elif shid == "S11_P02":
        lili(520, 680, 0.64, "back", "read_map")
        staging.append(_arrow_cam(1310, 760, 1310, 240, "TILT UP CASCADE"))

    elif shid == "S12_P01":
        chars.append(_embed_svg(render_lapin_svg(uid=f"{shid}_b{beat_idx}_lap", width=380, height=460), 480, 420, 300, 360, filter_attr="url(#sbSepiaWash)"))
        chars.append(_embed_svg(render_poussin_svg(uid=f"{shid}_b{beat_idx}_chk", width=320, height=320), 1140, 540, 200, 200, filter_attr="url(#sbSepiaWash)"))
        chars.append(_embed_svg(render_oiseau_bleu_svg(uid=f"{shid}_b{beat_idx}_brd", width=340, height=340), 1320, 460, 230, 230, filter_attr="url(#sbSepiaWash)"))
        chars.append(_embed_svg(render_coccinelle_svg(uid=f"{shid}_b{beat_idx}_lbg", width=260, height=260), 820, 720, 110, 110, filter_attr="url(#sbSepiaWash)"))
        lili(880, 470 + beat_idx * 45, 0.56, "front", "landing_contact" if beat_idx > 0 else "fly_mid", "joie")
        staging.append(_arrow_cam(380, 185, 1460, 185, "TRAVELLING NAPPE"))
    elif shid == "S12_P02":
        chars.append(_embed_svg(render_lapin_svg(uid=f"{shid}_b{beat_idx}_lap", width=380, height=460), 540, 410, 310, 370, filter_attr="url(#sbSepiaWash)"))
        chars.append(_embed_svg(render_poussin_svg(uid=f"{shid}_b{beat_idx}_chk", width=320, height=320), 1120, 540, 210, 210, filter_attr="url(#sbSepiaWash)"))
        chars.append(_embed_svg(render_oiseau_bleu_svg(uid=f"{shid}_b{beat_idx}_brd", width=340, height=340), 1340, 490, 220, 220, filter_attr="url(#sbSepiaWash)"))
        chars.append(_embed_svg(render_coccinelle_svg(uid=f"{shid}_b{beat_idx}_lbg", width=260, height=260), 920, 690, 110, 110, filter_attr="url(#sbSepiaWash)"))
        lili(820, 540, 0.58, "three_quarter_r", "honey_pot", "fou_rire")
    elif shid == "S12_P03":
        chars.append(_embed_svg(render_lapin_svg(uid=f"{shid}_b{beat_idx}_lap", width=380, height=460), 460, 460, 280, 340, filter_attr="url(#sbSepiaWash)"))
        chars.append(_embed_svg(render_poussin_svg(uid=f"{shid}_b{beat_idx}_chk", width=320, height=320), 760, 580, 180, 180, filter_attr="url(#sbSepiaWash)"))
        chars.append(_embed_svg(render_oiseau_bleu_svg(uid=f"{shid}_b{beat_idx}_brd", width=340, height=340), 940, 540, 200, 200, filter_attr="url(#sbSepiaWash)"))
        chars.append(_embed_svg(render_coccinelle_svg(uid=f"{shid}_b{beat_idx}_lbg", width=260, height=260), 660, 720, 100, 100, filter_attr="url(#sbSepiaWash)"))
        lili(1160 + beat_idx * 220, 460 - beat_idx * 60, 0.52, "three_quarter_r", "fly_up", "joie")
        staging.append(_motion_arc([(1080, 500), (1320, 410), (1560, 340)], "REPRISE VOL"))

    elif shid == "S13_P01":
        frf = render_fleur_rose_fatiguee_svg(state="wilted", uid=f"{shid}_b{beat_idx}_frf", width=340, height=480)
        chars.append(_embed_svg(frf, 1140, 380, 380, 520, filter_attr="url(#sbSepiaWash)"))
        lili(680 + beat_idx * 120, 520 + beat_idx * 40, 0.62, "three_quarter_r", "fly_mid", "inquietude")
    elif shid == "S13_P02":
        frf = render_fleur_rose_fatiguee_svg(state="wilted", uid=f"{shid}_b{beat_idx}_frf", width=340, height=480)
        chars.append(_embed_svg(frf, 1160, 380, 380, 520, filter_attr="url(#sbSepiaWash)"))
        pose = ["basket_hold", "basket_forage", "basket_pour"][beat_idx % 3]
        lili(840, 490, 0.66, "three_quarter_r", pose, "inquietude" if beat_idx < 2 else "serenite")
        if beat_idx == 2:
            staging.append(_motion_arc([(960, 540), (1120, 560), (1260, 620)], "DON POLLEN"))
    elif shid == "S13_P03":
        st = ["wilted", "mid", "bloomed"][beat_idx % 3]
        frf = render_fleur_rose_fatiguee_svg(state=st, uid=f"{shid}_b{beat_idx}_frf", width=340, height=480)
        chars.append(_embed_svg(frf, 1120, 350 - beat_idx * 15, 400, 550, filter_attr="url(#sbSepiaWash)"))
        lili(740 - beat_idx * 40, 480, 0.64, "three_quarter_r", "basket_hold", "emerveillement" if beat_idx > 0 else "serenite")
        staging.append(_arrow_cam(1510, 680, 1510, 380, f"REDRESSEMENT ({st.upper()})"))

    elif shid == "S14_P01":
        frf = render_fleur_rose_fatiguee_svg(state="bloomed", uid=f"{shid}_b{beat_idx}_frf", width=340, height=480)
        chars.append(_embed_svg(frf, 440, 440, 320, 450, filter_attr="url(#sbSepiaWash)"))
        daisy(1260, 640, 1, "wilted" if beat_idx == 0 else "normal", 0.96)
        lili(920, 480, 0.62, "three_quarter_r", "basket_pour" if beat_idx == 1 else "fly_mid", "joie")
    elif shid == "S14_P02":
        daisy(520, 680, 1, "normal", 0.72)
        daisy(860, 670, 2, "normal", 0.76)
        poppy(1240, 670, 0.78, "p1")
        tulip(1520, 680, 1, 0.72)
        lili(960, 390, 0.56, "front", "fly_up", "joie")
        staging.append(_framing_box(280, 180, 1360, 720, "PULL-BACK PRAIRIE SAUVÉE"))

    elif shid == "S15_P01":
        butterfly(1220, 560, "violet", "crying", 0.68, "pv")
        lili(760 + beat_idx * 90, 560, 0.62, "three_quarter_r", "rest_sit", "tristesse" if beat_idx == 0 else "serenite")
    elif shid == "S15_P02":
        butterfly(680, 520, "violet", "crying", 0.62, "pv")
        lili(1120, 460, 0.62, "three_quarter_l", "fly_mid", "joie")
        staging.append(_motion_arc([(660, 540), (940, 490), (1260, 420)], "VOL GUIDÉ"))
    elif shid == "S15_P03":
        butterfly(1040, 500, "violet", "smiling", 0.68, "pv")
        butterfly(1380, 360, "pastel_blue", "smiling", 0.44, "m1")
        butterfly(1540, 480, "pastel_pink", "smiling", 0.44, "m2")
        butterfly(1340, 600, "pastel_yellow", "smiling", 0.40, "m3")
        lili(620, 520, 0.60, "three_quarter_r", "fly_up", "joie")

    elif shid == "S16_P01":
        poppy(1120, 630, 1.05, "p1")
        chars.append(_embed_svg(render_coccinelle_svg(uid=f"{shid}_b{beat_idx}_lbg", width=260, height=260), 1480, 660, 110, 110, filter_attr="url(#sbSepiaWash)"))
        lili(960, 480, 0.64, "three_quarter_r", "rest_sit", "serenite")
    elif shid == "S16_P02":
        poppy(1260, 650, 0.96, "p1")
        lili(840 + beat_idx * 140, 460 + beat_idx * 30, 0.60, "front", "fly_mid" if beat_idx == 0 else "rest_sit", "joie")
    elif shid == "S16_P03":
        lili(820 + beat_idx * 380, 480 - beat_idx * 80, 0.54, "three_quarter_r", "fly_up", "serenite")
        staging.append(_motion_arc([(640, 520), (1040, 420), (1440, 340)], "VERS LE SOIR"))

    elif shid == "S17_P01":
        lili(760, 720, 0.72, "back", "rest_sit")
        staging.append(_framing_box(320, 180, 1280, 720, "FIXE CONTEMPLATIF (MA 4.5s SILENCE)", dashed=False))
    elif shid == "S17_P02":
        lili(840, 680, 0.74, "three_quarter_r", "honey_pot", "serenite" if beat_idx > 0 else "joie")
        staging.append(_framing_box(500, 260, 820, 600, "PUSH-IN TRÈS LENT"))

    elif shid == "S18_P01":
        pose = ["rest_sit", "sleep", "sleep"][beat_idx % 3]
        lili(860, 710, 0.72, "three_quarter_r", pose, "serenite")
    elif shid == "S18_P02":
        lili(880, 730, 0.68 - beat_idx * 0.06, "three_quarter_r", "sleep", "serenite")
        staging.append(_framing_box(420, 220, 1080, 660, "PULL-BACK NUIT DOUCE"))

    elif shid == "S19_P01":
        lili(820, 690, 0.68, "three_quarter_r", "sleep" if beat_idx == 0 else "default", "emerveillement" if beat_idx > 0 else "serenite")
        # Firefly loop
        fx, fy = 1140 - beat_idx * 160, 520 - beat_idx * 40
        chars.append(f'<circle cx="{fx}" cy="{fy}" r="28" fill="url(#lanternWash)"/>')
        chars.append(f'<circle cx="{fx}" cy="{fy}" r="6" fill="#FFF8CC"/>')
        staging.append(_motion_arc([(1220, 540), (1060, 440), (920, 490)], "LUCIOLE"))
    elif shid == "S19_P02":
        # Physical lantern light cone!
        chars.append('<circle cx="980" cy="540" r="240" fill="url(#lanternWash)"/>')
        facing = "three_quarter_r" if beat_idx == 0 else ("back" if beat_idx == 1 else "three_quarter_r")
        lili(860, 560, 0.70, facing, "hold_lantern", "emerveillement")
        staging.append(_framing_box(440, 200, 1040, 680, "LUMIÈRE PHYSIQUE LANTERNE (0 SURIMPRESSION)"))
    elif shid == "S19_P03":
        if beat_idx == 0:
            lili(740, 580, 0.68, "three_quarter_r", "hold_lantern", "serenite")
        elif beat_idx == 1:
            chars.append('<circle cx="1180" cy="520" r="190" fill="url(#lanternWash)" opacity="0.6"/>')
            lili(620, 620, 0.56, "three_quarter_r", "read_map", "emerveillement")
        else:
            chars.append('<circle cx="1160" cy="480" r="220" fill="url(#lanternWash)"/>')
            lili(1080, 470, 0.62, "three_quarter_r", "hold_lantern", "joie")
            staging.append(_motion_arc([(640, 560), (960, 480), (1380, 400)], "ENVOL NOCTURNE"))

    elif shid == "S20_P01":
        if beat_idx == 0:
            lili(720, 520, 0.64, "three_quarter_r", "fly_up", "joie")
            staging.append(_arrow_cam(480, 200, 1280, 200, "PRINTEMPS : CERISIERS"))
        else:
            lili(960, 580, 0.66, "three_quarter_r", "honey_pot", "joie")
            staging.append(_arrow_cam(480, 200, 1280, 200, "ÉTÉ : PLAGE"))
    elif shid == "S20_P02":
        chars.append(_embed_svg(render_ecureuil_svg(uid=f"{shid}_b{beat_idx}_sq", width=380, height=440), 1160, 440, 340, 400, filter_attr="url(#sbSepiaWash)"))
        lili(740, 540, 0.62, "three_quarter_r", "default", "joie")
    elif shid == "S20_P03":
        chars.append(_embed_svg(render_snowman_svg(uid=f"{shid}_b{beat_idx}_snw", width=380, height=520), 1140, 340, 400, 550, filter_attr="url(#sbSepiaWash)"))
        lili(760, 540, 0.64, "front", "winter_bonnet", "fou_rire")
        staging.append(_framing_box(540, 220, 440, 520, "BONNET BLEU HIVER ONLY"))
    elif shid == "S20_P04":
        poppy(540, 680, 0.85, "p1")
        poppy(1440, 670, 0.88, "p2")
        lili(780 + beat_idx * 420, 490, 0.60, "three_quarter_r", "fly_mid", "serenite")
        staging.append(_motion_arc([(640, 500), (980, 460), (1380, 490)], "CHAPEAU PAILLE RESTAURÉ"))

    elif shid == "S21_P01":
        friend_bee(1160, 580, 0.46, "ab")
        friend_bee(1320, 460, 0.36, "hb1")
        lili(580 + beat_idx * 300, 460 + beat_idx * 60, 0.58, "three_quarter_r", "fly_mid", "joie")
        staging.append(_arrow_cam(440, 200, 1180, 380, "RETOUR RUCHE"))
    elif shid == "S21_P02":
        friend_bee(1120, 580, 0.52, "ab")
        friend_bee(1360, 520, 0.38, "hb1")
        friend_bee(1480, 620, 0.36, "hb2")
        lili(780, 560, 0.66, "three_quarter_r", "read_map" if beat_idx >= 1 else "default", "joie")

    elif shid == "S22_P01":
        butterfly(520, 620, "orange", "smiling", 0.48, "bo")
        butterfly(1420, 600, "violet", "smiling", 0.52, "bv")
        pts = [(960, 480), (1240, 360), (960, 680)]
        lx, ly = pts[beat_idx % 3]
        lili(lx, ly, 0.54, "three_quarter_r", "fly_up", "joie")
        staging.append(_framing_box(360, 180, 1200, 680, "PULL-BACK CŒUR POLLEN"))
    elif shid == "S22_P02":
        facing = "front" if beat_idx < 2 else "back"
        lili(960, 540 - beat_idx * 35, 0.78 - beat_idx * 0.12, facing, "default" if beat_idx < 2 else "fly_mid", "joie")
        if beat_idx == 2:
            staging.append(_motion_arc([(960, 520), (1080, 430), (1280, 340)], "ENVOL FINAL"))

    elif shid == "S23_P01":
        lili(410, 560, 0.74, "three_quarter_r", "default", "joie" if beat_idx < 2 else "serenite")
        staging.append(_arrow_cam(1715, 780, 1715, 220, "SCROLL CRÉDITS"))

    return chars, staging


def render_storyboard_panel_svg(
    scene: Dict[str, Any],
    shot: Dict[str, Any],
    beat_idx: int,
    beat_count: int,
    shot_timing: Dict[str, Any],
    dialogue_preview: str,
) -> str:
    sid = scene["scene_id"]
    shid = shot["shot_id"]
    pal = scene.get("palette_hex", ["#86B6D9", "#F0C04A", "#6E9C53", "#F3EBD8"])
    defs = [_wash_defs(sid, pal)]

    bg_paper = (
        f'<rect x="0" y="0" width="{W}" height="{H}" fill="#F3EBD8"/>'
        f'<rect x="0" y="0" width="{W}" height="{H}" fill="#F3EBD8" filter="url(#sbPaperGrain)" opacity="0.92"/>'
    )
    scene_bg = _scene_bg_layer(scene, shid, beat_idx, beat_count)
    chars, staging = _cast_and_staging(scene, shot, beat_idx, beat_count)

    # Top Slate Bar
    t0 = shot_timing["start_s"]
    t1 = shot_timing["end_s"]
    dur = shot_timing["duration_s"]
    fc = shot_timing["frame_count"]
    header_txt = f"{sid} · {scene['title']}  |  {shid} — {shot['title']}"
    time_txt = f"BEAT {beat_idx + 1}/{beat_count}  |  {t0:06.2f}s → {t1:06.2f}s  ({dur:.2f}s / {fc}f @30fps)"
    cam_note = f"CADRAGE: {shot['framing']['scale']} ({shot['framing']['focal_mm']}mm)  |  CAMÉRA: {shot['camera_movement'][:78]}"
    cadence_note = f"CADENCE: {shot['cadence']}"

    slate = f"""
    <g>
      <rect x="24" y="18" width="{W - 48}" height="{H - 36}" rx="6" fill="none" stroke="#8C765A" stroke-width="2.0"/>
      <rect x="{CANVAS_X}" y="26" width="{CANVAS_W}" height="60" rx="6" fill="#E8DEC7" stroke="#5C4030" stroke-width="1.6"/>
      <text x="{CANVAS_X + 20}" y="53" font-family="Georgia, serif" font-size="22" font-weight="bold" fill="#2E1E16">{html.escape(header_txt[:88])}</text>
      <text x="{CANVAS_X + 20}" y="76" font-family="'Segoe UI', Arial, sans-serif" font-size="14" fill="#5C4030">{html.escape(cam_note)}  ·  {html.escape(cadence_note)}</text>
      <rect x="{CANVAS_X + CANVAS_W - 470}" y="35" width="454" height="42" rx="6" fill="#F9F4E8" stroke="#4A3324" stroke-width="1.3"/>
      <text x="{CANVAS_X + CANVAS_W - 243}" y="61" text-anchor="middle" font-family="'Consolas', monospace" font-size="15.5" font-weight="bold" fill="#2E1E16">{html.escape(time_txt)}</text>

      <rect x="{CANVAS_X}" y="{CANVAS_Y}" width="{CANVAS_W}" height="{CANVAS_H}" fill="none" stroke="#3A261B" stroke-width="2.6"/>

      <rect x="{CANVAS_X}" y="974" width="{CANVAS_W}" height="82" rx="6" fill="#E8DEC7" stroke="#5C4030" stroke-width="1.6"/>
      <text x="{CANVAS_X + 20}" y="1002" font-family="'Segoe UI', Arial, sans-serif" font-size="15" font-weight="bold" fill="#3A261B">ACTION / POSES : {html.escape(shot['storyboard_description'][:138])}</text>
      <text x="{CANVAS_X + 20}" y="1036" font-family="Georgia, serif" font-size="18.5" font-style="italic" fill="#2E1E16">{html.escape(dialogue_preview[:132])}</text>
    </g>
    """

    stage_group = f'<g clip-path="url(#stageClip)">\n{scene_bg}\n' + "\n".join(chars) + "\n" + "\n".join(staging) + "\n</g>"
    return svg_wrap(defs, [bg_paper, stage_group, slate], W, H)
