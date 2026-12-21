# Deep-learning demos

Nine small PyTorch models that run end to end on DataPanel: **data → your dataset → compute job → metrics + model file**.
Eight are tasks that are popular on Kaggle; `fluid` is a computational fluid dynamics example.

```bash
cd sdk && pip install -e .
export DATAPANEL_API_KEY=...                      # from your secret manager; never commit it
python examples/kaggle/run_demo.py --list
python examples/kaggle/run_demo.py fluid          # one demo
python examples/kaggle/run_demo.py all --parallel 2
```

| Demo | Input → output | Test metric | Network | Baseline | Training time |
|---|---|---|---|---|---|
| `fashion` | photo → 10 clothing classes | accuracy ↑ | **0.916** | 0.840 (logistic regression) | 53 s |
| `blood` | microscope image → 8 cell types | accuracy ↑ | **0.960** | 0.614 (mean colour, linear) | 82 s |
| `nuclei` | microscope image → nucleus mask | Dice ↑ | **0.889** | 0.852 (Otsu threshold) | 93 s |
| `ecg` | heartbeat → N / S / V / F, unseen patients | macro F1 ↑ | **0.488** | 0.236 (always “normal”) | 45 s |
| `power` | past 7 days → next 24 hours | mean abs. error, kW ↓ | **0.416** | 0.493 (same hour yesterday) | 50 s |
| `sms` | text message → spam or not | F1 for spam ↑ | **0.939** | 0.931 (TF-IDF + logistic regression) | 9 s |
| `bank` | customer record → subscribes or not | AUC ↑ | **0.789** | 0.807 (LightGBM) | 8 s |
| `superconductor` | 81 material features → critical temperature | RMSE, K ↓ | **11.58** | 10.10 (LightGBM) | 33 s |
| `fluid` | lid velocity + Reynolds number → velocity field | relative L2 error ↓ | **0.011** | 0.040 (quadratic regression) | 57 s |

Measured on `cpu-rootless-v2` (2 CPUs, no GPU) on 2026-12-21, one seed; the epoch is chosen on the validation part. These are short teaching
runs, not records. Where the baseline wins, it is shown as it is: for tables like `bank` and `superconductor`, boosted
trees are the better first choice.

## What happens

1. The prepared table is downloaded from DataPanel and checked against `catalog.json`.
2. It is uploaded as a dataset of your own account and frozen as a snapshot. Allow a few minutes for the larger ones (30 MiB).
3. `_common.py` + the demo file become the job source. The quote is refused above `--max-usage-percent` (default 5 %).
4. Afterwards `work/kaggle/<demo>/` holds `result.json` and `model.bin` (PyTorch, load with `torch.load`).
5. The uploaded dataset is deleted, unless you pass `--keep`. The result and model in your account expire after 7 days.
   The job source and snapshot stay as two small text records; `DELETE /v1/compute/artifacts/<built-in function id>` removes them once
   the quote has expired.

## Use your own data

Copy the closest demo and change the reading part. Images, signals and fields are stored as **one row per sample with a
fixed-size array in a binary column** (`array.astype("float32").tobytes()`), read back with `binary()` in `_common.py`.
Limits: 60 MiB per converted table, 6 GiB memory, 2 threads, no GPU, no new processes, model file up to 200 MiB.
For fluid dynamics this suits 2-D surrogate models; 3-D fields and large PINNs do not fit.

Sources, licences and every change made to the data: [DATASETS.md](DATASETS.md).
The medical demos (`blood`, `ecg`, `nuclei`) are for learning only, **not for clinical use**.

---

九个小型 PyTorch 示例，一条命令跑通「数据 → 你的数据集 → 算力作业 → 指标与模型文件」全流程：八个是 Kaggle 上常见的任务，`fluid` 是流体力学（方腔流）示例。上表为 2026-12-21 在 `cpu-rootless-v2`（2 颗 CPU、无 GPU）上的实测，单种子，用验证集选轮次；基线更好的也如实列出。

用自己的数据：每行一个样本，把图像、信号或流场存成二进制列里的定长数组，照最接近的示例改读取部分即可。单表转换后不超过 60 MiB，适合二维流场代理模型，不适合三维流场。数据来源、许可与改动见 [DATASETS.md](DATASETS.md)；医学类示例仅供学习，不得用于临床。
