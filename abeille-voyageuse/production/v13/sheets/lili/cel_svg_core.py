"""Core traditional 2D cel SVG drawing & Playwright rasterization utilities for V13."""

from __future__ import annotations

import html
import math
import os
import re
from pathlib import Path
from typing import Iterable, List, Sequence, Tuple

# Canonical V13 Color Palette (BIBLE_ARTISTIQUE_V13.md §3)
PALETTE = {
    "ink": "#2E1E16",
    "ink_warm": "#3D281D",
    "ink_soft": "#5C4030",
    "construct": "#5A879C",
    "construct_light": "#88B0C2",
    "paper": "#F3EBD8",
    "paper_dark": "#E6DBC2",
    "paper_border": "#B8A688",
    # Lili
    "honey": "#F0C04A",
    "honey_shadow": "#D49830",
    "honey_light": "#F7D472",
    "velvet_brown": "#3A261B",
    "velvet_shadow": "#271810",
    "cream_collar": "#F2E6CB",
    "cream_shadow": "#DDD0B0",
    "straw": "#D8A95C",
    "straw_shadow": "#BA883E",
    "straw_highlight": "#E8C37D",
    "hat_ribbon": "#DF6E88",
    "hat_ribbon_shadow": "#BA4D68",
    "pink_flower": "#E3859F",
    "pink_flower_shadow": "#C5617D",
    "blush": "#E8969E",
    "leather": "#784C2C",
    "leather_shadow": "#57341B",
    "leather_light": "#986640",
    "brass": "#D8A848",
    "brass_shadow": "#A87B28",
    "wing": "#DCEBF7",
    "wing_tint": "#C4DDF0",
    "wing_vein": "#6E8499",
    "eye_dark": "#2B1810",
    "eye_iris": "#6B3D24",
    "eye_highlight": "#FFFDF5",
    "mouth_inside": "#7C2E32",
    "tongue": "#DF737B",
    "basket": "#C79652",
    "basket_shadow": "#9B6E34",
    "pollen": "#F2D26B",
    "pollen_shadow": "#D9AE38",
    "map_paper": "#F1E3C2",
    "map_shadow": "#D9C69D",
    "honey_jar_glass": "#E9F1F2",
    "honey_liquid": "#E8A82A",
    "lantern_glow": "#F6C968",
    "lantern_core": "#FFF5C8",
    "winter_blue": "#5A88B8",
    "winter_blue_shadow": "#3E6590",
    "winter_blue_light": "#84AED8",
    # Flowers & Nature
    "leaf": "#6E9C53",
    "leaf_shadow": "#496F3C",
    "leaf_light": "#8DB96D",
    "poppy_red": "#C93E34",
    "poppy_shadow": "#942620",
    "poppy_center": "#2F231E",
    "tulip_pink": "#E3859F",
    "tulip_pink_shadow": "#BF607B",
    "tulip_gold": "#EBB844",
    "tulip_gold_shadow": "#C99224",
    "tulip_coral": "#DE735B",
    "tulip_coral_shadow": "#B5513C",
    "daisy_white": "#F7F3E8",
    "daisy_shadow": "#DDD5C1",
    "rose_pink": "#D96C84",
    "rose_shadow": "#AD455E",
    "rose_deep": "#8A2E45",
    "sunflower_gold": "#E8B138",
    "sunflower_shadow": "#C2881E",
    "sunflower_center": "#4D3222",
    "sunflower_center_shadow": "#331F14",
    "wilted_olive": "#8B8C5E",
    "wilted_rose": "#B8848E",
    "wilted_rose_shadow": "#8F6069",
    # Fauna
    "bee_friend_yellow": "#ECC254",
    "bee_friend_shadow": "#CE9E32",
    "butterfly_orange": "#E88B3E",
    "butterfly_orange_shadow": "#BD6420",
    "butterfly_violet": "#A989C9",
    "butterfly_violet_shadow": "#8060A4",
    "butterfly_pastel_blue": "#9AC5DF",
    "butterfly_pastel_pink": "#EAB2C3",
    "butterfly_pastel_yellow": "#F0D87C",
    "rabbit_cream": "#E7DCCB",
    "rabbit_shadow": "#C7B8A2",
    "rabbit_ear_pink": "#E3A6AA",
    "bird_blue": "#6EA4CE",
    "bird_blue_shadow": "#4B7DA6",
    "bird_belly": "#F5EAD2",
    "chick_yellow": "#F3D76E",
    "chick_shadow": "#D6B244",
    "ladybug_red": "#C83B33",
    "ladybug_shadow": "#93231D",
    "squirrel_russet": "#C26A38",
    "squirrel_shadow": "#944920",
    "squirrel_belly": "#F0DFC6",
    "snow_white": "#F4F6F9",
    "snow_shadow": "#CEDAE8",
    "scarf_red": "#C94A4A",
    "scarf_shadow": "#992D2D",
    "carrot": "#E47E30",
}

