"""Shared interactive UI widgets built on top of Renderer + Animator."""

from .theme import PALETTE, TYPE, X0, XR


def draw_page_header(app, r, title: str, subtitle: str = "", badge_text: str = "",
                     badge_fg: str | None = None, badge_bg: str | None = None) -> None:
    """Consistent page title bar at y=16..56."""
    r.txt(X0, 18, title, size=TYPE["title1"], colour=PALETTE["text"], bold=True)
    cx = X0 + r.measure(title, TYPE["title1"], bold=True) + 12
    if subtitle:
        r.txt(cx, 25, subtitle, size=TYPE["caption"], colour=PALETTE["faint"])
        cx += r.measure(subtitle, TYPE["caption"]) + 10
    if badge_text:
        r.badge(
            cx,
            21,
            badge_text,
            fg=badge_fg or PALETTE["sub"],
            bg=badge_bg or PALETTE["well"],
            size=TYPE["micro"],
            height=22,
            pad_x=9,
            bold=False,
        )


def draw_segmented(app, r, key: str, items: list[str], active: int,
                   x: float, y: float, on_pick, height: float = 30.0,
                   pad: float = 3.0, gap: float = 4.0, size: float = 12.0,
                   align: str = "left", right: float | None = None) -> tuple[float, float, float, float]:
    """Capsule segmented control with smooth animated sliding thumb."""
    widths = [r.measure(label, size, bold=True) + 20.0 for label in items]
    total = sum(widths) + gap * (len(items) - 1) + pad * 2
    sx = (right - total) if align == "right" and right is not None else x

    r.rr(sx, y, sx + total, y + height, height / 2,
         fill=PALETTE["well"], outline=PALETTE["well_border"], width=1.0)

    geo = []
    cursor = sx + pad
    for width in widths:
        geo.append((cursor, width))
        cursor += width + gap

    anim_key = f"seg:{key}"
    cur_pos = app.anim.value(anim_key)
    target_pos = geo[active]
    if not isinstance(cur_pos, tuple) or not app.anim.is_running(anim_key):
        # Also snap if theme/scale shifted geometry significantly
        if not isinstance(cur_pos, tuple) or abs(cur_pos[0] - sx) > total:
            cur_pos = target_pos
            app.anim.set_value(anim_key, cur_pos)
        elif app._seg_active.get(key) == active:
            cur_pos = target_pos
            app.anim.set_value(anim_key, cur_pos)

    app._seg_active[key] = active
    app._seg_geo[key] = geo

    tx, tw = cur_pos
    th = height - pad * 2
    r.rr(tx, y + pad, tx + tw, y + pad + th, th / 2,
         fill=PALETTE["thumb"], outline=PALETTE["thumb_border"], width=1.0)

    for idx, label in enumerate(items):
        gx, gw = geo[idx]
        hid = f"seg:{key}:{idx}"
        is_active = (idx == active)
        hovered = (app.hover_id == hid)
        fg = PALETTE["text"] if (is_active or hovered) else PALETTE["sub"]
        r.txt_center(gx + gw / 2, y + height / 2, label, size=size, colour=fg, bold=is_active)

        def _click(k=key, i=idx, g=geo, cb=on_pick):
            start = app.anim.value(f"seg:{k}", g[app._seg_active.get(k, i)])
            end = g[i]
            app._seg_active[k] = i
            cb(i)
            app.anim.tween(f"seg:{k}", start, end, 0.18,
                           on_frame=lambda _v: app.redraw_fast(),
                           on_done=lambda: app.redraw())

        app.hit(gx, y, gx + gw, y + height, _click, hit_id=hid)

    return (sx, y, sx + total, y + height)


def draw_search_pill(app, r, x1: float, y1: float, x2: float, y2: float,
                     query: str, placeholder: str, clear_action) -> None:
    """Visual pill behind the borderless tk.Entry search box + clear button."""
    focused = app.search_focused()
    border = PALETTE["accent"] if focused else PALETTE["card_border"]
    r.rr(x1, y1, x2, y2, (y2 - y1) / 2, fill=PALETTE["card"], outline=border, width=1.0)
    cy = (y1 + y2) / 2
    r.icon("search", x1 + 16, cy, 13, PALETTE["faint"])
    if not query and not focused:
        r.txt(x1 + 32, cy, placeholder, size=12, colour=PALETTE["faint"], anchor="w")
    if query:
        cid = "search:clear"
        hov = (app.hover_id == cid)
        r.rr(x2 - 24, cy - 9, x2 - 6, cy + 9, 9,
             fill=PALETTE["well_border"] if hov else PALETTE["well"])
        r.icon("close", x2 - 15, cy, 9, PALETTE["text"] if hov else PALETTE["sub"])
        app.hit(x2 - 28, y1, x2, y2, clear_action, hit_id=cid)
