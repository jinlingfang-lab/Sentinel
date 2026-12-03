"""Final design mocks for sentinel: dashboard (live / 24h), records, settings."""

import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W, H = 1080, 620
RAIL = 128
X0 = 150
XR = W - 22
OUT = Path(__file__).resolve().parent.parent / "docs"

T = dict(bg="#F5F5F7", rail="#ECECEF", card="#FFFFFF", text="#1D1D1F",
         sub="#86868B", faint="#A1A1A6", accent="#2F6FEB", accent_soft="#E8EFFF",
         direct="#8E8E93", track="#E8E8ED", danger="#D9534F", ok="#30D158")


def font(size: int, bold: bool = False):
    for candidate in ("C:/Windows/Fonts/msyhbd.ttc" if bold else "C:/Windows/Fonts/msyh.ttc",
                      "C:/Windows/Fonts/seguisb.ttf" if bold else "C:/Windows/Fonts/segoeui.ttf"):
        try:
            return ImageFont.truetype(candidate, size)
        except OSError:
            continue
    return ImageFont.load_default()


class Pen:
    def __init__(self):
        self.image = Image.new("RGB", (W, H), T["bg"])
        self.d = ImageDraw.Draw(self.image)

    def text(self, xy, value, size, colour=None, bold=False):
        self.d.text(xy, value, font=font(size, bold), fill=colour or T["text"])

    def right(self, x, y, value, size, colour=None, bold=False):
        self.text((x - self.w(value, size, bold), y), value, size, colour, bold)

    def w(self, value, size, bold=False):
        return self.d.textlength(value, font=font(size, bold))

    def card(self, box, radius=14):
        self.d.rounded_rectangle(box, radius=radius, fill=T["card"])

    def bar(self, box, share, colour, radius=3):
        x0, y0, x1, y1 = box
        self.d.rounded_rectangle(box, radius=radius, fill=T["track"])
        if share > 0:
            self.d.rounded_rectangle((x0, y0, x0 + max(2, int((x1 - x0) * share)), y1),
                                     radius=radius, fill=colour)


P = None


def icon(kind, x, y, colour):
    d = P.d
    if kind == "grid":
        for dx, dy in ((0, 0), (8, 0), (0, 8), (8, 8)):
            d.rounded_rectangle((x + dx, y + dy, x + dx + 6, y + dy + 6), radius=2, fill=colour)
    elif kind == "list":
        for o in (0, 5, 10):
            d.rounded_rectangle((x, y + o, x + 14, y + o + 2), radius=1, fill=colour)
    elif kind == "gear":
        d.ellipse((x + 2, y + 2, x + 12, y + 12), outline=colour, width=2)
        d.ellipse((x + 6, y + 6, x + 8, y + 8), fill=colour)
    elif kind == "max":
        d.rounded_rectangle((x, y, x + 10, y + 10), radius=2, outline=colour, width=1)
    elif kind == "arrow":
        d.line((x, y + 5, x + 12, y + 5), fill=colour, width=1)
        d.polygon([(x + 12, y + 1), (x + 12, y + 9), (x + 17, y + 5)], fill=colour)


def chrome(active: str, title: str, subtitle: str = "", status: str = "") -> None:
    d = P.d
    d.rectangle((0, 0, RAIL, H), fill=T["rail"])
    d.rounded_rectangle((18, 16, 46, 44), radius=9, fill=T["accent"])
    P.text((26, 22), "Q", 14, "#FFFFFF", bold=True)
    P.text((18, 54), "sentinel", 13, T["text"], bold=True)

    y = 96
    for label, kind in (("仪表盘", "grid"), ("记录", "list"), ("设置", "gear")):
        colour = T["accent"] if label == active else T["sub"]
        if label == active:
            d.rounded_rectangle((8, y - 6, RAIL - 8, y + 26), radius=9, fill=T["accent_soft"])
        icon(kind, 20, y, colour)
        P.text((42, y - 1), label, 12, colour, bold=(label == active))
        y += 40

    # status row aligned with rail padding
    d.line((16, H - 44, RAIL - 16, H - 44), fill=T["track"], width=1)
    d.ellipse((16, H - 32, 23, H - 25), fill=T["ok"])
    P.text((29, H - 33), "运行中 · 12 连接 · 1s", 9, T["sub"])

    P.text((X0, 14), title, 22, T["text"], bold=True)
    if subtitle:
        P.text((X0 + P.w(title, 22, True) + 12, 22), subtitle, 10, T["faint"])

    if status:
        P.right(XR - 74, 22, status, 10, T["sub"])
    for offset, kind in ((56, "max"), (30, None), (8, "close")):
        pass
    d.rounded_rectangle((XR - 62, 14, XR - 44, 32), radius=5, outline=T["track"], width=1)
    icon("max", XR - 58, 19, T["sub"])
    P.text((XR - 32, 13), "—", 12, T["sub"])
    P.text((XR - 14, 11), "✕", 12, T["sub"])


