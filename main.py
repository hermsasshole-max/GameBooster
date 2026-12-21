"""
GameModeBooster - Production-ready Windows 10/11 Game Mode Utility.

Features:
- Automatic UAC administrator elevation with graceful fallback handling.
- Sleek dark gaming GUI built with customtkinter.
- Strict immutable whitelist protecting Windows core processes, GPU drivers,
  audio drivers, networking, security tools, anti-cheat engines, and active games.
- Customizable Kill List, Custom Whitelist, and Background Services stored in
  local config.json (plus crash-recovery state.json).
- Switches power plan to Ultimate Performance (fallback: High Performance),
  safely trims idle process working sets using Windows PSAPI, and pauses
  non-essential background services.
- Restores previous power plan and restarts all stopped services on disable,
  app exit, or next startup after an unexpected crash.

Build into a single standalone Windows executable:
    pyinstaller --onefile --windowed --collect-data customtkinter --name GameModeBooster main.py
"""

from __future__ import annotations

import atexit
import ctypes
from ctypes import wintypes
from dataclasses import asdict, dataclass, field
from datetime import datetime
import gc
import json
import os
from pathlib import Path
import queue
import re
import subprocess
import sys
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox
from typing import Callable, Dict, Iterable, List, Optional, Set, Tuple

import customtkinter as ctk
import psutil


# =============================================================================
# Constants & Safety Lists
# =============================================================================

APP_NAME = "GameModeBooster"
APP_VERSION = "1.0.0"

IS_WINDOWS = sys.platform == "win32"

ULTIMATE_PERF_GUID = "e9a42b02-d5df-448d-aa00-03f14749eb61"
HIGH_PERF_GUID = "8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c"
BALANCED_GUID = "381b4222-f694-41f0-9685-ff5bb260df2e"

GUID_REGEX = re.compile(
    r"([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})"
)

CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)

# Windows API flags for safe working-set trimming
PROCESS_SET_QUOTA = 0x0100
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000

# Immutable system whitelist: CANNOT be removed by users or killed under any circumstances.
CRITICAL_SYSTEM_WHITELIST: frozenset[str] = frozenset(
    {
        # Windows kernel, session & core OS
        "system",
        "system idle process",
        "registry",
        "memory compression",
        "secure system",
        "smss.exe",
        "csrss.exe",
        "wininit.exe",
        "winlogon.exe",
        "services.exe",
        "lsass.exe",
        "lsm.exe",
        "svchost.exe",
        "fontdrvhost.exe",
        "dwm.exe",
        "explorer.exe",
        "sihost.exe",
        "ctfmon.exe",
        "taskhostw.exe",
        "runtimebroker.exe",
        "shellexperiencehost.exe",
        "startmenuexperiencehost.exe",
        "searchhost.exe",
        "searchapp.exe",
        "searchindexer.exe",
        "textinputhost.exe",
        "applicationframehost.exe",
        "dllhost.exe",
        "conhost.exe",
        "wmiprvse.exe",
        "spoolsv.exe",
        "dashost.exe",
        "userinit.exe",
        "logonui.exe",
        "lockapp.exe",
        "smartscreen.exe",
        "trustedinstaller.exe",
        "tiworker.exe",
        "msiexec.exe",
        "werfault.exe",
        "wudfhost.exe",
        "sppsvc.exe",
        "unsecapp.exe",
        "aggregatorhost.exe",
        "wlanext.exe",
        "sgrmbroker.exe",
        "musnotification.exe",
        "consent.exe",
        "taskmgr.exe",
        "mmc.exe",
        "regedit.exe",
        "cmd.exe",
        "powershell.exe",
        "pwsh.exe",
        "windowsterminal.exe",
        "python.exe",
        "pythonw.exe",
        "gamemodebooster.exe",
        # Windows Security / Defender
        "securityhealthservice.exe",
        "securityhealthsystray.exe",
        "msmpeng.exe",
        "nissrv.exe",
        "mpcmdrun.exe",
        # Networking & core connectivity
        "ndis.exe",
        "netsh.exe",
        "ipconfig.exe",
        # GPU drivers & display control
        "nvcontainer.exe",
        "nvdisplay.container.exe",
        "nvidia web helper.exe",
        "nvbackend.exe",
        "nvsphelper64.exe",
        "nvidia share.exe",
        "nvidiaoverlay.exe",
        "nvidia app.exe",
        "radeonsoftware.exe",
        "amdrsserv.exe",
        "amdrssrcext.exe",
        "amdow.exe",
        "amdexternal.exe",
        "atiesrxx.exe",
        "atieclxx.exe",
        "igfxem.exe",
        "igfxhk.exe",
        "igfxtray.exe",
        "igfxcuiservice.exe",
        "igcc.exe",
        "intelcphdcpsvc.exe",
        # Audio drivers & spatial audio
        "audiodg.exe",
        "rtkauduservice64.exe",
        "rtkuwp.exe",
        "ravcpl64.exe",
        "ravbg64.exe",
        "wavesmaxxaudiocpl.exe",
        "nahimicsvc32.exe",
        "nahimicsvc64.exe",
        "nahimic3.exe",
        "dolbyaccess.exe",
        "steelseriessonarsvc.exe",
        "voicemeeter.exe",
        "voicemeeterpro.exe",
        "voicemeeter8.exe",
        "focusritecontrol.exe",
        "ctaudsvc.exe",
        # Anti-cheat services & monitors (never kill or trim!)
        "easyanticheat.exe",
        "easyanticheat_eos.exe",
        "eac_launcher.exe",
        "battleye.exe",
        "beservice.exe",
        "beclient_x64.exe",
        "vgk.exe",
        "vgc.exe",
        "vgtray.exe",
        "ricochet.exe",
        "anticheatexpert.exe",
        "faceitclient.exe",
        "faceitservice.exe",
        "pnkbstra.exe",
        "pnkbstrb.exe",
        "xhunter1.exe",
        "equ8_conf.exe",
        "nprotect.exe",
        "sguard64.exe",
        "sguardsvc64.exe",
        # Steam core executables (always protected so games never drop)
        "steam.exe",
        "steamservice.exe",
        "steamwebhelper.exe",
        "gameoverlayui.exe",
    }
)

# Anti-cheat processes whose memory handle must never be opened during RAM trimming
NO_TRIM_PROCESSES: frozenset[str] = CRITICAL_SYSTEM_WHITELIST

# Critical Windows services that must never be stopped
CRITICAL_SERVICES_WHITELIST: frozenset[str] = frozenset(
    {
        "audiosrv",
        "audioendpointbuilder",
        "bfe",
        "bits",
        "cryptsvc",
        "dcomlaunch",
        "dhcp",
        "dnscache",
        "eventlog",
        "gpsvc",
        "lanmanworkstation",
        "mpssvc",
        "netman",
        "netprofm",
        "nsi",
        "plugplay",
        "power",
        "profsvc",
        "rpceptmapper",
        "rpcss",
        "samss",
        "schedule",
        "securityhealthservice",
        "themes",
        "userprofileservice",
        "wdnissvc",
        "windefend",
        "winmgmt",
        "wlansvc",
        "wuauserv",
        "steam client service",
        "easyanticheat",
        "easyanticheat_eos",
        "beservice",
        "vgc",
        "nvdisplay.containerlocalsystem",
    }
)

# Directory fragments that identify installed game executables automatically
GAME_PATH_MARKERS: tuple[str, ...] = (
    "\\steamapps\\common\\",
    "\\epic games\\",
    "\\riot games\\",
    "\\xboxgames\\",
    "\\windowsapps\\microsoft.",
    "\\gog galaxy\\games\\",
    "\\ubisoft game launcher\\games\\",
    "\\ea games\\",
    "\\origin games\\",
    "\\battle.net\\",
    "\\rockstar games\\",
)

