import json, pathlib, sys, csv, gzip, io, math, hashlib
from datetime import datetime
CFG = __CFG__
root = pathlib.Path("/input"); man = json.loads((root/"manifest.json").read_text())
rows = {}
for item in man["files"]:
    raw = (root/item["name"]).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == item["sha256"]
    text = gzip.decompress(raw).decode() if raw[:2] == b"\x1f\x8b" else raw.decode()
    r = csv.reader(io.StringIO(text)); h = next(r); it, ic, ifr = h.index("timestamp"), h.index("close"), h.index("fr")
    for x in r:
        if x[ic]:
            t = int(datetime.fromisoformat(x[it]).timestamp())
            rows[t] = (float(x[ic]), float(x[ifr]) if x[ifr] else 0.0)
ts = sorted(rows); ev = int(datetime.fromisoformat(CFG["eval_start"]).timestamp()); end = int(datetime.fromisoformat(CFG["eval_end"]).timestamp())
print("rows", len(ts), file=sys.stderr)
def bars(tf):
    step = tf*60; out = []; key = None
    for t in ts:
        k = t//step; c, f = rows[t]
        if k != key: out.append([k*step, c, 0.0]); key = k
        else: out[-1][1] = c
        if t % 28800 == 0: out[-1][2] += f
    return out
def bands(c, n):
    s = q = 0.0; out = [None]*len(c)
    for i, v in enumerate(c):
        s += v; q += v*v
        if i >= n: s -= c[i-n]; q -= c[i-n]**2
        if i % 5000 == 0 and i >= n: s = math.fsum(c[i-n+1:i+1]); q = math.fsum(a*a for a in c[i-n+1:i+1])
        if i >= n-1: m = s/n; out[i] = (m, math.sqrt(max(q/n-m*m, 0.0)))
    return out
def run(B, bd, k, ex, cost, step):
    pos = 0; prev = None; days = {}; trades = 0; turn = 0
    for i, (t, c, fr) in enumerate(B):
        if t < ev or t >= end: prev = c; continue
        pnl = 0.0
        if pos and prev: pnl = pos*(c/prev-1) - pos*fr
        new = pos; b = bd[i]
        if b:
            m, sd = b
            if c > m+k*sd: new = 1
            elif c < m-k*sd: new = -1
            elif ex == "mid" and ((pos == 1 and c < m) or (pos == -1 and c > m)): new = 0
        if i == len(B)-1 or B[i+1][0] >= end: new = 0
        if new != pos:
            pnl -= abs(new-pos)*cost/1e4; turn += abs(new-pos)
            if new: trades += 1
            pos = new
        prev = c; d = t//86400; days[d] = days.get(d, 0.0)+pnl
    keys = sorted(days); v = [days[d]*1e4 for d in keys]; n = len(v); mu = sum(v)/n
    sd = math.sqrt(sum((a-mu)**2 for a in v)/max(n-1, 1)); cum = peak = dd = 0.0
    for a in v: cum += a; peak = max(peak, cum); dd = max(dd, peak-cum)
    return keys, v, dict(days=n, trades=trades, turnover=turn, total_bps=round(cum, 1), sharpe=round(mu/sd*math.sqrt(365), 3) if sd else 0.0, maxdd_bps=round(dd, 1))
out = {"rows": len(ts), "first": ts[0], "last": ts[-1], "missing_minutes": (ts[-1]-ts[0])//60+1-len(ts), "results": []}
cb = {}; cd = {}
for tf, n, k, ex in CFG["combos"]:
    if tf not in cb: cb[tf] = bars(tf)
    if (tf, n) not in cd: cd[(tf, n)] = bands([x[1] for x in cb[tf]], n)
    r = {"p": [tf, n, k, ex], "cost": {}}
    for cost in CFG["costs"]:
        keys, v, st = run(cb[tf], cd[(tf, n)], k, ex, cost, tf*60)
        if CFG["daily"]: st["daily"] = [round(a, 2) for a in v]; r["day0"] = keys[0]
        r["cost"][str(cost)] = st
    out["results"].append(r)
px = {}
for t in ts:
    if ev <= t < end: px[t//86400] = rows[t][0]
out["btc_close"] = [px[d] for d in sorted(px)] if CFG["daily"] else []
print(json.dumps(out, separators=(",", ":")))
