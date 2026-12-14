"""Inline _common.py so that each strategy is one uploadable source file."""

from pathlib import Path

HERE = Path(__file__).resolve().parent
STRATEGIES = ("trend_single", "pair_spread", "cross_section")


def bundle(name):
    common = (HERE / "_common.py").read_text(encoding="utf-8")
    body = (HERE / f"{name}.py").read_text(encoding="utf-8")
    lines = [x for x in body.splitlines() if not x.startswith("from _common import")]
    return common + "\n\n" + "\n".join(lines) + "\n"


if __name__ == "__main__":
    out = HERE / "dist"
    out.mkdir(exist_ok=True)
    for name in STRATEGIES:
        (out / f"{name}.py").write_text(bundle(name), encoding="utf-8")
        print(out / f"{name}.py")
