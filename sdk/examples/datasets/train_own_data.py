"""Upload your own table, train the official LightGBM or MLP template on it, print metrics.

    export DATAPANEL_API_KEY=...   # from your secret manager; never commit it
    python examples/datasets/train_own_data.py sensors.csv --target fault --template lgbm
    python examples/datasets/train_own_data.py --demo --template mlp   # synthetic table

Steps: upload in 1 MiB parts -> wait until ready -> snapshot -> upload the template ->
quote (refused above --max-usage-percent of weekly compute) -> submit -> wait -> export
the private result JSON into --work-dir. Re-run with --dataset-id to train again on a
dataset that is already uploaded. Guide and data terms:
https://datapanel.dev/developers.html#own-data
"""

import argparse
import json
import os
import random
import sys
import uuid
from pathlib import Path

from datapanel_agent.client import DataPanel, save_json
from datapanel_agent.datasets import prepare_dataset_job

HERE = Path(__file__).resolve().parent
TEMPLATES = {"lgbm": "lgbm_tabular.py", "mlp": "mlp_tabular.py"}
DONE = {"SUCCEEDED", "FAILED", "CANCELLED", "TIMED_OUT", "EXPIRED"}


def demo_csv(path, rows=20000, seed=7):
    """Synthetic machine-sensor readings with a binary ``label`` (no real data)."""
    rng = random.Random(seed)
    with path.open("w", encoding="utf-8", newline="") as out:
        out.write("machine_id,reading_time,s0,s1,s2,s3,s4,s5,label\n")
        for i in range(rows):
            s = [rng.gauss(0, 1) for _ in range(6)]
            label = int(1.2 * s[0] - s[3] + s[4] * s[5] + rng.gauss(0, 1) > 0.8)
            stamp = f"2026-03-{1 + i // 86400:02d} {i // 3600 % 24:02d}:{i // 60 % 60:02d}"
            values = ",".join(f"{v:.5f}" for v in s)
            out.write(f"m{i % 37},{stamp}:{i % 60:02d},{values},{label}\n")
    return path


def configure(template, target, exclude):
    """Set CONFIG["target"] / CONFIG["exclude"] in the official template source."""
    source = (HERE / TEMPLATES[template]).read_text(encoding="utf-8")
    for old, new in (
        ('"target": "label"', '"target": ' + json.dumps(target)),
        ('"exclude": []', '"exclude": ' + json.dumps(exclude)),
    ):
        if old not in source:
            raise SystemExit(f"Template no longer contains {old}; edit CONFIG by hand")
        source = source.replace(old, new, 1)
    return source


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("path", nargs="?", type=Path, help="CSV, CSV.GZ or Parquet file")
    parser.add_argument("--demo", action="store_true", help="Upload a synthetic sensor table")
    parser.add_argument("--dataset-id", help="Train on an already uploaded dataset")
    parser.add_argument("--name", help="Dataset name (default: file name)")
    parser.add_argument("--target", default="label", help="Column to predict")
    parser.add_argument("--exclude", default="", help="Comma-separated columns to ignore")
    parser.add_argument("--template", choices=TEMPLATES, default="lgbm")
    parser.add_argument("--wall-seconds", type=int, default=900)
    parser.add_argument(
        "--max-usage-percent",
        type=float,
        default=5.0,
        help="Refuse the quote if it may use more than this share of weekly compute usage",
    )
    parser.add_argument("--work-dir", type=Path, default=Path("work/datasets"))
    args = parser.parse_args()
    if sum(map(bool, (args.path, args.demo, args.dataset_id))) != 1:
        parser.error("Give exactly one of: a file path, --demo or --dataset-id")
    key = os.environ.get("DATAPANEL_API_KEY")
    if not key:
        raise SystemExit("Set DATAPANEL_API_KEY in the environment")
    args.work_dir.mkdir(parents=True, exist_ok=True)
    state_file = args.work_dir / "last_run.json"
    state = {"template": args.template, "target": args.target}

    def log(message):
        print(message, file=sys.stderr, flush=True)

    with DataPanel(key, allow_writes=True) as client:
        dataset_id = args.dataset_id
        if not dataset_id:
            path = demo_csv(args.work_dir / "demo_sensors.csv") if args.demo else args.path
            uploaded = client.upload_dataset(
                path, args.name, progress=lambda done, total: log(f"part {done}/{total}")
            )
            dataset_id = uploaded["dataset_id"]
            state.update(dataset_id=dataset_id, idempotency_key=uploaded["idempotency_key"])
            save_json(state_file, state)
            log(f"dataset {dataset_id} uploaded; converting")
        detail = client.wait_dataset_ready(
            dataset_id,
            on_update=lambda d: log(f"{d['status']} {d.get('transfer_percent', '')}".strip()),
        )
        columns = [c.get("name") for c in detail.get("schema", [])]
        log(f"ready: {detail.get('rows')} rows, columns {columns}")
        if columns and args.target not in columns:
            raise SystemExit(f"Target column {args.target!r} is not in the dataset")
        snapshot = client.dataset_snapshot(dataset_id)
        exclude = [c for c in args.exclude.split(",") if c]
        prepared = prepare_dataset_job(
            client,
            snapshot["dataset_snapshot_id"],
            configure(args.template, args.target, exclude),
            filename=TEMPLATES[args.template],
            wall_seconds=args.wall_seconds,
            max_usage_percent=args.max_usage_percent,
        )
        log(f"quote: up to {prepared['quote'].get('max_usage_percent')}% of weekly usage")
        job = client.submit_job(prepared["job_request"], "job-" + uuid.uuid4().hex)
        state.update(dataset_id=dataset_id, job_id=job["job_id"])
        save_json(state_file, state)
        log(f"job {job['job_id']} submitted")
        while job["status"] not in DONE:
            client.sleep(10)
            job = client.job_status(job["job_id"])
        if job["status"] != "SUCCEEDED":
            logs = client.request("GET", f"/v1/compute/jobs/{job['job_id']}/logs")
            tail = [e.get("message", "") for e in logs.get("entries", [])][-8:]
            raise SystemExit(
                f"{job['status']} {job.get('failure_reason') or ''}\n" + "\n".join(tail)
            )
        target = args.work_dir / f"result-{job['job_id']}.json"
        client.export_private(job["result_artifact_id"], target)
    result = json.loads(target.read_text(encoding="utf-8"))
    fields = ("template", "task", "rows", "validation", "test")
    summary = {field: result.get(field) for field in fields}
    print(json.dumps({**summary, "dataset_id": dataset_id, "result_file": str(target)}, indent=2))


if __name__ == "__main__":
    main()
