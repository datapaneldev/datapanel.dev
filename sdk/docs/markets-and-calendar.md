# 传统市场数据与交易日历 / Traditional markets and trading calendars

[行情字段](market-fields.md) · [发现可用数据](02_catalog.md) · [API 契约](api-contract.md)

关键词 / keywords: 交易日历, trading calendar, 交易日, holiday, 节假日, 夜盘, night session, 半日市, half day,
国内期货, China futures, A 股, China A-shares, 美股, US stocks, L1 快照, level-1 snapshot, `trading_calendar`, `l1_snapshot`, `/v1/calendar`

## 中文

### 有哪些数据

覆盖范围以实时目录 `GET /v1/catalog?market=<market>` 为准。下表是 2026-12 上架时的口径。

| market | data_type | 说明 |
|---|---|---|
| `cn_fut_shfe` `cn_fut_dce` `cn_fut_czce` `cn_fut_cffex` `cn_fut_ine` `cn_fut_gfex` | `bar_1m` | 国内期货 1 分钟线，一个文件一个合约（如 `rb2701`），不提供连续合约 |
| 同上 | `l1_snapshot` | 国内期货一档盘口快照，2017 年起（ine 2018-03、gfex 2022-12 起），一个文件一个合约 |
| `cn_stock_sh` `cn_stock_sz` `cn_stock_bj` | `bar_1m` | A 股 1 分钟线，**不复权** |
| `us_stock` | `bar_1m` | 美股 1 分钟线 |
| 以上全部市场 | `trading_calendar` | 交易日历，symbol 固定为 `calendar`，排到 2027 年底 |

