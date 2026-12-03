# Sentinel

**A desktop traffic monitor that answers one question: _who ate my quota?_**

Clash-family clients show you live connections and a total byte counter. They
never tell you which application caused that total, which host it talked to, or
whether it went through the proxy at all. Sentinel watches the core's own
connection table once a second and keeps the answer.

![dashboard](docs/screenshot-dashboard.png)

```
Python 3.13 · Windows · Tkinter + Pillow · SQLite · MIT · no runtime dependencies
```

---

## The problem

If you pay for a metered proxy plan — say 80 GB a month — the client gives you a
number and nothing else. Two questions stay open, and both cost real money:

1. **Which process spent it?** Browser, video client, an updater running at 3 a.m.
2. **Did it go through the proxy?** Traffic matched to `DIRECT` is free; traffic
   through a node counts against the plan. A domestic CDN quietly routed through
   a Hong Kong node burns quota for nothing.

Windows' own *Data usage* page knows the per-application totals but not hosts, and
it cannot see the proxy boundary. The proxy client knows the connections but
forgets them the moment they close. Sentinel records all three axes together:

| Axis | Example |
| --- | --- |
| process | `chrome.exe`, `Doubao.exe` |
| host | `urllmage.cc`, `youtube.com` |
| outbound | `HK-01 · GEOSITE:youtube` (proxied) vs `DIRECT · GEOIP:CN` |

## What it does

- **Dashboard** — month-to-date against your quota, today's total split into
  proxied and direct, a 60-second live curve with an auto-scaling axis, and the
  top five consumers for the day.
- **Records** — the same accounting over today / week / month / year, filterable
  by process or host and by proxied or direct, sortable, exportable to CSV.
- **Settings** — collector interval, quota, theme, close-to-tray behaviour.

| Records | Settings |
| --- | --- |
| ![records](docs/screenshot-records.png) | ![settings](docs/screenshot-settings.png) |

Everything is drawn on a Tkinter canvas with Pillow: shapes are rendered at 4×
and downsampled, text is drawn by Pillow rather than Tk so it stays crisp on
high-DPI displays without colour fringing.

## Install

### Prebuilt binary

Download `sentinel.exe` from [Releases](../../releases), put it anywhere and run
it. The collector starts with the window; there is no installer and no
administrator prompt. Data lives in `%LOCALAPPDATA%\Sentinel\`.

### From source

```powershell
git clone https://github.com/jinlingfang-lab/Sentinel.git
cd Sentinel
python -m sentinel gui        # opens the window, starts the collector
```

No third-party packages are required to run. Pillow is used only for the
anti-aliased rendering and is bundled in the frozen build.

### Build the executable yourself

```powershell
pip install pyinstaller
python build.py               # writes dist\sentinel.exe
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
- Your plan size is not exposed by the local API and has to be entered once.

## Roadmap

- Per-node latency from `/proxies`
- Rules-level breakdown (which rule spent the quota)
- Autostart entry and a proper installer
- A backend that works without a proxy API (process totals only)

## License

MIT — see [LICENSE](LICENSE).
