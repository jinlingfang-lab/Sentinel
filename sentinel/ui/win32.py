"""Windows DPI awareness, taskbar identity, DWM titlebar styling, and capture."""

import ctypes
import os
import pathlib
import sys
from ctypes import wintypes


_PROTOTYPES_READY = False


def _ensure_prototypes() -> None:
    """Declare 64-bit safe argtypes/restype so HWND values are never truncated."""
    global _PROTOTYPES_READY
    if _PROTOTYPES_READY:
        return
    _PROTOTYPES_READY = True
    try:
        u = ctypes.windll.user32
        u.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
        u.FindWindowW.restype = wintypes.HWND
        u.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
        u.ShowWindow.restype = wintypes.BOOL
        u.SetForegroundWindow.argtypes = [wintypes.HWND]
        u.SetForegroundWindow.restype = wintypes.BOOL
        u.IsWindowVisible.argtypes = [wintypes.HWND]
        u.IsWindowVisible.restype = wintypes.BOOL
        u.GetParent.argtypes = [wintypes.HWND]
        u.GetParent.restype = wintypes.HWND
        u.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
        u.GetWindowLongW.restype = ctypes.c_long
        u.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_long]
        u.SetWindowLongW.restype = ctypes.c_long
        u.SetWindowPos.argtypes = [
            wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
            ctypes.c_int, ctypes.c_int, wintypes.UINT,
        ]
        u.SetWindowPos.restype = wintypes.BOOL
        u.LoadImageW.argtypes = [
            wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT,
            ctypes.c_int, ctypes.c_int, wintypes.UINT,
        ]
        u.LoadImageW.restype = wintypes.HANDLE
        u.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
        u.SendMessageW.restype = ctypes.c_ssize_t

        dwm = ctypes.windll.dwmapi
        dwm.DwmSetWindowAttribute.argtypes = [
            wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD,
        ]
        dwm.DwmSetWindowAttribute.restype = ctypes.c_long
    except Exception:
        pass


def enable_dpi_awareness() -> None:
    """Prevent Windows bitmap scaling on 125%/150% displays."""
    try:
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass


def screen_scale() -> float:
    """Physical pixels per logical pixel."""
    try:
        user32 = ctypes.windll.user32
        monitor = user32.MonitorFromPoint(wintypes.POINT(0, 0), 2)
        dx, dy = ctypes.c_uint(), ctypes.c_uint()
        if ctypes.windll.shcore.GetDpiForMonitor(monitor, 0, ctypes.byref(dx),
                                                 ctypes.byref(dy)) == 0 and dx.value:
            return max(1.0, round(dx.value / 96.0, 2))
    except Exception:
        pass
    try:
        hdc = ctypes.windll.user32.GetDC(0)
        dpi = ctypes.windll.gdi32.GetDeviceCaps(hdc, 88)
        ctypes.windll.user32.ReleaseDC(0, hdc)
        return max(1.0, round(dpi / 96.0, 2))
    except Exception:
        return 1.0


def physical_screen() -> tuple[int, int]:
    """Screen resolution in real pixels."""
    try:
        user32 = ctypes.windll.user32
        return user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)
    except Exception:
        return 1920, 1080


def single_instance() -> bool:
    """Ensure only one GUI instance runs; focus existing window otherwise."""
    try:
        _ensure_prototypes()
        kernel32 = ctypes.windll.kernel32
        kernel32.CreateMutexW(None, False, "sentinel-gui-singleton")
        if kernel32.GetLastError() != 183:
            return True
        user32 = ctypes.windll.user32
        hwnd = user32.FindWindowW("TkTopLevel", "Sentinel")
        if not hwnd:
            hwnd = user32.FindWindowW("TkTopLevel", "sentinel")
        if hwnd:
            user32.ShowWindow(hwnd, 9)
            user32.SetForegroundWindow(hwnd)
        return False
    except Exception:
        return True


def ensure_visible(root) -> None:
    """Force-restore and bring the Tk top-level window into view on Windows."""
    try:
        _ensure_prototypes()
        user32 = ctypes.windll.user32
        wid = root.winfo_id()
        hwnd = user32.GetParent(wid) or wid
        if hwnd:
            user32.ShowWindow(hwnd, 9)
            user32.SetForegroundWindow(hwnd)
    except Exception:
        pass