品种名写法不限大小写和分隔符，规则见[发现可用数据](02_catalog.md#输入与前提)。行情数据只能在计算任务里使用（见[冻结数据选择](07_snapshot.md)）。交易日历另外提供只读接口，**免费账户也能用**。

### `l1_snapshot` 字段

`ts_ms`（UTC 毫秒）、`trading_day`、`instrument_id`、`update_time`、`update_millisec`、`last_price`、`volume`、
`bid_price_1`、`bid_volume_1`、`ask_price_1`、`ask_volume_1`、`average_price`、`turnover`、`open_interest`。

- `volume`、`turnover` 是**当日累计值**，相邻两行相减才是区间成交；`open_interest` 是当时的持仓量。
- 时间精度：shfe、ine 约 500ms 一笔（毫秒位是 0 或 500）；dce、gfex、cffex 约 500ms，毫秒位为真实值；czce 只到秒，同一时间戳可能有多行。
- 有夜盘的交易所（shfe、ine、dce、czce）的夜盘数据归属**下一交易日**的 `trading_day`；cffex、gfex 没有夜盘。
- 涨跌停、集合竞价时少数行没有买价或卖价，约万分之一。
- 体量很大，每个任务最多 32 个文件、64MiB，建议按单合约、按月分批选择。

### 交易日历

每个日历日一行，周末和节假日都在内。

| 列 | 含义 |
|---|---|
| `ts_ms` | 当天 00:00 UTC 的毫秒时间戳 |
| `trading_day` | `YYYYMMDD` |
| `is_trading_day` | 是否交易日 |
| `market` `exchange` `timezone` | 市场、交易所、当地时区 |
| `day_open_utc_ms` `day_close_utc_ms` | 日盘开收（UTC 毫秒）；期货取全交易所最早开、最晚收 |
| `day_open_local` `day_close_local` `day_sessions_local` | 当地时间开收与分段 |
| `prev_trading_day` `next_trading_day` | 前后交易日 |
| `is_estimated` | 是否为推算（目前全部为 false） |
| 仅期货：`has_night_session` `night_date` `night_open_utc_ms` `night_close_utc_ms` `night_open_local` `night_close_local` | 夜盘；夜盘在 `night_date`（上一交易日晚上）开始，归属本行 `trading_day` |
| 仅美股：`is_half_day` | 半日市（13:00 ET 收盘） |

直接查询，日期为闭区间：

```bash
curl -H "X-API-Key: $DATAPANEL_API_KEY" \
  "https://datapanel.dev/v1/calendar?market=cn_fut_shfe&start=2026-12-01&end=2026-12-31&trading_days_only=true"
```

```python
import os
from datapanel_agent.client import DataPanel

with DataPanel(os.environ["DATAPANEL_API_KEY"]) as client:
    days = client.calendar("us_stock", start="2026-11-01", end="2026-11-30", trading_days_only=True)
    print(days["count"], [d["trading_day"] for d in days["items"] if d["is_half_day"]])
```

返回 `{"market", "count", "items"}`。没有日历的市场返回 404，并附可用市场列表。

### 已知数据缺口

日历标为交易日、但行情缺失的区间（日历本身正确，缺的是行情）：

- `cn_stock_sh` / `cn_stock_sz`：2016-01-04 ~ 2016-05-06、2026-05-06 ~ 2026-08-31 缺失；2026-09-01 ~ 09-16 只有部分股票。
- `cn_stock_bj`：只有 2026-09，且缺 2026-09-30。
- `cn_fut_czce`：2024-10-22 ~ 10-31 缺失（10-08 ~ 10-21 每天只有 1~2 个合约）。
- 个别期货夜盘缺失，例如 2020-11-11 晚。

做回测时，建议先用交易日历和行情文件逐日比对，跳过缺口段。

## English

### What is available

Coverage is defined by the live catalog (`GET /v1/catalog?market=<market>`). The table reflects the 2026-12 listing.

| market | data_type | Notes |
|---|---|---|
| `cn_fut_shfe` `cn_fut_dce` `cn_fut_czce` `cn_fut_cffex` `cn_fut_ine` `cn_fut_gfex` | `bar_1m` | China futures 1-minute bars, one file per contract (e.g. `rb2701`); no continuous contracts |
| same | `l1_snapshot` | China futures level-1 book snapshots from 2017 (ine from 2018-03, gfex from 2022-12), one file per contract |
| `cn_stock_sh` `cn_stock_sz` `cn_stock_bj` | `bar_1m` | China A-share 1-minute bars, **unadjusted** prices |
| `us_stock` | `bar_1m` | US stock 1-minute bars |
| all markets above | `trading_calendar` | Trading calendar, symbol `calendar`, through the end of 2027 |

Symbols are case- and separator-insensitive (see [catalog](02_catalog.md)). Market data is used inside compute jobs (see [snapshots](07_snapshot.md)). Trading calendars also have a read-only endpoint that **every account, including the free tier,** can call.

### `l1_snapshot` columns

`ts_ms` (UTC ms), `trading_day`, `instrument_id`, `update_time`, `update_millisec`, `last_price`, `volume`, `bid_price_1`, `bid_volume_1`, `ask_price_1`, `ask_volume_1`, `average_price`, `turnover`, `open_interest`.

- `volume` and `turnover` are **cumulative for the trading day**; difference consecutive rows for per-interval amounts. `open_interest` is the level at that moment.
- Cadence: shfe/ine about every 500 ms (millis 0 or 500); dce/gfex/cffex about 500 ms with real millis; czce only to the second, and several rows may share a timestamp.
- Night sessions (shfe, ine, dce, czce) belong to the **next** `trading_day`; cffex and gfex have none.
- About 1 in 10,000 rows has no bid or ask (limit up/down, auctions).
- The data is large; a task takes at most 32 files and 64 MiB, so select one contract and about a month at a time.

### Trading calendar

One row per calendar day, weekends and holidays included. Columns: `ts_ms` (00:00 UTC of the date), `trading_day` (`YYYYMMDD`), `is_trading_day`, `market`, `exchange`, `timezone`, `day_open_utc_ms`, `day_close_utc_ms`, `day_open_local`, `day_close_local`, `day_sessions_local`, `prev_trading_day`, `next_trading_day`, `is_estimated`; futures add `has_night_session`, `night_date`, `night_open_utc_ms`, `night_close_utc_ms`, `night_open_local`, `night_close_local` (the night session starts on `night_date` and belongs to the row's `trading_day`); `us_stock` adds `is_half_day` (13:00 ET close).

```bash
curl -H "X-API-Key: $DATAPANEL_API_KEY" \
  "https://datapanel.dev/v1/calendar?market=us_stock&start=2026-11-01&end=2026-11-30"
```

`start` and `end` are inclusive `YYYY-MM-DD` dates; `trading_days_only=true` drops closed days. The response is `{"market", "count", "items"}`; an unknown market returns 404 with the list of markets that have a calendar. In Python: `client.calendar("cn_fut_shfe", start="2026-12-01", end="2026-12-31")`.

### Known data gaps

Days the calendar marks as open but bars are missing (the calendar is right; the bars are absent):

- `cn_stock_sh` / `cn_stock_sz`: 2016-01-04 to 2016-05-06 and 2026-05-06 to 2026-08-31; 2026-09-01 to 09-16 is partial.
- `cn_stock_bj`: only 2026-09, and 2026-09-30 is missing.
- `cn_fut_czce`: 2024-10-22 to 10-31 (10-08 to 10-21 has only 1-2 contracts a day).
- A few futures night sessions, e.g. the night of 2020-11-11.

Compare the calendar with your data files day by day before a backtest and skip the gaps.
