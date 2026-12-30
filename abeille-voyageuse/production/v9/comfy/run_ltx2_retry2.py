"""run_ltx2_retry2.py — Retry ltx2_tired_listen and re-render cleaner ltx2_poppy_takeoff."""
from __future__ import annotations

import json
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import run_ltx2_batch as b


def run_one(name: str) -> None:
    wf = json.loads((b.WF_DIR / f"wf_{name}.json").read_text(encoding="utf-8"))
    # Ask ComfyUI to free VRAM before each clip
    try:
        req = urllib.request.Request(
            f"{b.COMFY_URL}/free",
            data=json.dumps({"unload_models": False, "free_memory": True}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        urllib.request.urlopen(req, timeout=10).read()
    except Exception:
        pass
    t0 = time.time()
    print(f"[SUBMIT] {name}...", flush=True)
    pid = b.post_prompt(wf)
    hist = b.wait_history(pid, timeout_s=600.0)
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
        print(f"[FAIL] {name}: {hist.get('status', {}).get('status_str')}", flush=True)
        return
    qs = urllib.parse.urlencode({
        "filename": vinfo["filename"],
        "subfolder": vinfo.get("subfolder", ""),
        "type": vinfo.get("type", "output"),
    })
    out_mp4 = b.OUT_DIR / f"{name}.mp4"
    urllib.request.urlretrieve(f"{b.COMFY_URL}/view?{qs}", str(out_mp4))
    b.save_strip(out_mp4, b.OUT_DIR / f"{name}_strip.jpg")
    print(f"[DONE] {name} ({round(out_mp4.stat().st_size/(1024*1024),2)} MB) in {elapsed}s", flush=True)


def main() -> None:
    run_one("ltx2_tired_listen")
    run_one("ltx2_poppy_takeoff")
    print("[RETRY2 COMPLETE]", flush=True)


if __name__ == "__main__":
    main()
