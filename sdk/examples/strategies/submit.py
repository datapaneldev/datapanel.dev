"""Upload one strategy, freeze a 1-minute bar snapshot, run it and print the result.

export DATAPANEL_API_KEY=...   # never commit it
python submit.py pair_spread --symbols btc_usdt,eth_usdt
"""

import argparse
import json
import os
import time
import uuid

import httpx

from build import STRATEGIES, bundle

DEFAULT_SYMBOLS = {
    "trend_single": "btc_usdt",
    "pair_spread": "btc_usdt,eth_usdt",
    "cross_section": "btc_usdt,eth_usdt,sol_usdt,bnb_usdt,xrp_usdt,doge_usdt,ada_usdt,link_usdt",
}
DONE = {"SUCCEEDED", "FAILED", "CANCELLED", "TIMED_OUT", "EXPIRED"}


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("strategy", choices=STRATEGIES)
    parser.add_argument("--symbols")
    parser.add_argument("--market", default="binance_usdt_swap")
    parser.add_argument("--data-type", default="bar_1m", help="Parquet dataset name from the catalog")
    parser.add_argument("--profile", default="cpu-rootless-v2")
    parser.add_argument("--start", default="2024-02-01T00:00:00Z")
    parser.add_argument("--end", default="2024-05-01T00:00:00Z")
    parser.add_argument(
        "--max-usage-percent",
        type=float,
        default=5.0,
        help="Refuse the quote if it may use more than this share of your weekly compute usage",
    )
    parser.add_argument("--wall-seconds", type=int, default=600)
    args = parser.parse_args()
    key = os.environ.get("DATAPANEL_API_KEY")
    if not key:
        raise SystemExit("Set DATAPANEL_API_KEY")
    symbols = (args.symbols or DEFAULT_SYMBOLS[args.strategy]).split(",")

    with httpx.Client(
        base_url="https://datapanel.dev", headers={"X-API-Key": key}, timeout=90
    ) as api:

        def call(method, path, **kwargs):
            response = api.request(method, path, **kwargs)
            if response.status_code >= 400:
                raise SystemExit(f"{path}: HTTP {response.status_code} {response.text[:200]}")
            return response.json()

        source = call(
            "POST",
            "/v1/compute/sources",
            json={"filename": f"{args.strategy}.py", "content": bundle(args.strategy)},
        )
        snapshot = call(
            "POST",
            "/v1/compute/data-selections/multi",
            json={
                "market": args.market,
                "data_type": args.data_type,
                "symbols": symbols,
                "start": args.start,
                "end": args.end,
            },
        )
        ids = {"source_artifact_id": source["id"], "dataset_snapshot_id": snapshot["id"]}
        quote = call(
            "POST",
            "/v1/compute/quotes",
            json={
                "workspace_id": "default",
                "kind": "backtest",
                "profile": args.profile,
                "max_wall_seconds": args.wall_seconds,
                **ids,
            },
        )
        if (
            quote.get("fits_remaining") is False
            or quote.get("max_usage_percent", 0) > args.max_usage_percent
        ):
            raise SystemExit(
                f"Quote may use {quote.get('max_usage_percent')}% of weekly usage; "
                f"remaining {quote.get('compute_usage', {}).get('remaining_percent')}%"
            )
        job = call(
            "POST",
            "/v1/compute/jobs",
            headers={"Idempotency-Key": str(uuid.uuid4())},
            json={
                "workspace_id": "default",
                "quote_id": quote.get("id") or quote["quote_id"],
                "resource_profile": args.profile,
                "kind": "backtest",
                "wall_seconds": args.wall_seconds,
                **ids,
            },
        )
        print("job", job["job_id"])
        while job["status"] not in DONE:
            time.sleep(10)
            job = call("GET", f"/v1/compute/jobs/{job['job_id']}")
        if job["status"] != "SUCCEEDED":
            logs = call("GET", f"/v1/compute/jobs/{job['job_id']}/logs")
            tail = [e.get("message", "") for e in logs.get("entries", [])][-8:]
            raise SystemExit(job["status"] + "\n" + "\n".join(tail))
        export = call("POST", f"/v1/compute/artifacts/{job['result_artifact_id']}/exports")
        path = f"/v1/compute/exports/{export.get('export_id') or export['id']}/content"
        for _ in range(60):
            response = api.get(path)
            if response.status_code != 409:
                break
            time.sleep(5)
        response.raise_for_status()
        print(json.dumps(response.json(), indent=2))


if __name__ == "__main__":
    main()
