"""
hw_probe_v8.py — Resilient Hardware, Memory & Local Tooling Probe (V8)
for L'Abeille Voyageuse.

Strictly separates dedicated GDDR6 VRAM (AMD Radeon RX 6700 XT: 12 GB, active
budget <= 10.0 GB) from shared system GPU memory (up to 16 GB), enforces a
conservative <= 16.0 GB working RAM budget for ProcessPoolExecutor workers, and
uses a graceful fallback chain that never crashes on WMI/CIM failures.
"""
from __future__ import annotations

import ctypes
import importlib.metadata
import json
import os
import platform
import shutil
import subprocess
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
DEFAULT_PROFILE_PATH = HERE / "hw_profile_v8.json"


class _MEMORYSTATUSEX(ctypes.Structure):
    _fields_ = [
        ("dwLength", ctypes.c_ulong),
        ("dwMemoryLoad", ctypes.c_ulong),
        ("ullTotalPhys", ctypes.c_ulonglong),
        ("ullAvailPhys", ctypes.c_ulonglong),
        ("ullTotalPageFile", ctypes.c_ulonglong),
        ("ullAvailPageFile", ctypes.c_ulonglong),
        ("ullTotalVirtual", ctypes.c_ulonglong),
        ("ullAvailVirtual", ctypes.c_ulonglong),
        ("sullAvailExtendedVirtual", ctypes.c_ulonglong),
    ]


