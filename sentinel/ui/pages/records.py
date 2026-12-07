"""Records & Detail pages: filterable, searchable, clipped table + entity deep dive."""

from ... import formatters as fmt
from ... import store, config
from ..theme import PALETTE, TYPE, X0, XR
from ..widgets import draw_page_header, draw_search_pill, draw_segmented


def draw_records(app, r) -> None:
    if app.detail:
        draw_detail(app, r)
        return

    draw_page_header(app, r, "流量记录", f"数据覆盖 {app.records_days} 天 · 保留 365 天")

    exp_id = "rec:export"
    r.button(XR - 112, 18, XR, 50, "导出 CSV", style="secondary",
             hovered=(app.hover_id == exp_id), r=10, size=12, icon="download")
    app.hit(XR - 112, 18, XR, 50, app.export_csv, hit_id=exp_id)

    # Toolbar (y=68..106)
    ranges = ["今日", "本周", "本月", "一年"]
    r_idx = ranges.index(app.range_label) if app.range_label in ranges else 0
    draw_segmented(app, r, "range", ranges, r_idx, x=X0, y=70,
                   on_pick=app.pick_range, height=32, size=TYPE["caption"])

    dims = ["进程", "域名", "节点"]
    d_idx = dims.index(app.dim) if app.dim in dims else 0
    draw_segmented(app, r, "dim", dims, d_idx, x=X0 + 230, y=70,
                   on_pick=app.pick_dim, height=32, size=TYPE["caption"])

    # Filter chips
    cx = X0 + 408
    for label in ("代理", "直连"):
        fid = f"rec:filter:{label}"
        active = label in app.filters
        hov = (app.hover_id == fid)
        w = 54.0
        r.rr(cx, 71, cx + w, 102, 15.5,
             fill=PALETTE["accent_soft"] if active else (PALETTE["card_hover"] if hov else PALETTE["card"]),
             outline=PALETTE["accent"] if active else PALETTE["card_border"], width=1.0)
        r.txt_center(cx + w / 2, 86.5, label, size=TYPE["caption"],
                     colour=PALETTE["accent"] if active else PALETTE["sub"], bold=active)
        app.hit(cx, 71, cx + w, 102, lambda l=label: app.toggle_filter(l), hit_id=fid)
        cx += w + 8

    # Search pill
    search_box = (X0 + 536, 70, XR, 104)
    app.search_box_coords = search_box
    draw_search_pill(app, r, *search_box, query=app.records_search,
                     placeholder="搜索进程、域名或节点…",
                     clear_action=app.clear_search)

    # Summary strip (y=116..140)
    total_bytes = app.records_total if app.records else 0
    proxied_bytes = sum(row[2] for row in app.records)
    direct_bytes = max(0, total_bytes - proxied_bytes)
    p_pct = (proxied_bytes / total_bytes * 100.0) if total_bytes > 0 else 0.0

    r.txt(X0, 120, f"总计 {fmt.fmt_bytes(total_bytes)}", size=TYPE["subhead"],
          colour=PALETTE["text"], bold=True)
    tot_w = r.measure(f"总计 {fmt.fmt_bytes(total_bytes)}", TYPE["subhead"], bold=True)
    r.txt(X0 + tot_w + 18, 121,
          f"代理 {fmt.fmt_bytes(proxied_bytes)} ({p_pct:.1f}%)  ·  直连 {fmt.fmt_bytes(direct_bytes)}",
          size=TYPE["caption"], colour=PALETTE["sub"])
    r.txt(XR, 121, "点击任意行查看详细分布与时段趋势", size=TYPE["micro"],
          colour=PALETTE["faint"], anchor="ne")

    # Table Card (y=148..656)
    card_top, card_bot = 148, 656
    hdr_bot = 188
    ftr_top = 618
    viewport = ftr_top - hdr_bot
    row_h = 52
    app.records_viewport_h = viewport
    app.records_row_h = row_h

    r.card(X0, card_top, XR, card_bot, r=14)

    total_rows = len(app.records)
    content = total_rows * row_h
    max_offset = max(0.0, content - viewport)
    app.records_target = min(app.records_target, max_offset)
    app.records_offset = min(app.records_offset, max_offset)

    if app.records:
        first = int(app.records_offset // row_h)
        y = hdr_bot - (app.records_offset - first * row_h)
        last = first
        for idx, row in enumerate(app.records[first:], start=first):
            if y >= ftr_top + 6:
                break
            if y + row_h > hdr_bot - 6:
                _draw_record_row(app, r, row, idx, y, row_h, hdr_bot, ftr_top)
            y += row_h
            last += 1
        shown_last = max(first + 1, min(total_rows, last))
    else:
        first, shown_last = 0, 0
        r.icon("records", (X0 + XR) / 2, 355, 34, PALETTE["faint"])
        hint = "当前筛选下暂无流量记录" if (app.filters or app.records_search) else "还没有记录，采集器启动后将自动汇总"
        r.txt_center((X0 + XR) / 2, 396, hint, size=TYPE["body"], colour=PALETTE["sub"])

    # Clean viewport clipping masks
    r.rr(X0 + 1, card_top + 1, XR - 1, hdr_bot, 13, fill=PALETTE["card"])
    r.canvas.create_line(X0 + 1, hdr_bot, XR - 1, hdr_bot, fill=PALETTE["divider"], width=1)
    r.rr(X0 + 1, ftr_top, XR - 1, card_bot - 1, 13, fill=PALETTE["card"])
    r.canvas.create_line(X0 + 1, ftr_top, XR - 1, ftr_top, fill=PALETTE["divider"], width=1)
    r.rr(X0, card_top, XR, card_bot, 14, fill=None, outline=PALETTE["card_border"], width=1.0)

    # Column headers
    cols = (
        ("名称", X0 + 20, 290, True),
        ("出口", X0 + 340, 120, False),
        ("用量", X0 + 488, 96, True),
        ("占比", X0 + 596, 170, True),
        ("最近活动", X0 + 810, 110, False),
    )
    for label, cx, cw, sortable in cols:
        active_sort = (label == app.sort_key)
        arrow = (" ↓" if app.sort_desc else " ↑") if active_sort else ""
        hid = f"rec:sort:{label}" if sortable else None
        hov = (hid is not None and app.hover_id == hid)
        col = PALETTE["accent"] if active_sort else (PALETTE["text"] if hov else PALETTE["sub"])
        r.txt(cx, card_top + 20, label + arrow, size=TYPE["caption"], colour=col, bold=active_sort, anchor="w")
        if sortable:
            app.hit(cx - 4, card_top + 6, cx + cw, hdr_bot - 4,
                    lambda l=label: app.pick_sort(l), hit_id=hid)

    # Scrollbar
    if max_offset > 0:
        sb_x1, sb_x2 = XR - 10, XR - 5
        r.rr(sb_x1, hdr_bot + 6, sb_x2, ftr_top - 6, 2.5, fill=PALETTE["track"])
        track_h = (ftr_top - 6) - (hdr_bot + 6)
        thumb_h = max(28.0, track_h * (viewport / content))
        offset_y = (track_h - thumb_h) * (app.records_offset / max_offset)
        r.rr(sb_x1, hdr_bot + 6 + offset_y, sb_x2, hdr_bot + 6 + offset_y + thumb_h,
             2.5, fill=PALETTE["sub"])

    # Footer
    if app.records:
        footer_left = f"共 {total_rows} 项 · 显示 {first + 1}–{shown_last} 项"
        if max_offset > 0:
            footer_left += " · 滚轮翻页"
    else:
        footer_left = "尝试切换时间范围或清除筛选条件"
    r.txt(X0 + 20, ftr_top + 19, footer_left, size=TYPE["micro"], colour=PALETTE["faint"], anchor="w")
    r.txt(XR - 20, ftr_top + 19, "按列头可排序", size=TYPE["micro"], colour=PALETTE["faint"], anchor="e")


def _draw_record_row(app, r, row: tuple, idx: int, y: float, row_h: float,
                     hdr_bot: float, ftr_top: float) -> None:
    name, total, proxied_bytes, top_sub, chain, last_seen, proxied = row
    hid = f"rec:row:{idx}"
    hovered = (app.hover_id == hid)
    if hovered:
        r.rr(X0 + 10, y + 3, XR - 14, y + row_h - 3, 10, fill=PALETTE["card_hover"])
    r.canvas.create_line(X0 + 20, y + row_h, XR - 20, y + row_h, fill=PALETTE["divider"], width=1)

    disp_name = r.fit_text(name or "(unknown)", TYPE["subhead"], 300, bold=True)
    disp_sub = r.fit_text(top_sub or "—", TYPE["micro"], 300)
    r.txt(X0 + 20, y + 8, disp_name, size=TYPE["subhead"], colour=PALETTE["text"], bold=True)
    r.txt(X0 + 20, y + 28, disp_sub, size=TYPE["micro"], colour=PALETTE["faint"])

    exit_lbl = "DIRECT" if not proxied else fmt.short_chain(chain)
    exit_lbl = r.fit_text(exit_lbl, TYPE["micro"], 116, bold=True)
    r.badge(
        X0 + 340, y + row_h / 2 - 11, exit_lbl,
        fg=PALETTE["accent"] if proxied else PALETTE["direct"],
        bg=PALETTE["accent_soft"] if proxied else PALETTE["direct_soft"],
        size=TYPE["micro"], height=22, pad_x=8,
    )

    r.txt(X0 + 488, y + row_h / 2, fmt.fmt_bytes(total), size=TYPE["subhead"],
          colour=PALETTE["text"], bold=True, anchor="w")

    share = total / max(app.records_total, 1)
    r.bar(X0 + 596, y + row_h / 2 - 3, X0 + 752, y + row_h / 2 + 3, share,
          PALETTE["accent"] if proxied else PALETTE["direct"], r=3)
    r.txt(X0 + 762, y + row_h / 2, f"{share * 100:.0f}%", size=TYPE["micro"],
          colour=PALETTE["sub"], anchor="w")

    r.txt(X0 + 810, y + row_h / 2, fmt.fmt_activity(last_seen),
          size=TYPE["caption"], colour=PALETTE["sub"], anchor="w")

    if hovered:
        r.icon("arrow_right", XR - 28, y + row_h / 2, 13, PALETTE["accent"])

    cy1 = max(hdr_bot, y + 3)
    cy2 = min(ftr_top, y + row_h - 3)
    if cy2 > cy1:
        app.hit(X0 + 10, cy1, XR - 14, cy2, lambda n=name: app.open_detail(n), hit_id=hid)


def draw_detail(app, r) -> None:
    name = app.detail
    dim_col = app.detail_dim or {"进程": "process", "域名": "host", "节点": "chain"}.get(app.dim, "process")
    dim_cn = {"process": "进程明细", "host": "域名明细", "chain": "节点明细"}.get(dim_col, "明细")
    draw_page_header(app, r, r.fit_text(name or "(unknown)", TYPE["title1"], 680, bold=True),
                     f"{app.range_label} · {dim_cn}")

    back_id = "detail:back"
    r.button(XR - 104, 18, XR, 50, "返回列表", style="secondary",
             hovered=(app.hover_id == back_id), r=10, size=12, icon="arrow_left")
    app.hit(XR - 104, 18, XR, 50, app.close_detail, hit_id=back_id)

    days = app.days_for_range()
    sub_label, rows, total_bytes, proxied_bytes, hours_bytes = _load_detail_data(app, dim_col, name, days)
    direct_bytes = max(0, total_bytes - proxied_bytes)

    # Top hourly trend mini-card (y=68..252)
    r.card(X0, 68, XR, 252, r=14)
    r.txt(X0 + 20, 84, f"{app.range_label}总计 {fmt.fmt_bytes(total_bytes)}",
          size=TYPE["headline"], colour=PALETTE["text"], bold=True)
    r.badge(X0 + 230, 82, f"代理 {fmt.fmt_bytes(proxied_bytes)}",
            fg=PALETTE["accent"], bg=PALETTE["accent_soft"], size=TYPE["micro"], height=22)
    r.badge(X0 + 360, 82, f"直连 {fmt.fmt_bytes(direct_bytes)}",
            fg=PALETTE["direct"], bg=PALETTE["direct_soft"], size=TYPE["micro"], height=22)
    r.txt(XR - 20, 86, "24 小时时段分布", size=TYPE["micro"], colour=PALETTE["faint"], anchor="ne")

    peak_b = max(hours_bytes) if hours_bytes else 0.0
    use_mb = peak_b < fmt.GB
    div = fmt.MB if use_mb else fmt.GB
    vals = [b / div for b in hours_bytes]
    step, lines, axis_max = fmt.axis_for(peak_b / div, floor=(20.0 if use_mb else 0.1))
    plot_x, plot_y, plot_w, plot_h = X0 + 62, 118, (XR - 20) - (X0 + 62), 106
    for idx in (0, lines):
        val = step * idx
        gy = plot_y + 8 + (1.0 - val / max(axis_max, 1e-6)) * (plot_h - 14)
        r.txt(plot_x - 8, gy, f"{val:g} {'MB' if use_mb else 'GB'}",
              size=TYPE["micro"], colour=PALETTE["faint"], anchor="e")
    r.draw_bar_chart(plot_x, plot_y, plot_w, plot_h, vals, axis_max, step, lines)
    for hr in (0, 6, 12, 18, 23):
        lx = plot_x + (hr + 0.5) * (plot_w / 24)
        r.txt_center(lx, 236, f"{hr:02d}:00", size=TYPE["micro"], colour=PALETTE["faint"])

    # Breakdown list card (y=266..656)
    r.card(X0, 266, XR, 656, r=14)
    r.txt(X0 + 20, 282, sub_label, size=TYPE["headline"], colour=PALETTE["text"], bold=True)
    r.txt(XR - 20, 284, f"前 {len(rows)} 项", size=TYPE["micro"], colour=PALETTE["faint"], anchor="ne")
    r.canvas.create_line(X0 + 20, 314, XR - 20, 314, fill=PALETTE["divider"], width=1)

    if not rows:
        r.txt_center((X0 + XR) / 2, 460, "该时间范围内没有关联记录",
                     size=TYPE["body"], colour=PALETTE["faint"])
        return

    y = 322
    tot_denom = max(total_bytes, 1)
    for item_name, item_total, item_proxied, aux in rows[:8]:
        r.canvas.create_line(X0 + 20, y + 40, XR - 20, y + 40, fill=PALETTE["divider"], width=1)
        is_prox = item_proxied > item_total / 2
        disp = r.fit_text(item_name or "(unknown)", TYPE["subhead"], 330, bold=True)
        r.txt(X0 + 20, y + 10, disp, size=TYPE["subhead"], colour=PALETTE["text"], bold=True)

        aux_lbl = fmt.short_chain(aux) if dim_col in ("process", "host") else (aux or "—")
        aux_lbl = r.fit_text(aux_lbl, TYPE["micro"], 140)
        r.badge(X0 + 370, y + 9, aux_lbl,
                fg=PALETTE["accent"] if is_prox else PALETTE["direct"],
                bg=PALETTE["accent_soft"] if is_prox else PALETTE["direct_soft"],
                size=TYPE["micro"], height=22, pad_x=8)

        r.txt(X0 + 540, y + 10, fmt.fmt_bytes(item_total), size=TYPE["subhead"],
              colour=PALETTE["text"], bold=True)
        share = item_total / tot_denom
        r.bar(X0 + 650, y + 17, XR - 76, y + 23, share,
              PALETTE["accent"] if is_prox else PALETTE["direct"], r=3)
        r.txt(XR - 20, y + 11, f"{share * 100:.0f}%", size=TYPE["caption"],
              colour=PALETTE["sub"], anchor="ne")
        y += 40


def _load_detail_data(app, dim_col: str, name: str, days: int):
    if app.demo:
        rows = [
            ("youtube.com", 950 * fmt.MB, 950 * fmt.MB, "HK-01"),
            ("storage.googleapis.com", 320 * fmt.MB, 320 * fmt.MB, "HK-01"),
            ("github.com", 140 * fmt.MB, 140 * fmt.MB, "JP-02"),
            ("cdn.jsdelivr.net", 48 * fmt.MB, 0, "DIRECT"),
        ]
        hours = [v * fmt.MB * 40 for v in app.data.get("hours", [1.0] * 24)]
        return "关联明细（演示数据）", rows, 1458 * fmt.MB, 1410 * fmt.MB, hours

    try:
        db = store.connect(config.db_path(), readonly=True)
    except Exception:
        return "关联明细", [], 0, 0, [0.0] * 24
    try:
        sub_label, rows, tot_b, prox_b = store.detail_breakdown(db, dim_col, name, days=days, limit=8)
        hours = store.entity_by_hour(db, dim_col, name, days=days)
        return sub_label, rows, tot_b, prox_b, hours
    finally:
        db.close()
