#!/usr/bin/env python3
"""Recompute every published statistic from the CSVs.

  analyze_scores.py <study_dir> [scores.csv] [second_rater_scores.csv]

Without a score file, only the attention A/B is printed.

Prints approval rates (Wilson 95% CI), warm timings, cost per usable take, exact two-sided McNemar
tests against --ref, a scene-level sign test, the attention A/B and, with two raters, Cohen's kappa.
Clips of one scene are not independent: when scenes have several seeds, the scene-level test is
the one that speaks about new scenes.

When prompts.json has an "analysis" block, reference, camera threshold and test order come from it
and cannot be changed on the command line.
"""
import argparse
import csv
import json
import math
import statistics
from collections import defaultdict
from pathlib import Path


def wilson(k, n, z=1.959964):
    p, d = k / n, 1 + z * z / n
    c, h = (p + z * z / (2 * n)) / d, z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, c - h), min(1.0, c + h)


def exact_two_sided(b, c):
    n = b + c
    return min(1.0, 2 * sum(math.comb(n, i) for i in range(min(b, c) + 1)) / 2 ** n) if n else 1.0


def usable(r, min_camera=0):
    return int(r["subject_ok"] == "1" and r["motion"] == "2" and int(r["camera"]) >= min_camera)


def kappa(a, b):
    n = len(a)
    if not n:
        return None
    po = sum(x == y for x, y in zip(a, b)) / n
    pe = sum((a.count(v) / n) * (b.count(v) / n) for v in set(a) | set(b))
    return None if pe == 1 else (po - pe) / (1 - pe)  # undefined when both used a single class


def load(path):
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def regime(r):
    # v3 filed one Hunyuan run with an executed text encoder as warm_same_prompt.
    if r["regime"] == "warm_same_prompt" and float(r["text_encoder_sec"] or 0) > 0:
        return "warm_new_prompt"
    return r["regime"]


def summarize(results, scores, ref, min_camera=0):
    out = {"models": {}, "pairs": {}}
    main = [r for r in results if r.get("phase", "main") == "main"]
    by_model = defaultdict(list)
    for s in scores:
        by_model[s["model"]].append(s)
    passed = {(s["model"], s["scene"], s["seed"]): usable(s, min_camera) for s in scores}
    for r in main:
        if r.get("status") == "generation_failed":  # An attempt that produced no clip is not usable.
            passed[(r["model"], r["scene"], r["seed"])] = 0
    for m, ss in by_model.items():
        t = defaultdict(list)
        for r in main:
            if r["model"] == m and r["status"] == "success":
                t[regime(r)].append((float(r["wall_sec"]), float(r["cost_usd"])))
        k, n = sum(v for key, v in passed.items() if key[0] == m), sum(key[0] == m for key in passed)
        warm = t["warm_new_prompt"]
        cost = statistics.mean(c for _, c in warm) if warm else None
        out["models"][m] = {
            "k": k, "n": n, "ci": wilson(k, n), "cost_warm": cost,
            "t_warm_prompt": statistics.mean(w for w, _ in warm) if warm else None,
            "t_warm_seed": statistics.mean(w for w, _ in t["warm_same_prompt"]) if t["warm_same_prompt"] else None,
            "cost_per_usable": cost * n / k if k and cost else None,
        }
    for m in by_model:
        if m == ref or ref not in by_model:
            continue
        keys = [k[1:] for k in passed if k[0] == m and (ref, *k[1:]) in passed]
        b = sum(passed[(ref, *k)] > passed[(m, *k)] for k in keys)
        c = sum(passed[(ref, *k)] < passed[(m, *k)] for k in keys)
        diff = defaultdict(int)
        for k in keys:
            diff[k[0]] += passed[(ref, *k)] - passed[(m, *k)]
        up, down = sum(v > 0 for v in diff.values()), sum(v < 0 for v in diff.values())
        out["pairs"][m] = {"pairs": len(keys), "b": b, "c": c, "p": exact_two_sided(b, c),
                           "scenes": len(diff), "up": up, "down": down, "p_scene": exact_two_sided(up, down)}
    return out


def check_cards(results, cards, prompts):
    """Every card must score each main clip of this study exactly once, and nothing else."""
    main = [r for r in results if r.get("phase", "main") == "main"]
    ident = lambda r: (r["model"], r["scene"], r["seed"])
    clips = sorted(ident(r) for r in main if r["status"] == "success")
    if not clips or len({ident(r) for r in main}) != len(main):
        raise SystemExit("results.csv has no scored clips or repeats a model/scene/seed")
    planned = {(s["id"], str(s["seed"])) for s in prompts["scenes"] if "seed" in s}
    if planned and not {i[1:] for i in map(ident, main)} <= planned:
        raise SystemExit("results.csv has scenes or seeds that prompts.json does not define")
    if len(cards) == 2 and cards[0] == cards[1]:
        raise SystemExit("The two score files are the same card")
    for card in cards:
        if any(r["subject_ok"] not in ("0", "1") or r["motion"] not in ("0", "1", "2") or r["camera"] not in ("0", "1", "2")
               for r in card):
            raise SystemExit("A score file has blank or out-of-range scores")
        if sorted(map(ident, card)) != clips:
            raise SystemExit("A score file does not match the clips in results.csv one to one")
    if len({frozenset((r["blind_id"], *ident(r)) for r in c) for c in cards}) != 1:
        raise SystemExit("The two score files do not cover the same clips")


