"""User-owned datasets: chunked upload, readiness polling and compute snapshots.

Upload any table (CSV, CSV.GZ or Parquet, up to 256 MiB and 255 columns), wait until the
service has converted it, then freeze it as a ``dataset_snapshot_id`` and run the official
LightGBM / MLP templates or your own script on the ``cpu-rootless-v2`` profile.
Guide and data terms: https://datapanel.dev/developers.html#own-data

    from datapanel_agent import DataPanel
    with DataPanel(os.environ["DATAPANEL_API_KEY"], allow_writes=True) as client:
        dataset = client.upload_dataset("sensors.csv")
        client.wait_dataset_ready(dataset["dataset_id"])
        snapshot = client.dataset_snapshot(dataset["dataset_id"])

Command line: ``datapanel-datasets upload|list|show|delete|snapshot`` (key from the
``DATAPANEL_API_KEY`` environment variable).
"""

import argparse
import hashlib
import json
import math
import os
import sys
import uuid
from decimal import Decimal
from pathlib import Path

from .client import APIError, DataPanel, identifier, redact

PART_SIZE = 1024 * 1024
MAX_UPLOAD_BYTES = 256 * 1024 * 1024
MAX_COLUMNS = 255
FORMATS = ("csv", "csv.gz", "parquet")
PROFILE = "cpu-rootless-v2"
INPUT_FILE = "data/part-0000.parquet"
ROW_INDEX_COLUMN = "__dp_row"
PENDING = {"processing", "transferring"}


class DatasetFailed(RuntimeError):
    """The service could not convert or transfer the dataset; see ``detail['error']``."""

    def __init__(self, detail):
        self.detail = detail
        message = detail.get("error") or detail.get("status_message") or "Dataset failed"
        super().__init__(f"Dataset {detail.get('dataset_id', '?')} failed: {message}")


def detect_format(path, declared=None):
    """Return ``csv``, ``csv.gz`` or ``parquet`` from the file name, checked against its
    leading bytes so a mislabelled file fails locally instead of after upload."""
    path = Path(path)
    with path.open("rb") as stream:
        head = stream.read(4)
    sniffed = "parquet" if head == b"PAR1" else "csv.gz" if head[:2] == b"\x1f\x8b" else "csv"
    name = path.name.lower()
    if declared is not None:
        if declared not in FORMATS:
            raise ValueError("Format must be one of: " + ", ".join(FORMATS))
        guess = declared
    elif name.endswith((".parquet", ".pq")):
        guess = "parquet"
    elif name.endswith((".csv.gz", ".gz")):
        guess = "csv.gz"
    elif name.endswith(".csv"):
        guess = "csv"
    else:
        guess = sniffed
    if guess != sniffed:
        raise ValueError(f"File content looks like {sniffed}, not {guess}")
    return guess


def _file_digest(path):
    sha = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(PART_SIZE), b""):
            sha.update(chunk)
    return sha.hexdigest()


def _dataset_path(dataset_id, suffix=""):
    return f"/v1/datasets/{identifier(dataset_id)}{suffix}"


def list_datasets(client):
    """``{"datasets": [...], "quota": {...}, "formats": [...], ...}`` for this account."""
    return client.request("GET", "/v1/datasets")


def get_dataset(client, dataset_id):
    """Status, schema, per-column statistics and up to 20 sample rows."""
    return client.request("GET", _dataset_path(dataset_id))


def delete_dataset(client, dataset_id):
    """Remove every stored copy. Results of finished jobs stay as your job outputs."""
    return client.request("DELETE", _dataset_path(dataset_id))


def create_snapshot(client, dataset_id):
    """Freeze a ready dataset; returns ``dataset_snapshot_id`` for sources/quotes/jobs."""
    return client.request("POST", _dataset_path(dataset_id, "/snapshot"))


