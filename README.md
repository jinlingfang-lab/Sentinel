# Sentinel

**A desktop traffic monitor that answers one question: _who ate my quota?_**

Clash-family clients show you live connections and a total byte counter. They
never tell you which application caused that total, which host it talked to, or
whether it went through the proxy at all. Sentinel watches the core's own
connection table once a second and keeps the answer.

![dashboard](docs/screenshot-dashboard.png)

```
Python 3.13 · Windows · Tkinter + Pillow · SQLite · MIT · one dependency: Pillow
```

**Latest build: [v0.3.0](../../releases/latest)** · [Changelog](CHANGELOG.md) — do not
use v0.1.0, its collector never starts.

---

## The problem

If you pay for a metered proxy plan — say 80 GB a month — the client gives you a
number and nothing else. Three questions stay open, and all of them cost real
money:

1. **Which process spent it?** Browser, video client, an updater running at 3 a.m.
2. **Did it go through the proxy?** Traffic matched to `DIRECT` is free; traffic
   through a node counts against the plan. A domestic CDN quietly routed through
   a Hong Kong node burns quota for nothing.
3. **What does the provider think I have left?** A local counter will never agree
   with the invoice: the provider also counts your phone and traffic from before
   this app was running. Estimating it only produces a second, wrong number.

Windows' own *Data usage* page knows the per-application totals but not hosts, and
it cannot see the proxy boundary. The proxy client knows the connections but
forgets them the moment they close. Sentinel records all three axes together:

| Axis | Example |
| --- | --- |
| process | `chrome.exe`, `Doubao.exe` |
| host | `youtube.com`, `mcs.doubao.com` |
| outbound | `HK-01 · GEOSITE:youtube` (proxied) vs `DIRECT · GEOIP:CN` |

The headline number is not estimated. It is read from the provider's own answer,
cached by the client (see *How it works*), and the local accounting sits next to
it so you can see *why* the number moved.

## What it does

- **Dashboard (`仪表盘`)** — the provider's plan usage as the headline (used / total,
  burn-rate projection, days left, reset day, one-click sync), today's local
  total with yesterday comparison and proxied/direct split, an interactive
  2×-supersampled live rate / 24-hour distribution chart with hover HUD tooltips,
  and the top five consumers for the day (click any row for details).
- **Live Connections (`实时连接`)** — real-time view of active connections with
  per-connection speed, matched rule, outbound badge, instant keyword search,
  proxied/direct/active-only filters, pause/resume, and one-click disconnect.
- **Records (`流量记录`)** — historical accounting over today / week / month / year
  across **Process / Host / Node** dimensions, instant search, proxied/direct
  filters, sortable columns, clipped smooth scrolling, per-entity 24-hour trend
  detail view, and CSV export.
- **Settings (`设置`)** — controller URL editor & auto-discovery, hot-reloaded
  collector interval, daemon launcher, theme (`跟随系统` / `浅色` / `深色`),
  always-on-top, close-to-tray, Windows autostart, quota warning threshold, and
  live speed/quota tray tooltip.
- **Keyboard shortcuts** — `1`–`4` switch tabs, `Ctrl+F` focuses search,
  `Ctrl+R` refreshes, `Esc` returns / clears search / minimizes, `Ctrl+Q` quits.

| Live Connections | Records | Settings |
| --- | --- | --- |
| ![live](docs/screenshot-live.png) | ![records](docs/screenshot-records.png) | ![settings](docs/screenshot-settings.png) |

Everything is drawn on a Tkinter canvas with Pillow: shapes are rendered at 4×
and downsampled, charts at 2×, and text is drawn by Pillow rather than Tk so it
stays crisp on high-DPI displays without colour fringing.

## Install

### Prebuilt binary

Download `Sentinel-0.3.0-win64.zip` from [Releases](../../releases/latest),
unzip it anywhere and run `sentinel.exe`. Keep `_internal\` next to the
executable — it is a `--onedir` build. The collector starts with the window;
there is no installer and no administrator prompt. Data lives in
`%LOCALAPPDATA%\Sentinel\`.

### From source

```powershell
git clone https://github.com/jinlingfang-lab/Sentinel.git
cd Sentinel
python -m sentinel gui        # opens the window, starts the collector
```

Pillow is the only runtime dependency: it draws the anti-aliased shapes and the
text. It is bundled in the prebuilt binary, so a download needs nothing else.

### Build the executable yourself

```powershell
pip install pyinstaller
python build.py               # writes dist\sentinel\sentinel.exe + dist\Sentinel-<ver>-win64.zip (with PE publisher metadata)
python build.py --onefile     # writes dist\sentinel.exe (single file, slower start)
```

## Usage

| Command | Purpose |
| --- | --- |
| `python -m sentinel gui` | window + collector |
| `python -m sentinel daemon` | headless collector (single instance) |
| `python -m sentinel report` | summary on the command line |
| `python -m sentinel report --days 7 --proxied-only` | quota-relevant totals only |
| `python -m sentinel sync` | check client subscription refresh intervals |
| `python -m sentinel config --set quota_gb 400` | change the plan size |
| `python -m sentinel config --set controller http://127.0.0.1:9090` | point at another core |

