"""Windows system-tray icon built on Shell_NotifyIcon via ctypes.

tkinter has no tray support and we refuse to take a dependency for it, so this
module owns a tiny hidden message window, registers a notification icon and
pumps its own message loop on a background thread. Callbacks fire on that
thread; the GUI must marshal them (it uses a queue polled by Tk's after()).
"""

import ctypes
import threading
from ctypes import wintypes

WM_APP = 0x8000
WM_TRAY = WM_APP + 1
WM_COMMAND = 0x0111
WM_DESTROY = 0x0002

NIM_ADD, NIM_MODIFY, NIM_DELETE = 0, 1, 2
NIF_MESSAGE, NIF_ICON, NIF_TIP = 0x0001, 0x0002, 0x0004
IMAGE_ICON, LR_LOADFROMFILE, LR_DEFAULTSIZE = 1, 0x0010, 0x0040
WM_LBUTTONUP, WM_LBUTTONDBLCLK = 0x0202, 0x0203
WM_RBUTTONUP = 0x0205
MF_STRING = 0x0000
TPM_RIGHTBUTTON = 0x0002
TPM_BOTTOMALIGN = 0x0020
CS_HREDRAW, CS_VREDRAW = 0x0002, 0x0001

WNDPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT,
                             wintypes.WPARAM, wintypes.LPARAM)


class NOTIFYICONDATAW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("hWnd", wintypes.HWND),
        ("uID", wintypes.UINT),
        ("uFlags", wintypes.UINT),
        ("uCallbackMessage", wintypes.UINT),
        ("hIcon", wintypes.HICON),
        ("szTip", wintypes.WCHAR * 128),
        ("dwState", wintypes.DWORD),
        ("dwStateMask", wintypes.DWORD),
        ("szInfo", wintypes.WCHAR * 256),
        ("uVersion", wintypes.UINT),
        ("szInfoTitle", wintypes.WCHAR * 64),
        ("dwInfoFlags", wintypes.DWORD),
    ]


class WNDCLASSEXW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.UINT),
        ("style", wintypes.UINT),
        ("lpfnWndProc", WNDPROC),
        ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int),
        ("hInstance", wintypes.HINSTANCE),
        ("hIcon", wintypes.HICON),
        ("hCursor", wintypes.HANDLE),
        ("hbrBackground", wintypes.HBRUSH),
        ("lpszMenuName", wintypes.LPCWSTR),
        ("lpszClassName", wintypes.LPCWSTR),
        ("hIconSm", wintypes.HICON),
    ]