def summary_strip() -> None:
    P.card((X0, 52, XR, 118))
    # month quota
    P.text((X0 + 18, 64), "本月", 10, T["sub"])
    P.text((X0 + 18, 80), "42.6", 20, T["text"], bold=True)
    P.text((X0 + 18 + P.w("42.6", 20, True) + 4, 88), "/ 80 GB", 10, T["sub"])
    P.bar((X0 + 130, 88, X0 + 300, 93), 0.53, T["accent"])
    P.text((X0 + 130, 98), "剩余 37.4 GB", 9, T["faint"])

    # today stacked
    P.text((X0 + 330, 64), "今日", 10, T["sub"])
    P.text((X0 + 330, 80), "6.2", 20, T["text"], bold=True)
    P.text((X0 + 330 + P.w("6.2", 20, True) + 4, 88), "GB", 10, T["sub"])
    total_bar = (X0 + 400, 88, X0 + 610, 93)
    P.d.rounded_rectangle(total_bar, radius=3, fill=T["track"])
    P.d.rounded_rectangle((total_bar[0], 88, total_bar[0] + int(210 * 0.31), 93), radius=3, fill=T["accent"])
    P.d.rounded_rectangle((total_bar[0] + int(210 * 0.31), 88, total_bar[2], 93), radius=3, fill=T["direct"])
    P.text((X0 + 400, 98), "代理 1.9 GB", 9, T["accent"])
    P.text((X0 + 470, 98), "直连 4.3 GB", 9, T["direct"])

    # right summary
    P.right(XR - 18, 64, "本月额度 53%", 10, T["sub"])
    P.right(XR - 18, 84, "峰值 15:00 · 2.7 GB", 10, T["faint"])


