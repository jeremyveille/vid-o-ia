"""
run_minimax_batch.py — Sequential local ComfyUI MiniMax H3 non-turbo (20-step)
batch runner for L'Abeille Voyageuse V9 hero shots.

Runs 1 shot at a time (~12 min/shot on AMD Radeon RX 6700 XT, 672x384, 56f @ 24fps + audio),
frees memory between shots, downloads each MP4, builds a 4x3 inspection strip, and checkpoints.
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
OUT_DIR = HERE / "outputs_minimax"
CKPT = HERE / "minimax_batch_checkpoint.json"
COMFY_URL = "http://127.0.0.1:8188"

ORDER = [
    "minimax_poppy_fly",
    "minimax_poppy_react",
    "minimax_poppy_forage",
    "minimax_poppy_takeoff",
    "minimax_tired_approach",
    "minimax_tired_listen",
    "minimax_tired_awaken",
]


def post_prompt(wf: dict) -> str:
    payload = json.dumps({"prompt": wf, "client_id": str(uuid.uuid4())}).encode("utf-8")
    req = urllib.request.Request(
        f"{COMFY_URL}/api/prompt",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))["prompt_id"]


def free_memory() -> None:
    try:
        payload = json.dumps({"unload_models": True, "free_memory": True}).encode("utf-8")
        req = urllib.request.Request(
            f"{COMFY_URL}/api/free",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        urllib.request.urlopen(req, timeout=15).read()
    except Exception:
        pass


def wait_history(prompt_id: str, timeout_s: float = 1800.0) -> dict:
    t0 = time.time()
    while time.time() - t0 < timeout_s:
        try:
            with urllib.request.urlopen(f"{COMFY_URL}/api/history/{prompt_id}", timeout=15) as r:
                hist = json.loads(r.read().decode("utf-8"))
            if prompt_id in hist:
                return hist[prompt_id]
        except Exception:
            pass
        time.sleep(5.0)
    raise TimeoutError(f"Timeout waiting for {prompt_id}")


def save_strip(mp4: Path, strip: Path) -> None:
    subprocess.run([
        "ffmpeg", "-y", "-v", "error", "-i", str(mp4),
        "-vf", "fps=4,scale=480:-1,tile=4x3", "-frames:v", "1", str(strip),
    ], check=True)


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    ckpt = json.loads(CKPT.read_text(encoding="utf-8")) if CKPT.exists() else {}

    for idx, name in enumerate(ORDER, 1):
        out_mp4 = OUT_DIR / f"{name}.mp4"
        if ckpt.get(name, {}).get("status") == "done" and out_mp4.exists():
            print(f"[SKIP] ({idx}/{len(ORDER)}) {name} already done", flush=True)
            continue

        wf_path = WF_DIR / f"wf_{name}.json"
        wf = json.loads(wf_path.read_text(encoding="utf-8"))
        t0 = time.time()
        print(f"[SUBMIT] ({idx}/{len(ORDER)}) {name}...", flush=True)
        pid = post_prompt(wf)
        hist = wait_history(pid, timeout_s=1800.0)
        elapsed = round(time.time() - t0, 1)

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
            print(f"[FAIL] ({idx}/{len(ORDER)}) {name} no mp4 output: {status_info}", flush=True)
            ckpt[name] = {"status": "failed", "prompt_id": pid, "elapsed_s": elapsed, "info": status_info}
            CKPT.write_text(json.dumps(ckpt, indent=2), encoding="utf-8")
            free_memory()
            continue

        qs = urllib.parse.urlencode({
            "filename": vinfo["filename"],
            "subfolder": vinfo.get("subfolder", ""),
            "type": vinfo.get("type", "output"),
        })
        urllib.request.urlretrieve(f"{COMFY_URL}/api/view?{qs}", str(out_mp4))
        strip = OUT_DIR / f"{name}_strip.jpg"
        save_strip(out_mp4, strip)
        sz_mb = round(out_mp4.stat().st_size / (1024 * 1024), 2)
        print(f"[DONE] ({idx}/{len(ORDER)}) {name} -> {out_mp4.name} ({sz_mb} MB) in {elapsed}s", flush=True)
        ckpt[name] = {
            "status": "done",
            "prompt_id": pid,
            "elapsed_s": elapsed,
            "size_mb": sz_mb,
            "mp4": str(out_mp4),
            "strip": str(strip),
        }
        CKPT.write_text(json.dumps(ckpt, indent=2), encoding="utf-8")
        # Keep models warm unless next shot fails? Better to free memory lightly to avoid RAM creep.
        free_memory()
        time.sleep(2.0)

    print("[MINIMAX BATCH COMPLETE]", flush=True)


if __name__ == "__main__":
    main()