# Default non-essential apps safe to close when Game Mode turns ON
DEFAULT_KILL_LIST: List[str] = [
    "chrome.exe",
    "msedge.exe",
    "firefox.exe",
    "brave.exe",
    "opera.exe",
    "operagx.exe",
    "vivaldi.exe",
    "onedrive.exe",
    "dropbox.exe",
    "googledrivesync.exe",
    "googledrivefs.exe",
    "teams.exe",
    "ms-teams.exe",
    "slack.exe",
    "skype.exe",
    "zoom.exe",
    "spotify.exe",
    "adobeupdater.exe",
    "adobearm.exe",
    "armsvc.exe",
    "adobeipcbroker.exe",
    "ccxprocess.exe",
    "jusched.exe",
    "javaupdater.exe",
    "yourphone.exe",
    "phoneexperiencehost.exe",
    "cortana.exe",
    "gamebar.exe",
    "gamebarftserver.exe",
    "gamebarpresencewriter.exe",
    "widgets.exe",
    "newsandinterests.exe",
    "overwolf.exe",
    "overwolfbrowser.exe",
]

# Default user-editable whitelist (active launchers & voice chat protected by default)
DEFAULT_USER_WHITELIST: List[str] = [
    "discord.exe",
    "epicgameslauncher.exe",
    "eadesktop.exe",
    "upc.exe",
    "galaxyclient.exe",
    "battle.net.exe",
    "riotclientservices.exe",
    "obs64.exe",
    "streamlabs obs.exe",
    "rtss.exe",
    "msiafterburner.exe",
]

# Conservative, non-essential Windows services paused on boost & restored on exit
DEFAULT_TARGET_SERVICES: List[str] = [
    "SysMain",
    "WSearch",
    "DiagTrack",
    "MapsBroker",
    "WerSvc",
    "Fax",
]

# Palette (Sleek dark gaming dashboard)
COLOR_BG = "#0B0F14"
COLOR_PANEL = "#121821"
COLOR_SURFACE = "#18212D"
COLOR_BORDER = "#243142"
COLOR_TEXT = "#E8EEF5"
COLOR_MUTED = "#8FA0B5"
COLOR_GREEN = "#10B981"
COLOR_GREEN_HOVER = "#059669"
COLOR_RED = "#EF4444"
COLOR_RED_HOVER = "#DC2626"
COLOR_BLUE = "#38BDF8"
COLOR_BLUE_HOVER = "#0EA5E9"
COLOR_AMBER = "#F59E0B"
COLOR_LOG_BG = "#080C10"


# =============================================================================
# Data Models & Persistence
# =============================================================================


def get_app_dir() -> Path:
    """Return a writable directory for config.json and state.json."""
    if getattr(sys, "frozen", False):
        candidate = Path(sys.executable).resolve().parent
    else:
        candidate = Path(__file__).resolve().parent

    try:
        probe = candidate / ".gmb_write_test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink(missing_ok=True)
        return candidate
    except OSError:
        fallback = Path(os.environ.get("APPDATA", Path.home())) / APP_NAME
        fallback.mkdir(parents=True, exist_ok=True)
        return fallback


APP_DIR = get_app_dir()
CONFIG_PATH = APP_DIR / "config.json"
STATE_PATH = APP_DIR / "state.json"


def normalize_process_name(name: str) -> str:
    """Normalize process name to stripped lowercase, adding .exe when omitted."""
    cleaned = name.strip().lower()
    if not cleaned:
        return ""
    if "." not in cleaned and " " not in cleaned:
        cleaned = f"{cleaned}.exe"
    return cleaned


def normalize_list(items: Iterable[str], as_process: bool = False) -> List[str]:
    """Deduplicate while preserving order."""
    seen: Set[str] = set()
    result: List[str] = []
    for raw in items:
        item = normalize_process_name(raw) if as_process else raw.strip()
        key = item.lower()
        if item and key not in seen:
            seen.add(key)
            result.append(item)
    return result


@dataclass
class BoosterConfig:
    kill_list: List[str] = field(default_factory=lambda: list(DEFAULT_KILL_LIST))
    user_whitelist: List[str] = field(default_factory=lambda: list(DEFAULT_USER_WHITELIST))
    target_services: List[str] = field(default_factory=lambda: list(DEFAULT_TARGET_SERVICES))
    switch_power_plan: bool = True
    trim_ram: bool = True
    pause_services: bool = True
    force_kill_fallback: bool = True
    terminate_timeout_sec: float = 2.0

    @classmethod
    def load(cls, path: Path = CONFIG_PATH) -> "BoosterConfig":
        if not path.exists():
            cfg = cls()
            cfg.save(path)
            return cfg
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            return cls(
                kill_list=normalize_list(data.get("kill_list", DEFAULT_KILL_LIST), as_process=True),
                user_whitelist=normalize_list(
                    data.get("user_whitelist", DEFAULT_USER_WHITELIST), as_process=True
                ),
                target_services=normalize_list(
                    data.get("target_services", DEFAULT_TARGET_SERVICES), as_process=False
                ),
                switch_power_plan=bool(data.get("switch_power_plan", True)),
                trim_ram=bool(data.get("trim_ram", True)),
                pause_services=bool(data.get("pause_services", True)),
                force_kill_fallback=bool(data.get("force_kill_fallback", True)),
                terminate_timeout_sec=max(
                    0.5, min(10.0, float(data.get("terminate_timeout_sec", 2.0)))
                ),
            )
        except (OSError, ValueError, TypeError):
            cfg = cls()
            cfg.save(path)
            return cfg

    def save(self, path: Path = CONFIG_PATH) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")


@dataclass
class RecoveryState:
    active: bool = False
    previous_power_plan_guid: Optional[str] = None
    previous_power_plan_name: Optional[str] = None
    stopped_services: List[str] = field(default_factory=list)
    terminated_apps: List[str] = field(default_factory=list)
    activated_at: Optional[str] = None

    @classmethod
    def load(cls, path: Path = STATE_PATH) -> "RecoveryState":
        if not path.exists():
            return cls()
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            return cls(
                active=bool(data.get("active", False)),
                previous_power_plan_guid=data.get("previous_power_plan_guid"),
                previous_power_plan_name=data.get("previous_power_plan_name"),
                stopped_services=list(data.get("stopped_services", [])),
                terminated_apps=list(data.get("terminated_apps", [])),
                activated_at=data.get("activated_at"),
            )
        except (OSError, ValueError, TypeError):
            return cls()

    def save(self, path: Path = STATE_PATH) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")

    def clear(self, path: Path = STATE_PATH) -> None:
        self.active = False
        self.previous_power_plan_guid = None
        self.previous_power_plan_name = None
        self.stopped_services = []
        self.terminated_apps = []
        self.activated_at = None
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass


# =============================================================================
# Windows Privilege & System Helpers
# =============================================================================


def is_admin() -> bool:
    """Return True if the current process has Administrator privileges."""
    if not IS_WINDOWS:
        return False
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def relaunch_as_admin() -> Tuple[bool, str]:
    """
    Re-launch the current script or frozen executable with UAC elevation.
    Returns (launched, message).
    """
    if not IS_WINDOWS:
        return False, "Non-Windows platform detected; UAC elevation skipped."

    try:
        executable = sys.executable
        if getattr(sys, "frozen", False):
            params = subprocess.list2cmdline(sys.argv[1:] + ["--elevated-attempt"])
        else:
            script_path = os.path.abspath(sys.argv[0])
            params = subprocess.list2cmdline([script_path, *sys.argv[1:], "--elevated-attempt"])

        ret = ctypes.windll.shell32.ShellExecuteW(None, "runas", executable, params, None, 1)
        if int(ret) > 32:
            return True, "UAC elevation prompt accepted."
        return False, f"UAC elevation declined or failed (ShellExecuteW code {ret})."
    except Exception as exc:
        return False, f"Failed to trigger UAC elevation: {exc}"


