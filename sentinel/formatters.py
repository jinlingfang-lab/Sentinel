"""Formatting, scaling, and display helpers shared by CLI and UI."""

import math
import time

KB = 1024
MB = 1024 ** 2
GB = 1024 ** 3
TB = 1024 ** 4


def fmt_amount(num_bytes: float) -> tuple[str, str]:
    """Convert raw byte counts into (number_text, unit_text) cleanly."""
    size = max(0.0, float(num_bytes or 0.0))
    if size >= TB:
        val = size / TB
        return (f"{val:.1f}" if val >= 100 else f"{val:.2f}"), "TB"
    if size >= GB:
        val = size / GB
        return (f"{val:.1f}" if val >= 100 else f"{val:.2f}"), "GB"
    if size >= MB:
        val = size / MB
        return (f"{val:.0f}" if val >= 100 else f"{val:.1f}"), "MB"
    if size >= KB:
        return f"{size / KB:.0f}", "KB"
    return f"{size:.0f}", "B"


def fmt_bytes(num_bytes: float) -> str:
    """Human-readable byte string such as '278.4 MB' or '2.07 GB'."""
    val, unit = fmt_amount(num_bytes)
    return f"{val} {unit}"


def fmt_speed(bps: float) -> tuple[str, str]:
    """Convert bytes/sec into (number_text, unit_text) without hiding KB/s."""
    rate = max(0.0, float(bps or 0.0))
    if rate >= MB:
        val = rate / MB
        return (f"{val:.2f}" if 0 < val < 10 else f"{val:.1f}"), "MB/s"
    if rate >= KB:
        val = rate / KB
        return (f"{val:.1f}" if val < 10 else f"{val:.0f}"), "KB/s"
    return f"{rate:.0f}", "B/s"


def fmt_speed_str(bps: float) -> str:
    """Human-readable throughput string such as '3.82 MB/s' or '420 KB/s'."""
    val, unit = fmt_speed(bps)
    return f"{val} {unit}"


def fmt_quota_total(total_bytes: float) -> tuple[str, str]:
    """Display exact integer GB when quota is an integral multiple of GiB."""
    size = max(0.0, float(total_bytes or 0.0))
    if size >= GB:
        gigs = size / GB
        if abs(gigs - round(gigs)) < 0.005:
            return f"{round(gigs)}", "GB"
    return fmt_amount(size)


def fmt_activity(stamp: str) -> str:
    """Turn a stored 'YYYY-MM-DD HH' bucket into a friendly relative label."""
    if not stamp:
        return "—"
    parts = stamp.strip().split(" ")
    if len(parts) != 2:
        return "—"
    day, hour = parts
    try:
        hh = int(hour)
    except ValueError:
        return "—"
    today = time.strftime("%Y-%m-%d")
    yesterday = time.strftime("%Y-%m-%d", time.localtime(time.time() - 86400))
    if day == today:
        return f"今天 {hh:02d} 时"
    if day == yesterday:
        return f"昨天 {hh:02d} 时"
    return f"{day[5:]} {hh:02d} 时"


def fmt_relative_age(age_seconds: float) -> str:
    """Format elapsed seconds into '刚刚' / 'N 分钟前' / 'N 小时前' / 'N 天前'."""
    age = max(0.0, float(age_seconds or 0.0))
    minutes = int(age // 60)
    if minutes < 1:
        return "刚刚"
    if minutes < 60:
        return f"{minutes} 分钟前"
    hours = minutes // 60
    if hours < 24:
        return f"{hours} 小时前"
    return f"{hours // 24} 天前"


def nice_step(value: float) -> float:
    """Round a scale up to 1/1.2/1.5/2/... x 10^n so axis labels stay clean."""
    if value <= 0:
        return 1.0
    exponent = math.floor(math.log10(value))
    base = value / 10 ** exponent
    for candidate in (1.0, 1.2, 1.5, 2.0, 2.5, 3.0, 4.0, 5.0, 6.0, 8.0, 10.0):
        if base <= candidate:
            return candidate * 10 ** exponent
    return 10.0 ** (exponent + 1)


def axis_for(peak: float, floor: float = 0.5) -> tuple[float, int, float]:
    """Pick (step, grid_lines, axis_max) so the peak sits nicely inside the plot."""
    target = max(float(peak or 0.0), floor) / 0.85
    step = nice_step(target / 4)
    lines = max(4, min(6, int(math.ceil(target / step))))
    return step, lines, step * lines


def short_chain(chain: str) -> str:
    """Extract the leaf node name from a proxy chain string."""
    text = (chain or "").strip()
    if not text:
        return "DIRECT"
    if "DIRECT" in text.upper():
        return "DIRECT"
    parts = [p.strip() for p in text.split(">") if p.strip()]
    return parts[-1] if parts else "代理"


def is_proxied_chain(chain: str) -> bool:
    """Return True when the chain routes through a proxy rather than DIRECT."""
    text = (chain or "").strip()
    return bool(text) and "DIRECT" not in text.upper()
