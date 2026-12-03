"""Render 4:3 landscape dashboard mocks as PNG for review before coding."""

import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W, H = 960, 720
OUT = Path(__file__).resolve().parent.parent / "docs"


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


def draw_mock(dark: bool) -> Image.Image:
    if dark:
        bg, card, text, sub = "#1C1C1E", "#2C2C2E", "#F5F5F7", "#98989F"
        accent, track, muted = "#0A84FF", "#3A3A3C", "#8E8E93"
    else:
        bg, card, text, sub = "#F2F2F5", "#FFFFFF", "#1D1D1F", "#86868B"
        accent, track, muted = "#2F6FEB", "#E8E8ED", "#5E5CE6"

    image = Image.new("RGB", (W, H), bg)
    draw = ImageDraw.Draw(image)

    def width(value: str, size: int, bold: bool = False) -> float:
        return draw.textlength(value, font=font(size, bold))

    def card_box(box, radius=18):
        draw.rounded_rectangle(box, radius=radius, fill=card)

    # --- header -------------------------------------------------------
    draw.text((28, 22), "sentinel", font=font(19, True), fill=text)
    draw.text((150, 28), "本月额度监控", font=font(12), fill=sub)
    draw.ellipse((W - 140, 28, W - 130, 38), fill="#30D158")
    draw.text((W - 122, 26), "采集中 · 12 条连接", font=font(12), fill=sub)

    # --- KPI row ------------------------------------------------------
    kpi_y0, kpi_y1 = 62, 196
    cards = [(20, 330), (340, 640), (650, 940)]
    labels = ["本月已用", "今日", "其中代理"]
    values = ["42.6", "6.2", "1.9"]
    units = ["GB / 80 GB", "GB", "GB"]
    notes = ["剩余 37.4 GB", "比昨天 +1.1 GB", "占今日 31%"]

    for (x0, x1), label, value, unit, note in zip(cards, labels, values, units, notes):
        card_box((x0, kpi_y0, x1, kpi_y1))
        draw.text((x0 + 20, kpi_y0 + 16), label, font=font(12), fill=sub)
        draw.text((x0 + 20, kpi_y0 + 40), value, font=font(44, True), fill=text)
        draw.text((x0 + 20 + width(value, 44, True) + 8, kpi_y0 + 62), unit,
                  font=font(13), fill=sub)
        draw.text((x0 + 20, kpi_y0 + 98), note, font=font(11), fill=sub)

    # quota bar inside first card
    left, right = 40, 310
    draw.rounded_rectangle((left, kpi_y1 - 16, right, kpi_y1 - 8), radius=4, fill=track)
    draw.rounded_rectangle((left, kpi_y1 - 16, left + int((right - left) * 0.53), kpi_y1 - 8),
                           radius=4, fill=accent)

    # --- live card ----------------------------------------------------
    card_box((20, 210, 560, 470))
    draw.text((44, 228), "实时速率", font=font(12), fill=sub)
    draw.text((44, 250), "3.8", font=font(40, True), fill=text)
    draw.text((44 + width("3.8", 40, True) + 8, 272), "MB/s 下行", font=font(12), fill=sub)
    draw.text((230, 268), "↑ 0.42 MB/s 上行", font=font(12), fill=sub)

    points = []
    for index in range(80):
        x = 44 + index * ((536 - 44) / 79)
        value = 0.34 + 0.24 * math.sin(index / 6.0) + 0.16 * math.sin(index / 2.4)
        points.append((x, 424 - value * 74))
    draw.line(points, fill=accent, width=2, joint="curve")
    draw.line((44, 436, 536, 436), fill=track, width=1)
    draw.text((44, 444), "最近 60 秒", font=font(11), fill=sub)

    # --- 24h curve card -----------------------------------------------
    card_box((20, 484, 560, 700))
    draw.text((44, 500), "最近 24 小时", font=font(12), fill=sub)
    bars = []
    for index in range(24):
        x = 44 + index * 20
        height = 30 + 60 * (0.4 + 0.4 * math.sin(index / 2.6) + 0.2 * math.cos(index / 1.3))
        bars.append((x, height))
    base = 660
    for x, height in bars:
        draw.rounded_rectangle((x, base - height, x + 12, base), radius=3, fill=muted)
    draw.text((44, 672), "峰值出现在 15:00 前后 · 2.7 GB", font=font(10), fill=sub)

    # --- top spenders --------------------------------------------------
    card_box((572, 210, 940, 700))
    draw.text((596, 228), "今天谁在吃流量", font=font(12), fill=sub)
    draw.text((900 - width("今日", 10), 228), "今日", font=font(10), fill=sub)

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
    y = 256
    for name, host, share, value, proxied in rows:
        draw.text((596, y), name, font=font(12, True), fill=text)
        draw.text((900 - width(value, 11), y + 1), value, font=font(11), fill=sub)
        draw.text((596, y + 18), host, font=font(10), fill=sub)
        if proxied:
            draw.text((848, y + 18), "代理", font=font(9), fill=accent)
        bar_y = y + 34
        draw.rounded_rectangle((596, bar_y, 900, bar_y + 4), radius=2, fill=track)
        draw.rounded_rectangle((596, bar_y, 596 + int(304 * share), bar_y + 4), radius=2,
                               fill=accent if proxied else muted)
        y += 54

    return image


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for name, dark in (("mock-light-4x3.png", False), ("mock-dark-4x3.png", True)):
        draw_mock(dark).save(OUT / name)
        print(OUT / name)


if __name__ == "__main__":
    main()
