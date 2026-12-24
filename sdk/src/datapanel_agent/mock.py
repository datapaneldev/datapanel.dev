"""Deterministic, in-process API simulator. Every byte and metric is synthetic."""

import hashlib
import json
import time

import httpx

from .client import DataPanel

SOURCE = (
    "def feature(previous_close, current_close):\n    return current_close / previous_close - 1\n"
)
ARCHIVE = b"SYNTHETIC DEMO ARCHIVE\nNo licensed market data.\n"


def catalog_rows():
    return [
        {
            "id": f"demo_partition_{day}",
            "market": "demo-exchange",
            "data_type": "trades",
            "symbol": "BTCUSDT",
            "format": "csv.gz",
            "size_bytes": 1024,
            "start": f"2026-01-0{day}T00:00:00Z",
            "end": f"2026-01-0{day + 1}T00:00:00Z",
            "sliceable": True,
        }
        for day in (1, 2, 4)
    ]


class MockAPI:
    def __init__(self):
        self.calls, self.downloads, self.keys, self.assets, self.exports = [], {}, {}, {}, {}
        self.execution_enabled = False
        self.job = {"job_id": "demo_job", "status": "RUNNING", "billing_state": "PENDING"}

    def response(self, code=200, **body):
        return httpx.Response(code, json=body)

    def __call__(self, request):
        path, method = request.url.path, request.method
        body = json.loads(request.content) if request.content else {}
        self.calls.append((method, path))
        if path == "/v1/plans":
            return self.response(
                plans=[
                    {
                        "id": "standard",
                        "compute_usage": {
                            "unlimited": False,
                            "relative_allowance": 40.0,
                            "period": "week",
                        },
                    }
                ]
            )
        if request.headers.get("X-API-Key") != "demo-only-not-a-real-key":
            return self.response(401, detail="Missing test credential")
        if path == "/v1/me":
            return self.response(
                plan_id="standard",
                active=True,
                requests_per_minute=60,
                usage={"used_bytes": 1024, "reserved_bytes": 0},
                compute_usage=dict(
                    unlimited=False,
                    used_percent=12.5,
                    remaining_percent=87.5,
                    period="week",
                    resets_at="2026-12-18T16:00:00+08:00",
                ),
                access_tier="paid",
            )
        if path == "/v1/calendar":
            days = [
                dict(trading_day=20261201 + i, is_trading_day=i not in (4, 5), market=request.url.params["market"])
                for i in range(7)
            ]
            if request.url.params.get("trading_days_only") == "true":
                days = [d for d in days if d["is_trading_day"]]
            return self.response(market=request.url.params["market"], count=len(days), items=days)
        if path == "/v1/catalog":
            rows = catalog_rows()
            for key in ("market", "data_type", "symbol"):
                if key in request.url.params:
                    rows = [r for r in rows if r[key] == request.url.params[key]]
            offset, limit = (
                int(request.url.params.get("offset", 0)),
                int(request.url.params.get("limit", 100)),
            )
            return self.response(items=rows[offset : offset + limit], offset=offset, limit=limit)
        if path == "/v1/compute/profiles":
            return self.response(
                execution_enabled=self.execution_enabled,
                profiles={
                    "cpu-small": {
                        "cpu": 4,
                        "ram_gib": 8,
                        "gpu_count": 0,
                        "gpu_type": None,
                        "max_wall_seconds": 7200,
                    }
                },
            )
        if path == "/v1/compute/usage":
            return self.response(
                execution_enabled=False,
                period={
                    "id": "week:demo",
                    "starts_at": "2026-12-11T16:00:00+08:00",
                    "ends_at": "2026-12-18T16:00:00+08:00",
                },
                configured=True,
                compute_usage=dict(
                    unlimited=False,
                    used_percent=12.5,
                    remaining_percent=87.5,
                    period="week",
                    resets_at="2026-12-18T16:00:00+08:00",
                ),
            )
        if path in ("/v1/compute/sources", "/v1/compute/data-selections"):
            source = path.endswith("sources")
            content = body["content"].encode() if source else json.dumps(body).encode()
            asset_id = f"demo_asset_{len(self.assets) + 1}"
            asset = {
                "id": asset_id,
                "name": body.get("filename", "dataset-snapshot.json"),
                "kind": "source" if source else "dataset_snapshot",
                "size_bytes": len(content),
                "logical_bytes": len(content),
                "status": "sealed",
                "created": int(time.time()),
                "expires": None,
                "sha256": hashlib.sha256(content).hexdigest(),
            }
            self.assets[asset_id] = (asset, content)
            return self.response(**asset)
        if path == "/v1/compute/quotes":
            for field in ("source_artifact_id", "dataset_snapshot_id"):
                if body[field] not in self.assets:
                    return self.response(404, detail="Not owned")
            return self.response(
                quote_id="demo_quote",
                expires=int(time.time()) + 900,
                billing_mode="included",
                rate_version="demo-v1",
                max_usage_percent=0.1,
                fits_remaining=True,
                compute_usage=dict(
                    unlimited=False,
                    used_percent=12.5,
                    remaining_percent=87.5,
                    period="week",
                    resets_at="2026-12-18T16:00:00+08:00",
                ),
                execution_enabled=False,
            )
        if path == "/v1/compute/artifacts":
            return self.response(items=[v[0] for v in self.assets.values()])
        if path.startswith("/v1/compute/artifacts/"):
            asset_id = path.split("/")[4]
            if asset_id not in self.assets:
                return self.response(404, detail="Not found")
            if path.endswith("/exports"):
                export_id = "demo_export_" + asset_id
                self.exports[export_id] = asset_id
                return self.response(
                    export_id=export_id, status="queued", expires=int(time.time()) + 600
                )
            return self.response(**self.assets[asset_id][0])
        if path.startswith("/v1/compute/exports/"):
            export_id = path.split("/")[4]
            if export_id not in self.exports:
                return self.response(404, detail="Not found")
            if path.endswith("/content"):
                return httpx.Response(200, content=self.assets[self.exports[export_id]][1])
            return self.response(
                export_id=export_id, status="ready", expires=int(time.time()) + 600
            )
        if path.startswith("/v1/compute/jobs"):
            if not self.execution_enabled:
                return self.response(503, detail="Execution closed")
            if path.endswith("/cancel"):
                self.job["status"] = "CANCEL_REQUESTED"
            return self.response(**self.job)
        if path == "/v1/downloads" and method == "POST":
            # 仅 1 分钟线开放原始文件下载，其余类型与线上一致返回 403。
            if not str(body.get("data_type", "")).startswith("bar_1m"):
                return self.response(403, detail="Only 1-minute bars are available for download")
            idem = request.headers.get("Idempotency-Key", "")
            for record in self.downloads.values():
                if record["idem"] == idem:
                    return self.response(**record["public"])
            dl_id = f"demo_download_{len(self.downloads) + 1}"
            task_id = f"demo_task_{len(self.downloads) + 1}"
            public = {
                "id": dl_id,
                "status": "ready",
                "selection": body,
                "created_at": "2026-12-24T00:00:00+00:00",
                "expires_at": "2026-12-25T00:00:00+00:00",
                "quota_bytes": len(ARCHIVE),
                "links_issued": False,
            }
            self.downloads[dl_id] = {"idem": idem, "task_id": task_id, "public": public}
            return self.response(**public)
        if path.startswith("/v1/downloads/"):
            parts = path.split("/")
            dl_id = parts[3]
            if dl_id not in self.downloads:
                return self.response(404, detail="Download not found")
            record = self.downloads[dl_id]
            if path.endswith("/links"):
                task_id = record["task_id"]
                url = f"{request.url.scheme}://{request.url.host}/v1/downloads/{dl_id}/files/{task_id}"
                return self.response(
                    expires_at=record["public"]["expires_at"],
                    artifacts=[
                        {
                            "artifact_id": task_id,
                            "url": url,
                            "requires_api_key": True,
                            "size_bytes": len(ARCHIVE),
                            "sha256": hashlib.sha256(ARCHIVE).hexdigest(),
                        }
                    ],
                )
            if "/files/" in path:
                return httpx.Response(200, content=ARCHIVE)
            return self.response(**record["public"])
        return self.response(404, detail="Unknown mock route")


def mock_client():
    api = MockAPI()
    client = DataPanel(
        "demo-only-not-a-real-key",
        "https://demo.datapanel.invalid",
        transport=httpx.MockTransport(api),
        allow_writes=True,
        sleep=lambda _: None,
    )
    return client, api