def asset_path(name: str) -> pathlib.Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        bundled = pathlib.Path(sys._MEIPASS) / "assets" / name
        if bundled.exists():
            return bundled
    return pathlib.Path(__file__).resolve().parent.parent.parent / "assets" / name


def claim_taskbar_identity(root) -> pathlib.Path:
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Sentinel.FlowMonitor")
    except Exception:
        pass
    icon = asset_path("sentinel.ico")
    if icon.exists():
        try:
            root.iconbitmap(default=str(icon))
        except Exception:
            pass
    return icon


def style_titlebar(root, dark: bool) -> None:
    """Match Windows 10/11 titlebar to theme and disable maximize box."""
    try:
        _ensure_prototypes()
        user32, dwm = ctypes.windll.user32, ctypes.windll.dwmapi
        hwnd = user32.GetParent(root.winfo_id()) or root.winfo_id()
        value = ctypes.c_int(1 if dark else 0)
        for attribute in (20, 19):
            if dwm.DwmSetWindowAttribute(hwnd, attribute, ctypes.byref(value),
                                         ctypes.sizeof(value)) == 0:
                break
        style = user32.GetWindowLongW(hwnd, -16) & 0xFFFFFFFF
        style &= ~0x00010000  # drop WS_MAXIMIZEBOX
        if style >= 0x80000000:
            style -= 0x100000000
        user32.SetWindowLongW(hwnd, -16, style)
        user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0, 0x01 | 0x02 | 0x04 | 0x20)
    except Exception:
        pass


def set_window_icon(root, icon: pathlib.Path | None = None) -> None:
    try:
        _ensure_prototypes()
        icon = icon or asset_path("sentinel.ico")
        if not icon.exists():
            return
        user32 = ctypes.windll.user32
        hwnd = user32.GetParent(root.winfo_id()) or root.winfo_id()
        for size, which in ((32, 1), (16, 0)):
            handle = user32.LoadImageW(0, str(icon), 1, size, size, 0x0010)
            if handle:
                user32.SendMessageW(hwnd, 0x0080, which, handle)
    except Exception:
        pass


def open_folder(path: pathlib.Path) -> bool:
    try:
        os.startfile(str(path))
        return True
    except Exception:
        return False


def capture_window(root, out_path: str) -> None:
    """Render window off-screen via PrintWindow and save as PNG."""
    from PIL import Image

    class BITMAPINFOHEADER(ctypes.Structure):
        _fields_ = [
            ("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG),
            ("biHeight", wintypes.LONG), ("biPlanes", wintypes.WORD),
            ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
            ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", wintypes.LONG),
            ("biYPelsPerMeter", wintypes.LONG), ("biClrUsed", wintypes.DWORD),
            ("biClrImportant", wintypes.DWORD),
        ]

    class BITMAPINFO(ctypes.Structure):
        _fields_ = [("bmiHeader", BITMAPINFOHEADER), ("bmiColors", wintypes.DWORD * 3)]

    root.update()
    user32, gdi32 = ctypes.windll.user32, ctypes.windll.gdi32
    hwnd = int(root.winfo_id())
    width, height = root.winfo_width(), root.winfo_height()

    window_dc = user32.GetWindowDC(hwnd)
    memory_dc = gdi32.CreateCompatibleDC(window_dc)
    bitmap = gdi32.CreateCompatibleBitmap(window_dc, width, height)
    gdi32.SelectObject(memory_dc, bitmap)
    painted = user32.PrintWindow(hwnd, memory_dc, 2)

    info = BITMAPINFO()
    info.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
    info.bmiHeader.biWidth = width
    info.bmiHeader.biHeight = -height
    info.bmiHeader.biPlanes = 1
    info.bmiHeader.biBitCount = 32
    info.bmiHeader.biCompression = 0
    buffer = ctypes.create_string_buffer(width * height * 4)
    lines = gdi32.GetDIBits(memory_dc, bitmap, 0, height, buffer, ctypes.byref(info), 0)

    gdi32.DeleteObject(bitmap)
    gdi32.DeleteDC(memory_dc)
    user32.ReleaseDC(hwnd, window_dc)

    if not painted or lines != height:
        print(f"headless render failed (painted={painted}, lines={lines})")
    else:
        Image.frombuffer("RGBA", (width, height), buffer, "raw", "BGRA", 0, 1) \
             .convert("RGB").save(out_path)
        print(f"saved {out_path} (headless)")
