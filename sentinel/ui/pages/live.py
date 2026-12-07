"""Live Connections page: real-time active sockets, search, filter, and close."""

from ... import formatters as fmt
from ..theme import PALETTE, TYPE, X0, XR
from ..widgets import draw_page_header, draw_search_pill, draw_segmented


def draw_live(app, r) -> None:
    conns = app.live_filtered_connections()
    total_conns = len(app.live_conns)
    down_bps = app.data.get("down_bps", 0.0)
    up_bps = app.data.get("up_bps", 0.0)
    subtitle = f"{total_conns} 条连接 · ↓ {fmt.fmt_speed_str(down_bps)} · ↑ {fmt.fmt_speed_str(up_bps)}"
    if app.live_paused:
        subtitle += " · 已暂停"

    draw_page_header(app, r, "实时连接", subtitle)

    # Top-right Pause/Resume & Refresh buttons
    pause_id = "live:pause"
    r.button(XR - 208, 18, XR - 104, 50,
             "继续" if app.live_paused else "暂停",
             style="primary" if app.live_paused else "secondary",
             hovered=(app.hover_id == pause_id), r=10, size=12,
             icon="play" if app.live_paused else "pause")
    app.hit(XR - 208, 18, XR - 104, 50, app.toggle_live_pause, hit_id=pause_id)

    ref_id = "live:refresh"
    r.button(XR - 94, 18, XR, 50, "刷新", style="secondary",
             hovered=(app.hover_id == ref_id), r=10, size=12, icon="refresh")
    app.hit(XR - 94, 18, XR, 50, lambda: app.refresh_live_connections(manual=True), hit_id=ref_id)

    # Toolbar (y=68..106)
    search_box = (X0, 70, X0 + 290, 104)
    app.search_box_coords = search_box
    draw_search_pill(app, r, *search_box, query=app.live_search,
                     placeholder="搜索进程、域名、规则或节点…",
                     clear_action=app.clear_search)

    kinds = ["全部", "代理", "直连"]
    k_idx = kinds.index(app.live_filter) if app.live_filter in kinds else 0
    draw_segmented(app, r, "live_filter", kinds, k_idx,
                   x=X0 + 306, y=71, on_pick=app.pick_live_filter,
                   height=32, size=TYPE["caption"])

    # Active-only chip
    act_id = "live:active_only"
    act_on = app.live_active_only
    act_hov = (app.hover_id == act_id)
    r.rr(X0 + 516, 71, X0 + 610, 103, 16,
         fill=PALETTE["accent_soft"] if act_on else (PALETTE["card_hover"] if act_hov else PALETTE["card"]),
         outline=PALETTE["accent"] if act_on else PALETTE["card_border"], width=1.0)
    r.txt_center(X0 + 563, 87, "仅活跃速率", size=TYPE["caption"],
                 colour=PALETTE["accent"] if act_on else PALETTE["sub"], bold=act_on)
    app.hit(X0 + 516, 71, X0 + 610, 103, app.toggle_live_active_only, hit_id=act_id)

    r.txt(XR, 87, f"显示 {len(conns)} / {total_conns} 条",
          size=TYPE["caption"], colour=PALETTE["sub"], anchor="e")

    # Table card
    card_top, card_bot = 118, 656
    hdr_bot = 158
    ftr_top = 618
    viewport = ftr_top - hdr_bot
    row_h = 54
    app.live_viewport_h = viewport
    app.live_row_h = row_h

    r.card(X0, card_top, XR, card_bot, r=14)

    content = len(conns) * row_h
    max_offset = max(0.0, content - viewport)
    app.live_target = min(app.live_target, max_offset)
    app.live_offset = min(app.live_offset, max_offset)

    # 1. Draw visible rows inside viewport (clipped by header/footer mask bands below)
    if conns:
        first = int(app.live_offset // row_h)
        y = hdr_bot - (app.live_offset - first * row_h)
        for idx, item in enumerate(conns[first:], start=first):
            if y >= ftr_top + 6:
                break
            if y + row_h > hdr_bot - 6:
                _draw_live_row(app, r, item, idx, y, row_h, hdr_bot, ftr_top)
            y += row_h
    else:
        r.icon("live", (X0 + XR) / 2, 340, 34, PALETTE["faint"])
        msg = "当前没有匹配的连接" if total_conns > 0 else "暂无活跃连接（或核心未运行）"
        r.txt_center((X0 + XR) / 2, 382, msg, size=TYPE["body"], colour=PALETTE["sub"])

    # 2. Mask top header band & bottom footer band cleanly so scrolled rows never bleed
    r.rr(X0 + 1, card_top + 1, XR - 1, hdr_bot, 13, fill=PALETTE["card"])
    r.canvas.create_line(X0 + 1, hdr_bot, XR - 1, hdr_bot, fill=PALETTE["divider"], width=1)
    r.rr(X0 + 1, ftr_top, XR - 1, card_bot - 1, 13, fill=PALETTE["card"])
    r.canvas.create_line(X0 + 1, ftr_top, XR - 1, ftr_top, fill=PALETTE["divider"], width=1)
    # Re-apply outer crisp card outline
    r.rr(X0, card_top, XR, card_bot, 14, fill=None, outline=PALETTE["card_border"], width=1.0)

    # 3. Column headers
    cols = (
        ("进程 / 域名", X0 + 20, "name"),
        ("规则", X0 + 310, None),
        ("出口", X0 + 476, None),
        ("实时速率", X0 + 616, "speed"),
        ("累计", X0 + 752, "total"),
        ("操作", XR - 68, None),
    )
    for label, cx, sort_k in cols:
        active_sort = (sort_k == app.live_sort_key)
        arrow = (" ↓" if app.live_sort_desc else " ↑") if active_sort else ""
        hid = f"live:sort:{sort_k}" if sort_k else None
        hov = (hid is not None and app.hover_id == hid)
        col = PALETTE["accent"] if active_sort else (PALETTE["text"] if hov else PALETTE["sub"])
        r.txt(cx, card_top + 20, label + arrow, size=TYPE["caption"], colour=col, bold=active_sort, anchor="w")
        if sort_k:
            app.hit(cx - 4, card_top + 6, cx + 96, hdr_bot - 4,
                    lambda sk=sort_k: app.pick_live_sort(sk), hit_id=hid)

    # 4. Scrollbar
    if max_offset > 0:
        sb_x1, sb_x2 = XR - 10, XR - 5
        r.rr(sb_x1, hdr_bot + 6, sb_x2, ftr_top - 6, 2.5, fill=PALETTE["track"])
        track_h = (ftr_top - 6) - (hdr_bot + 6)
        thumb_h = max(28.0, track_h * (viewport / content))
        offset_y = (track_h - thumb_h) * (app.live_offset / max_offset)
        r.rr(sb_x1, hdr_bot + 6 + offset_y, sb_x2, hdr_bot + 6 + offset_y + thumb_h,
             2.5, fill=PALETTE["sub"])

    # 5. Footer hint
    r.txt(X0 + 20, ftr_top + 19,
          "每秒自动同步内核连接表 · 可搜索或一键断开异常连接",
          size=TYPE["micro"], colour=PALETTE["faint"], anchor="w")
    r.txt(XR - 20, ftr_top + 19,
          "滚轮浏览更多" if max_offset > 0 else f"共 {len(conns)} 条",
          size=TYPE["micro"], colour=PALETTE["faint"], anchor="e")


def _draw_live_row(app, r, item: dict, idx: int, y: float, row_h: float,
                   hdr_bot: float, ftr_top: float) -> None:
    rid = f"live:row:{idx}"
    close_id = f"live:close:{idx}"
    hovered = app.hover_id in (rid, close_id)
    if hovered:
        r.rr(X0 + 10, y + 3, XR - 14, y + row_h - 3, 10, fill=PALETTE["card_hover"])
    r.canvas.create_line(X0 + 20, y + row_h, XR - 20, y + row_h, fill=PALETTE["divider"], width=1)

    proc = r.fit_text(item["process"] or "(unknown)", TYPE["subhead"], 265, bold=True)
    host = r.fit_text(item["host"] or "—", TYPE["micro"], 265)
    r.txt(X0 + 20, y + 9, proc, size=TYPE["subhead"], colour=PALETTE["text"], bold=True)
    r.txt(X0 + 20, y + 29, host, size=TYPE["micro"], colour=PALETTE["faint"])

    rule = r.fit_text(item["rule"] or "—", TYPE["caption"], 150)
    r.txt(X0 + 310, y + row_h / 2, rule, size=TYPE["caption"], colour=PALETTE["sub"], anchor="w")

    exit_lbl = r.fit_text(item["exit"], TYPE["micro"], 110, bold=True)
    proxied = item["proxied"]
    r.badge(
        X0 + 476, y + row_h / 2 - 11, exit_lbl,
        fg=PALETTE["accent"] if proxied else PALETTE["direct"],
        bg=PALETTE["accent_soft"] if proxied else PALETTE["direct_soft"],
        size=TYPE["micro"], height=22, pad_x=8,
    )

    spd = item["down_bps"] + item["up_bps"]
    spd_txt = f"↓ {fmt.fmt_speed_str(item['down_bps'])}" if spd > 0 else "空闲"
    r.txt(X0 + 616, y + row_h / 2, spd_txt, size=TYPE["caption"],
          colour=PALETTE["accent"] if spd > 0 else PALETTE["faint"],
          bold=(spd > 0), anchor="w")

    tot_txt = fmt.fmt_bytes(item["total"])
    r.txt(X0 + 752, y + row_h / 2, tot_txt, size=TYPE["caption"],
          colour=PALETTE["text"], anchor="w")

    # Close button (register hit only inside clipped viewport)
    bx1, by1, bx2, by2 = XR - 76, y + 13, XR - 20, y + 41
    r.button(bx1, by1, bx2, by2, "断开",
             style="danger" if app.hover_id == close_id else "secondary",
             hovered=(app.hover_id == close_id), r=8, size=TYPE["micro"])

    cy1 = max(hdr_bot, y + 3)
    cy2 = min(ftr_top, y + row_h - 3)
    if cy2 > cy1:
        app.hit(X0 + 10, cy1, bx1 - 6, cy2, lambda: None, hit_id=rid, cursor="")
        app.hit(bx1, max(hdr_bot, by1), bx2, min(ftr_top, by2),
                lambda cid=item["id"], p=item["process"]: app.disconnect_conn(cid, p),
                hit_id=close_id)
