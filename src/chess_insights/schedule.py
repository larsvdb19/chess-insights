"""Install a periodic ``chess-insights sync`` with the operating system's own
scheduler, so new games are added even when the web app is not running.

* Linux: a line in the user's crontab (tagged so it can be removed again)
* macOS: a LaunchAgent in ``~/Library/LaunchAgents`` (``StartInterval``)
* Windows: a Task Scheduler task via ``schtasks``
"""

from __future__ import annotations

import platform
import plistlib
import shlex
import subprocess
import sys
from pathlib import Path

TAG = "# chess-insights-sync"
LABEL = "com.chess-insights.sync"
TASK = "chess-insights-sync"


def sync_command(user: str, data: Path) -> list[str]:
    return [sys.executable, "-m", "chess_insights", "sync", user, "--data", str(data.resolve())]


def cron_line(user: str, data: Path, every_h: int) -> str:
    cmd = " ".join(shlex.quote(c) for c in sync_command(user, data))
    log = shlex.quote(str((data / "sync.out.log").resolve()))
    return f"17 */{every_h} * * * {cmd} >> {log} 2>&1 {TAG}"


def launchd_plist(user: str, data: Path, every_h: int) -> bytes:
    log = str((data / "sync.out.log").resolve())
    return plistlib.dumps({
        "Label": LABEL, "ProgramArguments": sync_command(user, data),
        "StartInterval": every_h * 3600, "RunAtLoad": True,
        "StandardOutPath": log, "StandardErrorPath": log,
    })


def schtasks_args(user: str, data: Path, every_h: int) -> list[str]:
    cmd = subprocess.list2cmdline(sync_command(user, data))
    return ["schtasks", "/Create", "/F", "/TN", TASK, "/SC", "HOURLY", "/MO", str(every_h),
            "/TR", cmd]


def _plist_path() -> Path:
    return Path.home() / "Library" / "LaunchAgents" / f"{LABEL}.plist"


def _crontab() -> str:
    out = subprocess.run(["crontab", "-l"], capture_output=True, text=True)
    return out.stdout if out.returncode == 0 else ""


def _set_crontab(text: str) -> None:
    subprocess.run(["crontab", "-"], input=text, text=True, check=True)


def install(user: str, data: Path, every_h: int = 6) -> str:
    if not 1 <= every_h <= 23:
        raise ValueError("--every moet tussen 1 en 23 uur liggen")
    system = platform.system()
    if system == "Darwin":
        path = _plist_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["launchctl", "unload", str(path)], capture_output=True)
        path.write_bytes(launchd_plist(user, data, every_h))
        subprocess.run(["launchctl", "load", str(path)], check=True)
        return f"LaunchAgent geïnstalleerd: {path} (elke {every_h} uur)"
    if system == "Windows":
        subprocess.run(schtasks_args(user, data, every_h), check=True)
        return f"Taak '{TASK}' aangemaakt in Taakplanner (elke {every_h} uur)"
    lines = [ln for ln in _crontab().splitlines() if TAG not in ln]
    lines.append(cron_line(user, data, every_h))
    _set_crontab("\n".join(lines) + "\n")
    return f"Cronjob toegevoegd (elke {every_h} uur). Bekijk met `crontab -l`."


def remove() -> str:
    system = platform.system()
    if system == "Darwin":
        path = _plist_path()
        subprocess.run(["launchctl", "unload", str(path)], capture_output=True)
        path.unlink(missing_ok=True)
        return "LaunchAgent verwijderd."
    if system == "Windows":
        subprocess.run(["schtasks", "/Delete", "/F", "/TN", TASK], check=False)
        return f"Taak '{TASK}' verwijderd."
    lines = [ln for ln in _crontab().splitlines() if TAG not in ln]
    _set_crontab("\n".join(lines) + ("\n" if lines else ""))
    return "Cronjob verwijderd."


def status() -> str:
    system = platform.system()
    if system == "Darwin":
        return f"LaunchAgent: {'actief' if _plist_path().exists() else 'niet geïnstalleerd'}"
    if system == "Windows":
        r = subprocess.run(["schtasks", "/Query", "/TN", TASK], capture_output=True, text=True)
        return r.stdout.strip() if r.returncode == 0 else "Geen taak geïnstalleerd."
    found = [ln for ln in _crontab().splitlines() if TAG in ln]
    return found[0] if found else "Geen cronjob geïnstalleerd."