def upload_dataset(
    client,
    path,
    name=None,
    *,
    format=None,
    idempotency_key=None,
    progress=None,
):
    """Declare, upload in 1 MiB parts (each with its own SHA-256) and complete.

    Re-running with the same ``idempotency_key`` resumes the same dataset: parts are sent
    again (a re-sent part replaces the earlier one) and an already completed upload is
    returned unchanged. ``progress(done_parts, total_parts)`` is called after each part.
    The returned dict is the dataset view plus the ``idempotency_key`` that was used.
    """
    path = Path(path)
    size = path.stat().st_size
    if not 0 < size <= MAX_UPLOAD_BYTES:
        raise ValueError("Upload must be 1 byte .. 256 MiB")
    name = path.name if name is None else name
    if not 1 <= len(name) <= 120 or any(ord(c) < 32 for c in name):
        raise ValueError("Dataset name must be 1..120 printable characters")
    kind = detect_format(path, format)
    digest = _file_digest(path)
    key = idempotency_key or "ds-" + uuid.uuid4().hex
    try:
        created = client.request(
            "POST",
            "/v1/datasets",
            {"name": name, "format": kind, "size_bytes": size, "sha256": digest},
            idempotency_key=key,
        )
    except APIError as error:
        hints = {
            409: "Idempotency key already used for a different file; use a new key",
            413: "Dataset storage quota exceeded; delete unused datasets",
            429: "Dataset count or open-upload limit (3) reached; finish or delete uploads",
        }
        if error.status not in hints:
            raise
        raise APIError(error.status, hints[error.status], error.retry_after) from None
    dataset_id = created["dataset_id"]
    status = created.get("status")
    if status in PENDING or status == "ready":
        return {**created, "idempotency_key": key, "resumed": True}
    if status != "uploading":
        raise ValueError(f"Idempotency key belongs to a dataset that is {status}; use a new key")
    plan = created.get("upload") or {}
    part_size = plan.get("part_size", PART_SIZE)
    parts = plan.get("parts", math.ceil(size / part_size))
    if type(part_size) is not int or part_size <= 0 or parts != math.ceil(size / part_size):
        raise ValueError("Service upload plan does not match the local file size")
    with path.open("rb") as stream:
        for index in range(parts):
            block = stream.read(part_size)
            expected = part_size if index < parts - 1 else size - part_size * (parts - 1)
            if len(block) != expected:
                raise ValueError("File changed while uploading; restart with a new key")
            client.request(
                "PUT",
                _dataset_path(dataset_id, f"/parts/{index}"),
                params={"sha256": hashlib.sha256(block).hexdigest()},
                content=block,
                replay_safe=True,
            )
            if progress:
                progress(index + 1, parts)
    # The service re-checks the whole-file SHA-256 here; completing twice is harmless.
    completed = client.request("POST", _dataset_path(dataset_id, "/complete"), replay_safe=True)
    return {**completed, "idempotency_key": key, "sha256": digest, "parts": parts}


