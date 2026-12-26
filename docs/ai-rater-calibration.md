# Can AI raters replace the human one? Calibration on the v3 clips

Status: criteria written on 2026-12-22, before any AI rating was run. **Result: not accepted** (see the end).

No human rater is available for Study v4. Before two AI raters decide anything, they rate the 43 v3
clips that the author already rated blind.

- **Raters:** Gemini 4 Helium xhigh reads the MP4 (`agy`). GPT-6.3 Astra low sees 31 frames, one in
  every four, on numbered sheets (`codex exec`; its video input is not verified).
- **Input per call:** one clip renamed `clip.mp4`, its prompt and the v4 form. One clip per call. The
  rater is not told about models, the study or other clips.
- **Reference:** `benchmarks/study-v3-2026-12-21/blind_scores_unblinded.csv`, one human, v3 form. The v4
  form also asks for the action to be complete, so part of any disagreement can come from the form.
- **Measure:** Cohen's kappa on "usable" (`subject_ok = 1`, `motion = 2`), each AI against the human
  and AI against AI. The human passed 21 of 43. Expected before measuring: 0.1 to 0.6.
- **Rule:** an AI rater is accepted if its kappa against the human is at least 0.4 over all 43 clips.
  Study v4 may rank models only if both raters are accepted, and then only if they also agree with
  each other on the v4 clips (kappa >= 0.4, as in the protocol). Otherwise v4 reports time, cost and
  the attention A/B, and no quality ranking.
- **Also reported:** wrong passes and wrong rejections per model, because a rater that favours one
  model would bias the ranking even with a good kappa.
- **Limits:** one human reference, 4 scenes, 43 clips. The kappa interval will be wide.
- The prompt is not tuned after looking at the results. A run that fails technically is repeated.

## Changes before measuring agreement

- 2026-12-22: Gemini's quota ran out after 1 clip (back in about 5 days), so it is not used. Its place goes
  to Claude Sonnet 5.6, in an isolated session (`--safe-mode`, `Read` only) with the same sheets as Astra.
  Chosen before any AI rating was compared with the human scores.
- 2026-12-22: Astra stopped at 19 of 43 clips on its usage limit (back on 2026-12-26). The order was random, so
  the 19 are reported as partial and do not count for the rule until all 43 are done.
- 2026-12-26: Gemini's quota came back and it rated all 43 clips with the same prompt. One call hit the 10-minute
  limit and was repeated. Astra was not completed: with Gemini and Claude both rejected, no pair of
  accepted raters is possible, so its other 24 clips cannot change the outcome.

## Result (2026-12-22, Gemini added 2026-12-26)

`python3 benchmarks/ai-rater-calibration/compare.py`

| Pair | Clips | Usable | Raw agreement | Kappa (bootstrap 95%) |
|---|---:|---:|---:|---:|
| Human vs Gemini 4 Helium xhigh | 43 | 21 vs 0 | 22/43 | 0.00 (no pass, so no interval) |
| Human vs Claude Sonnet 5.6 | 43 | 21 vs 2 | 24/43 | 0.10 (0.00 to 0.26) |
| Human vs GPT-6.3 Astra low (partial) | 19 | 12 vs 1 | 8/19 | 0.06 (0.00 to 0.23) |
| Astra vs Claude | 19 | 1 vs 2 | 18/19 | 0.64 (0.00 to 1.00) |

- Gemini and Claude are not accepted. Astra is incomplete and far below 0.4.
- Gemini never gave `motion = 2`. Its 0.00 is below the expected range, so the instrument was checked: the 43
  notes are all different, cite times in the clip and report no access problem. In the one clip compared
  frame by frame (`s1_portrait_01`, passed by the human), the defects it named are there: a passer-by in the
  background and a strand of hair frozen across the face.
- Exploratory, chosen after seeing the scores, so it accepts nobody: counting Gemini's `motion >= 1` as a pass
  gives 31/43 agreement and kappa 0.45 with the human. Using that cut-off needs new clips and a rule
  written beforehand.
- Claude and Astra also reject almost everything: Claude passed 2 of 43 clips and gave `motion = 1` to 34. Neither passed a
  clip that the human had rejected.
- The two AIs agree with each other because both nearly always say no. Agreement between AIs alone would
  have looked acceptable.
- Gemini read the video itself and was the strictest, so the sheets of still frames alone do not explain the
  strictness. Not tested: whether it comes from the v4 form or from the human being lenient. There is one human reference.
- By the rule above, Study v4 may not rank models with these raters.
