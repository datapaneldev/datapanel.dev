import json,hashlib,sys
v=json.load(open("val_result.json"))["results"]; t={tuple(x["p"]):x["cost"]["6.5"] for x in json.load(open("train_result.json"))["results"]}
for x in v: s=x["cost"]["6.5"]; print(x["p"],"train_sh",t[tuple(x["p"])]["sharpe"],"val",s["sharpe"],s["total_bps"],s["trades"],s["maxdd_bps"])
best=max(v,key=lambda x:x["cost"]["6.5"]["sharpe"])
if best["cost"]["6.5"]["total_bps"]<=0: sys.exit("NO VAL CANDIDATE")
fz=json.dumps({"params":best["p"],"rule":"top10 train sharpe then best val sharpe","cost_bps_per_side":6.5,"split":{"train":"2023-02..2025-05","val":"2025-06..2026-05","oos":"2026-06..2026-09"},"job_sha256":hashlib.sha256(open("job.py","rb").read()).hexdigest()},sort_keys=True)
open("frozen.json","x").write(fz); print("frozen",fz,hashlib.sha256(fz.encode()).hexdigest())
