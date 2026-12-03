"""Flat 1080x620 layout: merged live/24h card with a segmented pill, top-5 ranking."""

import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W, H = 1080, 620
RAIL = 128
OUT = Path(__file__).resolve().parent.parent / "docs"

LIGHT = dict(
    bg="#F5F5F7", rail="#ECECEF", card="#FFFFFF", text="#1D1D1F",
    sub="#86868B", accent="#2F6FEB", accent_soft="#E8EFFF",
    muted="#5E5CE6", track="#E8E8ED",
)
DARK = dict(
    bg="#1C1C1E", rail="#232326", card="#2C2C2E", text="#F5F5F7",
    sub="#98989F", accent="#0A84FF", accent_soft="#102A4C",
    muted="#8E8E93", track="#3A3A3C",
)


def font(size: int, bold: bool = False):
    for candidate in (
        "C:/Windows/Fonts/msyhbd.ttc" if bold else "C:/Windows/Fonts/msyh.ttc",
        "C:/Windows/Fonts/seguisb.ttf" if bold else "C:/Windows/Fonts/segoeui.ttf",
    ):
        try:
            return ImageFont.truetype(candidate, size)
        except OSError:
            continue
    return ImageFont.load_default()


class Pen:
    def __init__(self, image, theme):
        self.image = image
        self.draw = ImageDraw.Draw(image)
        self.t = theme

    def text(self, xy, value, size, colour=None, bold=False):
        self.draw.text(xy, value, font=font(size, bold), fill=colour or self.t["text"])

    def width(self, value, size, bold=False):
        return self.draw.textlength(value, font=font(size, bold))

    def card(self, box, radius=14):
        self.draw.rounded_rectangle(box, radius=radius, fill=self.t["card"])

    def chip(self, xy, label, active=False, size=10):
        x, y = xy
        w = self.width(label, size) + 18
        self.draw.rounded_rectangle(
            (x, y, x + w, y + 22), radius=7,
            fill=self.t["accent_soft"] if active else self.t["track"])
        self.text((x + 9, y + 5), label, size,
                  self.t["accent"] if active else self.t["sub"])

    def pill_button(self, xy, label, primary=False):
        x, y = xy
        w = self.width(label, 11) + 26
        self.draw.rounded_rectangle((x, y, x + w, y + 30), radius=8,
                                    fill=self.t["accent"] if primary else self.t["track"])
        self.text((x + 13, y + 8), label, 11,
                  "#FFFFFF" if primary else self.t["text"])

    def toggle(self, xy, on: bool):
        x, y = xy
        fill = self.t["accent"] if on else self.t["track"]
        self.draw.rounded_rectangle((x, y, x + 34, y + 20), radius=10, fill=fill)
        knob_x = x + 16 if on else x + 2
        self.draw.ellipse((knob_x, y + 2, knob_x + 16, y + 18), fill="#FFFFFF")

    def segmented(self, xy, options, active_index=0):
        """Capsule switch: rounded track, solid pill on the active option."""
        x, y = xy
        pad = 3
        widths = [self.width(label, 10) + 22 for label in options]
        total = sum(widths) + pad * 2
        self.draw.rounded_rectangle((x, y, x + total, y + 26), radius=13,
                                    fill=self.t["track"])
        cursor = x + pad
        for index, (label, width) in enumerate(zip(options, widths)):
            if index == active_index:
                self.draw.rounded_rectangle((cursor, y + pad, cursor + width, y + 26 - pad),
                                            radius=10, fill=self.t["card"])
                colour = self.t["text"]
            else:
                colour = self.t["sub"]
            self.text((cursor + 11, y + 7), label, 10, colour,
                      bold=(index == active_index))
            cursor += width


def icon(kind, draw, x, y, colour):
    if kind == "grid":
        for dx, dy in ((0, 0), (8, 0), (0, 8), (8, 8)):
            draw.rounded_rectangle((x + dx, y + dy, x + dx + 6, y + dy + 6), radius=2, fill=colour)
    elif kind == "list":
        for offset in (0, 5, 10):
            draw.rounded_rectangle((x, y + offset, x + 14, y + offset + 2), radius=1, fill=colour)
    elif kind == "gear":
        draw.ellipse((x + 2, y + 2, x + 12, y + 12), outline=colour, width=2)
        draw.ellipse((x + 6, y + 6, x + 8, y + 8), fill=colour)
    elif kind == "refresh":
        draw.arc((x, y, x + 14, y + 14), start=40, end=320, fill=colour, width=2)
        draw.polygon([(x + 14, y + 1), (x + 15, y + 7), (x + 9, y + 4)], fill=colour)


