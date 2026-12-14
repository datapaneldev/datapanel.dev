"""Cross-sectional strategy: rank many symbols by past return, hold a neutral book."""

from _common import load_closes, research, returns_of

MIN_SYMBOLS = 4


def main():
    stamps, closes = load_closes()
    names = list(closes)
    if len(names) < MIN_SYMBOLS:
        raise SystemExit(f"Cross-section needs at least {MIN_SYMBOLS} symbols: {names}")

    def build_weights(lookback, hold, direction):
        weights, current = [], {}
        leg = max(1, len(names) // 3)
        for t in range(len(closes[names[0]])):
            if t >= lookback and (t - lookback) % hold == 0:
                score = {s: closes[s][t] / closes[s][t - lookback] - 1 for s in names}
                ranked = sorted(names, key=lambda s: (score[s], s))
                current = {s: -0.5 * direction / leg for s in ranked[:leg]}
                current.update({s: 0.5 * direction / leg for s in ranked[-leg:]})
            weights.append(current)
        return weights

    grid = [{"lookback": n, "hold": h, "direction": d}
            for n, h in ((24, 6), (72, 24), (168, 24)) for d in (1, -1)]
    result = research(build_weights, grid, {s: returns_of(closes[s]) for s in names})
    print(json.dumps({"strategy": "cross_sectional", "symbols": names, **result}))


if __name__ == "__main__":
    main()
