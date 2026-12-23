#!/usr/bin/env python3
"""Agreement of the AI raters with the v3 human scores (rule: docs/ai-rater-calibration.md)."""
import json, random, sys
from collections import Counter
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE.parents[1] / "scripts"))
from analyze_scores import kappa, load, usable  # noqa: E402

human = {r["blind_id"]: r for r in load(HERE.parent / "study-v3-2026-12-21" / "blind_scores_unblinded.csv")}
ai = {}
for d in sorted(p for p in HERE.iterdir() if p.is_dir()):
    ai[d.name] = {p.stem: {k: str(v) for k, v in json.loads(p.read_text()).items()} for p in d.glob("*.json")}
def compare(name, a, b):
    ids = sorted(set(a) & set(b))
    if len(ids) < 10:
        return print(f"{name}: only {len(ids)} clips in common")
    x, y = [usable(a[i]) for i in ids], [usable(b[i]) for i in ids]
    rng, boot = random.Random(1), []
    for _ in range(4000):
        s = [rng.randrange(len(ids)) for _ in ids]
        k = kappa([x[i] for i in s], [y[i] for i in s])
        if k is not None:
            boot.append(k)
    boot.sort()
    k = kappa(x, y)
    print(f"{name}: n={len(ids)} pass {sum(x)} vs {sum(y)}, agreement {sum(i == j for i, j in zip(x, y))}/{len(ids)}, "
          f"kappa {k if k is None else round(k, 2)} (bootstrap 95% {boot[int(.025*len(boot))]:.2f}..{boot[int(.975*len(boot))]:.2f})")
for n, r in ai.items():
    compare(f"human vs {n}", human, r)
    c = Counter((human[i]["model"], usable(human[i]), usable(r[i])) for i in r)
    for m in sorted({k[0] for k in c}):
        print(f"   {m:17s} human pass/AI pass {c[m,1,1]}, wrong rejection {c[m,1,0]}, wrong pass {c[m,0,1]}, both reject {c[m,0,0]}")
if len(ai) > 1:
    a, b = [n for n in ai if len(ai[n]) >= 10][:2]
    compare(f"{a} vs {b}", ai[a], ai[b])
