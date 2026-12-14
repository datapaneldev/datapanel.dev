"""Single-symbol trend following: long/short on a moving-average crossover."""

from _common import load_closes, research, returns_of

SYMBOL = "btc_usdt"


def main():
    stamps, closes = load_closes()
    if SYMBOL not in closes:
        raise SystemExit(f"{SYMBOL} is not in this snapshot: {list(closes)}")
    price = closes[SYMBOL]
    total = [0.0]
    for value in price:
        total.append(total[-1] + value)

    def build_weights(fast, slow):
        weights = []
        for t in range(len(price)):
            if t + 1 < slow:
                weights.append({})
                continue
            short = (total[t + 1] - total[t + 1 - fast]) / fast
            long = (total[t + 1] - total[t + 1 - slow]) / slow
            weights.append({SYMBOL: 1.0 if short > long else -1.0})
        return weights

    grid = [{"fast": f, "slow": s} for f, s in ((6, 24), (12, 48), (24, 96), (48, 168))]
    result = research(build_weights, grid, {SYMBOL: returns_of(price)})
    print(json.dumps({"strategy": "single_symbol_trend", "symbol": SYMBOL, **result}))


if __name__ == "__main__":
    main()
