"""High-DPI Pillow + Tkinter Canvas rendering engine."""

import collections
import tkinter as tk
from PIL import Image, ImageDraw, ImageFont, ImageTk

from .theme import PALETTE, W, H, hex_to_rgb, lerp_color
from .win32 import asset_path


FONT_PATHS = {
    ("cjk", False): "C:/Windows/Fonts/msyh.ttc",
    ("cjk", True): "C:/Windows/Fonts/msyhbd.ttc",
    ("ascii", False): "C:/Windows/Fonts/segoeui.ttf",
    ("ascii", True): "C:/Windows/Fonts/segoeuib.ttf",
}


class ScaledCanvas:
    """Canvas proxy multiplying design coordinates and strokes by DPI scale."""

    def __init__(self, master, scale: float):
        self.s = scale
        self.inner = tk.Canvas(
            master,
            highlightthickness=0,
            bd=0,
            bg=PALETTE["bg"],
            width=int(round(W * scale)),
            height=int(round(H * scale)),
        )

    def __getattr__(self, name):
        return getattr(self.inner, name)

    def _pt(self, value: float) -> int:
        return int(round(value * self.s))

    def _stroke(self, kw: dict) -> dict:
        if "width" in kw and kw["width"]:
            kw["width"] = max(1, self._pt(kw["width"]))
        return kw

    def create_line(self, *coords, **kw):
        return self.inner.create_line(*[self._pt(c) for c in coords], **self._stroke(kw))

    def create_oval(self, *coords, **kw):
        return self.inner.create_oval(*[self._pt(c) for c in coords], **self._stroke(kw))

    def create_rectangle(self, *coords, **kw):
        return self.inner.create_rectangle(*[self._pt(c) for c in coords], **self._stroke(kw))

    def create_polygon(self, coords, **kw):
        return self.inner.create_polygon([self._pt(c) for c in coords], **kw)

    def create_image(self, x, y, **kw):
        return self.inner.create_image(self._pt(x), self._pt(y), **kw)


class _LRUCache(collections.OrderedDict):
    def __init__(self, maxsize: int = 512):
        super().__init__()
        self.maxsize = maxsize

    def get_item(self, key):
        val = self.get(key)
        if val is not None:
            self.move_to_end(key)
        return val

    def put_item(self, key, val):
        self[key] = val
        self.move_to_end(key)
        while len(self) > self.maxsize:
            self.popitem(last=False)