def chart_card(view: str) -> None:
    box = (X0, 130, 690, 596)
    P.card(box)
    P.text((X0 + 18, 144), "实时速率" if view == "live" else "最近 24 小时", 11, T["sub"])
    # segmented
    labels = ["实时", "24 小时"]
    widths = [P.w(l, 10) + 20 for l in labels]
    sx, sy = 690 - 18 - sum(widths) - 6, 140
    P.d.rounded_rectangle((sx, sy, sx + sum(widths) + 6, sy + 26), radius=13, fill=T["track"])
    cursor = sx + 3
    for index, (label, w) in enumerate(zip(labels, widths)):
        active = (index == 0) == (view == "live")
        if active:
            P.d.rounded_rectangle((cursor, sy + 3, cursor + w, sy + 23), radius=10, fill=T["card"])
        P.text((cursor + 10, sy + 7), label, 10, T["text"] if active else T["sub"], bold=active)
        cursor += w

    top, bottom = 232, 536
    if view == "live":
        P.text((X0 + 18, 172), "3.8", 30, T["text"], bold=True)
        P.text((X0 + 18 + P.w("3.8", 30, True) + 6, 188), "MB/s", 10, T["sub"])
        P.text((X0 + 18, 206), "下行", 9, T["accent"])
        P.text((X0 + 120, 172), "2.3", 18, T["text"], bold=True)
        P.text((X0 + 120 + P.w("2.3", 18, True) + 4, 180), "MB/s", 9, T["sub"])
        P.text((X0 + 120, 198), "上行", 9, T["direct"])

        # grid + axis labels
        for value in (0, 2, 4, 6, 8):
            y = bottom - (value / 8) * (bottom - top)
            P.d.line((X0 + 60, y, 690 - 18, y), fill=T["track"] if value else "#DDDDE2", width=1)
            P.right(X0 + 52, y - 6, f"{value}", 9, T["faint"])

        down, up = [], []
        for i in range(90):
            x = X0 + 60 + i * ((690 - 18 - X0 - 60) / 89)
            dv = 2.4 + 2.2 * math.sin(i / 7.0) + 1.1 * math.sin(i / 2.1) + 0.6 * math.cos(i / 1.3)
            uv = 0.5 + 0.6 * math.sin(i / 9.0) + 0.3 * math.cos(i / 2.6)
            down.append((x, bottom - max(0, min(dv, 8)) / 8 * (bottom - top)))
            up.append((x, bottom - max(0, min(uv, 8)) / 8 * (bottom - top)))

        # area fill for down
        poly = [(X0 + 60, bottom)] + down + [(690 - 18, bottom)]
        P.d.polygon(poly, fill="#DCE8FF")
        P.d.line(down, fill=T["accent"], width=2)
        P.d.line(up, fill=T["direct"], width=1)
        # current marker
        cx, cy = down[-1]
        P.d.ellipse((cx - 4, cy - 4, cx + 4, cy + 4), fill=T["card"], outline=T["accent"], width=2)
        P.text((X0 + 18, 552), "最近 60 秒 · 每 1 秒采样 · 无插值", 9, T["faint"])
        P.right(690 - 18, 552, "单位 MB/s · 下行 ─  上行 ─", 9, T["faint"])
    else:
        P.text((X0 + 18, 172), "6.2", 30, T["text"], bold=True)
        P.text((X0 + 18 + P.w("6.2", 30, True) + 6, 188), "GB", 10, T["sub"])
        P.text((X0 + 120, 178), "峰值 15:00 · 2.7 GB", 10, T["sub"])
        for value in (0, 2, 4, 6):
            y = bottom - (value / 6) * (bottom - top)
            P.d.line((X0 + 60, y, 690 - 18, y), fill=T["track"], width=1)
            P.right(X0 + 52, y - 6, f"{value}", 9, T["faint"])
        for hour in range(24):
            x = X0 + 64 + hour * ((690 - 18 - X0 - 76) / 24)
            height = max(4, (0.9 + 0.85 * abs(math.sin(hour / 2.6))) / 6 * (bottom - top) * 0.85)
            P.d.rounded_rectangle((x, bottom - height, x + 12, bottom), radius=3, fill=T["accent"])
        P.text((X0 + 18, 552), "按小时聚合 · 悬停显示具体数值", 9, T["faint"])


def top5_card() -> None:
    box = (702, 130, XR, 440)
    P.card(box)
    P.text((box[0] + 16, 144), "今天谁在吃流量", 11, T["sub"])
    label = "全部"
    P.right(box[2] - 16, 144, label, 10, T["accent"])
    icon("arrow", box[2] - 16 - P.w(label, 10) - 22, 146, T["accent"])

    rows = [("Doubao.exe", "mcs.doubao.com", "2.4 GB", 0.39, False),
            ("chrome.exe", "youtube.com", "1.3 GB", 0.21, True),
            ("Steam.exe", "steamcontent.com", "1.0 GB", 0.16, False),
            ("codex.exe", "ab.chatgpt.com", "460 MB", 0.07, True),
            ("Weixin.exe", "weixin.qq.com", "270 MB", 0.04, False)]
    y = 172
    for name, host, size, share, proxied in rows:
        P.text((box[0] + 16, y), name, 13, T["text"], bold=True)
        P.right(box[2] - 16, y + 2, size, 10, T["sub"])
        P.text((box[0] + 16, y + 19), host, 11, "#6B6B70")
        P.right(box[2] - 16, y + 19, f"{int(share * 100)}%", 10, T["faint"])
        P.bar((box[0] + 16, y + 34, box[2] - 16, y + 38), share,
              T["accent"] if proxied else T["direct"])
        y += 52


