"""Shared loader and metrics. build.py inlines this file into each uploadable program."""

import csv
import gzip
import io
import json
import math
import os
from datetime import datetime
from pathlib import Path

# The sandbox forbids extra threads; Arrow must be single-threaded before it is imported.
os.environ.setdefault("JE_ARROW_MALLOC_CONF", "background_thread:false")
os.environ.setdefault("ARROW_DEFAULT_MEMORY_POOL", "system")

INPUT = Path(os.environ.get("DEMO_INPUT", "/input"))
BAR_SECONDS = 3600  # research bar; 1-minute input is resampled to this
FEE_BPS = 5.0  # one-way cost per unit of traded notional
RESEARCH_FRACTION = 0.6  # parameters are chosen here; the rest is evaluated once


def _rows(path):
    """Yield (unix_second, close) from a Parquet (`ts_ms`, `close`) or CSV (`timestamp`, `close`) file."""
    raw = path.read_bytes()
    if raw[:4] == b"PAR1":
        import pyarrow as pa
        import pyarrow.parquet as pq
        pa.set_cpu_count(1)
        pa.set_io_thread_count(1)
        table = pq.ParquetFile(str(path), pre_buffer=False).read(columns=["ts_ms", "close"], use_threads=False)
        for ms, close in zip(table.column("ts_ms").to_pylist(), table.column("close").to_pylist()):
            if ms is not None and close is not None:
                yield int(ms) // 1000, float(close)
        return
    if raw[:2] == b"\x1f\x8b":
        raw = gzip.decompress(raw)
    for row in csv.DictReader(io.StringIO(raw.decode())):
        stamp = datetime.fromisoformat(row["timestamp"].replace("Z", "+00:00"))
        yield int(stamp.timestamp()), float(row["close"])


def load_closes():
    """Return (timestamps, {symbol: [close]}) on bars present for every symbol.

    A bar is stamped by its bucket; its close is the last 1-minute close inside it.
    """
    manifest = json.loads((INPUT / "manifest.json").read_text())
    series = {}
    for item in manifest["files"]:
        bars = series.setdefault(item["symbol"], {})
        for second, close in _rows(INPUT / item["name"]):
            if not (math.isfinite(close) and close > 0):
                raise SystemExit("Invalid close price")
            key = second // BAR_SECONDS
            if key not in bars or second >= bars[key][0]:
                bars[key] = (second, close)
    if not series:
        raise SystemExit("Empty input")
    common = sorted(set.intersection(*(set(v) for v in series.values())))
    if len(common) < 200:
        raise SystemExit("Need at least 200 common bars; select a longer range")
    return ([k * BAR_SECONDS for k in common],
            {s: [series[s][k][1] for k in common] for s in sorted(series)})


def returns_of(closes):
    return [b / a - 1 for a, b in zip(closes, closes[1:])]


def backtest(weights, returns):
    """weights[t][s] is decided at the close of bar t and earns the return t -> t+1."""
    pnl, turnover, previous = [], 0.0, {}
    for t, target in enumerate(weights[:len(next(iter(returns.values())))]):
        traded = sum(abs(target.get(s, 0.0) - previous.get(s, 0.0)) for s in returns)
        gross = sum(target.get(s, 0.0) * returns[s][t] for s in returns)
        pnl.append(gross - traded * FEE_BPS / 1e4)
        turnover += traded
        previous = target
    return pnl, turnover


def metrics(pnl, turnover):
    if len(pnl) < 2:
        return {"bars": len(pnl)}
    mean = sum(pnl) / len(pnl)
    variance = sum((x - mean) ** 2 for x in pnl) / (len(pnl) - 1)
    equity = peak = 1.0
    drawdown = 0.0
    for value in pnl:
        equity *= 1 + value
        peak = max(peak, equity)
        drawdown = max(drawdown, 1 - equity / peak)
    per_year = 365 * 86400 / BAR_SECONDS
    return {
        "bars": len(pnl),
        "net_return": round(equity - 1, 6),
        "sharpe": round(mean / math.sqrt(variance) * math.sqrt(per_year), 3) if variance else 0.0,
        "max_drawdown": round(drawdown, 6),
        "turnover": round(turnover, 2),
    }


def research(build_weights, grid, returns):
    """Pick the parameter set on the research segment, then report the holdout once."""
    split = int(len(next(iter(returns.values()))) * RESEARCH_FRACTION)
    head = {s: v[:split] for s, v in returns.items()}
    tail = {s: v[split:] for s, v in returns.items()}
    table = []
    for params in grid:
        weights = build_weights(**params)
        table.append({"params": params, "research": metrics(*backtest(weights[:split], head))})
    best = max(table, key=lambda row: row["research"].get("sharpe", -1e9))
    holdout = metrics(*backtest(build_weights(**best["params"])[split:], tail))
    return {"candidates": table, "selected": best["params"],
            "research": best["research"], "holdout": holdout,
            "assumptions": {"bar_seconds": BAR_SECONDS, "fee_bps": FEE_BPS,
                            "funding_and_slippage": "not modelled"}}
