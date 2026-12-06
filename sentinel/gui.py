"""sentinel desktop window: a tkinter canvas UI over the collector's database.

Everything is drawn on one Canvas so the layout matches the design mocks
closely (ttk widgets cannot do rounded cards or custom bars). The window is
1080x620 design units scaled by the display DPI, refreshes once per second,
and is frameless with a custom header that also drags the window.

    python -m sentinel gui
    python -m sentinel gui --screenshot docs/gui.png
"""

import argparse
import collections
import os
import pathlib
import queue
import time
import tkinter as tk
from tkinter import messagebox, simpledialog

from . import __version__, billing, config, store, tray as tray_mod

W, H = 1080, 620
NAV_TOP = 140
RAIL = 128
X0 = 150
XR = W - 22

LIGHT = dict(bg="#F2F2F7", rail="#FFFFFF", card="#FFFFFF", text="#1D1D1F",
             sub="#6E6E73", faint="#8E8E93", accent="#0071E3", accent_soft="#E5F0FF",
             direct="#8E8E93", track="#E5E5EA", danger="#FF3B30", ok="#34C759",
             overlay="#F2F2F7", axis="#D1D1D6", thumb="#FFFFFF")

# dark: a base surface and a raised surface, not two similar greys (HIG: dark mode)
DARK = dict(bg="#0E0E11", rail="#17171B", card="#1F1F24", text="#F5F5F7",
            sub="#A1A1AA", faint="#86868F", accent="#0A84FF", accent_soft="#12335E",
            direct="#8E8E93", track="#2C2C33", danger="#FF453A", ok="#32D74B",
            overlay="#26262C", axis="#2F2F36", thumb="#4A4A54")

_BASE = dict(LIGHT)


def set_palette(name: str) -> None:
    """Swap the shared palette in place; every draw function reads it live."""
    LIGHT.clear()
    LIGHT.update(_BASE if name != "dark" else DARK)

FONT = "Microsoft YaHei UI"
SWITCH_DEFAULTS = {"topmost": True, "close_quits": False, "autostart": False}

UI_TEXT = 1.15   # global text bump; every label goes through this

# HIG Dynamic Type, "Large" (default) column — points map 1:1 to design units.
# Caption 2 (11) is the documented floor; nothing here goes below it.
TYPE = {
    "large": 34, "title1": 28, "title2": 22, "title3": 20,
    "headline": 17, "body": 17, "callout": 16, "subhead": 15,
    "footnote": 13, "caption1": 12, "caption2": 11,
}
SPACE = 4  # every gap is a multiple of 4

DEMO = dict(
    month=42.6, quota=80.0, today=6.2, proxied=1.9,
    down=3.8, up=2.3, connections=12,
    top=[("Doubao.exe", "mcs.doubao.com", 2.4, 0.39, False),
         ("chrome.exe", "youtube.com", 1.3, 0.21, True),
         ("Steam.exe", "steamcontent.com", 1.0, 0.16, False),
         ("codex.exe", "ab.chatgpt.com", 0.46, 0.07, True),
         ("Weixin.exe", "weixin.qq.com", 0.27, 0.04, False)],
    hours=[2.4, 3.1, 2.8, 3.6, 4.2, 3.9, 2.2, 1.4, 0.9, 0.6, 0.5, 0.7,
           1.1, 1.6, 2.0, 2.7, 2.4, 2.9, 3.3, 3.6, 3.4, 3.1, 2.8, 2.5],
)


def activity(stamp: str) -> str:
    """Turn the stored "YYYY-MM-DD HH" hour bucket into something readable."""
    if not stamp:
        return "需要更多数据"
    parts = stamp.strip().split(" ")
    if len(parts) != 2:
        return "需要更多数据"
    day, hour = parts
    try:
        hh = int(hour)
    except ValueError:
        return "需要更多数据"
    today = time.strftime("%Y-%m-%d")
    yesterday = time.strftime("%Y-%m-%d", time.localtime(time.time() - 86400))
    if day == today:
        return f"今天 {hh:02d} 时"
    if day == yesterday:
        return f"昨天 {hh:02d} 时"
    return f"{day[5:]} {hh:02d} 时"


def nice_step(value: float) -> float:
    """Round a scale up to 1/2/2.5/5 x 10^n so axis labels stay readable."""
    import math

    if value <= 0:
        return 1.0
    exponent = math.floor(math.log10(value))
    base = value / 10 ** exponent
    for candidate in (1.0, 1.2, 1.5, 2.0, 2.4, 3.0, 4.0, 5.0, 6.0, 8.0, 10.0):
        if base <= candidate:
            return candidate * 10 ** exponent
    return 10.0 ** (exponent + 1)


