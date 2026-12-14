"""Run all three strategies on synthetic data. No network, no API key."""

import gzip
import json
import math
import os
import random
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from build import STRATEGIES, bundle


def make_input(root, symbols, hours=1500):
    (root / "data").mkdir(parents=True)
    rng, market, files = random.Random(7), 0.0, []
    start = datetime(2025, 1, 1, tzinfo=timezone.utc)
    paths = {s: [] for s in symbols}
    for h in range(hours):
        market += rng.gauss(0, 0.004)
        for i, s in enumerate(symbols):
            price = 100 * (i + 1) * math.exp(market + rng.gauss(0, 0.003))
            paths[s].append(f"{(start + timedelta(hours=h)).isoformat()},{price:.6f}")
    for i, s in enumerate(symbols):
        name = f"data/part-{i:04d}.csv.gz"
        (root / name).write_bytes(gzip.compress(("timestamp,close\n" + "\n".join(paths[s])).encode()))
        files.append({"name": name, "symbol": s})
    (root / "manifest.json").write_text(json.dumps({"files": files}))


def run(name, symbols):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "input"
        make_input(root, symbols)
        program = Path(tmp) / f"{name}.py"
        program.write_text(bundle(name), encoding="utf-8")
        done = subprocess.run([sys.executable, "-B", str(program)],
                              env={**os.environ, "DEMO_INPUT": str(root)},
                              capture_output=True, text=True, timeout=300)
        if done.returncode:
            raise SystemExit(f"{name} failed: {done.stderr}")
        return json.loads(done.stdout)


if __name__ == "__main__":
    cases = {"trend_single": ["btc_usdt"], "pair_spread": ["btc_usdt", "eth_usdt"],
             "cross_section": [f"coin{i}_usdt" for i in range(8)]}
    for name in STRATEGIES:
        result = run(name, cases[name])
        assert result["holdout"]["bars"] > 100
        print(name, result["selected"], result["holdout"])
