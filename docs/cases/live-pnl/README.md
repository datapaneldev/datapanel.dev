# 官方团队实盘案例 / Live trading records from the DataPanel team

[简体中文](#简体中文) · [English](#english)

## 简体中文

以下三条曲线来自 DataPanel 官方团队的三类加密货币量化策略实盘账户。三条策略都在 DataPanel 上完成全流程研发：用平台的历史行情做特征与研究，在平台算力上训练模型、搜参和回测，通过样本外验证后再上实盘。

### 1. 做市策略（Bitget USDT 永续）

![做市策略实盘曲线](market-making.webp)

在 Bitget USDT 本位永续合约上双边挂单做市，赚取买卖价差与挂单返佣，同时控制库存风险。截图区间为 2026-12-19 至 2026-12-22。

### 2. 币安多品种合约截面 NN 对冲策略

![截面 NN 对冲策略实盘曲线](binance-xsec-nn-hedge.webp)

在币安多品种永续合约上，用神经网络对各品种做截面打分，多空同时持仓、对冲市场整体涨跌，收益主要来自品种之间的相对强弱。截图区间为 2026-12-06 至 2026-12-22。

### 3. 跨交易所价差套利策略

![跨交易所价差套利实盘曲线](cross-exchange-spread-arb.webp)

在多个交易所之间捕捉同一品种的价格差，两边同时建立方向相反的仓位，价差收敛后平仓。截图区间为 2026-12-06 至 2026-12-22。

### 说明

- 截图为实盘账户的净值或收益变化曲线，账户信息已遮挡；部分截图右上角的「今日增长率 / 年化率」由记录系统按区间自动折算，区间只有两周左右，年化数字随区间长短波动很大，只供参考。
- 这些策略为团队自营，不对外出售，也不提供跟单或代客理财。
- 过往表现不代表未来收益，不构成投资建议。加密货币合约交易有高杠杆和本金亏损风险。
- 用 DataPanel 能复现的是研发流程（数据、算力、训练、回测、样本外验证），不保证得到同样的收益。

## English

The three curves below come from live accounts running three kinds of crypto quant strategies operated by the DataPanel team. All three were developed end to end on DataPanel: features and research on the platform's historical market data, model training, parameter search and backtests on the platform's compute, and out-of-sample validation before going live.

1. **Market making (Bitget USDT perpetuals)** — two-sided quoting that earns the spread and maker rebates while controlling inventory risk. Screenshot period: 2026-12-19 to 2026-12-22. ![Market making](market-making.webp)
2. **Binance multi-contract cross-sectional NN hedge** — a neural network ranks many Binance perpetual contracts; the book holds longs and shorts at the same time, hedging overall market moves and earning from relative strength. Period: 2026-12-06 to 2026-12-22. ![Cross-sectional NN hedge](binance-xsec-nn-hedge.webp)
3. **Cross-exchange spread arbitrage** — opposite positions on two exchanges when the same contract trades at different prices, closed when the spread converges. Period: 2026-12-06 to 2026-12-22. ![Cross-exchange spread arbitrage](cross-exchange-spread-arb.webp)

Notes: account details are masked. The "today" and "annualised" figures shown in some screenshots are computed automatically by the recording system over a period of about two weeks, so the annualised number swings widely and is for reference only. These strategies are proprietary to the team; they are not sold, and there is no copy trading or managed accounts. Past performance does not indicate future results and is not investment advice; leveraged crypto derivatives can lose principal. What DataPanel lets you reproduce is the research workflow, not these returns.
