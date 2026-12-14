import json,numpy as np,pandas as pd,matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
plt.rcParams["font.sans-serif"]=["Microsoft YaHei","DejaVu Sans"]; plt.rcParams["axes.unicode_minus"]=False
P=json.load(open("frozen.json"))["params"]; o=json.load(open("oos_result.json")); x=o["results"][0]
fig,ax=plt.subplots(2,1,figsize=(12,7),sharex=True,gridspec_kw={"height_ratios":[3,2]})
days=pd.to_datetime([(x["day0"]+i)*86400 for i in range(len(o["btc_close"]))],unit="s")
for c,lab,col in (("6.5","扣费 2.5bp + 滑点 4bp（主口径）","C0"),("2.5","只扣费 2.5bp","C1")):
    s=x["cost"][c]; ax[0].plot(days,np.cumsum(s["daily"])/100,color=col,label=f"{lab}: {s['total_bps']/100:+.1f}%  夏普 {s['sharpe']:.2f}  回撤 {s['maxdd_bps']/100:.1f}%  开仓 {s['trades']} 次")
ax[0].axhline(0,color="gray",lw=.8); ax[0].legend(); ax[0].grid(alpha=.3); ax[0].set_ylabel("累计收益 %（1倍名义，不复利，含资金费）")
ax[0].set_title(f"BTCUSDT 永续 布林趋势 样本外 {days[0]:%Y-%m-%d} ~ {days[-1]:%m-%d}（4小时线, N={P[1]}, k={P[2]}, 反向突破才换向）")
ax[1].plot(days,o["btc_close"],color="black"); ax[1].set_ylabel("BTC 价格"); ax[1].grid(alpha=.3)
fig.tight_layout(); fig.savefig("oos_curve.png",dpi=130)
for c,s in x["cost"].items(): print(c,{k:v for k,v in s.items() if k!="daily"})
print("btc",o["btc_close"][0],o["btc_close"][-1])
d=np.array(x["cost"]["6.5"]["daily"]); i=np.argsort(-np.abs(d))[:3]; print([(str(days[j].date()),round(d[j])) for j in i])
