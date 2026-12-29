"""
lab_inspector_builder.py — Builds the standalone offline HTML5 Animation Lab Inspector
(`abeille-voyageuse/production/v8/lab/lab_inspector.html`).

Embeds live `telemetry.json` for all 8 tests directly into the HTML so opening via
`file://` in Chromium/Playwright triggers ZERO CORS or console errors while supporting:
  - Switching across all 8 tests (`test_01_vol_naturel` .. `test_08_mouvements_secondaires`)
  - Toggling `1.0x Normal`, `0.25x Slow-Mo`, `3x Loop`, and `Frame-by-Frame` (`<` / `>` stepping)
  - Inspecting `frame_by_frame_strip.jpg` and quantitative `telemetry.json` metrics.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

LAB_DIR = Path(__file__).resolve().parent

TEST_CATALOG = [
    ("test_01_vol_naturel", "01 · Vol Naturel", "Hover, cruise, bank turn & wind gust compensation (arcs + wing phase lag)"),
    ("test_02_decollage_atterrissage", "02 · Décollage & Atterrissage", "Crouch anticipation -> spring takeoff -> air brake -> landing_prep -> contact settle"),
    ("test_03_expressions_visage", "03 · Expressions Visage (0 dB)", "Silent-readable transitions across 7 emotions with natural Poisson blinks"),
    ("test_04_yeux_originaux", "04 · Yeux Originaux & Pixel-Lock", "Zero-drift canonical eyes & hat (hat_diff=0, eye_diff=0, bounded <=3.5px gaze + 3.2x macro)"),
    ("test_05_manipulation_panier", "05 · Manipulation Panier", "Pendulum inertia during accel/brake + forage_reach pollen scoop & pour"),
    ("test_06_interaction_fleur", "06 · Interaction Fleur", "Painted poppy approach, scent inhale, PetalPhysicsSpring dip >= 6px & pollen pickup"),
    ("test_07_dialogue_lipsync", "07 · Dialogue & Lip-Sync FR", "French FFT spectral visemes synced to validated 48 kHz Lili WAV (lag <= 2f)"),
    ("test_08_mouvements_secondaires", "08 · Mouvements Secondaires", "Impulse stress-test with staggered Spring1D lag across 8 accessory/body channels"),
]


def build_lab_inspector_html(lab_dir: Path = LAB_DIR) -> Path:
    telemetry_map: dict[str, Any] = {}
    for tid, title, desc in TEST_CATALOG:
        tpath = lab_dir / tid / "telemetry.json"
        if tpath.exists():
            try:
                t_data = json.loads(tpath.read_text(encoding="utf-8"))
            except Exception:
                t_data = {"error": "Failed to parse telemetry.json"}
        else:
            t_data = {"status": "pending", "test_name": tid}
        telemetry_map[tid] = {
            "id": tid,
            "title": title,
            "description": desc,
            "telemetry": t_data,
        }

    embedded_json = json.dumps(telemetry_map, ensure_ascii=False).replace("</", "<\\/")

    html = f"""<!DOCTYPE html>