def attention_ab(results, prompts):
    """{model: (sage times, sdpa times)}, or None for a model without every block valid: warm-up and
    timed run both succeeded, on the planned backend, with the timed run still in the warm process."""
    ab, out = prompts.get("attention_ab"), {}
    for m in ab["models"] if ab else []:
        times = {"sage": [], "sdpa": []}
        for n, att in enumerate(ab["sequence"], 1):
            for reg in ("cold", "warm_new_prompt"):
                label = f"{prompts['label_prefix']}_ab_{m}_{n}{att}_{reg}"
                rows = [r for r in results if (r["label"], r["phase"], r["model"]) == (label, "ab", m)]
                if [(r["status"], r["regime"], r["attention"]) for r in rows] != [
                        ("success", reg, {"sage": "sageattention", "sdpa": "pytorch_sdpa"}[att])]:
                    times = None
                    break
            if times is None:
                break
            times[att].append(float(rows[0]["wall_sec"]))
        out[m] = times and (times["sage"], times["sdpa"])
    return out


def decision(cfg, s, n_scenes, kappa_value):
    """The protocol's fixed sequence: agreement, primary test, secondary only if the primary passes.
    Returns (lines, models whose test may be shown)."""
    if kappa_value is None or kappa_value < cfg["min_kappa"]:
        return [f"WITHHELD: needs two raters with kappa >= {cfg['min_kappa']}"], []
    ref, lines, tested = cfg["ref"], [], []
    for m in [cfg["primary"], *cfg["secondary"]]:
        x = s["pairs"].get(m)
        if not x or x["pairs"] < n_scenes:
            lines.append(f"{ref} vs {m}: INCONCLUSIVE, {x['pairs'] if x else 0} of {n_scenes} scenes complete")
            break
        tested.append(m)
        if x["p"] >= cfg["alpha"]:
            lines.append(f"{ref} vs {m}: NOT SEPARATED (p = {x['p']:.4f}); this is not evidence of equality")
            break
        lines.append(f"{ref if x['b'] > x['c'] else m} is usable more often ({ref} vs {m}, p = {x['p']:.4f})")
    return lines, tested


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("study_dir", type=Path)
    ap.add_argument("scores", type=Path, nargs="?")
    ap.add_argument("second", type=Path, nargs="?")
    a = ap.parse_args()
    prompts = json.loads((a.study_dir / "prompts.json").read_text(encoding="utf-8"))
    cfg = prompts.get("analysis") or {"ref": "ltx25", "min_camera": 0}  # v3 ignored the camera score
    results = load(a.study_dir / "results.csv")
    if a.scores:
        report_scores(a, prompts, cfg, results)
    for m, times in attention_ab(results, prompts).items():
        if not times:
            print(f"A/B {m}: INCOMPLETE, no estimate")
            continue
        sage, sdpa = times
        print(f"A/B {m}: sage {sage} s, sdpa {sdpa} s, median change {statistics.median(sage)/statistics.median(sdpa)-1:+.1%}")


def report_scores(a, prompts, cfg, results):
    scores = load(a.scores)
    second = load(a.second) if a.second else None
    check_cards(results, [scores, second] if a.second else [scores], prompts)
    k = None
    if a.second:
        other = {r["blind_id"]: r for r in second}
        x, y = ([usable(r, cfg["min_camera"]) for r in rows] for rows in (scores, [other[r["blind_id"]] for r in scores]))
        k = kappa(x, y)
        print(f"Raters: {len(x)} clips, raw agreement {sum(i == j for i, j in zip(x, y)) / len(x):.0%}, "
              f"Cohen's kappa on usable = {'undefined' if k is None else format(k, '.2f')}")
    s = summarize(results, scores, cfg["ref"], cfg["min_camera"])
    print(f"Usable = subject_ok 1, motion 2, camera >= {cfg['min_camera']}\n")
    f = lambda v, p: "-" if v is None else format(v, p)
    print("model | usable | 95% CI | T_warm_prompt s | T_warm_seed s | cost/clip | cost/usable")
    for m, x in s["models"].items():
        print(f"{m} | {x['k']}/{x['n']} | {x['ci'][0]:.1%}-{x['ci'][1]:.1%} | {f(x['t_warm_prompt'], '.1f')} | "
              f"{f(x['t_warm_seed'], '.1f')} | {f(x['cost_warm'], '.4f')} | {f(x['cost_per_usable'], '.4f')}")
    lines, shown = decision(cfg, s, len(prompts["scenes"]), k) if "primary" in cfg else ([], list(s["pairs"]))
    print(f"\n{cfg['ref']} vs | pairs | wins/losses | McNemar p | scenes | scene wins/losses | scene-level p")
    for m in shown:
        x = s["pairs"][m]
        print(f"{m} | {x['pairs']} | {x['b']}/{x['c']} | {x['p']:.4f} | {x['scenes']} | {x['up']}/{x['down']} | {x['p_scene']:.4f}")
    if lines:
        print("\nDecision: " + "\n          ".join(lines))


if __name__ == "__main__":
    main()