def wait_ready(client, dataset_id, *, timeout=1800, poll=10, on_update=None):
    """Poll until ``ready`` and return the detail (schema, statistics, sample rows).

    Raises ``DatasetFailed`` for ``failed`` and ``TimeoutError`` when the poll budget
    (``timeout`` seconds at ``poll`` second intervals) runs out; waiting again is safe.
    ``on_update(detail)`` is called whenever the status or transfer percentage changes.
    """
    if poll <= 0 or timeout < 0:
        raise ValueError("Poll interval must be positive and timeout non-negative")
    last = None
    polls = int(timeout // poll) + 1
    for attempt in range(polls):
        detail = get_dataset(client, dataset_id)
        state = (detail.get("status"), detail.get("transfer_percent"))
        if on_update and state != last:
            on_update(detail)
        last = state
        if detail.get("status") == "ready":
            return detail
        if detail.get("status") == "failed":
            raise DatasetFailed(detail)
        if detail.get("status") == "uploading":
            raise RuntimeError("Upload is incomplete; resume upload_dataset with the same key")
        if attempt + 1 < polls:
            client.sleep(poll)
    raise TimeoutError("Dataset still converting; wait again with the same dataset_id")


def prepare_dataset_job(
    client,
    dataset_snapshot_id,
    content,
    *,
    filename="train.py",
    profile=PROFILE,
    wall_seconds=600,
    max_usage_percent=None,
    kind="features",
):
    """Upload the program, quote it on the dataset snapshot and return the job request.

    Nothing runs until you pass ``job_request`` to ``client.submit_job``. The program reads
    ``$DP_INPUT_DIR/data/part-0000.parquet`` and prints exactly one JSON object (<= 2 MiB).
    """
    cap = None
    if max_usage_percent is not None:
        cap = Decimal(str(max_usage_percent))
        if not cap.is_finite() or not 0 < cap <= 100:
            raise ValueError("Usage cap must be a percentage in (0, 100]")
    if type(wall_seconds) is not int or not 1 <= wall_seconds <= 43200:
        raise ValueError("Wall time must be 1..43200 integer seconds")
    identifier(dataset_snapshot_id)  # validates the id before any write
    source = client.upload_source(filename, content)
    ids = {"source_artifact_id": source["id"], "dataset_snapshot_id": dataset_snapshot_id}
    quote = client.quote(
        {
            "workspace_id": "default",
            "kind": kind,
            "profile": profile,
            "max_wall_seconds": wall_seconds,
            **ids,
        }
    )
    if quote.get("fits_remaining") is False:
        raise ValueError("Quote exceeds the remaining weekly compute usage")
    if cap is not None and Decimal(str(quote.get("max_usage_percent", 0))) > cap:
        raise ValueError("Quote exceeds the explicit usage cap")
    job = {
        "workspace_id": "default",
        "quote_id": quote.get("quote_id") or quote["id"],
        "resource_profile": profile,
        "kind": kind,
        "wall_seconds": wall_seconds,
        **ids,
    }
    return {"source": source, "quote": quote, "job_request": job}


def _emit(payload):
    print(json.dumps(redact(payload), ensure_ascii=False, indent=2))


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="datapanel-datasets",
        description="Upload and manage your own datasets (key from DATAPANEL_API_KEY).",
    )
    sub = parser.add_subparsers(dest="command", required=True)
    up = sub.add_parser("upload", help="Upload a CSV, CSV.GZ or Parquet file")
    up.add_argument("path", type=Path)
    up.add_argument("--name")
    up.add_argument("--format", choices=FORMATS)
    up.add_argument("--idempotency-key", help="Reuse to resume an interrupted upload")
    up.add_argument("--wait", action="store_true", help="Poll until the dataset is ready")
    up.add_argument("--timeout", type=float, default=1800)
    sub.add_parser("list", help="List datasets and storage quota")
    show = sub.add_parser("show", help="Status, schema, statistics and sample rows")
    show.add_argument("dataset_id")
    show.add_argument("--wait", action="store_true", help="Poll until the dataset is ready")
    show.add_argument("--timeout", type=float, default=1800)
    rm = sub.add_parser("delete", help="Delete every stored copy of a dataset")
    rm.add_argument("dataset_id")
    rm.add_argument("--yes", action="store_true", help="Confirm deletion")
    snap = sub.add_parser("snapshot", help="Freeze a ready dataset for compute jobs")
    snap.add_argument("dataset_id")
    args = parser.parse_args(argv)
    if args.command == "delete" and not args.yes:
        parser.error("Deleting removes every stored copy; repeat with --yes to confirm")
    key = os.environ.get("DATAPANEL_API_KEY", "")
    if not key:
        parser.error("Set DATAPANEL_API_KEY in the process environment")
    writes = args.command in {"upload", "delete", "snapshot"}

    def report(detail):
        percent = detail.get("transfer_percent")
        suffix = f" {percent}%" if percent is not None else ""
        print(f"{detail.get('status')}{suffix}", file=sys.stderr)

    def parts(done, total):
        print(f"part {done}/{total}", file=sys.stderr)

    client = DataPanel(
        key, os.getenv("DATAPANEL_BASE_URL", "https://datapanel.dev"), allow_writes=writes
    )
    try:
        with client:
            if args.command == "upload":
                result = upload_dataset(
                    client,
                    args.path,
                    args.name,
                    format=args.format,
                    idempotency_key=args.idempotency_key,
                    progress=parts,
                )
                if args.wait:
                    result = wait_ready(
                        client, result["dataset_id"], timeout=args.timeout, on_update=report
                    )
            elif args.command == "list":
                result = list_datasets(client)
            elif args.command == "show":
                if args.wait:
                    result = wait_ready(
                        client, args.dataset_id, timeout=args.timeout, on_update=report
                    )
                else:
                    result = get_dataset(client, args.dataset_id)
            elif args.command == "delete":
                result = delete_dataset(client, args.dataset_id)
            else:
                result = create_snapshot(client, args.dataset_id)
    except (APIError, RuntimeError, ValueError, OSError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    _emit(result)
    return 0


if __name__ == "__main__":
    sys.exit(main())
