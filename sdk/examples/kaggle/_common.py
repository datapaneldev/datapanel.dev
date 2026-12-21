"""Shared part of every demo job. run_demo.py puts this file in front of the chosen demo."""
import json
import os
import sys
import time

import numpy as np
import pyarrow.parquet as pq
import torch
import torch.nn as nn

START = time.time()
torch.manual_seed(0)
np.random.seed(0)
torch.set_num_threads(2)  # the job has two CPUs
INPUT = os.environ.get("DP_INPUT_DIR", "/input") + "/data/part-0000.parquet"
MODEL = os.environ.get("DP_OUTPUT_DIR", "/output") + "/model.bin"


def log(*parts):
    print(f"{time.time() - START:6.1f}s", *parts, file=sys.stderr, flush=True)


def load():
    table = pq.read_table(INPUT)
    split = np.array(table["split"].to_pylist())
    log("rows", table.num_rows, "columns", table.column_names)
    return table, {name: np.flatnonzero(split == name) for name in ("train", "val", "test")}


def binary(table, column, shape, dtype="uint8"):
    """A binary column holds one fixed-size array per row."""
    return np.frombuffer(b"".join(table[column].to_pylist()), dtype).reshape(-1, *shape)


def predict(net, inputs, rows, batch=512):
    net.eval()
    with torch.no_grad():
        return torch.cat([net(*(x[part] for x in inputs)) for part in torch.tensor(rows).split(batch)])


def fit(net, inputs, target, splits, loss_fn, score, epochs, batch=128, lr=2e-3, budget=240,
        decay=1e-4, augment=None):
    """Train, keep the epoch with the best validation score, stop at the time budget."""
    optimizer = torch.optim.AdamW(net.parameters(), lr, weight_decay=decay)
    train = torch.tensor(splits["train"])
    steps = epochs * -(-len(train) // batch)
    schedule = torch.optim.lr_scheduler.OneCycleLR(optimizer, lr, total_steps=steps)
    best, state, history = -np.inf, None, []
    for epoch in range(epochs):
        net.train()
        for part in train[torch.randperm(len(train))].split(batch):
            values, wanted = [x[part] for x in inputs], target[part]
            if augment:
                values, wanted = augment(values, wanted)
            loss = loss_fn(net(*values), wanted)
            optimizer.zero_grad()
            loss.backward()
            optimizer.step()
            schedule.step()
        value = float(score(predict(net, inputs, splits["val"]), target[splits["val"]]))
        history.append(round(value, 4))
        log("epoch", epoch + 1, "loss", round(float(loss.detach()), 4), "validation score", history[-1])
        if value > best:
            best, state = value, {k: v.clone() for k, v in net.state_dict().items()}
        if time.time() - START > budget:
            break
    net.load_state_dict(state)
    return history


def finish(name, net, history, test, baseline, **extra):
    """Save the weights as the model file, then print the single result JSON."""
    torch.save({"demo": name, "state_dict": net.state_dict(), **extra.pop("save", {})}, MODEL)
    print(json.dumps({
        "demo": name, "test": test, "baseline": baseline, "validation_history": history,
        "parameters": sum(p.numel() for p in net.parameters()),
        "model_bytes": os.path.getsize(MODEL), "seconds": round(time.time() - START, 1), **extra,
    }, default=float))


def accuracy(logits, wanted):
    return (logits.argmax(1) == wanted).float().mean()


def macro_f1(predicted, wanted, classes):
    values = []
    for c in range(classes):
        hit = ((predicted == c) & (wanted == c)).sum()
        values.append(2 * hit / max(1, (predicted == c).sum() + (wanted == c).sum()))
    return float(np.mean(values)), [round(float(v), 4) for v in values]


def auc(score, wanted):
    from scipy.stats import rankdata

    ranks, positive = rankdata(score), np.asarray(wanted) == 1
    n = positive.sum()
    return float((ranks[positive].sum() - n * (n + 1) / 2) / (n * (len(ranks) - n)))
