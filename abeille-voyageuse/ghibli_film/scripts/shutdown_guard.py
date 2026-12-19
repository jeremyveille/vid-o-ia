"""
shutdown_guard.py — Pre-Shutdown Auto-Save & Safe ComfyUI Stop Guard
for L'Abeille Voyageuse (Studio Ghibli Edition).

Guarantees:
  - Dynamically inspects Windows Scheduled Task 'AutoShutdown21h' (fallback: 23:45:00)
  - Computes hard cutoff = shutdown_time - 5 minutes (e.g., 23:40:00 for 23:45:00 shutdown)
  - Atomic JSON checkpointing (tmp + fsync + os.replace) after every unit of work
  - Refuses to start any heavy job that would run past the 5-minute cutoff
  - Cleanly stops local ComfyUI GPU processes, creates a timestamped backup in
    abeille-voyageuse/ghibli_film/backups_shutdown/, updates PROJECT_STATE.md,
    and writes SHUTDOWN_SAFE_LOG.txt with SAFE_TO_SHUTDOWN = TRUE.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

WORKSPACE_DIR = Path(r"C:\Users\jerem\vidéo ia")
PROJECT_DIR = WORKSPACE_DIR / "abeille-voyageuse"
GHIBLI_DIR = PROJECT_DIR / "ghibli_film"
SCRIPTS_DIR = GHIBLI_DIR / "scripts"
BACKUPS_DIR = GHIBLI_DIR / "backups_shutdown"
CHECKPOINT_PATH = GHIBLI_DIR / "ghibli_checkpoint.json"
SAFE_LOG_PATH = GHIBLI_DIR / "SHUTDOWN_SAFE_LOG.txt"
PROJECT_STATE_PATH = WORKSPACE_DIR / "PROJECT_STATE.md"

DEFAULT_SHUTDOWN_HHMM = (23, 45)
LEAD_MINUTES = 5


def detect_shutdown_datetime(now: dt.datetime | None = None) -> tuple[dt.datetime, str]:
    """Read AutoShutdown21h NextRunTime from Windows Task Scheduler; fallback to 23:45."""
    now = now or dt.datetime.now()
    try:
        out = subprocess.check_output(
            [
                "powershell",
                "-NoProfile",
                "-Command",
                "(Get-ScheduledTask -TaskName AutoShutdown21h).Triggers[0].StartBoundary",
            ],
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=5,
        ).strip()
        m = re.search(r"T(\d{2}):(\d{2}):(\d{2})", out)
        if m:
            hh, mm, ss = int(m.group(1)), int(m.group(2)), int(m.group(3))
            target = now.replace(hour=hh, minute=mm, second=ss, microsecond=0)
            if target <= now - dt.timedelta(minutes=5):
                target += dt.timedelta(days=1)
            return target, f"AutoShutdown21h ({hh:02d}:{mm:02d}:{ss:02d})"
    except Exception:
        pass

    hh, mm = DEFAULT_SHUTDOWN_HHMM
    target = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
    if target <= now - dt.timedelta(minutes=5):
        target += dt.timedelta(days=1)
    return target, f"fallback ({hh:02d}:{mm:02d}:00)"


def get_cutoff_info(now: dt.datetime | None = None) -> dict[str, Any]:
    now = now or dt.datetime.now()
    shutdown_at, source = detect_shutdown_datetime(now)
    cutoff_at = shutdown_at - dt.timedelta(minutes=LEAD_MINUTES)
    remaining_s = (cutoff_at - now).total_seconds()
    return {
        "now": now.isoformat(timespec="seconds"),
        "shutdown_at": shutdown_at.isoformat(timespec="seconds"),
        "cutoff_at": cutoff_at.isoformat(timespec="seconds"),
        "lead_minutes": LEAD_MINUTES,
        "remaining_seconds": round(remaining_s, 1),
        "remaining_hhmm": f"{int(max(0, remaining_s)//3600):02d}h{int((max(0, remaining_s)%3600)//60):02d}m",
        "source": source,
        "past_cutoff": remaining_s <= 0,
    }


def atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def load_checkpoint() -> dict[str, Any]:
    if CHECKPOINT_PATH.exists():
        try:
            return json.loads(CHECKPOINT_PATH.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {
        "project": "L_Abeille_Voyageuse_Studio_Ghibli",
        "created_at": dt.datetime.now().isoformat(timespec="seconds"),
        "updated_at": dt.datetime.now().isoformat(timespec="seconds"),
        "stage": "init",
        "completed_items": {},
        "notes": [],
    }


def save_checkpoint(data: dict[str, Any]) -> None:
    data["updated_at"] = dt.datetime.now().isoformat(timespec="seconds")
    data["shutdown_guard"] = get_cutoff_info()
    atomic_write_text(CHECKPOINT_PATH, json.dumps(data, indent=2, ensure_ascii=False))


def mark_item_done(category: str, key: str, info: dict[str, Any]) -> dict[str, Any]:
    ckpt = load_checkpoint()
    ckpt.setdefault("completed_items", {}).setdefault(category, {})[key] = {
        "done_at": dt.datetime.now().isoformat(timespec="seconds"),
        **info,
    }
    save_checkpoint(ckpt)
    return ckpt


def stop_comfyui_cleanly() -> list[int]:
    """Stop any ComfyUI Python process cleanly to free AMD RX 6700 XT VRAM before shutdown."""
    killed: list[int] = []
    try:
        ps = (
            "Get-CimInstance Win32_Process | "
            "Where-Object { $_.Name -eq 'python.exe' -and $_.CommandLine -like '*ComfyUI*main.py*' } | "
            "Select-Object -ExpandProperty ProcessId"
        )
        out = subprocess.check_output(
            ["powershell", "-NoProfile", "-Command", ps],
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=8,
        ).strip()
        for line in out.splitlines():
            line = line.strip()
            if line.isdigit():
                pid = int(line)
                subprocess.run(
                    ["taskkill", "/PID", str(pid), "/T", "/F"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=8,
                )
                killed.append(pid)
    except Exception:
        pass
    return killed


def create_shutdown_backup(tag: str = "auto") -> Path:
    stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    dest = BACKUPS_DIR / f"backup_{stamp}_{tag}"
    dest.mkdir(parents=True, exist_ok=True)
    for src in (CHECKPOINT_PATH, PROJECT_STATE_PATH):
        if src.exists():
            shutil.copy2(src, dest / src.name)
    if SCRIPTS_DIR.exists():
        dst_scripts = dest / "scripts"
        dst_scripts.mkdir(exist_ok=True)
        for p in SCRIPTS_DIR.glob("*.py"):
            shutil.copy2(p, dst_scripts / p.name)
        for p in SCRIPTS_DIR.glob("*.json"):
            shutil.copy2(p, dst_scripts / p.name)
    return dest


def update_project_state_ghibli_section(summary_line: str) -> None:
    """Append or replace the Studio Ghibli progress section inside PROJECT_STATE.md atomically."""
    if not PROJECT_STATE_PATH.exists():
        return
    txt = PROJECT_STATE_PATH.read_text(encoding="utf-8")
    now_str = dt.datetime.now().strftime("%d/%m/%Y (%H:%M)")
    guard = get_cutoff_info()
    ckpt = load_checkpoint()

    ost_done = sorted(ckpt.get("completed_items", {}).get("ost", {}).keys())
    kf_done = sorted(ckpt.get("completed_items", {}).get("keyframes", {}).keys())
    ch_done = sorted(ckpt.get("completed_items", {}).get("chapters", {}).keys())

    marker_start = "<!-- GHIBLI_STATUS_START -->"
    marker_end = "<!-- GHIBLI_STATUS_END -->"
    block = (
        f"{marker_start}\n"
        f"## 8. Édition Film d'Animation Studio Ghibli + Opening/Ending Français (`ghibli_film/`) — **EN COURS ({now_str})**\n\n"
        f"- **Statut courant :** {summary_line}\n"
        f"- **Garde-fou extinction (`AutoShutdown21h`) :** extinction `{guard['shutdown_at']}` → sauvegarde forcée à **`{guard['cutoff_at']}`** (`shutdown_guard.py`).\n"
        f"- **Checkpoint atomique :** `abeille-voyageuse/ghibli_film/ghibli_checkpoint.json`\n"
        f"- **Musiques OST validées ({len(ost_done)}) :** {', '.join(ost_done) if ost_done else 'en attente'}\n"
        f"- **Keyframes Ghibli ({len(kf_done)}) :** {', '.join(kf_done) if kf_done else 'en attente'}\n"
        f"- **Chapitres Ghibli rendus ({len(ch_done)}) :** {', '.join(ch_done) if ch_done else 'en attente'}\n"
        f"{marker_end}"
    )

    if marker_start in txt and marker_end in txt:
        pattern = re.compile(re.escape(marker_start) + r".*?" + re.escape(marker_end), re.DOTALL)
        new_txt = pattern.sub(block, txt)
    else:
        new_txt = txt.rstrip() + "\n\n---\n\n" + block + "\n"

    # Also refresh top timestamp
    new_txt = re.sub(
        r"^> \*\*Dernière mise à jour :\*\* .*$",
        f"> **Dernière mise à jour :** {now_str}",
        new_txt,
        flags=re.MULTILINE,
    )
    atomic_write_text(PROJECT_STATE_PATH, new_txt)


def safe_shutdown_save(reason: str, stop_comfy: bool = True, tag: str = "safe_save") -> dict[str, Any]:
    ckpt = load_checkpoint()
    ckpt["last_safe_save_reason"] = reason
    save_checkpoint(ckpt)
    update_project_state_ghibli_section(reason)
    backup_dir = create_shutdown_backup(tag=tag)
    killed = stop_comfyui_cleanly() if stop_comfy else []

    info = get_cutoff_info()
    log_text = (
        f"SAFE_TO_SHUTDOWN = TRUE\n"
        f"timestamp = {info['now']}\n"
        f"reason = {reason}\n"
        f"shutdown_at = {info['shutdown_at']} ({info['source']})\n"
        f"cutoff_at = {info['cutoff_at']}\n"
        f"checkpoint = {CHECKPOINT_PATH}\n"
        f"project_state = {PROJECT_STATE_PATH}\n"
        f"backup_dir = {backup_dir}\n"
        f"comfyui_stopped_pids = {killed}\n"
    )
    atomic_write_text(SAFE_LOG_PATH, log_text)
    return {
        "backup_dir": str(backup_dir),
        "comfyui_stopped_pids": killed,
        "guard": info,
        "safe_log": str(SAFE_LOG_PATH),
    }


def ensure_time_for(estimated_seconds: float, task_name: str) -> bool:
    """Return True if task fits before cutoff; otherwise run safe_shutdown_save() and return False."""
    info = get_cutoff_info()
    if info["remaining_seconds"] < estimated_seconds:
        print(
            f"[SHUTDOWN GUARD] Not enough time before cutoff {info['cutoff_at']} "
            f"({info['remaining_seconds']:.0f}s left < {estimated_seconds:.0f}s needed for '{task_name}'). "
            f"Triggering safe save now!",
            flush=True,
        )
        safe_shutdown_save(
            reason=f"Arrêt préventif 5 min avant extinction avant '{task_name}' — reprise exacte prête.",
            stop_comfy=True,
            tag="pre_shutdown_5min",
        )
        return False
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description="Pre-shutdown auto-save guard for L'Abeille Voyageuse Ghibli")
    parser.add_argument("--status", action="store_true", help="Show detected shutdown time and cutoff")
    parser.add_argument("--dry-run", action="store_true", help="Test checkpoint + backup + PROJECT_STATE without stopping ComfyUI")
    parser.add_argument("--safe-save", type=str, default="", help="Run full safe save + stop ComfyUI with reason")
    args = parser.parse_args()

    GHIBLI_DIR.mkdir(parents=True, exist_ok=True)

    if args.dry_run:
        res = safe_shutdown_save(
            reason="Initialisation et test dry-run du garde-fou 5 min avant extinction (OK)",
            stop_comfy=False,
            tag="dryrun",
        )
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0

    if args.safe_save:
        res = safe_shutdown_save(reason=args.safe_save, stop_comfy=True, tag="pre_shutdown_5min")
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0

    print(json.dumps(get_cutoff_info(), indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