def legend_card() -> None:
    box = (702, 452, XR, 596)
    P.card(box)
    P.text((box[0] + 16, 466), "出口分布", 11, T["sub"])
    P.right(box[2] - 16, 466, "今日 6.2 GB", 10, T["faint"])
    P.bar((box[0] + 16, 492, box[2] - 16, 502), 0.31, T["accent"])
    P.text((box[0] + 16, 510), "代理", 9, T["accent"])
    P.right(box[0] + 150, 510, "1.9 GB · 31%", 9, T["sub"])
    P.text((box[0] + 16, 534), "直连", 9, T["direct"])
    P.right(box[0] + 150, 534, "4.3 GB · 69%", 9, T["sub"])
    P.text((box[0] + 16, 566), "颜色即语义：蓝=走代理，灰=直连", 9, T["faint"])


def dashboard(view: str = "live") -> Image.Image:
    global P
    P = Pen()
    chrome("仪表盘", "仪表盘", "0.4 秒前更新", "mihomo · 规则模式 · 香港01 · 62ms")
    summary_strip()
    chart_card(view)
    top5_card()
    legend_card()
    return P.image


def records() -> Image.Image:
    global P
    P = Pen()
    chrome("记录", "记录", "数据覆盖 12 天", "mihomo · 规则模式")

    # three separated control groups
    P.d.rounded_rectangle((X0, 52, X0 + 300, 92), radius=12, fill=T["card"])
    cursor = X0 + 10
    for label in ("今日", "本周", "本月", "自定义"):
        w = P.w(label, 10) + 22
        if label == "本月":
            P.d.rounded_rectangle((cursor, 58, cursor + w, 86), radius=9, fill=T["accent"])
            P.text((cursor + 11, 68), label, 10, "#FFFFFF", bold=True)
        else:
            P.text((cursor + 11, 68), label, 10, T["sub"])
        cursor += w

    P.d.rounded_rectangle((X0 + 312, 52, X0 + 470, 92), radius=12, fill=T["card"])
    cursor = X0 + 322
    for label, active in (("进程", True), ("域名", False)):
        w = P.w(label, 10) + 22
        if active:
            P.d.rounded_rectangle((cursor, 58, cursor + w, 86), radius=9, fill=T["accent"])
            P.text((cursor + 11, 68), label, 10, "#FFFFFF", bold=True)
        else:
            P.text((cursor + 11, 68), label, 10, T["sub"])
        cursor += w + 4

    # filter chips (multi-select semantics)
    cursor = X0 + 484
    P.text((cursor, 68), "筛选", 10, T["sub"])
    cursor += 36
    for label, active in (("代理", False), ("直连", False), ("拒绝", False)):
        w = P.w(label, 10) + 24
        P.d.rounded_rectangle((cursor, 58, cursor + w, 86), radius=14,
                              fill=T["accent_soft"] if active else T["track"])
        P.text((cursor + 12, 68), label, 10, T["accent"] if active else T["sub"])
        cursor += w + 6

    label = "导出 CSV"
    w = P.w(label, 10) + 26
    P.d.rounded_rectangle((XR - w, 58, XR, 86), radius=9, fill=T["track"])
    P.text((XR - w + 13, 68), label, 10, T["text"])

    # summary
    P.text((X0, 106), "总计 6.2 GB", 11, T["text"], bold=True)
    P.text((X0 + 100, 106), "代理 1.9 GB · 直连 4.3 GB", 10, T["sub"])
    P.right(XR, 106, "单位自动 · 保留 365 天", 9, T["faint"])

    # table
    P.card((X0, 128, XR, 596))
    columns = [("名称", X0 + 16), ("出口", X0 + 320), ("用量", X0 + 430),
               ("占比", X0 + 520), ("最近活动", X0 + 760)]
    for label, x in columns:
        P.text((x, 142), label, 9, T["sub"])
        if label in ("用量", "占比", "最近活动"):
            P.d.polygon([(x + P.w(label, 9) + 4, 144), (x + P.w(label, 9) + 9, 144),
                         (x + P.w(label, 9) + 6.5, 150)], fill=T["faint"])

    rows = [("Doubao.exe", "mcs.doubao.com", "DIRECT", "GEOIP:CN", "2.4 GB", 0.39, "2 分钟前", False),
            ("chrome.exe", "youtube.com", "香港01", "GEOSITE:youtube", "1.3 GB", 0.21, "8 分钟前", True),
            ("Steam.exe", "steamcontent.com", "DIRECT", "DOMAIN-SUFFIX", "1.0 GB", 0.16, "27 分钟前", False),
            ("codex.exe", "ab.chatgpt.com", "台湾专线", "GEOSITE:openai", "460 MB", 0.07, "1 小时前", True),
            ("Weixin.exe", "weixin.qq.com", "DIRECT", "DOMAIN-SUFFIX", "270 MB", 0.04, "1 小时前", False),
            ("msedge.exe", "edge.microsoft.com", "DIRECT", "DOMAIN-SUFFIX", "190 MB", 0.03, "2 小时前", False),
            ("aria2c.exe", "mirrors.ustc.edu.cn", "DIRECT", "GEOIP:CN", "150 MB", 0.02, "今天 09:12", False),
            ("QQ.exe", "qq.com", "DIRECT", "DOMAIN-SUFFIX", "98 MB", 0.02, "今天 08:40", False),
            ("node.exe", "registry.npmjs.org", "香港01", "GEOSITE:dev", "64 MB", 0.01, "昨天 23:10", True)]
    y = 162
    hover_row = 1
    for index, (name, host, chain, rule, size, share, when, proxied) in enumerate(rows):
        if index == hover_row:
            P.d.rounded_rectangle((X0 + 6, y - 4, XR - 6, y + 38), radius=8, fill="#F7F8FA")
        P.text((X0 + 16, y), name, 11, T["text"], bold=True)
        P.text((X0 + 16, y + 16), host, 9, T["sub"])
        P.text((X0 + 320, y + 3), chain, 10, T["accent"] if proxied else T["text"])
        P.text((X0 + 320, y + 18), rule, 8, T["faint"])
        P.text((X0 + 430, y + 3), size, 10, T["text"])
        P.bar((X0 + 520, y + 10, X0 + 720, y + 16), share, T["accent"] if proxied else T["direct"])
        P.text((X0 + 728, y + 5), f"{int(share * 100)}%", 9, T["faint"])
        P.text((X0 + 760, y + 5), when, 9, T["sub"])
        y += 46

    P.text((X0 + 16, 574), "点行展开域名明细 · 点列头排序 · hover 高亮", 9, T["faint"])
    return P.image


