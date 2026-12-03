"""Render app-shell mocks (sidebar + dashboard + settings), 4:3 at 960x720."""

import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W, H = 960, 720
RAIL = 132
OUT = Path(__file__).resolve().parent.parent / "docs"

LIGHT = dict(
    bg="#F5F5F7", rail="#ECECEF", card="#FFFFFF", text="#1D1D1F",
    sub="#86868B", line="#E5E5EA", accent="#2F6FEB", accent_soft="#E8EFFF",
    muted="#5E5CE6", track="#E8E8ED",
)
DARK = dict(
    bg="#1C1C1E", rail="#232326", card="#2C2C2E", text="#F5F5F7",
    sub="#98989F", line="#3A3A3C", accent="#0A84FF", accent_soft="#102A4C",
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
            fill=self.t["accent_soft"] if active else self.t["track"],
        )
        self.text((x + 9, y + 5), label, size,
                  self.t["accent"] if active else self.t["sub"])

    def pill_button(self, xy, label, primary=False):
        x, y = xy
        w = self.width(label, 11) + 26
        self.draw.rounded_rectangle(
            (x, y, x + w, y + 30), radius=8,
            fill=self.t["accent"] if primary else self.t["track"],
        )
        self.text((x + 13, y + 8), label, 11,
                  "#FFFFFF" if primary else self.t["text"])

    def toggle(self, xy, on: bool):
        x, y = xy
        fill = self.t["accent"] if on else self.t["track"]
        self.draw.rounded_rectangle((x, y, x + 34, y + 20), radius=10, fill=fill)
        knob_x = x + 16 if on else x + 2
        self.draw.ellipse((knob_x, y + 2, knob_x + 16, y + 18), fill="#FFFFFF")


def icon(kind: str, draw: ImageDraw.ImageDraw, x: int, y: int, colour: str) -> None:
    """Draw simple vector icons; system fonts lack reliable glyphs for these."""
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


def rail(pen: Pen, active: str, dark: bool) -> None:
    t = pen.t
    pen.draw.rectangle((0, 0, RAIL, H), fill=t["rail"])
    pen.draw.rounded_rectangle((18, 18, 46, 46), radius=9, fill=t["accent"])
    pen.text((26, 24), "Q", 14, "#FFFFFF", bold=True)
    pen.text((18, 58), "sentinel", 12, t["text"], bold=True)

    items = [("仪表盘", "grid"), ("记录", "list"), ("设置", "gear")]
    y = 100
    for label, kind in items:
        if label == active:
            pen.draw.rounded_rectangle((10, y - 6, RAIL - 10, y + 28), radius=9,
                                       fill=t["accent_soft"])
            colour = t["accent"]
        else:
            colour = t["sub"]
        icon(kind, pen.draw, 22, y + 2, colour)
        pen.text((44, y + 1), label, 12, colour, bold=(label == active))
        y += 44

    # bottom status
    pen.draw.rounded_rectangle((12, H - 52, RAIL - 12, H - 18), radius=9, fill=t["card"])
    pen.draw.ellipse((22, H - 42, 30, H - 34), fill="#30D158")
    pen.text((36, H - 43), "采集中", 10, t["sub"])


def title_bar(pen: Pen, title: str) -> None:
    t = pen.t
    pen.text((RAIL + 24, 22), title, 15, t["text"], bold=True)
    pen.draw.rounded_rectangle((W - 132, 16, W - 100, 44), radius=8, fill=t["card"])
    icon("refresh", pen.draw, W - 123, 23, t["sub"])
    pen.text((W - 78, 22), "—", 13, t["sub"])
    pen.text((W - 50, 20), "✕", 13, t["sub"])


