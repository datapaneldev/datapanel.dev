import ast
import hashlib
import json
from pathlib import Path

import httpx
import pytest

from datapanel_agent.client import DataPanel

KEY, JOB, ASSET = "private-test-key", "a" * 32, "b" * 32
DEMOS = Path(__file__).parents[1] / "examples/kaggle"
CATALOG = json.loads((DEMOS / "catalog.json").read_text(encoding="utf-8"))


def client(statuses):
    def reply(request):
        assert request.url.path == f"/v1/compute/jobs/{JOB}"
        return httpx.Response(200, json={"job_id": JOB, "status": "SUCCEEDED", "model": statuses.pop(0)})

    return DataPanel(KEY, transport=httpx.MockTransport(reply), sleep=lambda _: None)


def test_download_model_waits_until_ready(monkeypatch, tmp_path):
    saved = []
    ready = {"status": "ready", "artifact_id": ASSET, "sha256": hashlib.sha256(b"x").hexdigest()}
    monkeypatch.setattr(DataPanel, "export_private", lambda self, asset, target: saved.append((asset, target)))
    with client([{"status": "checking"}, {"status": "uploading"}, ready]) as api:
        assert api.download_model(JOB, tmp_path / "model.bin") == ready
    assert saved == [(ASSET, tmp_path / "model.bin")]


@pytest.mark.parametrize("status", ["none", "failed", "expired"])
def test_download_model_reports_missing_file(status, tmp_path):
    with client([{"status": status}]) as api, pytest.raises(RuntimeError, match=status):
        api.download_model(JOB, tmp_path / "model.bin")


@pytest.mark.parametrize("name", CATALOG["demos"])
def test_demo_is_complete(name):
    source = (DEMOS / "_common.py").read_text(encoding="utf-8") + (DEMOS / f"{name}.py").read_text(encoding="utf-8")
    ast.parse(source)
    assert f'finish("{name}"' in source
    assert len(CATALOG["demos"][name]["sha256"]) == 64
    assert f"## `{name}`" in (DEMOS / "DATASETS.md").read_text(encoding="utf-8")
    assert f"`{name}`" in (DEMOS / "README.md").read_text(encoding="utf-8")
