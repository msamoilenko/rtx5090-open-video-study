---
name: rtx5090-open-video
description: >-
  Choose and run open-weights 720p text-to-video models (LTX-2.5 with native stereo audio,
  Wan 2.2 A14B + 4-step Lightning, HunyuanVideo 1.5) in ComfyUI on a rented single RTX 5090
  (Vast.ai), using measured times, costs and pass rates. Renting costs real money: ask the user
  before creating an instance. Use when automating or planning cloud GPU text-to-video batches, selecting
  open video models by cost per usable take, screening RTX 5090 hosts for hidden TDP caps, or
  running blind motion QA.
---

# Open-Weights Text-to-Video on a Rented RTX 5090

Empirical runbook derived from the 60-clip controlled field study and 43/43 blind motion evaluation
in [`msamoilenko/rtx5090-open-video-study`](https://github.com/msamoilenko/rtx5090-open-video-study)
([full Study v3 report](https://github.com/msamoilenko/rtx5090-open-video-study/blob/main/docs/study-v3-2026-12-22.md)).

**Before renting anything:** renting a GPU spends the user's money. Show the user the offer, the hourly
price, the estimated total and a spending cap, and wait for an explicit yes. Ask again for each new
rental, including a replacement host. After teardown, confirm that no instance is left running.

**Limits of the evidence:** one person rated all 43 clips, on one host, with four scenes and up to three
seeds per scene. Treat the pass rates as a starting point and check your own clips in motion.

## 1. Choose the Right Model by Cost per Usable Take (Not Cost per Clip)

All timings below are measured on a verified **575 W RTX 5090 (`32,607 MiB`)** running
`vastai/comfy:v0.49.0-cuda-13.2-py312` with **`--use-sage-attention`** at `121 frames · 24 fps · 5.04 s`
(`1280×704` LTX/Wan; `1280×720` Hunyuan) at ~US\$ 0.65/h:

| Use case | Recommended model | Warm time (`T_warm_prompt`) | Blind commercial pass (`subj=1 & mot=2`) | Marginal GPU cost / commercial take | Key constraint |
|---|---|---:|---:|---:|---|
| **Default production B-roll, full-body walking, lateral camera tracking, or ambient stereo audio** | **LTX-2.5 distilled int8** (8+3 stages) | **26.3 s** (`22.8 s` same-prompt seed sweep) | **11/12 (91.7%)** (95% CI `65–99%`) | **~US\$ 0.005** | Accept upstream `Lightricks/LTX-2.5` Community License (check commercial revenue tier). |
| **Apache-2.0 commercial licence required (close-ups, portraits, hands/tabletop)** | **Wan 2.2 T2V-A14B fp8 + 4-step Lightning LoRA** | **151.2 s** | **5/6 (83%)** on close/medium (`5/12` overall, CI `19–68%`; `3/12` if strangers in the background count as a failure) | **~US\$ 0.065** | **Never use for full-body walking** (`0/3` pass — 4-step distillation leaves feet sliding in place). |
| **Hero close-up skin texture or low-light neon reflections when time allows** | **HunyuanVideo 1.5 720p fp16** (20 steps) | **760.0 s** (12.7 min) | **5/7 (71.4%)** (95% CI `36–92%`, indistinguishable from LTX at `N=7`; `4/7` if strangers in the background count as a failure) | **~US\$ 0.191** | 37× costlier per take than LTX-2.5; verify Tencent jurisdictional exclusions ([NOTICE.md](https://github.com/msamoilenko/rtx5090-open-video-study/blob/main/NOTICE.md)). |
| **Low-volume (< 15 clips/mo), 1080p+, or lip-sync dialogue** | **Commercial API / subscription** | — | — | — | 39–118 GB weight downloads outweigh GPU savings on tiny one-off jobs ([costs.md](https://github.com/msamoilenko/rtx5090-open-video-study/blob/main/docs/costs.md)). |

> **Trap — do not pick `Wan 2.2 TI2V-5B fp16` from static keyframes:** it looks sharp on still
> contact sheets and costs only US\$ 0.020/clip, but scored **0/12 commercial-usable** (95% Wilson
> CI `0–24%`, exact McNemar `p = 0.001` vs LTX-2.5) in blind motion playback (blown highlights,
> hand morphing) and costs more per minor-artefact take than both LTX-2.5 and Wan 14B + Lightning.

---

## 2. Mandatory Vast.ai RTX 5090 Screening & Boot Gates

1. **Filter out silently power-capped offers before renting:**
   3 of the first 4 cheapest `verified` RTX 5090 offers tested on Vast.ai were software-capped at
   **400 W, 450 W, and 500 W**. Always include `"gpu_max_power": {"gte": 575}` and
   `"verified": {"eq": true}` in `/api/v0/bundles/` queries (implemented in
   [pick_strict.py](https://github.com/msamoilenko/rtx5090-open-video-study/blob/main/scripts/pick_strict.py)), alongside `reliability2 >= 0.99`,
   `disk_bw >= 1000`, `inet_down >= 500`, and `driver_version >= 580`. Offers also state `pcie_bw`: ask for `>= 20`.
2. **Run a 30-second hardware & kernel pre-flight before downloading weights:**
   Before starting 39–118 GB checkpoint downloads, verify over SSH:
   - `nvidia-smi --query-gpu=power.limit,memory.total --format=csv,noheader,nounits` →
     `power.limit >= 575` W and `memory.total >= 32600` MiB;
   - Pinned host-to-device PCIe bandwidth (`torch.empty(..., pin_memory=True).to("cuda:0")`)
     **`>= 20 GB/s`** (rules out x4/x8 riser bottlenecks for ComfyUI `DynamicVRAM` offloading);
   - `sageattention.sageattn` numerical equivalence against `scaled_dot_product_attention` on
     `cuda:0` (`max_abs_diff < 0.08`), plus a ComfyUI `--help` / clean boot smoke check.
   If any gate fails, destroy the instance immediately (`< $0.01` cost), then ask the user before renting the next offer.
3. **Always launch ComfyUI with `--use-sage-attention`:**
   Stock `vastai/comfy:v0.49.0` falls back to PyTorch SDPA unless `--use-sage-attention` is passed
   explicitly. Across comparable ~575–586 W RTX 5090 sessions (`beach-v2` SDPA → `Study v3`
   `--use-sage-attention`), runtimes dropped **23% to 43%** with zero workflow edits.
   On one host, the measured gain was 33% on Wan 14B + Lightning and 5% on LTX-2.5.
4. **Download & SHA-256 verify all checkpoints before timed/production queues:**
   Verify `.safetensors` files against [checkpoints_sha256.json](https://github.com/msamoilenko/rtx5090-open-video-study/blob/main/benchmarks/study-v3-2026-12-21/checkpoints_sha256.json).
   Never run `wget` concurrently with generation (starves NVMe and PCIe offloading).

---

## 3. Prescriptive Single-Subject Prompt Template

Free-form prompts routinely cause 4-step distilled models (`Wan 14B + Lightning`) to duplicate
subjects. Use explicit positive + negative counting and single-shot camera constraints. In Study v3 the main
subject was not duplicated in any of 43 clips, but 7 still had strangers in the background (6 of them `Wan 14B +
Lightning`), so check for them:

```text
Single continuous 5-second shot, <35|50|85>mm lens, <framing & lighting>. Exactly one person in frame: <subject, age, hair, wardrobe>, <concrete physical action & environment layout>. <Explicit camera movement, e.g. camera tracks laterally at matching pace>. Natural skin texture, realistic physics and motion blur. No cuts, no on-screen text, no extra limbs, no other people.
```

- When sweeping multiple seeds for the **same prompt**, submit them back-to-back in the same
  ComfyUI process so `CLIPTextEncode` (`Gemma 4 12B` / `UMT5-XXL` / `Qwen 2.5 VL`) is served from
  `execution_cached` (`TE = 0.0 s`, saving ~3.5 s per clip on LTX-2.5).
- When benchmarking cold start or switching heavy model families in tight RAM, restart the ComfyUI
  process cleanly (`DynamicVRAM` retains 6–25 GiB across runs).

---

## 4. Credential Hygiene, Teardown Watchdogs & Motion QA

- **Secrets:** read `VAST_API_KEY` exclusively from the environment or `~/.config/vastai/vast_api_key`
  (`chmod 700 ~/.config/vastai && chmod 600 ~/.config/vastai/vast_api_key`). Never write keys to
  project files or command arguments.
- **Dual teardown protection:** before renting, spawn an independent detached deadline process
  that issues `DELETE https://console.vast.ai/api/v0/instances/<id>/` at `max_usd / hourly_rate`,
  and wrap your main runner in `try ... finally` that polls `GET /instances/<id>/` until
  `"instances": null` is returned (see [run_study_v3.py](https://github.com/msamoilenko/rtx5090-open-video-study/blob/main/scripts/run_study_v3.py)). Copy
  each generated `.mp4` locally via `scp` immediately after completion so partial runs are never
  lost.
  The current version of that runner has teardown fixes that pass the unit tests but have **not been
  run on a real rental**. Use it as a reference, and watch the Vast.ai console during the first run.
- **QA in motion, never on stills alone:** inspect every candidate clip in loop playback (and check
  LTX-2.5 audio loudness via `ffmpeg -filter_complex ebur128=peak=true`). When comparing models or
  prompts, normalize clips with [make_blind_pack.py](https://github.com/msamoilenko/rtx5090-open-video-study/blob/main/scripts/make_blind_pack.py) (`1280×704`
  CBR `8 Mbps`, `-an -map_metadata -1`) to eliminate codec/resolution/audio bias.
