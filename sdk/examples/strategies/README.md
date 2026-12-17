# Three strategy examples: trend, pair spread, cross-section

`trend_single.py` (single-symbol moving-average trend), `pair_spread.py` (two-symbol hedged spread)
and `cross_section.py` (market-neutral ranking across many symbols). Parameters are chosen on the
first 60% of the data and evaluated once on the rest.

```bash
python check_local.py                 # synthetic data, no account needed
export DATAPANEL_API_KEY=...
python submit.py pair_spread          # or trend_single, cross_section
```

Jobs run on `cpu-rootless-v2` with the Parquet `bar_1m` dataset (columns `ts_ms`, `close`, ...).
In the sandbox, inputs are listed in `/input/manifest.json`, files are under `/input/data/`, and the
result is whatever the program prints as JSON. Strategies use the standard library plus `pyarrow`
(available in the sandbox) to read Parquet; the loader also accepts the CSV files used by `check_local.py`.

Limits: one, two or many symbols use the same snapshot endpoint; at most 32 files and 64 MiB. Only fees are modelled; these examples are not trading advice.

[中文说明](README.zh-CN.md)
