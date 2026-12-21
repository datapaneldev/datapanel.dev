"""DataPanel template: LightGBM on your own uploaded dataset (any industry).

Edit the CONFIG block, then submit this file with a dataset_snapshot_id from
POST /v1/datasets/{dataset_id}/snapshot. Rows keep their upload order; column
__dp_row is the original row number. The split is ordered (no shuffling), so
put rows in time order if the data has a time dimension.
"""
import json, os, time

CONFIG = {
    "target": "label",            # column to predict
    "task": "auto",               # auto | binary | multiclass | regression
    "features": None,             # None = every other numeric/bool column
    "exclude": [],                # columns never used as features (ids, timestamps, leakage)
    "split": [0.7, 0.15, 0.15],   # ordered train / validation / test fractions
    "params": {"learning_rate": 0.05, "num_leaves": 31, "min_data_in_leaf": 20, "feature_fraction": 0.9},
    "rounds": 2000, "early_stopping": 100, "save_model": True,
}

import numpy as np, pyarrow.parquet as pq, lightgbm as lgb

def load():
    base = os.environ.get("DP_INPUT_DIR", "/input")
    return pq.read_table(os.path.join(base, "data", "part-0000.parquet")).to_pandas()

def pick(df, c):
    skip = {c["target"], "__dp_row", *c["exclude"]}
    if c["features"]:
        return list(c["features"])
    return [k for k in df.columns if k not in skip and (df[k].dtype.kind in "biuf")]

def task_of(y, c):
    if c["task"] != "auto":
        return c["task"]
    u = np.unique(y[~np.isnan(y)])
    return "binary" if len(u) == 2 else "multiclass" if len(u) <= 20 and np.all(u == u.astype(int)) else "regression"

def metrics(task, y, p):
    from sklearn import metrics as M
    if task == "binary":
        return {"auc": M.roc_auc_score(y, p), "logloss": M.log_loss(y, np.clip(p, 1e-7, 1 - 1e-7)), "accuracy": M.accuracy_score(y, p > 0.5)}
    if task == "multiclass":
        return {"logloss": M.log_loss(y, p, labels=np.arange(p.shape[1])), "accuracy": M.accuracy_score(y, p.argmax(1))}
    return {"rmse": float(np.sqrt(M.mean_squared_error(y, p))), "mae": M.mean_absolute_error(y, p), "r2": M.r2_score(y, p)}

def main():
    t0 = time.time(); c = CONFIG; df = load()
    df = df[df[c["target"]].notna()]
    feats = pick(df, c); X = df[feats].astype("float32").to_numpy(); y = df[c["target"]].astype("float64").to_numpy()
    task = task_of(y, c); n = len(df); a = int(n * c["split"][0]); b = int(n * (c["split"][0] + c["split"][1]))
    if task == "binary":
        classes = np.unique(y); y = (y == classes[1]).astype(int)
    params = {"objective": task, "verbose": -1, "num_threads": 2, "seed": 0, "deterministic": True, **c["params"]}
    if task == "multiclass":
        classes = np.unique(y); y = np.searchsorted(classes, y); params["num_class"] = len(classes)
    tr, va = lgb.Dataset(X[:a], y[:a], feature_name=feats), lgb.Dataset(X[a:b], y[a:b], feature_name=feats)
    m = lgb.train(params, tr, c["rounds"], valid_sets=[va], callbacks=[lgb.early_stopping(c["early_stopping"], verbose=False)])
    res = {"template": "lgbm-tabular-v1", "task": task, "rows": {"train": a, "validation": b - a, "test": n - b},
           "features": feats, "best_iteration": m.best_iteration,
           "validation": metrics(task, y[a:b], m.predict(X[a:b], num_iteration=m.best_iteration)),
           "test": metrics(task, y[b:], m.predict(X[b:], num_iteration=m.best_iteration)) if n > b else None,
           "importance_gain": dict(sorted(zip(feats, m.feature_importance("gain").round(3).tolist()), key=lambda kv: -kv[1])[:50]),
           "seconds": round(time.time() - t0, 1),
           "note": "Test metrics are computed once after early stopping on validation; do not tune on them."}
    if c["save_model"]:
        txt = m.model_to_string(num_iteration=m.best_iteration)
        res["model_text"] = txt if len(txt) < 1_800_000 else None
        res["model_note"] = "The model file of this job (model.bin) holds the full model: lgb.Booster(model_file=...)."
        with open(os.path.join(os.environ.get("DP_OUTPUT_DIR", "."), "model.bin"), "w") as f:  # up to 200 MiB
            f.write(txt)
    res = json.loads(json.dumps(res, default=float))
    out = os.environ.get("DP_OUTPUT_DIR")
    if out:
        with open(os.path.join(out, "result.json"), "w") as f:
            json.dump(res, f)
    text = json.dumps(res)
    if len(text) > 1_900_000:  # stdout is the result channel (max 2 MiB)
        res["model_text"] = None; text = json.dumps(res)
    print(text)

main()
