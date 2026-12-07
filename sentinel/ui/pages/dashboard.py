"""Dashboard page: plan quota, today's split, interactive live/24h chart, top consumers."""

import time

from ... import formatters as fmt
from ..theme import PALETTE, TYPE, X0, XR
from ..widgets import draw_page_header, draw_segmented

LEFT_X1, LEFT_X2 = X0, 724
RIGHT_X1, RIGHT_X2 = 740, XR


def draw_dashboard(app, r) -> None:
    data = app.data
    if data.get("error"):
        badge_txt, badge_fg, badge_bg = "数据库异常", PALETTE["danger"], PALETTE["danger_soft"]
    elif data.get("stale", True):
        badge_txt, badge_fg, badge_bg = "采集器未运行", PALETTE["danger"], PALETTE["danger_soft"]
    else:
        core = data.get("core_label") or "mihomo · 运行中"
        badge_txt, badge_fg, badge_bg = core, PALETTE["ok"], PALETTE["ok_soft"]

    draw_page_header(app, r, "仪表盘", "每秒采样 · 实时分析",
                     badge_text=badge_txt, badge_fg=badge_fg, badge_bg=badge_bg)

    # Top-right sync button
    sync_id = "dash:sync"
    sync_label = "同步中…" if app.syncing else "同步官方额度"
    r.button(XR - 130, 18, XR, 50, sync_label, style="secondary",
             hovered=(app.hover_id == sync_id), r=10, size=12, icon="refresh")
    app.hit(XR - 130, 18, XR, 50, app.sync_official_quota, hit_id=sync_id)

    _draw_quota_card(app, r, data)
    _draw_today_card(app, r, data)
    _draw_chart_card(app, r, data)
    _draw_top5_card(app, r, data)


def _draw_quota_card(app, r, data: dict) -> None:
    y1, y2 = 68, 206
    r.card(LEFT_X1, y1, LEFT_X2, y2, r=14)
    pad = 20
    x = LEFT_X1 + pad
    inner_r = LEFT_X2 - pad

    official = data.get("official") or {}
    if official:
        used = official["used"]
        total = official["total"]
        left = official["left"]
        title = "本月套餐 · 官方"
        if official.get("plan"):
            title = f"本月套餐 · {r.fit_text(official['plan'], 12, 140)}"
        stamp = time.strftime("%H:%M", time.localtime(official["updated_at"])) if official.get("updated_at") else ""
        fresh = fmt.fmt_relative_age(official.get("age", 0.0))
        sub = f"已同步 {stamp} · {fresh}" if stamp else ""
    else:
        used = data["month"] * fmt.GB
        total = max(1.0, data["quota"]) * fmt.GB
        left = max(total - used, 0.0)
        title = "本机本月 · 本地统计"
        sub = "未检测到客户端缓存"

    ratio = used / max(total, 1.0)
    pct = ratio * 100.0
    warn_pct = float(app.settings.get("quota_warn_pct", 80))
    if pct >= 90:
        bar_col, pct_fg, pct_bg = PALETTE["danger"], PALETTE["danger"], PALETTE["danger_soft"]
    elif pct >= warn_pct:
        bar_col, pct_fg, pct_bg = PALETTE["warn"], PALETTE["warn"], PALETTE["warn_soft"]
    else:
        bar_col, pct_fg, pct_bg = PALETTE["accent"], PALETTE["accent"], PALETTE["accent_soft"]

    r.txt(x, y1 + 16, title, size=TYPE["caption"], colour=PALETTE["sub"], bold=True)
    if sub:
        title_w = r.measure(title, TYPE["caption"], bold=True)
        r.txt(x + title_w + 10, y1 + 16, sub, size=TYPE["micro"], colour=PALETTE["faint"])
    r.badge(inner_r, y1 + 13, f"{pct:.1f}%", fg=pct_fg, bg=pct_bg, size=TYPE["micro"],
            anchor="ne", height=22, pad_x=9)

    used_val, used_unit = fmt.fmt_amount(used)
    tot_val, tot_unit = fmt.fmt_quota_total(total)
    r.draw_metric(x, y1 + 42, used_val, used_unit, value_size=TYPE["hero"],
                  unit_size=TYPE["subhead"], suffix=f"/ {tot_val} {tot_unit}",
                  suffix_colour=PALETTE["faint"])

    r.bar(x, y1 + 94, inner_r, y1 + 102, ratio, bar_col, r=4)

    left_str = fmt.fmt_bytes(left)
    insights = [f"剩余 {left_str}"]
    avg_daily = data.get("daily_avg", 0.0)
    if avg_daily > 1024 * 1024:
        insights.append(f"日均 {fmt.fmt_bytes(avg_daily)}")
        est_days = int(left / avg_daily)
        if est_days <= 365:
            insights.append(f"预计可用 {est_days} 天")
    if official:
        if official.get("reset_day"):
            insights.append(f"{official['reset_day']} 号重置")
        if official.get("days_left"):
            insights.append(f"{official['days_left']} 天到期")
    r.txt(x, y1 + 112, "  ·  ".join(insights), size=TYPE["micro"], colour=PALETTE["sub"])