def chrome(pen: Pen, active: str, title: str) -> None:
    t = pen.t
    pen.draw.rectangle((0, 0, RAIL, H), fill=t["rail"])
    pen.draw.rounded_rectangle((18, 16, 46, 44), radius=9, fill=t["accent"])
    pen.text((26, 22), "Q", 14, "#FFFFFF", bold=True)
    pen.text((18, 54), "sentinel", 12, t["text"], bold=True)

    y = 96
    for label, kind in (("仪表盘", "grid"), ("记录", "list"), ("设置", "gear")):
        colour = t["accent"] if label == active else t["sub"]
        if label == active:
            pen.draw.rounded_rectangle((8, y - 6, RAIL - 8, y + 26), radius=9, fill=t["accent_soft"])
        icon(kind, pen.draw, 20, y, colour)
        pen.text((42, y - 1), label, 12, colour, bold=(label == active))
        y += 40

    pen.draw.rounded_rectangle((10, H - 48, RAIL - 10, H - 16), radius=9, fill=t["card"])
    pen.draw.ellipse((20, H - 38, 28, H - 30), fill="#30D158")
    pen.text((34, H - 39), "采集中", 10, t["sub"])

    pen.text((RAIL + 22, 18), title, 15, t["text"], bold=True)
    pen.draw.rounded_rectangle((W - 126, 12, W - 96, 38), radius=8, fill=t["card"])
    icon("refresh", pen.draw, W - 118, 18, t["sub"])
    pen.text((W - 76, 16), "—", 13, t["sub"])
    pen.text((W - 48, 14), "✕", 13, t["sub"])


