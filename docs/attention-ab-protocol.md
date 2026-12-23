# Same-host attention A/B: SageAttention vs PyTorch SDPA

Sections up to "Budget" were written on 2026-12-22, before the run; the result is at the end. Study v3 estimated the gain by comparing two rental sessions; this
run compares both backends on one host. It is question 2 of [the v4 protocol](study-v4-protocol.md), alone.

- **Models:** LTX-2.5 distilled int8, Wan 2.2 A14B + Lightning. 121 frames, 24 fps, 1280x704.
- **Design:** per model, blocks sage, sdpa, sdpa, sage. Each block restarts ComfyUI, confirms the active
  backend in its log, runs `h07_origami` as warm-up and times `h09_jump`. Same prompt and seed in both arms.
- **Measure:** wall time of the timed run. Reported: both times per arm and the change in medians.
- **Expected before measuring:** SageAttention 10% to 45% faster (v3 vs v2 across sessions: 23% to 43%).
  Outside that range, check the instrument before believing the result.
- **Validity:** a model gets an estimate only if its four blocks are complete, with warm-up and timed run
  successful in the same process and on the planned backend. If the two times of one arm differ by more
  than 10%, the estimate is reported as unstable.
- **Limits:** one host, one prompt, one seed, two runs per arm. An effect size, not a significance test.
  Image quality is not compared.
- **Budget:** US$ 2.00 for the whole session.

`python3 scripts/analyze_scores.py benchmarks/attention-ab-2026-12-22`

## Result (2026-12-23 UTC)

One RTX 5090 in the United Kingdom: 575 W limit, PCIe 56.5 GB/s, driver 620.73.04. All 16 runs succeeded and
all eight blocks are valid.

| Model | SageAttention | PyTorch SDPA | Change in medians | Sampling only |
|---|---:|---:|---:|---:|
| LTX-2.5 distilled int8 | 21.88 s, 21.21 s | 22.22 s, 22.95 s | -4.6% | 8.1 s vs 8.9 s |
| Wan 2.2 A14B + Lightning | 149.21 s, 149.28 s | 223.70 s, 224.15 s | -33.4% | 136.3 s vs 210.7 s |

- Both models are stable by the 10% criterion.
- LTX-2.5 fell outside the expected range. The backend was confirmed in each log. The gain is small because
  sampling is about 40% of its time; text encoding, decoding and saving barely change. The expected range
  came from Wan and Hunyuan figures, since v3 published none for LTX-2.5.
- Wan A14B: v3 had estimated -39% across sessions.
- Within one backend, the two repeats of a clip decode to identical frames. Between backends the clip changes
  (PSNR 22.7 dB for LTX-2.5, 20.3 dB for Wan): same scene and subject, different details. Quality was not judged.
- Cost: US$ 1.0712 settled for the session (US$ 1.0142 in the receipt taken right after teardown), of which
  US$ 0.52 was generation. It includes a host in Norway that never
  accepted SSH and was dropped after 4.5 minutes.
- The in-container teardown worked: the instance was gone within 30 s of the request sent from inside it, before
  the orchestrator sent its own.