def run_hidden(cmd: List[str], timeout: int = 15) -> subprocess.CompletedProcess:
    """Execute a subprocess without flashing a console window on Windows."""
    kwargs: Dict[str, object] = {
        "capture_output": True,
        "text": True,
        "encoding": "utf-8",
        "errors": "replace",
        "timeout": timeout,
    }
    if IS_WINDOWS:
        startupinfo = subprocess.STARTUPINFO()
        startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        kwargs["startupinfo"] = startupinfo
        kwargs["creationflags"] = CREATE_NO_WINDOW
    return subprocess.run(cmd, **kwargs)  # type: ignore[arg-type]


def get_active_power_plan() -> Tuple[Optional[str], str]:
    """Return (guid, friendly_name) for the currently active Windows power plan."""
    if not IS_WINDOWS:
        return None, "Unavailable (Non-Windows)"
    try:
        result = run_hidden(["powercfg", "/getactivescheme"])
        output = (result.stdout or "").strip()
        match = GUID_REGEX.search(output)
        if not match:
            return None, "Unknown"
        guid = match.group(1).lower()
        name_match = re.search(r"\(([^)]+)\)", output)
        name = name_match.group(1).strip() if name_match else guid
        return guid, name
    except Exception:
        return None, "Unknown"


def list_power_plans() -> List[Tuple[str, str]]:
    """Return list of (guid, friendly_name) for all installed Windows power plans."""
    if not IS_WINDOWS:
        return []
    plans: List[Tuple[str, str]] = []
    try:
        result = run_hidden(["powercfg", "/list"])
        for line in (result.stdout or "").splitlines():
            match = GUID_REGEX.search(line)
            if not match:
                continue
            guid = match.group(1).lower()
            name_match = re.search(r"\(([^)]+)\)", line)
            name = name_match.group(1).strip() if name_match else guid
            plans.append((guid, name))
    except Exception:
        pass
    return plans


def set_power_plan(guid: str) -> Tuple[bool, str]:
    """Activate a Windows power plan by GUID."""
    if not IS_WINDOWS:
        return False, "Non-Windows platform."
    try:
        result = run_hidden(["powercfg", "/setactive", guid])
        if result.returncode == 0:
            return True, f"Activated power scheme {guid}."
        err = (result.stderr or result.stdout or "").strip()
        return False, err or f"powercfg exited with code {result.returncode}."
    except Exception as exc:
        return False, str(exc)


def activate_boost_power_plan(log: Callable[[str, str], None]) -> Tuple[bool, Optional[str], str]:
    """
    Switch to Ultimate Performance (creating once if absent).
    Falls back cleanly to High Performance if unsupported.
    """
    plans = list_power_plans()

    # 1. Reuse existing Ultimate Performance scheme to avoid duplicate clutter
    for guid, name in plans:
        if "ultimate performance" in name.lower() or guid == ULTIMATE_PERF_GUID:
            ok, msg = set_power_plan(guid)
            if ok:
                log("OK", f"Power plan switched to {name} ({guid}).")
                return True, guid, name
            log("WARN", f"Found Ultimate Performance ({guid}) but activation failed: {msg}")

    # 2. Duplicate Ultimate Performance scheme
    try:
        dup = run_hidden(["powercfg", "-duplicatescheme", ULTIMATE_PERF_GUID])
        dup_out = (dup.stdout or "") + " " + (dup.stderr or "")
        match = GUID_REGEX.search(dup_out)
        if dup.returncode == 0 and match:
            new_guid = match.group(1).lower()
            ok, msg = set_power_plan(new_guid)
            if ok:
                log("OK", f"Created and activated Ultimate Performance ({new_guid}).")
                return True, new_guid, "Ultimate Performance"
            log("WARN", f"Could not activate duplicated Ultimate Performance: {msg}")
        else:
            log(
                "WARN",
                f"Ultimate Performance unavailable on this system; falling back to High Performance.",
            )
    except Exception as exc:
        log("WARN", f"Error creating Ultimate Performance scheme: {exc}")

    # 3. Fallback: existing High Performance scheme
    plans = list_power_plans()
    for guid, name in plans:
        if guid == HIGH_PERF_GUID or "high performance" in name.lower():
            ok, msg = set_power_plan(guid)
            if ok:
                log("OK", f"Power plan switched to fallback {name} ({guid}).")
                return True, guid, name
            log("WARN", f"Failed to activate High Performance ({guid}): {msg}")

    # 4. Duplicate High Performance if hidden (common on Modern Standby laptops)
    try:
        dup = run_hidden(["powercfg", "-duplicatescheme", HIGH_PERF_GUID])
        dup_out = (dup.stdout or "") + " " + (dup.stderr or "")
        match = GUID_REGEX.search(dup_out)
        if dup.returncode == 0 and match:
            new_guid = match.group(1).lower()
            ok, msg = set_power_plan(new_guid)
            if ok:
                log("OK", f"Created and activated High Performance fallback ({new_guid}).")
                return True, new_guid, "High Performance"
            log("WARN", f"Could not activate duplicated High Performance: {msg}")
    except Exception as exc:
        log("WARN", f"Error creating High Performance scheme: {exc}")

    log("ERROR", "Unable to activate Ultimate or High Performance power plan.")
    return False, None, "Unchanged"


# =============================================================================
# Core Optimization Engine
# =============================================================================