The GUI accepts `--screenshot out.png` (renders once and exits), `--page`
(`仪表盘` / `实时连接` / `记录` / `设置`), `--theme` (`dark` / `light` / `auto`),
`--demo`, and `--scale 1.5` to force a DPI factor.

## How it works

```
sentinel/
  collector.py   poll GET /connections, diff per-connection byte counters
  store.py       SQLite: hourly(day, hour, process, host, chain, bytes)
  daemon.py      background collector, OS file lock, hot-reloads config.json
  billing.py     the provider's plan usage, read from the client's own cache
  nudge.py       non-focus-stealing client refresh helper for quota sync
  formatters.py  byte, speed, axis, and relative-time formatting helpers
  tray.py        Shell_NotifyIcon tray icon with live speed/quota tooltip
  cli.py         command line entry point
  gui.py         GUI entry facade
  ui/            modular Canvas + Pillow UI engine (theme, anim, renderer, pages)
```

The core reports a monotonically growing `download` / `upload` counter per
connection id. Sentinel seeds existing connections on startup and records the
delta between polls into the current hour's bucket, dropping ids that
disappeared. That avoids startup spikes and keeps accounting independent of
polling jitter.

```
hourly(day, hour, process, host, chain, bytes)   -- the ledger
live(ts, down_bps, up_bps, connections)          -- single row for the UI
meta(key, value)                                 -- quota, core info, flags
```

The collector and the window are separate processes, so closing the window does
not stop accounting, and reopening it shows the history. A second instance exits
immediately; if the window is opened while the collector is already running, it
attaches to it.

**Direct vs proxied** is decided from the connection's `chains`: an empty chain
or one containing `DIRECT` counts as direct, otherwise the last node counts as
proxied.

### Plan usage comes from the client, not from arithmetic

Bytes counted locally can never match the provider's invoice. So the headline is
not an estimate: clients built the common way (Bitz Net 1.6.x and several
siblings) cache the provider's answer in
`%APPDATA%\bitz_net\vortex.json`:

```json
"subscription_info": {
  "quotaUsed": 1675316562, "quotaTotal": 85899345920,
  "daysRemaining": 187, "resetDay": 5, "plan_name": "…"
}
```

`sentinel/billing.py` reads **five whitelisted fields** and nothing else. That
same file also holds the account e-mail, password and subscription URL; none of
them is copied, logged or cached. When the file is absent the headline falls
back to local accounting and is labelled `本机本月 · 本地统计`, so a local
guess can never masquerade as an invoice.

## Data and privacy

- Local SQLite file, no account, no telemetry, no outbound requests except to
  the core's controller on `127.0.0.1`.
- Hourly aggregates only — raw connection records are not stored. A year of
  normal desktop use is typically tens of megabytes.
- `SENTINEL_HOME` overrides the data directory (portable use), and a `.data`
  folder next to the executable is picked up automatically.

## Compatibility

| Client | Status |
| --- | --- |
| Clash Verge Rev, Clash for Windows, Mihomo Party | works, change `controller` |
| sing-box with the Clash-compatible API | works |
| Bitz Net and other mihomo-based clients | works — this project was written for one |
| NordVPN / ExpressVPN and similar | not supported, they expose no local API |

The default controller is `http://127.0.0.1:39797` (auto-discovers port changes).
Enable *External Controller* in the client if it is off.

## Limits, stated plainly

- Per-connection counters restart when a connection is re-established; a
  reconnect costs at most one polling interval of traffic.
- Hosts that are reached by IP only show up with an empty host field.
- Traffic that bypasses the core entirely (for example a TUN-less direct route)
  is invisible to this design by definition.
- The official plan figure is a snapshot: it is only as fresh as the last time
  the client refreshed its own subscription. Refresh there (or click **同步官方额度**
  when the client is open/stopped) and this window follows within a second.
- Clients that do not cache `subscription_info` get the manual plan size and a
  `本机本月 · 本地统计` label instead of an official number.

## License

MIT — see [LICENSE](LICENSE).
