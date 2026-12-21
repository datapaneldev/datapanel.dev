"""Run one deep-learning demo end to end: data -> your dataset -> training job -> result + model file.

    export DATAPANEL_API_KEY=...          # from your secret manager; never commit it
    python examples/kaggle/run_demo.py --list
    python examples/kaggle/run_demo.py fashion
    python examples/kaggle/run_demo.py all --parallel 3

The prepared table is downloaded from DataPanel, checked against catalog.json, uploaded as a dataset
of your own account and trained on ``cpu-rootless-v2``. The result JSON and the trained model are
saved under --work-dir. The uploaded dataset is deleted at the end unless you pass --keep; the
result and model in your account expire after 7 days. Sources and licences of the data: DATASETS.md.
"""

import argparse
import concurrent.futures
import hashlib
import json
import os
import sys
import urllib.request
import uuid
from pathlib import Path

from datapanel_agent.client import APIError, DataPanel
from datapanel_agent.datasets import prepare_dataset_job

HERE = Path(__file__).resolve().parent
CATALOG = json.loads((HERE / "catalog.json").read_text(encoding="utf-8"))
DONE = {"SUCCEEDED", "FAILED", "CANCELLED", "TIMED_OUT", "EXPIRED"}


def program(name):
    """One self-contained source file: the shared part followed by the demo."""
    return "\n\n".join((HERE / f).read_text(encoding="utf-8") for f in ("_common.py", name + ".py"))


def fetch(name, folder):
    """Download the prepared table once and verify its SHA-256."""
    item, target = CATALOG["demos"][name], folder / (name + ".parquet")
    digest = lambda: hashlib.sha256(target.read_bytes()).hexdigest()
    if not target.exists() or digest() != item["sha256"]:
        request = urllib.request.Request(CATALOG["base_url"] + target.name, headers={"User-Agent": "datapanel-demo"})
        with urllib.request.urlopen(request, timeout=120) as reply, target.open("wb") as out:
            while block := reply.read(1 << 20):
                out.write(block)
        if digest() != item["sha256"]:
            raise RuntimeError(f"{target.name}: checksum mismatch")
    return target


def run(name, args, key):
    log = lambda *parts: print(f"[{name}]", *parts, file=sys.stderr, flush=True)
    folder = args.work_dir / name
    folder.mkdir(parents=True, exist_ok=True)
    dataset_id = None
    with DataPanel(key, allow_writes=True) as client:
        try:
            data = fetch(name, folder)
            dataset_id = client.upload_dataset(data, f"demo-{name}")["dataset_id"]
            log("uploaded", dataset_id)
            client.wait_dataset_ready(dataset_id, on_update=lambda d: log(d["status"], d.get("transfer_percent") or ""))
            snapshot = client.dataset_snapshot(dataset_id)["dataset_snapshot_id"]
            prepared = prepare_dataset_job(client, snapshot, program(name), filename=f"{name}.py",
                                           wall_seconds=args.wall_seconds, max_usage_percent=args.max_usage_percent)
            log(f"quote: up to {prepared['quote'].get('max_usage_percent')}% of weekly usage")
            job = client.submit_job(prepared["job_request"], "job-" + uuid.uuid4().hex)
            log("job", job["job_id"])
            while job["status"] not in DONE:
                client.sleep(10)
                job = client.job_status(job["job_id"])
            if job["status"] != "SUCCEEDED":
                entries = client.request("GET", f"/v1/compute/jobs/{job['job_id']}/logs").get("entries", [])
                raise RuntimeError(job["status"] + "\n" + "\n".join(e.get("message", "") for e in entries[-8:]))
            result_file, model_file = folder / "result.json", folder / "model.bin"
            result_file.unlink(missing_ok=True)
            model_file.unlink(missing_ok=True)
            client.export_private(job["result_artifact_id"], result_file)
            log("trained; waiting for the model file")
            client.download_model(job["job_id"], model_file)
            result = json.loads(result_file.read_text(encoding="utf-8"))
            keep = ("demo", "test", "baseline", "parameters", "seconds")
            return {**{k: result[k] for k in keep}, "job_id": job["job_id"], "model_file": str(model_file)}
        finally:
            if dataset_id and not args.keep:
                client.delete_dataset(dataset_id)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("demo", nargs="?", choices=[*CATALOG["demos"], "all"])
    parser.add_argument("--list", action="store_true", help="Show the demos and their licences")
    parser.add_argument("--keep", action="store_true", help="Keep the uploaded dataset in your account")
    parser.add_argument("--parallel", type=int, default=2, choices=(1, 2, 3))
    parser.add_argument("--wall-seconds", type=int, default=900)
    parser.add_argument("--max-usage-percent", type=float, default=5.0,
                        help="Refuse a quote that may use more than this share of weekly compute usage")
    parser.add_argument("--work-dir", type=Path, default=Path("work/kaggle"))
    args = parser.parse_args()
    if args.list or not args.demo:
        for name, item in CATALOG["demos"].items():
            print(f"{name:15} {item['title']}  [{item['license']}]")
        return
    key = os.environ.get("DATAPANEL_API_KEY")
    if not key:
        raise SystemExit("Set DATAPANEL_API_KEY in the environment")
    names, failed = list(CATALOG["demos"]) if args.demo == "all" else [args.demo], 0
    with concurrent.futures.ThreadPoolExecutor(args.parallel) as pool:
        jobs = {pool.submit(run, name, args, key): name for name in names}
        for done in concurrent.futures.as_completed(jobs):
            try:
                print(json.dumps(done.result(), indent=2), flush=True)
            except Exception as error:
                failed += 1
                print(f"[{jobs[done]}] {type(error).__name__}: {error}", file=sys.stderr, flush=True)
    raise SystemExit(1 if failed else 0)


if __name__ == "__main__":
    main()
