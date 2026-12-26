# Costs: rented RTX 5090 and paid video APIs

Amounts in US dollars. Last updated 2026-12-26. GPU offers change by the hour and API prices without notice: open the
links before budgeting.

## 1. A 10-minute video

600 seconds = 120 clips of 5 seconds. Generation only.

**Rented RTX 5090 with LTX-2.5.** Two real sessions, everything the machine was billed for:

| | December (`67315744`) | 2026-12-26 (`68182909`) |
|---|---:|---:|
| Price per hour, GPU and disk | US\$ 0.646 | US\$ 0.897 |
| From rental to first clip | 22.9 min, 118 GB downloaded | 4.6 min, 82 GB downloaded |
| Cost of that start, traffic included | US\$ 0.55 | US\$ 0.07 |
| Machine time per LTX-2.5 clip, gaps included | 39.4 s | 22.8 s |
| 120 clips | US\$ 1.40 | US\$ 0.75 |
| 240 clips (2 tries) | US\$ 2.25 | US\$ 1.43 |
| 360 clips (3 tries) | US\$ 3.10 | US\$ 2.12 |

These are projections from the 12 LTX-2.5 clips of each session ([times](../benchmarks/update-2026-12-h3/ltx25_sessions.json)),
not 10-minute productions. The machine is billed between clips too, while files are copied and checked, so the time here
is longer than the generation time in the README. Both sessions downloaded other models as well. Rejected hosts and
failed sessions cost extra: in December, screening hosts and hashing the weights cost another US\$ 0.87.

**Paid APIs.** List price per second of video, 720p class, read at the source on 2026-12-26:

| Service | Per second | 5 s clip | 10 min, 1 try | 2 tries | 3 tries |
|---|---:|---:|---:|---:|---:|
| [Gemini Omni 1.2 Flash](https://ai.google.dev/gemini-api/docs/pricing), 720p | about US\$ 0.07 | US\$ 0.35 | US\$ 42 | US\$ 84 | US\$ 126 |
| [Muse Video 2](https://dev.meta.ai/docs/pricing), 720p with audio | US\$ 0.08 | US\$ 0.40 | US\$ 48 | US\$ 96 | US\$ 144 |
| [Kling 3 Standard on fal](https://fal.ai/models/fal-ai/kling-video/v3/standard/text-to-video), no audio | US\$ 0.084 | US\$ 0.42 | US\$ 50 | US\$ 101 | US\$ 151 |
| the same, with audio | US\$ 0.126 | US\$ 0.63 | US\$ 76 | US\$ 151 | US\$ 227 |
| [Kling 3 Pro on fal](https://fal.ai/models/fal-ai/kling-video/v3/pro/text-to-video), with audio | US\$ 0.168 | US\$ 0.84 | US\$ 101 | US\$ 202 | US\$ 302 |

- **Billed here:** only Muse Video 2, four clips of 5 seconds, US\$ 1.60 on the account's usage page. Equal to the list price.
- The pages for Kling do not state the resolution. The Gemini page describes the model as having native audio and does
  not say whether audio is priced apart.
- Minimum top-ups, taxes, free credits and monthly plans are not included. Quality was not compared.

**When does renting pay off?** At US\$ 0.35 or more per API clip, the start of either session (US\$ 0.07 and 0.55) is
covered by the second clip. That counts dollars only. Setting up and watching a machine takes someone's time, and for a
handful of clips that time may cost more than the API.

## 2. Rental ledger

The December studies cost **US\$ 7.57** for 76 clips, itemised at the end of this page. The 2026-12-26 session also ran a
model whose licence does not allow publishing results, so only its LTX-2.5 part is reported.

## 3. How to estimate your own job

```text
total = hourly_rate × (setup_hours + clips × tries × seconds_per_clip / 3600) + download_gb × net_rate
```

`tries` is the number that matters, and nobody can give it to you: generate a few clips of your own scene first.

---

# December 2026, as first published

The usable-take rates below come from one rater, the author, and are kept as history.

## Complete Vast.ai expenditure ledger (76 clips across v1, v2, v3 and the attention A/B)

| Phase / Round | Contracts | Clips | Pure GPU+disk generation | Actual Vast account spend | Notes |
|---|---:|---:|---:|---:|---|
| Exploratory v1 (`night` + `beach` + CDI fail) | 4 | 9 | US\$ 1.1401 | US\$ 2.1445 | Incl. ~147 GB downloads + US\$ 0.0062 CDI fail + US\$ 0.0464 billing tick |
| Exploratory `beach-v2` (PR, PyTorch SDPA) | 1 (`67197264`) | 8 | US\$ 0.7366 | US\$ 1.1985 | 75.5 min container life + ~116 GB downloaded |
| Study v3 pre-flight screenings + SHA-256 capture | 4 (`67310598`..`908`) | 0 | US\$ 0.0000 | US\$ 0.8717 | 3 capped hosts (400/450/500 W) rejected in ~45 s each + 122.4 GB SHA-256 manifest capture on NY host |
| **Study v3 production run (PA 575 W, SageAttention)** | **1 (`67315744`)** | **43** | **US\$ 1.5825** | **US\$ 2.2883** | **182.0 min container life (`US$ 0.64606/h`), `8,818.03 s` generation (`sum(cost_usd)`), 118.15 GB download (`17.4 min`)** |
| Same-host attention A/B (UK 575 W, SageAttention vs SDPA) | 2 (`67423049`, `67423732`) | 16 | US\$ 0.5247 | US\$ 1.0712 | Incl. a Norway host that never accepted SSH, dropped after 4.5 min |
| **Grand Total** | **12 contracts** | **76 clips** | **US\$ 3.9839** | **US\$ 7.5742** | **Overall all-in: US\$ 0.100 / generated clip** (`US$ 0.053 / clip` on the clean 43-clip v3 instance) |

*Receipt & provenance reconciliation note:*
- For the 2026-12-21 exploratory v1/v2 rounds, `receipts/state_{night,beach,failed_cdi}_*.json`
  stored contract IDs and UTC timestamps only; their `credit_before → credit_after` account
  deductions (`US$ 2.1445` and `US$ 1.1985`) were recorded contemporaneously in
  `docs/{night,beach,beach-v2}-2026-12-21.md`.
- For Study v3 (`2026-12-22`), `receipts/state_study_v3_67310908.json` (`net_spent_usd: 0.7206`)
  and `receipts/state_study_v3_67315744.json` (`net_spent_usd: 2.2539`) queried `/users/current/`
  3 seconds after `DELETE /instances/{id}/`. Vast.ai settles the final ~60 s billing tick shortly
  afterward: the first settlement is directly visible inside `67315744`'s `credit_before`
  (`3.5244 → 2.6527 = US$ 0.8717`), and the post-`67315744` settled balance observed on the Vast
  account was `US$ 0.3644` (`2.6527 → 0.3644 = US$ 2.2883`, `US$ 0.0344` above the `+3 s` JSON
  snapshot `US$ 2.2539`).
- For the attention A/B, `receipts/state_attention-ab-2026-12-22_67423732.json` records
  `net_spent_usd: 1.0142` right after teardown. The balance settled at `US$ 4.2933` when read again
  later (`5.3644 → 4.2933 = US$ 1.0712`, `US$ 0.0569` above the snapshot), with no instances left.

## Cost per clip vs Cost per Commercial-Usable Take (Study v3, `--use-sage-attention`, US\$ 0.646/h)

From Study v3's **43/43 blind motion evaluation** ([docs/study-v3-2026-12-22.md](study-v3-2026-12-22.md)):

| Model (`--use-sage-attention`) | Warm new-prompt time | Marginal GPU+disk cost / clip | Blind Commercial-Usable (`subj=1 & mot=2`, 95% CI) | Strict: and no other people in frame | **Marginal GPU Cost / Usable Take** | Blind Acceptable+ (`subj=1 & mot>=1 & cam>=1`) | Marginal GPU Cost / Acceptable+ Take |
|---|---:|---:|---:|---:|---:|---:|---:|
| **LTX-2.5 distilled int8** (with stereo audio) | 26.3 s | **US\$ 0.0047** | **11/12 (91.7%)** `[65–99%]` | **11/12** | **US\$ 0.0052** | 12/12 (100.0%) | **US\$ 0.0047** |
| **Wan 2.2 A14B fp8 + Lightning 4-step** | 151.2 s | **US\$ 0.0271** | **5/12 (41.7%)** `[19–68%]` | **3/12** | **US\$ 0.0651** | 8/12 (66.7%) | **US\$ 0.0407** |
| **HunyuanVideo 1.5 720p fp16** | 760.0 s | **US\$ 0.1364** | **5/7 (71.4%)** `[36–92%]` | **4/7** | **US\$ 0.1909** | 5/7 (71.4%) | **US\$ 0.1909** |
| **Wan 2.2 TI2V-5B fp16** | 110.9 s | **US\$ 0.0199** | **0/12 (0.0%)** `[0–24%]` | **0/12** | **N/A (0/12 observed)** | 3/12 (25.0%) | **US\$ 0.0796** |

*Strict* also rejects clips with strangers in the background, which every prompt forbids and the blind rating
missed ([correction](study-v3-2026-12-22.md#correction-2026-12-26-background-people)). Costs per take and tests use the blind column; on the strict count, a usable take
costs US\$ 0.109 with `Wan 14B + Lightning` and US\$ 0.239 with `Hunyuan 1.5`. LTX-2.5 does not change.

- **Why "cost per generated clip" misleads without blind rating:** `Wan 2.2 TI2V-5B` costs only
  US\$ 0.020 per raw clip, yet delivered **0/12 commercial-usable clips** in motion (`p = 0.001`
  vs LTX-2.5; and cost US\$ 0.080 even per camera-valid minor-artefact clip), whereas `LTX-2.5`
  cost **US\$ 0.0052 per commercial take** (and **~US\$ 0.03–0.05 per commercial take all-in**
  even if you rent a machine just to download LTX-2.5's ~39 GB weights and generate 20 clips).
