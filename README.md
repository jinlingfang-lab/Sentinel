# sentinel

看见你的代理流量到底去了哪里。

A desktop monitor for Clash-family proxy cores (mihomo / Clash Meta). It answers
the question the client dashboard leaves open: **哪个月额度被谁、连哪个站吃掉的。**

## 为什么

大多数代理客户端只给一条条实时连接，关掉就没了；Windows 的「数据使用量」能告诉你哪个应用用了多少，但分不出域名，也分不出直连还是走代理。sentinel 把三件事记下来：

- **谁**：进程名（`Doubao.exe`、`chrome.exe`）
- **去哪**：目标域名（`youtube.com`）
- **怎么走**：命中的规则与出口（`香港01 · GEOSITE:youtube` / `DIRECT · GEOIP:CN`）

于是「这个月的 80 GB 去哪了」和「为什么国内流量也在烧额度」都能直接回答。

## 结构

```
sentinel/
  collector.py   每秒读一次内核 /connections，按连接的字节增量记账
  store.py       SQLite：hourly(day, hour, process, host, chain, bytes) 聚合表
  daemon.py      单实例后台采集，无窗口
  gui.py         tkinter 画布界面（仪表盘 / 记录 / 设置），DPI 自适应
  cli.py         命令行入口
```

采集与界面分离：关掉窗口不影响记账，重新打开窗口数据还在。

## 用法

```powershell
python -m sentinel daemon          # 后台采集，Ctrl+C 停止
python -m sentinel report          # 命令行汇总
python -m sentinel report --days 7 --proxied-only
python -m sentinel gui             # 打开窗口
python -m sentinel config --set quota_gb 400
```

窗口支持 `--screenshot out.png` 自检输出，和 `--scale 1.5` 强制缩放比例。

## 数据

默认在 `%LOCALAPPDATA%\Sentinel\sentinel.db`，可用环境变量 `SENTINEL_HOME` 指定别处（便携使用）。只存小时聚合，不存原始连接：一年大约几十 MB。

## 兼容范围

| 客户端 | 状态 |
| --- | --- |
| Clash Verge Rev / Clash for Windows / Mihomo Party | 可用，改 `controller` 即可 |
| sing-box（开 Clash API 兼容模式） | 可用 |
| Bitz Net 等基于 mihomo 的客户端 | 可用（本项目即为此而写） |
| NordVPN / ExpressVPN 等商业客户端 | 不支持：不提供本地 API |

控制口默认 `http://127.0.0.1:39797`，用 `config --set controller ...` 修改。

## 还没做

- 记录页的筛选与排序仍是静态的
- 节点延迟要另外读 `/proxies` 的 history
- 托盘图标、开机自启、安装包
- 通用后端（只按进程统计，不依赖代理 API）

## 许可

MIT.
