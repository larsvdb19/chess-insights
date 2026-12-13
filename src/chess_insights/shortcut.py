"""Create a desktop shortcut that starts the app (``chess-insights shortcut``).

* Windows: ``Schaaktool.lnk`` on the desktop, pointing to ``start.bat`` with the
  app icon (``assets/icon.ico``); the console window starts minimised.
* Linux: a ``.desktop`` launcher on the desktop and in the applications menu.
* macOS: a ``Schaaktool.command`` launcher on the desktop.
"""

from __future__ import annotations

import os
import platform
import stat
import subprocess
from pathlib import Path

NAME = "Schaaktool"

# Values are passed through environment variables, so paths with spaces or
# quotes need no escaping inside the PowerShell script.
_PS = r"""
$desktop = [Environment]::GetFolderPath('Desktop')
$path = Join-Path $desktop ($env:CI_NAME + '.lnk')
$s = (New-Object -ComObject WScript.Shell).CreateShortcut($path)
$s.TargetPath = $env:CI_TARGET
$s.WorkingDirectory = $env:CI_DIR
$s.IconLocation = $env:CI_ICON + ',0'
$s.WindowStyle = [int]$env:CI_STYLE
$s.Description = 'Schaakvoortgang: dashboard en automatische sync'
$s.Save()
Write-Output $path
"""


def repo_root() -> Path:
    """The checkout that contains start.bat / start.sh (editable install)."""
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / "start.sh").exists() and (parent / "assets").is_dir():
            return parent
    raise FileNotFoundError("Kon de projectmap (met start.sh en assets/) niet vinden; "
                            "installeer met `pip install -e .` vanuit een git-clone.")


def desktop_entry(root: Path) -> str:
    return "\n".join([
        "[Desktop Entry]", "Type=Application", f"Name={NAME}",
        "Comment=Schaakvoortgang: dashboard en automatische sync",
        f"Exec={root / 'start.sh'}", f"Path={root}", f"Icon={root / 'assets' / 'icon.png'}",
        "Terminal=true", "Categories=Game;BoardGame;", ""])


def create(root: Path | None = None) -> str:
    root = root or repo_root()
    system = platform.system()
    if system == "Windows":
        env = os.environ | {"CI_NAME": NAME, "CI_TARGET": str(root / "start.bat"),
                            "CI_DIR": str(root), "CI_ICON": str(root / "assets" / "icon.ico"),
                            # minimised console once the username is known (no prompt)
                            "CI_STYLE": "7" if (root / "data" / "config.json").exists() else "1"}
        out = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
                              "-Command", _PS], env=env, capture_output=True, text=True,
                             check=True)
        return f"Snelkoppeling gemaakt: {out.stdout.strip()}"
    desktop = Path.home() / "Desktop"
    desktop.mkdir(parents=True, exist_ok=True)
    if system == "Darwin":
        path = desktop / f"{NAME}.command"
        path.write_text(f'#!/usr/bin/env bash\nexec "{root / "start.sh"}"\n', encoding="utf-8")
    else:
        path = desktop / f"{NAME.lower()}.desktop"
        path.write_text(desktop_entry(root), encoding="utf-8")
        apps = Path.home() / ".local" / "share" / "applications"
        apps.mkdir(parents=True, exist_ok=True)
        (apps / path.name).write_text(desktop_entry(root), encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return f"Snelkoppeling gemaakt: {path}"
