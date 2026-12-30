"""
run_ltx2_batch.py — Sequential local ComfyUI LTX-2 19B Distilled batch runner
for L'Abeille Voyageuse V9 hero shots.

Runs 1 shot at a time to keep RX 6700 XT VRAM & RAM completely safe, downloads each
completed MP4, creates a 4x3 inspection strip, and checkpoints atomically.
"""
from __future__ import annotations

import json
import subprocess
import time
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
WF_DIR = HERE / "workflows"
OUT_DIR = HERE / "outputs_ltx2"
CKPT = HERE / "ltx2_batch_checkpoint.json"
COMFY_URL = "http://127.0.0.1:8188"

ORDER = [
    "ltx2_poppy_fly",
    "ltx2_poppy_react",
    "ltx2_poppy_forage",
    "ltx2_poppy_takeoff",
    "ltx2_tired_approach",
    "ltx2_tired_listen",
    "ltx2_tired_awaken",
]


def post_prompt(wf: dict) -> str:
    payload = json.dumps({"prompt": wf, "client_id": str(uuid.uuid4())}).encode("utf-8")
    req = urllib.request.Request(
        f"{COMFY_URL}/prompt",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))["prompt_id"]


def wait_history(prompt_id: str, timeout_s: float = 600.0) -> dict:
    t0 = time.time()
    while time.time() - t0 < timeout_s:
        try:
            with urllib.request.urlopen(f"{COMFY_URL}/history/{prompt_id}", timeout=15) as r:
                hist = json.loads(r.read().decode("utf-8"))
            if prompt_id in hist:
                return hist[prompt_id]
        except Exception:
            pass
        time.sleep(4.0)
    raise TimeoutError(f"Timeout waiting for {prompt_id}")


def save_strip(mp4: Path, strip: Path) -> None:
    subprocess.run([
        "ffmpeg", "-y", "-v", "error", "-i", str(mp4),
        "-vf", "fps=4,scale=480:-1,tile=4x3", "-frames:v", "1", str(strip),
    ], check=True)


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    ckpt = json.loads(CKPT.read_text(encoding="utf-8")) if CKPT.exists() else {}

    for name in ORDER:
        out_mp4 = OUT_DIR / f"{name}.mp4"
        if ckpt.get(name, {}).get("status") == "done" and out_mp4.exists():
            print(f"[SKIP] {name} already done", flush=True)
            continue
        wf_path = WF_DIR / f"wf_{name}.json"
        wf = json.loads(wf_path.read_text(encoding="utf-8"))
        t0 = time.time()
        print(f"[SUBMIT] {name}...", flush=True)
        pid = post_prompt(wf)
        hist = wait_history(pid, timeout_s=600.0)
        elapsed = round(time.time() - t0, 1)

        # Locate saved video entry across output nodes
        vinfo = None
        for node_out in hist.get("outputs", {}).values():
            for key in ("images", "videos", "gifs"):
                for item in node_out.get(key, []):
                    if str(item.get("filename", "")).endswith(".mp4"):
                        vinfo = item
                        break
                if vinfo:
                    break
            if vinfo:
                break

        if not vinfo:
            status_info = hist.get("status", {})
            print(f"[FAIL] {name} no mp4 output: {status_info}", flush=True)
            ckpt[name] = {"status": "failed", "prompt_id": pid, "info": status_info}
            CKPT.write_text(json.dumps(ckpt, indent=2), encoding="utf-8")
            continue

        qs = urllib.parse.urlencode({
            "filename": vinfo["filename"],
            "subfolder": vinfo.get("subfolder", ""),
            "type": vinfo.get("type", "output"),
        })
        urllib.request.urlretrieve(f"{COMFY_URL}/view?{qs}", str(out_mp4))
        strip = OUT_DIR / f"{name}_strip.jpg"
        save_strip(out_mp4, strip)
        sz_mb = round(out_mp4.stat().st_size / (1024 * 1024), 2)
        print(f"[DONE] {name} -> {out_mp4.name} ({sz_mb} MB) in {elapsed}s", flush=True)
        ckpt[name] = {"status": "done", "prompt_id": pid, "elapsed_s": elapsed, "size_mb": sz_mb, "mp4": str(out_mp4)}
        CKPT.write_text(json.dumps(ckpt, indent=2), encoding="utf-8")

    print("[BATCH COMPLETE]", flush=True)


if __name__ == "__main__":
    main()
