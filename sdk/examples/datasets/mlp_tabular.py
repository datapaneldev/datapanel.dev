"""DataPanel template: small neural network (MLP, PyTorch CPU) on your own dataset.

Same input contract as lgbm_tabular.py. Features are standardised with
statistics from the training part only; the split is ordered, never shuffled.
"""
import json, os, time

CONFIG = {
    "target": "label", "task": "auto", "features": None, "exclude": [],
    "split": [0.7, 0.15, 0.15], "hidden": [64, 32], "dropout": 0.1,
    "lr": 1e-3, "batch": 512, "epochs": 30, "patience": 4, "seed": 0,
}

import numpy as np, pyarrow.parquet as pq, torch

def main():
    t0 = time.time(); c = CONFIG; torch.manual_seed(c["seed"]); torch.set_num_threads(2)
    df = pq.read_table(os.path.join(os.environ.get("DP_INPUT_DIR", "/input"), "data", "part-0000.parquet")).to_pandas()
    df = df[df[c["target"]].notna()]
    skip = {c["target"], "__dp_row", *c["exclude"]}
    feats = c["features"] or [k for k in df.columns if k not in skip and df[k].dtype.kind in "biuf"]
    X = df[feats].astype("float32").to_numpy(); y = df[c["target"]].astype("float64").to_numpy()
    n = len(df); a = int(n * c["split"][0]); b = int(n * (c["split"][0] + c["split"][1]))
    u = np.unique(y)
    task = c["task"] if c["task"] != "auto" else ("binary" if len(u) == 2 else "multiclass" if len(u) <= 20 and np.all(u == u.astype(int)) else "regression")
    mu, sd = np.nanmean(X[:a], 0), np.nanstd(X[:a], 0) + 1e-8
    X = np.nan_to_num(np.clip((X - mu) / sd, -10, 10)).astype("float32")
    if task == "binary": y = (y == u[1]).astype("float32"); out_dim = 1; loss_fn = torch.nn.BCEWithLogitsLoss()
    elif task == "multiclass": y = np.searchsorted(u, y); out_dim = len(u); loss_fn = torch.nn.CrossEntropyLoss()
    else:
        ym, ys = y[:a].mean(), y[:a].std() + 1e-12; y = ((y - ym) / ys).astype("float32"); out_dim = 1; loss_fn = torch.nn.MSELoss()
    layers, d = [], X.shape[1]
    for h in c["hidden"]:
        layers += [torch.nn.Linear(d, h), torch.nn.ReLU(), torch.nn.Dropout(c["dropout"])]; d = h
    net = torch.nn.Sequential(*layers, torch.nn.Linear(d, out_dim)); opt = torch.optim.Adam(net.parameters(), c["lr"])
    T = lambda s: (torch.from_numpy(X[s]), torch.from_numpy(y[s]) if task == "multiclass" else torch.from_numpy(y[s]).float())
    (xa, ya), (xv, yv) = T(slice(0, a)), T(slice(a, b))
    def fwd(x): o = net(x); return o if task == "multiclass" else o.squeeze(1)
    best, bad, best_state, hist = 1e18, 0, None, []
    for ep in range(c["epochs"]):
        net.train(); perm = torch.randperm(len(xa))
        for i in range(0, len(xa), c["batch"]):
            j = perm[i:i + c["batch"]]; opt.zero_grad(); loss_fn(fwd(xa[j]), ya[j]).backward(); opt.step()
        net.eval()
        with torch.no_grad(): v = float(loss_fn(fwd(xv), yv))
        hist.append(round(v, 6))
        if v < best - 1e-6: best, bad, best_state = v, 0, {k: t.clone() for k, t in net.state_dict().items()}
        else:
            bad += 1
            if bad >= c["patience"]: break
    net.load_state_dict(best_state); net.eval()
    from sklearn import metrics as M
    def score(s):
        if s.stop <= s.start: return None
        with torch.no_grad(): o = fwd(torch.from_numpy(X[s]))
        yt = y[s]
        if task == "binary": p = torch.sigmoid(o).numpy(); return {"auc": M.roc_auc_score(yt, p), "accuracy": M.accuracy_score(yt, p > .5)}
        if task == "multiclass": return {"accuracy": M.accuracy_score(yt, o.argmax(1).numpy())}
        p = o.numpy() * ys + ym; t = yt * ys + ym; return {"rmse": float(np.sqrt(M.mean_squared_error(t, p))), "r2": M.r2_score(t, p)}
    res = {"template": "mlp-tabular-v1", "task": task, "features": feats, "rows": {"train": a, "validation": b - a, "test": n - b},
           "validation_loss_by_epoch": hist, "validation": score(slice(a, b)), "test": score(slice(b, n)),
           "scaler": {"mean": mu.tolist(), "std": sd.tolist()},
           "weights": {k: t.numpy().round(6).tolist() for k, t in net.state_dict().items()},
           "seconds": round(time.time() - t0, 1)}
    res = json.loads(json.dumps(res, default=float))
    torch.save({"state_dict": net.state_dict(), "features": feats, "mean": mu, "std": sd},
               os.path.join(os.environ.get("DP_OUTPUT_DIR", "."), "model.bin"))  # model file, up to 200 MiB
    out = os.environ.get("DP_OUTPUT_DIR")
    if out:
        with open(os.path.join(out, "result.json"), "w") as f: json.dump(res, f)
    text = json.dumps(res)
    if len(text) > 1_900_000:  # stdout is the result channel (max 2 MiB)
        res["weights"] = None; res["weights_note"] = "Weights too large for result.json; use the model file (model.bin)."; text = json.dumps(res)
    print(text)

main()
