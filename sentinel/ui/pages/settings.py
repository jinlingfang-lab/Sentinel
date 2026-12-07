"""Settings page: spacious 2x2 card layout with zero overlapping controls."""

from ... import __version__, config, formatters as fmt
from ..theme import PALETTE, TYPE, X0, XR
from ..widgets import draw_page_header, draw_segmented

COL1_X1, COL1_X2 = X0, 646
COL2_X1, COL2_X2 = 662, XR


def draw_settings(app, r) -> None:
    cfg = app.settings
    live = app.data
    draw_page_header(app, r, "设置", f"Sentinel v{__version__} · config.json")

    _draw_collection_card(app, r, cfg, live)
    _draw_appearance_card(app, r, cfg)
    _draw_quota_card(app, r, cfg, live)
    _draw_data_card(app, r)

    # Clean footer
    r.txt(X0, 636, f"Sentinel v{__version__} · MIT License · github.com/jinlingfang-lab/Sentinel",
          size=TYPE["micro"], colour=PALETTE["sub"])
    r.txt(XR, 636, "本地 SQLite 存储 · 无遥测 · 仅访问本机控制口",
          size=TYPE["micro"], colour=PALETTE["faint"], anchor="ne")


def _draw_collection_card(app, r, cfg: dict, live: dict) -> None:
    y1, y2 = 68, 356
    r.card(COL1_X1, y1, COL1_X2, y2, r=14)
    x = COL1_X1 + 20
    rx = COL1_X2 - 20

    r.txt(x, y1 + 18, "采集与内核", size=TYPE["headline"], colour=PALETTE["text"], bold=True)

    # Row 1: Controller URL + Edit + Discover
    r.txt(x, y1 + 58, "内核控制口", size=TYPE["body"], colour=PALETTE["text"], bold=True)
    ctrl_url = r.fit_text(cfg.get("controller", "http://127.0.0.1:39797"), TYPE["caption"], 260)
    r.txt(rx, y1 + 59, ctrl_url, size=TYPE["caption"], colour=PALETTE["sub"], anchor="ne")

    edit_id = "set:ctrl_edit"
    r.button(x, y1 + 90, x + 96, y1 + 120, "修改地址", style="secondary",
             hovered=(app.hover_id == edit_id), r=8, size=TYPE["caption"])
    app.hit(x, y1 + 90, x + 96, y1 + 120, app.ask_controller, hit_id=edit_id)

    disc_id = "set:ctrl_discover"
    disc_lbl = "探测中…" if app.discovering else "自动探测端口"
    r.button(x + 106, y1 + 90, x + 220, y1 + 120, disc_lbl, style="secondary",
             hovered=(app.hover_id == disc_id), r=8, size=TYPE["caption"], icon="bolt")
    app.hit(x + 106, y1 + 90, x + 220, y1 + 120, app.discover_controller_async, hit_id=disc_id)

    # Row 2: Polling interval
    r.canvas.create_line(x, y1 + 136, rx, y1 + 136, fill=PALETTE["divider"], width=1)
    r.txt(x, y1 + 154, "采集间隔", size=TYPE["body"], colour=PALETTE["text"], bold=True)
    cur_interval = float(cfg.get("interval", 1))
    preset = [1, 2, 5]
    idx = next((i for i, v in enumerate(preset) if abs(cur_interval - v) < 0.01), 3)
    draw_segmented(app, r, "interval", ["1 秒", "2 秒", "5 秒", "自定义"], idx,
                   x=0, y=y1 + 148, on_pick=app.pick_interval_at,
                   height=30, size=TYPE["caption"], align="right", right=rx)
    r.txt(x, y1 + 188, "修改后后台采集器会在 5 秒内自动热更新，无需重启",
          size=TYPE["micro"], colour=PALETTE["faint"])

    # Row 3: Daemon status + Start button when stopped
    r.canvas.create_line(x, y1 + 216, rx, y1 + 216, fill=PALETTE["divider"], width=1)
    r.txt(x, y1 + 234, "采集器状态", size=TYPE["body"], colour=PALETTE["text"], bold=True)
    stale = live.get("error") or live.get("stale", True)
    dot_col = PALETTE["danger"] if stale else PALETTE["ok"]
    status_txt = "未运行 · 数据已暂停记录" if stale else f"运行中 · {live.get('connections', 0)} 条连接"
    r.rr(x, y1 + 264, x + 8, y1 + 272, 4, fill=dot_col)
    r.txt(x + 14, y1 + 260, status_txt, size=TYPE["caption"], colour=PALETTE["sub"])

    if stale:
        start_id = "set:start_daemon"
        r.button(rx - 96, y1 + 234, rx, y1 + 266, "立即启动", style="primary",
                 hovered=(app.hover_id == start_id), r=9, size=TYPE["caption"])
        app.hit(rx - 96, y1 + 234, rx, y1 + 266, app.start_daemon_action, hit_id=start_id)


