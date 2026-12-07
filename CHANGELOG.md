# Changelog

Version numbers follow the release tags. The binary in a release is a
`--onedir` build: keep `_internal\` next to `sentinel.exe`.

## 0.3.0 — 2026-12-07

- **Full UI & UX overhaul (`sentinel/ui/`).** Refactored the monolithic 2,060-line
  `gui.py` into a modular UI engine (`theme.py`, `anim.py`, `renderer.py`,
  `widgets.py`, `win32.py`, `app.py`, `pages/*`) on a `1140x680` layout with
  crisp 1px card borders, layered dark/light palettes, Segoe UI numerals paired
  with Microsoft YaHei UI, baseline-aligned metrics, and pixel-accurate `…`
  truncation.
- **Fluid 60fps micro-animations & interactive charts.** Added a coalesced cubic
  ease-out animator for sliding segmented thumbs, animated toggle switches with
  track color interpolation, smooth wheel scrolling with clipped table viewports,
  and 2x-supersampled gradient area / rounded bar charts with hover crosshairs
  and floating HUD tooltips.
- **New Live Connections page (`实时连接`).** Inspect active `/connections` in
  real time, filter by proxy/direct or active speed, search by process/host/rule/
  node, pause/resume updates, and close individual connections (`DELETE /connections/{id}`).
- **Records & Detail upgrades (`记录`).** Added a third `节点` (Node/Outbound)
  dimension alongside `进程` and `域名`, instant keyword search, clipped table
  viewport, and a 24-hour distribution mini-chart + breakdown in Detail view for
  all three dimensions.
- **Settings 2×2 redesign (`设置`).** Added controller URL editing and one-click
  port discovery, wired Bitz Net official quota sync (`nudge.py`), daemon start
  button when stopped, configurable quota warning threshold (`70%`/`80%`/`90%`),
  keyboard shortcuts (`1`–`4`, `Ctrl+F`, `Ctrl+R`, `Esc`, `Ctrl+Q`), and dynamic
  live speed/quota tray tooltips.
- **Collector & daemon improvements.** Fixed the initial-poll byte spike in
  `Accountant.poll()` by seeding existing connections first, added live config
  hot-reload and capped backoff in `daemon.py`, reduced 1Hz GUI polling overhead
  by caching heavy SQLite aggregates for 5s, and isolated `billing.read()` errors
  from database status.
- **Packaging with Windows Publisher metadata.** `build.py` now embeds PE
  version/publisher info (`CompanyName = jinlingfang-lab`), bundles `assets/`
  cleanly via `sys._MEIPASS`, defaults `sentinel.exe` to launching the GUI, and
  produces `dist/Sentinel-0.3.0-win64.zip`.

## 0.2.6 — 2026-12-06

- **The controller port is discovered, not assumed.** The client allocates a
  free port when it starts and it moved from 39797 to 39798 after a restart, so
  the collector spent the day knocking on a closed door and the UI correctly
  said "collector not running". The collector now probes the saved port, its
  neighbours and the usual suspects for /version, switches to whichever one
  answers like a Clash core, and saves it.
- **Top five no longer share one host.** Every row displayed the same domain
  because the list reused the single busiest host; each row now carries its own.
- **Autostart works at logon.** The run entry used pythonw -m sentinel, which
  cannot import the package when Windows starts it from C:\Windows\System32.
  It now points at 
un_daemon.py, which fixes sys.path itself.

## 0.2.5 — 2026-12-05

- **The autostart switch was fake.** It stored utostart: true in the config
  and did nothing else, so "开机自动启动" never started anything. It now writes
  (and removes) a real HKCU\...\CurrentVersion\Run entry that launches
  sentinel daemon --quiet.
- The collector now samples the client's subscription cache every 30 s, so
  sentinel sync can report how often the provider figures actually refresh
  even when the window has never been opened.

## 0.2.3 — 2026-12-05

- **Scrolling is smooth and pixel-precise.** One redraw took 163–206 ms because
  every frame threw away the PIL text and shape caches and re-rasterised about
  50 labels plus every rounded card: the wheel could not exceed ~5 fps. The
  caches now survive between frames and are invalidated only on a palette or
  scale change, which brings a redraw to ~15–25 ms; the wheel moves a pixel
  target that the offset eases toward on a 16 ms timer, so rows slide instead of
  jumping three at a time.
- The official figure now says how old it is: 已同步 22:27（14 分钟前）.
  Measured on this machine the client rewrites its cache about every 15–30
  minutes on its own, so "always open, always current" is close but not exact.

## 0.2.2 — 2026-12-05

- **The records page can show everything.** It used to stop after eight rows,
  so anything below that sorted position was unreachable. The list now scrolls
  with the wheel, carries a slim scrollbar, says 共 N 项 · 显示 a–b, and reads
  up to 400 rows instead of 40. Changing range, dimension, filter or sort jumps
  back to the top.
- **The official figure shows when it was synced** (本月 · 官方 · 已同步 22:01).
  With the client running in the background its cache refreshes on its own, so
  the number the window shows is the one the provider just handed out.
- Settings footer pointed at the old repository name (low-sentinel).

## 0.2.1 — 2026-12-05

- All three pages rebuilt on the Apple HIG type scale, palette and 4-point
  spacing grid: nothing renders below 12 px, body text is 13–17, the plan number
  is 34. Dark mode now uses a base surface (`#0E0E11`) and a raised card surface
  (`#1F1F24`) instead of two near-identical greys.
- Collector liveness has a single source of truth. The settings page used to
  claim "running" while the rail footer said "not running"; both now read the
  same staleness flag.
- Settings shows the real package version instead of a hardcoded string.
- Screenshots are captured off-screen (`PrintWindow`), so building and testing
  never puts a window on top of other work.

## 0.2.0 — 2026-12-05

- **Plan usage comes from the provider, not from arithmetic.** Bytes counted
  locally can never match the invoice — the provider also counts other devices
  and traffic from before this app started. `sentinel/billing.py` reads the four
  whitelisted fields in the proxy client's own cached `subscription_info`
  (used / total / days remaining / reset day) and the dashboard shows that
  number as the headline, with the local breakdown next to it.
- Four fields only. That state file also holds the account e-mail, password and
  subscription URL; none of those is copied, logged or cached.
- When the client exposes nothing, the headline falls back to local accounting
  and is labelled `本机本月 · 非计费口径`, so the two can never be confused.

## 0.1.1 — 2026-12-04

- **Fixed: the collector never started in the frozen build.** The daemon was
  launched as `python -m sentinel daemon`, which is invalid for `sentinel.exe`,
  so the window opened onto an empty database. The command is now frozen-aware.
- Fixed: the month and today figures overlapped their unit labels.
- The UI now says so when data stops arriving instead of showing a stale number
  with no hint.

## 0.1.0 — 2026-12-03

First public build. Per-process / per-host / per-outbound accounting in SQLite,
dashboard, records, settings, tray icon and a real taskbar entry.

Known defect in this build: the collector does not start in the packaged
executable (see 0.1.1). Do not use 0.1.0.