def settings() -> Image.Image:
    global P
    P = Pen()
    chrome("设置", "设置", "v0.1.0", "配置文件 config.json")

    # collection card
    P.card((X0, 52, 690, 300))
    P.text((X0 + 16, 66), "采集", 11, T["sub"])
    P.text((X0 + 16, 92), "内核控制口", 10, T["text"])
    P.right(674, 92, "127.0.0.1:39797", 10, T["sub"])
    P.text((X0 + 16, 118), "采集间隔", 10, T["text"])
    cursor = X0 + 140
    for label, active in (("1 秒", True), ("2 秒", False), ("5 秒", False)):
        w = P.w(label, 10) + 22
        P.d.rounded_rectangle((cursor, 112, cursor + w, 140), radius=14,
                              fill=T["accent"] if active else T["track"])
        P.text((cursor + 11, 120), label, 10, "#FFFFFF" if active else T["sub"])
        cursor += w + 6
    P.d.rounded_rectangle((cursor, 112, cursor + 54, 140), radius=8, fill=T["card"],
                          outline=T["track"], width=1)
    P.text((cursor + 14, 120), "自定义", 9, T["sub"])
    P.text((X0 + 16, 148), "间隔越大越省资源，但会漏掉更短的连接；日常 1 秒足够", 9, T["faint"])

    P.text((X0 + 16, 176), "自动探测端口", 10, T["text"])
    P.text((X0 + 16, 194), "依次尝试 39797 / 9090 / 7890，找到即可用", 9, T["faint"])
    P.d.rounded_rectangle((600, 176, 634, 196), radius=10, fill=T["accent"])
    P.d.ellipse((614, 178, 630, 194), fill="#FFFFFF")

    P.text((X0 + 16, 224), "采集器", 10, T["text"])
    P.d.ellipse((X0 + 140, 229, X0 + 148, 237), fill=T["ok"])
    P.text((X0 + 156, 225), "运行中 · 12 条连接 · 0.4 秒前更新", 9, T["sub"])

    # quota card
    P.card((X0, 312, 690, 470))
    P.text((X0 + 16, 326), "额度", 11, T["sub"])
    P.text((X0 + 16, 352), "每月总量", 10, T["text"])
    P.right(674, 352, "80 GB", 10, T["sub"])
    P.text((X0 + 16, 378), "计费周期从", 10, T["text"])
    P.right(674, 378, "每月 1 日", 10, T["sub"])
    P.text((X0 + 16, 404), "本月已用", 10, T["text"])
    P.right(674, 404, "42.6 GB · 53%", 10, T["sub"])
    P.bar((X0 + 140, 428, 674, 434), 0.53, T["accent"])
    label = "重置额度"
    P.d.rounded_rectangle((X0 + 16, 448, X0 + 16 + P.w(label, 10) + 26, 474), radius=9,
                          outline=T["track"], width=1)
    P.text((X0 + 29, 456), label, 10, T["text"])
    P.text((X0 + 130, 456), "只清计数，不删历史记录", 9, T["faint"])

    # appearance card
    P.card((702, 52, XR, 300))
    P.text((718, 66), "外观", 11, T["sub"])
    P.text((718, 92), "主题", 10, T["text"])
    cursor = 800
    for label, active in (("跟随系统", True), ("浅色", False), ("深色", False)):
        w = P.w(label, 10) + 22
        P.d.rounded_rectangle((cursor, 86, cursor + w, 114), radius=14,
                              fill=T["accent"] if active else T["track"])
        P.text((cursor + 11, 94), label, 10, "#FFFFFF" if active else T["sub"])
        cursor += w + 6

    options = [("窗口置顶", True, "钉在角落时不被其他窗口盖住"),
               ("关窗后继续采集", True, "关闭窗口不停止后台记录"),
               ("开机自动启动", True, "登录后静默运行，不弹窗")]
    y = 132
    for label, on, hint in options:
        P.text((718, y), label, 10, T["text"])
        P.d.rounded_rectangle((1014, y - 2, 1048, y + 18), radius=10,
                              fill=T["accent"] if on else T["track"])
        P.d.ellipse((1030 if on else 1016, y, 1046 if on else 1032, y + 16), fill="#FFFFFF")
        P.text((718, y + 16), hint, 9, T["faint"])
        y += 52

    # data card
    P.card((702, 312, XR, 470))
    P.text((718, 326), "数据", 11, T["sub"])
    P.text((718, 352), "数据库", 10, T["text"])
    P.right(XR - 16, 352, "sentinel.db · 2.1 MB", 9, T["sub"])
    P.text((718, 378), "保留", 10, T["text"])
    P.right(XR - 16, 378, "365 天 · 预估 38 MB/年", 9, T["sub"])
    P.text((718, 404), "导出", 10, T["text"])
    P.right(XR - 16, 404, "CSV · 按当前筛选", 9, T["sub"])
    label = "清空数据"
    P.d.rounded_rectangle((718, 428, 718 + P.w(label, 10) + 26, 456), radius=9,
                          outline=T["danger"], width=1)
    P.text((731, 436), label, 10, T["danger"])
    P.text((718 + P.w(label, 10) + 40, 436), "365 天记录将全部删除，不可恢复", 9, T["danger"])

    # about strip
    P.text((X0, 496), "sentinel · MIT License · github.com/jinlingfang-lab/sentinel", 10, T["sub"])
    P.text((X0, 518), "读取 Clash / mihomo 兼容内核的控制口 · 仅支持提供本地 API 的客户端", 9, T["faint"])
    P.d.rounded_rectangle((X0, 544, X0 + 120, 574), radius=9, fill=T["track"])
    P.text((X0 + 13, 552), "打开项目主页", 10, T["text"])
    P.d.rounded_rectangle((X0 + 132, 544, X0 + 240, 574), radius=9, fill=T["track"])
    P.text((X0 + 145, 552), "检查更新", 10, T["text"])
    return P.image


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for name, image in (
        ("final-dashboard-live.png", dashboard("live")),
        ("final-dashboard-24h.png", dashboard("24h")),
        ("final-records.png", records()),
        ("final-settings.png", settings()),
    ):
        image.save(OUT / name)
        print(OUT / name)


if __name__ == "__main__":
    main()