def _draw_today_card(app, r, data: dict) -> None:
    y1, y2 = 68, 206
    r.card(RIGHT_X1, y1, RIGHT_X2, y2, r=14)
    pad = 20
    x = RIGHT_X1 + pad
    inner_r = RIGHT_X2 - pad

    today_bytes = data["today"] * fmt.GB
    proxied_bytes = data["proxied"] * fmt.GB
    direct_bytes = max(0.0, today_bytes - proxied_bytes)
    yest_bytes = data.get("yesterday", 0.0)

    r.txt(x, y1 + 16, "今日流量 · 本机", size=TYPE["caption"], colour=PALETTE["sub"], bold=True)
    if yest_bytes > 1024 * 100:
        diff_pct = ((today_bytes - yest_bytes) / yest_bytes) * 100.0
        sign = "+" if diff_pct >= 0 else ""
        dfg = PALETTE["warn"] if diff_pct > 25 else (PALETTE["ok"] if diff_pct < 0 else PALETTE["sub"])
        dbg = PALETTE["warn_soft"] if diff_pct > 25 else (PALETTE["ok_soft"] if diff_pct < 0 else PALETTE["well"])
        r.badge(inner_r, y1 + 13, f"较昨日 {sign}{diff_pct:.0f}%", fg=dfg, bg=dbg,
                size=TYPE["micro"], anchor="ne", height=22, pad_x=8, bold=False)

    t_val, t_unit = fmt.fmt_amount(today_bytes)
    r.draw_metric(x, y1 + 42, t_val, t_unit, value_size=TYPE["title1"], unit_size=TYPE["subhead"])

    ratio = (proxied_bytes / today_bytes) if today_bytes > 0 else 0.0
    r.split_bar(x, y1 + 94, inner_r, y1 + 102, ratio, PALETTE["accent"], PALETTE["direct"], r=4)

    # Bottom 2-column split
    r.rr(x, y1 + 116, x + 8, y1 + 124, 4, fill=PALETTE["accent"])
    r.txt(x + 14, y1 + 112,
          f"代理 {fmt.fmt_bytes(proxied_bytes)} ({ratio * 100:.0f}%)",
          size=TYPE["micro"], colour=PALETTE["text"])

    dir_x = x + 178
    r.rr(dir_x, y1 + 116, dir_x + 8, y1 + 124, 4, fill=PALETTE["direct"])
    r.txt(dir_x + 14, y1 + 112,
          f"直连 {fmt.fmt_bytes(direct_bytes)} ({(1 - ratio) * 100 if today_bytes > 0 else 0:.0f}%)",
          size=TYPE["micro"], colour=PALETTE["sub"])