def probe_ram_gb() -> dict[str, Any]:
    """Query physical RAM via Win32 GlobalMemoryStatusEx with conservative 16 GB cap."""
    total_gb = 16.0
    avail_gb = 12.0
    source = "fallback_16gb"
    if os.name == "nt":
        try:
            stat = _MEMORYSTATUSEX()
            stat.dwLength = ctypes.sizeof(_MEMORYSTATUSEX)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):
                total_gb = round(stat.ullTotalPhys / (1024.0 ** 3), 2)
                avail_gb = round(stat.ullAvailPhys / (1024.0 ** 3), 2)
                source = "GlobalMemoryStatusEx"
        except Exception:
            pass

    working_budget_gb = round(min(16.0, max(4.0, avail_gb * 0.75, min(total_gb, 16.0))), 2)
    # Cap working budget strictly <= 16.0 GB per SPEC §3.1 / §3.2
    working_budget_gb = min(16.0, working_budget_gb)
    recommended_workers = min(6, max(2, int(min(avail_gb, working_budget_gb) // 3)))
    return {
        "total_physical_gb": total_gb,
        "available_physical_gb": avail_gb,
        "conservative_working_budget_gb": working_budget_gb,
        "recommended_cpu_workers": recommended_workers,
        "source": source,
    }


def probe_cpu() -> dict[str, Any]:
    return {
        "logical_cores": int(os.cpu_count() or 8),
        "processor": platform.processor() or "x86_64",
        "architecture": platform.machine(),
    }


def probe_comfyui(url: str = "http://127.0.0.1:8188", timeout_s: float = 1.0) -> dict[str, Any]:
    try:
        req = urllib.request.Request(f"{url}/system_stats", method="GET")
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            if resp.status == 200:
                data = json.loads(resp.read().decode("utf-8"))
                return {"online": True, "url": url, "system_stats": data}
    except Exception:
        pass
    return {"online": False, "url": url, "system_stats": None}


def _probe_gpu_registry() -> dict[str, Any] | None:
    if os.name != "nt":
        return None
    try:
        import winreg

        base_key = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
        candidates: list[dict[str, Any]] = []
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, base_key) as root_k:
            for idx in range(16):
                try:
                    sub_name = winreg.EnumKey(root_k, idx)
                except OSError:
                    break
                if not sub_name.isdigit():
                    continue
                try:
                    with winreg.OpenKey(root_k, sub_name) as sk:
                        desc, _ = winreg.QueryValueEx(sk, "DriverDesc")
                        qw_mem = None
                        for val_name in ("HardwareInformation.qwMemorySize", "HardwareInformation.MemorySize"):
                            try:
                                v, _ = winreg.QueryValueEx(sk, val_name)
                                if isinstance(v, bytes):
                                    v = int.from_bytes(v, "little", signed=False)
                                if isinstance(v, int) and v > 0:
                                    qw_mem = v
                                    break
                            except FileNotFoundError:
                                continue
                        if desc:
                            vram_gb = round(qw_mem / (1024.0 ** 3), 2) if qw_mem else 0.0
                            is_discrete = any(tok in str(desc) for tok in ("Radeon RX", "AMD Radeon", "NVIDIA", "GeForce", "RTX"))
                            candidates.append({
                                "name": str(desc),
                                "dedicated_vram_gb": vram_gb,
                                "is_discrete": is_discrete,
                                "source": "windows_registry",
                            })
                except OSError:
                    continue
        if candidates:
            candidates.sort(key=lambda c: (c["is_discrete"], c["dedicated_vram_gb"]), reverse=True)
            best = dict(candidates[0])
            best["all_adapters"] = [{"name": c["name"], "dedicated_vram_gb": c["dedicated_vram_gb"]} for c in candidates]
            return best
    except Exception:
        return None
    return None


def _probe_gpu_guarded_cim() -> dict[str, Any] | None:
    if os.name != "nt":
        return None
    try:
        cmd = [
            "powershell",
            "-NoProfile",
            "-Command",
            "try { Get-CimInstance Win32_VideoController -ErrorAction Stop | Select-Object Name, AdapterRAM | ConvertTo-Json -Compress } catch { '' }",
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=4)
        txt = (res.stdout or "").strip()
        if not txt:
            return None
        data = json.loads(txt)
        items = data if isinstance(data, list) else [data]
        for item in items:
            name = str(item.get("Name", ""))
            ram = item.get("AdapterRAM")
            if "Radeon" in name or "RX" in name:
                # Win32_VideoController.AdapterRAM is uint32 capped at ~4 GB for 12 GB cards
                ded_gb = 12.0 if "6700 XT" in name else (round(ram / (1024.0 ** 3), 2) if ram else 12.0)
                return {"name": name, "dedicated_vram_gb": ded_gb, "source": "guarded_cim"}
    except Exception:
        return None
    return None


def probe_gpu(comfy_info: dict[str, Any], ram_info: dict[str, Any]) -> dict[str, Any]:
    """
    Probe GPU with strict separation of dedicated GDDR6 VRAM vs shared GPU memory.
    Priority: ComfyUI /system_stats -> Windows Registry -> guarded CIM -> verified baseline.
    """
    name = "AMD Radeon RX 6700 XT"
    dedicated_gb = 12.0
    source = "fallback_baseline"
    all_adapters: list[dict[str, Any]] = []

    stats = comfy_info.get("system_stats")
    if isinstance(stats, dict):
        devs = stats.get("devices", [])
        if devs:
            d0 = devs[0]
            name = str(d0.get("name", name))
            vtot = float(d0.get("vram_total", 0))
            if vtot > 0:
                dedicated_gb = round(vtot / (1024.0 ** 3), 2)
            source = "comfyui_system_stats"
    if source == "fallback_baseline":
        reg = _probe_gpu_registry()
        if reg is not None:
            name = reg["name"]
            dedicated_gb = float(reg["dedicated_vram_gb"])
            all_adapters = reg.get("all_adapters", [])
            source = reg["source"]
    if source == "fallback_baseline":
        cim = _probe_gpu_guarded_cim()
        if cim is not None:
            name = cim["name"]
            dedicated_gb = float(cim["dedicated_vram_gb"])
            source = cim["source"]

    # Windows typically allows up to half physical RAM as shared GPU memory (~16 GB on 32 GB)
    shared_cap_gb = round(min(16.0, ram_info["total_physical_gb"] * 0.5), 2)
    # Never treat shared memory as fast dedicated VRAM! Keep active GPU allocation <= 10.0 GB
    active_vram_budget_gb = round(min(10.0, max(4.0, dedicated_gb - 2.0)), 2)

    return {
        "name": name,
        "architecture": "RDNA 2" if "6700" in name or "Radeon" in name else "Unknown",
        "dedicated_vram_gb": dedicated_gb,
        "shared_gpu_memory_gb": shared_cap_gb,
        "active_dedicated_vram_budget_gb": active_vram_budget_gb,
        "lowvram_offload_threshold_gb": 2.5,
        "treat_shared_as_fast_vram": False,
        "all_adapters": all_adapters,
        "source": source,
    }


def _cmd_version(cmd: list[str]) -> str | None:
    exe = shutil.which(cmd[0])
    if not exe:
        return None
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=4)
        out = (r.stdout or r.stderr or "").strip().splitlines()
        return out[0][:160] if out else exe
    except Exception:
        return exe


def probe_tools() -> dict[str, Any]:
    pkgs = {}
    for pkg in ("opencv-python", "numpy", "pillow", "onnxruntime", "playwright", "edge-tts"):
        try:
            pkgs[pkg] = importlib.metadata.version(pkg)
        except importlib.metadata.PackageNotFoundError:
            pkgs[pkg] = None

    return {
        "python_version": platform.python_version(),
        "python_executable": os.path.abspath(os.sys.executable),
        "ffmpeg": _cmd_version(["ffmpeg", "-version"]),
        "ffprobe": _cmd_version(["ffprobe", "-version"]),
        "node": _cmd_version(["node", "--version"]),
        "npm": _cmd_version(["npm", "--version"]),
        "hyperframes": _cmd_version(["hyperframes", "--version"]),
        "packages": pkgs,
    }


def collect_hw_profile(save_path: Path | None = DEFAULT_PROFILE_PATH) -> dict[str, Any]:
    ram = probe_ram_gb()
    cpu = probe_cpu()
    comfy = probe_comfyui()
    gpu = probe_gpu(comfy, ram)
    tools = probe_tools()
    profile = {
        "schema_version": "v8.0",
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "os": {
            "system": platform.system(),
            "release": platform.release(),
            "version": platform.version(),
            "platform": platform.platform(),
        },
        "cpu": cpu,
        "ram": ram,
        "gpu": gpu,
        "comfyui": comfy,
        "tools": tools,
        "runtime_policy": {
            "max_dedicated_vram_gb": gpu["active_dedicated_vram_budget_gb"],
            "max_working_ram_gb": ram["conservative_working_budget_gb"],
            "cpu_render_workers": ram["recommended_cpu_workers"],
            "stop_comfyui_before_cpu_render": True,
            "zero_paid_cloud_calls": True,
        },
    }
    if save_path is not None:
        save_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = save_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(profile, indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, save_path)
    return profile


def main() -> int:
    prof = collect_hw_profile(DEFAULT_PROFILE_PATH)
    print(f"[HW_PROBE_V8] OS: {prof['os']['platform']}")
    print(f"[HW_PROBE_V8] CPU: {prof['cpu']['logical_cores']} logical cores ({prof['cpu']['processor']})")
    print(
        f"[HW_PROBE_V8] RAM: {prof['ram']['total_physical_gb']} GB physical, "
        f"{prof['ram']['available_physical_gb']} GB free -> working budget {prof['ram']['conservative_working_budget_gb']} GB "
        f"({prof['ram']['recommended_cpu_workers']} workers) [{prof['ram']['source']}]"
    )
    print(
        f"[HW_PROBE_V8] GPU: {prof['gpu']['name']} | "
        f"Dedicated VRAM={prof['gpu']['dedicated_vram_gb']} GB (budget <= {prof['gpu']['active_dedicated_vram_budget_gb']} GB) | "
        f"Shared GPU={prof['gpu']['shared_gpu_memory_gb']} GB (kept separate) [{prof['gpu']['source']}]"
    )
    print(f"[HW_PROBE_V8] ComfyUI online={prof['comfyui']['online']} | Saved: {DEFAULT_PROFILE_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
