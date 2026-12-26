# Study v4 protocol: held-out scenes and a same-host attention A/B

Status: **draft, not run**. It is fixed by the commit that precedes the first paid run; any later
change is listed at the end of this file with its date and reason.

**Quality part on hold (2026-12-22).** No human rater is available and the AI raters tried so far failed
[their calibration](ai-rater-calibration.md). On 2026-12-26 the author decided not to fund the quality run. Question 2 needs no rater and ran alone:
[result](attention-ab-protocol.md).

## Questions

1. On scenes nobody has judged yet, does LTX-2.5 (distilled int8) deliver usable takes more often
   than Wan 2.2 A14B + Lightning? (primary) And more often than Wan 2.2 TI2V-5B? (secondary)
2. How much does `--use-sage-attention` change generation time on one host? (v3 compared sessions.)

HunyuanVideo 1.5 is left out on purpose. If the v3 rates (92% vs 71%) were the true ones, 40 scenes
would still detect the difference only 58% of the time, at about US$ 0.14 of GPU per clip.

## Design

- 20 new scenes, 5 categories x 4, in `benchmarks/study-v4-heldout/prompts.json`. GPT-6.3 Astra wrote
  them from a format brief that named no model or v3 result, and rewrote 7 after two reviewers
  found them hard to score. No v4 clip existed at that point.
- One seed per scene (4201-4220 in scene order), the same for every model. The scene is the
  statistical unit; v3 had 12 clips per model but only 4 scenes.
- Power of the primary test with 20 scenes, assuming independent passes: 89% if the v3 rates hold
  (92% vs 42%), 65% for 85% vs 45%, 37% for 80% vs 50%. The v3 rates come from 4 scenes and one rater,
  so the lower figures are realistic. At 92% vs 42% the power runs from 79% to 98% depending on how
  strongly the two models pass or fail on the same scenes.
- Conclusions cover this battery: these 20 scenes, one seed each, 1280x704, 121 frames, one host.
- One seed per scene says nothing about how often a second seed would rescue a scene.
- Order: LTX-2.5, Wan A14B, Wan 5B, so a budget stop hits the secondary comparison first. Within a
  model, scenes alternate between categories.
- 60 main clips run first. The A/B follows: for each model, blocks sage, sdpa, sdpa, sage; every
  block restarts ComfyUI, confirms the active backend in its log, runs one warm-up scene and times
  the next one. A/B clips are not rated.

## Rating

- Primary rater: a person who has seen no clip from this project. The author rates too, as secondary.
- The rater gets the `blind_eval/` folder only. `blind_key.sha256` is committed before rating
  starts. The key, `clips/`, `results.csv` and `runs_manifest.json` are committed only after
  all scorecards are in.
- The rating form asks whether the requested action completes. The v3 form did not, so v3 and v4
  approval rates are not pooled or compared.
- Blinding covers names, codec, size, audio and metadata; the pack is refused if stream metadata
  differs between clips or sizes spread by more than 5%. Visual style can still group clips.
- The order is shuffled across scenes and models. The video is silent; audio is not evaluated, so no
  claim about audio quality or sync comes out of this study.

## Decision rules

- Usable take: `subject_ok = 1`, `motion = 2` and `camera >= 1`.
- Primary test: exact two-sided McNemar, LTX-2.5 vs Wan A14B Lightning, primary rater, alpha 0.05.
  Wan 5B is tested only if the primary test passes (fixed sequence, no further correction needed).
- A non-significant result is reported as "not separated", never as "equal".
- An attempt that produces no clip (model error or time-out) counts as not usable. Lost connections
  are retried once. A clip that fails the sanity check is rated like any other.
- A test needs all 20 scenes for both models. Otherwise the result is inconclusive and only described.
- Raw agreement and Cohen's kappa between raters are computed first. Below 0.4, undefined, or with a
  single rater, the decision is withheld and no test is shown. The secondary test is shown only after
  the primary passes.
- Every scorecard must match the clips in `results.csv` one to one, or nothing is computed.
- A/B: both timed runs per arm and the change in medians, per model. Two runs per arm support a
  size estimate for this host, prompt and seed, not a significance claim. A model gets an
  estimate only if its four blocks are complete: warm-up and timed run succeeded in the same process
  on the confirmed backend.

All numbers come from `python3 scripts/analyze_scores.py <study> <scores.csv> [second.csv]`,
which reads these rules from the `analysis` block of `prompts.json` and prints the decision.

## Changes after locking

None.
