import gzip
import hashlib
import importlib.util
import json
import py_compile
from pathlib import Path

import httpx
import pytest

from datapanel_agent import datasets
from datapanel_agent.client import APIError, DataPanel
from datapanel_agent.datasets import (
    PART_SIZE,
    DatasetFailed,
    create_snapshot,
    delete_dataset,
    detect_format,
    get_dataset,
    list_datasets,
    prepare_dataset_job,
    upload_dataset,
    wait_ready,
)

KEY = "private-test-key"
DATASET = "0123456789abcdef0123456789abcdef"
EXAMPLES = Path(__file__).parents[1] / "examples/datasets"


class FakeDatasets:
    """Minimal stand-in for the /v1/datasets contract (1 MiB parts, per-part SHA-256)."""

    def __init__(self, *, created_status="uploading", fail_part_once=None, details=()):
        self.calls, self.parts, self.declared = [], {}, None
        self.created_status, self.fail_part_once = created_status, fail_part_once
        self.details = list(details)
        self.jobs = []

    def __call__(self, request):
        assert request.headers.get("X-API-Key") == KEY
        path, method = request.url.path, request.method
        self.calls.append((method, path, request.headers.get("Idempotency-Key")))
        if (method, path) == ("POST", "/v1/datasets"):
            self.declared = json.loads(request.content)
            size = self.declared["size_bytes"]
            parts = (size + PART_SIZE - 1) // PART_SIZE
            return httpx.Response(
                201,
                json={
                    "dataset_id": DATASET,
                    "status": self.created_status,
                    "upload": {"part_size": PART_SIZE, "parts": parts, "received_parts": 0},
                },
            )
        if method == "PUT" and path.startswith(f"/v1/datasets/{DATASET}/parts/"):
            index = int(path.rsplit("/", 1)[1])
            assert request.headers["Content-Type"] == "application/octet-stream"
            if self.fail_part_once == index:
                self.fail_part_once = None
                return httpx.Response(503)
            body = request.content
            if hashlib.sha256(body).hexdigest() != request.url.params["sha256"]:
                return httpx.Response(422)
            self.parts[index] = body
            return httpx.Response(200, json={"part": index, "received_parts": len(self.parts)})
        if (method, path) == ("POST", f"/v1/datasets/{DATASET}/complete"):
            whole = b"".join(self.parts[i] for i in sorted(self.parts))
            if hashlib.sha256(whole).hexdigest() != self.declared["sha256"]:
                return httpx.Response(422)
            return httpx.Response(200, json={"dataset_id": DATASET, "status": "processing"})
        if (method, path) == ("GET", f"/v1/datasets/{DATASET}"):
            return httpx.Response(200, json=self.details.pop(0))
        if (method, path) == ("GET", "/v1/datasets"):
            return httpx.Response(200, json={"datasets": [], "quota": {"used_percent": 0.0}})
        if (method, path) == ("DELETE", f"/v1/datasets/{DATASET}"):
            return httpx.Response(200, json={"dataset_id": DATASET, "status": "deleted"})
        if (method, path) == ("POST", f"/v1/datasets/{DATASET}/snapshot"):
            return httpx.Response(
                200,
                json={
                    "dataset_snapshot_id": "snap_1",
                    "dataset_id": DATASET,
                    "execution_profiles": ["cpu-rootless-v2"],
                },
            )
        if (method, path) == ("POST", "/v1/compute/sources"):
            return httpx.Response(200, json={"id": "src_1"})
        if (method, path) == ("POST", "/v1/compute/quotes"):
            self.jobs.append(json.loads(request.content))
            return httpx.Response(200, json={"quote_id": "q_1", "max_usage_percent": 2.5})
        return httpx.Response(404)


def client_for(handler, **kwargs):
    return DataPanel(
        KEY,
        "https://api.example",
        transport=httpx.MockTransport(handler),
        sleep=lambda _: None,
        **kwargs,
    )


def write(path, data):
    path.write_bytes(data)
    return path


def test_detect_format_uses_name_and_checks_content(tmp_path):
    csv = write(tmp_path / "a.csv", b"x,y\n1,2\n")
    gz = write(tmp_path / "a.csv.gz", gzip.compress(b"x\n1\n"))
    pq = write(tmp_path / "a.parquet", b"PAR1" + b"\0" * 8 + b"PAR1")
    unnamed = write(tmp_path / "blob", b"PAR1....")
    assert [detect_format(p) for p in (csv, gz, pq, unnamed)] == [
        "csv",
        "csv.gz",
        "parquet",
        "parquet",
    ]
    with pytest.raises(ValueError, match="looks like csv"):
        detect_format(write(tmp_path / "b.parquet", b"x,y\n"))
    with pytest.raises(ValueError, match="looks like csv.gz"):
        detect_format(gz, "csv")
    with pytest.raises(ValueError, match="Format must be"):
        detect_format(csv, "xlsx")