def _draw_chart_card(app, r, data: dict) -> None:
    y1, y2 = 222, 656
    r.card(LEFT_X1, y1, LEFT_X2, y2, r=14)
    pad = 20
    x = LEFT_X1 + pad
    inner_r = LEFT_X2 - pad
    live = (app.chart_mode == "live")

    r.txt(x, y1 + 18, "实时速率" if live else "24 小时流量分布",
          size=TYPE["headline"], colour=PALETTE["text"], bold=True)
    draw_segmented(
        app, r, "chart", ["实时", "24 小时"], 0 if live else 1,
        x=0, y=y1 + 13, on_pick=app.pick_chart,
        height=30, size=TYPE["caption"], align="right", right=inner_r,
    )

    plot_x = LEFT_X1 + 64
    plot_w = inner_r - plot_x
    plot_y = y1 + 130
    plot_h = (y2 - 42) - plot_y

    if live:
        down_bps = data.get("down_bps", data.get("down", 0.0) * fmt.MB)
        up_bps = data.get("up_bps", data.get("up", 0.0) * fmt.MB)

        # Download metric block
        r.rr(x, y1 + 60, x + 8, y1 + 68, 4, fill=PALETTE["accent"])
        r.txt(x + 14, y1 + 56, "下行", size=TYPE["micro"], colour=PALETTE["accent"], bold=True)
        d_val, d_unit = fmt.fmt_speed(down_bps)
        r.draw_metric(x, y1 + 74, d_val, d_unit, value_size=TYPE["title1"], unit_size=TYPE["caption"])

        # Upload metric block
        up_x = x + 158
        r.rr(up_x, y1 + 60, up_x + 8, y1 + 68, 4, fill=PALETTE["upload"])
        r.txt(up_x + 14, y1 + 56, "上行", size=TYPE["micro"], colour=PALETTE["upload"], bold=True)
        u_val, u_unit = fmt.fmt_speed(up_bps)
        r.draw_metric(up_x, y1 + 74, u_val, u_unit, value_size=TYPE["title2"], unit_size=TYPE["micro"])

        # Right connections pill (clickable -> Live page)
        conns = int(data.get("connections", 0))
        cid = "dash:conns"
        hov = (app.hover_id == cid)
        r.badge(inner_r, y1 + 60, f"{conns} 条活跃连接 →",
                fg=PALETTE["accent"] if hov else PALETTE["sub"],
                bg=PALETTE["accent_soft"] if hov else PALETTE["well"],
                size=TYPE["micro"], anchor="ne", height=24, pad_x=10, bold=hov)
        app.hit(inner_r - 130, y1 + 56, inner_r, y1 + 88,
                lambda: app.navigate("实时连接"), hit_id=cid)

        samples = app.live_samples()
        peak_bps = max([max(d, u) for d, u in samples] + [down_bps, up_bps, 0.0])
        use_kb = peak_bps < fmt.MB
        scale_div = fmt.KB if use_kb else fmt.MB
        unit_label = "KB/s" if use_kb else "MB/s"
        floor_val = 64.0 if use_kb else 0.5

        d_series = [d / scale_div for d, _u in samples]
        u_series = [u / scale_div for _d, u in samples]
        step, lines, axis_max = fmt.axis_for(peak_bps / scale_div, floor=floor_val)

        r.txt(inner_r, y1 + 92, f"峰值 {fmt.fmt_speed_str(peak_bps)}",
              size=TYPE["micro"], colour=PALETTE["faint"], anchor="ne")

        # Y-axis labels
        for idx in range(lines + 1):
            val = step * idx
            gy = plot_y + 8 + (1.0 - val / max(axis_max, 1e-6)) * (plot_h - 14)
            lbl = f"{val:g}" if step >= 1 else f"{val:.1f}"
            r.txt(plot_x - 8, gy, lbl, size=TYPE["micro"], colour=PALETTE["faint"], anchor="e")

        app.chart_bounds = (plot_x, plot_y, plot_x + plot_w, plot_y + plot_h, len(samples))
        hover_idx = app.chart_hover_idx if len(samples) >= 2 else None
        r.draw_area_chart(plot_x, plot_y, plot_w, plot_h, d_series, u_series,
                          axis_max, step, lines, hover_idx=hover_idx, unit=unit_label)

        if len(samples) < 2:
            r.txt_center(plot_x + plot_w / 2, plot_y + plot_h / 2,
                         "正在收集实时采样点…", size=TYPE["caption"], colour=PALETTE["faint"])
        elif hover_idx is not None and 0 <= hover_idx < len(samples):
            hd, hu = samples[hover_idx]
            secs_ago = len(samples) - 1 - hover_idx
            t_lbl = "当前" if secs_ago == 0 else f"{secs_ago} 秒前"
            hx = plot_x + hover_idx * plot_w / max(1, len(samples) - 1)
            r.draw_tooltip(
                hx,
                plot_y + 40,
                [
                    (t_lbl, PALETTE["tooltip_sub"]),
                    (f"↓ 下行  {fmt.fmt_speed_str(hd)}", PALETTE["accent_hover"] if PALETTE["name"] == "dark" else "#93C5FD"),
                    (f"↑ 上行  {fmt.fmt_speed_str(hu)}", "#34D399"),
                ],
                (plot_x, plot_y, plot_x + plot_w, plot_y + plot_h),
            )

        r.txt(x, y2 - 26, f"最近 {max(60, len(samples))} 秒 · 单位 {unit_label}",
              size=TYPE["micro"], colour=PALETTE["faint"])
        # Legend on footer right
        r.rr(inner_r - 98, y2 - 21, inner_r - 90, y2 - 13, 4, fill=PALETTE["accent"])
        r.txt(inner_r - 86, y2 - 26, "下行", size=TYPE["micro"], colour=PALETTE["sub"])
        r.rr(inner_r - 46, y2 - 21, inner_r - 38, y2 - 13, 4, fill=PALETTE["upload"])
        r.txt(inner_r - 34, y2 - 26, "上行", size=TYPE["micro"], colour=PALETTE["sub"])
    else:
        hours_gb = data.get("hours") or [0.0] * 24
        hours_bytes = [v * fmt.GB for v in hours_gb]
        today_bytes = sum(hours_bytes)
        t_val, t_unit = fmt.fmt_amount(today_bytes)
        r.txt(x, y1 + 56, "今日累计", size=TYPE["micro"], colour=PALETTE["sub"], bold=True)
        r.draw_metric(x, y1 + 74, t_val, t_unit, value_size=TYPE["title1"], unit_size=TYPE["caption"])

        peak_val = max(hours_bytes) if hours_bytes else 0.0
        peak_hr = hours_bytes.index(peak_val) if peak_val > 0 else 0
        if peak_val > 0:
            r.badge(inner_r, y1 + 64,
                    f"峰值 {peak_hr:02d}:00 · {fmt.fmt_bytes(peak_val)}",
                    fg=PALETTE["accent"], bg=PALETTE["accent_soft"],
                    size=TYPE["micro"], anchor="ne", height=24, pad_x=10, bold=False)

        use_mb = peak_val < fmt.GB
        scale_div = fmt.MB if use_mb else fmt.GB
        unit_lbl = "MB" if use_mb else "GB"
        vals = [b / scale_div for b in hours_bytes]
        step, lines, axis_max = fmt.axis_for(peak_val / scale_div, floor=(50.0 if use_mb else 0.2))

        for idx in range(lines + 1):
            val = step * idx
            gy = plot_y + 8 + (1.0 - val / max(axis_max, 1e-6)) * (plot_h - 14)
            lbl = f"{val:g}" if step >= 1 else f"{val:.1f}"
            r.txt(plot_x - 8, gy, lbl, size=TYPE["micro"], colour=PALETTE["faint"], anchor="e")

        app.chart_bounds = (plot_x, plot_y, plot_x + plot_w, plot_y + plot_h, 24)
        cur_hr = time.localtime().tm_hour
        hover_idx = app.chart_hover_idx
        r.draw_bar_chart(plot_x, plot_y, plot_w, plot_h, vals, axis_max, step, lines,
                         current_idx=cur_hr, hover_idx=hover_idx)

        # Hour labels along bottom
        for hr in (0, 6, 12, 18, 23):
            lx = plot_x + (hr + 0.5) * (plot_w / 24)
            r.txt_center(lx, y2 - 20, f"{hr:02d}:00", size=TYPE["micro"], colour=PALETTE["faint"])

        if hover_idx is not None and 0 <= hover_idx < 24:
            hx = plot_x + (hover_idx + 0.5) * (plot_w / 24)
            r.draw_tooltip(
                hx,
                plot_y + 36,
                [
                    (f"{hover_idx:02d}:00 – {hover_idx:02d}:59", PALETTE["tooltip_sub"]),
                    (f"流量  {fmt.fmt_bytes(hours_bytes[hover_idx])}", PALETTE["tooltip_text"]),
                ],
                (plot_x, plot_y, plot_x + plot_w, plot_y + plot_h),
            )


