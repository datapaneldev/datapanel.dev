import json
r=json.load(open("train_result.json"))["results"]
ok=[x for x in r if x["cost"]["6.5"]["trades"]>=30]
ok.sort(key=lambda x:-x["cost"]["6.5"]["sharpe"])
print("positive",sum(x["cost"]["6.5"]["total_bps"]>0 for x in r),"/",len(r))
for x in ok[:10]: print(x["p"],x["cost"]["6.5"])
json.dump([x["p"] for x in ok[:10]],open("candidates.json","w"))
