# 三类策略的研发与回测示例

| 文件 | 类型 | 思路 |
|---|---|---|
| `trend_single.py` | 单品种趋势 | 均线交叉，多空 |
| `pair_spread.py` | 双品种价差套利 | 滚动对冲比率的价差 z 分数 |
| `cross_section.py` | 多品种截面 | 按过去收益排序，多空中性 |

每个程序都先在前 60% 数据（研究段）里挑参数，再在后 40%（验证段）评一次。验证段看过之后再改参数，它就不再是样本外。

## 本地自检（不需要账户）

```bash
python check_local.py
```

用合成数据跑通三个程序。合成数据上的收益数字没有任何意义。

## 在 datapanel.dev 上运行

```bash
export DATAPANEL_API_KEY=...
python submit.py trend_single
python submit.py pair_spread
python submit.py cross_section
```

作业跑在 `cpu-rootless-v2` 上，数据是 Parquet 格式的 `bar_1m`（列 `ts_ms`、`close` 等）。策略只用标准库加沙箱自带的 `pyarrow`；提交脚本需要 `httpx`。

## 沙箱约定

- 输入：`/input/manifest.json` 列出文件与品种，数据在 `/input/data/`，1 分钟 K 线为按月分区的 Parquet（本地自检用 csv.gz 合成数据，读取函数两种都支持）。
- 输出：把结果以 JSON 打印到标准输出。
- 上传单个源文件，`build.py` 会把 `_common.py` 合并进去。

## 限制

- 单品种、双品种、多品种都用同一个快照接口（`/v1/compute/data-selections/multi`），`symbols` 填 1 个或多个。
- 一个快照最多 32 个文件、64 MiB；文件按月分区。
- 只计手续费（单边 5 bps），没有资金费率和滑点。示例用于学习流程，不是可直接交易的策略。
