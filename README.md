# What does AI video cost? A living guide with the clips to judge

**Author:** Marcelo Samoilenko ([GitHub @msamoilenko](https://github.com/msamoilenko) · [Infinity Retouch](https://infinityretouch.com/?utm_source=github&utm_medium=readme&utm_campaign=rtx5090_video_study) — photo & AI tools · [Winserv](https://winserv.com.br/?utm_source=github&utm_medium=readme&utm_campaign=rtx5090_video_study) — IT infrastructure · commercial studio QA with [Sibele Costa](https://sibelecosta.com.br/?utm_source=github&utm_medium=readme&utm_campaign=rtx5090_video_study))

**Last updated: 2026-12-26.** Same four prompts for every model, the dollars each clip cost, and the clips
themselves. This guide does not name a best model: it measures cost, and you judge the result.

[Português (pt-BR)](README.pt-BR.md) · [Costs in detail](docs/costs.md) · [Update protocol](docs/update-protocol.md) · [Judge for yourself](docs/judge/index.html) · [Agent Skill](skills/rtx5090-open-video/SKILL.md) · [December 2026 study](docs/history-2026-12.md)

## How much does a 10-minute video cost?

600 seconds, about 120 clips of 5 seconds, 720p class, generation only (no script, voice or editing).

| Tries per clip | LTX-2.5 on a rented RTX 5090 | Gemini Omni 1.2 Flash API | Muse Video 2 API | Kling 3 Standard API, with audio |
|---|---:|---:|---:|---:|
| Every clip works first time | **US\$ 0.75 – 1.40** | US\$ 42 | US\$ 48 | US\$ 76 |
| 2 tries | US\$ 1.43 – 2.25 | US\$ 84 | US\$ 96 | US\$ 151 |
| 3 tries | US\$ 2.12 – 3.10 | US\$ 126 | US\$ 144 | US\$ 227 |

- **The number of tries is an assumption**, not a measurement. It will differ between models, and it is what decides
  the real price: look at the clips and use your own number.
- The LTX-2.5 range comes from two real sessions and includes starting the machine and downloading the weights.
  The API columns are list prices read on 2026-12-26; only Muse was billed here (US\$ 1.60 for 20 seconds, as listed).
- Renting also takes someone's time to set up and watch the machine. That time is not priced here.

Sources, sessions and arithmetic: [docs/costs.md](docs/costs.md).

## What LTX-2.5 gives for that money

About US\$ 0.004 to 0.005 of GPU per clip, with audio. First seed of each scene, not picked. Click for the clip.

| Portrait | Hands | Walk | Night |
|---|---|---|---|
| [![Portrait at golden hour](docs/assets/ltx25/s1_portrait.jpg)](benchmarks/study-v3-2026-12-21/clips/v3_ltx25_s1_portrait_s42_00001_.mp4) | [![Hands lifting a mug](docs/assets/ltx25/s2_hands.jpg)](benchmarks/study-v3-2026-12-21/clips/v3_ltx25_s2_hands_s42_00001_.mp4) | [![Woman walking on a beach](docs/assets/ltx25/s3_walk.jpg)](benchmarks/study-v3-2026-12-21/clips/v3_ltx25_s3_walk_s42_00001_.mp4) | [![Man with umbrella at night](docs/assets/ltx25/s4_night.jpg)](benchmarks/study-v3-2026-12-21/clips/v3_ltx25_s4_night_s42_00001_.mp4) |

All 12 LTX-2.5 clips are in [this folder](benchmarks/study-v3-2026-12-21/clips), with the [prompts](benchmarks/study-v3-2026-12-21/prompts.json).

**Judge for yourself:** [docs/judge/index.html](docs/judge/index.html) shows two unnamed clips of the same prompt and
reveals model and cost after you choose. It collects nothing. GitHub does not run HTML, so clone the repository and
open the file in a browser. Models there: LTX-2.5, Wan 2.2 14B + Lightning, Wan 2.2 5B.

## Speed and memory on one RTX 5090 (open models)

| Model | Time per clip | Peak VRAM | GPU cost per clip | Another person in frame, against the prompt | Licence |
|---|---:|---:|---:|---:|---|
| LTX-2.5 distilled int8, with audio | 26 s (16 s on a faster host) | 31.2 GiB | US\$ 0.0047 (0.0041) | 0 of 12 | [LTX-2.x](https://raw.githubusercontent.com/Lightricks/LTX-2/main/LICENSE-2_x): free below US\$ 10M annual revenue |
| Wan 2.2 14B fp8 + Lightning, 4 steps | 151 s | 29.8 GiB | US\$ 0.0271 | 6 of 12 | Apache-2.0 |
| Wan 2.2 5B fp16 | 111 s | 29.0 GiB | US\$ 0.0199 | 0 of 12 | Apache-2.0 |

About 5 seconds, 1280×704, 24 fps, new prompt on a loaded model, ComfyUI v0.49.0 with SageAttention. An AI (Claude)
did the person check on three frames of each clip, so a brief figure could be missed. API models have no such numbers
because the hardware is not visible.

Both times for LTX-2.5 are from 575 W cards. The December host moved data to the GPU at 26.8 GB/s and the 2026-12-26
host at 53.4 GB/s, and 11 of the 12 clips came out with
identical decoded frames (ffmpeg hash of the video stream; the sound was identical in 9). Evidence:
[LTX-2.5 rows of the second session](benchmarks/update-2026-12-h3/results_ltx25.csv).

## Not shown, and why

- **MiniMax H3:** open weights since August 2026, and one of the most used today. Its [licence](https://huggingface.co/MiniMaxAI/MiniMax-H3/blob/main/LICENSE)
  does not let the model, its outputs or results be used or shown in the EU, the UK, South Korea or the US without a
  separate authorisation ([request form](https://platform.minimax.io/h3-license)), and this page is visible there. The
  author ran it privately and does not publish the results.
- **Muse Video 2:** four clips were made to check the price. Meta's [terms](https://dev.meta.ai/legal/terms-of-service)
  limit the places where outputs may be made available, so the clips stay out until that is settled.
- **Not tested:** Kling 4, Gemini Omni, Runway, SANA-Video 2.5, Vidu-S3, SenseNova-Realita and FastPAN2. Image-to-video was not tested for any model.

## History

The December 2026 study compared LTX-2.5, two Wan 2.2 models and HunyuanVideo 1.5: 76 clips, US\$ 7.57, with every clip,
log and receipt. Its quality ratings are the opinion of one person, the author, and are kept as such:
**[docs/history-2026-12.md](docs/history-2026-12.md)** · [full report](docs/study-v3-2026-12-22.md) · [methodology](docs/methodology.md).

---

## Repository map

```text
benchmarks/study-v3-2026-12-21/  CONTROLLED STUDY v3: prompts.json, host_preflight.json,
                                 checkpoints_sha256.json, 43 clips, four 2x2 comparison MP4s,
                                 contactsheets/, results.csv, ltx_audio_metrics.csv,
                                 blind_scorecard_raw.csv, blind_scores_unblinded.csv,
                                 results/ (WebSocket node JSONs + 500 ms VRAM CSVs), final/, logs/
benchmarks/update-2026-12-h3/     2026-12-26 round: prompts, workflow template, LTX-2.5 results
benchmarks/attention-ab-2026-12-22/  same-host SageAttention vs SDPA speed A/B (16 clips, not quality-rated)
benchmarks/beach-v2-2026-12-21/  exploratory v2 (prescriptive beach prompt, 8 clips, SDPA)
benchmarks/beach-2026-12-21/     exploratory beach v1 (4 clips, NJ 417W + Italy 582W, SDPA)
benchmarks/night-2026-12-21/     exploratory night v1 (5 clips incl. 20-step Wan A14B, workflows/)
docs/                            costs.md, update-protocol.md, judge/ (blind pair page), history-2026-12.md,
                                 study-v3-2026-12-22.md (EN), methodology.md (EN),
                                 provenance.md (EN), v1/v2 session reports (pt-BR), assets/ (live PNGs)
docs/reference/                  upstream Comfy-Org UI→API guide, object_info v0.49.0, MIT notice
scripts/                         run_study_v3.py (autonomous orchestrator + watchdog),
                                 make_blind_pack.py (CBR normalizer + HTML blind rater), analyze_scores.py,
                                 pick_strict.py (with gpu_max_power >= 575), vast_api.py, remote/
skills/rtx5090-open-video/       installable SKILL.md runbook for Claude Code, Antigravity & Codex
receipts/                        Vast.ai per-instance JSON snapshots (created/destroyed UTC & spend)
logs/                            raw ComfyUI log from the exploratory night session
```

## Reproduce Study v3

1. Save your Vast.ai API key (never commit it):
   `mkdir -p ~/.config/vastai && chmod 700 ~/.config/vastai && printf '%s\n' "$VAST_API_KEY" > ~/.config/vastai/vast_api_key && chmod 600 ~/.config/vastai/vast_api_key`
2. Review and accept the upstream **LTX-2.x Community License** at `https://huggingface.co/Lightricks/LTX-2.5` (and review Tencent Hunyuan's jurisdictional terms in [NOTICE.md](NOTICE.md)).
3. Write the 48 API workflow JSONs to `final/` and preview estimated runtimes without spending money (local schedule check only, no remote ComfyUI schema check):
   `mkdir benchmarks/my-rerun && cp benchmarks/study-v3-2026-12-21/prompts.json benchmarks/my-rerun/`
   `python3 scripts/run_study_v3.py --study-dir benchmarks/my-rerun --dry-run`
   *(A directory that already holds `results.csv` is refused, so a re-run cannot overwrite published evidence.)*
4. Run the full autonomous study with a budget ceiling and three teardown layers:
   `LTX_CONFIRM_LICENSE=1 python3 scripts/run_study_v3.py --study-dir benchmarks/my-rerun --max-usd 3.20`
   **This spends real money.** The current runner completed one full rental on 2026-12-26 and destroyed the machine at
   the end. Its emergency shutdowns, for a run that hangs, were not triggered on a real rental. Watch the Vast.ai
   console, and confirm at the end that no instance is left running.
   *(Automatically selects a `verified` `>= 575 W` RTX 5090, validates PCIe H2D + SageAttention + ComfyUI startup, downloads & SHA-256 verifies all 17 checkpoints, runs `cold` / `warm_new_prompt` / `warm_same_prompt` with WebSocket telemetry, copies every clip incrementally, confirms `instances: null`, and builds `blind_eval/review.html`. Use `make_blind_pack.py prepare benchmarks/study-v3-2026-12-21 --reuse-key` to reconstruct the exact committed blind pack for a second rater.)*
5. Score the blind pack in your browser and unblind:
   `python3 scripts/make_blind_pack.py score benchmarks/my-rerun ~/Downloads/SCORECARD.csv --rater yourname`
6. Recompute the statistics (works on the published v3 CSVs too):
   `python3 scripts/analyze_scores.py benchmarks/study-v3-2026-12-21 benchmarks/study-v3-2026-12-21/blind_scores_unblinded.csv`

## Use as an Agent Skill (`Claude Code` · `Antigravity` · `Codex` · `Cursor`)

An installable operational runbook: cost before renting, model choice, `>= 575 W` Vast.ai host
screening, `--use-sage-attention`, prescriptive single-subject prompting, and dual teardown
watchdogs lives at [`skills/rtx5090-open-video/SKILL.md`](skills/rtx5090-open-video/SKILL.md):

```bash
# Install via skills CLI (Claude Code / Cursor / Codex / Antigravity)
npx skills add msamoilenko/rtx5090-open-video-study

# Or copy directly from a local clone:
cp -r skills/rtx5090-open-video ~/.claude/skills/
cp -r skills/rtx5090-open-video ~/.gemini/config/skills/
```

## Limitations

- **Four scenes, one language, text-to-video only.** Three seeds of a scene share its prompt, so 12 clips are not 12
  independent samples.
- **Each model runs at its official default**, so resolution, steps and precision differ between models.
- **Prices move.** GPU offers change by the hour and API prices without notice. Check the links before budgeting.
- **LTX-2.5 costs come from two rentals.** Another host can be slower, and a session can fail and be paid for.

## Licence, attribution and disclosure

- **Code** (`scripts/`): MIT License — Copyright (c) 2026 Marcelo Samoilenko ([LICENSE](LICENSE)).
- **Text, tables, measurements and contact-sheet layouts**: CC BY 4.0
  ([LICENSE-CC-BY-4.0](LICENSE-CC-BY-4.0)) — please credit **"Marcelo Samoilenko (2026)"** with
  a link to this repository.
- **Upstream templates, models and generated clips**: Comfy-Org templates/guides are MIT
  ([docs/reference/LICENSE-comfy-org](docs/reference/LICENSE-comfy-org)); model weights and
  generated video outputs remain subject to each model's upstream licence — see
  [NOTICE.md](NOTICE.md).
- **Affiliation disclosure**: independent study self-funded by Marcelo
  Samoilenko (founder of [Infinity Retouch](https://infinityretouch.com/?utm_source=github&utm_medium=readme_footer&utm_campaign=rtx5090_video_study),
  [Winserv](https://winserv.com.br/?utm_source=github&utm_medium=readme_footer&utm_campaign=rtx5090_video_study),
  and [Sibele Costa](https://sibelecosta.com.br/?utm_source=github&utm_medium=readme_footer&utm_campaign=rtx5090_video_study)),
  not sponsored or reviewed by Vast.ai or any model vendor. No affiliate
  links — see [DISCLOSURE.md](DISCLOSURE.md).