class GameModeEngine:
    """Thread-safe Windows optimization and restoration engine."""

    def __init__(self, log_callback: Callable[[str, str], None]) -> None:
        self._log = log_callback
        self._lock = threading.Lock()
        self.state = RecoveryState.load()
        self._self_pid = os.getpid()
        self._parent_pid = os.getppid()

        # Prepare 64-bit safe ctypes bindings for EmptyWorkingSet
        self._empty_working_set = None
        if IS_WINDOWS:
            try:
                kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
                psapi = ctypes.WinDLL("psapi", use_last_error=True)

                kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
                kernel32.OpenProcess.restype = wintypes.HANDLE
                kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
                kernel32.CloseHandle.restype = wintypes.BOOL

                trim_fn = getattr(psapi, "EmptyWorkingSet", None) or getattr(
                    kernel32, "K32EmptyWorkingSet", None
                )
                if trim_fn is not None:
                    trim_fn.argtypes = [wintypes.HANDLE]
                    trim_fn.restype = wintypes.BOOL
                self._kernel32 = kernel32
                self._empty_working_set = trim_fn
            except Exception:
                self._kernel32 = None
                self._empty_working_set = None

    @property
    def is_active(self) -> bool:
        return self.state.active

    def _is_game_path(self, exe_path: Optional[str]) -> bool:
        if not exe_path:
            return False
        lowered = exe_path.lower()
        return any(marker in lowered for marker in GAME_PATH_MARKERS)

    def _check_protection(
        self,
        proc_name: str,
        pid: int,
        exe_path: Optional[str],
        user_whitelist: Set[str],
    ) -> Optional[str]:
        """Return protection reason string if process must NOT be terminated, else None."""
        if pid in (0, 4, self._self_pid, self._parent_pid):
            return "core/self PID"
        lowered = proc_name.lower()
        if lowered in CRITICAL_SYSTEM_WHITELIST:
            return "system/driver/anti-cheat whitelist"
        if lowered in user_whitelist:
            return "custom user whitelist"
        if self._is_game_path(exe_path):
            return "detected game executable"
        return None

    def enable_game_mode(self, config: BoosterConfig) -> Dict[str, object]:
        """Run all enabled optimization stages safely and record rollback state."""
        with self._lock:
            if self.state.active:
                self._log("WARN", "Game Mode is already active.")
                return {"ok": True, "already_active": True}

            summary: Dict[str, object] = {
                "ok": True,
                "closed_count": 0,
                "skipped_count": 0,
                "stopped_services": 0,
                "freed_mb": 0.0,
                "power_plan": "Unchanged",
            }

            self._log("INFO", "Enabling Game Mode...")
            if not is_admin() and IS_WINDOWS:
                self._log(
                    "WARN",
                    "Running without Administrator privileges. Some actions may be denied.",
                )

            # Save baseline state for rollback before modifying anything
            prev_guid, prev_name = get_active_power_plan()
            self.state = RecoveryState(
                active=True,
                previous_power_plan_guid=prev_guid,
                previous_power_plan_name=prev_name,
                stopped_services=[],
                terminated_apps=[],
                activated_at=datetime.now().isoformat(timespec="seconds"),
            )
            self.state.save()
            if prev_guid:
                self._log("INFO", f"Saved previous power plan: {prev_name} ({prev_guid}).")

            # Stage 1: Switch Power Plan
            if config.switch_power_plan:
                ok, _, active_name = activate_boost_power_plan(self._log)
                summary["power_plan"] = active_name if ok else prev_name
            else:
                self._log("INFO", "Power plan switching disabled in settings.")
                summary["power_plan"] = prev_name

            # Stage 2: Safely close non-essential background apps
            closed, skipped = self._close_target_processes(config)
            summary["closed_count"] = closed
            summary["skipped_count"] = skipped

            # Stage 3: Pause safe non-essential Windows services
            if config.pause_services:
                stopped = self._stop_target_services(config.target_services)
                summary["stopped_services"] = stopped
            else:
                self._log("INFO", "Background service pausing disabled in settings.")

            # Stage 4: Trim unused RAM working sets
            if config.trim_ram:
                freed_mb = self._trim_working_sets()
                summary["freed_mb"] = freed_mb
            else:
                self._log("INFO", "RAM working-set trimming disabled in settings.")

            self.state.save()
            self._log(
                "OK",
                f"Game Mode ACTIVE — closed {closed} app(s), paused "
                f"{summary['stopped_services']} service(s), freed {summary['freed_mb']:.1f} MB RAM.",
            )
            return summary

    def disable_game_mode(self, reason: str = "User toggled off") -> Dict[str, object]:
        """Restore previous power plan and restart every stopped Windows service."""
        with self._lock:
            if not self.state.active and not self.state.previous_power_plan_guid and not self.state.stopped_services:
                return {"ok": True, "restored_services": 0, "power_plan_restored": False}

            self._log("INFO", f"Disabling Game Mode ({reason})...")
            power_restored = False
            services_restored = 0

            # Restore power plan first
            prev_guid = self.state.previous_power_plan_guid
            prev_name = self.state.previous_power_plan_name or prev_guid or "previous plan"
            if prev_guid and IS_WINDOWS:
                ok, msg = set_power_plan(prev_guid)
                if ok:
                    power_restored = True
                    self._log("OK", f"Restored power plan: {prev_name} ({prev_guid}).")
                else:
                    self._log("ERROR", f"Failed to restore power plan {prev_guid}: {msg}")

            # Restart stopped services in reverse order
            for svc_name in reversed(self.state.stopped_services):
                if self._start_service(svc_name):
                    services_restored += 1

            self.state.clear()
            self._log(
                "OK",
                f"Game Mode DISABLED — power plan restored: {'Yes' if power_restored else 'No'}, "
                f"restarted {services_restored} service(s).",
            )
            return {
                "ok": True,
                "restored_services": services_restored,
                "power_plan_restored": power_restored,
            }

    def _close_target_processes(self, config: BoosterConfig) -> Tuple[int, int]:
        kill_targets = {normalize_process_name(p) for p in config.kill_list if p.strip()}
        user_whitelist = {normalize_process_name(p) for p in config.user_whitelist if p.strip()}

        if not kill_targets:
            self._log("INFO", "Kill list is empty; no background apps targeted.")
            return 0, 0

        closed_count = 0
        skipped_count = 0
        pending_procs: List[Tuple[psutil.Process, str]] = []
        logged_skips: Set[str] = set()

        for proc in psutil.process_iter(["pid", "name", "exe"]):
            try:
                pid = int(proc.info.get("pid") or 0)
                name = str(proc.info.get("name") or "")
                exe_path = proc.info.get("exe")
                lowered = name.lower()

                if not lowered or lowered not in kill_targets:
                    continue

                reason = self._check_protection(name, pid, exe_path, user_whitelist)
                if reason is not None:
                    skipped_count += 1
                    if lowered not in logged_skips:
                        logged_skips.add(lowered)
                        self._log("SKIP", f"Protected {name} ({reason}).")
                    continue

                proc.terminate()
                pending_procs.append((proc, name))
            except psutil.NoSuchProcess:
                continue
            except psutil.AccessDenied:
                skipped_count += 1
                name = str(proc.info.get("name") or f"PID {proc.pid}")
                if name.lower() not in logged_skips:
                    logged_skips.add(name.lower())
                    self._log("WARN", f"Access denied terminating {name} (skipped).")
            except (psutil.ZombieProcess, OSError) as exc:
                self._log("WARN", f"Skipped process PID {proc.pid}: {exc}")

        if not pending_procs:
            self._log("INFO", "No targeted background apps were currently running.")
            return closed_count, skipped_count

        # Wait gracefully for terminate() to complete
        procs_only = [p for p, _ in pending_procs]
        names_by_pid = {p.pid: n for p, n in pending_procs}
        gone, alive = psutil.wait_procs(procs_only, timeout=config.terminate_timeout_sec)

        closed_names: List[str] = []
        for proc in gone:
            closed_count += 1
            pname = names_by_pid.get(proc.pid, f"PID {proc.pid}")
            closed_names.append(pname)
            self._log("OK", f"Closed {pname} (PID {proc.pid}).")

        # Escalate to force-kill only for survivors if enabled
        for proc in alive:
            pname = names_by_pid.get(proc.pid, f"PID {proc.pid}")
            if not config.force_kill_fallback:
                skipped_count += 1
                self._log("SKIP", f"{pname} did not close in time (force-kill disabled).")
                continue
            try:
                proc.kill()
                proc.wait(timeout=1.5)
                closed_count += 1
                closed_names.append(pname)
                self._log("OK", f"Force-closed unresponsive {pname} (PID {proc.pid}).")
            except psutil.NoSuchProcess:
                closed_count += 1
            except psutil.AccessDenied:
                skipped_count += 1
                self._log("WARN", f"Access denied force-closing {pname}.")
            except (psutil.TimeoutExpired, OSError) as exc:
                skipped_count += 1
                self._log("ERROR", f"Failed to stop {pname}: {exc}")

        self.state.terminated_apps = normalize_list(closed_names, as_process=True)
        return closed_count, skipped_count

    def _stop_target_services(self, service_names: List[str]) -> int:
        if not IS_WINDOWS:
            self._log("INFO", "Service pausing skipped on non-Windows platform.")
            return 0

        stopped_count = 0
        for raw_name in service_names:
            svc_name = raw_name.strip()
            if not svc_name:
                continue
            if svc_name.lower() in CRITICAL_SERVICES_WHITELIST:
                self._log("SKIP", f"Protected Windows service '{svc_name}' (whitelist).")
                continue

            try:
                svc = psutil.win_service_get(svc_name)
                status = (svc.status() or "").lower()
                if status != "running":
                    self._log("INFO", f"Service '{svc_name}' is not running ({status}); skipped.")
                    continue
            except psutil.NoSuchProcess:
                self._log("INFO", f"Service '{svc_name}' not found on this PC; skipped.")
                continue
            except (psutil.AccessDenied, OSError) as exc:
                self._log("WARN", f"Cannot inspect service '{svc_name}': {exc}")
                continue

            try:
                result = run_hidden(["sc", "stop", svc_name], timeout=15)
                if result.returncode == 0 or "STOP_PENDING" in (result.stdout or ""):
                    self.state.stopped_services.append(svc_name)
                    self.state.save()
                    stopped_count += 1
                    self._log("OK", f"Paused service '{svc_name}'.")
                else:
                    detail = (result.stdout or result.stderr or "").strip().replace("\n", " ")
                    self._log("WARN", f"Could not pause service '{svc_name}': {detail[:120]}")
            except Exception as exc:
                self._log("ERROR", f"Error pausing service '{svc_name}': {exc}")

        return stopped_count

    def _start_service(self, svc_name: str) -> bool:
        if not IS_WINDOWS:
            return False
        try:
            result = run_hidden(["sc", "start", svc_name], timeout=15)
            out = (result.stdout or "") + " " + (result.stderr or "")
            if result.returncode == 0 or "already been started" in out.lower() or "1056" in out:
                self._log("OK", f"Restarted service '{svc_name}'.")
                return True
            detail = out.strip().replace("\n", " ")
            self._log("WARN", f"Failed to restart service '{svc_name}': {detail[:120]}")
            return False
        except Exception as exc:
            self._log("ERROR", f"Error restarting service '{svc_name}': {exc}")
            return False

    def _trim_working_sets(self) -> float:
        """Safely trim unused process RAM working sets via Windows EmptyWorkingSet."""
        gc.collect()
        if not IS_WINDOWS or self._empty_working_set is None or self._kernel32 is None:
            self._log("INFO", "RAM working-set trim unavailable on this platform.")
            return 0.0

        before_used = psutil.virtual_memory().used
        trimmed = 0
        skipped = 0

        for proc in psutil.process_iter(["pid", "name"]):
            pid = int(proc.info.get("pid") or 0)
            name = str(proc.info.get("name") or "").lower()
            if pid in (0, 4, self._self_pid) or name in NO_TRIM_PROCESSES:
                skipped += 1
                continue

            handle = None
            try:
                handle = self._kernel32.OpenProcess(
                    PROCESS_SET_QUOTA | PROCESS_QUERY_LIMITED_INFORMATION, False, pid
                )
                if not handle:
                    skipped += 1
                    continue
                if self._empty_working_set(handle):
                    trimmed += 1
                else:
                    skipped += 1
            except Exception:
                skipped += 1
            finally:
                if handle:
                    try:
                        self._kernel32.CloseHandle(handle)
                    except Exception:
                        pass

        time.sleep(0.25)
        after_used = psutil.virtual_memory().used
        freed_mb = max(0.0, (before_used - after_used) / (1024 * 1024))
        self._log(
            "OK",
            f"Trimmed RAM working sets across {trimmed} process(es) "
            f"(skipped {skipped} protected/locked). Freed ~{freed_mb:.1f} MB.",
        )
        return freed_mb


