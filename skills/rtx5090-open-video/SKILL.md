---
name: rtx5090-open-video
description: >-
  Estimate what AI video costs before spending, choose between a rented RTX 5090 and a paid API, and run
  open-weights 720p text-to-video models (LTX-2.5 with audio, Wan 2.2) in ComfyUI on Vast.ai, using measured
  times, VRAM and dollars per clip. Renting and paid APIs cost real money: ask the user before spending.
  Use when someone asks how much an AI video costs, plans a cloud GPU text-to-video batch, compares a rental
  with a video API, or screens RTX 5090 hosts for hidden power caps.
---

# AI video: what it costs, and how to run it on a rented RTX 5090

Based on the measurements in [`msamoilenko/rtx5090-open-video-study`](https://github.com/msamoilenko/rtx5090-open-video-study)
([costs](https://github.com/msamoilenko/rtx5090-open-video-study/blob/main/docs/costs.md), last updated 2026-12-26).

**Before spending anything:** renting a GPU and calling a paid API both spend the user's money. Show the offer or the
price per second, the estimated total and a spending cap, and wait for an explicit yes. Ask again for each new rental,
including a replacement host, and for each new API batch. After teardown, confirm that no instance is left running.

**Limits of the evidence:** four scenes, text-to-video only, 12 clips per model. The repository measures cost and does
not rank quality. Show the user clips from their own prompt before any large batch.

## 1. Estimate the cost, then choose the route

Ask for the length of the video and how many tries per clip the user expects. Then:

```text
clips  = video_seconds / 5 × tries
rental = hourly_rate × (setup_hours + clips × machine_seconds_per_clip / 3600) + download_gb × net_rate
api    = video_seconds × tries × price_per_second
```

Reference, 10 minutes of video with every clip working first time: **US\$ 0.75 – 1.40** with LTX-2.5 on a rental,
**US\$ 42 – 76** on three APIs. Measured machine time per LTX-2.5 clip, gaps
included, was 22.8 and 39.4 s, with a start of US\$ 0.07 and 0.55. Tries multiply the API bill in full. Prices change: open the provider's page and the live
Vast.ai offers before quoting a number.

| Model on a 575 W RTX 5090 | Time per clip, model loaded | Peak VRAM | GPU cost per clip | Check first |
|---|---:|---:|---:|---|
| **LTX-2.5 distilled int8**, with audio | 26 s (16 s on a faster host) | 31.2 GiB | ~US\$ 0.005 | [LTX-2.x licence](https://raw.githubusercontent.com/Lightricks/LTX-2/main/LICENSE-2_x): paid licence from US\$ 10M annual revenue |
| **Wan 2.2 14B fp8 + Lightning**, 4 steps | 151 s | 29.8 GiB | ~US\$ 0.027 | Apache-2.0. Strangers appeared in the background of 6 of 12 clips |
| **Wan 2.2 5B fp16** | 111 s | 29.0 GiB | ~US\$ 0.020 | Apache-2.0 |

- **A handful of clips, or nobody to watch a machine:** a paid API is simpler. At US\$ 0.35 or more per API clip the
  rental was cheaper in dollars from the second clip in both sessions, but setup takes someone's time.
- **Dozens of clips or many tries:** the rental.
- **The licence decides before the price.** MiniMax H3 and HunyuanVideo 1.5 forbid using or showing the model's
  outputs in some places (H3: EU, UK, South Korea and US; Hunyuan: EU, UK and South Korea), so a video for a global
  audience needs the vendor's authorisation. Read the current licence, and never call this legal advice.
- **History:** in December 2026 one person, the author, rated these models. The ratings are an opinion and are kept in
  [history-2026-12.md](https://github.com/msamoilenko/rtx5090-open-video-study/blob/main/docs/history-2026-12.md).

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
  The current version completed one real rental with a confirmed teardown. Its emergency paths, for a run that hangs,
  have **not had to fire on a real rental**. Watch the Vast.ai console during the first run.
- **QA in motion, never on stills alone:** inspect every candidate clip in loop playback (and check
  LTX-2.5 audio loudness via `ffmpeg -filter_complex ebur128=peak=true`). When comparing models or
  prompts, normalize clips with [make_blind_pack.py](https://github.com/msamoilenko/rtx5090-open-video-study/blob/main/scripts/make_blind_pack.py) (`1280×704`
  CBR `8 Mbps`, `-an -map_metadata -1`) to eliminate codec/resolution/audio bias.