Point = Tuple[float, float]


def fmt(val: float) -> str:
    return f"{val:.2f}".rstrip("0").rstrip(".") if "." in f"{val:.2f}" else str(val)


def catmull_rom_path(points: Sequence[Point], closed: bool = True, tension: float = 0.5) -> str:
    """Convert a sequence of 2D points into a smooth SVG cubic Bezier path."""
    pts = list(points)
    n = len(pts)
    if n < 2:
        return ""
    if n == 2:
        return f"M {fmt(pts[0][0])},{fmt(pts[0][1])} L {fmt(pts[1][0])},{fmt(pts[1][1])}" + (" Z" if closed else "")

    def get(idx: int) -> Point:
        if closed:
            return pts[idx % n]
        if idx < 0:
            return pts[0]
        if idx >= n:
            return pts[-1]
        return pts[idx]

    cmds = [f"M {fmt(pts[0][0])},{fmt(pts[0][1])}"]
    limit = n if closed else n - 1
    k = tension / 3.0
    for i in range(limit):
        p0 = get(i - 1)
        p1 = get(i)
        p2 = get(i + 1)
        p3 = get(i + 2)
        c1x = p1[0] + (p2[0] - p0[0]) * k
        c1y = p1[1] + (p2[1] - p0[1]) * k
        c2x = p2[0] - (p3[0] - p1[0]) * k
        c2y = p2[1] - (p3[1] - p1[1]) * k
        cmds.append(
            f"C {fmt(c1x)},{fmt(c1y)} {fmt(c2x)},{fmt(c2y)} {fmt(p2[0])},{fmt(p2[1])}"
        )
    if closed:
        cmds.append("Z")
    return " ".join(cmds)


def _sample_cubic(p0: Point, c1: Point, c2: Point, p3: Point, steps: int) -> List[Point]:
    out = []
    for i in range(steps + 1):
        t = i / steps
        mt = 1.0 - t
        x = mt**3 * p0[0] + 3 * mt**2 * t * c1[0] + 3 * mt * t**2 * c2[0] + t**3 * p3[0]
        y = mt**3 * p0[1] + 3 * mt**2 * t * c1[1] + 3 * mt * t**2 * c2[1] + t**3 * p3[1]
        out.append((x, y))
    return out


