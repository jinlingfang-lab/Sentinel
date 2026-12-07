"""Main application controller for the sentinel desktop window."""

import collections
import csv
import json
import math
import queue
import threading
import time
import tkinter as tk

from .. import __version__, billing, collector, config, formatters as fmt, nudge, store, tray as tray_mod
from . import anim, renderer, theme, win32
from .pages import dashboard as page_dashboard
from .pages import live as page_live
from .pages import records as page_records
from .pages import settings as page_settings
from .theme import H, PALETTE, RAIL, TYPE, W, X0, XR

SWITCH_DEFAULTS = {"topmost": False, "close_quits": False, "autostart": False}

PAGE_ALIASES = {
    "仪表盘": "仪表盘",
    "实时": "实时连接",
    "实时连接": "实时连接",
    "记录": "记录",
    "流量记录": "记录",
    "设置": "设置",
    "系统设置": "设置",
}

DEMO_DATA = {
    "month": 42.6,
    "quota": 80.0,
    "today": 6.2,
    "proxied": 4.9,
    "yesterday": 5.1 * fmt.GB,
    "daily_avg": 3.4 * fmt.GB,
    "down": 3.8,
    "up": 0.62,
    "down_bps": 3.8 * fmt.MB,
    "up_bps": 620 * fmt.KB,
    "connections": 14,
    "days_seen": 12,
    "stale": False,
    "core_label": "mihomo · 规则模式",
    "official": {
        "source": "bitz",
        "used": 42.6 * fmt.GB,
        "total": 80.0 * fmt.GB,
        "left": 37.4 * fmt.GB,
        "days_left": 186,
        "reset_day": 4,
        "plan": "Bitz Pro",
        "updated_at": time.time() - 840,
        "age": 840.0,
    },
    "top": [
        ("chrome.exe", "youtube.com", 2.8, 0.45, True),
        ("Doubao.exe", "mcs.doubao.com", 1.5, 0.24, False),
        ("Steam.exe", "steamcontent.com", 1.1, 0.18, True),
        ("codex.exe", "ab.chatgpt.com", 0.52, 0.08, True),
        ("Weixin.exe", "weixin.qq.com", 0.28, 0.05, False),
    ],
    "hours": [
        0.12, 0.08, 0.05, 0.04, 0.03, 0.06,
        0.15, 0.28, 0.42, 0.55, 0.48, 0.62,
        0.41, 0.52, 0.74, 0.95, 0.68, 0.82,
        0.76, 0.91, 1.14, 0.88, 0.64, 0.35,
    ],
}

DEMO_LIVE_CONNS = [
    {"id": "demo-1", "process": "chrome.exe", "host": "rr3---sn-ogueln7s.googlevideo.com",
     "rule": "GEOSITE:youtube", "exit": "HK-01", "proxied": True,
     "down_bps": 2.9 * fmt.MB, "up_bps": 140 * fmt.KB, "total": 412 * fmt.MB},
    {"id": "demo-2", "process": "codex.exe", "host": "chatgpt.com",
     "rule": "DOMAIN-SUFFIX:chatgpt.com", "exit": "US-West-02", "proxied": True,
     "down_bps": 420 * fmt.KB, "up_bps": 86 * fmt.KB, "total": 68 * fmt.MB},
    {"id": "demo-3", "process": "Doubao.exe", "host": "mcs.doubao.com",
     "rule": "GEOIP:CN", "exit": "DIRECT", "proxied": False,
     "down_bps": 290 * fmt.KB, "up_bps": 44 * fmt.KB, "total": 124 * fmt.MB},
    {"id": "demo-4", "process": "Steam.exe", "host": "steampipe.akamaized.net",
     "rule": "GEOSITE:steam", "exit": "JP-03", "proxied": True,
     "down_bps": 180 * fmt.KB, "up_bps": 12 * fmt.KB, "total": 890 * fmt.MB},
    {"id": "demo-5", "process": "Weixin.exe", "host": "szshort.weixin.qq.com",
     "rule": "GEOIP:CN", "exit": "DIRECT", "proxied": False,
     "down_bps": 0.0, "up_bps": 0.0, "total": 32 * fmt.MB},
    {"id": "demo-6", "process": "msedge.exe", "host": "github.com",
     "rule": "GEOSITE:github", "exit": "SG-01", "proxied": True,
     "down_bps": 0.0, "up_bps": 0.0, "total": 19 * fmt.MB},
]


def normalize_page(name: str) -> str:
    return PAGE_ALIASES.get(name, "仪表盘")


def load_snapshot(demo: bool = False, db=None) -> dict:
    """Load dashboard metrics from SQLite + Bitz Net billing cache."""
    if demo:
        return dict(DEMO_DATA)

    own_db = db is None
    if own_db:
        try:
            db = store.connect(config.db_path(), readonly=True)
        except Exception as exc:
            return {
                "month": 0.0, "quota": 80.0, "today": 0.0, "proxied": 0.0,
                "yesterday": 0.0, "daily_avg": 0.0, "down": 0.0, "up": 0.0,
                "down_bps": 0.0, "up_bps": 0.0, "connections": 0, "stale": True,
                "core_label": "", "top": [], "hours": [0.0] * 24,
                "official": {}, "error": str(exc),
            }

    try:
        settings = config.load_config()
        quota = float(settings.get("quota_gb", 80) or 80)
        reset_stamp = store.get_meta(db, "quota_reset", "")
        since_day = reset_stamp.split(" ")[0] if reset_stamp else None

        month_bytes, days_seen = store.totals(db, days=30, since_day=since_day)
        today_bytes, _ = store.totals(db, days=1)
        proxied_bytes, _ = store.totals(db, days=1, proxied_only=True)
        yest_bytes = store.yesterday_total(db)
        avg_daily = store.daily_average(db, days=7, proxied_only=True)
        live = store.get_live(db)
        stale = bool(live.get("stale", True))
        try:
            official = billing.read()
        except Exception:
            official = {}

        core_label = ""
        raw_core = store.get_meta(db, "core_info", "")
        if raw_core:
            try:
                core_label = json.loads(raw_core).get("label", "")
            except Exception:
                core_label = ""

        top = []
        if today_bytes:
            total_today = today_bytes or 1
            for name, size, p_bytes, host, _chain, _seen in \
                    store.table_rows(db, "process", days=1, limit=5):
                top.append((
                    name or "(unknown)",
                    host or "",
                    size / fmt.GB,
                    size / total_today,
                    p_bytes > size / 2,
                ))

        hours = [0.0] * 24
        for _day, hour, size in store.by_hour(db, days=1):
            if 0 <= int(hour) < 24:
                hours[int(hour)] += size / fmt.GB

        down_bps = float(live.get("down_bps") or 0.0)
        up_bps = float(live.get("up_bps") or 0.0)
        return {
            "month": month_bytes / fmt.GB,
            "quota": quota,
            "today": today_bytes / fmt.GB,
            "proxied": proxied_bytes / fmt.GB,
            "yesterday": float(yest_bytes),
            "daily_avg": float(avg_daily),
            "down": down_bps / fmt.MB,
            "up": up_bps / fmt.MB,
            "down_bps": down_bps,
            "up_bps": up_bps,
            "connections": int(live.get("connections") or 0),
            "days_seen": int(days_seen or 0),
            "stale": stale,
            "core_label": core_label,
            "top": top,
            "hours": hours,
            "official": official,
        }
    except Exception as exc:
        return {
            "month": 0.0, "quota": 80.0, "today": 0.0, "proxied": 0.0,
            "yesterday": 0.0, "daily_avg": 0.0, "down": 0.0, "up": 0.0,
            "down_bps": 0.0, "up_bps": 0.0, "connections": 0, "stale": True,
            "core_label": "", "top": [], "hours": [0.0] * 24,
            "official": {}, "error": str(exc),
        }
    finally:
        if own_db:
            db.close()


