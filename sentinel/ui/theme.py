"""Design tokens, typography scale, and dark/light palettes."""

W, H = 1140, 680
RAIL = 168
X0 = 192
XR = W - 24  # 1116

TYPE = {
    "hero": 36,
    "title1": 24,
    "title2": 20,
    "headline": 16,
    "body": 14,
    "subhead": 13,
    "caption": 12,
    "micro": 11,
}

LIGHT_PALETTE = {
    "name": "light",
    "bg": "#F4F6FA",
    "rail": "#FFFFFF",
    "rail_border": "#E4E9F2",
    "card": "#FFFFFF",
    "card_border": "#E2E8F0",
    "card_hover": "#F8FAFC",
    "well": "#EDF1F7",
    "well_border": "#DCE3EE",
    "text": "#0F172A",
    "sub": "#475569",
    "faint": "#94A3B8",
    "accent": "#2563EB",
    "accent_hover": "#1D4ED8",
    "accent_soft": "#EFF6FF",
    "upload": "#059669",
    "upload_soft": "#ECFDF5",
    "direct": "#64748B",
    "direct_soft": "#F1F5F9",
    "track": "#E2E8F0",
    "divider": "#EDF1F7",
    "ok": "#16A34A",
    "ok_soft": "#F0FDF4",
    "warn": "#D97706",
    "warn_soft": "#FFFBEB",
    "danger": "#DC2626",
    "danger_soft": "#FEF2F2",
    "thumb": "#FFFFFF",
    "thumb_border": "#D5DCE8",
    "tooltip_bg": "#0F172A",
    "tooltip_border": "#1E293B",
    "tooltip_text": "#F8FAFC",
    "tooltip_sub": "#94A3B8",
    "chart_down_rgba": (37, 99, 235),
    "chart_up_rgba": (5, 150, 105),
}

DARK_PALETTE = {
    "name": "dark",
    "bg": "#0B0D12",
    "rail": "#10131A",
    "rail_border": "#1C212E",
    "card": "#151923",
    "card_border": "#222938",
    "card_hover": "#1B2130",
    "well": "#0E1118",
    "well_border": "#1E2433",
    "text": "#F3F5F9",
    "sub": "#9AA4B8",
    "faint": "#68738A",
    "accent": "#3B82F6",
    "accent_hover": "#60A5FA",
    "accent_soft": "#162544",
    "upload": "#10B981",
    "upload_soft": "#0E2B24",
    "direct": "#64748B",
    "direct_soft": "#1E2432",
    "track": "#232A3B",
    "divider": "#1E2433",
    "ok": "#22C55E",
    "ok_soft": "#112A1D",
    "warn": "#F59E0B",
    "warn_soft": "#2D220E",
    "danger": "#EF4444",
    "danger_soft": "#2E1519",
    "thumb": "#262E40",
    "thumb_border": "#364159",
    "tooltip_bg": "#1E2433",
    "tooltip_border": "#333E54",
    "tooltip_text": "#F3F5F9",
    "tooltip_sub": "#9AA4B8",
    "chart_down_rgba": (59, 130, 246),
    "chart_up_rgba": (16, 185, 129),
}

# Active mutable palette read live by all UI modules
PALETTE = dict(DARK_PALETTE)
THEME_EPOCH = 0

# Backward-compatibility aliases
LIGHT = PALETTE
DARK = DARK_PALETTE


def set_palette(name: str) -> None:
    """Swap the shared palette in place and bump THEME_EPOCH."""
    global THEME_EPOCH
    source = DARK_PALETTE if name == "dark" else LIGHT_PALETTE
    PALETTE.clear()
    PALETTE.update(source)
    THEME_EPOCH += 1


def hex_to_rgb(color: str) -> tuple[int, int, int]:
    text = color.lstrip("#")
    if len(text) == 3:
        text = "".join(c * 2 for c in text)
    return int(text[0:2], 16), int(text[2:4], 16), int(text[4:6], 16)


def lerp_color(c1: str, c2: str, t: float) -> str:
    """Linearly interpolate between two hex colors."""
    u = max(0.0, min(1.0, float(t)))
    r1, g1, b1 = hex_to_rgb(c1)
    r2, g2, b2 = hex_to_rgb(c2)
    r = int(round(r1 + (r2 - r1) * u))
    g = int(round(g1 + (g2 - g1) * u))
    b = int(round(b1 + (b2 - b1) * u))
    return f"#{r:02X}{g:02X}{b:02X}"