def dashboard(dark: bool) -> Image.Image:
    t = DARK if dark else LIGHT
    image = Image.new("RGB", (W, H), t["bg"])
    pen = Pen(image, t)
    rail(pen, "仪表盘", dark)
    title_bar(pen, "仪表盘")

    x0 = RAIL + 24
    # KPI row
    kpis = [("本月已用", "42.6", "GB / 80 GB", "剩余 37.4 GB"),
            ("今日", "6.2", "GB", "比昨天 +1.1 GB"),
            ("其中代理", "1.9", "GB", "占今日 31%")]
    card_w = (W - x0 - 24 - 2 * 12) // 3
    for index, (label, value, unit, note) in enumerate(kpis):
        left = x0 + index * (card_w + 12)
        pen.card((left, 58, left + card_w, 182))
        pen.text((left + 16, 74), label, 11, t["sub"])
        pen.text((left + 16, 92), value, 34, t["text"], bold=True)
        pen.text((left + 16 + pen.width(value, 34, True) + 6, 110), unit, 12, t["sub"])
        pen.text((left + 16, 146), note, 10, t["sub"])
        if index == 0:
            pen.draw.rounded_rectangle((left + 16, 166, left + card_w - 16, 172), radius=3,
                                       fill=t["track"])
            pen.draw.rounded_rectangle((left + 16, 166, left + 16 + int((card_w - 32) * 0.53), 172),
                                       radius=3, fill=t["accent"])

    # live card
    live = (x0, 194, x0 + 470, 430)
    pen.card(live)
    pen.text((live[0] + 18, 210), "实时速率", 11, t["sub"])
    pen.text((live[0] + 18, 228), "3.8", 32, t["text"], bold=True)
    pen.text((live[0] + 18 + pen.width("3.8", 32, True) + 6, 246), "MB/s 下行", 11, t["sub"])
    pen.text((live[0] + 180, 244), "↑ 0.42 MB/s", 11, t["sub"])
    points = []
    for index in range(70):
        x = live[0] + 18 + index * ((live[2] - live[0] - 36) / 69)
        value = 0.34 + 0.24 * math.sin(index / 5.4) + 0.15 * math.sin(index / 2.1)
        points.append((x, 392 - value * 62))
    pen.draw.line(points, fill=t["accent"], width=2, joint="curve")
    pen.text((live[0] + 18, 400), "最近 60 秒", 10, t["sub"])

    # 24h chart
    chart = (x0, 442, x0 + 470, 700)
    pen.card(chart)
    pen.text((chart[0] + 18, 458), "最近 24 小时", 11, t["sub"])
    base = 668
    for hour in range(24):
        x = chart[0] + 20 + hour * 17
        height = 26 + 58 * (0.4 + 0.4 * math.sin(hour / 2.4) + 0.2 * math.cos(hour / 1.2))
        pen.draw.rounded_rectangle((x, base - height, x + 10, base), radius=3, fill=t["muted"])
    pen.text((chart[0] + 18, 676), "峰值 15:00 前后 · 2.7 GB", 10, t["sub"])

    # ranking
    rank = (x0 + 482, 194, W - 24, 700)
    pen.card(rank)
    pen.text((rank[0] + 18, 210), "今天谁在吃流量", 11, t["sub"])
    pen.text((rank[2] - 18 - pen.width("今日", 10), 210), "今日", 10, t["sub"])
    rows = [
        ("Doubao.exe", "mcs.doubao.com", 0.92, "2.4 GB", False),
        ("chrome.exe", "youtube.com", 0.52, "1.3 GB", True),
        ("Steam.exe", "steamcontent.com", 0.40, "1.0 GB", False),
        ("codex.exe", "ab.chatgpt.com", 0.18, "0.46 GB", True),
        ("Weixin.exe", "weixin.qq.com", 0.11, "0.27 GB", False),
        ("msedge.exe", "edge.microsoft.com", 0.08, "0.19 GB", False),
        ("aria2c.exe", "mirrors.ustc.edu.cn", 0.06, "0.15 GB", False),
        ("QQ.exe", "qq.com", 0.04, "0.10 GB", False),
    ]
    y = 238
    for name, host, share, value, proxied in rows:
        pen.text((rank[0] + 18, y), name, 11, t["text"], bold=True)
        pen.text((rank[2] - 18 - pen.width(value, 10), y + 1), value, 10, t["sub"])
        pen.text((rank[0] + 18, y + 16), host, 9, t["sub"])
        if proxied:
            pen.text((rank[2] - 18 - pen.width("代理", 9), y + 16), "代理", 9, t["accent"])
        bar_y = y + 30
        pen.draw.rounded_rectangle((rank[0] + 18, bar_y, rank[2] - 18, bar_y + 3), radius=2,
                                   fill=t["track"])
        pen.draw.rounded_rectangle(
            (rank[0] + 18, bar_y, rank[0] + 18 + int((rank[2] - rank[0] - 36) * share), bar_y + 3),
            radius=2, fill=t["accent"] if proxied else t["muted"])
        y += 56
    return image


