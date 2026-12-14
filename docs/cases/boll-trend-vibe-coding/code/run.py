import os,sys,json,time,uuid,hashlib,urllib.request,urllib.error,pathlib
H=pathlib.Path(__file__).parent; stage=sys.argv[1]; SP=H/f"{stage}_state.json"
S=json.loads(SP.read_text()) if SP.exists() else {}
def save(): SP.write_text(json.dumps(S,indent=1))
class N(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*a): return None
op=urllib.request.build_opener(N)
def api(method,path,body=None,extra={},raw=False):
    h={"X-API-Key":os.environ["DP_KEY"],"User-Agent":"datapanel-client/1.0",**extra}; data=None
    if body is not None: data=json.dumps(body).encode(); h["Content-Type"]="application/json"
    try:
        with op.open(urllib.request.Request("https://datapanel.dev"+path,data=data,headers=h,method=method),timeout=120) as r: b=r.read(50_000_000)
    except urllib.error.HTTPError as e:
        print(method,path,"HTTP",e.code,e.read(800).decode("utf-8","replace")); sys.exit(1)
    return b if raw else json.loads(b)
def step(k,fn):
    if k not in S: S[k]=fn(); save()
    return S[k]
SEG={"train":("2023-01-01","2025-06-01","2023-02-01","2025-06-01"),"val":("2025-05-01","2026-06-01","2025-06-01","2026-06-01"),"oos":("2026-05-01","2026-09-01","2026-06-01","2026-09-01")}
load,lend,ev,end=SEG[stage]
if stage=="train":
    combos=[[tf,n,k,ex] for tf in (5,15,60,240) for n in (20,40,80,120) for k in (1.5,2.0,2.5,3.0) for ex in ("mid","rev")]
elif stage=="val": combos=json.loads((H/"candidates.json").read_text())
else: combos=[json.loads((H/"frozen.json").read_text())["params"]]
cfg=dict(eval_start=ev+"T00:00:00+00:00",eval_end=end+"T00:00:00+00:00",combos=combos,costs=[6.5,2.5],daily=stage!="train")
code=(H/"job.py").read_text().replace("__CFG__",repr(cfg))
src=step("source",lambda:api("POST","/v1/compute/sources",{"filename":f"boll_{stage}.py","content":code}))
sel=step("selection",lambda:api("POST","/v1/compute/data-selections/multi",{"market":"binance_usdt_swap","data_type":"bar_1m_raw","symbols":["btc_usdt"],"start":load+"T00:00:00Z","end":lend+"T00:00:00Z"}))
q=step("quote",lambda:api("POST","/v1/compute/quotes",{"workspace_id":"default","kind":"backtest","profile":"cpu-rootless-v1","source_artifact_id":src["id"],"dataset_snapshot_id":sel["id"],"max_wall_seconds":3600,"max_credits":"3"}))
step("request",lambda:{"idem":f"boll-{stage}-"+uuid.uuid4().hex,"body":{"workspace_id":"default","quote_id":q["quote_id"],"source_artifact_id":src["id"],"dataset_snapshot_id":sel["id"],"resource_profile":"cpu-rootless-v1","kind":"backtest","wall_seconds":3600}})
job=step("submit",lambda:api("POST","/v1/compute/jobs",S["request"]["body"],{"Idempotency-Key":S["request"]["idem"]}))
jid=job.get("job_id") or job["id"]; print("job",jid,"charged_max",q.get("maximum_charged_credits"),flush=True)
last=None
for i in range(720):
    j=api("GET",f"/v1/compute/jobs/{jid}"); cur=(j["status"],(j.get("progress") or {}).get("stage"))
    if cur!=last: print(*cur,flush=True); last=cur
    if j["status"] in ("SUCCEEDED","FAILED","CANCELLED","TIMED_OUT","EXPIRED"): break
    time.sleep(10)
S["job"]=j; save()
if j["status"]!="SUCCEEDED":
    print({k:j.get(k) for k in ("status","diagnostic","error")}); print(api("GET",f"/v1/compute/jobs/{jid}/logs",raw=True)[-2000:]); sys.exit(2)
aid=j["result_artifact_id"]; meta=api("GET",f"/v1/compute/artifacts/{aid}")
ex=step("export",lambda:api("POST",f"/v1/compute/artifacts/{aid}/exports")); eid=ex.get("export_id") or ex["id"]
for i in range(60):
    e=api("GET",f"/v1/compute/exports/{eid}"); st=str(e.get("status") or e.get("state")).lower()
    if st in ("ready","succeeded","failed","expired"): break
    time.sleep(5)
b=api("GET",f"/v1/compute/exports/{eid}/content",raw=True)
assert hashlib.sha256(b).hexdigest()==meta["sha256"],"sha mismatch"
(H/f"{stage}_result.json").write_bytes(b)
r=json.loads(b); print("rows",r["rows"],"missing_minutes",r["missing_minutes"],"combos",len(r["results"]),"charged",j.get("charged_credits"))