class Tray:
    """Icon in the notification area with an open/quit menu."""

    def __init__(self, icon_path: str, tooltip: str, on_open, on_quit, on_sync=None):
        self.user32 = ctypes.windll.user32
        self.shell32 = ctypes.windll.shell32
        self.kernel32 = ctypes.windll.kernel32
        self.icon_path = icon_path
        self.tooltip = tooltip[:127]
        self.on_open = on_open
        self.on_quit = on_quit
        self.on_sync = on_sync
        self.hwnd = None
        self.hicon = None
        self._pid = 0
        self.error = ""
        self._stopping = False
        self._taskbar_created = 0
        self._declare_prototypes()
        self._ready = threading.Event()
        self._thread = None
        self.def_window_proc = self.user32.DefWindowProcW
        self.wndproc = WNDPROC(self._handle)

    def _declare_prototypes(self) -> None:
        """Without argtypes ctypes truncates 64-bit handles to 32-bit ints."""
        from ctypes import POINTER, c_int, c_ssize_t, c_void_p

        u, k = self.user32, self.kernel32
        u.RegisterClassExW.argtypes = [POINTER(WNDCLASSEXW)]
        u.RegisterClassExW.restype = wintypes.ATOM
        u.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR,
                                      wintypes.LPCWSTR, wintypes.DWORD, c_int, c_int,
                                      c_int, c_int, wintypes.HWND, wintypes.HMENU,
                                      wintypes.HINSTANCE, c_void_p]
        u.CreateWindowExW.restype = wintypes.HWND
        u.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM,
                                     wintypes.LPARAM]
        u.DefWindowProcW.restype = c_ssize_t
        u.LoadImageW.argtypes = [wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT,
                                 c_int, c_int, wintypes.UINT]
        u.LoadImageW.restype = wintypes.HANDLE
        u.CreatePopupMenu.restype = wintypes.HMENU
        u.AppendMenuW.argtypes = [wintypes.HMENU, wintypes.UINT, wintypes.UINT,
                                  wintypes.LPCWSTR]
        u.TrackPopupMenu.argtypes = [wintypes.HMENU, wintypes.UINT, c_int, c_int,
                                     c_int, wintypes.HWND, c_void_p]
        u.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND,
                                  wintypes.UINT, wintypes.UINT]
        u.GetMessageW.restype = c_int
        self.shell32.Shell_NotifyIconW.argtypes = [wintypes.DWORD,
                                                   ctypes.POINTER(NOTIFYICONDATAW)]
        self.shell32.Shell_NotifyIconW.restype = wintypes.BOOL
        k.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
        k.GetModuleHandleW.restype = wintypes.HINSTANCE

    # --- public ---------------------------------------------------------
    def start(self) -> bool:
        self._thread = threading.Thread(target=self._run, daemon=True,
                                        name="sentinel-tray")
        self._thread.start()
        self._ready.wait(timeout=3)
        return bool(self.hwnd) and not self.error

    def stop(self) -> None:
        self._stopping = True
        if self.hwnd:
            self.shell32.Shell_NotifyIconW(NIM_DELETE, ctypes.byref(self._nid))
            self.user32.PostMessageW(self.hwnd, 0x0010, 0, 0)  # WM_CLOSE
            self.hwnd = None

    def ping(self) -> bool:
        """NIM_MODIFY fails once explorer has dropped our icon."""
        if not self.hwnd:
            return False
        try:
            return bool(self.shell32.Shell_NotifyIconW(NIM_MODIFY,
                                                       ctypes.byref(self._nid)))
        except Exception:
            return False

    def update_tooltip(self, text: str) -> None:
        if not self.hwnd or self._stopping:
            return
        self.tooltip = (text or "")[:127]
        try:
            self._nid.szTip = self.tooltip
            self.shell32.Shell_NotifyIconW(NIM_MODIFY, ctypes.byref(self._nid))
        except Exception:
            pass

    def readd(self) -> bool:
        if not self.hwnd:
            return False
        try:
            return bool(self.shell32.Shell_NotifyIconW(NIM_ADD,
                                                       ctypes.byref(self._nid)))
        except Exception:
            return False

    def alive(self) -> bool:
        """Thread liveness is a poor proxy for "the icon is there".

        A message loop can be between messages while the icon is perfectly fine,
        so only an explicit stop counts as dead. Explorer restarts are handled by
        the TaskbarCreated broadcast, which re-adds the icon.
        """
        return (
            bool(self.hwnd)
            and not self._stopping
            and not self.error
            and bool(self._thread and self._thread.is_alive())
        )

    # --- internals ------------------------------------------------------
    def _run(self) -> None:
        try:
            self._create_window()
            self._add_icon()
            self._ready.set()
            msg = wintypes.MSG()
            while True:
                ret = self.user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
                if ret <= 0:
                    if not self._stopping:
                        self.error = f"message loop ended ret={ret} last={msg.message}"
                    break
                self.user32.TranslateMessage(ctypes.byref(msg))
                self.user32.DispatchMessageW(ctypes.byref(msg))
        except Exception as exc:
            self.error = repr(exc)
            if self.hwnd:
                try:
                    self.user32.DestroyWindow(self.hwnd)
                except Exception:
                    pass
                self.hwnd = None
        finally:
            self._ready.set()

    def _create_window(self) -> None:
        self._pid = self.kernel32.GetCurrentThreadId()
        instance = self.kernel32.GetModuleHandleW(None)
        class_name = "SentinelTrayWindow"
        self._taskbar_created = self.user32.RegisterWindowMessageW("TaskbarCreated")
        self.hicon = self.user32.LoadImageW(0, self.icon_path, IMAGE_ICON, 0, 0,
                                            LR_LOADFROMFILE | LR_DEFAULTSIZE)
        self._window_class = WNDCLASSEXW(
            cbSize=ctypes.sizeof(WNDCLASSEXW), style=CS_HREDRAW | CS_VREDRAW,
            lpfnWndProc=self.wndproc, cbClsExtra=0, cbWndExtra=0,
            hInstance=instance, hIcon=self.hicon or 0, hCursor=0, hbrBackground=0,
            lpszMenuName=None, lpszClassName=class_name, hIconSm=self.hicon or 0)
        self.user32.RegisterClassExW(ctypes.byref(self._window_class))
        self.hwnd = self.user32.CreateWindowExW(
            0, class_name, "sentinel", 0, 0, 0, 0, 0, None, None, instance, None)
        if not self.hwnd:
            raise RuntimeError("CreateWindowEx failed")

    def _add_icon(self) -> None:
        nid = NOTIFYICONDATAW()
        nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
        nid.hWnd = self.hwnd
        nid.uID = 1
        nid.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP
        nid.uCallbackMessage = WM_TRAY
        nid.hIcon = self.hicon or 0
        nid.szTip = self.tooltip
        self._nid = nid
        if not self.shell32.Shell_NotifyIconW(NIM_ADD, ctypes.byref(nid)):
            raise RuntimeError("Shell_NotifyIcon failed")
        self._nid = nid

    def _handle(self, hwnd, msg, wparam, lparam):
        if self._taskbar_created and msg == self._taskbar_created:
            # explorer restarted: the old icon is gone, put ours back
            try:
                self.shell32.Shell_NotifyIconW(NIM_ADD, ctypes.byref(self._nid))
            except Exception:
                pass
            return 0
        if msg == WM_TRAY:
            event = lparam & 0xFFFF
            if event in (WM_LBUTTONUP, WM_LBUTTONDBLCLK):
                self.on_open()
            elif event == WM_RBUTTONUP:
                self._popup(hwnd)
            return 0
        if msg == WM_COMMAND:
            choice = wparam & 0xFFFF
            if choice == 1:
                self.on_open()
            elif choice == 2:
                self.on_quit()
            elif choice == 3 and self.on_sync:
                self.on_sync()
            return 0
        if msg == WM_DESTROY:
            self.user32.PostQuitMessage(0)
            return 0
        if msg == 0x0010:  # WM_CLOSE
            self.user32.DestroyWindow(hwnd)
            return 0
        return self.def_window_proc(hwnd, msg, wparam, lparam)

    def _popup(self, hwnd) -> None:
        menu = self.user32.CreatePopupMenu()
        self.user32.AppendMenuW(menu, MF_STRING, 1, "打开窗口")
        if self.on_sync:
            self.user32.AppendMenuW(menu, MF_STRING, 3, "立即同步官方额度")
        self.user32.AppendMenuW(menu, MF_STRING, 2, "退出 sentinel")
        point = wintypes.POINT()
        self.user32.GetCursorPos(ctypes.byref(point))
        self.user32.SetForegroundWindow(hwnd)
        self.user32.TrackPopupMenu(menu, TPM_RIGHTBUTTON | TPM_BOTTOMALIGN,
                                   point.x, point.y, 0, hwnd, None)
        self.user32.PostMessageW(hwnd, 0, 0, 0)
        self.user32.DestroyMenu(menu)


def available() -> bool:
    import os

    return os.name == "nt"