def _draw_appearance_card(app, r, cfg: dict) -> None:
    y1, y2 = 68, 356
    r.card(COL2_X1, y1, COL2_X2, y2, r=14)
    x = COL2_X1 + 20
    rx = COL2_X2 - 20

    r.txt(x, y1 + 18, "外观与窗口", size=TYPE["headline"], colour=PALETTE["text"], bold=True)

    # Theme selector
    r.txt(x, y1 + 58, "界面主题", size=TYPE["body"], colour=PALETTE["text"], bold=True)
    themes = ("跟随系统", "浅色", "深色")
    t_idx = themes.index(app.theme) if app.theme in themes else 0
    draw_segmented(app, r, "theme", list(themes), t_idx,
                   x=0, y=y1 + 52, on_pick=app.pick_theme,
                   height=30, size=TYPE["caption"], align="right", right=rx)

    # 3 toggle switches, generous 56px pitch, switch right-aligned at rx - 44
    switches = (
        ("窗口置顶", "topmost", "保持在最前方，方便随时观察流量变化"),
        ("关闭按钮直接退出", "close_quits", "开启后点击 × 直接退出；关闭则最小化到系统托盘"),
        ("开机自动启动", "autostart", "登录 Windows 后在后台静默开启流量采集"),
    )
    sw_x = rx - 44
    for idx, (label, key, hint) in enumerate(switches):
        sy = y1 + 106 + idx * 60
        r.canvas.create_line(x, sy - 8, rx, sy - 8, fill=PALETTE["divider"], width=1)
        on = bool(cfg.get(key, app.switch_default(key)))
        anim_key = f"sw:{key}"
        progress = app.anim.value(anim_key)
        if not isinstance(progress, (int, float)):
            progress = 1.0 if on else 0.0
            app.anim.set_value(anim_key, progress)

        r.txt(x, sy + 2, label, size=TYPE["body"], colour=PALETTE["text"], bold=True)
        r.txt(x, sy + 24, r.fit_text(hint, TYPE["micro"], 348),
              size=TYPE["micro"], colour=PALETTE["faint"])

        hid = f"set:sw:{key}"
        r.toggle(sw_x, sy + 8, progress, hovered=(app.hover_id == hid))
        app.hit(sw_x - 6, sy + 2, rx + 4, sy + 38,
                lambda k=key: app.toggle_switch(k), hit_id=hid)


