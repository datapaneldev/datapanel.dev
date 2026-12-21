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

**Model file.** A job on `cpu-rootless-v2` may also write one file, `$DP_OUTPUT_DIR/model.bin` (up to 200 MiB, any format; both templates do). Within a few minutes after the job ends it becomes a private file of your account, kept for 7 days: `client.download_model(job_id, "model.bin")`. The job view shows it as `model: {status, size_bytes, sha256}`.

**Threads.** Jobs have two CPUs. `torch.set_num_threads(2)`, `num_threads=2` in LightGBM and NumPy threads work; new processes do not (`DataLoader(num_workers=0)`, `n_jobs=1` for process pools).

**Dates and times** are stored as text: use `pd.to_datetime(frame["time"])` in the job.

Images, signals, text and physics: see [the deep-learning demos](../kaggle/README.md).

---

`train_own_data.py` 一条命令走完：上传（1 MiB 分块、逐块 SHA-256）→ 等待转换完成 → 冻结快照 → 报价（超过 `--max-usage-percent` 周用量占比即拒绝，默认 5%）→ 提交 → 导出结果 JSON。两个模板与服务端提供的官方模板逐字节一致，只需改 `CONFIG["target"]`（脚本用 `--target` / `--exclude` 自动改好）。

作业里数据在 `$DP_INPUT_DIR/data/part-0000.parquet`，`__dp_row` 是原始行号；行顺序与上传一致，模板按顺序切分训练 / 验证 / 测试，不打乱，有时间维度的数据请先按时间排序。程序须以退出码 0 结束，并向 stdout 打印唯一一个 JSON 对象（≤ 2 MiB）。上传前请阅读数据条款：只上传你有权处理的数据。

**模型文件**：`cpu-rootless-v2` 作业可另外写一个文件 `$DP_OUTPUT_DIR/model.bin`（最大 200 MiB，格式不限，两个模板都会写）。作业结束后几分钟内进入你账户的私有文件，保留 7 天，用 `client.download_model(job_id, "model.bin")` 下载。**线程**：每个作业两颗 CPU，PyTorch、LightGBM、NumPy 可用 2 线程；不能新建进程（`DataLoader(num_workers=0)`）。**日期时间列**会存成文本，作业里用 `pd.to_datetime` 转回。图像、信号、文本、流体的例子见[深度学习示例](../kaggle/README.md)。
