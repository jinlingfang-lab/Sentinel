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

**Latest build: [v0.2.1](../../releases/latest)** · [Changelog](CHANGELOG.md) — do not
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
| host | `urllmage.cc`, `youtube.com` |
| outbound | `HK-01 · GEOSITE:youtube` (proxied) vs `DIRECT · GEOIP:CN` |

The headline number is not estimated. It is read from the provider's own answer,
cached by the client (see *How it works*), and the local accounting sits next to
it so you can see *why* the number moved.

## What it does

- **Dashboard** — the provider's plan usage as the headline (used / total, days
  left, reset day), today's local total split into proxied and direct, a
  60-second live curve with an auto-scaling axis, and the top five consumers for
  the day.
- **Records** — the same accounting over today / week / month / year, filterable
  by process or host and by proxied or direct, sortable, scrollable to the last
  row, exportable to CSV.
- **Settings** — collector interval, theme, close-to-tray behaviour, and a manual
  plan size used only when the client exposes no official figures.

| Records | Settings |
| --- | --- |
| ![records](docs/screenshot-records.png) | ![settings](docs/screenshot-settings.png) |

Everything is drawn on a Tkinter canvas with Pillow: shapes are rendered at 4×
and downsampled, text is drawn by Pillow rather than Tk so it stays crisp on
high-DPI displays without colour fringing.

## Install

### Prebuilt binary

Download `Sentinel-<version>-win64.zip` from [Releases](../../releases/latest),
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
python build.py               # writes dist\sentinel\sentinel.exe (onedir, what the releases ship)
python build.py --onefile     # writes dist\sentinel.exe (single file, slower start)
```

## Usage

| Command | Purpose |
| --- | --- |
| `python -m sentinel gui` | window + collector |
| `python -m sentinel daemon` | headless collector (single instance) |
| `python -m sentinel report` | summary on the command line |
| `python -m sentinel report --days 7 --proxied-only` | quota-relevant totals only |
| `python -m sentinel config --set quota_gb 400` | change the plan size |
| `python -m sentinel config --set controller http://127.0.0.1:9090` | point at another core |

The GUI accepts `--screenshot out.png` (renders once and exits, used by the test
harness) and `--scale 1.5` to force a DPI factor.

## How it works

```
sentinel/
  collector.py   poll GET /connections, diff per-connection byte counters
  store.py       SQLite: hourly(day, hour, process, host, chain, bytes)
  daemon.py      background collector, one instance via an OS file lock
  gui.py         canvas UI: dashboard / records / settings
  billing.py     the provider's plan usage, read from the client's own cache
  tray.py        Shell_NotifyIcon tray icon
  cli.py         command line entry point
```

The core reports a monotonically growing `download` / `upload` counter per
connection id. Sentinel remembers the previous value for every id, adds the
difference to the current hour's bucket, and drops ids that disappeared. That
makes accounting independent of polling jitter: a slow poll produces one large
delta, not a lost sample.

```
hourly(day, hour, process, host, chain, bytes)   -- the ledger
live(ts, down_bps, up_bps, connections)          -- single row for the UI
meta(key, value)                                 -- quota, theme, flags
```

The collector and the window are separate processes, so closing the window does
not stop accounting, and reopening it shows the history. A second instance exits
immediately; if the window is opened while the collector is already running, it
attaches to it.

**Direct vs proxied** is decided from the connection's `chains`: an empty chain
means the connection never entered the proxy, otherwise the last node counts as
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

`sentinel/billing.py` reads **four whitelisted fields** and nothing else. That
same file also holds the account e-mail, password and subscription URL; none of
them is copied, logged or cached. When the file is absent the headline falls
back to local accounting and is labelled `本机本月 · 非计费口径`, so a local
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

The default controller is `http://127.0.0.1:39797`. Enable *External
Controller* in the client if it is off.

## Limits, stated plainly

- Per-connection counters restart when a connection is re-established; a
  reconnect costs at most one polling interval of traffic.
- Hosts that are reached by IP only show up with an empty host field.
- Traffic that bypasses the core entirely (for example a TUN-less direct route)
  is invisible to this design by definition.
- The official plan figure is a snapshot: it is only as fresh as the last time
  the client refreshed its own subscription. Refresh there and this window
  follows within a second.
- Clients that do not cache `subscription_info` get the manual plan size and a
  `本机统计` label instead of an official number.

## Roadmap

- Per-node latency from `/proxies`
- Rules-level breakdown (which rule spent the quota)
- A proper installer (the release is a zip you unzip by hand)
- A backend that works without a proxy API (process totals only)

## License

MIT — see [LICENSE](LICENSE).