def tapered_polyline(
    pts: Sequence[Point],
    w_start: float = 0.8,
    w_mid: float = 2.8,
    w_end: float = 0.8,
    color: str | None = None,
    opacity: float = 1.0,
) -> str:
    """Emit a true variable-width tapered brush/G-pen ink polygon along a polyline."""
    if len(pts) < 2:
        return ""
    col = color or PALETTE["ink"]
    # Compute cumulative arc length
    dists = [0.0]
    for i in range(1, len(pts)):
        dx = pts[i][0] - pts[i - 1][0]
        dy = pts[i][1] - pts[i - 1][1]
        dists.append(dists[-1] + math.hypot(dx, dy))
    total = max(dists[-1], 1e-4)

    left_side: List[Point] = []
    right_side: List[Point] = []
    for i, p in enumerate(pts):
        t = dists[i] / total
        # Smooth bell-shaped pressure modulation
        if t < 0.5:
            u = t / 0.5
            s = u * u * (3 - 2 * u)
            w = (w_start * (1 - s) + w_mid * s) * 0.5
        else:
            u = (t - 0.5) / 0.5
            s = u * u * (3 - 2 * u)
            w = (w_mid * (1 - s) + w_end * s) * 0.5

        p_prev = pts[max(0, i - 1)]
        p_next = pts[min(len(pts) - 1, i + 1)]
        tx = p_next[0] - p_prev[0]
        ty = p_next[1] - p_prev[1]
        mag = math.hypot(tx, ty)
        if mag < 1e-5:
            nx, ny = 0.0, 1.0
        else:
            nx, ny = -ty / mag, tx / mag
        left_side.append((p[0] + nx * w, p[1] + ny * w))
        right_side.append((p[0] - nx * w, p[1] - ny * w))

    poly = left_side + list(reversed(right_side))
    d = "M " + " L ".join(f"{fmt(x)},{fmt(y)}" for x, y in poly) + " Z"
    op_attr = f' fill-opacity="{fmt(opacity)}"' if opacity < 0.999 else ""
    return f'<path d="{d}" fill="{col}"{op_attr}/>'


def tapered_bezier(
    p0: Point,
    c1: Point,
    c2: Point,
    p3: Point,
    w_start: float = 0.7,
    w_mid: float = 2.6,
    w_end: float = 0.7,
    color: str | None = None,
    steps: int = 24,
    opacity: float = 1.0,
) -> str:
    pts = _sample_cubic(p0, c1, c2, p3, steps=steps)
    return tapered_polyline(pts, w_start, w_mid, w_end, color=color, opacity=opacity)


def var_ink_closed(
    points: Sequence[Point],
    base_w: float = 2.2,
    shadow_boost: float = 1.4,
    tension: float = 0.5,
    color: str | None = None,
) -> str:
    """
    Draw a variable-width expressive warm-sepia ink contour around a closed organic shape.
    Combines a clean base round-joined ink stroke with subtle directional pressure accents
    on the bottom-right shadow arc (traditional G-pen cel line weight).
    """
    col = color or PALETTE["ink"]
    d = catmull_rom_path(points, closed=True, tension=tension)
    out = [
        f'<path d="{d}" fill="none" stroke="{col}" stroke-width="{fmt(base_w)}" stroke-linejoin="round" stroke-linecap="round"/>'
    ]
    # Add pressure accent along segments whose outward normal faces bottom-right (+0.55, +0.83)
    pts = list(points)
    n = len(pts)
    if n >= 4 and shadow_boost > 0.1:
        # Build dense sample along Catmull-Rom loop
        dense: List[Point] = []
        k = tension / 3.0
        for i in range(n):
            p0 = pts[(i - 1) % n]
            p1 = pts[i]
            p2 = pts[(i + 1) % n]
            p3 = pts[(i + 2) % n]
            c1 = (p1[0] + (p2[0] - p0[0]) * k, p1[1] + (p2[1] - p0[1]) * k)
            c2 = (p2[0] - (p3[0] - p1[0]) * k, p2[1] - (p3[1] - p1[1]) * k)
            dense.extend(_sample_cubic(p1, c1, c2, p2, steps=8)[:-1])
        m = len(dense)
        # Signed area to know winding (CW vs CCW)
        area = sum(
            dense[i][0] * dense[(i + 1) % m][1] - dense[(i + 1) % m][0] * dense[i][1]
            for i in range(m)
        )
        sign = 1.0 if area > 0 else -1.0
        # Collect contiguous shadow runs
        run: List[Point] = []
        runs: List[List[Point]] = []
        for i in range(m):
            p_prev = dense[(i - 1) % m]
            p_next = dense[(i + 1) % m]
            tx = p_next[0] - p_prev[0]
            ty = p_next[1] - p_prev[1]
            mag = math.hypot(tx, ty) or 1.0
            # Outward normal
            nx = (ty / mag) * sign
            ny = (-tx / mag) * sign
            dot = nx * 0.50 + ny * 0.866
            if dot > 0.18:
                run.append(dense[i])
            else:
                if len(run) >= 4:
                    runs.append(run)
                run = []
        if len(run) >= 4:
            runs.append(run)
        for r in runs:
            out.append(
                tapered_polyline(
                    r,
                    w_start=base_w * 0.55,
                    w_mid=base_w + shadow_boost,
                    w_end=base_w * 0.55,
                    color=col,
                    opacity=0.92,
                )
            )
    return "\n".join(out)