def test_upload_sends_exact_parts_with_digests_then_completes(tmp_path):
    data = bytes(range(256)) * (PART_SIZE * 5 // 512)  # 2.5 MiB -> 3 parts
    path = write(tmp_path / "sensors.csv", data)
    api, progress = FakeDatasets(), []
    with client_for(api, allow_writes=True) as client:
        result = upload_dataset(client, path, progress=lambda d, t: progress.append((d, t)))
    assert api.declared == {
        "name": "sensors.csv",
        "format": "csv",
        "size_bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
    }
    assert [len(api.parts[i]) for i in range(3)] == [PART_SIZE, PART_SIZE, PART_SIZE // 2]
    assert progress == [(1, 3), (2, 3), (3, 3)]
    assert result["status"] == "processing" and result["parts"] == 3
    create_key = api.calls[0][2]
    assert create_key == result["idempotency_key"] and create_key.startswith("ds-")
    # Only the declaration carries the idempotency key; parts and completion are replay-safe.
    assert all(call[2] is None for call in api.calls[1:])
    assert api.calls[-1][:2] == ("POST", f"/v1/datasets/{DATASET}/complete")


def test_failed_part_is_resent_with_identical_bytes(tmp_path):
    data = b"a,b\n" + b"1,2\n" * (PART_SIZE // 2)
    api = FakeDatasets(fail_part_once=1)
    with client_for(api, allow_writes=True) as client:
        upload_dataset(client, write(tmp_path / "d.csv", data), "my-data")
    put_calls = [c for c in api.calls if c[0] == "PUT"]
    assert [c[1].rsplit("/", 1)[1] for c in put_calls] == ["0", "1", "1", "2"]
    assert b"".join(api.parts[i] for i in sorted(api.parts)) == data
    assert api.declared["name"] == "my-data"


def test_resumed_key_for_finished_upload_sends_no_parts(tmp_path):
    api = FakeDatasets(created_status="transferring")
    with client_for(api, allow_writes=True) as client:
        result = upload_dataset(
            client, write(tmp_path / "d.csv", b"x\n1\n"), idempotency_key="k" * 12
        )
    assert result["resumed"] is True and result["idempotency_key"] == "k" * 12
    assert [c[0] for c in api.calls] == ["POST"]


@pytest.mark.parametrize("status", ["failed", "deleted"])
def test_key_of_dead_dataset_requires_a_new_key(tmp_path, status):
    with client_for(FakeDatasets(created_status=status), allow_writes=True) as client:
        with pytest.raises(ValueError, match="new key"):
            upload_dataset(client, write(tmp_path / "d.csv", b"x\n1\n"))


def test_quota_refusal_explains_dataset_limits(tmp_path):
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(429, headers={"Retry-After": "3600"}, json={"detail": KEY})

    with client_for(handler, allow_writes=True) as client:
        with pytest.raises(APIError, match="open-upload limit") as error:
            upload_dataset(client, write(tmp_path / "d.csv", b"x\n1\n"))
    assert len(calls) == 1 and error.value.retry_after == 3600 and KEY not in str(error.value)


def test_upload_limits_and_read_only_client(tmp_path):
    api = FakeDatasets()
    with client_for(api, allow_writes=True) as client:
        with pytest.raises(ValueError, match="256 MiB"):
            upload_dataset(client, write(tmp_path / "empty.csv", b""))
        big = tmp_path / "big.csv"
        with big.open("wb") as stream:
            stream.truncate(datasets.MAX_UPLOAD_BYTES + 1)  # sparse; no real disk use
        with pytest.raises(ValueError, match="256 MiB"):
            upload_dataset(client, big)
        with pytest.raises(ValueError, match="name"):
            upload_dataset(client, write(tmp_path / "x.csv", b"x\n"), "bad\nname")
    assert api.calls == []
    with client_for(api) as client:
        with pytest.raises(PermissionError):
            upload_dataset(client, write(tmp_path / "y.csv", b"x\n1\n"))


def test_wait_ready_reports_progress_and_returns_detail():
    details = [
        {"dataset_id": DATASET, "status": "processing"},
        {"dataset_id": DATASET, "status": "processing"},
        {"dataset_id": DATASET, "status": "transferring", "transfer_percent": 40.0},
        {"dataset_id": DATASET, "status": "ready", "schema": [{"name": "label"}], "rows": 9},
    ]
    seen, slept = [], []
    api = FakeDatasets(details=details)
    client = client_for(api)
    client.sleep = slept.append
    with client:
        detail = wait_ready(client, DATASET, poll=5, on_update=seen.append)
    assert detail["rows"] == 9
    assert [d["status"] for d in seen] == ["processing", "transferring", "ready"]
    assert slept == [5, 5, 5]


def test_wait_ready_raises_service_error_and_timeout():
    failed = {"dataset_id": DATASET, "status": "failed", "error": "Column 3 is nested"}
    with client_for(FakeDatasets(details=[failed])) as client:
        with pytest.raises(DatasetFailed, match="nested") as error:
            wait_ready(client, DATASET)
    assert error.value.detail["status"] == "failed"
    busy = [{"dataset_id": DATASET, "status": "processing"}] * 3
    with client_for(FakeDatasets(details=busy)) as client:
        with pytest.raises(TimeoutError):
            wait_ready(client, DATASET, timeout=20, poll=10)
    with client_for(FakeDatasets(details=[{"status": "uploading"}])) as client:
        with pytest.raises(RuntimeError, match="incomplete"):
            wait_ready(client, DATASET)


def test_list_get_delete_snapshot_and_id_validation():
    api = FakeDatasets(details=[{"dataset_id": DATASET, "status": "ready"}])
    with client_for(api, allow_writes=True) as client:
        assert "datasets" in list_datasets(client)
        assert get_dataset(client, DATASET)["status"] == "ready"
        assert create_snapshot(client, DATASET)["dataset_snapshot_id"] == "snap_1"
        assert delete_dataset(client, DATASET)["status"] == "deleted"
        assert client.dataset_snapshot(DATASET)["dataset_id"] == DATASET
        for bad in ("../x", "a/b", ""):
            with pytest.raises(ValueError):
                get_dataset(client, bad)
    assert [c[:2] for c in api.calls[:4]] == [
        ("GET", "/v1/datasets"),
        ("GET", f"/v1/datasets/{DATASET}"),
        ("POST", f"/v1/datasets/{DATASET}/snapshot"),
        ("DELETE", f"/v1/datasets/{DATASET}"),
    ]


def test_errors_never_echo_the_key():
    def handler(request):
        return httpx.Response(422, json={"detail": KEY})

    with client_for(handler) as client:
        with pytest.raises(APIError) as error:
            get_dataset(client, DATASET)
    assert KEY not in str(error.value)


def test_prepare_dataset_job_quotes_rootless_v2_and_enforces_cap():
    api = FakeDatasets()
    with client_for(api, allow_writes=True) as client:
        prepared = prepare_dataset_job(client, "snap_1", "print('{}')\n", max_usage_percent=5)
        assert prepared["job_request"] == {
            "workspace_id": "default",
            "quote_id": "q_1",
            "resource_profile": "cpu-rootless-v2",
            "kind": "features",
            "wall_seconds": 600,
            "source_artifact_id": "src_1",
            "dataset_snapshot_id": "snap_1",
        }
        assert api.jobs[0]["profile"] == "cpu-rootless-v2"
        with pytest.raises(ValueError, match="usage cap"):
            prepare_dataset_job(client, "snap_1", "print('{}')\n", max_usage_percent=1)
        with pytest.raises(ValueError):
            prepare_dataset_job(client, "snap/1", "print('{}')\n")


def test_cli_requires_confirmation_and_key(monkeypatch, capsys):
    with pytest.raises(SystemExit):
        datasets.main(["delete", DATASET])
    monkeypatch.delenv("DATAPANEL_API_KEY", raising=False)
    with pytest.raises(SystemExit):
        datasets.main(["list"])


def test_cli_upload_and_list(monkeypatch, tmp_path, capsys):
    api, modes = FakeDatasets(), []
    monkeypatch.setenv("DATAPANEL_API_KEY", KEY)
    monkeypatch.delenv("DATAPANEL_BASE_URL", raising=False)

    def factory(key, base, *, allow_writes):
        assert key == KEY and base == "https://datapanel.dev"
        modes.append(allow_writes)
        return client_for(api, allow_writes=allow_writes)

    monkeypatch.setattr(datasets, "DataPanel", factory)
    assert datasets.main(["upload", str(write(tmp_path / "d.csv", b"x\n1\n"))]) == 0
    out = capsys.readouterr()
    assert json.loads(out.out)["dataset_id"] == DATASET and KEY not in out.out + out.err
    assert datasets.main(["list"]) == 0
    assert "datasets" in json.loads(capsys.readouterr().out)
    assert datasets.main(["snapshot", DATASET]) == 0
    # Only commands that change account state get a write-enabled client.
    assert modes == [True, False, True]


def test_templates_compile_and_example_sets_config():
    for name in ("lgbm_tabular.py", "mlp_tabular.py"):
        py_compile.compile(str(EXAMPLES / name), doraise=True)
    spec = importlib.util.spec_from_file_location("train_own_data", EXAMPLES / "train_own_data.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    for template in ("lgbm", "mlp"):
        source = module.configure(template, "fault", ["machine_id"])
        assert '"target": "fault"' in source and '"exclude": ["machine_id"]' in source
        compile(source, template, "exec")


def test_demo_table_is_deterministic(tmp_path):
    spec = importlib.util.spec_from_file_location("train_own_data", EXAMPLES / "train_own_data.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    a = module.demo_csv(tmp_path / "a.csv", rows=200).read_bytes()
    b = module.demo_csv(tmp_path / "b.csv", rows=200).read_bytes()
    assert a == b and a.startswith(b"machine_id,reading_time,") and a.count(b"\n") == 201
    assert detect_format(tmp_path / "a.csv") == "csv"
