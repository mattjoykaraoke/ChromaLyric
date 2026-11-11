import os
import re
import sys
import winreg
from pathlib import Path
from typing import Tuple
from PySide6.QtGui import QColor

def resource_path(relative: str) -> str:
    """Return an absolute path to a resource, working for dev and PyInstaller builds."""
    base = getattr(sys, "_MEIPASS", None)
    if base:
        return str(Path(base) / relative)
    return str(Path(__file__).resolve().parent.parent / relative)

def get_windows_accent_color() -> QColor:
    try:
        registry = winreg.ConnectRegistry(None, winreg.HKEY_CURRENT_USER)
        key = winreg.OpenKey(registry, r"Software\Microsoft\Windows\DWM")
        value, _ = winreg.QueryValueEx(key, "ColorizationColor")
        r = (value >> 16) & 0xFF
        g = (value >> 8) & 0xFF
        b = value & 0xFF
        return QColor(r, g, b)
    except Exception:
        return QColor(42, 130, 218)

def parse_version(version_str: str) -> Tuple[int, ...]:
    """Parse a version string like 'v1.14.8' into an integer tuple (1, 14, 8) for safe comparison."""
    if not version_str:
        return (0,)
    nums = re.findall(r"\d+", version_str.strip())
    return tuple(int(n) for n in nums) if nums else (0,)

def is_newer_version(latest: str, current: str) -> bool:
    """Return True if 'latest' represents a strictly newer version than 'current'."""
    if not latest or not current:
        return False
    return parse_version(latest) > parse_version(current)

def attach_console_if_needed() -> None:
    """Attach to parent console on Windows when running a frozen windowed build in CLI mode."""
    if sys.platform == "win32" and getattr(sys, "frozen", False):
        try:
            import ctypes
            if ctypes.windll.kernel32.AttachConsole(-1):
                sys.stdout = open("CONOUT$", "w", encoding="utf-8", errors="replace")
                sys.stderr = open("CONOUT$", "w", encoding="utf-8", errors="replace")
        except Exception:
            pass