def cel_shape(
    clip_id: str,
    points: Sequence[Point],
    fill: str,
    shadow_svg: str = "",
    highlight_svg: str = "",
    base_w: float = 2.2,
    shadow_boost: float = 1.3,
    tension: float = 0.5,
    ink_color: str | None = None,
    extra_inside_svg: str = "",
) -> Tuple[str, str]:
    """
    Create a cel-shaded organic shape:
    returns (defs_fragment, body_svg) where shadow/highlight/details are clipped inside.
    """
    d = catmull_rom_path(points, closed=True, tension=tension)
    defs = f'<clipPath id="{clip_id}"><path d="{d}"/></clipPath>'
    inside = "\n".join(s for s in (shadow_svg, highlight_svg, extra_inside_svg) if s)
    clipped = f'<g clip-path="url(#{clip_id})">{inside}</g>' if inside else ""
    ink = var_ink_closed(points, base_w=base_w, shadow_boost=shadow_boost, tension=tension, color=ink_color)
    body = f'<g>\n  <path d="{d}" fill="{fill}"/>\n  {clipped}\n  {ink}\n</g>'
    return defs, body


def ellipse_points(cx: float, cy: float, rx: float, ry: float, n: int = 16, rot_deg: float = 0.0, wobble: float = 0.0) -> List[Point]:
    rad = math.radians(rot_deg)
    cr, sr = math.cos(rad), math.sin(rad)
    pts: List[Point] = []
    for i in range(n):
        a = 2.0 * math.pi * i / n
        r_mod = 1.0 + wobble * math.sin(3 * a + 0.7)
        lx = rx * r_mod * math.cos(a)
        ly = ry * r_mod * math.sin(a)
        pts.append((cx + lx * cr - ly * sr, cy + lx * sr + ly * cr))
    return pts


def svg_wrap(defs: Iterable[str], body: Iterable[str], width: int, height: int, viewbox: Tuple[float, float, float, float] | None = None, bg_color: str | None = None) -> str:
    vb = viewbox or (0, 0, width, height)
    vx, vy, vw, vh = vb
    defs_str = "\n".join(d for d in defs if d)
    bg_rect = f'<rect x="{vx}" y="{vy}" width="{vw}" height="{vh}" fill="{bg_color}"/>' if bg_color else ""
    body_str = "\n".join(b for b in body if b)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="{fmt(vx)} {fmt(vy)} {fmt(vw)} {fmt(vh)}">\n'
        f'<defs>\n{defs_str}\n</defs>\n'
        f'{bg_rect}\n{body_str}\n</svg>'
    )


def paper_grain_defs_and_bg(width: int, height: int) -> Tuple[str, str]:
    """Subtle archival cream paper background + cold-press grain filter for Settei sheets."""
    defs = """
    <filter id="paperGrain" x="0%" y="0%" width="100%" height="100%">
      <feTurbulence type="fractalNoise" baseFrequency="0.65" numOctaves="3" seed="13" result="noise"/>
      <feColorMatrix type="matrix" values="
        0 0 0 0 0.45
        0 0 0 0 0.36
        0 0 0 0 0.24
        0 0 0 0.045 0" in="noise" result="tinted"/>
      <feComposite in="tinted" in2="SourceGraphic" operator="over"/>
    </filter>
    """
    bg = (
        f'<rect x="0" y="0" width="{width}" height="{height}" fill="{PALETTE["paper"]}"/>'
        f'<rect x="0" y="0" width="{width}" height="{height}" fill="{PALETTE["paper"]}" filter="url(#paperGrain)" opacity="0.9"/>'
    )
    return defs, bg


