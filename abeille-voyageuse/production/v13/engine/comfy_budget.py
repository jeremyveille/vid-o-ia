#!/usr/bin/env python3
"""
comfy_budget.py — Serialized GPU budgeting, timeboxing, /free cleanup,
interrupt recovery, atomic checkpoints, and Qwen-Image 2.1 workflow helpers
for L'Abeille Voyageuse V13 (AMD Radeon RX 6700 XT 12 GB VRAM).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

COMFY_URL = "http://127.0.0.1:8188"
V13_DIR = Path(__file__).resolve().parents[1]
CHECKPOINTS_DIR = V13_DIR / "checkpoints"
GPU_LOCK_PATH = CHECKPOINTS_DIR / ".gpu_serial.lock"

# Strict timeboxes per SPEC §7
TIMEOUT_TURBO_GPU_S = 180.0
TIMEOUT_FULL_GPU_S = 420.0
TIMEOUT_CPU_CLIP_S = 1200.0
DEFAULT_STALL_TIMEOUT_S = 120.0

# Direct local opener bypassing any HTTP(S)_PROXY env vars
_NO_PROXY_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


class ComfyError(RuntimeError):
    """Base error for ComfyUI execution."""


class ComfyTimeoutError(ComfyError):
    """Raised when a ComfyUI job exceeds its allocated timebox."""


class ComfyOOMError(ComfyError):
    """Raised when ComfyUI reports an out-of-memory or HIP/CUDA allocation failure."""


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            chunk = f.read(1024 * 1024)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def sha256_json(obj: Any) -> str:
    canonical = json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return sha256_bytes(canonical)


def load_json(path: Path, default: Any = None) -> Any:
    if not path.exists():
        return {} if default is None else default
    return json.loads(path.read_text(encoding="utf-8"))


def save_json_atomic(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.{uuid.uuid4().hex[:6]}.tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


@contextmanager
def gpu_serial_lock(timeout_s: float = 1800.0, poll_s: float = 0.5) -> Iterator[None]:
    """Cross-process file lock ensuring strict GPU serialization."""
    CHECKPOINTS_DIR.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    acquired = False
    while not acquired:
        try:
            fd = os.open(str(GPU_LOCK_PATH), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            try:
                os.write(fd, f"pid={os.getpid()} ts={time.time()}\n".encode("utf-8"))
            finally:
                os.close(fd)
            acquired = True
        except FileExistsError:
            # Clean stale lock older than 45 minutes if process died
            try:
                age = time.time() - GPU_LOCK_PATH.stat().st_mtime
                if age > 2700.0:
                    GPU_LOCK_PATH.unlink(missing_ok=True)
                    continue
            except FileNotFoundError:
                continue
            if time.time() - t0 > timeout_s:
                raise ComfyTimeoutError(f"Timed out waiting for GPU serial lock: {GPU_LOCK_PATH}")
            time.sleep(poll_s)
    try:
        yield
    finally:
        try:
            GPU_LOCK_PATH.unlink(missing_ok=True)
        except OSError:
            pass


def _http_json(
    path: str,
    method: str = "GET",
    payload: dict | None = None,
    timeout: float = 20.0,
    comfy_url: str = COMFY_URL,
) -> Any:
    url = f"{comfy_url.rstrip('/')}/{path.lstrip('/')}"
    data = None
    headers: dict[str, str] = {}
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with _NO_PROXY_OPENER.open(req, timeout=timeout) as resp:
        raw = resp.read()
        return json.loads(raw.decode("utf-8")) if raw else {}


def _http_bytes(path: str, timeout: float = 60.0, comfy_url: str = COMFY_URL) -> bytes:
    url = f"{comfy_url.rstrip('/')}/{path.lstrip('/')}"
    req = urllib.request.Request(url, method="GET")
    with _NO_PROXY_OPENER.open(req, timeout=timeout) as resp:
        return resp.read()


def get_system_stats(comfy_url: str = COMFY_URL) -> dict:
    return _http_json("system_stats", timeout=10.0, comfy_url=comfy_url)


def get_vram_snapshot(comfy_url: str = COMFY_URL) -> dict:
    stats = get_system_stats(comfy_url=comfy_url)
    devices = stats.get("devices", [])
    dev = devices[0] if devices else {}
    vram_total = int(dev.get("vram_total", 0))
    vram_free = int(dev.get("vram_free", 0))
    return {
        "device_name": dev.get("name", "unknown"),
        "vram_total_mb": round(vram_total / (1024 * 1024), 1),
        "vram_free_mb": round(vram_free / (1024 * 1024), 1),
        "vram_used_mb": round((vram_total - vram_free) / (1024 * 1024), 1),
        "ram_total_gb": round(stats.get("system", {}).get("ram_total", 0) / (1024 ** 3), 2),
        "ram_free_gb": round(stats.get("system", {}).get("ram_free", 0) / (1024 ** 3), 2),
    }


def free_comfy_memory(
    unload_models: bool = True,
    free_memory: bool = True,
    comfy_url: str = COMFY_URL,
) -> None:
    payload = {"unload_models": unload_models, "free_memory": free_memory}
    for ep in ("free", "api/free"):
        try:
            _http_json(ep, method="POST", payload=payload, timeout=20.0, comfy_url=comfy_url)
            return
        except Exception:
            continue


def interrupt_comfy(comfy_url: str = COMFY_URL) -> None:
    for ep in ("interrupt", "api/interrupt"):
        try:
            _http_json(ep, method="POST", payload={}, timeout=10.0, comfy_url=comfy_url)
            return
        except Exception:
            continue


def clear_pending_queue(prompt_id: str | None = None, comfy_url: str = COMFY_URL) -> None:
    payload: dict[str, Any] = {"delete": [prompt_id]} if prompt_id else {"clear": True}
    for ep in ("queue", "api/queue"):
        try:
            _http_json(ep, method="POST", payload=payload, timeout=10.0, comfy_url=comfy_url)
            return
        except Exception:
            continue


def get_queue_status(comfy_url: str = COMFY_URL) -> dict:
    return _http_json("queue", timeout=10.0, comfy_url=comfy_url)


def upload_image(path: Path, comfy_url: str = COMFY_URL) -> str:
    boundary = f"----V13Bound{uuid.uuid4().hex}"
    data = path.read_bytes()
    body = b"".join([
        f'--{boundary}\r\nContent-Disposition: form-data; name="overwrite"\r\n\r\ntrue\r\n'.encode(),
        f'--{boundary}\r\nContent-Disposition: form-data; name="type"\r\n\r\ninput\r\n'.encode(),
        f'--{boundary}\r\nContent-Disposition: form-data; name="image"; filename="{path.name}"\r\nContent-Type: image/png\r\n\r\n'.encode(),
        data,
        f"\r\n--{boundary}--\r\n".encode(),
    ])
    req = urllib.request.Request(
        f"{comfy_url.rstrip('/')}/upload/image",
        data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        method="POST",
    )
    with _NO_PROXY_OPENER.open(req, timeout=60.0) as resp:
        return json.loads(resp.read().decode("utf-8"))["name"]


def get_timebox_for_mode(mode: str) -> float:
    if mode == "turbo_gpu":
        return TIMEOUT_TURBO_GPU_S
    if mode == "full_gpu":
        return TIMEOUT_FULL_GPU_S
    if mode == "cpu_clip":
        return TIMEOUT_CPU_CLIP_S
    raise ValueError(f"Unknown mode: {mode}")


def _is_oom_message(text: str) -> bool:
    low = text.lower()
    return any(
        needle in low
        for needle in (
            "out of memory",
            "outofmemory",
            "hip out of memory",
            "cuda out of memory",
            "alloc",
            "miopenstatusallocfailed",
            "vram",
        )
    )


def run_prompt_serialized(
    workflow: dict,
    mode: str = "turbo_gpu",
    timeout_s: float | None = None,
    free_before: bool = True,
    free_after: bool = True,
    comfy_url: str = COMFY_URL,
) -> dict:
    """
    Execute a ComfyUI workflow under strict GPU serialization, timeboxing,
    /free memory cleanup, and /interrupt recovery on overrun.
    """
    limit_s = timeout_s if timeout_s is not None else get_timebox_for_mode(mode)
    with gpu_serial_lock():
        if free_before:
            free_comfy_memory(unload_models=True, free_memory=True, comfy_url=comfy_url)
            time.sleep(0.8)

        vram_before = get_vram_snapshot(comfy_url=comfy_url)
        t0 = time.time()
        client_id = f"v13-{uuid.uuid4().hex[:8]}"
        res = _http_json(
            "prompt",
            method="POST",
            payload={"prompt": workflow, "client_id": client_id},
            timeout=30.0,
            comfy_url=comfy_url,
        )
        if res.get("node_errors"):
            raise ComfyError(f"ComfyUI node_errors: {json.dumps(res['node_errors'])}")
        prompt_id = res["prompt_id"]

        peak_vram_used_mb = vram_before["vram_used_mb"]
        min_vram_free_mb = vram_before["vram_free_mb"]

        try:
            while True:
                elapsed = time.time() - t0
                if elapsed > limit_s:
                    interrupt_comfy(comfy_url=comfy_url)
                    clear_pending_queue(prompt_id=prompt_id, comfy_url=comfy_url)
                    free_comfy_memory(unload_models=True, free_memory=True, comfy_url=comfy_url)
                    raise ComfyTimeoutError(
                        f"Job {prompt_id} exceeded timebox {limit_s:.0f}s (mode={mode}, elapsed={elapsed:.1f}s)"
                    )

                try:
                    snap = get_vram_snapshot(comfy_url=comfy_url)
                    peak_vram_used_mb = max(peak_vram_used_mb, snap["vram_used_mb"])
                    min_vram_free_mb = min(min_vram_free_mb, snap["vram_free_mb"])
                except Exception:
                    pass

                hist = _http_json(f"history/{prompt_id}", timeout=15.0, comfy_url=comfy_url)
                if prompt_id in hist:
                    entry = hist[prompt_id]
                    st = entry.get("status", {})
                    if st.get("status_str") == "error":
                        msg_text = json.dumps(st, ensure_ascii=False)
                        free_comfy_memory(unload_models=True, free_memory=True, comfy_url=comfy_url)
                        if _is_oom_message(msg_text):
                            raise ComfyOOMError(f"ComfyUI OOM on {prompt_id}: {msg_text}")
                        raise ComfyError(f"ComfyUI error on {prompt_id}: {msg_text}")
                    if st.get("completed") or st.get("status_str") == "success":
                        elapsed_total = round(time.time() - t0, 2)
                        vram_after_exec = get_vram_snapshot(comfy_url=comfy_url)
                        return {
                            "prompt_id": prompt_id,
                            "mode": mode,
                            "elapsed_s": elapsed_total,
                            "outputs": entry.get("outputs", {}),
                            "vram_before": vram_before,
                            "vram_after_exec": vram_after_exec,
                            "peak_vram_used_mb": peak_vram_used_mb,
                            "min_vram_free_mb": min_vram_free_mb,
                        }
                time.sleep(2.0)
        finally:
            if free_after:
                free_comfy_memory(unload_models=True, free_memory=True, comfy_url=comfy_url)


def download_first_image(outputs: dict, dest: Path, comfy_url: str = COMFY_URL) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    for node_out in outputs.values():
        for img in node_out.get("images", []):
            params = urllib.parse.urlencode({
                "filename": img["filename"],
                "subfolder": img.get("subfolder", ""),
                "type": img.get("type", "output"),
            })
            raw = _http_bytes(f"view?{params}", timeout=60.0, comfy_url=comfy_url)
            tmp = dest.with_name(f".{dest.name}.{os.getpid()}.tmp")
            tmp.write_bytes(raw)
            os.replace(tmp, dest)
            return dest
    raise ComfyError("No output image found in ComfyUI history outputs.")


def build_qwen21_turbo_workflow(
    prompt: str,
    negative_prompt: str = "",
    width: int = 1024,
    height: int = 1024,
    seed: int = 13001,
    clip_device: str = "default",
    cache_device: str = "auto",
    filename_prefix: str = "v13_turbo",
    ref_names: list[str] | None = None,
) -> dict:
    wf: dict[str, Any] = {
        "1": {
            "class_type": "UNETLoader",
            "inputs": {
                "unet_name": "qwen_image_2.1_turbo_int8_convrot.safetensors",
                "weight_dtype": "default",
            },
        },
        "2": {
            "class_type": "QwenImage21Cache",
            "inputs": {"model": ["1", 0], "device": cache_device, "dtype": "default"},
        },
        "3": {
            "class_type": "CLIPLoader",
            "inputs": {
                "clip_name": "qwen3vl_8b_int8_convrot.safetensors",
                "type": "qwen_image",
                "device": clip_device,
            },
        },
        "4": {
            "class_type": "VAELoader",
            "inputs": {"vae_name": "qwen_image_2.1_vae_bf16.safetensors"},
        },
        "5": {
            "class_type": "TextEncodeQwenImage21",
            "inputs": {
                "clip": ["3", 0],
                "prompt": prompt,
                "negative_prompt": negative_prompt,
                "resolution": 1024,
            },
        },
        "6": {
            "class_type": "EmptyLatentImage",
            "inputs": {"width": width, "height": height, "batch_size": 1},
        },
        "7": {
            "class_type": "ManualSigmas",
            "inputs": {
                "sigmas": "1.0, 0.978453, 0.95418, 0.926626, 0.89508, 0.845148, 0.704534, 0.414568, 0"
            },
        },
        "8": {
            "class_type": "KSamplerSelect",
            "inputs": {"sampler_name": "euler"},
        },
        "9": {
            "class_type": "BasicGuider",
            "inputs": {"model": ["2", 0], "conditioning": ["5", 0]},
        },
        "10": {
            "class_type": "RandomNoise",
            "inputs": {"noise_seed": seed},
        },
        "11": {
            "class_type": "SamplerCustomAdvanced",
            "inputs": {
                "noise": ["10", 0],
                "guider": ["9", 0],
                "sampler": ["8", 0],
                "sigmas": ["7", 0],
                "latent_image": ["6", 0],
            },
        },
        "12": {
            "class_type": "VAEDecode",
            "inputs": {"samples": ["11", 0], "vae": ["4", 0]},
        },
        "13": {
            "class_type": "SaveImage",
            "inputs": {"images": ["12", 0], "filename_prefix": filename_prefix},
        },
    }
    if ref_names:
        wf["5"]["inputs"]["vae"] = ["4", 0]
        for idx, name in enumerate(ref_names, 1):
            lid = str(20 + idx)
            wf[lid] = {"class_type": "LoadImage", "inputs": {"image": name}}
            wf["5"]["inputs"][f"images.image_{idx}"] = [lid, 0]
    return wf


def build_qwen21_full_workflow(
    prompt: str,
    negative_prompt: str = "3D render, CGI, plastic, glossy, blurry, text, watermark",
    width: int = 1024,
    height: int = 1024,
    steps: int = 20,
    seed: int = 13002,
    clip_device: str = "default",
    cache_device: str = "auto",
    filename_prefix: str = "v13_full",
    ref_names: list[str] | None = None,
) -> dict:
    wf: dict[str, Any] = {
        "1": {
            "class_type": "UNETLoader",
            "inputs": {
                "unet_name": "qwen_image_2.1_int8_convrot.safetensors",
                "weight_dtype": "default",
            },
        },
        "2": {
            "class_type": "QwenImage21Cache",
            "inputs": {"model": ["1", 0], "device": cache_device, "dtype": "default"},
        },
        "3": {
            "class_type": "CLIPLoader",
            "inputs": {
                "clip_name": "qwen3vl_8b_int8_convrot.safetensors",
                "type": "qwen_image",
                "device": clip_device,
            },
        },
        "4": {
            "class_type": "VAELoader",
            "inputs": {"vae_name": "qwen_image_2.1_vae_bf16.safetensors"},
        },
        "5": {
            "class_type": "TextEncodeQwenImage21",
            "inputs": {
                "clip": ["3", 0],
                "prompt": prompt,
                "negative_prompt": negative_prompt,
                "resolution": 1024,
            },
        },
        "6": {
            "class_type": "EmptyLatentImage",
            "inputs": {"width": width, "height": height, "batch_size": 1},
        },
        "7": {
            "class_type": "KSampler",
            "inputs": {
                "model": ["2", 0],
                "positive": ["5", 0],
                "negative": ["5", 1],
                "latent_image": ["6", 0],
                "seed": seed,
                "steps": steps,
                "cfg": 1.0,
                "sampler_name": "euler",
                "scheduler": "simple",
                "denoise": 1.0,
            },
        },
        "8": {
            "class_type": "VAEDecode",
            "inputs": {"samples": ["7", 0], "vae": ["4", 0]},
        },
        "9": {
            "class_type": "SaveImage",
            "inputs": {"images": ["8", 0], "filename_prefix": filename_prefix},
        },
    }
    if ref_names:
        wf["5"]["inputs"]["vae"] = ["4", 0]
        for idx, name in enumerate(ref_names, 1):
            lid = str(20 + idx)
            wf[lid] = {"class_type": "LoadImage", "inputs": {"image": name}}
            wf["5"]["inputs"][f"images.image_{idx}"] = [lid, 0]
    return wf


def run_preflight_vram_benchmark() -> dict:
    """
    Mandatory M0 pre-flight VRAM benchmark (SPEC §7):
      - 1 Qwen-Image 2.1 Turbo (8 steps)
      - 1 Qwen-Image 2.1 Full (20 steps)
    Tests CLIPLoader(device="default") first; falls back cleanly to device="cpu"
    with 1200s timebox if 12 GB VRAM OOMs or times out.
    """
    CHECKPOINTS_DIR.mkdir(parents=True, exist_ok=True)
    prompt_turbo = (
        "Traditional Japanese 2D cel animation background painting in soft watercolor and gouache, "
        "sunlit spring wildflower meadow with red poppies and warm sepia ink details, paper grain, no text."
    )
    prompt_full = (
        "Traditional Japanese 2D cel animation background painting in soft gouache and watercolor, "
        "wooden beehives nestled in lavender hills at golden sunrise, atmospheric depth, warm sepia ink accents, no text."
    )

    results: dict[str, Any] = {
        "benchmark_timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "comfy_url": COMFY_URL,
        "initial_system": get_vram_snapshot(),
        "jobs": {},
    }

    for job_name, is_turbo in (("qwen21_turbo_8steps", True), ("qwen21_full_20steps", False)):
        out_img = CHECKPOINTS_DIR / f"_preflight_test_{job_name}.png"
        attempts: list[dict] = []
        used_clip_device = "default"
        final_res: dict | None = None

        for clip_dev, mode in (("default", "turbo_gpu" if is_turbo else "full_gpu"), ("cpu", "cpu_clip")):
            used_clip_device = clip_dev
            wf = (
                build_qwen21_turbo_workflow(
                    prompt=prompt_turbo,
                    width=1024,
                    height=1024,
                    seed=13101,
                    clip_device=clip_dev,
                    cache_device="auto",
                    filename_prefix=f"v13_preflight_{job_name}_{clip_dev}",
                )
                if is_turbo
                else build_qwen21_full_workflow(
                    prompt=prompt_full,
                    width=1024,
                    height=1024,
                    steps=20,
                    seed=13102,
                    clip_device=clip_dev,
                    cache_device="auto",
                    filename_prefix=f"v13_preflight_{job_name}_{clip_dev}",
                )
            )
            try:
                res = run_prompt_serialized(wf, mode=mode, free_before=True, free_after=True)
                download_first_image(res["outputs"], out_img)
                attempts.append({
                    "clip_device": clip_dev,
                    "mode": mode,
                    "status": "PASS",
                    "elapsed_s": res["elapsed_s"],
                    "vram_before": res["vram_before"],
                    "vram_after_exec": res["vram_after_exec"],
                    "peak_vram_used_mb": res["peak_vram_used_mb"],
                    "min_vram_free_mb": res["min_vram_free_mb"],
                })
                final_res = res
                break
            except (ComfyOOMError, ComfyTimeoutError, ComfyError) as exc:
                attempts.append({
                    "clip_device": clip_dev,
                    "mode": mode,
                    "status": "FAILED",
                    "error": str(exc),
                })
                if clip_dev == "cpu":
                    raise

        assert final_res is not None
        results["jobs"][job_name] = {
            "status": "PASS",
            "selected_clip_device": used_clip_device,
            "recommended_mode": "cpu_clip" if used_clip_device == "cpu" else ("turbo_gpu" if is_turbo else "full_gpu"),
            "recommended_timebox_s": TIMEOUT_CPU_CLIP_S if used_clip_device == "cpu" else (TIMEOUT_TURBO_GPU_S if is_turbo else TIMEOUT_FULL_GPU_S),
            "elapsed_s": final_res["elapsed_s"],
            "peak_vram_used_mb": final_res["peak_vram_used_mb"],
            "min_vram_free_mb": final_res["min_vram_free_mb"],
            "output_image": str(out_img),
            "output_bytes": out_img.stat().st_size,
            "attempts": attempts,
        }

    # Summarize policy for M1/M4
    needs_cpu_clip = any(
        j["selected_clip_device"] == "cpu" for j in results["jobs"].values()
    )
    results["recommended_policy"] = {
        "clip_device": "cpu" if needs_cpu_clip else "default",
        "turbo_timebox_s": TIMEOUT_CPU_CLIP_S if needs_cpu_clip else TIMEOUT_TURBO_GPU_S,
        "full_timebox_s": TIMEOUT_CPU_CLIP_S if needs_cpu_clip else TIMEOUT_FULL_GPU_S,
        "fits_12gb_vram_with_default_clip": not needs_cpu_clip,
    }
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description="ComfyUI V13 GPU budget & pre-flight benchmark utility.")
    parser.add_argument("--stats", action="store_true", help="Print current ComfyUI VRAM stats")
    parser.add_argument("--free", action="store_true", help="Unload models and free ComfyUI memory")
    parser.add_argument("--preflight", action="store_true", help="Run M0 pre-flight VRAM benchmark (1 Turbo + 1 Full)")
    args = parser.parse_args()

    if args.free:
        free_comfy_memory(unload_models=True, free_memory=True)
        print(json.dumps({"status": "freed", "vram": get_vram_snapshot()}, indent=2))
        return 0
    if args.stats:
        print(json.dumps(get_vram_snapshot(), indent=2))
        return 0
    if args.preflight:
        res = run_preflight_vram_benchmark()
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0
    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