def axis_for(peak: float) -> tuple:
    """Pick a scale where the largest sample sits at 75-90% of the plot."""
    target = max(peak, 0.5) / 0.9   # idle: keep a sane 0.5 MB/s floor
    step = nice_step(target / 6)
    lines = max(4, min(8, int(-(-target // step))))
    return step, lines, step * lines


def fmt_amount(size: float) -> tuple:
    """Bytes to a readable amount: never hide a few megabytes behind 0.0 GB."""
    gb = 1024 ** 3
    if size >= gb:
        return f"{size / gb:.2f}", "GB"
    if size >= 1024 ** 2:
        return f"{size / 1024 ** 2:.1f}", "MB"
    if size >= 1024:
        return f"{size / 1024:.0f}", "KB"
    return f"{size:.0f}", "B"


def readable(value: float) -> str:
    """1830 MB should never be shown as 1.79 GB; pick the unit people expect."""
    if value >= 1.0:
        return f"{value:.1f} GB"
    return f"{value * 1024:.0f} MB"


def single_instance() -> bool:
    """True when this process owns the GUI; otherwise raise the running one."""
    try:
        import ctypes

        kernel32 = ctypes.windll.kernel32
        kernel32.CreateMutexW(None, False, "sentinel-gui-singleton")
        already = kernel32.GetLastError() == 183  # ERROR_ALREADY_EXISTS
        if not already:
            return True
        user32 = ctypes.windll.user32
        hwnd = user32.FindWindowW("TkTopLevel", "sentinel")
        if hwnd:
            user32.ShowWindow(hwnd, 9)
            user32.SetForegroundWindow(hwnd)
        return False
    except Exception:
        return True


def enable_dpi_awareness() -> None:
    """Without this, Windows scales the window (125%/150%) and our pixel design blurs."""
    try:
        import ctypes

        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass


def screen_scale() -> float:
    """Physical pixels per logical pixel: 1.0 at 100%, 1.25 at 125%, 1.5 at 150%."""
    try:
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.windll.user32
        # A per-monitor aware process sees LOGPIXELSX = 96 forever; only
        # GetDpiForMonitor reports the real scale (144 at 150%).
        monitor = user32.MonitorFromPoint(wintypes.POINT(0, 0), 2)
        dx, dy = ctypes.c_uint(), ctypes.c_uint()
        if ctypes.windll.shcore.GetDpiForMonitor(monitor, 0, ctypes.byref(dx),
                                                 ctypes.byref(dy)) == 0 and dx.value:
            return max(1.0, round(dx.value / 96.0, 2))
    except Exception:
        pass
    try:
        import ctypes

        hdc = ctypes.windll.user32.GetDC(0)
        dpi = ctypes.windll.gdi32.GetDeviceCaps(hdc, 88)
        ctypes.windll.user32.ReleaseDC(0, hdc)
        return max(1.0, round(dpi / 96.0, 2))
    except Exception:
        return 1.0


def physical_screen() -> tuple:
    """Screen size in real pixels; Tk reports logical pixels on scaled displays."""
    try:
        import ctypes

        user32 = ctypes.windll.user32
        return user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)
    except Exception:
        return 1920, 1080


def load_snapshot(demo: bool = False) -> dict:
    """Real numbers from the database; zeros until the collector has run."""
    if demo:
        return dict(DEMO)
    try:
        db = store.connect(config.db_path())
    except Exception as exc:
        return dict(month=0.0, quota=80.0, today=0.0, proxied=0.0, down=0.0, up=0.0,
                    connections=0, top=[], hours=[0.0] * 24, error=str(exc))

    try:
        month_bytes, _ = store.totals(db, days=30)
        today_bytes, _ = store.totals(db, days=1)
        proxied_bytes, _ = store.totals(db, days=1, proxied_only=True)
        live = store.get_live(db)
        stale = bool(live.get("stale", True))
        official = billing.read()
        settings = config.load_config()
        quota = float(settings.get("quota_gb", 80))
        if not month_bytes and not today_bytes:
            return dict(month=0.0, quota=quota, today=0.0, proxied=0.0,
                        down=0.0, up=0.0, connections=live["connections"],
                        stale=stale, top=[], hours=[0.0] * 24, official=official)

        # per-process top host comes from table_rows; using a single global
        # host here made every row display the same domain
        total_today = today_bytes or 1
        top = []
        for name, size, proxied_bytes, host, _chain, _seen in \
                store.table_rows(db, "process", days=1, limit=5):
            top.append((name or "(unknown)", host or "", size / 1024 ** 3,
                        size / total_today, proxied_bytes > 0))

        hours = [0.0] * 24
        for (day, hour, size) in store.by_hour(db, days=1):
            hours[hour] += size / 1024 ** 3

        return dict(month=month_bytes / 1024 ** 3, quota=quota,
                    today=today_bytes / 1024 ** 3, proxied=proxied_bytes / 1024 ** 3,
                    down=live["down_bps"] / 1024 ** 2, up=live["up_bps"] / 1024 ** 2,
                    connections=live["connections"], stale=stale, top=top, hours=hours,
                    official=official)
    finally:
        db.close()


class ScaledCanvas:
    """Canvas proxy that multiplies coordinates and font sizes by a DPI factor.

    Drawing code stays in 1080x620 design units; every shape is scaled on the way
    into Tk, so nothing is ever bitmap-stretched and text stays sharp at 125% or
    150%. Fonts use negative sizes (pixels), which are scaled too.
    """

    def __init__(self, master, scale: float):
        self.s = scale
        self.inner = tk.Canvas(master, highlightthickness=0, bg=LIGHT["bg"],
                               width=int(W * scale), height=int(H * scale))

    def __getattr__(self, name):
        return getattr(self.inner, name)

    def _pt(self, value):
        return int(round(value * self.s))

    def _stroke(self, kw):
        """width=0 means "no outline"; only scale real strokes."""
        if "width" in kw and kw["width"]:
            kw["width"] = max(1, self._pt(kw["width"]))
        return kw

    def create_line(self, *coords, **kw):
        return self.inner.create_line(*[self._pt(c) for c in coords], **self._stroke(kw))

    def create_oval(self, *coords, **kw):
        return self.inner.create_oval(*[self._pt(c) for c in coords], **self._stroke(kw))

    def create_rectangle(self, *coords, **kw):
        return self.inner.create_rectangle(*[self._pt(c) for c in coords],
                                           **self._stroke(kw))

    def create_polygon(self, coords, **kw):
        return self.inner.create_polygon([self._pt(c) for c in coords], **kw)

    def create_image(self, x, y, **kw):
        return self.inner.create_image(self._pt(x), self._pt(y), **kw)

    def create_text(self, x, y, **kw):
        font_spec = kw.get("font")
        if font_spec:
            family, size = font_spec[0], font_spec[1]
            rest = font_spec[2:]
            kw["font"] = (family, -max(8, self._pt(abs(size)))) + rest
        return self.inner.create_text(self._pt(x), self._pt(y), **kw)


class App(tk.Tk):
    def __init__(self, screenshot: str = None, scale: float = None,
                 demo: bool = False):
        super().__init__()
        self.title("sentinel")
        self.s = scale if scale else self.detect_scale()
        self.win_w, self.win_h = int(W * self.s), int(H * self.s)
        self.title("sentinel")
        screen_w, screen_h = physical_screen()
        left = max(0, (screen_w - self.win_w) // 2)
        top = max(20, (screen_h - self.win_h) // 3)
        self.geometry(f"{self.win_w}x{self.win_h}+{left}+{top}")
        self.resizable(False, False)
        self.configure(bg=LIGHT["bg"])

        self.page = "仪表盘"
        self.view = "live"
        self.chart_mode = "live"
        self.screenshot = screenshot
        self.demo = demo
        self.data = load_snapshot(demo)
        self.history = collections.deque(maxlen=90)
        self._drag = None
        self.hwnd = None
        self.frameless = False     # the OS draws the title bar now
        self._claim_taskbar_identity()

        # interaction state
        self.settings = config.load_config()
        self.theme = self.settings.get("theme", "跟随系统")
        self.local_text = 1.0
        self.hits = []
        self._rr_cache = {}
        self._text_cache = {}
        self._thumb_cache = {}
        self._seg_states = {}
        self.tray_events = queue.Queue()
        self.tray = None
        self._trays = []          # every icon ever created, so none is orphaned
        self._tray_retry_at = 0.0
        self._seg_layout = {}
        self._seg_pos = None
        self._seg_anim = None
        self._seg_item = None
        self.range_label = "今日"
        self.dim = "进程"
        self.filters = set()
        self.sort_key = "用量"
        self.sort_desc = True
        self.detail = None
        self.records = []
        self.records_total = 0
        self.records_days = 0
        self.records_scroll = 0
        self.records_offset = 0.0
        self.records_target = 0.0      # first visible row on the records page
        self.records_offset = 0.0    # pixel offset, for smooth scrolling
        self.records_target = 0.0
        self._scroll_timer = None
        self._cache_epoch = 0
        self._cache_epoch_seen = 0
        self.records_visible = 8
        self.toast_text = ""
        set_palette(self.resolved_theme())

        self.canvas = ScaledCanvas(self, self.s)
        self.canvas.pack(fill="both", expand=True)
        self.bind("<Escape>", lambda _e: self._minimize())
        self.bind("<Control-q>", lambda _e: self.quit_app())
        self.protocol("WM_DELETE_WINDOW", self.close_window)
        self.canvas.bind("<MouseWheel>", self.on_wheel)
        self.canvas.bind("<Button-4>", lambda e: self.on_wheel(e, 1))
        self.canvas.bind("<Button-5>", lambda e: self.on_wheel(e, -1))
        self.canvas.bind("<Button-1>", self.on_click)
        self.canvas.bind("<B1-Motion>", self.on_drag)
        self.canvas.bind("<Motion>", self.on_motion)

        self.redraw()
        self.after(30, self._apply_frameless)
        self.after(120, self._style_titlebar)
        self.after(160, self._set_window_icon)
        self.after(120, self._start_tray)
        self.after(1000, self.tick)
        if screenshot:
            self.after(1200, self.capture)

    # --- window chrome ---------------------------------------------------
    def detect_scale(self) -> float:
        """Both DPI APIs lie in some launch modes; keep whichever reports scaling."""
        value = screen_scale()
        try:
            phys_w, _ = physical_screen()
            logical_w = self.winfo_screenwidth()
            if logical_w:
                ratio = round(phys_w / logical_w, 2)
                if 1.0 <= ratio <= 3.0:
                    value = max(value, ratio)
        except Exception:
            pass
        return value

    def _claim_taskbar_identity(self):
        """Give the process its own taskbar identity and window icon."""
        import ctypes

        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
                "Sentinel.FlowMonitor")
        except Exception:
            pass
        icon = pathlib.Path(__file__).resolve().parent.parent / "assets" / "sentinel.ico"
        if icon.exists():
            try:
                self.iconbitmap(default=str(icon))
            except Exception as exc:
                try:
                    self.log(f"iconbitmap failed: {exc!r}")
                except Exception:
                    pass
        self._icon_path = icon

    def _style_titlebar(self):
        """Match the system title bar to the palette and drop the maximise box."""
        try:
            import ctypes
            from ctypes import wintypes

            user32, dwm = ctypes.windll.user32, ctypes.windll.dwmapi
            hwnd = user32.GetParent(self.winfo_id()) or self.winfo_id()
            dark = LIGHT["bg"] == DARK["bg"]
            value = ctypes.c_int(1 if dark else 0)
            for attribute in (20, 19):
                if dwm.DwmSetWindowAttribute(hwnd, attribute, ctypes.byref(value),
                                             ctypes.sizeof(value)) == 0:
                    break
            style = user32.GetWindowLongW(hwnd, -16) & 0xFFFFFFFF
            style &= ~0x00010000                      # no maximise box
            if style >= 0x80000000:
                style -= 0x100000000
            user32.SetWindowLongW(hwnd, -16, style)
            user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0, 0x01 | 0x02 | 0x04 | 0x20)
        except Exception as exc:
            try:
                self.log(f"titlebar style failed: {exc!r}")
            except Exception:
                pass

    def _set_window_icon(self):
        """Only the icon: the window itself stays a normal managed window."""
        try:
            import ctypes

            user32 = ctypes.windll.user32
            icon = pathlib.Path(__file__).resolve().parent.parent / "assets" / "sentinel.ico"
            if not icon.exists():
                return
            IMAGE_ICON, LR_LOADFROMFILE = 1, 0x0010
            hwnd = user32.GetParent(self.winfo_id()) or self.winfo_id()
            for size, which in ((32, 1), (16, 0)):
                handle = user32.LoadImageW(0, str(icon), IMAGE_ICON, size, size,
                                           LR_LOADFROMFILE)
                if handle:
                    user32.SendMessageW(hwnd, 0x0080, which, handle)
        except Exception as exc:
            try:
                self.log(f"icon setup failed: {exc!r}")
            except Exception:
                pass

    def _apply_frameless(self):
        """Frameless windows vanish from the taskbar; give it back and round the corners."""
        try:
            import ctypes

            user32 = ctypes.windll.user32
            icon = pathlib.Path(__file__).resolve().parent.parent / "assets" / "sentinel.ico"
            if icon.exists():
                IMAGE_ICON, LR_LOADFROMFILE = 1, 0x0010
                for size, which in ((32, 1), (16, 0)):
                    handle = user32.LoadImageW(0, str(icon), IMAGE_ICON, size, size,
                                               LR_LOADFROMFILE)
                    if handle:
                        user32.SendMessageW(
                            user32.GetParent(self.winfo_id()) or self.winfo_id(),
                            0x0080, which, handle)
            hwnd = user32.GetParent(self.winfo_id()) or self.winfo_id()
            def signed32(value):
                value &= 0xFFFFFFFF
                return value - 0x100000000 if value >= 0x80000000 else value

            def set_style(index, value):
                user32.SetWindowLongW(hwnd, index, signed32(value))

            GWL_EXSTYLE, WS_EX_APPWINDOW = -20, 0x00040000
            WS_EX_TOOLWINDOW = 0x00000080
            style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE) & 0xFFFFFFFF
            # a tool window never gets a taskbar button, even with APPWINDOW set
            set_style(GWL_EXSTYLE, (style | WS_EX_APPWINDOW) & ~WS_EX_TOOLWINDOW)

            # a WS_POPUP window is skipped by the taskbar as well; make it an
            # ordinary app window (no caption, so it still looks frameless)
            GWL_STYLE = -16
            WS_POPUP, WS_MINIMIZEBOX, WS_SYSMENU = 0x80000000, 0x00020000, 0x00080000
            base = user32.GetWindowLongW(hwnd, GWL_STYLE) & 0xFFFFFFFF
            base = (base & ~WS_POPUP) | WS_MINIMIZEBOX | WS_SYSMENU
            set_style(GWL_STYLE, base)
            user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0, 0x01 | 0x02 | 0x04 | 0x20)
            # the shell caches the button list: a hide/show cycle refreshes it
            user32.ShowWindow(hwnd, 0)
            user32.ShowWindow(hwnd, 5)
            # style changes make Windows recompute the frame; restore our size
            self.geometry(f"{self.win_w}x{self.win_h}")



            try:
                dwm = ctypes.windll.dwmapi
                preference = ctypes.c_int(2)      # DWMWCP_ROUND
                dwm.DwmSetWindowAttribute(hwnd, 33, ctypes.byref(preference),
                                          ctypes.sizeof(preference))
            except Exception:
                gdi32 = ctypes.windll.gdi32
                radius = int(18 * self.s)
                region = gdi32.CreateRoundRectRgn(0, 0, self.win_w + 1,
                                                  self.win_h + 1, radius, radius)
                user32.SetWindowRgn(hwnd, region, True)
            self.hwnd = hwnd
        except Exception as exc:
            self.hwnd = None
            try:
                self.log(f"frameless setup failed: {exc!r}")
            except Exception:
                pass

    def _start_tray(self):
        if self.screenshot or not tray_mod.available():
            return
        icon = pathlib.Path(__file__).resolve().parent.parent / "assets" / "sentinel.ico"
        if not icon.exists():
            return
        # remove every previous icon first: a dead thread leaves its shell icon
        # behind and the next registration would look like a duplicate
        for old in self._trays:
            try:
                old.stop()
            except Exception:
                pass
        self._trays = []
        self.tray = tray_mod.Tray(str(icon), "sentinel · 正在记录流量",
                                  lambda: self.tray_events.put("open"),
                                  lambda: self.tray_events.put("quit"))
        self._trays.append(self.tray)
        ok = self.tray.start()
        self.log(f"tray start -> {ok} {self.tray.error}")
        if ok:
            self.after(250, self._poll_tray)
        else:
            # no tray available: the ✕ must quit, not hide into nothing
            try:
                (config.data_dir() / "tray-error.txt").write_text(
                    self.tray.error or "unknown", encoding="utf-8")
            except Exception:
                pass
            self.tray = None

    def _poll_tray(self):
        try:
            if not self.winfo_exists():
                return
        except Exception:
            return
        try:
            while True:
                event = self.tray_events.get_nowait()
                if event == "open":
                    self.show_window()
                elif event == "quit":
                    self.quit_app()
                    return
        except queue.Empty:
            pass
        self.after(250, self._poll_tray)

    def show_window(self):
        self._minimized = False
        self.deiconify()
        try:
            import ctypes

            ctypes.windll.user32.ShowWindow(self.hwnd or self.winfo_id(), 9)
        except Exception:
            pass
        self.lift()
        try:
            self.attributes("-topmost", True)
            self.after(200, lambda: self.attributes("-topmost", False))
        except Exception:
            pass
        self.focus_force()
        self.redraw()

    def log(self, message: str) -> None:
        try:
            path = config.data_dir() / "tray.log"
            with path.open("a", encoding="utf-8") as handle:
                handle.write(f"{time.strftime('%H:%M:%S')} {message}\n")
        except Exception:
            pass

    def close_window(self):
        """The ✕ hides instead of quitting when background recording is enabled."""
        if self.settings.get("close_quits", False):
            self.log("close -> quit (close_quits is on)")
            self.quit_app()
            return
        keep = True
        if keep and not (self.tray and self.tray.alive()):
            # only reachable when the tray was never created; try once, quietly
            now = time.time()
            if now - self._tray_retry_at > 5:
                self._tray_retry_at = now
                self.log(f"tray missing, trying once (last error: {getattr(self.tray, 'error', '')})")
                self._start_tray()
        alive = bool(self.tray and self.tray.alive())
        if alive and not self.tray.ping():
            self.log("tray ping failed, re-adding icon")
            if not self.tray.readd():
                self.log("tray icon is gone for good; quitting instead of hiding")
                self.tray = None
                alive = False
        self.log(f"close requested: keep_running={keep} tray_alive={alive}")
        if keep and alive:
            self.withdraw()         # taskbar entry disappears, tray stays
            self.log("window hidden to tray only")
            return
        self.log("quitting for real")
        self.quit_app()

    def quit_app(self):
        for instance in self._trays:
            try:
                instance.stop()
            except Exception:
                pass
        self._trays = []
        self.tray = None
        self.destroy()

    def _minimize(self):
        """A normal window: let Tk minimise it properly."""
        self._minimized = True
        try:
            self.iconify()
            return
        except Exception:
            pass
        try:
            import ctypes

            ctypes.windll.user32.ShowWindow(self.hwnd or self.winfo_id(), 6)
        except Exception:
            pass

    def on_wheel(self, event, direction=None):
        """Smooth pixel scrolling on the records page.

        The target moves immediately; the offset eases toward it on a 60 fps
        timer, so a fast flick glides instead of stepping three rows at a time.
        """
        if self.page != "记录" or self.detail:
            return
        if direction is None:
            step = getattr(event, "delta", 0)
            direction = -1 if step > 0 else 1
        content = len(self.records) * self.records_row_height()
        limit = max(0.0, content - self.records_viewport())
        if limit <= 0:
            return
        self.records_target = max(0.0, min(limit, self.records_target + direction * 96))
        if self._scroll_timer is None:
            self._scroll_timer = self.after(8, self._scroll_step)

    def _scroll_step(self):
        delta = self.records_target - self.records_offset
        if abs(delta) < 0.6:
            self.records_offset = self.records_target
            self._scroll_timer = None
            self.redraw()
            return
        self.records_offset += delta * 0.42
        self.redraw()
        self._scroll_timer = self.after(16, self._scroll_step)

    def records_row_height(self):
        return 46

    def records_viewport(self):
        return 380

    def on_motion(self, event):
        """Hand cursor over anything clickable, so it stops feeling dead."""
        x, y = event.x / self.s, event.y / self.s
        inside = False
        if 8 <= y <= 34 and XR - 60 <= x <= XR:
            inside = True
        elif x < RAIL and NAV_TOP - 4 <= y <= NAV_TOP + 118:
            inside = True
        elif self.page == "仪表盘":
            box = getattr(self, "_seg", None)
            if box and box[0] <= x <= box[2] and box[1] <= y <= box[3]:
                inside = True
        self.configure(cursor="hand2" if inside else "")

    def on_drag(self, event):
        if self._drag:
            dx, dy = self._drag
            self.geometry(f"+{event.x_root - dx}+{event.y_root - dy}")

    def on_click(self, event):
        x, y = event.x / self.s, event.y / self.s
        self._drag = ((event.x_root - self.winfo_x(), event.y_root - self.winfo_y())
                      if (self.frameless and y < 46 and x < XR - 62) else None)

        if self.frameless and 8 <= y <= 34 and XR - 60 <= x <= XR:
            if x >= XR - 28:
                self.close_window()
            elif x >= XR - 54:
                self._minimize()
            return

        if x < RAIL:
            for index, label in enumerate(("仪表盘", "记录", "设置")):
                top = NAV_TOP + index * 40
                if top <= y <= top + 34:
                    self.page = label
                    self.detail = None
                    self.redraw()
                    return

        # page controls registered while drawing, newest first
        for (x1, y1, x2, y2), action in reversed(self.hits):
            if x1 <= x <= x2 and y1 <= y <= y2:
                action()
                return

        if self.page == "仪表盘":
            box = getattr(self, "_seg", None)
            if box and box[0] <= x <= box[2] and box[1] <= y <= box[3]:
                self.seg_pick("chart", 1 if self.chart_mode == "live" else 0,
                              self.pick_chart)

    # --- interaction plumbing --------------------------------------------
    def resolved_theme(self) -> str:
        if self.theme == "跟随系统":
            try:
                import winreg

                key = winreg.OpenKey(
                    winreg.HKEY_CURRENT_USER,
                    r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize")
                light, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
                return "light" if light else "dark"
            except Exception:
                return "light"
        return "dark" if self.theme == "深色" else "light"

    def apply_theme(self, label: str) -> None:
        if label == self.theme:
            return
        self.theme = label
        self.set_setting("theme", label)
        # let the thumb finish its slide, then repaint the whole window once
        self.after(230, self._repaint_for_theme)

    def _repaint_for_theme(self) -> None:
        set_palette(self.resolved_theme())
        self._style_titlebar()
        self.redraw()

    def hit(self, x1, y1, x2, y2, action):
        self.hits.append(((x1, y1, x2, y2), action))

    TOAST_SECONDS = 2.0

    def toast(self, text: str) -> None:
        self.toast_text = text
        self._toast_start = time.time()
        self._toast_base = self._make_toast(text)
        self._toast_token = getattr(self, "_toast_token", 0) + 1
        self._toast_item = None
        self._paint_toast()
        self.after(30, self._toast_tick, self._toast_token)

    def _make_toast(self, text: str):
        from PIL import Image, ImageDraw, ImageFont

        px = max(10, int(round(10 * UI_TEXT * self.s)))
        path = "C:/Windows/Fonts/msyh.ttc"
        try:
            font = ImageFont.truetype(path, px)
        except OSError:
            font = ImageFont.load_default()
        pad_x, pad_y = int(16 * self.s), int(9 * self.s)
        probe = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
        left, top, right, bottom = probe.textbbox((0, 0), text, font=font)
        width = (right - left) + pad_x * 2
        height = (bottom - top) + pad_y * 2
        canvas = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        draw = ImageDraw.Draw(canvas)
        draw.rounded_rectangle((0, 0, width - 1, height - 1), radius=height // 2,
                               fill=LIGHT["card"], outline=LIGHT["track"])
        draw.text((pad_x - left, pad_y - top), text, font=font, fill=LIGHT["text"])
        return canvas

    def _toast_alpha(self) -> float:
        elapsed = time.time() - getattr(self, "_toast_start", 0)
        if elapsed < 0.18:
            return elapsed / 0.18
        if elapsed < self.TOAST_SECONDS - 0.45:
            return 1.0
        if elapsed < self.TOAST_SECONDS:
            return max(0.0, (self.TOAST_SECONDS - elapsed) / 0.45)
        return 0.0

    def _paint_toast(self) -> None:
        from PIL import ImageTk

        base = getattr(self, "_toast_base", None)
        if base is None:
            return
        alpha = self._toast_alpha()
        if alpha <= 0:
            if self._toast_item:
                self.canvas.delete(self._toast_item)
                self._toast_item = None
            return
        frame = base.copy()
        frame.putalpha(frame.getchannel("A").point(lambda v: int(v * alpha)))
        photo = ImageTk.PhotoImage(frame)
        self._toast_photo = photo
        if self._toast_item is None:
            self._toast_item = self.canvas.create_image(
                X0, 552, anchor="nw", image=photo)
        else:
            self.canvas.itemconfigure(self._toast_item, image=photo)

    def _toast_tick(self, token: int) -> None:
        if token != getattr(self, "_toast_token", 0):
            return
        try:
            if not self.winfo_exists():
                return
        except Exception:
            return
        if time.time() - self._toast_start >= self.TOAST_SECONDS:
            if self._toast_item:
                self.canvas.delete(self._toast_item)
                self._toast_item = None
            return
        self._paint_toast()
        self.after(30, self._toast_tick, token)

    def set_setting(self, key: str, value) -> None:
        self.settings[key] = value
        if key == "autostart":
            # a stored flag alone never started anything: write the run entry
            if config.set_autostart(bool(value)):
                self.toast("开机自启已开启" if value else "开机自启已关闭")
            else:
                self.toast("开机自启写入失败")
        try:
            config.save_config(self.settings)
        except Exception:
            self.toast("配置写入失败")

    def load_records(self) -> None:
        self.records = []
        self.records_total = 0
        self.records_days = 0
        if self.demo:
            stamp = time.strftime("%Y-%m-%d %H")
            self.records = [(name, size * 1024 ** 3,
                             size * 1024 ** 3 * (0.55 if proxied else 0.0),
                             host, "香港01" if proxied else "DIRECT", stamp, proxied)
                            for name, host, size, _share, proxied in DEMO["top"]]
            self.records_total = DEMO["today"] * 1024 ** 3
            self.records_days = 12
            return
        try:
            db = store.connect(config.db_path())
        except Exception:
            return
        try:
            days = self.days_for_range()
            proxied = None
            if self.filters == {"代理"}:
                proxied = True
            elif self.filters == {"直连"}:
                proxied = False
            column = "process" if self.dim == "进程" else "host"
            rows = store.table_rows(db, column, days=days, proxied=proxied, limit=400)
            self.records = [tuple(row) + (row[2] > row[1] / 2,) for row in rows]
            total, recorded = store.totals(db, days=days, proxied_only=(proxied is True))
            self.records_total = total or 1
            self.records_days = recorded
            self.records.sort(key=self.sort_value, reverse=self.sort_desc)
        finally:
            db.close()

    def sort_value(self, row):
        name, total, proxied, host, chain = row[0], row[1], row[2], row[3], row[4]
        if self.sort_key == "名称":
            return (name or "").lower()
        if self.sort_key == "占比":
            return total
        return total

    def export_csv(self) -> None:
        import csv

        try:
            db = store.connect(config.db_path())
        except Exception:
            self.toast("数据库打不开，没法导出")
            return
        try:
            days = self.days_for_range()
            proxied = True if self.filters == {"代理"} else (
                False if self.filters == {"直连"} else None)
            rows = store.export_rows(db, days=days, proxied=proxied)
        finally:
            db.close()
        target = config.data_dir() / f"sentinel-{self.range_label}-{time.strftime('%Y%m%d-%H%M')}.csv"
        try:
            with target.open("w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.writer(handle)
                writer.writerow(["日期", "小时", "进程", "域名", "出口", "字节", "MB"])
                for day, hour, process, host, chain, size in rows:
                    writer.writerow([day, hour, process, host, chain, size,
                                     f"{size / 1024 ** 2:.2f}"])
        except Exception as exc:
            self.toast(f"导出失败：{exc}")
            return
        self.toast(f"已导出 {len(rows)} 行到 {target.name}")

    def ask_quota(self, first_run: bool = False) -> None:
        """The core API never exposes the plan quota, so ask the user once."""
        title = "设置套餐额度" if first_run else "修改套餐额度"
        value = simpledialog.askfloat(
            title, "你的套餐每月多少 GB？\n（在客户端首页能看到，例如 80）",
            initialvalue=float(self.settings.get("quota_gb", 80) or 80),
            minvalue=1, maxvalue=100000, parent=self)
        if not value:
            return
        self.set_setting("quota_gb", value)
        self.set_setting("quota_set", True)
        self.data = load_snapshot(self.demo)
        set_palette(self.resolved_theme())
        self._style_titlebar()
        self.redraw()
        self.toast(f"额度已设为 {value:g} GB")

    def ensure_quota(self) -> None:
        if not self.settings.get("quota_set"):
            self.ask_quota(first_run=True)

    def reset_quota(self) -> None:
        try:
            db = store.connect(config.db_path())
            store.set_meta(db, "quota_reset", time.strftime("%Y-%m-%d %H:%M"))
            db.commit()
            db.close()
        except Exception:
            self.toast("重置失败")
            return
        self.toast("额度计数已重置")

    def clear_data(self) -> None:
        if not messagebox.askyesno("清空数据", "365 天的记录将全部删除，不可恢复。\n确定继续？"):
            return
        try:
            db = store.connect(config.db_path())
            store.clear_all(db)
            db.commit()
            db.close()
        except Exception:
            self.toast("清空失败")
            return
        self.load_records()
        self.toast("记录已清空")

    # --- drawing helpers -------------------------------------------------
    def rr(self, x1, y1, x2, y2, r, fill=None, outline=None, width=1):
        """Antialiased rounded rectangle.

        Tk draws polygons without antialiasing, so a 16 px corner always shows
        stepping. Rendering the shape with PIL at 3x and downscaling gives the
        soft edge; the bitmap is cached because the layout only changes on state
        changes, not on every refresh.
        """
        w, h = max(1, int(round((x2 - x1) * self.s))), max(1, int(round((y2 - y1) * self.s)))
        radius = max(1, int(round(min(r, (x2 - x1) / 2, (y2 - y1) / 2) * self.s)))
        key = (w, h, radius, fill, outline, width)
        image = self._rr_cache.get(key)
        if image is None:
            image = self._make_rr(w, h, radius, fill, outline, width)
            self._rr_cache[key] = image
        return self.canvas.create_image(x1, y1, anchor="nw", image=image)

    def _make_rr(self, w, h, radius, fill, outline, width):
        from PIL import Image, ImageDraw, ImageTk

        ss = 4
        big = Image.new("RGBA", (w * ss, h * ss), (0, 0, 0, 0))
        draw = ImageDraw.Draw(big)
        draw.rounded_rectangle((0, 0, w * ss - 1, h * ss - 1), radius=radius * ss,
                               fill=fill, outline=outline,
                               width=max(1, int(round(width * self.s))) * ss)
        small = big.resize((w, h), Image.LANCZOS)
        return ImageTk.PhotoImage(small)

    def logo_image(self, width_design: float, outlined: bool = False):
        """The wordmark logo, scaled for the current DPI and cached.

        The dark theme uses a version where the navy is lifted to a light tone;
        the cyan accents stay untouched. A plain outline made the wordmark look
        hollow, and a black outline is invisible on the near-black rail.
        """
        from PIL import Image, ImageTk

        name = "logo-rail-dark.png" if outlined else "logo-rail.png"
        path = pathlib.Path(__file__).resolve().parent.parent / "assets" / name
        if not path.exists():
            return None
        px = max(8, int(round(width_design * self.s)))
        key = (name, px)
        image = self._text_cache.get(key)
        if image is None:
            source = Image.open(path).convert("RGBA")
            height = max(1, int(round(px * source.height / source.width)))
            image = ImageTk.PhotoImage(source.resize((px, height), Image.LANCZOS))
            self._text_cache[key] = image
        return image

    def txt(self, x, y, text, size=10, colour=None, bold=False, anchor="nw"):
        """Text drawn through PIL.

        Tk renders text with GDI ClearType, which leaves coloured fringes on a
        dark card; drawing it ourselves gives clean grayscale antialiasing and
        matches the quality of the shapes.
        """
        return self._draw_text(x, y, text, size, colour or LIGHT["text"], bold, anchor)

    def txt_center(self, cx, cy, text, size=10, colour=None, bold=False):
        return self._draw_text(cx, cy, text, size, colour or LIGHT["text"], bold,
                               "center")

    def _draw_text(self, x, y, text, size, colour, bold, anchor):
        px = max(9, int(round(size * UI_TEXT * self.local_text * self.s)))
        key = (text, px, colour, bool(bold))
        image = self._text_cache.get(key)
        if image is None:
            image = self._make_text(text, px, colour, bold)
            if len(self._text_cache) > 500:
                self._text_cache.clear()
            self._text_cache[key] = image
        width, height = image.width(), image.height()
        if anchor == "center":
            x -= width / 2 / self.s
            y -= height / 2 / self.s
        elif anchor == "ne":
            x -= width / self.s
            y -= height / 2 / self.s
        elif anchor in ("e", "w"):
            if anchor == "e":
                x -= width / self.s
            y -= height / 2 / self.s
        return self.canvas.create_image(x, y, anchor="nw", image=image)

    def glyph(self, kind, cx, cy, size):
        """Draw window icons as lines: the font has no real cross glyph at 13 px."""
        from PIL import Image, ImageDraw, ImageTk

        px = max(8, int(round(size * self.s)))
        key = ("glyph", kind, px)
        image = self._text_cache.get(key)
        if image is None:
            canvas = Image.new("RGBA", (px, px), (0, 0, 0, 0))
            draw = ImageDraw.Draw(canvas)
            pad = max(2, px // 4)
            width = max(1, px // 9)
            if kind == "close":
                draw.line((pad, pad, px - pad, px - pad), fill=LIGHT["sub"], width=width)
                draw.line((pad, px - pad, px - pad, pad), fill=LIGHT["sub"], width=width)
            else:
                draw.line((pad, px // 2, px - pad, px // 2), fill=LIGHT["sub"], width=width)
            image = ImageTk.PhotoImage(canvas)
            self._text_cache[key] = image
        return self.canvas.create_image(cx - px / 2 / self.s, cy - px / 2 / self.s,
                                        anchor="nw", image=image)

    def _make_text(self, text, px, colour, bold):
        from PIL import Image, ImageDraw, ImageFont, ImageTk

        path = "C:/Windows/Fonts/msyhbd.ttc" if bold else "C:/Windows/Fonts/msyh.ttc"
        try:
            font = ImageFont.truetype(path, px)
        except OSError:
            font = ImageFont.load_default()
        probe = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
        left, top, right, bottom = probe.textbbox((0, 0), text, font=font)
        width, height = max(1, right - left), max(1, bottom - top)
        image = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        ImageDraw.Draw(image).text((-left, -top), text, font=font, fill=colour)
        return ImageTk.PhotoImage(image)

    def card(self, x1, y1, x2, y2, r=18):
        self.rr(x1, y1, x2, y2, r, fill=LIGHT["card"])

    def bar(self, x1, y1, x2, y2, share, colour):
        self.rr(x1, y1, x2, y2, 3, fill=LIGHT["track"])
        if share > 0:
            end = x1 + max(2, (x2 - x1) * min(share, 1.0))
            self.rr(x1, y1, end, y2, 3, fill=colour)

    # --- pages -----------------------------------------------------------
    def redraw(self):
        self.local_text = 1.0
        self.canvas.delete("all")
        self.canvas.inner.configure(bg=LIGHT["bg"])
        self.hits = []
        # Bounded caches, kept across frames: rebuilding 50 PIL text bitmaps and
        # every rounded card took ~180 ms per redraw, which is what made the
        # scroll wheel feel stuck. Invalidate them explicitly when the palette
        # or the scale changes instead of on every frame.
        if self._cache_epoch != getattr(self, "_cache_epoch_seen", None):
            self._rr_cache = {}
            self._text_cache = {}
            self._thumb_cache = {}
            self._cache_epoch_seen = self._cache_epoch
        self.draw_rail()
        if self.page == "仪表盘":
            self.draw_dashboard()
        elif self.page == "记录":
            self.load_records()
            if self.detail:
                self.draw_detail()
            else:
                self.draw_records()
        else:
            self.draw_settings()
        self._toast_item = None
        if self.toast_text and time.time() - getattr(self, "_toast_start", 0) < self.TOAST_SECONDS:
            self._paint_toast()

    def draw_rail(self):
        self.canvas.create_rectangle(0, 0, RAIL, H, fill=LIGHT["rail"], width=0)
        logo = self.logo_image(98, outlined=LIGHT["bg"] == DARK["bg"])
        if logo is not None:
            self._logo_ref = logo
            self.canvas.create_image(15, 14, anchor="nw", image=logo)

        for index, label in enumerate(("仪表盘", "记录", "设置")):
            top = NAV_TOP + index * 40
            middle = top + 15          # one centre line for icon and text
            active = label == self.page
            if active:
                self.rr(8, top, RAIL - 8, top + 30, 15, fill=LIGHT["accent_soft"])
            colour = LIGHT["accent"] if active else LIGHT["sub"]
            self.draw_nav_icon(index, 22, middle - 8, colour)
            self._draw_text(46, middle, label, TYPE["subhead"], colour, active, "w")

        self.canvas.create_line(16, H - 44, RAIL - 16, H - 44, fill=LIGHT["track"])
        alive = not self.data.get("stale", True)
        self.canvas.create_oval(16, H - 32, 23, H - 25,
                                fill=LIGHT["ok"] if alive else LIGHT["danger"], width=0)
        self.txt(29, H - 34, "采集中" if alive else "采集器未运行", TYPE["caption1"],
                 LIGHT["sub"] if alive else LIGHT["danger"])

    def draw_nav_icon(self, index, x, y, colour):
        if index == 0:
            for dx, dy in ((0, 0), (9, 0), (0, 9), (9, 9)):
                self.rr(x + dx, y + dy, x + dx + 7, y + dy + 7, 2, fill=colour)
        elif index == 1:
            for offset in (0, 6, 12):
                self.rr(x, y + offset, x + 16, y + offset + 2, 1, fill=colour)
        else:
            self.canvas.create_oval(x + 1, y + 1, x + 15, y + 15, outline=colour, width=2)
            self.canvas.create_oval(x + 6, y + 6, x + 10, y + 10, fill=colour, width=0)

    def page_header(self, title, subtitle="", status=""):
        self.txt(X0, 12, title, TYPE["title1"], LIGHT["text"], bold=True)
        if subtitle:
            self.txt(X0 + self.measure(title, TYPE["title1"]) + 14, 26, subtitle,
                     TYPE["footnote"], LIGHT["faint"])
        if status:
            self.txt(XR - 20, 22, status, TYPE["footnote"], LIGHT["sub"], anchor="ne")
        if getattr(self, "frameless", False):
            self.glyph("min", XR - 38, 22, 14)
            self.glyph("close", XR - 15, 22, 13)

    def draw_dashboard(self):
        data = self.data
        if data.get("error"):
            status = "数据库不可用"
        elif data.get("stale", True):
            status = "采集器未运行 · 数据已停止更新"
        else:
            status = "mihomo · 规则模式 · 本机统计"
        self.page_header("仪表盘", "每 1 秒采样一次", status)

        # ---------- plan usage: the one number the provider validates ----------
        top, bottom = 74, 190
        self.card(X0, top, XR, bottom)
        pad = 20
        official = data.get("official") or {}
        if official:
            used = official["used"]
            total = official["total"]
            left = official["left"]
            label = "本月 · 官方"
            if official.get("updated_at"):
                age = official.get("age", 0.0)
                stamp = time.strftime("%H:%M", time.localtime(official["updated_at"]))
                minutes = int(age // 60)
                fresh = "刚刚" if minutes < 1 else (f"{minutes} 分钟前" if minutes < 60
                                                 else f"{minutes // 60} 小时前")
                label += f"  ·  已同步 {stamp}（{fresh}）"
        else:
            used = data["month"] * 1024 ** 3
            total = data["quota"] * 1024 ** 3
            left = max(total - used, 0)
            label = "本机本月"

        used_value, used_unit = fmt_amount(used)
        if total >= 1024 ** 3 and abs(total / 1024 ** 3 - round(total / 1024 ** 3)) < 0.005:
            total_value, total_unit = f"{round(total / 1024 ** 3)}", "GB"
        else:
            total_value, total_unit = fmt_amount(total)
        left_value, left_unit = fmt_amount(left)

        x = X0 + pad
        self.txt(x, top + 16, label, TYPE["footnote"], LIGHT["sub"])
        self.txt(x, top + 34, used_value, TYPE["large"], LIGHT["text"], bold=True)
        unit_x = x + self.measure(used_value, TYPE["large"]) + 8
        self.txt(unit_x, top + 62, used_unit, TYPE["subhead"], LIGHT["sub"])
        quota_text = f"/ {total_value} {total_unit}"
        self.txt(unit_x + self.measure(used_unit, TYPE["subhead"]) + 12, top + 62,
                 quota_text, TYPE["subhead"], LIGHT["sub"])

        bar_x2 = x + 320
        self.bar(x, top + 82, bar_x2, top + 88, used / max(total, 1), LIGHT["accent"])
        tail = f"剩余 {left_value} {left_unit}"
        if official:
            tail += f" · {official.get('days_left', 0)} 天后到期"
            if official.get("reset_day"):
                tail += f" · {official['reset_day']} 号重置"
        self.txt(x, top + 96, tail, TYPE["footnote"], LIGHT["faint"])

        # today's local measurement sits to the right, one step down the scale
        today_x = XR - 344
        today_value, today_unit = fmt_amount(data["today"] * 1024 ** 3)
        self.txt(today_x, top + 16, "今日 · 本机", TYPE["footnote"], LIGHT["sub"])
        self.txt(today_x, top + 34, today_value, TYPE["title1"], LIGHT["text"], bold=True)
        today_unit_x = today_x + self.measure(today_value, TYPE["title1"]) + 8
        self.txt(today_unit_x, top + 56, today_unit, TYPE["footnote"], LIGHT["sub"])
        split_x = today_unit_x + 64
        proxied_value, proxied_unit = fmt_amount(data["proxied"] * 1024 ** 3)
        direct_value, direct_unit = fmt_amount((data["today"] - data["proxied"]) * 1024 ** 3)
        self.txt(split_x, top + 40, f"代理 {proxied_value} {proxied_unit}",
                 TYPE["caption1"], LIGHT["accent"])
        self.txt(split_x, top + 60, f"直连 {direct_value} {direct_unit}",
                 TYPE["caption1"], LIGHT["direct"])

        self.draw_chart_card()
        self.draw_top5()
        self.draw_legend()

    def draw_chart_card(self):
        top, bottom = 206, 596
        self.card(X0, top, 690, bottom)
        live = self.chart_mode == "live"
        self.txt(X0 + 20, top + 12, "实时速率" if live else "最近 24 小时",
                 TYPE["headline"], LIGHT["text"], bold=True)
        self._seg = self.segmented("chart", ["实时", "24 小时"], 0 if live else 1,
                                   x=0, y=top + 10, on_pick=self.pick_chart,
                                   height=28, size=TYPE["footnote"], align="right",
                                   right=690 - 20)

        plot_top, plot_bottom = top + 124, bottom - 40
        plot_left, plot_right = X0 + 72, 690 - 22

        if live:
            down_text = f"{self.data['down']:.1f}"
            up_text = f"{self.data['up']:.1f}"
            self.txt(X0 + 20, top + 46, "下行", TYPE["caption1"], LIGHT["accent"])
            self.txt(X0 + 20, top + 62, down_text, TYPE["large"], LIGHT["text"], bold=True)
            self.txt(X0 + 20 + self.measure(down_text, TYPE["large"]) + 8,
                     top + 90, "MB/s", TYPE["footnote"], LIGHT["sub"])

            up_x = X0 + 132
            self.txt(up_x, top + 46, "上行", TYPE["caption1"], LIGHT["direct"])
            self.txt(up_x, top + 62, up_text, TYPE["title2"], LIGHT["text"], bold=True)
            self.txt(up_x + self.measure(up_text, TYPE["title2"]) + 6,
                     top + 88, "MB/s", TYPE["caption1"], LIGHT["sub"])


            samples = []
            if self.demo:
                import math

                for i in range(90):
                    samples.append((2.4 + 2.2 * math.sin(i / 7.0)
                                    + 1.1 * math.sin(i / 2.1),
                                    0.5 + 0.6 * math.sin(i / 9.0)))
            else:
                samples = list(self.history)

            peak = max([max(pair) for pair in samples] + [0.0])
            peak = max(peak, self.data.get("down", 0.0), self.data.get("up", 0.0))
            step, lines, axis_max = axis_for(peak)
            for index in range(lines + 1):
                value = step * index
                y = plot_bottom - value / axis_max * (plot_bottom - plot_top)
                self.canvas.create_line(plot_left, y, plot_right, y,
                                        fill=LIGHT["axis"] if index == 0 else LIGHT["track"])
                text = f"{value:g}" if step >= 1 else f"{value:.1f}"
                self.txt(plot_left - 8, y - 7, text, TYPE["caption2"], LIGHT["faint"],
                         anchor="ne")

            span = plot_right - plot_left
            down, up = [], []
            for i, (dv, uv) in enumerate(samples):
                px = plot_left + i * (span / max(len(samples) - 1, 1))
                down += [px, plot_bottom - min(max(0.0, dv), axis_max)
                         / axis_max * (plot_bottom - plot_top)]
                up += [px, plot_bottom - min(max(0.0, uv), axis_max)
                       / axis_max * (plot_bottom - plot_top)]
            if len(down) < 4:
                self.txt(plot_left + 12, (plot_top + plot_bottom) / 2 - 8,
                         "等待采样…", TYPE["footnote"], LIGHT["faint"])
            else:
                poly = [plot_left, plot_bottom] + down + [plot_right, plot_bottom]
                self.canvas.create_polygon(poly, fill=LIGHT["accent_soft"], width=0)
                self.canvas.create_line(*down, fill=LIGHT["accent"], width=2)
                self.canvas.create_line(*up, fill=LIGHT["direct"], width=1)
            self.txt(X0 + 20, bottom - 24, "最近 60 秒 · 无插值", TYPE["caption1"],
                     LIGHT["faint"])
            self.txt(690 - 20, bottom - 24, "MB/s · 下行 — 上行 —", TYPE["caption1"],
                     LIGHT["faint"], anchor="ne")
        else:
            today_value, today_unit = fmt_amount(self.data["today"] * 1024 ** 3)
            self.txt(X0 + 20, top + 44, today_value, TYPE["large"], LIGHT["text"],
                     bold=True)
            self.txt(X0 + 20 + self.measure(today_value, TYPE["large"]) + 8,
                     top + 74, today_unit, TYPE["footnote"], LIGHT["sub"])
            if not any(self.data["hours"]):
                self.txt(X0 + 20, top + 96, "还没有小时数据", TYPE["footnote"],
                         LIGHT["faint"])
                return
            peak = max(self.data["hours"] + [0.05])
            step, lines, axis_max = axis_for(peak)
            for index in range(lines + 1):
                value = step * index
                y = plot_bottom - value / axis_max * (plot_bottom - plot_top)
                self.canvas.create_line(plot_left, y, plot_right, y,
                                        fill=LIGHT["axis"] if index == 0 else LIGHT["track"])
                text = f"{value:g}" if step >= 1 else f"{value:.2f}"
                self.txt(plot_left - 8, y - 7, text, TYPE["caption2"], LIGHT["faint"],
                         anchor="ne")
            slot = (plot_right - plot_left) / 24
            for hour, value in enumerate(self.data["hours"]):
                bx = plot_left + hour * slot
                height = max(3, min(value, axis_max) / axis_max * (plot_bottom - plot_top))
                self.rr(bx, plot_bottom - height, bx + slot - 3, plot_bottom, 3,
                        fill=LIGHT["accent"])
            self.txt(X0 + 20, bottom - 24, "按小时聚合", TYPE["caption1"], LIGHT["faint"])

    def draw_top5(self):
        top, bottom = 206, 482
        self.card(702, top, XR, bottom)
        self.txt(702 + 20, top + 16, "今天谁在吃流量", TYPE["headline"],
                 LIGHT["text"], bold=True)
        self.txt(XR - 20, top + 18, "全部 →", TYPE["footnote"], LIGHT["accent"],
                 anchor="ne")
        self.hit(XR - 76, top + 6, XR - 12, top + 34, self.goto_records)
        if not self.data.get("top"):
            self.txt(702 + 20, top + 60, "今天还没有记录", TYPE["footnote"],
                     LIGHT["faint"])
            self.txt(702 + 20, top + 84, "采集器跑起来后这里会出现排行",
                     TYPE["caption1"], LIGHT["faint"])
            return
        y = top + 44
        for name, host, size, share, proxied in self.data["top"][:5]:
            self.txt(702 + 20, y, name, TYPE["subhead"], LIGHT["text"], bold=True)
            self.txt(XR - 20, y + 1, readable(size), TYPE["footnote"], LIGHT["sub"],
                     anchor="ne")
            self.txt(702 + 20, y + 20, host or "—", TYPE["caption1"], LIGHT["faint"])
            self.txt(XR - 20, y + 20, f"{share * 100:.0f}%", TYPE["caption1"],
                     LIGHT["faint"], anchor="ne")
            self.bar(702 + 20, y + 34, XR - 20, y + 38, share,
                     LIGHT["accent"] if proxied else LIGHT["direct"])
            y += 46

    def draw_legend(self):
        top, bottom = 494, 608
        self.card(702, top, XR, bottom)
        self.txt(702 + 20, top + 12, "出口分布", TYPE["subhead"], LIGHT["text"],
                 bold=True)
        data = self.data
        total_value, total_unit = fmt_amount(data["today"] * 1024 ** 3)
        self.txt(XR - 20, top + 16, f"今日 {total_value} {total_unit}",
                 TYPE["caption1"], LIGHT["faint"], anchor="ne")
        ratio = data["proxied"] / max(data["today"], 0.01)
        self.bar(702 + 20, top + 34, XR - 20, top + 40, ratio, LIGHT["accent"])
        proxied_value, proxied_unit = fmt_amount(data["proxied"] * 1024 ** 3)
        direct_value, direct_unit = fmt_amount((data["today"] - data["proxied"]) * 1024 ** 3)
        self.txt(702 + 20, top + 50, "代理", TYPE["footnote"], LIGHT["accent"])
        self.txt(XR - 20, top + 50,
                 f"{proxied_value} {proxied_unit} · {ratio * 100:.1f}%",
                 TYPE["footnote"], LIGHT["sub"], anchor="ne")
        self.txt(702 + 20, top + 70, "直连", TYPE["footnote"], LIGHT["direct"])
        self.txt(XR - 20, top + 70,
                 f"{direct_value} {direct_unit} · {(1 - ratio) * 100:.1f}%",
                 TYPE["footnote"], LIGHT["sub"], anchor="ne")
        self.txt(702 + 20, top + 88, "蓝＝走代理（计费）　灰＝直连", TYPE["caption1"],
                 LIGHT["faint"])

    def measure(self, text: str, size: float) -> float:
        from PIL import ImageFont

        px = max(9, int(round(size * UI_TEXT * self.local_text * self.s)))
        try:
            font = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", px)
        except OSError:
            return len(text) * px * 0.6
        return font.getlength(text) / self.s

    def thumb_image(self, width: float, height: float):
        from PIL import Image, ImageDraw, ImageTk

        key = (int(round(width * 2)), int(round(height * 2)))
        image = self._thumb_cache.get(key)
        if image is None:
            w = max(2, int(round(width * self.s)))
            h = max(2, int(round(height * self.s)))
            ss = 4
            big = Image.new("RGBA", (w * ss, h * ss), (0, 0, 0, 0))
            ImageDraw.Draw(big).rounded_rectangle((0, 0, w * ss - 1, h * ss - 1),
                                                  radius=h * ss // 2,
                                                  fill=LIGHT["thumb"])
            image = ImageTk.PhotoImage(big.resize((w, h), Image.LANCZOS))
            self._thumb_cache[key] = image
        return image

    def segmented(self, key, items, active, x, y, on_pick, height=26, pad=3,
                  gap=4, size=10, align="left", right=None):
        """Capsule switch: sliding thumb, instant label colours, 120 ms slide."""
        widths = [self.measure(label, size) + pad * 2 + 12 for label in items]
        total = sum(widths) + gap * (len(items) - 1) + pad * 2
        sx = (right - total) if align == "right" else x
        self.rr(sx, y, sx + total, y + height, height / 2, fill=LIGHT["track"])

        geo, cursor = [], sx + pad
        for width in widths:
            geo.append((cursor, width))
            cursor += width + gap

        state = self._seg_states.setdefault(key, {})
        state["geo"] = geo
        state["box"] = (sx, y, sx + total, y + height)
        state["h"] = height - pad * 2
        state["index"] = active
        if state.get("anim") is None or state.get("pending") is None:
            if not state.get("anim"):
                state["pos"] = geo[active]
        state["labels"] = []
        state["label_info"] = []
        state["size"] = size
        self._seg_thumb(key)
        for index, label in enumerate(items):
            gx, gw = geo[index]
            item = self.txt_center(gx + gw / 2, y + height / 2, label, size,
                                   LIGHT["text"] if index == active else LIGHT["sub"],
                                   bold=False)
            state["labels"].append(item)
            state["label_info"].append((item, label, gx + gw / 2, y + height / 2))
            self.hit(gx, y, gx + gw, y + height,
                     lambda i=index: self.seg_pick(key, i, on_pick))
        for item in state["labels"]:
            try:
                self.canvas.tag_raise(item)
            except Exception:
                pass
        return (sx, y, sx + total, y + height)

    def _seg_thumb(self, key):
        state = self._seg_states.get(key)
        if not state or "pos" not in state:
            return
        x, width = state["pos"]
        y = state["box"][1] + 3
        item = state.get("item")
        if item is not None:
            self.canvas.delete(item)
        state["item"] = self.canvas.create_image(
            x, y, anchor="nw", image=self.thumb_image(width, state["h"]))
        for label_item in state.get("labels", ()):
            try:
                self.canvas.tag_raise(label_item)
            except Exception:
                pass

    def seg_pick(self, key, index, on_pick):
        state = self._seg_states.get(key)
        if not state:
            return
        start = state.get("pos", state["geo"][index])
        state["index"] = index
        state["anim"] = (start, state["geo"][index], time.time(), 0.22)
        self._restyle_labels(key, index)
        on_pick(index)
        self._seg_frame(key)

    def _restyle_labels(self, key, active):
        """Swap label colours without repainting the whole window."""
        state = self._seg_states.get(key)
        if not state:
            return
        from PIL import ImageTk

        size = state.get("size", 10)
        photos = []
        for item, label, cx, cy in state.get("label_info", []):
            is_active = state["label_info"].index((item, label, cx, cy)) == active
            image = self._make_text_image(label, size,
                                          LIGHT["text"] if is_active else LIGHT["sub"],
                                          False)
            self.canvas.itemconfigure(item, image=image)
            self.canvas.coords(item,
                               cx * self.s - image.width() / 2,
                               cy * self.s - image.height() / 2)
            photos.append(image)
        state["label_photos"] = photos

    def _make_text_image(self, text, size, colour, bold):
        from PIL import ImageTk

        px = max(9, int(round(size * UI_TEXT * self.local_text * self.s)))
        image = self._text_cache.get((text, px, colour, bool(bold)))
        if image is None:
            from PIL import Image, ImageDraw, ImageFont

            path = "C:/Windows/Fonts/msyhbd.ttc" if bold else "C:/Windows/Fonts/msyh.ttc"
            try:
                font = ImageFont.truetype(path, px)
            except OSError:
                font = ImageFont.load_default()
            probe = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
            left, top, right, bottom = probe.textbbox((0, 0), text, font=font)
            frame = Image.new("RGBA", (max(1, right - left), max(1, bottom - top)),
                              (0, 0, 0, 0))
            ImageDraw.Draw(frame).text((-left, -top), text, font=font, fill=colour)
            image = ImageTk.PhotoImage(frame)
            self._text_cache[(text, px, colour, bool(bold))] = image
        return image

    def _seg_frame(self, key):
        state = self._seg_states.get(key)
        if not state or not state.get("anim"):
            return
        (fx, fw), (tx, tw), started, duration = state["anim"]
        progress = min(1.0, (time.time() - started) / duration)
        eased = 1 - (1 - progress) ** 3
        state["pos"] = (fx + (tx - fx) * eased, fw + (tw - fw) * eased)
        self._seg_thumb(key)
        if progress < 1:
            self.after(12, self._seg_frame, key)
        else:
            state["pos"] = (tx, tw)
            state["anim"] = None
            self._seg_thumb(key)
            self.redraw()


    def pick_chart(self, index: int) -> None:
        self.chart_mode = "live" if index == 0 else "24h"

    def draw_records(self):
        self.page_header("记录", f"数据覆盖 {self.records_days} 天", "mihomo · 规则模式")

        # time range
        self.rr(X0, 52, X0 + 320, 92, 12, fill=LIGHT["card"])
        cursor = X0 + 10
        for label in ("今日", "本周", "本月", "一年"):
            width = len(label) * 13 + 16
            active = label == self.range_label
            if active:
                self.rr(cursor, 58, cursor + width, 86, 9, fill=LIGHT["accent"])
            self.txt_center((cursor + cursor + width) / 2, 72, label, 10,
                            "#FFFFFF" if active else LIGHT["sub"], bold=active)
            self.hit(cursor, 58, cursor + width, 86,
                     lambda l=label: self.pick_range(l))
            cursor += width

        # dimension
        self.rr(X0 + 332, 52, X0 + 500, 92, 12, fill=LIGHT["card"])
        cursor = X0 + 342
        for label in ("进程", "域名"):
            width = len(label) * 13 + 16
            active = label == self.dim
            if active:
                self.rr(cursor, 58, cursor + width, 86, 9, fill=LIGHT["accent"])
            self.txt_center((cursor + cursor + width) / 2, 72, label, 10,
                            "#FFFFFF" if active else LIGHT["sub"], bold=active)
            self.hit(cursor, 58, cursor + width, 86,
                     lambda l=label: self.pick_dim(l))
            cursor += width + 4

        # outbound filter chips
        cursor = X0 + 514
        self.txt_center(cursor + 12, 72, "筛选", TYPE["footnote"], LIGHT["sub"])
        cursor += 44
        for label in ("代理", "直连"):
            width = len(label) * 13 + 18
            active = label in self.filters
            self.rr(cursor, 58, cursor + width, 86, 14,
                    fill=LIGHT["accent_soft"] if active else LIGHT["track"])
            self.txt_center((cursor + cursor + width) / 2, 72, label, 10,
                            LIGHT["accent"] if active else LIGHT["sub"])
            self.hit(cursor, 58, cursor + width, 86,
                     lambda l=label: self.toggle_filter(l))
            cursor += width + 8

        self.rr(XR - 104, 56, XR, 88, 10, fill=LIGHT["track"])
        self.txt_center(XR - 52, 72, "导出 CSV", TYPE["footnote"], LIGHT["text"])
        self.hit(XR - 104, 56, XR, 88, self.export_csv)

        total_gb = self.records_total / 1024 ** 3
        proxied_gb = sum(row[2] for row in self.records) / 1024 ** 3
        self.txt(X0, 104, f"总计 {total_gb:.1f} GB", TYPE["footnote"], LIGHT["text"], bold=True)
        self.txt(X0 + 108, 105,
                 f"代理 {proxied_gb:.1f} GB · 直连 {total_gb - proxied_gb:.1f} GB",
                 10, LIGHT["sub"])
        self.txt(XR, 105, "单位自动 · 保留 365 天", TYPE["footnote"], LIGHT["faint"], anchor="ne")

        self.card(X0, 126, XR, 596)
        for label, x, width in (("名称", X0 + 16, 300), ("出口", X0 + 320, 100),
                                ("用量", X0 + 430, 80), ("占比", X0 + 520, 160),
                                ("最近活动", X0 + 720, 100)):
            active_sort = label == self.sort_key
            arrow = (" ↓" if self.sort_desc else " ↑") if active_sort else ""
            self.txt(x, 142, label + arrow, 10,
                     LIGHT["accent"] if active_sort else LIGHT["sub"])
            if label in ("用量", "占比", "名称"):
                self.hit(x, 134, x + width, 154,
                         lambda l=label: self.pick_sort(l))

        if not self.records:
            hint = ("还没有记录" if not self.filters else "这个筛选下没有流量")
            self.txt(X0 + 16, 200, hint, TYPE["footnote"], LIGHT["faint"])
            self.txt(X0 + 16, 566, "改一下时间范围或筛选试试", TYPE["footnote"], LIGHT["faint"])
            return

        row_height = self.records_row_height()
        top, bottom = 160, 540
        viewport = bottom - top
        total_rows = len(self.records)
        content = total_rows * row_height
        max_offset = max(0.0, content - viewport)
        self.records_target = min(self.records_target, max_offset)
        self.records_offset = min(self.records_offset, max_offset)

        first = int(self.records_offset // row_height)
        y = top - (self.records_offset - first * row_height)
        last = first
        for name, total, proxied_bytes, host, chain, last_seen, proxied in \
                self.records[first:]:
            if y >= bottom - 6:
                break
            share = total / max(self.records_total, 1)
            self.hit(X0 + 6, y - 6, XR - 6, y + 42,
                     lambda n=name: self.open_detail(n))
            self.txt(X0 + 16, y, name or "(unknown)", TYPE["footnote"], LIGHT["text"], bold=True)
            self.txt(X0 + 16, y + 18, host or "—", TYPE["footnote"], LIGHT["sub"])
            exit_label = "DIRECT"
            if proxied:
                exit_label = (chain or "").split(" > ")[-1] or "代理"
            self.txt(X0 + 320, y + 8, exit_label, TYPE["footnote"],
                     LIGHT["accent"] if proxied else LIGHT["text"])
            self.txt(X0 + 430, y + 8, readable(total / 1024 ** 3), TYPE["footnote"], LIGHT["text"])
            self.bar(X0 + 520, y + 11, X0 + 680, y + 19, share,
                     LIGHT["accent"] if proxied else LIGHT["direct"])
            self.txt(X0 + 692, y + 5, f"{share * 100:.0f}%", TYPE["caption1"], LIGHT["faint"])
            self.txt(X0 + 740, y + 8, activity(last_seen), TYPE["footnote"], LIGHT["sub"])
            y += row_height
            last += 1

        shown_last = max(first + 1, min(total_rows, last))
        self.txt(X0 + 16, 566,
                 f"点行看明细 · 点列头排序 · 共 {total_rows} 项，"
                 f"显示 {first + 1}–{shown_last} 项"
                 + ("　·　滚轮继续翻" if max_offset > 0 else ""),
                 TYPE["caption1"], LIGHT["faint"])
        if max_offset > 0:
            track_top, track_bottom = top, bottom
            self.rr(XR - 10, track_top, XR - 6, track_bottom, 2, fill=LIGHT["track"])
            ratio = viewport / content
            thumb_height = round(max(24, (track_bottom - track_top) * ratio) / 8) * 8
            travel = (track_bottom - track_top) - thumb_height
            offset = travel * (self.records_offset / max_offset)
            self.rr(XR - 10, track_top + offset, XR - 6,
                    track_top + offset + thumb_height, 2, fill=LIGHT["sub"])

    def goto_records(self) -> None:
        self.page = "记录"
        self.detail = None
        self.records = []
        self.redraw()

    def pick_range(self, label: str) -> None:
        self.records_scroll = 0
        self.records_offset = 0.0
        self.records_target = 0.0
        self.range_label = label
        self.detail = None
        self.redraw()

    def pick_dim(self, label: str) -> None:
        self.records_scroll = 0
        self.records_offset = 0.0
        self.records_target = 0.0
        self.dim = label
        self.detail = None
        self.redraw()

    def toggle_filter(self, label: str) -> None:
        self.records_scroll = 0
        self.records_offset = 0.0
        self.records_target = 0.0
        if label in self.filters:
            self.filters.discard(label)
        else:
            self.filters.add(label)
        self.redraw()

    def pick_sort(self, label: str) -> None:
        self.records_scroll = 0
        self.records_offset = 0.0
        self.records_target = 0.0
        if self.sort_key == label:
            self.sort_desc = not self.sort_desc
        else:
            self.sort_key = label
            self.sort_desc = True
        self.redraw()

    def open_detail(self, name: str) -> None:
        self.detail = name
        self.redraw()

    def draw_detail(self):
        name = self.detail
        self.page_header(name, "域名明细", "mihomo · 规则模式")
        self.rr(X0, 52, X0 + 104, 88, 10, fill=LIGHT["track"])
        self.txt_center(X0 + 52, 70, "← 返回", TYPE["footnote"], LIGHT["text"])
        self.hit(X0, 52, X0 + 104, 88, self.close_detail)

        hosts = []
        try:
            db = store.connect(config.db_path())
            hosts = store.hosts_for(db, name, days=self.days_for_range(), limit=8)
            db.close()
        except Exception:
            pass
        total = sum(size for _host, size in hosts) or 1

        self.card(X0, 100, XR, 596)
        self.txt(X0 + 16, 118, "它连过的域名", TYPE["footnote"], LIGHT["sub"])
        y = 152
        if not hosts:
            self.txt(X0 + 16, y, "这个范围内没有记录", TYPE["footnote"], LIGHT["faint"])
        for host, size in hosts:
            share = size / total
            self.txt(X0 + 16, y, host, TYPE["footnote"], LIGHT["text"])
            self.txt(X0 + 420, y, readable(size / 1024 ** 3), TYPE["footnote"], LIGHT["sub"])
            self.bar(X0 + 520, y + 5, X0 + 700, y + 12, share, LIGHT["accent"])
            self.txt(X0 + 712, y, f"{share * 100:.0f}%", TYPE["caption1"], LIGHT["faint"])
            y += 46

    def close_detail(self) -> None:
        self.detail = None
        self.redraw()

    def days_for_range(self) -> int:
        return {"今日": 1, "本周": 7, "本月": 30, "一年": 365}.get(self.range_label, 1)

    def draw_settings(self):
        self.page_header("设置", f"v{__version__}", "配置文件 config.json")
        self.local_text = 1.06   # only the body of this page is larger
        cfg = self.settings

        # --- collection ---
        self.card(X0, 52, 690, 300)
        self.txt(X0 + 16, 66, "采集", TYPE["subhead"], LIGHT["sub"])
        self.txt(X0 + 16, 92, "内核控制口", TYPE["footnote"], LIGHT["text"])
        self.txt(674, 92, cfg.get("controller", ""), TYPE["caption1"], LIGHT["sub"], anchor="ne")
        self.txt(X0 + 16, 118, "采集间隔", TYPE["footnote"], LIGHT["text"])
        cursor = X0 + 140
        current_interval = float(cfg.get("interval", 1))
        preset = [1, 2, 5]
        interval_index = next((i for i, v in enumerate(preset)
                               if abs(current_interval - v) < 0.01), 3)
        self.segmented("interval", ["1 秒", "2 秒", "5 秒", "自定义"],
                       interval_index, x=X0 + 140, y=112,
                       on_pick=self.pick_interval_at, height=28, size=10)
        self.txt(X0 + 16, 148, "间隔越大越省资源，但会漏掉更短的连接；日常 1 秒足够",
                 TYPE["caption1"], LIGHT["faint"])

        self.txt(X0 + 16, 176, "采集器", TYPE["subhead"], LIGHT["text"])
        live = self.data
        # same liveness rule as the rail footer: one source of truth
        stale = live.get("error") or live.get("stale", True)
        colour = LIGHT["ok"] if not stale else LIGHT["danger"]
        self.canvas.create_oval(X0 + 140, 181, X0 + 148, 189, fill=colour, width=0)
        self.txt(X0 + 156, 176,
                 f"运行中 · {live['connections']} 条连接" if not stale
                 else "没有收到数据 · daemon 可能没在跑", TYPE["footnote"], LIGHT["sub"])

        # --- quota ---
        self.card(X0, 312, 690, 470)
        self.txt(X0 + 16, 326, "额度", TYPE["footnote"], LIGHT["sub"])
        self.txt(X0 + 16, 352, "每月总量", TYPE["footnote"], LIGHT["text"])
        self.txt(674, 352, f"{cfg.get('quota_gb', 80)} GB", TYPE["caption1"], LIGHT["sub"], anchor="ne")
        self.txt(X0 + 16, 378, "本月已用", TYPE["footnote"], LIGHT["text"])
        ratio = live["month"] / max(live["quota"], 1)
        self.txt(674, 378, f"{live['month']:.1f} GB · {ratio * 100:.0f}%", 9,
                 LIGHT["sub"], anchor="ne")
        self.bar(X0 + 16, 404, 674, 410, ratio, LIGHT["accent"])
        self.rr(X0 + 16, 422, X0 + 120, 452, 15, fill=LIGHT["card"],
                outline=LIGHT["track"])
        self.txt_center(X0 + 68, 437, "重置额度", TYPE["footnote"], LIGHT["text"])
        self.hit(X0 + 16, 422, X0 + 120, 452, self.reset_quota)
        self.rr(X0 + 130, 422, X0 + 246, 452, 15, fill=LIGHT["card"],
                outline=LIGHT["accent"])
        self.txt_center(X0 + 188, 437, "修改额度", TYPE["footnote"], LIGHT["accent"])
        self.hit(X0 + 130, 422, X0 + 246, 452, self.ask_quota)

        # --- appearance ---
        self.card(702, 52, XR, 300)
        self.txt(718, 66, "外观", TYPE["footnote"], LIGHT["sub"])
        self.txt(718, 92, "主题", TYPE["footnote"], LIGHT["text"])
        cursor = 790
        themes = ("跟随系统", "浅色", "深色")
        self.segmented("theme", list(themes), themes.index(self.theme)
                       if self.theme in themes else 0,
                       x=790, y=86, on_pick=self.pick_theme, height=28, size=10)
        switches = (("窗口置顶", "topmost", "钉在角落时不被其他窗口盖住"),
                    ("点关闭按钮直接退出程序", "close_quits",
                     "关闭时任务栏和托盘都不保留；关闭则只收进托盘"),
                    ("开机自动启动", "autostart", "登录后静默运行，不弹窗"))
        for index, (label, key, hint) in enumerate(switches):
            y = 132 + index * 52
            on = bool(cfg.get(key, SWITCH_DEFAULTS.get(key, False)))
            self.txt(718, y, label, TYPE["footnote"], LIGHT["text"])
            self.rr(1014, y - 2, 1048, y + 18, 10,
                    fill=LIGHT["accent"] if on else LIGHT["track"])
            knob = (1030 if on else 1016)
            self.canvas.create_oval(knob, y, knob + 16, y + 16, fill="#FFFFFF", width=0)
            self.hit(1010, y - 6, 1052, y + 22, lambda k=key: self.toggle_switch(k))
            self.txt(718, y + 16, hint, TYPE["caption1"], LIGHT["faint"])

        # --- data ---
        self.card(702, 312, XR, 470)
        self.txt(718, 326, "数据", TYPE["footnote"], LIGHT["sub"])
        try:
            size_mb = config.db_path().stat().st_size / 1024 ** 2
        except Exception:
            size_mb = 0.0
        for index, (label, value) in enumerate((
                ("数据库", f"sentinel.db · {size_mb:.1f} MB"),
                ("保留", "365 天"),
                ("导出", "CSV · 当前筛选"))):
            y = 352 + index * 26
            self.txt(718, y, label, TYPE["footnote"], LIGHT["text"])
            self.txt(XR - 16, y, value, TYPE["caption1"], LIGHT["sub"], anchor="ne")

        self.rr(718, 424, 812, 454, 15, fill=LIGHT["card"], outline=LIGHT["danger"])
        self.txt_center(765, 439, "清空数据", TYPE["footnote"], LIGHT["danger"])
        self.hit(718, 424, 812, 454, self.clear_data)
        self.txt(824, 432, "365 天记录将全部删除", TYPE["caption1"], LIGHT["danger"])

        self.txt(X0, 496,
                 "sentinel · MIT License · github.com/jinlingfang-lab/Sentinel",
                 10, LIGHT["sub"])
        self.txt(X0, 518, "读取 Clash / mihomo 兼容内核的控制口", TYPE["caption1"], LIGHT["faint"])
        self.local_text = 1.0

    # --- setting actions -------------------------------------------------
    def pick_interval_at(self, index: int) -> None:
        if index == 3:
            self.pick_interval_custom()
            return
        self.pick_interval((1, 2, 5)[index])

    def pick_theme(self, index: int) -> None:
        self.apply_theme(("跟随系统", "浅色", "深色")[index])

    def pick_interval(self, seconds: int) -> None:
        self.set_setting("interval", float(seconds))
        self.toast(f"采集间隔改为 {seconds} 秒")

    def pick_interval_custom(self) -> None:
        value = simpledialog.askinteger("采集间隔", "多少秒采样一次？（1–30）",
                                        initialvalue=int(float(
                                            self.settings.get("interval", 1))),
                                        minvalue=1, maxvalue=30, parent=self)
        if not value:
            return
        self.set_setting("interval", float(value))
        self.toast(f"采集间隔改为 {value} 秒")

    def toggle_switch(self, key: str) -> None:
        current = bool(self.settings.get(key, SWITCH_DEFAULTS.get(key, False)))
        self.set_setting(key, not current)
        self.redraw()
        if key == "topmost":
            try:
                self.attributes("-topmost", not current)
            except Exception:
                pass
        self.toast("已开启" if not current else "已关闭")

    # --- loop ------------------------------------------------------------
    def tick(self):
        # no periodic re-registration: replacing a healthy icon is what produced
        # duplicate entries in the notification area

        fresh = load_snapshot(self.demo)
        # Only repaint when something actually changed: a full canvas redraw every
        # second is what made the window blink.
        changed = (self.signature(fresh) != self.signature(self.data))
        self.data = fresh
        self.history.append((self.data["down"], self.data["up"]))
        if changed and self.is_mapped():
            self.redraw()
        self.after(1000, self.tick)

    @staticmethod
    def signature(data: dict):
        return (round(data["down"], 1), round(data["up"], 1),
                round(data["month"], 2), round(data["today"], 2),
                round(data["proxied"], 2), data["connections"],
                bool(data.get("error")), len(data.get("top") or ()))

    def is_mapped(self) -> bool:
        """Skip repaints while minimised, otherwise the window still churns."""
        try:
            if getattr(self, "_minimized", False) or self.state() == "iconic":
                return False
            return bool(self.winfo_ismapped())
        except Exception:
            return True

    # --- self check ------------------------------------------------------
    def capture(self):
        """Render the page without ever putting a window on the desktop.

        The window is parked far outside every monitor and painted through
        PrintWindow, so a background build never interrupts what the user is
        doing.
        """
        self.update_idletasks()
        self.geometry("+{}+{}".format(-32000, -32000))
        self.update()
        self.after(600, self._save_shot)

    def _save_shot(self):
        import ctypes
        from ctypes import wintypes
        from PIL import Image

        class BITMAPINFOHEADER(ctypes.Structure):
            _fields_ = [("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG),
                        ("biHeight", wintypes.LONG), ("biPlanes", wintypes.WORD),
                        ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
                        ("biSizeImage", wintypes.DWORD),
                        ("biXPelsPerMeter", wintypes.LONG),
                        ("biYPelsPerMeter", wintypes.LONG),
                        ("biClrUsed", wintypes.DWORD), ("biClrImportant", wintypes.DWORD)]

        class BITMAPINFO(ctypes.Structure):
            _fields_ = [("bmiHeader", BITMAPINFOHEADER), ("bmiColors", wintypes.DWORD * 3)]

        self.update()
        user32, gdi32 = ctypes.windll.user32, ctypes.windll.gdi32
        hwnd = int(self.winfo_id())  # client area, without the caption
        width, height = self.winfo_width(), self.winfo_height()

        window_dc = user32.GetWindowDC(hwnd)
        memory_dc = gdi32.CreateCompatibleDC(window_dc)
        bitmap = gdi32.CreateCompatibleBitmap(window_dc, width, height)
        gdi32.SelectObject(memory_dc, bitmap)
        # 2 == PW_RENDERFULLCONTENT, needed for composited content
        painted = user32.PrintWindow(hwnd, memory_dc, 2)

        info = BITMAPINFO()
        info.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        info.bmiHeader.biWidth = width
        info.bmiHeader.biHeight = -height          # top-down
        info.bmiHeader.biPlanes = 1
        info.bmiHeader.biBitCount = 32
        info.bmiHeader.biCompression = 0           # BI_RGB
        buffer = ctypes.create_string_buffer(width * height * 4)
        lines = gdi32.GetDIBits(memory_dc, bitmap, 0, height, buffer,
                                ctypes.byref(info), 0)

        gdi32.DeleteObject(bitmap)
        gdi32.DeleteDC(memory_dc)
        user32.ReleaseDC(hwnd, window_dc)

        if not painted or lines != height:
            print(f"headless render failed (painted={painted}, lines={lines})")
        else:
            Image.frombuffer("RGBA", (width, height), buffer, "raw", "BGRA", 0, 1) \
                 .convert("RGB").save(self.screenshot)
            print(f"saved {self.screenshot} (headless)")
        self.after(100, self.destroy)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="sentinel gui")
    parser.add_argument("--screenshot", default=None, help="save a PNG then exit")
    parser.add_argument("--page", default="仪表盘",
                        choices=["仪表盘", "记录", "设置"])
    parser.add_argument("--chart", default="live", choices=["live", "24h"])
    parser.add_argument("--demo", action="store_true",
                        help="show sample numbers for design review")
    parser.add_argument("--scale", type=float, default=None,
                        help="override DPI scale, e.g. 1.0 to compare with the mock")
    args = parser.parse_args(argv)

    enable_dpi_awareness()
    if not args.screenshot and not single_instance():
        print("sentinel is already running")
        return 0
    app = App(args.screenshot, args.scale, args.demo)
    app.page = args.page
    app.chart_mode = args.chart
    app.redraw()
    app.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