def _draw_top5_card(app, r, data: dict) -> None:
    y1, y2 = 222, 656
    r.card(RIGHT_X1, y1, RIGHT_X2, y2, r=14)
    pad = 20
    x = RIGHT_X1 + pad
    inner_r = RIGHT_X2 - pad

    r.txt(x, y1 + 18, "今日流量排行", size=TYPE["headline"], colour=PALETTE["text"], bold=True)

    all_id = "dash:all"
    hov_all = (app.hover_id == all_id)
    r.txt(inner_r, y1 + 20, "全部 →", size=TYPE["caption"],
          colour=PALETTE["accent_hover"] if hov_all else PALETTE["accent"],
          bold=True, anchor="ne")
    app.hit(inner_r - 64, y1 + 12, inner_r + 6, y1 + 42,
            lambda: app.navigate("记录"), hit_id=all_id)

    rows = data.get("top") or []
    if not rows:
        r.icon("records", (RIGHT_X1 + RIGHT_X2) / 2, y1 + 185, 32, PALETTE["faint"])
        r.txt_center((RIGHT_X1 + RIGHT_X2) / 2, y1 + 225, "今日暂无流量记录",
                     size=TYPE["subhead"], colour=PALETTE["sub"])
        r.txt_center((RIGHT_X1 + RIGHT_X2) / 2, y1 + 248, "开启代理连接后将自动统计排行",
                     size=TYPE["micro"], colour=PALETTE["faint"])
        return

    y = y1 + 60
    pitch = 74
    for idx, (name, host, size_gb, share, proxied) in enumerate(rows[:5]):
        hid = f"dash:top:{idx}"
        hov = (app.hover_id == hid)
        if hov:
            r.rr(x - 10, y - 6, inner_r + 10, y + 60, 10, fill=PALETTE["card_hover"])

        dot_col = PALETTE["accent"] if proxied else PALETTE["direct"]
        r.rr(x, y + 6, x + 7, y + 13, 3.5, fill=dot_col)

        disp_name = r.fit_text(name or "(unknown)", TYPE["body"], 200, bold=True)
        r.txt(x + 14, y, disp_name, size=TYPE["body"], colour=PALETTE["text"], bold=True)

        amt_str = fmt.fmt_bytes(size_gb * fmt.GB)
        r.txt(inner_r, y + 1, amt_str, size=TYPE["subhead"], colour=PALETTE["text"],
              bold=True, anchor="ne")

        disp_host = r.fit_text(host or "—", TYPE["caption"], 210)
        r.txt(x + 14, y + 23, disp_host, size=TYPE["caption"], colour=PALETTE["faint"])

        tag_txt = "代理" if proxied else "直连"
        r.txt(inner_r, y + 24, f"{tag_txt} · {share * 100:.0f}%",
              size=TYPE["micro"],
              colour=PALETTE["accent"] if proxied else PALETTE["faint"],
              anchor="ne")

        r.bar(x + 14, y + 46, inner_r, y + 51, share, dot_col, r=2.5)
        app.hit(x - 10, y - 6, inner_r + 10, y + 60,
                lambda n=name: app.open_process_detail(n), hit_id=hid)
        y += pitch
