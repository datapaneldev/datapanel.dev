"""Two-symbol spread arbitrage: trade the z-score of the hedged log-price spread."""

from _common import load_closes, research, returns_of

SYMBOLS = ("btc_usdt", "eth_usdt")


def main():
    stamps, closes = load_closes()
    if any(s not in closes for s in SYMBOLS):
        raise SystemExit(f"Snapshot must contain {SYMBOLS}: {list(closes)}")
    first, second = SYMBOLS
    y = [math.log(p) for p in closes[first]]
    x = [math.log(p) for p in closes[second]]

    def build_weights(window, entry, leave):
        weights, state = [], 0
        for t in range(len(y)):
            if t + 1 < window:
                weights.append({})
                continue
            ys, xs = y[t + 1 - window:t + 1], x[t + 1 - window:t + 1]
            my, mx = sum(ys) / window, sum(xs) / window
            var = sum((v - mx) ** 2 for v in xs)
            beta = sum((a - mx) * (b - my) for a, b in zip(xs, ys)) / var if var else 1.0
            spread = [b - beta * a for a, b in zip(xs, ys)]
            mean = sum(spread) / window
            sd = math.sqrt(sum((v - mean) ** 2 for v in spread) / window)
            z = (spread[-1] - mean) / sd if sd else 0.0
            if state == 0 and abs(z) > entry:
                state = -1 if z > 0 else 1
            elif state and (abs(z) < leave or z * state > 0):
                state = 0
            scale = state / (1 + abs(beta))  # gross exposure is at most 1
            weights.append({first: scale, second: -scale * beta})
        return weights

    grid = [{"window": w, "entry": e, "leave": 0.5} for w in (48, 96, 168) for e in (1.5, 2.0)]
    result = research(build_weights, grid, {s: returns_of(closes[s]) for s in SYMBOLS})
    print(json.dumps({"strategy": "two_symbol_spread", "symbols": SYMBOLS, **result}))


if __name__ == "__main__":
    main()
