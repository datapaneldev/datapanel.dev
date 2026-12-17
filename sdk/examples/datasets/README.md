# Train on your own dataset / 用自有数据集训练

Full guide, limits and data terms: <https://datapanel.dev/developers.html#own-data>

| File | Purpose |
|---|---|
| `train_own_data.py` | End to end: upload → wait until ready → snapshot → quote (capped) → submit → export the result JSON |
| `lgbm_tabular.py` | Official template `lgbm-tabular-v1` (LightGBM), byte-identical to the service version |
| `mlp_tabular.py` | Official template `mlp-tabular-v1` (PyTorch MLP, CPU), byte-identical to the service version |

```bash
export DATAPANEL_API_KEY=...   # from your secret manager; never commit it
python examples/datasets/train_own_data.py --demo --template lgbm            # synthetic table
python examples/datasets/train_own_data.py sensors.csv --target fault --exclude machine_id
python examples/datasets/train_own_data.py --dataset-id <id> --template mlp   # reuse an upload
```

The script refuses quotes above `--max-usage-percent` (default 5 % of weekly compute usage) and writes `last_run.json` plus `result-<job>.json` into `--work-dir` (default `work/datasets`).

Job contract: the data is at `$DP_INPUT_DIR/data/part-0000.parquet`; `__dp_row` is the original row number; rows keep upload order and the templates split train / validation / test in that order (70/15/15, no shuffling). A program must exit 0 and print exactly one JSON object (≤ 2 MiB) to stdout; logs go to stderr.

---

`train_own_data.py` 一条命令走完：上传（1 MiB 分块、逐块 SHA-256）→ 等待转换完成 → 冻结快照 → 报价（超过 `--max-usage-percent` 周用量占比即拒绝，默认 5%）→ 提交 → 导出结果 JSON。两个模板与服务端提供的官方模板逐字节一致，只需改 `CONFIG["target"]`（脚本用 `--target` / `--exclude` 自动改好）。

作业里数据在 `$DP_INPUT_DIR/data/part-0000.parquet`，`__dp_row` 是原始行号；行顺序与上传一致，模板按顺序切分训练 / 验证 / 测试，不打乱，有时间维度的数据请先按时间排序。程序须以退出码 0 结束，并向 stdout 打印唯一一个 JSON 对象（≤ 2 MiB）。上传前请阅读数据条款：只上传你有权处理的数据。