<html lang="fr">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>L'Abeille Voyageuse V8 — Laboratoire d'Animation (8 Tests)</title>
  <style>
    :root {{
      --bg: #111319;
      --panel: #191d26;
      --panel-2: #222834;
      --border: #2e3646;
      --text: #eef1f6;
      --muted: #9aa6bc;
      --accent: #f3b840;
      --accent-soft: rgba(243, 184, 64, 0.16);
      --ok: #3cd070;
      --bad: #ff5d6c;
      --mono: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
      --sans: "Segoe UI", system-ui, -apple-system, sans-serif;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      background: var(--bg);
      color: var(--text);
      font-family: var(--sans);
      line-height: 1.45;
    }}
    header {{
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      padding: 14px 22px;
      background: linear-gradient(90deg, #171b24, #1e2330);
      border-bottom: 1px solid var(--border);
    }}
    header h1 {{
      margin: 0;
      font-size: 1.15rem;
      letter-spacing: 0.02em;
      color: var(--accent);
    }}
    header .sub {{
      font-size: 0.84rem;
      color: var(--muted);
    }}
    .layout {{
      display: grid;
      grid-template-columns: 310px 1fr;
      min-height: calc(100vh - 64px);
    }}
    @media (max-width: 980px) {{
      .layout {{ grid-template-columns: 1fr; }}
    }}
    aside {{
      background: var(--panel);
      border-right: 1px solid var(--border);
      padding: 14px;
      display: flex;
      flex-direction: column;
      gap: 8px;
    }}
    .test-btn {{
      width: 100%;
      text-align: left;
      background: var(--panel-2);
      border: 1px solid var(--border);
      border-radius: 10px;
      color: var(--text);
      padding: 10px 12px;
      cursor: pointer;
      transition: border-color 0.15s ease, background 0.15s ease;
    }}
    .test-btn:hover {{
      border-color: #4f5c76;
    }}
    .test-btn.active {{
      border-color: var(--accent);
      background: var(--accent-soft);
    }}
    .test-btn .t-head {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      font-weight: 600;
      font-size: 0.92rem;
    }}
    .test-btn .t-id {{
      font-family: var(--mono);
      font-size: 0.74rem;
      color: var(--muted);
      margin-top: 2px;
    }}
    .badge {{
      font-family: var(--mono);
      font-size: 0.7rem;
      padding: 2px 7px;
      border-radius: 999px;
      font-weight: 700;
    }}
    .badge.ok {{ background: rgba(60, 208, 112, 0.16); color: var(--ok); border: 1px solid rgba(60, 208, 112, 0.4); }}
    .badge.pending {{ background: rgba(154, 166, 188, 0.14); color: var(--muted); border: 1px solid var(--border); }}
    .badge.fail {{ background: rgba(255, 93, 108, 0.16); color: var(--bad); border: 1px solid rgba(255, 93, 108, 0.4); }}
    main {{
      padding: 18px 22px 28px;
      display: flex;
      flex-direction: column;
      gap: 16px;
      min-width: 0;
    }}
    .toolbar {{
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      background: var(--panel);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 12px 14px;
    }}
    .mode-group, .step-group {{
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 8px;
    }}
    .btn {{
      background: var(--panel-2);
      color: var(--text);
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 7px 12px;
      font-size: 0.86rem;
      font-weight: 600;
      cursor: pointer;
    }}
    .btn:hover {{ border-color: #5b6a88; }}
    .btn.active {{
      background: var(--accent);
      color: #141414;
      border-color: var(--accent);
    }}
    .stage-card {{
      background: var(--panel);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 14px;
    }}
    .video-wrap {{
      position: relative;
      background: #08090c;
      border-radius: 8px;
      overflow: hidden;
      border: 1px solid #262c38;
      aspect-ratio: 16 / 9;
      display: flex;
      align-items: center;
      justify-content: center;
    }}
    video {{
      width: 100%;
      height: 100%;
      display: block;
      object-fit: contain;
    }}
    .scrubber-row {{
      display: grid;
      grid-template-columns: auto 1fr auto;
      align-items: center;
      gap: 12px;
      margin-top: 10px;
      font-family: var(--mono);
      font-size: 0.82rem;
      color: var(--muted);
    }}
    input[type="range"] {{
      width: 100%;
      accent-color: var(--accent);
    }}
    .grid-2 {{
      display: grid;
      grid-template-columns: 1.15fr 0.85fr;
      gap: 16px;
    }}
    @media (max-width: 1200px) {{
      .grid-2 {{ grid-template-columns: 1fr; }}
    }}
    .card {{
      background: var(--panel);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 14px;
      min-width: 0;
    }}
    .card h2 {{
      margin: 0 0 10px;
      font-size: 0.96rem;
      color: var(--accent);
      display: flex;
      align-items: center;
      justify-content: space-between;
    }}
    .strip-img {{
      width: 100%;
      height: auto;
      border-radius: 8px;
      border: 1px solid var(--border);
      display: block;
      background: #0b0d12;
    }}
    .metrics-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fill, minmax(175px, 1fr));
      gap: 8px;
      margin-bottom: 12px;
    }}
    .metric-box {{
      background: var(--panel-2);
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 8px 10px;
    }}
    .metric-box .k {{
      font-size: 0.72rem;
      color: var(--muted);
      font-family: var(--mono);
      word-break: break-word;
    }}
    .metric-box .v {{
      font-size: 0.96rem;
      font-weight: 700;
      font-family: var(--mono);
      margin-top: 2px;
      color: var(--text);
    }}
    pre {{
      margin: 0;
      padding: 10px;
      background: #0d1016;
      border: 1px solid var(--border);
      border-radius: 8px;
      font-family: var(--mono);
      font-size: 0.76rem;
      color: #c8d2e5;
      max-height: 290px;
      overflow: auto;
      white-space: pre-wrap;
      word-break: break-word;
    }}
  </style>
