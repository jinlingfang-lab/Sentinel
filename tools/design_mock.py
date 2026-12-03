"""Render UI design mocks as PNG so the layout can be reviewed before coding it."""

import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W, H = 380, 700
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

    def text_width(value: str, size: int, bold: bool = False) -> float:
        return draw.textlength(value, font=font(size, bold))

    # --- header -------------------------------------------------------
    draw.text((22, 20), "sentinel", font=font(17, True), fill=text)
    draw.ellipse((268, 25, 278, 35), fill="#30D158")
    draw.text((284, 23), "采集中 · 12 条", font=font(11), fill=sub)

    # --- month card ---------------------------------------------------
    draw.rounded_rectangle((16, 52, W - 16, 176), radius=16, fill=card)
    draw.text((34, 66), "本月已用", font=font(11), fill=sub)
    draw.text((34, 84), "42.6", font=font(38, True), fill=text)
    draw.text((34 + text_width("42.6", 38, True) + 6, 104), "GB", font=font(14), fill=sub)

    right_label = "/ 80 GB"
    draw.text((W - 34 - text_width(right_label, 13), 92), right_label, font=font(13), fill=sub)
    remain = "剩余 37.4 GB"
    draw.text((W - 34 - text_width(remain, 11), 114), remain, font=font(11), fill=sub)

    left, right, top, bottom = 34, W - 34, 146, 154
    draw.rounded_rectangle((left, top, right, bottom), radius=4, fill=track)
    draw.rounded_rectangle(
        (left, top, left + int((right - left) * 0.53), bottom), radius=4, fill=accent
    )
    draw.text((left, 162), "53%", font=font(10), fill=sub)

    # --- live card ----------------------------------------------------
    draw.rounded_rectangle((16, 190, W - 16, 348), radius=16, fill=card)
    draw.text((34, 204), "实时速率", font=font(11), fill=sub)
    draw.text((34, 222), "3.8", font=font(30, True), fill=text)
    draw.text((34 + text_width("3.8", 30, True) + 6, 240), "MB/s", font=font(11), fill=sub)
    draw.text((150, 232), "↑ 0.4 MB/s", font=font(12), fill=sub)

    points = []
    for index in range(46):
        x = 34 + index * ((W - 68) / 45)
        value = 0.35 + 0.25 * math.sin(index / 4.2) + 0.18 * math.sin(index / 1.7)
        points.append((x, 318 - value * 46))
    draw.line(points, fill=accent, width=2, joint="curve")
    draw.text((34, 322), "最近 60 秒", font=font(10), fill=sub)

    # --- top spenders --------------------------------------------------
    draw.rounded_rectangle((16, 362, W - 16, 636), radius=16, fill=card)
    draw.text((34, 376), "今天谁在吃流量", font=font(11), fill=sub)
    rows = [
        ("Doubao.exe", "mcs.doubao.com", 0.62, "2.4 GB", False),
        ("chrome.exe", "youtube.com", 0.34, "1.3 GB", True),
        ("Steam.exe", "steamcontent.com", 0.27, "1.0 GB", False),
        ("codex.exe", "ab.chatgpt.com", 0.12, "0.46 GB", True),
        ("Weixin.exe", "weixin.qq.com", 0.07, "0.27 GB", False),
    ]
    y = 400
    for name, host, share, value, proxied in rows:
        draw.text((34, y), name, font=font(12, True), fill=text)
        draw.text(
            (W - 34 - text_width(value, 11), y + 1), value, font=font(11), fill=sub
        )
        draw.text((34, y + 17), host, font=font(10), fill=sub)
        if proxied:
            label = "代理"
            draw.text(
                (W - 34 - text_width(label, 9), y + 17), label, font=font(9), fill=accent
            )
        bar_y = y + 33
        draw.rounded_rectangle((34, bar_y, W - 34, bar_y + 4), radius=2, fill=track)
        draw.rounded_rectangle(
            (34, bar_y, 34 + int((W - 68) * share), bar_y + 4),
            radius=2,
            fill=accent if proxied else muted,
        )
        y += 46

    # --- footer --------------------------------------------------------
    draw.line((16, 648, W - 16, 648), fill=track, width=1)
    draw.text((22, 660), "今日 6.2 GB", font=font(11), fill=sub)
    draw.text((132, 660), "其中代理 1.9 GB", font=font(11), fill=sub)
    draw.text((W - 22 - text_width("后台运行中", 11), 660), "后台运行中", font=font(11), fill=accent)
    return image


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for name, dark in (("mock-light.png", False), ("mock-dark.png", True)):
        draw_mock(dark).save(OUT / name)
        print(OUT / name)


if __name__ == "__main__":
    main()