def _draw_quota_card(app, r, cfg: dict, live: dict) -> None:
    y1, y2 = 372, 616
    r.card(COL1_X1, y1, COL1_X2, y2, r=14)
    x = COL1_X1 + 20
    rx = COL1_X2 - 20

    official = live.get("official") or {}
    r.txt(x, y1 + 18, "套餐额度与同步", size=TYPE["headline"], colour=PALETTE["text"], bold=True)
    r.badge(rx, y1 + 16, "官方缓存同步" if official else "本机手动额度",
            fg=PALETTE["ok"] if official else PALETTE["sub"],
            bg=PALETTE["ok_soft"] if official else PALETTE["well"],
            size=TYPE["micro"], anchor="ne", height=22, pad_x=9)

    if official:
        used_b, tot_b = official["used"], official["total"]
    else:
        used_b = live["month"] * fmt.GB
        tot_b = max(1.0, live["quota"]) * fmt.GB
    ratio = used_b / max(tot_b, 1.0)

    r.txt(x, y1 + 56, "每月总额度", size=TYPE["caption"], colour=PALETTE["sub"])
    r.txt(rx, y1 + 56, fmt.fmt_bytes(tot_b), size=TYPE["caption"], colour=PALETTE["text"],
          bold=True, anchor="ne")

    r.txt(x, y1 + 80, "本月已用", size=TYPE["caption"], colour=PALETTE["sub"])
    r.txt(rx, y1 + 80, f"{fmt.fmt_bytes(used_b)} · {ratio * 100:.1f}%",
          size=TYPE["caption"], colour=PALETTE["text"], bold=True, anchor="ne")

    r.bar(x, y1 + 106, rx, y1 + 114, ratio, PALETTE["accent"], r=4)

    # Warn threshold cycle pill
    warn_pct = int(cfg.get("quota_warn_pct", 80))
    r.txt(x, y1 + 130, "预警变色阈值", size=TYPE["caption"], colour=PALETTE["sub"])
    wid = "set:warn_pct"
    whov = (app.hover_id == wid)
    r.rr(rx - 86, y1 + 125, rx, y1 + 149, 12,
         fill=PALETTE["accent_soft"] if whov else PALETTE["well"],
         outline=PALETTE["accent"] if whov else PALETTE["well_border"], width=1.0)
    r.txt_center(rx - 43, y1 + 137, f"{warn_pct}% · 切换", size=TYPE["micro"],
                 colour=PALETTE["accent"], bold=True)
    app.hit(rx - 86, y1 + 125, rx, y1 + 149, app.cycle_warn_pct, hit_id=wid)

    # Bottom action buttons
    btn_y1, btn_y2 = y2 - 52, y2 - 18
    sync_id = "set:sync_quota"
    r.button(x, btn_y1, x + 124, btn_y2, "同步官方额度", style="primary",
             hovered=(app.hover_id == sync_id), r=9, size=TYPE["caption"], icon="refresh")
    app.hit(x, btn_y1, x + 124, btn_y2, app.sync_official_quota, hit_id=sync_id)

    edit_id = "set:ask_quota"
    r.button(x + 134, btn_y1, x + 244, btn_y2, "修改额度", style="secondary",
             hovered=(app.hover_id == edit_id), r=9, size=TYPE["caption"])
    app.hit(x + 134, btn_y1, x + 244, btn_y2, app.ask_quota, hit_id=edit_id)

    rst_id = "set:reset_quota"
    r.button(x + 254, btn_y1, rx, btn_y2, "重置计数", style="secondary",
             hovered=(app.hover_id == rst_id), r=9, size=TYPE["caption"])
    app.hit(x + 254, btn_y1, rx, btn_y2, app.reset_quota, hit_id=rst_id)


def _draw_data_card(app, r) -> None:
    y1, y2 = 372, 616
    r.card(COL2_X1, y1, COL2_X2, y2, r=14)
    x = COL2_X1 + 20
    rx = COL2_X2 - 20

    r.txt(x, y1 + 18, "数据与存储", size=TYPE["headline"], colour=PALETTE["text"], bold=True)
    try:
        size_mb = config.db_path().stat().st_size / fmt.MB
    except Exception:
        size_mb = 0.0

    rows = (
        ("数据库文件", f"sentinel.db · {size_mb:.2f} MB"),
        ("自动清理周期", "保留最近 365 天小时聚合数据"),
        ("记录总数", f"{app.records_days or app.data.get('days_seen', 0)} 天记录"),
    )
    for idx, (lbl, val) in enumerate(rows):
        ry = y1 + 58 + idx * 30
        r.txt(x, ry, lbl, size=TYPE["caption"], colour=PALETTE["sub"])
        r.txt(rx, ry, val, size=TYPE["caption"], colour=PALETTE["text"], bold=True, anchor="ne")

    # Open data folder link
    dir_id = "set:open_dir"
    hov_dir = (app.hover_id == dir_id)
    r.txt(x, y1 + 150, "打开数据目录 →", size=TYPE["caption"],
          colour=PALETTE["accent_hover"] if hov_dir else PALETTE["accent"], bold=True)
    app.hit(x - 4, y1 + 144, x + 120, y1 + 172, app.open_data_dir, hit_id=dir_id)

    btn_y1, btn_y2 = y2 - 52, y2 - 18
    exp_id = "set:export"
    r.button(x, btn_y1, x + 126, btn_y2, "导出 CSV", style="secondary",
             hovered=(app.hover_id == exp_id), r=9, size=TYPE["caption"], icon="download")
    app.hit(x, btn_y1, x + 126, btn_y2, app.export_csv, hit_id=exp_id)

    clr_id = "set:clear"
    r.button(x + 138, btn_y1, x + 256, btn_y2, "清空数据", style="danger",
             hovered=(app.hover_id == clr_id), r=9, size=TYPE["caption"])
    app.hit(x + 138, btn_y1, x + 256, btn_y2, app.clear_data, hit_id=clr_id)

    r.txt(rx, y2 - 35, "不可恢复", size=TYPE["micro"], colour=PALETTE["danger"], anchor="e")
