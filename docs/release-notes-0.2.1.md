# sentinel 0.2.1

The build that matches what the README now describes. Windows 10/11 x64, no
installer, no admin rights.

**Run it**

1. Unzip anywhere — keep `_internal\` next to `sentinel.exe`
2. Start `sentinel.exe`
3. The window opens and the collector starts with it

**What changed since 0.1.0**

- **The collector actually runs in the packaged build.** 0.1.0 launched its
  daemon as `python -m sentinel daemon`, which is invalid for `sentinel.exe`, so
  it opened onto an empty database. Fixed in 0.1.1.
- **The plan figure is the provider's, not a local guess.** 0.2.0 reads the
  four whitelisted fields of the proxy client's cached `subscription_info`:
  used, total, days remaining, reset day. No manual calibration, and the number
  agrees with what the provider shows.
- **All three pages rebuilt on the Apple HIG scale** (0.2.1): nothing below
  12 px, body 13–17, plan number 34, a base surface and a raised card surface in
  dark mode, and one liveness flag shared by the rail and the settings page.
- Screenshots and tests run off-screen; nothing pops onto your desktop during a
  build.

**Known limits**

- traffic that bypasses the proxy core is invisible by design
- a reconnecting connection loses at most one polling interval of traffic
- hosts reached by IP only appear with an empty host field
- the official figure is as fresh as the client's last subscription refresh
- this is a `--onedir` build: keep `_internal\` next to `sentinel.exe`

SHA256 of the zip:
`6cdfe57228b6d8a5b67808a21e8bda7432f938116720a5511ba45470279f3bc6`

Previous release v0.1.0 is broken (collector never starts). Please use this one.