def settei_header_and_frame(
    width: int,
    height: int,
    title: str,
    subtitle: str,
    sheet_code: str,
) -> str:
    ink = PALETTE["ink"]
    soft = PALETTE["ink_soft"]
    border = PALETTE["paper_border"]
    safe_title = html.escape(title)
    safe_sub = html.escape(subtitle)
    safe_code = html.escape(sheet_code)
    return f"""
    <g>
      <rect x="24" y="24" width="{width - 48}" height="{height - 48}" fill="none" stroke="{border}" stroke-width="2.5"/>
      <rect x="32" y="32" width="{width - 64}" height="{height - 64}" fill="none" stroke="{ink}" stroke-width="1.2" opacity="0.55"/>
      <rect x="32" y="32" width="{width - 64}" height="96" fill="{PALETTE['paper_dark']}" opacity="0.65"/>
      <line x1="32" y1="128" x2="{width - 32}" y2="128" stroke="{ink}" stroke-width="1.6" opacity="0.75"/>
      <text x="58" y="76" font-family="Georgia, 'Times New Roman', serif" font-size="34" font-weight="bold" fill="{ink}" letter-spacing="1.2">{safe_title}</text>
      <text x="58" y="108" font-family="'Segoe UI', Arial, sans-serif" font-size="18" fill="{soft}">{safe_sub}</text>
      <g transform="translate({width - 340}, 44)">
        <rect x="0" y="0" width="290" height="70" rx="4" fill="{PALETTE['paper']}" stroke="{ink}" stroke-width="1.3" opacity="0.9"/>
        <text x="145" y="28" text-anchor="middle" font-family="Georgia, serif" font-size="16" font-weight="bold" fill="{ink}">L'ABEILLE VOYAGEUSE · V13</text>
        <text x="145" y="52" text-anchor="middle" font-family="'Consolas', monospace" font-size="14" fill="{soft}">{safe_code}</text>
      </g>
      <text x="58" y="{height - 44}" font-family="'Segoe UI', Arial, sans-serif" font-size="14" fill="{soft}">Production V13 · Esthétique Animation Japonaise Traditionnelle 2D (Celluloïd + Encre Sépia #2E1E16) · Aucun cheveu ni oreille humaine</text>
      <text x="{width - 58}" y="{height - 44}" text-anchor="end" font-family="'Consolas', monospace" font-size="14" fill="{soft}">ÉCHELLE CANONIQUE : LILI = 1.00</text>
    </g>
    """


class SvgRasterizer:
    """Headless Playwright Chromium SVG -> PNG rasterizer with clean alpha transparency."""

    def __init__(self) -> None:
        from playwright.sync_api import sync_playwright

        self._pw = sync_playwright().start()
        self._browser = self._pw.chromium.launch()
        self._page = self._browser.new_page(device_scale_factor=1)

    def __enter__(self) -> "SvgRasterizer":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()

    def close(self) -> None:
        try:
            self._browser.close()
        finally:
            self._pw.stop()

    def render_svg_to_png(self, svg_text: str, out_path: Path, width: int, height: int, transparent: bool = True) -> None:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = out_path.with_suffix(".tmp.png")
        html_doc = (
            "<!DOCTYPE html><html><head><meta charset='utf-8'>"
            "<style>html,body{margin:0;padding:0;background:transparent;overflow:hidden;}"
            "svg{display:block;}</style></head><body>"
            f"{svg_text}</body></html>"
        )
        self._page.set_viewport_size({"width": width, "height": height})
        self._page.set_content(html_doc, wait_until="load")
        self._page.locator("svg").first.screenshot(
            path=str(tmp_path),
            omit_background=transparent,
        )
        os.replace(tmp_path, out_path)