# =============================================================================
# GUI Application (customtkinter)
# =============================================================================


class GameModeBoosterApp(ctk.CTk):
    """Sleek dark gaming desktop UI for GameModeBooster."""

    def __init__(self, admin_active: bool) -> None:
        super().__init__()

        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("dark-blue")

        self.title(f"{APP_NAME} v{APP_VERSION}")
        self.geometry("1020x740")
        self.minsize(880, 640)
        self.configure(fg_color=COLOR_BG)

        self._admin_active = admin_active
        self._busy = False
        self._shutting_down = False
        self._event_queue: queue.Queue[Tuple[str, object]] = queue.Queue()

        self.config_data = BoosterConfig.load()
        self.engine = GameModeEngine(self._enqueue_log)

        self._build_ui()
        self._load_config_into_widgets()

        self.protocol("WM_DELETE_WINDOW", self._on_close)
        atexit.register(self._atexit_restore)

        self.after(75, self._drain_queue)
        self.after(2000, self._refresh_metrics)

        self._enqueue_log(
            "INFO",
            f"{APP_NAME} v{APP_VERSION} started "
            f"({'Administrator' if self._admin_active else 'Limited Mode'}).",
        )
        self._enqueue_log("INFO", f"Config file: {CONFIG_PATH}")
        if not self._admin_active and IS_WINDOWS:
            self._enqueue_log(
                "WARN",
                "Not running elevated. Power plan & service controls may require Admin rights.",
            )

        # Automatic crash recovery if previous session left Game Mode engaged
        if self.engine.state.active or self.engine.state.previous_power_plan_guid or self.engine.state.stopped_services:
            self._enqueue_log(
                "WARN",
                "Detected un-restored session state from a previous run. Restoring defaults now...",
            )
            self._run_worker(lambda: self.engine.disable_game_mode("crash recovery"), is_enable=False)
        else:
            self._refresh_metrics()

    # ------------------------------------------------------------------ UI Build
    def _build_ui(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        # Top header bar
        header = ctk.CTkFrame(
            self,
            fg_color=COLOR_PANEL,
            corner_radius=0,
            border_width=0,
            height=68,
        )
        header.grid(row=0, column=0, sticky="ew")
        header.grid_columnconfigure(0, weight=1)

        title_wrap = ctk.CTkFrame(header, fg_color="transparent")
        title_wrap.grid(row=0, column=0, sticky="w", padx=24, pady=12)

        ctk.CTkLabel(
            title_wrap,
            text=APP_NAME,
            font=ctk.CTkFont(family="Segoe UI", size=22, weight="bold"),
            text_color=COLOR_TEXT,
        ).pack(anchor="w")
        ctk.CTkLabel(
            title_wrap,
            text="Windows 10/11 Performance & Background Process Manager",
            font=ctk.CTkFont(family="Segoe UI", size=12),
            text_color=COLOR_MUTED,
        ).pack(anchor="w")

        priv_color = COLOR_GREEN if self._admin_active else COLOR_AMBER
        priv_text = "Administrator" if self._admin_active else "Limited Mode"
        self.priv_label = ctk.CTkLabel(
            header,
            text=priv_text,
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            text_color=priv_color,
            fg_color=COLOR_SURFACE,
            corner_radius=8,
            padx=14,
            pady=6,
        )
        self.priv_label.grid(row=0, column=1, sticky="e", padx=24, pady=12)

        # Subtle bottom divider under header
        divider = ctk.CTkFrame(self, fg_color=COLOR_BORDER, height=1, corner_radius=0)
        divider.grid(row=0, column=0, sticky="sew")

        # Main tabbed workspace
        self.tabs = ctk.CTkTabview(
            self,
            fg_color=COLOR_BG,
            segmented_button_fg_color=COLOR_PANEL,
            segmented_button_selected_color=COLOR_SURFACE,
            segmented_button_selected_hover_color=COLOR_BORDER,
            segmented_button_unselected_color=COLOR_PANEL,
            segmented_button_unselected_hover_color=COLOR_SURFACE,
            text_color=COLOR_TEXT,
            text_color_disabled=COLOR_MUTED,
            corner_radius=12,
        )
        self.tabs.grid(row=1, column=0, sticky="nsew", padx=20, pady=(12, 18))

        self.tab_dashboard = self.tabs.add("Dashboard")
        self.tab_settings = self.tabs.add("Settings & Lists")

        self._build_dashboard_tab()
        self._build_settings_tab()

    def _build_dashboard_tab(self) -> None:
        tab = self.tab_dashboard
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_rowconfigure(2, weight=1)

        # Hero control card
        hero = ctk.CTkFrame(
            tab,
            fg_color=COLOR_PANEL,
            corner_radius=14,
            border_width=1,
            border_color=COLOR_BORDER,
        )
        hero.grid(row=0, column=0, sticky="ew", padx=4, pady=(8, 12))
        hero.grid_columnconfigure(0, weight=1)

        status_col = ctk.CTkFrame(hero, fg_color="transparent")
        status_col.grid(row=0, column=0, sticky="w", padx=24, pady=22)

        self.status_caption = ctk.CTkLabel(
            status_col,
            text="CURRENT STATE",
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            text_color=COLOR_MUTED,
        )
        self.status_caption.pack(anchor="w")

        self.status_label = ctk.CTkLabel(
            status_col,
            text="Normal Mode — Ready to Boost",
            font=ctk.CTkFont(family="Segoe UI", size=24, weight="bold"),
            text_color=COLOR_TEXT,
        )
        self.status_label.pack(anchor="w", pady=(2, 4))

        self.status_sublabel = ctk.CTkLabel(
            status_col,
            text="Protects Windows core processes, GPU & audio drivers, anti-cheat, and active games.",
            font=ctk.CTkFont(family="Segoe UI", size=12),
            text_color=COLOR_MUTED,
        )
        self.status_sublabel.pack(anchor="w")

        self.toggle_btn = ctk.CTkButton(
            hero,
            text="ENABLE GAME MODE",
            font=ctk.CTkFont(family="Segoe UI", size=15, weight="bold"),
            width=260,
            height=64,
            corner_radius=12,
            fg_color=COLOR_GREEN,
            hover_color=COLOR_GREEN_HOVER,
            text_color="#06281E",
            command=self._on_toggle_clicked,
        )
        self.toggle_btn.grid(row=0, column=1, sticky="e", padx=24, pady=22)

        # Compact live metrics row
        metrics_frame = ctk.CTkFrame(tab, fg_color="transparent")
        metrics_frame.grid(row=1, column=0, sticky="ew", padx=4, pady=(0, 12))
        for i in range(4):
            metrics_frame.grid_columnconfigure(i, weight=1, uniform="metric")

        self.metric_ram = self._create_metric_card(metrics_frame, 0, "RAM Usage", "—")
        self.metric_free = self._create_metric_card(metrics_frame, 1, "Available RAM", "—")
        self.metric_plan = self._create_metric_card(metrics_frame, 2, "Active Power Plan", "—")
        self.metric_procs = self._create_metric_card(metrics_frame, 3, "Running Processes", "—")

        # Live activity log panel
        log_card = ctk.CTkFrame(
            tab,
            fg_color=COLOR_PANEL,
            corner_radius=14,
            border_width=1,
            border_color=COLOR_BORDER,
        )
        log_card.grid(row=2, column=0, sticky="nsew", padx=4, pady=(0, 4))
        log_card.grid_columnconfigure(0, weight=1)
        log_card.grid_rowconfigure(1, weight=1)

        log_header = ctk.CTkFrame(log_card, fg_color="transparent")
        log_header.grid(row=0, column=0, sticky="ew", padx=16, pady=(12, 6))
        log_header.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            log_header,
            text="Live Activity Log",
            font=ctk.CTkFont(family="Segoe UI", size=14, weight="bold"),
            text_color=COLOR_TEXT,
        ).grid(row=0, column=0, sticky="w")

        btn_row = ctk.CTkFrame(log_header, fg_color="transparent")
        btn_row.grid(row=0, column=1, sticky="e")

        ctk.CTkButton(
            btn_row,
            text="Save Log",
            width=92,
            height=30,
            corner_radius=7,
            fg_color=COLOR_SURFACE,
            hover_color=COLOR_BORDER,
            text_color=COLOR_TEXT,
            font=ctk.CTkFont(size=12),
            command=self._save_log,
        ).pack(side="left", padx=(0, 8))

        ctk.CTkButton(
            btn_row,
            text="Clear",
            width=72,
            height=30,
            corner_radius=7,
            fg_color=COLOR_SURFACE,
            hover_color=COLOR_BORDER,
            text_color=COLOR_TEXT,
            font=ctk.CTkFont(size=12),
            command=self._clear_log,
        ).pack(side="left")

        self.log_box = ctk.CTkTextbox(
            log_card,
            fg_color=COLOR_LOG_BG,
            text_color=COLOR_TEXT,
            font=ctk.CTkFont(family="Consolas", size=12),
            corner_radius=10,
            border_width=1,
            border_color=COLOR_BORDER,
            wrap="word",
            state="disabled",
        )
        self.log_box.grid(row=1, column=0, sticky="nsew", padx=16, pady=(0, 14))

        # Configure semantic log colors
        tb = self.log_box._textbox  # noqa: SLF001
        tb.tag_config("TIME", foreground="#64748B")
        tb.tag_config("INFO", foreground=COLOR_BLUE)
        tb.tag_config("OK", foreground=COLOR_GREEN)
        tb.tag_config("SKIP", foreground="#A78BFA")
        tb.tag_config("WARN", foreground=COLOR_AMBER)
        tb.tag_config("ERROR", foreground=COLOR_RED)

    def _create_metric_card(
        self, parent: ctk.CTkFrame, column: int, label: str, initial: str
    ) -> ctk.CTkLabel:
        card = ctk.CTkFrame(
            parent,
            fg_color=COLOR_PANEL,
            corner_radius=12,
            border_width=1,
            border_color=COLOR_BORDER,
        )
        padx = (0, 8) if column < 3 else (0, 0)
        card.grid(row=0, column=column, sticky="ew", padx=padx)

        ctk.CTkLabel(
            card,
            text=label,
            font=ctk.CTkFont(family="Segoe UI", size=11),
            text_color=COLOR_MUTED,
        ).pack(anchor="w", padx=16, pady=(12, 2))

        val_label = ctk.CTkLabel(
            card,
            text=initial,
            font=ctk.CTkFont(family="Segoe UI", size=16, weight="bold"),
            text_color=COLOR_TEXT,
        )
        val_label.pack(anchor="w", padx=16, pady=(0, 12))
        return val_label

    def _build_settings_tab(self) -> None:
        tab = self.tab_settings
        tab.grid_columnconfigure((0, 1, 2), weight=1, uniform="list")
        tab.grid_rowconfigure(1, weight=1)

        # Optimization switches row
        opts_card = ctk.CTkFrame(
            tab,
            fg_color=COLOR_PANEL,
            corner_radius=12,
            border_width=1,
            border_color=COLOR_BORDER,
        )
        opts_card.grid(row=0, column=0, columnspan=3, sticky="ew", padx=4, pady=(8, 12))

        self.sw_power = ctk.CTkSwitch(
            opts_card,
            text="Switch Power Plan (Ultimate / High)",
            progress_color=COLOR_GREEN,
            font=ctk.CTkFont(size=12),
        )
        self.sw_power.pack(side="left", padx=16, pady=14)

        self.sw_ram = ctk.CTkSwitch(
            opts_card,
            text="Trim RAM Working Sets",
            progress_color=COLOR_GREEN,
            font=ctk.CTkFont(size=12),
        )
        self.sw_ram.pack(side="left", padx=16, pady=14)

        self.sw_services = ctk.CTkSwitch(
            opts_card,
            text="Pause Background Services",
            progress_color=COLOR_GREEN,
            font=ctk.CTkFont(size=12),
        )
        self.sw_services.pack(side="left", padx=16, pady=14)

        self.sw_force = ctk.CTkSwitch(
            opts_card,
            text="Force-Kill Unresponsive",
            progress_color=COLOR_GREEN,
            font=ctk.CTkFont(size=12),
        )
        self.sw_force.pack(side="left", padx=16, pady=14)

        # Three editable lists side by side
        self.txt_kill = self._create_list_editor(
            tab,
            col=0,
            title="Kill List (1 process per line)",
            subtitle="Closed when Game Mode turns ON.",
        )
        self.txt_whitelist = self._create_list_editor(
            tab,
            col=1,
            title="Custom Whitelist (1 per line)",
            subtitle="Always protected alongside system core.",
        )
        self.txt_services = self._create_list_editor(
            tab,
            col=2,
            title="Services to Pause (1 per line)",
            subtitle="Stopped on ON, restarted on OFF/exit.",
        )

        # Immutable system whitelist note + action buttons
        footer = ctk.CTkFrame(tab, fg_color="transparent")
        footer.grid(row=2, column=0, columnspan=3, sticky="ew", padx=4, pady=(12, 4))
        footer.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            footer,
            text=(
                f"{len(CRITICAL_SYSTEM_WHITELIST)} core Windows, GPU, audio, anti-cheat & Steam "
                f"processes are permanently locked in the system whitelist."
            ),
            font=ctk.CTkFont(size=12),
            text_color=COLOR_MUTED,
        ).grid(row=0, column=0, sticky="w")

        actions = ctk.CTkFrame(footer, fg_color="transparent")
        actions.grid(row=0, column=1, sticky="e")

        ctk.CTkButton(
            actions,
            text="View Locked List",
            width=128,
            height=36,
            corner_radius=8,
            fg_color=COLOR_SURFACE,
            hover_color=COLOR_BORDER,
            text_color=COLOR_TEXT,
            command=self._show_locked_whitelist,
        ).pack(side="left", padx=(0, 8))

        ctk.CTkButton(
            actions,
            text="Open Folder",
            width=106,
            height=36,
            corner_radius=8,
            fg_color=COLOR_SURFACE,
            hover_color=COLOR_BORDER,
            text_color=COLOR_TEXT,
            command=self._open_config_folder,
        ).pack(side="left", padx=(0, 8))

        ctk.CTkButton(
            actions,
            text="Reset Defaults",
            width=116,
            height=36,
            corner_radius=8,
            fg_color=COLOR_SURFACE,
            hover_color=COLOR_BORDER,
            text_color=COLOR_AMBER,
            command=self._reset_defaults,
        ).pack(side="left", padx=(0, 8))

        ctk.CTkButton(
            actions,
            text="Save Config",
            width=120,
            height=36,
            corner_radius=8,
            fg_color=COLOR_BLUE,
            hover_color=COLOR_BLUE_HOVER,
            text_color="#05202E",
            font=ctk.CTkFont(weight="bold"),
            command=self._save_config_from_widgets,
        ).pack(side="left")

    def _create_list_editor(
        self, parent: ctk.CTkFrame, col: int, title: str, subtitle: str
    ) -> ctk.CTkTextbox:
        card = ctk.CTkFrame(
            parent,
            fg_color=COLOR_PANEL,
            corner_radius=12,
            border_width=1,
            border_color=COLOR_BORDER,
        )
        padx = (4, 6) if col == 0 else ((6, 6) if col == 1 else (6, 4))
        card.grid(row=1, column=col, sticky="nsew", padx=padx)
        card.grid_columnconfigure(0, weight=1)
        card.grid_rowconfigure(2, weight=1)

        ctk.CTkLabel(
            card,
            text=title,
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color=COLOR_TEXT,
        ).grid(row=0, column=0, sticky="w", padx=14, pady=(12, 0))

        ctk.CTkLabel(
            card,
            text=subtitle,
            font=ctk.CTkFont(size=11),
            text_color=COLOR_MUTED,
        ).grid(row=1, column=0, sticky="w", padx=14, pady=(2, 8))

        box = ctk.CTkTextbox(
            card,
            fg_color=COLOR_LOG_BG,
            text_color=COLOR_TEXT,
            font=ctk.CTkFont(family="Consolas", size=12),
            corner_radius=8,
            border_width=1,
            border_color=COLOR_BORDER,
            wrap="none",
        )
        box.grid(row=2, column=0, sticky="nsew", padx=14, pady=(0, 14))
        return box

    # ------------------------------------------------------------------ Config Sync
    def _load_config_into_widgets(self) -> None:
        self._set_textbox_lines(self.txt_kill, self.config_data.kill_list)
        self._set_textbox_lines(self.txt_whitelist, self.config_data.user_whitelist)
        self._set_textbox_lines(self.txt_services, self.config_data.target_services)

        for switch, val in (
            (self.sw_power, self.config_data.switch_power_plan),
            (self.sw_ram, self.config_data.trim_ram),
            (self.sw_services, self.config_data.pause_services),
            (self.sw_force, self.config_data.force_kill_fallback),
        ):
            switch.select() if val else switch.deselect()

    @staticmethod
    def _set_textbox_lines(box: ctk.CTkTextbox, lines: List[str]) -> None:
        box.delete("1.0", "end")
        box.insert("1.0", "\n".join(lines))

    @staticmethod
    def _get_textbox_lines(box: ctk.CTkTextbox) -> List[str]:
        raw = box.get("1.0", "end").splitlines()
        return [line.strip() for line in raw if line.strip()]

    def _save_config_from_widgets(self) -> None:
        new_kill = normalize_list(self._get_textbox_lines(self.txt_kill), as_process=True)
        new_wl = normalize_list(self._get_textbox_lines(self.txt_whitelist), as_process=True)
        new_svc = normalize_list(self._get_textbox_lines(self.txt_services), as_process=False)

        # Warn if user put permanently protected items in kill list
        blocked = [p for p in new_kill if p.lower() in CRITICAL_SYSTEM_WHITELIST]
        if blocked:
            self._enqueue_log(
                "WARN",
                f"Note: {', '.join(blocked)} will always be skipped (locked system whitelist).",
            )

        self.config_data = BoosterConfig(
            kill_list=new_kill,
            user_whitelist=new_wl,
            target_services=new_svc,
            switch_power_plan=bool(self.sw_power.get()),
            trim_ram=bool(self.sw_ram.get()),
            pause_services=bool(self.sw_services.get()),
            force_kill_fallback=bool(self.sw_force.get()),
            terminate_timeout_sec=self.config_data.terminate_timeout_sec,
        )
        try:
            self.config_data.save()
            self._load_config_into_widgets()
            self._enqueue_log("OK", f"Saved configuration to {CONFIG_PATH}.")
        except OSError as exc:
            self._enqueue_log("ERROR", f"Failed to save config.json: {exc}")
            messagebox.showerror(APP_NAME, f"Could not save configuration:\n{exc}")

    def _reset_defaults(self) -> None:
        if not messagebox.askyesno(
            APP_NAME,
            "Reset Kill List, Custom Whitelist, Services, and switches to defaults?",
        ):
            return
        self.config_data = BoosterConfig()
        self.config_data.save()
        self._load_config_into_widgets()
        self._enqueue_log("INFO", "Configuration reset to safe factory defaults.")

    def _open_config_folder(self) -> None:
        try:
            if IS_WINDOWS:
                os.startfile(str(APP_DIR))  # type: ignore[attr-defined]
            else:
                subprocess.Popen(["xdg-open", str(APP_DIR)])
        except Exception as exc:
            self._enqueue_log("WARN", f"Could not open config folder: {exc}")

    def _show_locked_whitelist(self) -> None:
        win = ctk.CTkToplevel(self)
        win.title("Locked System Whitelist")
        win.geometry("520x520")
        win.configure(fg_color=COLOR_BG)
        win.transient(self)

        ctk.CTkLabel(
            win,
            text="Permanently Protected Processes",
            font=ctk.CTkFont(size=16, weight="bold"),
            text_color=COLOR_TEXT,
        ).pack(anchor="w", padx=18, pady=(16, 4))

        ctk.CTkLabel(
            win,
            text="These Windows core, driver, anti-cheat, and Steam executables can never be closed.",
            font=ctk.CTkFont(size=12),
            text_color=COLOR_MUTED,
        ).pack(anchor="w", padx=18, pady=(0, 10))

        box = ctk.CTkTextbox(
            win,
            fg_color=COLOR_LOG_BG,
            text_color=COLOR_TEXT,
            font=ctk.CTkFont(family="Consolas", size=12),
            border_width=1,
            border_color=COLOR_BORDER,
        )
        box.pack(fill="both", expand=True, padx=18, pady=(0, 16))
        box.insert("1.0", "\n".join(sorted(CRITICAL_SYSTEM_WHITELIST)))
        box.configure(state="disabled")

    # ------------------------------------------------------------------ Actions & Threading
    def _on_toggle_clicked(self) -> None:
        if self._busy:
            return
        if self.engine.is_active:
            self._run_worker(lambda: self.engine.disable_game_mode("User toggled off"), is_enable=False)
        else:
            # Ensure latest unsaved switch toggles or list edits are persisted first
            self._save_config_from_widgets()
            cfg = self.config_data
            self._run_worker(lambda: self.engine.enable_game_mode(cfg), is_enable=True)

    def _run_worker(self, task: Callable[[], Dict[str, object]], is_enable: bool) -> None:
        self._busy = True
        self.toggle_btn.configure(
            state="disabled",
            text="BOOSTING..." if is_enable else "RESTORING...",
            fg_color=COLOR_SURFACE,
            text_color=COLOR_MUTED,
        )
        self.status_label.configure(
            text="Applying Game Mode optimizations..." if is_enable else "Restoring system state...",
            text_color=COLOR_BLUE,
        )

        def runner() -> None:
            try:
                result = task()
                self._event_queue.put(("DONE", result))
            except Exception as exc:
                self._enqueue_log("ERROR", f"Unexpected error: {exc}")
                self._event_queue.put(("DONE", {"ok": False}))

        threading.Thread(target=runner, daemon=True).start()

    def _enqueue_log(self, level: str, message: str) -> None:
        timestamp = datetime.now().strftime("%H:%M:%S")
        self._event_queue.put(("LOG", (timestamp, level.upper(), message)))

    def _drain_queue(self) -> None:
        if self._shutting_down:
            return
        while True:
            try:
                kind, payload = self._event_queue.get_nowait()
            except queue.Empty:
                break

            if kind == "LOG":
                timestamp, level, message = payload  # type: ignore[misc]
                self._append_log_line(timestamp, level, message)
            elif kind == "PLAN":
                self._update_plan_label(str(payload))
            elif kind == "DONE":
                self._busy = False
                self._sync_status_ui()
                self._refresh_metrics()

        self.after(75, self._drain_queue)

    def _append_log_line(self, timestamp: str, level: str, message: str) -> None:
        self.log_box.configure(state="normal")
        tb = self.log_box._textbox  # noqa: SLF001
        tag = level if level in ("INFO", "OK", "SKIP", "WARN", "ERROR") else "INFO"
        tb.insert("end", f"[{timestamp}] ", "TIME")
        tb.insert("end", f"{level:<5} ", tag)
        tb.insert("end", f"{message}\n")
        tb.see("end")
        self.log_box.configure(state="disabled")

    def _sync_status_ui(self) -> None:
        if self.engine.is_active:
            self.status_label.configure(
                text="Game Mode Active — Boost Engaged",
                text_color=COLOR_GREEN,
            )
            self.toggle_btn.configure(
                state="normal",
                text="DISABLE GAME MODE",
                fg_color=COLOR_RED,
                hover_color=COLOR_RED_HOVER,
                text_color="#FFFFFF",
            )
        else:
            self.status_label.configure(
                text="Normal Mode — Ready to Boost",
                text_color=COLOR_TEXT,
            )
            self.toggle_btn.configure(
                state="normal",
                text="ENABLE GAME MODE",
                fg_color=COLOR_GREEN,
                hover_color=COLOR_GREEN_HOVER,
                text_color="#06281E",
            )

    def _refresh_metrics(self) -> None:
        if self._shutting_down:
            return
        try:
            vm = psutil.virtual_memory()
            self.metric_ram.configure(text=f"{vm.percent:.1f}%")
            self.metric_free.configure(text=f"{vm.available / (1024 ** 3):.2f} GB")
            self.metric_procs.configure(text=str(len(psutil.pids())))
        except Exception:
            pass

        def fetch_plan() -> None:
            _, name = get_active_power_plan()
            self._event_queue.put(("PLAN", name))

        # Query powercfg asynchronously so the GUI never stalls
        if IS_WINDOWS and not self._busy:
            threading.Thread(target=fetch_plan, daemon=True).start()
        elif not IS_WINDOWS:
            self.metric_plan.configure(text="Preview OS")

        self.after(3000, self._refresh_metrics)

    def _update_plan_label(self, plan_name: str) -> None:
        if self._shutting_down:
            return
        short = plan_name if len(plan_name) <= 22 else f"{plan_name[:19]}..."
        self.metric_plan.configure(text=short)

    def _clear_log(self) -> None:
        self.log_box.configure(state="normal")
        self.log_box.delete("1.0", "end")
        self.log_box.configure(state="disabled")

    def _save_log(self) -> None:
        path = filedialog.asksaveasfilename(
            defaultextension=".txt",
            initialfile=f"gamemodebooster_log_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt",
            filetypes=[("Text files", "*.txt"), ("All files", "*.*")],
        )
        if not path:
            return
        try:
            Path(path).write_text(self.log_box.get("1.0", "end"), encoding="utf-8")
            self._enqueue_log("OK", f"Saved activity log to {path}.")
        except OSError as exc:
            self._enqueue_log("ERROR", f"Failed to export log: {exc}")

    # ------------------------------------------------------------------ Graceful Exit
    def _atexit_restore(self) -> None:
        if self.engine.is_active:
            try:
                self.engine.disable_game_mode("process exit")
            except Exception:
                pass

    def _on_close(self) -> None:
        self._shutting_down = True
        if self.engine.is_active:
            try:
                self.status_label.configure(
                    text="Restoring power plan and services before exit...",
                    text_color=COLOR_BLUE,
                )
                self.update_idletasks()
                self.engine.disable_game_mode("application closing")
            except Exception:
                pass
        self.destroy()


# =============================================================================
# Entry Point
# =============================================================================


def main() -> None:
    admin_active = is_admin()
    already_attempted = "--elevated-attempt" in sys.argv

    if IS_WINDOWS and not admin_active and not already_attempted:
        launched, msg = relaunch_as_admin()
        if launched:
            # Elevated child instance launched successfully; exit non-elevated instance.
            sys.exit(0)

        # User cancelled UAC or elevation failed: ask whether to proceed in Limited Mode
        temp_root = tk.Tk()
        temp_root.withdraw()
        proceed = messagebox.askyesno(
            APP_NAME,
            f"{msg}\n\n"
            "GameModeBooster needs Administrator privileges to switch power plans, "
            "pause services, and trim RAM.\n\n"
            "Continue in Limited Mode anyway?",
        )
        temp_root.destroy()
        if not proceed:
            sys.exit(0)

    app = GameModeBoosterApp(admin_active=admin_active)
    app.mainloop()


if __name__ == "__main__":
    main()