</head>
<body>
  <header>
    <div>
      <h1>L'Abeille Voyageuse V8 — Laboratoire d'Animation (Inspecteur Offline)</h1>
      <div class="sub">Contrôle des 8 tests · 1.0x Normal · 0.25x Slow-Mo · Boucle 3x · Image par Image (← / →)</div>
    </div>
    <div class="sub" id="headerSummary">8 tests · 1920×1080 · 30 FPS CFR</div>
  </header>

  <div class="layout">
    <aside id="testList" aria-label="Tests du laboratoire"></aside>

    <main>
      <div class="toolbar">
        <div>
          <strong id="activeTitle">test_01_vol_naturel</strong>
          <div class="sub" id="activeDesc"></div>
        </div>
        <div class="mode-group" role="group" aria-label="Mode de lecture">
          <button class="btn active" data-mode="normal" id="modeNormal">1.0x Normal</button>
          <button class="btn" data-mode="slowmo" id="modeSlowmo">0.25x Slow-Mo</button>
          <button class="btn" data-mode="loop" id="modeLoop">3x Loop</button>
          <button class="btn" data-mode="frame" id="modeFrame">Frame-by-Frame</button>
        </div>
      </div>

      <section class="stage-card">
        <div class="video-wrap">
          <video id="labVideo" controls playsinline preload="metadata"></video>
        </div>
        <div class="scrubber-row">
          <div class="step-group">
            <button class="btn" id="btnPrevFrame" title="Image précédente (Flèche gauche)">&lt; -1f</button>
            <button class="btn" id="btnPlayPause" title="Lecture / Pause (Espace)">Play / Pause</button>
            <button class="btn" id="btnNextFrame" title="Image suivante (Flèche droite)">+1f &gt;</button>
          </div>
          <input type="range" id="frameScrubber" min="0" max="150" value="0" step="1" aria-label="Curseur image" />
          <div id="frameReadout">f=000 | t=0.000s</div>
        </div>
      </section>

      <section class="grid-2">
        <div class="card">
          <h2>
            <span>Planche Image par Image (`frame_by_frame_strip.jpg`)</span>
            <a id="stripLink" href="test_01_vol_naturel/frame_by_frame_strip.jpg" target="_blank" style="color:var(--muted);font-size:0.78rem;text-decoration:none;">Ouvrir HD ↗</a>
          </h2>
          <img id="stripImg" class="strip-img" src="test_01_vol_naturel/frame_by_frame_strip.jpg" alt="Planche image par image" />
        </div>

        <div class="card">
          <h2>
            <span>Télémétrie Quantitative (`telemetry.json`)</span>
            <span id="telStatusBadge" class="badge ok">PASS</span>
          </h2>
          <div id="metricsGrid" class="metrics-grid"></div>
          <pre id="rawTelemetry"></pre>
        </div>
      </section>
    </main>
  </div>

  <script id="lab-telemetry-data" type="application/json">{embedded_json}</script>
  <script>
    (function () {{
      const FPS = 30.0;
      const rawNode = document.getElementById("lab-telemetry-data");
      const LAB_DATA = JSON.parse(rawNode.textContent || "{{}}");
      const testIds = Object.keys(LAB_DATA);

      let currentTest = testIds[0] || "test_01_vol_naturel";
      let currentMode = "normal";

      const testListEl = document.getElementById("testList");
      const activeTitleEl = document.getElementById("activeTitle");
      const activeDescEl = document.getElementById("activeDesc");
      const videoEl = document.getElementById("labVideo");
      const scrubberEl = document.getElementById("frameScrubber");
      const readoutEl = document.getElementById("frameReadout");
      const stripImgEl = document.getElementById("stripImg");
      const stripLinkEl = document.getElementById("stripLink");
      const metricsGridEl = document.getElementById("metricsGrid");
      const rawTelEl = document.getElementById("rawTelemetry");
      const statusBadgeEl = document.getElementById("telStatusBadge");

      const modeButtons = {{
        normal: document.getElementById("modeNormal"),
        slowmo: document.getElementById("modeSlowmo"),
        loop: document.getElementById("modeLoop"),
        frame: document.getElementById("modeFrame"),
      }};

      function videoFileForMode(mode) {{
        if (mode === "slowmo") return "slowmo_025x.mp4";
        if (mode === "loop") return "loop.mp4";
        return "normal.mp4";
      }}

      function renderSidebar() {{
        testListEl.innerHTML = "";
        testIds.forEach((tid) => {{
          const item = LAB_DATA[tid];
          const tel = item.telemetry || {{}};
          const isPass = tel.alpha_clean === true && (tel.max_jerk_px_f3 === undefined || tel.max_jerk_px_f3 <= 2.5);
          const badgeClass = tel.status === "pending" ? "pending" : (isPass ? "ok" : "fail");
          const badgeText = tel.status === "pending" ? "PENDING" : (isPass ? "PASS" : "CHECK");

          const btn = document.createElement("button");
          btn.type = "button";
          btn.className = "test-btn" + (tid === currentTest ? " active" : "");
          btn.innerHTML =
            '<div class="t-head"><span>' + item.title + '</span><span class="badge ' + badgeClass + '">' + badgeText + '</span></div>' +
            '<div class="t-id">' + tid + '</div>';
          btn.addEventListener("click", () => selectTest(tid));
          testListEl.appendChild(btn);
        }});
      }}

      function updateReadout() {{
        const curT = Number.isFinite(videoEl.currentTime) ? videoEl.currentTime : 0;
        const dur = Number.isFinite(videoEl.duration) && videoEl.duration > 0 ? videoEl.duration : 5.0;
        const totalF = Math.max(1, Math.round(dur * FPS));
        const curF = Math.min(totalF, Math.max(0, Math.round(curT * FPS)));
        scrubberEl.max = String(totalF);
        scrubberEl.value = String(curF);
        readoutEl.textContent = "f=" + String(curF).padStart(3, "0") + "/" + String(totalF).padStart(3, "0") + " | t=" + curT.toFixed(3) + "s";
      }}

      function buildMetrics(tel) {{
        const keys = [
          ["n_frames", tel.n_frames],
          ["duration_s", tel.duration_s !== undefined ? tel.duration_s + " s" : undefined],
          ["max_jerk_px_f3", tel.max_jerk_px_f3],
          ["blink_interval_std_s", tel.blink_interval_std_s],
          ["alpha_clean", tel.alpha_clean],
          ["hat_max_diff", tel.hat_max_diff],
          ["eye_max_diff_on_visemes", tel.eye_max_diff_on_visemes],
          ["outer_eye_rim_diff", tel.outer_eye_rim_diff],
          ["eye_socket_ssim", tel.eye_socket_ssim],
          ["iris_shift_max_px", tel.iris_shift_max_px],
          ["basket_alpha_area_min", tel.basket_alpha_area_min],
          ["dip_px", tel.dip_px],
          ["lip_sync_lag_frames", tel.lip_sync_lag_frames],
          ["silent_mouth_closed_ratio", tel.silent_mouth_closed_ratio],
          ["viseme_active_coverage", tel.viseme_active_coverage],
        ];
        metricsGridEl.innerHTML = "";
        keys.forEach(([k, v]) => {{
          if (v === undefined || v === null) return;
          const box = document.createElement("div");
          box.className = "metric-box";
          box.innerHTML = '<div class="k">' + k + '</div><div class="v">' + String(v) + '</div>';
          metricsGridEl.appendChild(box);
        }});
        if (tel.spring_lags_frames && typeof tel.spring_lags_frames === "object") {{
          const box = document.createElement("div");
          box.className = "metric-box";
          const lagStr = Object.entries(tel.spring_lags_frames).map(([p, l]) => p + ":" + l + "f").join(" ");
          box.innerHTML = '<div class="k">spring_lags_frames</div><div class="v" style="font-size:0.78rem;">' + lagStr + '</div>';
          metricsGridEl.appendChild(box);
        }}
      }}

      function loadCurrentMedia() {{
        const item = LAB_DATA[currentTest] || {{}};
        const tel = item.telemetry || {{}};
        activeTitleEl.textContent = (item.title || currentTest) + " — " + currentTest;
        activeDescEl.textContent = item.description || "";

        const vSrc = currentTest + "/" + videoFileForMode(currentMode);
        if (videoEl.getAttribute("src") !== vSrc) {{
          videoEl.pause();
          videoEl.setAttribute("src", vSrc);
          videoEl.loop = (currentMode === "loop");
          videoEl.load();
        }} else {{
          videoEl.loop = (currentMode === "loop");
        }}
        if (currentMode === "frame") {{
          videoEl.pause();
        }}

        const sSrc = currentTest + "/frame_by_frame_strip.jpg";
        stripImgEl.src = sSrc;
        stripLinkEl.href = sSrc;

        const isPass = tel.alpha_clean === true && (tel.max_jerk_px_f3 === undefined || tel.max_jerk_px_f3 <= 2.5);
        statusBadgeEl.className = "badge " + (tel.status === "pending" ? "pending" : (isPass ? "ok" : "fail"));
        statusBadgeEl.textContent = tel.status === "pending" ? "PENDING" : (isPass ? "PASS" : "CHECK");

        buildMetrics(tel);
        // Trim massive trajectory_xy array in raw display for fast readability while showing summary
        const compactTel = Object.assign({{}}, tel);
        if (Array.isArray(compactTel.trajectory_xy)) {{
          compactTel.trajectory_xy = "[" + compactTel.trajectory_xy.length + " points omitted in preview; max_jerk=" + compactTel.max_jerk_px_f3 + "]";
        }}
        rawTelEl.textContent = JSON.stringify(compactTel, null, 2);
        updateReadout();
      }}

      function selectTest(tid) {{
        currentTest = tid;
        renderSidebar();
        loadCurrentMedia();
      }}

      function selectMode(mode) {{
        currentMode = mode;
        Object.keys(modeButtons).forEach((m) => {{
          modeButtons[m].classList.toggle("active", m === mode);
        }});
        loadCurrentMedia();
      }}

      function stepFrame(deltaFrames) {{
        if (currentMode !== "frame") {{
          selectMode("frame");
        }}
        videoEl.pause();
        const dur = Number.isFinite(videoEl.duration) && videoEl.duration > 0 ? videoEl.duration : 5.0;
        const nextT = Math.min(Math.max(0, (videoEl.currentTime || 0) + deltaFrames / FPS), dur);
        videoEl.currentTime = nextT;
        updateReadout();
      }}

      Object.keys(modeButtons).forEach((m) => {{
        modeButtons[m].addEventListener("click", () => selectMode(m));
      }});

      document.getElementById("btnPrevFrame").addEventListener("click", () => stepFrame(-1));
      document.getElementById("btnNextFrame").addEventListener("click", () => stepFrame(1));
      document.getElementById("btnPlayPause").addEventListener("click", () => {{
        if (videoEl.paused) {{
          const p = videoEl.play();
          if (p && typeof p.catch === "function") p.catch(() => {{}});
        }} else {{
          videoEl.pause();
        }}
      }});

      scrubberEl.addEventListener("input", () => {{
        videoEl.pause();
        videoEl.currentTime = Number(scrubberEl.value) / FPS;
        updateReadout();
      }});

      videoEl.addEventListener("timeupdate", updateReadout);
      videoEl.addEventListener("loadedmetadata", updateReadout);

      document.addEventListener("keydown", (e) => {{
        if (e.key === "ArrowLeft") {{
          e.preventDefault();
          stepFrame(-1);
        }} else if (e.key === "ArrowRight") {{
          e.preventDefault();
          stepFrame(1);
        }} else if (e.key === " ") {{
          if (document.activeElement && document.activeElement.tagName === "BUTTON") return;
          e.preventDefault();
          if (videoEl.paused) {{
            const p = videoEl.play();
            if (p && typeof p.catch === "function") p.catch(() => {{}});
          }} else {{
            videoEl.pause();
          }}
        }} else if (e.key >= "1" && e.key <= "8") {{
          const idx = Number(e.key) - 1;
          if (testIds[idx]) selectTest(testIds[idx]);
        }}
      }});

      renderSidebar();
      loadCurrentMedia();
    }})();
  </script>
</body>
</html>
"""
    out_path = lab_dir / "lab_inspector.html"
    tmp_path = lab_dir / "lab_inspector.html.tmp"
    tmp_path.write_text(html, encoding="utf-8")
    os.replace(tmp_path, out_path)
    return out_path


if __name__ == "__main__":
    p = build_lab_inspector_html()
    print(f"[LAB INSPECTOR BUILT] {p}")