def dashboard(dark: bool, view: str = "live") -> Image.Image:
    t = DARK if dark else LIGHT
    image = Image.new("RGB", (W, H), t["bg"])
    pen = Pen(image, t)
    chrome(pen, "仪表盘", "仪表盘")

    x0 = RAIL + 22
    # KPI row
    kpis = [("本月已用", "42.6", "GB / 80 GB", "剩余 37.4 GB"),
            ("今日", "6.2", "GB", "比昨天 +1.1 GB"),
            ("其中代理", "1.9", "GB", "占今日 31%")]
    card_w = (W - x0 - 22 - 2 * 12) // 3
    for index, (label, value, unit, note) in enumerate(kpis):
        left = x0 + index * (card_w + 12)
        pen.card((left, 52, left + card_w, 158))
        pen.text((left + 16, 66), label, 11, t["sub"])
        pen.text((left + 16, 82), value, 30, t["text"], bold=True)
        pen.text((left + 16 + pen.width(value, 30, True) + 6, 98), unit, 11, t["sub"])
        pen.text((left + 16, 128), note, 10, t["sub"])
        if index == 0:
            pen.draw.rounded_rectangle((left + 16, 144, left + card_w - 16, 150), radius=3, fill=t["track"])
            pen.draw.rounded_rectangle(
                (left + 16, 144, left + 16 + int((card_w - 32) * 0.53), 150), radius=3, fill=t["accent"])

    # merged live / 24h card
    merged = (x0, 170, x0 + 520, 596)
    pen.card(merged)
    pen.segmented((merged[2] - 18 - 152, 182), ["实时", "24 小时"], 0 if view == "live" else 1)

    chart_top, chart_bottom = 250, 536
    if view == "live":
        pen.text((merged[0] + 18, 186), "实时速率", 11, t["sub"])
        pen.text((merged[0] + 18, 206), "3.8", 34, t["text"], bold=True)
        pen.text((merged[0] + 18 + pen.width("3.8", 34, True) + 6, 226), "MB/s 下行", 11, t["sub"])
        pen.text((merged[0] + 176, 222), "↑ 0.42 MB/s", 11, t["sub"])
        pen.text((merged[0] + 176, 240), "12 条连接", 10, t["sub"])
        points = []
        for index in range(84):
            x = merged[0] + 18 + index * ((merged[2] - merged[0] - 36) / 83)
            value = 0.30 + 0.24 * math.sin(index / 6.2) + 0.15 * math.sin(index / 2.3)
            points.append((x, chart_bottom - value * (chart_bottom - chart_top)))
        pen.draw.line(points, fill=t["accent"], width=2, joint="curve")
        caption = "最近 60 秒 · 每 1 秒采样"
    else:
        pen.text((merged[0] + 18, 186), "最近 24 小时", 11, t["sub"])
        pen.text((merged[0] + 18, 206), "6.2", 34, t["text"], bold=True)
        pen.text((merged[0] + 18 + pen.width("6.2", 34, True) + 6, 226), "GB 今日累计", 11, t["sub"])
        pen.text((merged[0] + 210, 222), "峰值 15:00 · 2.7 GB", 10, t["sub"])
        pen.text((merged[0] + 210, 240), "较昨日 +1.1 GB", 10, t["sub"])
        for hour in range(24):
            x = merged[0] + 20 + hour * 19
            height = max(8.0, 26 + 0.72 * (chart_bottom - chart_top) * (
                0.4 + 0.4 * math.sin(hour / 2.4) + 0.2 * math.cos(hour / 1.2)))
            pen.draw.rounded_rectangle((x, chart_bottom - height, x + 11, chart_bottom),
                                       radius=3, fill=t["muted"])
        caption = "按小时聚合 · 悬停看具体数值"

    pen.draw.line((merged[0] + 18, 552, merged[2] - 18, 552), fill=t["track"], width=1)
    pen.text((merged[0] + 18, 562), caption, 10, t["sub"])

    # top five
    rank = (merged[2] + 12, 170, W - 22, 596)
    pen.card(rank)
    pen.text((rank[0] + 18, 186), "今天谁在吃流量", 11, t["sub"])

    rows = [
        ("Doubao.exe", "mcs.doubao.com", 0.92, "2.4 GB", False),
        ("chrome.exe", "youtube.com", 0.52, "1.3 GB", True),
        ("Steam.exe", "steamcontent.com", 0.40, "1.0 GB", False),
        ("codex.exe", "ab.chatgpt.com", 0.18, "0.46 GB", True),
        ("Weixin.exe", "weixin.qq.com", 0.11, "0.27 GB", False),
    ]
    y = 216
    for name, host, share, value, proxied in rows:
        pen.text((rank[0] + 18, y), name, 11, t["text"], bold=True)
        pen.text((rank[2] - 18 - pen.width(value, 10), y + 1), value, 10, t["sub"])
        pen.text((rank[0] + 18, y + 16), host, 9, t["sub"])
        if proxied:
            pen.text((rank[2] - 18 - pen.width("代理", 9), y + 16), "代理", 9, t["accent"])
        bar_y = y + 30
        pen.draw.rounded_rectangle((rank[0] + 18, bar_y, rank[2] - 18, bar_y + 3), radius=2, fill=t["track"])
        pen.draw.rounded_rectangle(
            (rank[0] + 18, bar_y, rank[0] + 18 + int((rank[2] - rank[0] - 36) * share), bar_y + 3),
            radius=2, fill=t["accent"] if proxied else t["muted"])
        y += 58

    # expand link
    link = "查看完整排行"
    pen.draw.line((rank[0] + 18, 552, rank[2] - 18, 552), fill=t["track"], width=1)
    pen.text((rank[2] - 18 - pen.width(link, 10) - 14, 566), link, 10, t["accent"])
    pen.draw.polygon([(rank[2] - 24, 570), (rank[2] - 24, 576), (rank[2] - 19, 573)], fill=t["accent"])
    return image


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    jobs = [
        ("flat-dashboard-light.png", False, "live"),
        ("flat-dashboard-24h.png", False, "24h"),
        ("flat-dashboard-dark.png", True, "live"),
    ]
    for name, dark, view in jobs:
        dashboard(dark, view).save(OUT / name)
        print(OUT / name)


if __name__ == "__main__":
    main()
