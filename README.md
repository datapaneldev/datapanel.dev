# Datapanel — AI-native Quant Research

[官网 / Workbench](https://datapanel.dev/) · [在线文档 / Live docs](https://datapanel.dev/developers.html) · [API specification](https://datapanel.dev/openapi.json)

**让研究靠近数据与算力：从研究想法，到特征生成、CPU/GPU 模型训练、回测与结果比较。**

Datapanel 将授权历史行情与量化计算环境结合，减少单独租用算力时反复搬运数据和配置环境的工作。你可以在 AI 工作台描述研究目标、阅读使用示例、编写代码，再审查资源报价并提交计算任务。

支持的研究流程包括价量特征挖掘、模型训练、参数搜索、策略回测和样本外结果分析。实际可用数据、依赖、CPU/GPU 规格、任务类型、并发与额度，以你账户查询到的实时 API 和在线文档为准。不同回测方法的结果需要核对成交假设、费用与时间口径；不能把训练完成或一条模拟收益曲线直接当作策略已验证。

## 开始使用

1. 打开 [AI 量化工作台](https://datapanel.dev/)，注册并验证邮箱后登录。
2. 输入：**帮我阅读 datapanel.dev 文档，找到使用 demo，教我怎么用，告诉我它能做什么工作。**
3. 查询你的账户权限、数据目录、计算规格与本周剩余用量；按示例编写自己的特征或训练代码。
4. 检查数据字段、时间划分、依赖和资源报价，确认预算后提交任务。
5. 查询运行状态，取回自己的研究结果；遇到问题，可点击对话页右下角的“错误报告”。

平台历史行情用于计算环境内的授权研究，**不提供原始历史行情文件下载服务**。用户自己的代码和结果，通过鉴权后的资产接口取回。API key 只保存在调用端的安全配置或环境变量中，不要放入代码、聊天、错误报告或 Git 仓库。

## 数据覆盖与交易日历

除加密市场外，平台已上架**国内期货**（六家交易所 1 分钟线与 L1 一档快照）、**A 股**（沪深北 1 分钟线，不复权）和**美股**（1 分钟线），并提供这些市场的**交易日历**（交易日、节假日、日盘/夜盘时段、美股半日市，排到 2027 年底）。交易日历可用只读接口 `GET /v1/calendar` 直接查询，免费账户也能用。详见 [传统市场数据与交易日历](sdk/docs/markets-and-calendar.md)。

## 官方团队实盘案例

DataPanel 官方团队用平台完成全流程研发的三类加密量化策略，已在实盘运行：**做市策略**（Bitget USDT 永续）、**币安多品种合约截面 NN 对冲策略**、**跨交易所价差套利策略**。实盘收益曲线与说明见 [官方团队实盘案例](docs/cases/live-pnl/README.md)。过往表现不代表未来收益，不构成投资建议。

## 隐私与数据保留

- **核心逻辑留在本地**：建议以个人电脑 + 本地大模型为研发主线，核心代码和逻辑只存本地；需要算力时让本地大模型去敏、混淆后拆成多个独立实验，用 DataPanel SDK 提交运行并取回结果。平台不需要、也不建议你上传核心逻辑。
- **上传前先去敏**：用你自己的大模型（Claude、Codex、ChatGPT 等）处理准备上传的代码或研究想法时，内容会发给你的大模型服务商。建议先删掉 API key、账户、密码、内部主机名和路径、私有参数和个人身份信息，再交给大模型。
- **账户隔离**：DataPanel 为每个账户提供隔离的工作环境。你的代码、文件、数据集、结果和模型只能用你账户的 API key 读取；代码加密保存，作业在断网沙箱中运行；不会提供给其他用户或第三方，也不会用于训练平台自己的模型。
- **闲置 7 天自动删除**（2026-12-29 起）：上传的代码、研究文件和数据集连续 7 天未使用即自动删除，计算结果和模型文件在作业结束 7 天后删除；删除后无法恢复，需要保留请及时下载。

详见 [隐私、去敏与数据保留](docs/privacy.md)。

## 回测建议：只上传仓位信号，策略逻辑留在本地

如果你不希望把策略代码或模型交给任何外部平台，可以**在本地生成仓位信号，只把信号数值上传到 DataPanel 回测**。平台只看到“某个时间、某个品种、目标仓位是多少”，看不到信号是怎么算出来的，策略逻辑不会外泄。

1. 在本地用你自己的代码算出每个时间点的目标仓位。
2. 按[标准预测文件](docs/guide.zh-CN.md#标准预测文件)格式整理成 CSV，每行一个时间点：

   ```
   symbol,timestamp_ms,available_at_ms,prediction
   BTCUSDT,1767225600000,1767225600000,0.25
   BTCUSDT,1767225660000,1767225660000,0.00
   BTCUSDT,1767225720000,1767225720000,-0.50
   ```

   - `prediction` 是目标仓位比例（target_fraction），范围 −1 到 1：`0.25` 表示做多 25%，`-0.50` 表示做空 50%，`0` 表示空仓。
   - `timestamp_ms`、`available_at_ms` 都是 UTC 毫秒。`available_at_ms` 是信号实际可用的时间，回测只在这个时间之后按它成交，防止用到未来数据。
3. 先用 `GET /v1/backtests/capabilities` 查你的账户是否已开通信号回测及当前限制（如单品种、信号行数上限），再用 `POST /v1/backtests/signals` 上传信号，经 `/v1/backtests/quotes` 报价确认后用 `/v1/backtests/jobs` 提交。可选 Python 简易引擎或 C++ 回放引擎，按盘口买一卖一和成交延迟撮合。
4. 取回净值、成交、换手和回撤等结果，与你本地的回测对比。

**建议：**

- 上传前检查文件里没有策略名、参数、账户名或内部路径，文件名也用中性名称。
- 只上传要回测的品种和时间段，不必上传全部历史信号。
- 同一份信号可以换不同费率、滑点、成交延迟反复回测，比较成本敏感性。
- 留意当前限制：不含资金费、交易所最小下单单位和盘口深度模拟，以 `capabilities` 返回为准。

上传的信号文件同样适用[闲置 7 天自动删除](docs/privacy.md)规则。回测结果不代表实盘收益。

## 文档 / Documentation

| Language | User guide |
| --- | --- |
| 简体中文 | [用户指南](docs/guide.zh-CN.md) |
| English | [User guide](docs/guide.en.md) |
| 日本語 | [ユーザーガイド](docs/guide.ja.md) |
| 한국어 | [사용자 가이드](docs/guide.ko.md) |

- [AI 接入 Skill / Agent Skill](skills/datapanel-research/SKILL.md)
- [SDK、示例及训练合同 / SDK, examples and training contracts](https://datapanel.dev/ai-resources.json)
- [实时 API 定义 / Live OpenAPI](https://datapanel.dev/openapi.json)
- [平台介绍与套餐 / Platform and plans](https://datapanel.dev/platform.html)

本仓库提供公开介绍、用户指南和 AI 接入说明。指南是在线文档的可阅读快照；涉及套餐、额度、字段和权限时，请核对在线版本与实时 API。本仓库不包含平台服务端代码或生产部署配置。

## English overview

Datapanel connects authorized market data with CPU/GPU compute for quantitative research. Develop features, train models, explore parameters and evaluate backtests through the AI workbench and authenticated APIs. Keeping research near the data reduces repeated transfers and environment setup.

Start with the live documentation and examples, inspect your actual datasets and account resources, review code and a resource quote, then approve the budget before submitting a task. Retrieve your own results and compare models using appropriate chronological validation, execution assumptions and costs. Available resources and dataset coverage are determined by the live catalog and account APIs.

Raw historical market-data downloads are not offered. Keep credentials out of prompts, source code and feedback reports. The workbench's bottom-right **Report a problem** button lets signed-in users submit feedback.

**Markets and trading calendars.** Besides crypto, the platform lists China futures (1-minute bars and level-1 snapshots for six exchanges), China A-shares (unadjusted 1-minute bars) and US stocks (1-minute bars), plus trading calendars for these markets (trading days, holidays, day/night sessions, US half days, through 2027). Every account, including the free tier, can query calendars with `GET /v1/calendar`. See [Traditional markets and trading calendars](sdk/docs/markets-and-calendar.md).

**Live results.** The DataPanel team runs three kinds of crypto strategies developed end to end on the platform — market making, a Binance cross-sectional neural-network hedge and cross-exchange spread arbitrage. See the [live trading records](docs/cases/live-pnl/README.md). Past performance does not indicate future results.

**Privacy.** We recommend keeping your core logic on your own computer with a local language model: de-identify and obfuscate code there, split the work into independent experiments, and run only those through the DataPanel SDK. The platform does not need, and does not recommend, uploading your core logic. Before your own AI assistant reads or writes code or ideas you plan to upload, remove keys, account details, internal host names and paths, private parameters and personal data: that text is sent to your AI provider. Each DataPanel account has an isolated working environment; your code, files, datasets, results and models are readable only with your own API keys and are not shared with other users or third parties. Uploaded code, research files and datasets are deleted automatically after 7 days without use, and results and model files 7 days after the job ends (from 2026-12-29). Download what you want to keep. See [Privacy, de-identification and data retention](docs/privacy.md).

**Backtest with positions only.** To keep your strategy logic private, compute target positions locally and upload only the signal values in the [prediction-file format](docs/guide.en.md#prediction-file-format) (`symbol,timestamp_ms,available_at_ms,prediction`, where `prediction` is the target position fraction from −1 to 1). DataPanel sees what position you want at each time, not how it was computed. Check `GET /v1/backtests/capabilities` for availability and limits, upload with `POST /v1/backtests/signals`, then quote and submit via `/v1/backtests/quotes` and `/v1/backtests/jobs`, and compare the results with your own backtest.

## 完整教程与 AI 接入

- [用户文档与训练教程](docs/README.md)
- [AI 接入文档](docs/ai/README.md)
- [研究 Skill](skills/datapanel-research/SKILL.md) · [SDK 工作流 Skill](skills/datapanel-workflows/SKILL.md)
- [配套 SDK 与可运行示例](sdk/README.zh-CN.md)