class App(tk.Tk):
    """Sentinel desktop window controller."""

    TOAST_SECONDS = 2.4

    def __init__(self, screenshot: str | None = None, scale: float | None = None,
                 demo: bool = False, initial_theme: str | None = None):
        super().__init__()
        self.title("Sentinel")
        self.s = scale if scale else self.detect_scale()
        self.win_w, self.win_h = int(round(W * self.s)), int(round(H * self.s))

        screen_w, screen_h = win32.physical_screen()
        left = max(0, (screen_w - self.win_w) // 2)
        top = max(20, (screen_h - self.win_h) // 3)
        self.geometry(f"{self.win_w}x{self.win_h}+{left}+{top}")
        self.resizable(False, False)

        self.screenshot = screenshot
        self.demo = demo
        self.settings = config.load_config()
        # Reflect real Windows autostart registry truth
        self.settings["autostart"] = config.autostart_enabled()

        if initial_theme == "dark":
            self.theme = "深色"
        elif initial_theme == "light":
            self.theme = "浅色"
        elif initial_theme == "auto":
            self.theme = "跟随系统"
        else:
            self.theme = self.settings.get("theme", "跟随系统")

        theme.set_palette(self.resolved_theme())
        self.configure(bg=PALETTE["bg"])

        self._icon_path = win32.claim_taskbar_identity(self)
        self._db = None
        if not demo:
            try:
                self._db = store.connect(config.db_path())
            except Exception:
                self._db = None

        self.page = "仪表盘"
        self.chart_mode = "live"
        self.data = load_snapshot(demo, db=self._db)
        self._last_heavy_ts = time.time()
        self.history = collections.deque(maxlen=60)
        if demo:
            for i in range(60):
                d_bps = (2.4 + 1.8 * math.sin(i / 6.5) + 0.9 * math.sin(i / 2.3)) * fmt.MB
                u_bps = (0.45 + 0.35 * math.sin(i / 8.0)) * fmt.MB
                self.history.append((max(0.0, d_bps), max(0.0, u_bps)))

        # Navigation & interaction state
        self.hits: list = []
        self.hover_id: str | None = None
        self.chart_bounds: tuple | None = None
        self.chart_hover_idx: int | None = None
        self._seg_active: dict[str, int] = {}
        self._seg_geo: dict[str, list] = {}
        self._minimized = False

        # Live connections state
        self.live_conns: list[dict] = list(DEMO_LIVE_CONNS) if demo else []
        self._live_prev_totals: dict[str, tuple[int, int]] = {}
        self._live_prev_ts: float = time.time()
        self.live_paused = False
        self.live_search = ""
        self.live_filter = "全部"
        self.live_active_only = False
        self.live_sort_key = "speed"
        self.live_sort_desc = True
        self.live_offset = 0.0
        self.live_target = 0.0
        self.live_viewport_h = 460
        self.live_row_h = 54
        self._fetching_live = False

        # Records & Detail state
        self.range_label = "今日"
        self.dim = "进程"
        self.filters: set[str] = set()
        self.sort_key = "用量"
        self.sort_desc = True
        self.records_search = ""
        self.records: list = []
        self.records_total = 0
        self.records_days = 0
        self.records_offset = 0.0
        self.records_target = 0.0
        self.records_viewport_h = 430
        self.records_row_h = 52
        self._records_dirty = True
        self.detail: str | None = None
        self.detail_dim: str | None = None

        # Background tasks & Toast
        self._bg_queue: queue.Queue = queue.Queue()
        self.tray_events: queue.Queue = queue.Queue()
        self.tray = None
        self._trays: list = []
        self._tray_retry_at = 0.0
        self._last_tray_tip = 0.0
        self.syncing = False
        self.discovering = False
        self.toast_text = ""
        self._toast_item = None
        self._toast_photo = None
        self._toast_token = 0

        # Canvas, Renderer & Animator
        self.canvas = renderer.ScaledCanvas(self, self.s)
        self.canvas.pack(fill="both", expand=True)
        self.r = renderer.Renderer(self.canvas, self.s)
        self.anim = anim.Animator(self)
        self._theme_epoch_seen = theme.THEME_EPOCH

        # Borderless search Entry (placed dynamically only when focused or non-empty)
        self.search_box_coords: tuple | None = None
        self._search_var = tk.StringVar()
        self._search_var.trace_add("write", self._on_search_changed)
        self._search_entry = tk.Entry(
            self.canvas.inner,
            textvariable=self._search_var,
            bd=0,
            highlightthickness=0,
            relief="flat",
            font=("Microsoft YaHei UI", max(9, int(round(12)))),
        )
        self._search_entry.bind("<FocusOut>", lambda _e: self._on_search_blur())
        self._search_entry.bind("<Escape>", lambda _e: self._exit_search())
        self._search_active = False

        # Apply initial topmost preference
        if self.settings.get("topmost", False) and not screenshot:
            try:
                self.attributes("-topmost", True)
            except Exception:
                pass

        # Event bindings
        self.protocol("WM_DELETE_WINDOW", self.close_window)
        self.bind("<Control-q>", lambda _e: self.quit_app())
        self.bind("<Control-f>", lambda _e: self._focus_search())
        self.bind("<Control-r>", lambda _e: self._shortcut_refresh())
        self.bind("<Escape>", lambda _e: self._on_escape())
        for idx, pname in enumerate(("仪表盘", "实时连接", "记录", "设置"), start=1):
            self.bind(str(idx), lambda _e, p=pname: self._shortcut_page(p))

        self.canvas.bind("<MouseWheel>", self.on_wheel)
        self.canvas.bind("<Button-4>", lambda e: self.on_wheel(e, 1))
        self.canvas.bind("<Button-5>", lambda e: self.on_wheel(e, -1))
        self.canvas.bind("<Button-1>", self.on_click)
        self.canvas.bind("<Motion>", self.on_motion)
        self.canvas.bind("<Leave>", lambda _e: self._on_leave())

        self.redraw()
        self.after(60, self._style_window)
        if not screenshot:
            self.after(80, self._reveal_window)
        self.after(140, self._start_tray)
        self.after(100, self._poll_queues)
        self.after(1000, self.tick)
        if screenshot:
            self.after(1100, self.capture)

    def _reveal_window(self) -> None:
        """Ensure the window is mapped, restored, and visible above background shells."""
        try:
            self.deiconify()
            win32.ensure_visible(self)
            self.lift()
            want_top = bool(self.settings.get("topmost", False))
            self.attributes("-topmost", True)
            self.after(200, lambda: self.attributes("-topmost", want_top))
        except Exception:
            pass

    # --- Window Chrome & Tray -------------------------------------------
    def detect_scale(self) -> float:
        value = win32.screen_scale()
        try:
            phys_w, _ = win32.physical_screen()
            logical_w = self.winfo_screenwidth()
            if logical_w:
                ratio = round(phys_w / logical_w, 2)
                if 1.0 <= ratio <= 3.0:
                    value = max(value, ratio)
        except Exception:
            pass
        return value

    def _style_window(self) -> None:
        win32.style_titlebar(self, PALETTE["name"] == "dark")
        win32.set_window_icon(self, self._icon_path)

    def _start_tray(self) -> None:
        if self.screenshot or not tray_mod.available():
            return
        if not self._icon_path.exists():
            return
        for old in self._trays:
            try:
                old.stop()
            except Exception:
                pass
        self._trays = []
        self.tray = tray_mod.Tray(
            str(self._icon_path),
            f"Sentinel v{__version__} · 正在记录流量",
            lambda: self.tray_events.put("open"),
            lambda: self.tray_events.put("quit"),
            on_sync=lambda: self.tray_events.put("sync"),
        )
        self._trays.append(self.tray)
        if not self.tray.start():
            self.tray = None

    def _poll_queues(self) -> None:
        try:
            if not self.winfo_exists():
                return
        except Exception:
            return

        # Drain tray events
        try:
            while True:
                ev = self.tray_events.get_nowait()
                if ev == "open":
                    self.show_window()
                elif ev == "sync":
                    self.sync_official_quota()
                elif ev == "quit":
                    self.quit_app()
                    return
        except queue.Empty:
            pass

        # Drain background worker results
        try:
            while True:
                msg = self._bg_queue.get_nowait()
                self._handle_bg_message(msg)
        except queue.Empty:
            pass

        self.after(100, self._poll_queues)

    def _handle_bg_message(self, msg: tuple) -> None:
        kind = msg[0]
        if kind == "live_conns":
            self._fetching_live = False
            if not self.live_paused:
                self.live_conns = msg[1]
                if self.page == "实时连接":
                    self.redraw_fast()
        elif kind == "close_conn_done":
            ok, proc = msg[1], msg[2]
            if ok:
                self.toast(f"已断开 {proc or '连接'}")
                self.refresh_live_connections()
            else:
                self.toast("断开失败，可能连接已关闭")
        elif kind == "sync_done":
            self.syncing = False
            ok, text = msg[1], msg[2]
            self.data = load_snapshot(self.demo, db=self._db)
            self.toast(text)
            self.redraw_fast()
        elif kind == "discover_done":
            self.discovering = False
            found = msg[1]
            if found:
                self.set_setting("controller", found)
                self.toast(f"已发现控制口：{found}")
            else:
                self.toast("未探测到可用控制口，请确认 Bitz Net 已运行")
            self.redraw_fast()

    def show_window(self) -> None:
        self._minimized = False
        self.deiconify()
        try:
            import ctypes
            ctypes.windll.user32.ShowWindow(self.winfo_id(), 9)
        except Exception:
            pass
        self.lift()
        self.focus_force()
        self.redraw()

    def close_window(self) -> None:
        if self.settings.get("close_quits", False):
            self.quit_app()
            return
        if not (self.tray and self.tray.alive()):
            now = time.time()
            if now - self._tray_retry_at > 5:
                self._tray_retry_at = now
                self._start_tray()
        alive = bool(self.tray and self.tray.alive())
        if alive and not self.tray.ping():
            if not self.tray.readd():
                self.tray = None
                alive = False
        if alive:
            self.withdraw()
            return
        self.quit_app()

    def quit_app(self) -> None:
        for instance in self._trays:
            try:
                instance.stop()
            except Exception:
                pass
        self._trays = []
        self.tray = None
        if self._db is not None:
            try:
                self._db.close()
            except Exception:
                pass
            self._db = None
        self.destroy()

    def _minimize(self) -> None:
        self._minimized = True
        try:
            self.iconify()
        except Exception:
            pass

    # --- Theme & Helpers ------------------------------------------------
    def resolved_theme(self) -> str:
        if self.theme == "跟随系统":
            try:
                import winreg
                key = winreg.OpenKey(
                    winreg.HKEY_CURRENT_USER,
                    r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
                )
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
        self.after(200, self._repaint_for_theme)

    def _repaint_for_theme(self) -> None:
        theme.set_palette(self.resolved_theme())
        self.r.invalidate()
        self.configure(bg=PALETTE["bg"])
        self._style_window()
        self.redraw()

    def switch_default(self, key: str) -> bool:
        return SWITCH_DEFAULTS.get(key, False)

    def set_setting(self, key: str, value) -> None:
        self.settings[key] = value
        if key == "autostart":
            if config.set_autostart(bool(value)):
                self.toast("开机自启已开启" if value else "开机自启已关闭")
            else:
                self.toast("开机自启写入失败")
        try:
            config.save_config(self.settings)
        except Exception:
            self.toast("配置写入失败")

    # --- Search Entry Lifecycle -----------------------------------------
    def search_focused(self) -> bool:
        try:
            return self.focus_get() == self._search_entry
        except Exception:
            return False

    def _current_search_query(self) -> str:
        return self.live_search if self.page == "实时连接" else self.records_search

    def _on_search_changed(self, *_args) -> None:
        if self._search_active:
            return
        val = self._search_var.get()
        if self.page == "实时连接":
            if val != self.live_search:
                self.live_search = val
                self.live_offset = 0.0
                self.live_target = 0.0
                self.redraw_fast()
        elif self.page == "记录":
            if val != self.records_search:
                self.records_search = val
                self.records_offset = 0.0
                self.records_target = 0.0
                self._records_dirty = True
                self.redraw()

    def _sync_search_entry(self) -> None:
        show = (
            self.page in ("实时连接", "记录")
            and not self.detail
            and self.search_box_coords is not None
            and not self.screenshot
            and (self.search_focused() or bool(self._current_search_query()))
        )
        if not show:
            self._search_entry.place_forget()
            return
        x1, y1, x2, y2 = self.search_box_coords
        self._search_active = True
        cur = self._current_search_query()
        if self._search_var.get() != cur:
            self._search_var.set(cur)
        self._search_active = False

        self._search_entry.configure(
            bg=PALETTE["card"],
            fg=PALETTE["text"],
            insertbackground=PALETTE["accent"],
            font=("Microsoft YaHei UI", max(9, int(round(11 * self.s)))),
        )
        ex = int(round((x1 + 32) * self.s))
        ey = int(round((y1 + 7) * self.s))
        ew = max(40, int(round((x2 - x1 - 62) * self.s)))
        eh = max(16, int(round((y2 - y1 - 14) * self.s)))
        self._search_entry.place(x=ex, y=ey, width=ew, height=eh)

    def _focus_search(self) -> None:
        if self.page not in ("实时连接", "记录") or self.detail:
            return
        if self.search_box_coords is None:
            return
        x1, y1, x2, y2 = self.search_box_coords
        self._search_active = True
        self._search_var.set(self._current_search_query())
        self._search_active = False
        self._search_entry.configure(
            bg=PALETTE["card"],
            fg=PALETTE["text"],
            insertbackground=PALETTE["accent"],
        )
        self._search_entry.place(
            x=int(round((x1 + 32) * self.s)),
            y=int(round((y1 + 7) * self.s)),
            width=max(40, int(round((x2 - x1 - 62) * self.s))),
            height=max(16, int(round((y2 - y1 - 14) * self.s))),
        )
        self._search_entry.focus_set()
        self.redraw_fast()

    def _on_search_blur(self) -> None:
        if not self._current_search_query():
            self._search_entry.place_forget()
            self.redraw_fast()

    def _exit_search(self) -> None:
        self.canvas.inner.focus_set()
        if self._current_search_query():
            self.clear_search()
        else:
            self._search_entry.place_forget()
            self.redraw_fast()

    def clear_search(self) -> None:
        self._search_active = True
        self._search_var.set("")
        self._search_active = False
        if self.page == "实时连接":
            self.live_search = ""
            self.live_offset = 0.0
            self.live_target = 0.0
            self.redraw_fast()
        elif self.page == "记录":
            self.records_search = ""
            self.records_offset = 0.0
            self.records_target = 0.0
            self._records_dirty = True
            self.redraw()

    # --- Navigation & Shortcuts -----------------------------------------
    def navigate(self, page: str) -> None:
        target = normalize_page(page)
        if target == self.page and not self.detail:
            return
        self.page = target
        self.detail = None
        self.hover_id = None
        self.chart_hover_idx = None
        if target == "记录":
            self._records_dirty = True
        elif target == "实时连接":
            self.refresh_live_connections()
        self.redraw()

    def _shortcut_page(self, page: str) -> None:
        if self.search_focused():
            return
        self.navigate(page)

    def _shortcut_refresh(self) -> None:
        if self.page == "实时连接":
            self.refresh_live_connections()
            self.toast("已刷新实时连接")
        elif self.page == "记录":
            self._records_dirty = True
            self.redraw()
            self.toast("已刷新记录")
        else:
            self.data = load_snapshot(self.demo, db=self._db)
            self.redraw()

    def _on_escape(self) -> None:
        if self.detail:
            self.close_detail()
        elif self.page in ("实时连接", "记录") and self._current_search_query():
            self.clear_search()
        else:
            self._minimize()

    # --- Hit Testing, Hover, Wheel, Click -------------------------------
    def hit(self, x1: float, y1: float, x2: float, y2: float, action,
            hit_id: str | None = None, cursor: str = "hand2") -> None:
        self.hits.append(((x1, y1, x2, y2), action, hit_id, cursor))

    def on_motion(self, event) -> None:
        x, y = event.x / self.s, event.y / self.s
        new_hover = None
        new_cursor = ""
        for (x1, y1, x2, y2), _action, hid, cursor in reversed(self.hits):
            if x1 <= x <= x2 and y1 <= y <= y2:
                new_hover = hid
                new_cursor = cursor
                break
        self.configure(cursor=new_cursor)

        need_redraw = (new_hover != self.hover_id)
        self.hover_id = new_hover

        if self.page == "仪表盘" and self.chart_bounds:
            px1, py1, px2, py2, count = self.chart_bounds
            if px1 <= x <= px2 and py1 <= y <= py2 and count >= 2:
                if self.chart_mode == "live":
                    idx = int(round((x - px1) / max(1.0, px2 - px1) * (count - 1)))
                else:
                    idx = int((x - px1) / max(1.0, px2 - px1) * count)
                idx = max(0, min(count - 1, idx))
                if idx != self.chart_hover_idx:
                    self.chart_hover_idx = idx
                    need_redraw = True
            elif self.chart_hover_idx is not None:
                self.chart_hover_idx = None
                need_redraw = True

        if need_redraw:
            self.redraw_fast()

    def _on_leave(self) -> None:
        if self.hover_id is not None or self.chart_hover_idx is not None:
            self.hover_id = None
            self.chart_hover_idx = None
            self.configure(cursor="")
            self.redraw_fast()

    def on_click(self, event) -> None:
        x, y = event.x / self.s, event.y / self.s
        # Check search box click
        if (
            self.page in ("实时连接", "记录")
            and not self.detail
            and self.search_box_coords is not None
        ):
            sx1, sy1, sx2, sy2 = self.search_box_coords
            # Let clear button take precedence if query is non-empty
            if sx1 <= x <= sx2 - 28 and sy1 <= y <= sy2:
                self._focus_search()
                return

        if self.search_focused():
            self.canvas.inner.focus_set()

        for (x1, y1, x2, y2), action, _hid, _cur in reversed(self.hits):
            if x1 <= x <= x2 and y1 <= y <= y2:
                if action:
                    action()
                return

    def on_wheel(self, event, direction=None) -> None:
        if self.detail or self.page not in ("记录", "实时连接"):
            return
        if direction is None:
            step = getattr(event, "delta", 0)
            direction = -1 if step > 0 else 1

        if self.page == "记录":
            content = len(self.records) * self.records_row_h
            limit = max(0.0, content - self.records_viewport_h)
            if limit <= 0:
                return
            self.records_target = max(0.0, min(limit, self.records_target + direction * 104))
            self.anim.tween(
                "scroll:records",
                self.records_offset,
                self.records_target,
                0.18,
                on_frame=self._set_records_offset,
            )
        else:
            conns = self.live_filtered_connections()
            content = len(conns) * self.live_row_h
            limit = max(0.0, content - self.live_viewport_h)
            if limit <= 0:
                return
            self.live_target = max(0.0, min(limit, self.live_target + direction * 108))
            self.anim.tween(
                "scroll:live",
                self.live_offset,
                self.live_target,
                0.18,
                on_frame=self._set_live_offset,
            )

    def _set_records_offset(self, val: float) -> None:
        self.records_offset = val
        self.redraw_fast()

    def _set_live_offset(self, val: float) -> None:
        self.live_offset = val
        self.redraw_fast()

    # --- Page Actions ---------------------------------------------------
    def live_samples(self) -> list[tuple[float, float]]:
        return list(self.history)

    def pick_chart(self, index: int) -> None:
        self.chart_mode = "live" if index == 0 else "24h"
        self.chart_hover_idx = None

    def open_process_detail(self, name: str) -> None:
        self.page = "记录"
        self.dim = "进程"
        self.detail = name
        self.detail_dim = "process"
        self.redraw()

    def open_detail(self, name: str) -> None:
        self.detail = name
        self.detail_dim = {"进程": "process", "域名": "host", "节点": "chain"}.get(self.dim, "process")
        self.redraw()

    def close_detail(self) -> None:
        self.detail = None
        self.detail_dim = None
        self._records_dirty = True
        self.redraw()

    def days_for_range(self) -> int:
        return {"今日": 1, "本周": 7, "本月": 30, "一年": 365}.get(self.range_label, 1)

    def pick_range(self, index_or_label) -> None:
        ranges = ("今日", "本周", "本月", "一年")
        label = ranges[index_or_label] if isinstance(index_or_label, int) else index_or_label
        self.records_offset = self.records_target = 0.0
        self.range_label = label
        self.detail = None
        self._records_dirty = True
        self.redraw()

    def pick_dim(self, index_or_label) -> None:
        dims = ("进程", "域名", "节点")
        label = dims[index_or_label] if isinstance(index_or_label, int) else index_or_label
        self.records_offset = self.records_target = 0.0
        self.dim = label
        self.detail = None
        self._records_dirty = True
        self.redraw()

    def toggle_filter(self, label: str) -> None:
        self.records_offset = self.records_target = 0.0
        if label in self.filters:
            self.filters.discard(label)
        else:
            self.filters.add(label)
        self._records_dirty = True
        self.redraw()

    def pick_sort(self, label: str) -> None:
        self.records_offset = self.records_target = 0.0
        if self.sort_key == label:
            self.sort_desc = not self.sort_desc
        else:
            self.sort_key = label
            self.sort_desc = True
        self.records.sort(key=self.sort_value, reverse=self.sort_desc)
        self.redraw_fast()

    def sort_value(self, row):
        name, total = row[0], row[1]
        if self.sort_key == "名称":
            return (name or "").lower()
        return total

    def load_records(self) -> None:
        self.records = []
        self.records_total = 0
        self.records_days = 0
        if self.demo:
            stamp = time.strftime("%Y-%m-%d %H")
            term = self.records_search.strip().lower()
            rows = []
            for name, host, size_gb, _share, proxied in DEMO_DATA["top"]:
                chain = "HK-01" if proxied else "DIRECT"
                disp_name = host if self.dim == "域名" else (chain if self.dim == "节点" else name)
                sub_name = name if self.dim in ("域名", "节点") else host
                if self.filters == {"代理"} and not proxied:
                    continue
                if self.filters == {"直连"} and proxied:
                    continue
                if term and term not in disp_name.lower() and term not in sub_name.lower() and term not in chain.lower():
                    continue
                b = size_gb * fmt.GB
                rows.append((disp_name, b, b if proxied else 0.0, sub_name, chain, stamp, proxied))
            self.records = rows
            self.records.sort(key=self.sort_value, reverse=self.sort_desc)
            self.records_total = sum(r[1] for r in rows) or 1
            self.records_days = 12
            return

        db = self._db
        own = False
        if db is None:
            try:
                db = store.connect(config.db_path(), readonly=True)
                own = True
            except Exception:
                return
        try:
            days = self.days_for_range()
            proxied = None
            if self.filters == {"代理"}:
                proxied = True
            elif self.filters == {"直连"}:
                proxied = False
            column = {"进程": "process", "域名": "host", "节点": "chain"}.get(self.dim, "process")
            rows = store.table_rows(db, column, days=days, proxied=proxied,
                                    search=self.records_search, limit=400)
            self.records = [tuple(row) + (row[2] > row[1] / 2,) for row in rows]
            if self.records_search.strip():
                self.records_total = sum(r[1] for r in self.records) or 1
                _, recorded = store.totals(db, days=days, proxied=proxied)
            else:
                total, recorded = store.totals(db, days=days, proxied=proxied)
                self.records_total = total or 1
            self.records_days = recorded
            self.records.sort(key=self.sort_value, reverse=self.sort_desc)
        finally:
            if own:
                db.close()

    # --- Live Connections Logic -----------------------------------------
    def refresh_live_connections(self, manual: bool = False) -> None:
        if self.demo:
            self.live_conns = list(DEMO_LIVE_CONNS)
            if manual:
                self.toast("已刷新实时连接（演示）")
            self.redraw_fast()
            return
        if self._fetching_live:
            return
        if manual:
            self.toast("正在刷新实时连接…")
        self._fetching_live = True
        ctrl = self.settings.get("controller", "http://127.0.0.1:39797")

        def worker():
            raw = collector.fetch_live_connections(ctrl, timeout=2.5)
            now = time.time()
            elapsed = max(0.2, now - self._live_prev_ts)
            prev = self._live_prev_totals
            nxt = {}
            parsed = []
            for item in raw:
                cid = str(item.get("id") or "")
                down = int(item.get("download") or 0)
                up = int(item.get("upload") or 0)
                nxt[cid] = (down, up)
                if cid in prev:
                    d_bps = max(0.0, (down - prev[cid][0]) / elapsed)
                    u_bps = max(0.0, (up - prev[cid][1]) / elapsed)
                else:
                    d_bps = u_bps = 0.0
                meta = item.get("metadata") or {}
                chain_str = " > ".join(item.get("chains") or [])
                rule = str(item.get("rule") or "")
                rule_payload = str(item.get("rulePayload") or "")
                rule_disp = f"{rule}:{rule_payload}" if rule and rule_payload else (rule or "—")
                parsed.append({
                    "id": cid,
                    "process": str(meta.get("process") or "(unknown)"),
                    "host": str(meta.get("host") or meta.get("destinationIP") or ""),
                    "rule": rule_disp,
                    "exit": fmt.short_chain(chain_str),
                    "proxied": fmt.is_proxied_chain(chain_str),
                    "down_bps": d_bps,
                    "up_bps": u_bps,
                    "total": down + up,
                })
            self._live_prev_totals = nxt
            self._live_prev_ts = now
            self._bg_queue.put(("live_conns", parsed))

        threading.Thread(target=worker, daemon=True).start()

    def live_filtered_connections(self) -> list[dict]:
        term = self.live_search.strip().lower()
        out = []
        for c in self.live_conns:
            if self.live_filter == "代理" and not c["proxied"]:
                continue
            if self.live_filter == "直连" and c["proxied"]:
                continue
            if self.live_active_only and (c["down_bps"] + c["up_bps"]) <= 0:
                continue
            if term:
                hay = f"{c['process']} {c['host']} {c['rule']} {c['exit']}".lower()
                if term not in hay:
                    continue
            out.append(c)
        key = self.live_sort_key
        if key == "name":
            out.sort(key=lambda c: c["process"].lower(), reverse=self.live_sort_desc)
        elif key == "total":
            out.sort(key=lambda c: c["total"], reverse=self.live_sort_desc)
        else:
            out.sort(key=lambda c: (c["down_bps"] + c["up_bps"], c["total"]),
                     reverse=self.live_sort_desc)
        return out

    def toggle_live_pause(self) -> None:
        self.live_paused = not self.live_paused
        self.toast("已暂停刷新实时列表" if self.live_paused else "已恢复实时刷新")
        self.redraw_fast()

    def pick_live_filter(self, index: int) -> None:
        self.live_filter = ("全部", "代理", "直连")[index]
        self.live_offset = self.live_target = 0.0
        self.redraw_fast()

    def toggle_live_active_only(self) -> None:
        self.live_active_only = not self.live_active_only
        self.live_offset = self.live_target = 0.0
        self.redraw_fast()

    def pick_live_sort(self, key: str) -> None:
        if self.live_sort_key == key:
            self.live_sort_desc = not self.live_sort_desc
        else:
            self.live_sort_key = key
            self.live_sort_desc = True
        self.redraw_fast()

    def disconnect_conn(self, cid: str, proc: str) -> None:
        if self.demo:
            self.live_conns = [c for c in self.live_conns if c["id"] != cid]
            self.toast(f"已断开 {proc or '连接'}（演示）")
            self.redraw_fast()
            return
        ctrl = self.settings.get("controller", "http://127.0.0.1:39797")

        def worker():
            ok = collector.close_connection(ctrl, cid)
            self._bg_queue.put(("close_conn_done", ok, proc))

        threading.Thread(target=worker, daemon=True).start()

    # --- Settings & Data Actions ----------------------------------------
    def _dialogs(self):
        from .. import gui as gui_mod
        return gui_mod.messagebox, gui_mod.simpledialog

    def pick_theme(self, index: int) -> None:
        self.apply_theme(("跟随系统", "浅色", "深色")[index])

    def pick_interval_at(self, index: int) -> None:
        if index == 3:
            self.pick_interval_custom()
            return
        seconds = (1, 2, 5)[index]
        self.set_setting("interval", float(seconds))
        self.toast(f"采集间隔改为 {seconds} 秒")

    def pick_interval_custom(self) -> None:
        _mb, sd = self._dialogs()
        value = sd.askinteger(
            "采集间隔", "多少秒采样一次？（1–30）",
            initialvalue=int(float(self.settings.get("interval", 1))),
            minvalue=1, maxvalue=30, parent=self,
        )
        if not value:
            return
        self.set_setting("interval", float(value))
        self.toast(f"采集间隔改为 {value} 秒")

    def toggle_switch(self, key: str) -> None:
        current = bool(self.settings.get(key, self.switch_default(key)))
        target = not current
        self.set_setting(key, target)
        if key == "topmost":
            try:
                self.attributes("-topmost", target)
            except Exception:
                pass
        if key != "autostart":
            self.toast("已开启" if target else "已关闭")
        self.anim.tween(
            f"sw:{key}",
            1.0 if current else 0.0,
            1.0 if target else 0.0,
            0.16,
            on_frame=lambda _v: self.redraw_fast(),
            on_done=lambda: self.redraw_fast(),
        )

    def ask_controller(self) -> None:
        _mb, sd = self._dialogs()
        current = self.settings.get("controller", "http://127.0.0.1:39797")
        value = sd.askstring("修改内核控制口", "输入 Clash / mihomo 控制口地址：",
                             initialvalue=current, parent=self)
        if not value:
            return
        cleaned = value.strip().rstrip("/")
        if not cleaned.startswith("http"):
            cleaned = "http://" + cleaned
        self.set_setting("controller", cleaned)
        self.toast(f"控制口已设为 {cleaned}")
        self.redraw_fast()

    def discover_controller_async(self) -> None:
        if self.discovering:
            return
        if self.demo:
            self.toast("演示模式：已模拟控制口探测")
            return
        self.discovering = True
        self.redraw_fast()
        preferred = self.settings.get("controller", "http://127.0.0.1:39797")

        def worker():
            found = config.discover_controller(preferred)
            self._bg_queue.put(("discover_done", found))

        threading.Thread(target=worker, daemon=True).start()

    def start_daemon_action(self) -> None:
        if self.demo:
            self.toast("演示模式：采集器模拟运行中")
            return
        from .. import cli
        res = cli.ensure_daemon()
        if res in ("started", "already running"):
            self.toast("后台采集器已启动，正在等待首条数据…")
            self.after(1200, self._refresh_after_start)
        else:
            self.toast(f"启动失败：{res}")

    def _refresh_after_start(self) -> None:
        self.data = load_snapshot(self.demo, db=self._db)
        self.redraw_fast()

    def sync_official_quota(self) -> None:
        if self.syncing:
            return
        if self.demo:
            self.toast("演示模式：官方额度已刷新")
            return
        self.syncing = True
        self.redraw_fast()

        def worker():
            before = billing.read()
            since = before.get("updated_at", 0.0)
            res = nudge.nudge()
            if res in ("no-exe",):
                self._bg_queue.put(("sync_done", False, "未找到 Bitz Net 客户端程序"))
                return
            if res == "running-hidden":
                info = billing.read()
                msg = "Bitz Net 在托盘中，已读取最新本地缓存" if info else "请先打开一次 Bitz Net 刷新订阅"
                self._bg_queue.put(("sync_done", bool(info), msg))
                return
            changed = nudge.wait_for_change(since, timeout=10.0)
            if changed:
                self._bg_queue.put(("sync_done", True, "官方额度已同步最新数据"))
            else:
                self._bg_queue.put(("sync_done", False, "已触发客户端刷新，请稍候片刻查看"))

        threading.Thread(target=worker, daemon=True).start()

    def ask_quota(self) -> None:
        _mb, sd = self._dialogs()
        value = sd.askfloat(
            "修改套餐额度",
            "你的套餐每月多少 GB？（无官方缓存时作为总额度参考，例如 80）",
            initialvalue=float(self.settings.get("quota_gb", 80) or 80),
            minvalue=1, maxvalue=100000, parent=self,
        )
        if not value:
            return
        self.set_setting("quota_gb", value)
        self.set_setting("quota_set", True)
        self.data = load_snapshot(self.demo, db=self._db)
        self.redraw()
        self.toast(f"额度已设为 {value:g} GB")

    def reset_quota(self) -> None:
        if self.demo:
            self.toast("已重置本月起点（演示）")
            return
        try:
            db = store.connect(config.db_path())
            store.set_meta(db, "quota_reset", time.strftime("%Y-%m-%d %H:%M"))
            db.commit()
            db.close()
        except Exception:
            self.toast("重置失败")
            return
        self.data = load_snapshot(self.demo, db=self._db)
        self.redraw()
        self.toast("已从今日起重新计算本机本月额度")

    def cycle_warn_pct(self) -> None:
        choices = (70, 80, 90)
        cur = int(self.settings.get("quota_warn_pct", 80))
        nxt = choices[(choices.index(cur) + 1) % len(choices)] if cur in choices else 80
        self.set_setting("quota_warn_pct", nxt)
        self.toast(f"额度预警阈值设为 {nxt}%")
        self.redraw_fast()

    def open_data_dir(self) -> None:
        if win32.open_folder(config.data_dir()):
            self.toast("已打开数据目录")
        else:
            self.toast("无法打开目录")

    def export_csv(self) -> None:
        if self.demo:
            self.toast("演示模式已模拟导出 CSV")
            return
        try:
            db = store.connect(config.db_path(), readonly=True)
        except Exception:
            self.toast("数据库不可用，无法导出")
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
                                     f"{size / fmt.MB:.2f}"])
        except Exception as exc:
            self.toast(f"导出失败：{exc}")
            return
        self.toast(f"已导出 {len(rows)} 行到 {target.name}")

    def clear_data(self) -> None:
        mb, _sd = self._dialogs()
        if not mb.askyesno("清空数据", "365 天的记录将全部删除且不可恢复。\n确定继续？"):
            return
        if self.demo:
            self.toast("记录已清空（演示）")
            return
        try:
            db = store.connect(config.db_path())
            store.clear_all(db)
            db.commit()
            db.close()
        except Exception:
            self.toast("清空失败")
            return
        self._records_dirty = True
        self.data = load_snapshot(self.demo, db=self._db)
        self.redraw()
        self.toast("记录已清空")

    # --- Toast Notification ---------------------------------------------
    def toast(self, text: str) -> None:
        self.toast_text = text
        self._toast_token += 1
        token = self._toast_token
        self.anim.tween(
            "toast:alpha", 0.0, 1.0, 0.20,
            on_frame=lambda _v: self._paint_toast(),
            on_done=lambda: self.after(
                int((self.TOAST_SECONDS - 0.55) * 1000),
                lambda t=token: self._fade_toast(t),
            ),
        )

    def _fade_toast(self, token: int) -> None:
        if token != self._toast_token:
            return
        self.anim.tween(
            "toast:alpha", 1.0, 0.0, 0.35,
            on_frame=lambda _v: self._paint_toast(),
            on_done=lambda t=token: self._clear_toast(t),
        )

    def _clear_toast(self, token: int) -> None:
        if token != self._toast_token:
            return
        self.toast_text = ""
        if self._toast_item:
            try:
                self.canvas.delete(self._toast_item)
            except Exception:
                pass
            self._toast_item = None

    def _paint_toast(self) -> None:
        from PIL import Image, ImageDraw, ImageTk

        if not self.toast_text:
            return
        alpha = float(self.anim.value("toast:alpha", 1.0))
        if alpha <= 0.01:
            if self._toast_item:
                self.canvas.delete(self._toast_item)
                self._toast_item = None
            return

        r = self.r
        px_w = max(80, int(round((r.measure(self.toast_text, 12, bold=True) + 34) * self.s)))
        px_h = max(28, int(round(36 * self.s)))
        ss = 2
        img = Image.new("RGBA", (px_w * ss, px_h * ss), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        bg_rgb = theme.hex_to_rgb(PALETTE["tooltip_bg"])
        bd_rgb = theme.hex_to_rgb(PALETTE["tooltip_border"])
        d.rounded_rectangle(
            (0, 0, px_w * ss - 1, px_h * ss - 1),
            radius=px_h * ss // 2,
            fill=bg_rgb + (int(242 * alpha),),
            outline=bd_rgb + (int(255 * alpha),),
            width=ss,
        )
        small = img.resize((px_w, px_h), Image.LANCZOS)
        # Render crisp text onto toast
        font = r._font(12, bold=True, is_ascii=self.toast_text.isascii())
        left, top, right, bottom = r._probe.textbbox((0, 0), self.toast_text, font=font)
        tx = (px_w - (right - left)) / 2 - left
        ty = (px_h - (bottom - top)) / 2 - top
        fg_rgb = theme.hex_to_rgb(PALETTE["tooltip_text"])
        ImageDraw.Draw(small).text((tx, ty), self.toast_text, font=font,
                                   fill=fg_rgb + (int(255 * alpha),))

        photo = ImageTk.PhotoImage(small)
        self._toast_photo = photo
        slide_y = 626 + (1.0 - alpha) * 10
        tx_pos = X0 + (XR - X0) / 2 - (px_w / self.s) / 2
        if self._toast_item is None:
            self._toast_item = self.canvas.create_image(tx_pos, slide_y, anchor="nw", image=photo)
        else:
            self.canvas.itemconfigure(self._toast_item, image=photo)
            self.canvas.coords(self._toast_item, int(round(tx_pos * self.s)),
                               int(round(slide_y * self.s)))
        try:
            self.canvas.tag_raise(self._toast_item)
        except Exception:
            pass

    # --- Drawing Orchestration ------------------------------------------
    def redraw(self) -> None:
        if self.page == "记录" and not self.detail and self._records_dirty:
            self.load_records()
            self._records_dirty = False
        self.redraw_fast()

    def redraw_fast(self) -> None:
        if self._theme_epoch_seen != theme.THEME_EPOCH:
            self.r.invalidate()
            self._theme_epoch_seen = theme.THEME_EPOCH

        self.r.begin_frame()
        self.canvas.delete("all")
        self.canvas.inner.configure(bg=PALETTE["bg"])
        self.hits = []
        self.search_box_coords = None
        self.chart_bounds = None

        self.draw_rail()

        if self.page == "仪表盘":
            page_dashboard.draw_dashboard(self, self.r)
        elif self.page == "实时连接":
            page_live.draw_live(self, self.r)
        elif self.page == "记录":
            page_records.draw_records(self, self.r)
        else:
            page_settings.draw_settings(self, self.r)

        self._sync_search_entry()
        self._toast_item = None
        if self.toast_text and float(self.anim.value("toast:alpha", 0.0)) > 0.01:
            self._paint_toast()

    def draw_rail(self) -> None:
        r = self.r
        r.canvas.create_rectangle(0, 0, RAIL, H, fill=PALETTE["rail"], width=0)
        r.canvas.create_line(RAIL, 0, RAIL, H, fill=PALETTE["rail_border"], width=1)

        # Brand mark + crisp title
        icon = r.brand_icon(34)
        if icon is not None:
            r.canvas.create_image(18, 20, anchor="nw", image=icon)
        r.txt(58, 22, "Sentinel", size=17, colour=PALETTE["text"], bold=True)
        r.txt(58, 43, f"v{__version__}", size=11, colour=PALETTE["faint"])

        # Nav items
        nav_items = (
            ("仪表盘", "dashboard"),
            ("实时连接", "live"),
            ("记录", "records"),
            ("设置", "settings"),
        )
        nav_top = 86
        for index, (label, icon_kind) in enumerate(nav_items):
            ny = nav_top + index * 46
            active = (label == self.page)
            hid = f"nav:{label}"
            hovered = (self.hover_id == hid)

            if active:
                r.rr(10, ny, RAIL - 10, ny + 38, 10, fill=PALETTE["accent_soft"])
                r.rr(10, ny + 9, 13.5, ny + 29, 1.75, fill=PALETTE["accent"])
            elif hovered:
                r.rr(10, ny, RAIL - 10, ny + 38, 10, fill=PALETTE["well"])

            col = PALETTE["accent"] if active else (PALETTE["text"] if hovered else PALETTE["sub"])
            r.icon(icon_kind, 28, ny + 19, 15, col)
            r.txt(46, ny + 19, label, size=TYPE["subhead"], colour=col, bold=active, anchor="w")

            if label == "实时连接":
                conns = int(self.data.get("connections", 0))
                if conns > 0:
                    r.badge(RAIL - 16, ny + 10, str(conns),
                            fg=PALETTE["accent"] if active else PALETTE["sub"],
                            bg=PALETTE["card"] if active else PALETTE["well"],
                            size=10, anchor="ne", height=18, pad_x=6, r=9)

            self.hit(10, ny, RAIL - 10, ny + 38,
                     lambda l=label: self.navigate(l), hit_id=hid)

        # Bottom compact telemetry card
        alive = not self.data.get("stale", True)
        card_y1, card_y2 = H - 88, H - 14
        cid = "rail:status"
        hov_st = (self.hover_id == cid) and not alive
        r.rr(12, card_y1, RAIL - 12, card_y2, 12,
             fill=PALETTE["card_hover"] if hov_st else PALETTE["well"],
             outline=PALETTE["well_border"], width=1.0)

        dot_col = PALETTE["ok"] if alive else PALETTE["danger"]
        r.rr(22, card_y1 + 14, 29, card_y1 + 21, 3.5, fill=dot_col)
        r.txt(35, card_y1 + 10, "采集中" if alive else "未运行 · 点击启动",
              size=TYPE["micro"], colour=PALETTE["text"] if alive else PALETTE["danger"], bold=True)

        down_str = fmt.fmt_speed_str(self.data.get("down_bps", 0.0))
        up_str = fmt.fmt_speed_str(self.data.get("up_bps", 0.0))
        r.txt(22, card_y1 + 32, f"↓ {down_str}", size=TYPE["micro"], colour=PALETTE["accent"])
        r.txt(22, card_y1 + 49, f"↑ {up_str}", size=TYPE["micro"], colour=PALETTE["upload"])
        if not alive:
            self.hit(12, card_y1, RAIL - 12, card_y2, self.start_daemon_action, hit_id=cid)

    # --- 1Hz Background Refresh Loop ------------------------------------
    def tick(self) -> None:
        now = time.time()
        if (
            not self.demo
            and self._db is not None
            and (now - self._last_heavy_ts) < 5.0
            and not self.data.get("error")
        ):
            try:
                live = store.get_live(self._db)
                down_bps = float(live.get("down_bps") or 0.0)
                up_bps = float(live.get("up_bps") or 0.0)
                fresh = dict(self.data)
                fresh["down_bps"] = down_bps
                fresh["up_bps"] = up_bps
                fresh["down"] = down_bps / fmt.MB
                fresh["up"] = up_bps / fmt.MB
                fresh["connections"] = int(live.get("connections") or 0)
                fresh["stale"] = bool(live.get("stale", True))
            except Exception:
                fresh = load_snapshot(self.demo, db=self._db)
                self._last_heavy_ts = now
        else:
            fresh = load_snapshot(self.demo, db=self._db)
            self._last_heavy_ts = now

        changed = (self.signature(fresh) != self.signature(self.data))
        self.data = fresh
        if not self.demo:
            self.history.append((fresh.get("down_bps", 0.0), fresh.get("up_bps", 0.0)))

        # Periodically refresh tray tooltip
        if self.tray and now - self._last_tray_tip >= 5.0:
            self._last_tray_tip = now
            d_s = fmt.fmt_speed_str(fresh.get("down_bps", 0.0))
            official = fresh.get("official") or {}
            if official:
                q_s = f"已用 {fmt.fmt_bytes(official['used'])} / {fmt.fmt_quota_total(official['total'])[0]} GB"
            else:
                q_s = f"今日 {fmt.fmt_bytes(fresh['today'] * fmt.GB)}"
            self.tray.update_tooltip(f"Sentinel · ↓ {d_s} · {q_s}")

        if self.page == "实时连接" and not self.live_paused and self.is_mapped():
            self.refresh_live_connections()

        if self.is_mapped() and not self.anim.is_running("scroll:records") and not self.anim.is_running("scroll:live"):
            if self.page == "仪表盘":
                if changed or len(self.history) < 60:
                    self.redraw_fast()
            elif self.page == "记录" and changed and not self.detail:
                self._records_dirty = True
                self.redraw()

        self.after(1000, self.tick)

    @staticmethod
    def signature(data: dict):
        return (
            round(data.get("down_bps", 0.0), -2),
            round(data.get("up_bps", 0.0), -2),
            round(data.get("month", 0.0), 3),
            round(data.get("today", 0.0), 3),
            round(data.get("proxied", 0.0), 3),
            data.get("connections", 0),
            bool(data.get("stale", True)),
            bool(data.get("error")),
            len(data.get("top") or ()),
        )

    def is_mapped(self) -> bool:
        try:
            if self._minimized or self.state() == "iconic":
                return False
            return bool(self.winfo_ismapped())
        except Exception:
            return True

    # --- Headless Screenshot Support ------------------------------------
    def capture(self) -> None:
        self.update_idletasks()
        self.geometry("+{}+{}".format(-32000, -32000))
        self.update()
        self.after(500, self._save_shot)

    def _save_shot(self) -> None:
        win32.capture_window(self, self.screenshot)
        self.after(100, self.destroy)
