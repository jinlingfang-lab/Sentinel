import pathlib

path = pathlib.Path(r"E:\King\数据\DSH-工作区\科研项目\10-项目\flow-sentinel\sentinel\cli.py")
s = path.read_text(encoding="utf-8")

# dispatch
old = '''    if args.command == "config":'''
new = '''    if args.command == "sync":
        print_sync(args.list)
        return 0
    if args.command == "config":'''
assert old in s
s = s.replace(old, new)

# the report itself
anchor = "def main(argv=None) -> int:"
body = '''def print_sync(every: bool = False) -> None:
    """Report when the proxy client refreshed its cached subscription figures."""
    from . import billing

    info = billing.read()
    if not info:
        print("没有找到客户的订阅缓存（或用 SENTINEL_BILLING_FILE 指定）")
        return
    stamp = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(info["updated_at"]))
    age = info["age"]
    minutes = int(age // 60)
    freshness = "刚刚" if minutes < 1 else f"{minutes} 分钟前"
    print(f"客户端缓存：{stamp}（{freshness}）")
    print(f"已用 {info['used'] / 1024 ** 3:.2f} GB / {info['total'] / 1024 ** 3:.0f} GB"
          f" · 剩 {info['left'] / 1024 ** 3:.2f} GB"
          f" · {info['days_left']} 天后到期")

    gaps = billing.sync_intervals()
    if not gaps:
        print("\\n还没有历史：Sentinel 每读到一次新时间戳就记一行，跑上几小时才能算出间隔。")
        return
    gaps_minutes = [gap / 60 for gap in gaps]
    average = sum(gaps_minutes) / len(gaps_minutes)
    shortest, longest = min(gaps_minutes), max(gaps_minutes)
    print(f"\\n已记录 {len(gaps) + 1} 次刷新，间隔："
          f"平均 {average:.0f} 分钟 · 最短 {shortest:.0f} · 最长 {longest:.0f}")
    if every:
        print()
        for gap in gaps_minutes:
            print(f"  {gap:6.1f} 分钟")


'''
assert anchor in s
s = s.replace(anchor, body + anchor)
path.write_text(s, encoding="utf-8")
print("sentinel sync wired")