def settings(dark: bool) -> Image.Image:
    t = DARK if dark else LIGHT
    image = Image.new("RGB", (W, H), t["bg"])
    pen = Pen(image, t)
    rail(pen, "设置", dark)
    title_bar(pen, "设置")

    x0 = RAIL + 24
    left_w = 470

    # 采集
    pen.card((x0, 58, x0 + left_w, 236))
    pen.text((x0 + 18, 74), "采集", 11, t["sub"], bold=True)
    pen.text((x0 + 18, 100), "内核控制口", 11, t["text"])
    pen.text((x0 + 230, 100), "127.0.0.1:39797", 11, t["sub"])
    pen.text((x0 + 18, 130), "采集间隔", 11, t["text"])
    pen.chip((x0 + 230, 124), "1 秒", active=True)
    pen.chip((x0 + 288, 124), "2 秒")
    pen.chip((x0 + 346, 124), "5 秒")
    pen.text((x0 + 18, 160), "采集器", 11, t["text"])
    pen.draw.ellipse((x0 + 232, 165, x0 + 240, 173), fill="#30D158")
    pen.text((x0 + 246, 162), "运行中 · 12 条连接", 10, t["sub"])
    pen.text((x0 + 18, 192), "自动探测端口", 11, t["text"])
    pen.toggle((x0 + 230, 189), True)

    # 额度
    pen.card((x0, 250, x0 + left_w, 428))
    pen.text((x0 + 18, 266), "额度", 11, t["sub"], bold=True)
    pen.text((x0 + 18, 292), "每月总量", 11, t["text"])
    pen.text((x0 + 230, 292), "80 GB", 11, t["sub"])
    pen.text((x0 + 18, 322), "计费周期从", 11, t["text"])
    pen.text((x0 + 230, 322), "每月 1 日", 11, t["sub"])
    pen.text((x0 + 18, 352), "本月已用", 11, t["text"])
    pen.text((x0 + 230, 352), "42.6 GB  (53%)", 11, t["sub"])
    pen.pill_button((x0 + 18, 382), "重置额度", primary=False)
    pen.pill_button((x0 + 122, 382), "导出 CSV", primary=False)

    # 外观
    pen.card((x0 + left_w + 24, 58, W - 24, 236))
    pen.text((x0 + left_w + 42, 74), "外观", 11, t["sub"], bold=True)
    pen.text((x0 + left_w + 42, 100), "主题", 11, t["text"])
    pen.chip((x0 + left_w + 130, 94), "跟随系统", active=True)
    pen.chip((x0 + left_w + 208, 94), "浅色")
    pen.chip((x0 + left_w + 266, 94), "深色")
    pen.text((x0 + left_w + 42, 132), "窗口置顶", 11, t["text"])
    pen.toggle((x0 + left_w + 130, 129), True)
    pen.text((x0 + left_w + 42, 164), "关闭窗口后继续采集", 11, t["text"])
    pen.toggle((x0 + left_w + 190, 161), True)
    pen.text((x0 + left_w + 42, 196), "开机自动启动", 11, t["text"])
    pen.toggle((x0 + left_w + 150, 193), True)

    # 数据
    pen.card((x0 + left_w + 24, 250, W - 24, 428))
    pen.text((x0 + left_w + 42, 266), "数据", 11, t["sub"], bold=True)
    pen.text((x0 + left_w + 42, 292), "数据库", 11, t["text"])
    pen.text((x0 + left_w + 130, 292), "sentinel.db · 2.1 MB", 10, t["sub"])
    pen.text((x0 + left_w + 42, 322), "保留明细", 11, t["text"])
    pen.text((x0 + left_w + 130, 322), "365 天", 11, t["sub"])
    pen.pill_button((x0 + left_w + 42, 382), "打开数据目录", primary=False)
    pen.pill_button((x0 + left_w + 160, 382), "清空数据", primary=False)

    # about
    pen.card((x0, 442, W - 24, 700))
    pen.text((x0 + 18, 458), "关于", 11, t["sub"], bold=True)
    pen.text((x0 + 18, 486), "sentinel", 13, t["text"], bold=True)
    pen.text((x0 + 18, 508), "v0.1.0 · MIT License", 10, t["sub"])
    pen.text((x0 + 18, 532),
             "读取 Clash / mihomo 兼容内核的控制口，按进程与域名记录流量，", 10, t["sub"])
    pen.text((x0 + 18, 548),
             "回答「这个月的额度被谁吃掉了」。仅支持提供本地 API 的客户端。", 10, t["sub"])
    pen.pill_button((x0 + 18, 578), "打开项目主页", primary=False)
    pen.pill_button((x0 + 132, 578), "检查更新", primary=False)
    return image


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for name, dark in (("app-dashboard-light.png", False), ("app-dashboard-dark.png", True)):
        dashboard(dark).save(OUT / name)
        print(OUT / name)
    for name, dark in (("app-settings-light.png", False),):
        settings(dark).save(OUT / name)
        print(OUT / name)


if __name__ == "__main__":
    main()