class Renderer:
    """Draws antialiased shapes, typography, icons, badges, toggles, and charts."""

    def __init__(self, canvas: ScaledCanvas, scale: float):
        self.canvas = canvas
        self.s = scale
        self._font_cache: dict[tuple, ImageFont.FreeTypeFont] = {}
        self._rr_cache = _LRUCache(400)
        self._text_cache = _LRUCache(600)
        self._icon_cache = _LRUCache(256)
        self._frame_refs: list = []
        self._probe = ImageDraw.Draw(Image.new("RGBA", (1, 1)))

    def begin_frame(self) -> None:
        self._frame_refs.clear()

    def invalidate(self) -> None:
        self._rr_cache.clear()
        self._text_cache.clear()
        self._icon_cache.clear()

    def keep(self, photo):
        self._frame_refs.append(photo)
        return photo

    # --- Fonts & Text ---------------------------------------------------
    def _font(self, size: float, bold: bool = False, is_ascii: bool = False):
        px = max(9, int(round(size * self.s)))
        family = "ascii" if is_ascii else "cjk"
        key = (family, px, bool(bold))
        font = self._font_cache.get(key)
        if font is not None:
            return font
        for path in (
            FONT_PATHS.get((family, bool(bold))),
            FONT_PATHS.get(("cjk", bool(bold))),
            FONT_PATHS.get(("cjk", False)),
        ):
            if path:
                try:
                    font = ImageFont.truetype(path, px)
                    self._font_cache[key] = font
                    return font
                except OSError:
                    continue
        font = ImageFont.load_default()
        self._font_cache[key] = font
        return font

    def measure(self, text: str, size: float, bold: bool = False) -> float:
        if not text:
            return 0.0
        font = self._font(size, bold=bold, is_ascii=text.isascii())
        try:
            return font.getlength(text) / self.s
        except Exception:
            left, _t, right, _b = self._probe.textbbox((0, 0), text, font=font)
            return (right - left) / self.s

    def fit_text(self, text: str, size: float, max_width: float, bold: bool = False) -> str:
        """Truncate text cleanly with '…' if its rendered width exceeds max_width."""
        if not text or max_width <= 0:
            return ""
        if self.measure(text, size, bold=bold) <= max_width:
            return text
        ellipsis = "…"
        lo, hi = 0, len(text)
        best = ellipsis
        while lo <= hi:
            mid = (lo + hi) // 2
            candidate = text[:mid].rstrip() + ellipsis
            if self.measure(candidate, size, bold=bold) <= max_width:
                best = candidate
                lo = mid + 1
            else:
                hi = mid - 1
        return best

    def text_photo(self, text: str, size: float, colour: str, bold: bool = False):
        px = max(9, int(round(size * self.s)))
        is_ascii = text.isascii()
        key = (text, px, colour, bool(bold), is_ascii)
        photo = self._text_cache.get_item(key)
        if photo is not None:
            return self.keep(photo)
        font = self._font(size, bold=bold, is_ascii=is_ascii)
        left, top, right, bottom = self._probe.textbbox((0, 0), text, font=font)
        width, height = max(1, right - left), max(1, bottom - top)
        image = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        ImageDraw.Draw(image).text((-left, -top), text, font=font, fill=colour)
        photo = ImageTk.PhotoImage(image)
        self._text_cache.put_item(key, photo)
        return self.keep(photo)

    def txt(self, x: float, y: float, text: str, size: float = 13,
            colour: str | None = None, bold: bool = False, anchor: str = "nw"):
        text = str(text)
        if not text:
            return None
        photo = self.text_photo(text, size, colour or PALETTE["text"], bold=bold)
        w, h = photo.width() / self.s, photo.height() / self.s
        if anchor == "center":
            x -= w / 2
            y -= h / 2
        elif anchor == "ne":
            x -= w
        elif anchor == "e":
            x -= w
            y -= h / 2
        elif anchor == "w":
            y -= h / 2
        elif anchor == "se":
            x -= w
            y -= h
        elif anchor == "sw":
            y -= h
        return self.canvas.create_image(x, y, anchor="nw", image=photo)

    def txt_center(self, cx: float, cy: float, text: str, size: float = 13,
                   colour: str | None = None, bold: bool = False):
        return self.txt(cx, cy, text, size=size, colour=colour, bold=bold, anchor="center")

    def draw_metric(self, x: float, y: float, value: str, unit: str,
                    value_size: float = 34, unit_size: float = 13,
                    suffix: str = "", value_colour: str | None = None,
                    unit_colour: str | None = None,
                    suffix_colour: str | None = None) -> float:
        """Render large value + unit + optional suffix on a single visual baseline."""
        val_font = self._font(value_size, bold=True, is_ascii=value.isascii())
        unit_font = self._font(unit_size, bold=False, is_ascii=unit.isascii())
        _vl, vt, _vr, vb = self._probe.textbbox((0, 0), value or "0", font=val_font)
        _ul, ut, _ur, ub = self._probe.textbbox((0, 0), unit or "GB", font=unit_font)
        val_h = (vb - vt) / self.s
        unit_h = (ub - ut) / self.s

        self.txt(x, y, value, size=value_size, colour=value_colour or PALETTE["text"], bold=True)
        cx = x + self.measure(value, value_size, bold=True) + 6
        unit_y = y + max(0.0, val_h - unit_h) - 1
        if unit:
            self.txt(cx, unit_y, unit, size=unit_size, colour=unit_colour or PALETTE["sub"])
            cx += self.measure(unit, unit_size) + 8
        if suffix:
            suf_font = self._font(unit_size, bold=False, is_ascii=suffix.isascii())
            _sl, st, _sr, sb = self._probe.textbbox((0, 0), suffix, font=suf_font)
            suf_h = (sb - st) / self.s
            self.txt(cx, y + max(0.0, val_h - suf_h) - 1, suffix,
                     size=unit_size, colour=suffix_colour or PALETTE["faint"])
            cx += self.measure(suffix, unit_size)
        return cx

    # --- Shapes & Components --------------------------------------------
    def rr(self, x1: float, y1: float, x2: float, y2: float, r: float,
           fill: str | None = None, outline: str | None = None, width: float = 1.0):
        w = max(1, int(round((x2 - x1) * self.s)))
        h = max(1, int(round((y2 - y1) * self.s)))
        radius = max(1, int(round(min(r, max(1.0, (x2 - x1) / 2), max(1.0, (y2 - y1) / 2)) * self.s)))
        stroke_px = max(1, int(round(width * self.s))) if outline else 0
        key = (w, h, radius, fill, outline, stroke_px)
        photo = self._rr_cache.get_item(key)
        if photo is None:
            ss = 4
            big = Image.new("RGBA", (w * ss, h * ss), (0, 0, 0, 0))
            ImageDraw.Draw(big).rounded_rectangle(
                (0, 0, w * ss - 1, h * ss - 1),
                radius=radius * ss,
                fill=fill,
                outline=outline,
                width=stroke_px * ss,
            )
            photo = ImageTk.PhotoImage(big.resize((w, h), Image.LANCZOS))
            self._rr_cache.put_item(key, photo)
        self.keep(photo)
        return self.canvas.create_image(x1, y1, anchor="nw", image=photo)

    def card(self, x1: float, y1: float, x2: float, y2: float, r: float = 14,
             hovered: bool = False, fill: str | None = None, outline: str | None = None):
        bg = fill or (PALETTE["card_hover"] if hovered else PALETTE["card"])
        border = outline or PALETTE["card_border"]
        return self.rr(x1, y1, x2, y2, r, fill=bg, outline=border, width=1.0)

    def bar(self, x1: float, y1: float, x2: float, y2: float, share: float,
            colour: str, track: str | None = None, r: float = 3.0):
        self.rr(x1, y1, x2, y2, r, fill=track or PALETTE["track"])
        ratio = max(0.0, min(1.0, float(share or 0.0)))
        if ratio > 0:
            min_w = min(x2 - x1, max(4.0, (y2 - y1)))
            end = min(x2, max(x1 + min_w, x1 + (x2 - x1) * ratio))
            self.rr(x1, y1, end, y2, r, fill=colour)

    def split_bar(self, x1: float, y1: float, x2: float, y2: float, ratio: float,
                  primary: str, secondary: str, r: float = 4.0):
        total_w = x2 - x1
        if total_w <= 2:
            return
        self.rr(x1, y1, x2, y2, r, fill=secondary)
        clamped = max(0.0, min(1.0, float(ratio or 0.0)))
        if clamped > 0.01:
            end = min(x2, max(x1 + r * 2, x1 + total_w * clamped))
            self.rr(x1, y1, end, y2, r, fill=primary)

    def badge(self, x: float, y: float, text: str, fg: str, bg: str,
              size: float = 11, anchor: str = "nw", r: float = 6.0,
              pad_x: float = 8.0, height: float = 22.0, bold: bool = True) -> float:
        tw = self.measure(text, size, bold=bold)
        bw = tw + pad_x * 2
        if anchor == "ne":
            bx1 = x - bw
        elif anchor == "center":
            bx1 = x - bw / 2
            y = y - height / 2
        else:
            bx1 = x
        self.rr(bx1, y, bx1 + bw, y + height, r, fill=bg)
        self.txt_center(bx1 + bw / 2, y + height / 2, text, size=size, colour=fg, bold=bold)
        return bw

    def button(self, x1: float, y1: float, x2: float, y2: float, label: str,
               style: str = "secondary", hovered: bool = False, r: float = 10.0,
               size: float = 12, icon: str | None = None):
        if style == "primary":
            fill = PALETTE["accent_hover"] if hovered else PALETTE["accent"]
            outline = None
            fg = "#FFFFFF"
        elif style == "danger":
            fill = PALETTE["danger_soft"] if hovered else PALETTE["card"]
            outline = PALETTE["danger"]
            fg = PALETTE["danger"]
        elif style == "ghost":
            fill = PALETTE["well"] if hovered else PALETTE["card"]
            outline = PALETTE["card_border"] if hovered else None
            fg = PALETTE["text"] if hovered else PALETTE["sub"]
        else:  # secondary
            fill = PALETTE["card_hover"] if hovered else PALETTE["well"]
            outline = PALETTE["card_border"]
            fg = PALETTE["text"]

        self.rr(x1, y1, x2, y2, r, fill=fill, outline=outline, width=1.0)
        cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
        if icon:
            tw = self.measure(label, size, bold=(style == "primary"))
            icon_sz = size + 1
            total_w = icon_sz + 6 + tw
            ix = cx - total_w / 2 + icon_sz / 2
            self.icon(icon, ix, cy, icon_sz, fg)
            self.txt(ix + icon_sz / 2 + 6, cy, label, size=size, colour=fg,
                     bold=(style == "primary"), anchor="w")
        else:
            self.txt_center(cx, cy, label, size=size, colour=fg, bold=(style == "primary"))

    def toggle(self, x: float, y: float, progress: float, hovered: bool = False):
        """Render an animated pill toggle switch (44x24) at progress in [0, 1]."""
        p = max(0.0, min(1.0, float(progress)))
        w, h = 44.0, 24.0
        track_col = lerp_color(PALETTE["track"], PALETTE["accent"], p)
        if hovered and p > 0.5:
            track_col = PALETTE["accent_hover"]
        self.rr(x, y, x + w, y + h, h / 2, fill=track_col)

        knob_d = 18.0
        kx = x + 3.0 + (w - knob_d - 6.0) * p
        ky = y + 3.0
        self.rr(kx, ky, kx + knob_d, ky + knob_d, knob_d / 2, fill="#FFFFFF")

    # --- Brand & Vector Icons -------------------------------------------
    def brand_icon(self, size_design: float = 34.0):
        px = max(12, int(round(size_design * self.s)))
        key = ("brand_icon", px)
        photo = self._icon_cache.get_item(key)
        if photo is None:
            path = asset_path("source/app-icon.png")
            if not path.exists():
                path = asset_path("sentinel.ico")
            if not path.exists():
                return None
            img = Image.open(path).convert("RGBA")
            bbox = img.getbbox()
            if bbox:
                img = img.crop(bbox)
            img = img.resize((px, px), Image.LANCZOS)
            photo = ImageTk.PhotoImage(img)
            self._icon_cache.put_item(key, photo)
        return self.keep(photo)

    def icon(self, kind: str, cx: float, cy: float, size: float, color: str):
        px = max(10, int(round(size * self.s)))
        key = ("vec", kind, px, color)
        photo = self._icon_cache.get_item(key)
        if photo is None:
            ss = 4
            spx = px * ss
            img = Image.new("RGBA", (spx, spx), (0, 0, 0, 0))
            d = ImageDraw.Draw(img)
            lw = max(ss, int(round(spx * 0.11)))
            pad = int(round(spx * 0.14))
            hi = spx - pad

            if kind == "dashboard":
                gap = max(ss, spx // 10)
                cell = (hi - pad - gap) // 2
                for dx in (0, cell + gap):
                    for dy in (0, cell + gap):
                        d.rounded_rectangle(
                            (pad + dx, pad + dy, pad + dx + cell, pad + dy + cell),
                            radius=max(ss, cell // 4),
                            fill=color,
                        )
            elif kind == "live":
                pts = [
                    (pad, spx * 0.56),
                    (spx * 0.30, spx * 0.56),
                    (spx * 0.42, pad + ss),
                    (spx * 0.58, hi - ss),
                    (spx * 0.70, spx * 0.48),
                    (hi, spx * 0.48),
                ]
                d.line(pts, fill=color, width=lw, joint="curve")
            elif kind == "records":
                for row in range(3):
                    ry = pad + int(row * (hi - pad - lw) / 2)
                    d.rounded_rectangle((pad, ry, hi, ry + lw), radius=lw // 2, fill=color)
            elif kind == "settings":
                c = spx // 2
                r_out = spx // 2 - pad
                r_in = max(ss, int(r_out * 0.42))
                d.ellipse((c - r_out, c - r_out, c + r_out, c + r_out), outline=color, width=lw)
                d.ellipse((c - r_in, c - r_in, c + r_in, c + r_in), fill=color)
            elif kind == "refresh":
                d.arc((pad, pad, hi, hi), start=35, end=315, fill=color, width=lw)
                tip = (hi - ss, int(spx * 0.34))
                d.polygon([tip, (hi - lw * 2, int(spx * 0.20)), (hi + ss // 2, int(spx * 0.18))], fill=color)
            elif kind == "search":
                r = int(spx * 0.54)
                d.ellipse((pad, pad, pad + r, pad + r), outline=color, width=lw)
                d.line((pad + int(r * 0.8), pad + int(r * 0.8), hi, hi), fill=color, width=lw)
            elif kind == "close":
                d.line((pad, pad, hi, hi), fill=color, width=lw)
                d.line((pad, hi, hi, pad), fill=color, width=lw)
            elif kind == "arrow_left":
                mid = spx // 2
                d.line((hi, mid, pad, mid), fill=color, width=lw)
                d.line((pad + int(spx * 0.25), pad + ss, pad, mid, pad + int(spx * 0.25), hi - ss),
                       fill=color, width=lw, joint="curve")
            elif kind == "arrow_right":
                mid = spx // 2
                d.line((pad, mid, hi, mid), fill=color, width=lw)
                d.line((hi - int(spx * 0.25), pad + ss, hi, mid, hi - int(spx * 0.25), hi - ss),
                       fill=color, width=lw, joint="curve")
            elif kind == "pause":
                bw = max(ss * 2, lw + ss)
                d.rounded_rectangle((pad + ss, pad, pad + ss + bw, hi), radius=ss, fill=color)
                d.rounded_rectangle((hi - ss - bw, pad, hi - ss, hi), radius=ss, fill=color)
            elif kind == "play":
                d.polygon([(pad + ss, pad), (hi, spx // 2), (pad + ss, hi)], fill=color)
            elif kind == "download":
                mid = spx // 2
                d.line((mid, pad, mid, hi - lw), fill=color, width=lw)
                d.line((pad + ss, spx * 0.54, mid, hi - lw, hi - ss, spx * 0.54),
                       fill=color, width=lw, joint="curve")
                d.line((pad, hi, hi, hi), fill=color, width=lw)
            elif kind == "folder":
                d.rounded_rectangle((pad, pad + lw, hi, hi), radius=ss * 2, outline=color, width=lw)
                d.line((pad, pad + lw * 2, spx * 0.45, pad + lw * 2), fill=color, width=lw)
            elif kind == "bolt":
                d.polygon([
                    (spx * 0.58, pad), (pad + ss, spx * 0.54),
                    (spx * 0.50, spx * 0.54), (spx * 0.42, hi),
                    (hi - ss, spx * 0.46), (spx * 0.50, spx * 0.46),
                ], fill=color)

            photo = ImageTk.PhotoImage(img.resize((px, px), Image.LANCZOS))
            self._icon_cache.put_item(key, photo)

        self.keep(photo)
        w, h = photo.width() / self.s, photo.height() / self.s
        return self.canvas.create_image(cx - w / 2, cy - h / 2, anchor="nw", image=photo)

    # --- High-DPI Charts & Tooltip --------------------------------------
    def draw_area_chart(self, x: float, y: float, w: float, h: float,
                        down_samples: list[float], up_samples: list[float],
                        axis_max: float, step: float, lines: int,
                        hover_idx: int | None = None, unit: str = "MB/s") -> None:
        """Render a 2x-supersampled gradient area chart + dashed gridlines."""
        px_w = max(20, int(round(w * self.s)))
        px_h = max(20, int(round(h * self.s)))
        ss = 2
        cw, ch = px_w * ss, px_h * ss
        img = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)

        top_pad = 8 * ss
        bot_pad = 6 * ss
        plot_h = max(10, ch - top_pad - bot_pad)

        # Horizontal gridlines
        grid_rgb = hex_to_rgb(PALETTE["divider"])
        base_rgb = hex_to_rgb(PALETTE["faint"])
        for idx in range(lines + 1):
            val = step * idx
            gy = int(round(top_pad + plot_h - (val / max(axis_max, 1e-6)) * plot_h))
            if idx == 0:
                draw.line((0, gy, cw, gy), fill=base_rgb + (90,), width=max(1, ss))
            else:
                dash = 6 * ss
                gap = 5 * ss
                for dx in range(0, cw, dash + gap):
                    draw.line((dx, gy, min(cw, dx + dash), gy), fill=grid_rgb + (180,), width=max(1, ss // 2))

        n = len(down_samples)
        if n >= 2:
            def to_pts(series):
                pts = []
                for i, v in enumerate(series):
                    px_x = i * (cw - 4 * ss) / (n - 1) + 2 * ss
                    norm = min(max(0.0, float(v)), axis_max) / max(axis_max, 1e-6)
                    px_y = top_pad + plot_h - norm * plot_h
                    pts.append((px_x, px_y))
                return pts

            d_pts = to_pts(down_samples)
            u_pts = to_pts(up_samples)

            # Vertical alpha gradient fill under download curve (1px strip -> BILINEAR)
            down_rgb = PALETTE["chart_down_rgba"]
            mask = Image.new("L", (cw, ch), 0)
            ImageDraw.Draw(mask).polygon(
                [(d_pts[0][0], top_pad + plot_h)] + d_pts + [(d_pts[-1][0], top_pad + plot_h)],
                fill=255,
            )
            strip_h = max(2, plot_h + 1)
            strip = Image.new("RGBA", (1, strip_h), (0, 0, 0, 0))
            top_a = 88 if PALETTE["name"] == "dark" else 68
            strip_px = [
                down_rgb + (int(top_a * ((1.0 - r / max(1, plot_h)) ** 1.35)),)
                for r in range(strip_h)
            ]
            strip.putdata(strip_px)
            grad = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
            grad.paste(strip.resize((cw, strip_h), Image.BILINEAR), (0, top_pad))
            grad.putalpha(Image.composite(grad.getchannel("A"), Image.new("L", (cw, ch), 0), mask))
            img = Image.alpha_composite(img, grad)
            draw = ImageDraw.Draw(img)

            # Upload line (subtle emerald) & Download line (crisp blue)
            up_rgb = PALETTE["chart_up_rgba"]
            draw.line(u_pts, fill=up_rgb + (210,), width=max(2, int(1.6 * ss * self.s)), joint="curve")
            draw.line(d_pts, fill=down_rgb + (255,), width=max(2, int(2.2 * ss * self.s)), joint="curve")

            # Live end dot
            lx, ly = d_pts[-1]
            r_outer = int(4.5 * ss * self.s)
            r_inner = int(2.6 * ss * self.s)
            draw.ellipse((lx - r_outer, ly - r_outer, lx + r_outer, ly + r_outer), fill=down_rgb + (75,))
            draw.ellipse((lx - r_inner, ly - r_inner, lx + r_inner, ly + r_inner), fill=down_rgb + (255,))

            # Hover crosshair
            if hover_idx is not None and 0 <= hover_idx < n:
                hx, hy_d = d_pts[hover_idx]
                _hx, hy_u = u_pts[hover_idx]
                draw.line((hx, top_pad, hx, top_pad + plot_h), fill=base_rgb + (130,), width=max(1, ss))
                hr = int(3.5 * ss * self.s)
                draw.ellipse((hx - hr, hy_u - hr, hx + hr, hy_u + hr), fill=up_rgb + (255,))
                draw.ellipse((hx - hr, hy_d - hr, hx + hr, hy_d + hr), fill=down_rgb + (255,))

        photo = ImageTk.PhotoImage(img.resize((px_w, px_h), Image.LANCZOS))
        self.keep(photo)
        self.canvas.create_image(x, y, anchor="nw", image=photo)

    def draw_bar_chart(self, x: float, y: float, w: float, h: float,
                       values: list[float], axis_max: float, step: float, lines: int,
                       current_idx: int = -1, hover_idx: int | None = None,
                       bar_color: str | None = None) -> None:
        """Render a 2x-supersampled rounded bar chart (for 24h distribution)."""
        px_w = max(20, int(round(w * self.s)))
        px_h = max(20, int(round(h * self.s)))
        ss = 2
        cw, ch = px_w * ss, px_h * ss
        img = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)

        top_pad = 8 * ss
        bot_pad = 6 * ss
        plot_h = max(10, ch - top_pad - bot_pad)
        grid_rgb = hex_to_rgb(PALETTE["divider"])
        base_rgb = hex_to_rgb(PALETTE["faint"])
        for idx in range(lines + 1):
            val = step * idx
            gy = int(round(top_pad + plot_h - (val / max(axis_max, 1e-6)) * plot_h))
            if idx == 0:
                draw.line((0, gy, cw, gy), fill=base_rgb + (90,), width=max(1, ss))
            else:
                draw.line((0, gy, cw, gy), fill=grid_rgb + (140,), width=max(1, ss // 2))

        n = max(1, len(values))
        slot = cw / n
        gap = max(2 * ss, slot * 0.24)
        base_col = hex_to_rgb(bar_color or PALETTE["accent"])
        hover_col = hex_to_rgb(PALETTE["accent_hover"])
        muted_col = base_col + (155,)

        for idx, val in enumerate(values):
            bx1 = idx * slot + gap / 2
            bx2 = (idx + 1) * slot - gap / 2
            norm = min(max(0.0, float(val)), axis_max) / max(axis_max, 1e-6)
            bh = max(3 * ss if val > 0 else 2 * ss, norm * plot_h)
            by1 = top_pad + plot_h - bh
            by2 = top_pad + plot_h
            if idx == hover_idx:
                col = hover_col + (255,)
            elif idx == current_idx:
                col = base_col + (255,)
            else:
                col = muted_col if val > 0 else hex_to_rgb(PALETTE["track"]) + (120,)
            rad = min(4 * ss, max(1, int((bx2 - bx1) / 2)))
            draw.rounded_rectangle((bx1, by1, bx2, by2), radius=rad, fill=col)

        photo = ImageTk.PhotoImage(img.resize((px_w, px_h), Image.LANCZOS))
        self.keep(photo)
        self.canvas.create_image(x, y, anchor="nw", image=photo)

    def draw_tooltip(self, cx: float, cy: float, rows: list[tuple[str, str]],
                     bounds: tuple[float, float, float, float]) -> None:
        """Floating HUD tooltip kept strictly inside `bounds` (x1, y1, x2, y2)."""
        if not rows:
            return
        pad_x, pad_y = 10.0, 8.0
        line_h = 18.0
        max_w = 0.0
        for label, color in rows:
            max_w = max(max_w, self.measure(label, 11, bold=False))
        w = max_w + pad_x * 2
        h = len(rows) * line_h + pad_y * 2 - 2
        bx1, by1, bx2, by2 = bounds
        tx = cx + 14
        if tx + w > bx2 - 6:
            tx = cx - w - 14
        tx = max(bx1 + 6, min(bx2 - w - 6, tx))
        ty = max(by1 + 6, min(by2 - h - 6, cy - h / 2))

        self.rr(tx, ty, tx + w, ty + h, 8, fill=PALETTE["tooltip_bg"],
                outline=PALETTE["tooltip_border"], width=1.0)
        ry = ty + pad_y
        for label, color in rows:
            self.txt(tx + pad_x, ry, label, size=11, colour=color or PALETTE["tooltip_text"])
            ry += line_h
