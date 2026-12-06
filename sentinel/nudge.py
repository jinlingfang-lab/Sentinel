"""Wake the proxy client in the background so its provider figures refresh.

The client only re-fetches its subscription when its window is (re)created or
shown. We cannot fetch it ourselves — the subscription URL is bound to the
client and answers 403 to anything else — so the honest fix is to let the
client do the refresh, without ever stealing focus:

* not running -> start it with SW_SHOWMINNOACTIVE (minimised, no focus)
* running with a visible window -> SW_SHOWNOACTIVATE (brings it up behind
  whatever is in front, no focus change)
* running with the window closed to tray -> leave it alone; summoning that
  window would pop up in the user's face
"""

import ctypes
import ctypes.wintypes as wintypes
import os
import subprocess
import time
from pathlib import Path

SW_SHOWMINNOACTIVE = 7
SW_SHOWNOACTIVATE = 4

CANDIDATES = (
    Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Bitz Net" / "Bitz Net.exe",
    Path(os.environ.get("PROGRAMFILES", "")) / "Bitz Net" / "Bitz Net.exe",
)
PROCESS_NAMES = ("Bitz Net.exe",)


def _exe() -> Path | None:
    for path in CANDIDATES:
        if path and path.exists():
            return path
    return None


def _pids() -> set:
    """PIDs whose image is the client. Uses the API, not tasklist: a sandboxed
    or restricted shell can be denied tasklist output."""
    kernel32 = ctypes.windll.kernel32
    psapi = ctypes.windll.psapi
    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000

    count = 1024
    while True:
        array = (ctypes.c_ulong * count)()
        needed = ctypes.c_ulong()
        if not psapi.EnumProcesses(ctypes.byref(array), ctypes.sizeof(array),
                                   ctypes.byref(needed)):
            return set()
        used = needed.value // ctypes.sizeof(ctypes.c_ulong)
        if used < count:
            break
        count *= 2

    wanted = {name.lower() for name in PROCESS_NAMES}
    found = set()
    for index in range(used):
        pid = array[index]
        if not pid:
            continue
        handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not handle:
            continue
        try:
            size = ctypes.c_ulong(1024)
            buffer = ctypes.create_unicode_buffer(size.value)
            if kernel32.QueryFullProcessImageNameW(handle, 0, buffer,
                                                   ctypes.byref(size)):
                if Path(buffer.value).name.lower() in wanted:
                    found.add(int(pid))
        finally:
            kernel32.CloseHandle(handle)
    return found


def _windows(pids: set) -> list:
    """Top-level windows belonging to those processes."""
    user32 = ctypes.windll.user32
    found = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def callback(hwnd, _param):
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value in pids:
            found.append((hwnd, bool(user32.IsWindowVisible(hwnd))))
        return True

    user32.EnumWindows(callback, 0)
    return found


def state() -> str:
    """running-visible / running-hidden / not-running / no-exe."""
    if _exe() is None:
        return "no-exe"
    pids = _pids()
    if not pids:
        return "not-running"
    return "running-visible" if any(vis for _h, vis in _windows(pids)) else "running-hidden"


def nudge() -> str:
    """One attempt to make the client refresh. Returns what it did."""
    current = state()
    if current == "no-exe":
        return "no-exe"
    if current == "not-running":
        exe = _exe()
        startup = subprocess.STARTUPINFO()
        startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        startup.wShowWindow = SW_SHOWMINNOACTIVE
        try:
            subprocess.Popen([str(exe)], startupinfo=startup, close_fds=True,
                             cwd=str(exe.parent))
        except OSError:
            return "start-failed"
        return "started-minimised"
    if current == "running-visible":
        user32 = ctypes.windll.user32
        touched = 0
        for hwnd, visible in _windows(_pids()):
            if visible:
                user32.ShowWindow(hwnd, SW_SHOWNOACTIVATE)
                touched += 1
        return f"reshown-{touched}"
    return "running-hidden"      # deliberately do not summon a tray-only window


def wait_for_change(since: float, timeout: float = 12.0) -> bool:
    """True when the client's cache was rewritten after `since`."""
    from . import billing

    deadline = time.time() + timeout
    while time.time() < deadline:
        info = billing.read()
        if info and info["updated_at"] > since + 0.5:
            return True
        time.sleep(1.0)
    return False
