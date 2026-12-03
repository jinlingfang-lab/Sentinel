"""Mock for the records (history) page: filters above, sortable table below."""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W, H = 1080, 620
RAIL = 128
OUT = Path(__file__).resolve().parent.parent / "docs"

LIGHT = dict(bg="#F5F5F7", rail="#ECECEF", card="#FFFFFF", text="#1D1D1F",
             sub="#86868B", accent="#2F6FEB", accent_soft="#E8EFFF",
             muted="#5E5CE6", track="#E8E8ED")


def font(size: int, bold: bool = False):
    for candidate in ("C:/Windows/Fonts/msyhbd.ttc" if bold else "C:/Windows/Fonts/msyh.ttc",
                      "C:/Windows/Fonts/seguisb.ttf" if bold else "C:/Windows/Fonts/segoeui.ttf"):
        try:
            return ImageFont.truetype(candidate, size)
        except OSError:
            continue
    return ImageFont.load_default()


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


def main() -> None:
    t = LIGHT
    image = Image.new("RGB", (W, H), t["bg"])
    draw = ImageDraw.Draw(image)

    def text(xy, value, size, colour=None, bold=False):
        draw.text(xy, value, font=font(size, bold), fill=colour or t["text"])

    def width(value, size, bold=False):
        return draw.textlength(value, font=font(size, bold))

    # rail
    draw.rectangle((0, 0, RAIL, H), fill=t["rail"])
    draw.rounded_rectangle((18, 16, 46, 44), radius=9, fill=t["accent"])
    text((26, 22), "Q", 14, "#FFFFFF", bold=True)
    text((18, 54), "sentinel", 12, t["text"], bold=True)
    y = 96
    for label, kind in (("仪表盘", "grid"), ("记录", "list"), ("设置", "gear")):
        colour = t["accent"] if label == "记录" else t["sub"]
        if label == "记录":
            draw.rounded_rectangle((8, y - 6, RAIL - 8, y + 26), radius=9, fill=t["accent_soft"])
        icon(kind, draw, 20, y, colour)
        text((42, y - 1), label, 12, colour, bold=(label == "记录"))
        y += 40
    draw.rounded_rectangle((10, H - 48, RAIL - 10, H - 16), radius=9, fill=t["card"])
    draw.ellipse((20, H - 38, 28, H - 30), fill="#30D158")
    text((34, H - 39), "采集中", 10, t["sub"])

    # header
    text((RAIL + 22, 18), "记录", 15, t["text"], bold=True)
    draw.rounded_rectangle((W - 126, 12, W - 96, 38), radius=8, fill=t["card"])
    icon("refresh", draw, W - 118, 18, t["sub"])
    text((W - 76, 16), "—", 13, t["sub"])
    text((W - 48, 14), "✕", 13, t["sub"])

    x0 = RAIL + 22
    # filter bar
    draw.rounded_rectangle((x0, 52, W - 22, 100), radius=14, fill=t["card"])
    segments = ["今日", "本周", "本月", "自定义"]
    cursor = x0 + 14
    for index, label in enumerate(segments):
        w = width(label, 10) + 26
        if index == 2:
            draw.rounded_rectangle((cursor, 60, cursor + w, 92), radius=9, fill=t["accent"])
            text((cursor + 13, 71), label, 10, "#FFFFFF", bold=True)
        else:
            text((cursor + 13, 71), label, 10, t["sub"])
        cursor += w + 4

    # dimension chips
    cursor = x0 + 276
    text((cursor, 71), "维度", 10, t["sub"])
    cursor += 34
    for label, active in (("进程", True), ("域名", False)):
        w = width(label, 10) + 22
        draw.rounded_rectangle((cursor, 62, cursor + w, 88), radius=13,
                               fill=t["accent_soft"] if active else t["track"])
        text((cursor + 11, 70), label, 10, t["accent"] if active else t["sub"])
        cursor += w + 6

    # proxied toggle
    text((cursor + 14, 70), "只看代理", 10, t["text"])
    draw.rounded_rectangle((cursor + 78, 66, cursor + 112, 86), radius=10, fill=t["track"])
    draw.ellipse((cursor + 80, 68, cursor + 96, 84), fill="#FFFFFF")

    # export button
    label = "导出 CSV"
    w = width(label, 10) + 26
    draw.rounded_rectangle((W - 22 - 14 - w, 62, W - 22 - 14, 90), radius=9, fill=t["track"])
    text((W - 22 - 14 - w + 13, 70), label, 10, t["text"])

    # summary strip
    text((x0, 112), "总计 6.2 GB", 11, t["text"], bold=True)
    text((x0 + 110, 112), "其中代理 1.9 GB", 11, t["sub"])
    text((x0 + 250, 112), "记录 12 天", 11, t["sub"])
    text((W - 22 - width("单位：GB · 数据保留 365 天", 10), 112),
         "单位：GB · 数据保留 365 天", 10, t["sub"])

    # table
    draw.rounded_rectangle((x0, 136, W - 22, 596), radius=14, fill=t["card"])
    columns = [("名称", x0 + 18), ("出口", x0 + 300), ("用量", x0 + 420), ("占比", x0 + 520), ("最近活动", x0 + 700)]
    for label, x in columns:
        text((x, 152), label, 10, t["sub"])

    rows = [
        ("Doubao.exe", "mcs.doubao.com", "DIRECT", "2.4 GB", 0.92, "2 分钟前"),
        ("chrome.exe", "youtube.com", "代理", "1.3 GB", 0.52, "8 分钟前"),
        ("Steam.exe", "steamcontent.com", "DIRECT", "1.0 GB", 0.40, "27 分钟前"),
        ("codex.exe", "ab.chatgpt.com", "代理", "0.46 GB", 0.18, "1 小时前"),
        ("Weixin.exe", "weixin.qq.com", "DIRECT", "0.27 GB", 0.11, "1 小时前"),
        ("msedge.exe", "edge.microsoft.com", "DIRECT", "0.19 GB", 0.08, "2 小时前"),
        ("aria2c.exe", "mirrors.ustc.edu.cn", "DIRECT", "0.15 GB", 0.06, "今天 09:12"),
    ]
    y = 176
    for name, host, chain, size, share, when in rows:
        text((x0 + 18, y), name, 11, t["text"], bold=True)
        text((x0 + 18, y + 16), host, 9, t["sub"])
        proxied = chain == "代理"
        if proxied:
            w = width(chain, 9) + 16
            draw.rounded_rectangle((x0 + 300, y + 2, x0 + 300 + w, y + 20), radius=9, fill=t["accent_soft"])
            text((x0 + 308, y + 6), chain, 9, t["accent"])
        else:
            text((x0 + 300, y + 6), chain, 9, t["sub"])
        text((x0 + 420, y + 3), size, 11, t["text"])
        draw.rounded_rectangle((x0 + 520, y + 8, x0 + 680, y + 13), radius=3, fill=t["track"])
        draw.rounded_rectangle((x0 + 520, y + 8, x0 + 520 + int(160 * share), y + 13), radius=3,
                               fill=t["accent"] if proxied else t["muted"])
        text((x0 + 700, y + 3), when, 10, t["sub"])
        draw.line((x0 + 18, y + 36, W - 40, y + 36), fill=t["track"], width=1)
        y += 58

    text((x0 + 18, 566), "点某一行展开它连过的域名 · 按列头可排序", 10, t["sub"])
    image.save(OUT / "records-light.png")
    print(OUT / "records-light.png")


if __name__ == "__main__":
    main()
