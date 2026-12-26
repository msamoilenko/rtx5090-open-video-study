# December 2026 study, as first published

Kept unchanged from the README of 2026-12-26. **The quality ratings below are the opinion of one person, the author.**
The guide no longer rates clips: see the [README](../README.md) and the [update protocol](update-protocol.md).

<p align="center">
  <a href="study-v3-2026-12-22.md">
    <img src="assets/v3_hero_video_wall.gif" alt="RTX 5090 Open-Weights Text-to-Video Study v3 — 4-Scene 2x2 Video Wall" width="100%">
  </a>
</p>

| `s1_portrait` — 85 mm Golden-Hour Close-Up ([2×2 MP4](../benchmarks/study-v3-2026-12-21/v3_comparison_s1_portrait_s42_2x2.mp4)) | `s2_hands` — 50 mm Barista Hands & Steam ([2×2 MP4](../benchmarks/study-v3-2026-12-21/v3_comparison_s2_hands_s42_2x2.mp4)) |
|---|---|
| [![s1_portrait 4x6 grid](../benchmarks/study-v3-2026-12-21/contactsheets/v3_grid_s1_portrait_s42.jpg)](../benchmarks/study-v3-2026-12-21/v3_comparison_s1_portrait_s42_2x2.mp4) | [![s2_hands 4x6 grid](../benchmarks/study-v3-2026-12-21/contactsheets/v3_grid_s2_hands_s42.jpg)](../benchmarks/study-v3-2026-12-21/v3_comparison_s2_hands_s42_2x2.mp4) |
| **`s3_walk` — 35 mm Beach Walk + Lateral Track ([2×2 MP4](../benchmarks/study-v3-2026-12-21/v3_comparison_s3_walk_s42_2x2.mp4))** | **`s4_night` — 35 mm Rainy Neon Sidewalk ([2×2 MP4](../benchmarks/study-v3-2026-12-21/v3_comparison_s4_night_s42_2x2.mp4))** |
| [![s3_walk 4x6 grid](../benchmarks/study-v3-2026-12-21/contactsheets/v3_grid_s3_walk_s42.jpg)](../benchmarks/study-v3-2026-12-21/v3_comparison_s3_walk_s42_2x2.mp4) | [![s4_night 4x6 grid](../benchmarks/study-v3-2026-12-21/contactsheets/v3_grid_s4_night_s42.jpg)](../benchmarks/study-v3-2026-12-21/v3_comparison_s4_night_s42_2x2.mp4) |

---

## Headline results — Study v3 (single 575 W host · `--use-sage-attention` · 3 regimes · 43/43 blind-rated in motion)

All clips: **121 frames · 24 fps · 5.04 s · 720p class** (`1280×704` Wan/LTX; `1280×720` Hunyuan),
run on **one verified RTX 5090 host** (Pennsylvania, US; offer `66660834`, instance `67315744`;
**575 W** power limit, **26.8 GB/s** pinned PCIe H2D, **US\$ 0.64606/h**, `--use-sage-attention`
validated on boot, all 17 checkpoints size-verified before timing against the [17-file SHA-256 manifest](../benchmarks/study-v3-2026-12-21/checkpoints_sha256.json) captured 30 min prior, fresh ComfyUI process
before each model's `cold` run). Before inspecting any filename or contact sheet, all **43 clips**
were normalized to identical `1280×704` `8 Mbps` CBR silent MP4s (`4.76–4.84 MiB`, metadata
stripped; `8 px` top/bottom crop on `720p` Hunyuan to prevent aspect-ratio unblinding) and **scored blind in loop playback** across 4 stress-test scenes × 3 seeds (`42, 1234, 2026`).

| Model (`--use-sage-attention`) | Clips (`N`) | `T_cold` (fresh process) | `T_warm_prompt` (new prompt) | `T_warm_seed` (same prompt) | Peak VRAM (`warm_prompt` / `warm_seed`) | Warm GPU cost / clip | Blind Commercial-Usable (`subj=1 & mot=2`, 95% CI) | Strict: and no other people in frame | **Marginal GPU Cost / Commercial-Usable Take** |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **LTX-2.5 distilled int8** (+ stereo audio) | 12 | 64.7 s | **26.3 s** | 22.8 s | `31.2 / 28.0–29.0 GiB` | US\$ 0.0047 | **11/12 (91.7%)** `[65–99%]` | **11/12** | **US\$ 0.0052** (`28.7 s` GPU) |
| **Wan 2.2 A14B fp8 + Lightning 4-step** | 12 | 161.5 s | **151.2 s** | 151.0 s | `29.3–29.8 / 24.2–25.5 GiB` | US\$ 0.0271 | **5/12 (41.7%)** `[19–68%]` | **3/12** | **US\$ 0.0651** (`6.0 min` GPU) |
| **HunyuanVideo 1.5 720p fp16** | 7 | 771.6 s | **760.0 s** | 759.2 s | `31.3 / 31.3 GiB` | US\$ 0.1364 | **5/7 (71.4%)** `[36–92%]` | **4/7** | **US\$ 0.1909** (`17.7 min` GPU) |
| **Wan 2.2 TI2V-5B fp16** | 12 | 120.2 s | **110.9 s** | 110.7 s | `27.7–29.0 / 24.6–25.7 GiB` | US\$ 0.0199 | **0/12 (0.0%)** `[0–24%]` | **0/12** | **N/A — 0/12 observed** (`US$ 0.0796` @ `mot>=1 & cam>=1`) |

*Strict* also rejects clips with strangers in the background, which every prompt forbids and the blind rating
missed ([correction](study-v3-2026-12-22.md#correction-2026-12-26-background-people)). Costs per take and tests use the blind column; on the strict count, a usable take
costs US\$ 0.109 with `Wan 14B + Lightning` and US\$ 0.239 with `Hunyuan 1.5`. LTX-2.5 does not change.

Full per-scene matrix (`s1_portrait`, `s2_hands`, `s3_walk`, `s4_night`), WebSocket per-node
phase breakdown (`Text Encoder` vs `Sampler` vs `VAE`), and `ebur128` LUFS audio telemetry:
**[docs/study-v3-2026-12-22.md](study-v3-2026-12-22.md)**.

### What stands out once confounds are removed

1. **Blind motion evaluation flipped the static contact-sheet verdict on `Wan 2.2 TI2V-5B` (`0/12` observed, exact McNemar `p = 0.001` vs `LTX-2.5`):**
   On static 6-frame sheets, `Wan 5B` looked like a vibrant budget baseline. Watched blind in
   motion, **0/12 clips** reached commercial quality (95% Wilson CI `0–24%`; `8/12` broken
   motion/hands). Even at the camera-gated `motion >= 1 & cam >= 1` bar (`3/12 = 25%`), it costs
   **US\$ 0.080 per acceptable take** — costlier than both `LTX-2.5` and `Wan 14B + Lightning`.
2. **`LTX-2.5 distilled int8` paired top sample approval (`11/12 = 91.7%`, 95% CI `65–99%`) with
   a `4×` to `29×` speed advantage (US\$ 0.0052/usable take):** the only model to go `3/3`
   commercial-usable on full-body barefoot beach walking with lateral camera tracking (`s3_walk`),
   `3/3` on golden-hour portrait (`s1_portrait`) and rainy night (`s4_night`), and `2/3`
   commercial (`3/3` acceptable+) on coffee-mug hand interaction (`s2_hands`), plus native stereo
   audio (`median -37.5 LUFS`).
3. **With prescriptive subject counting (`"Exactly one person in frame ... no other people"`) the main
   subject was not duplicated in any of the 43 clips, but `no other people` was not always obeyed:**
   7 clips (6 `Wan 14B + Lightning`, 1 `Hunyuan`) show strangers in the background
   ([correction, 2026-12-26](study-v3-2026-12-22.md#correction-2026-12-26-background-people)).
   `Wan 14B + Lightning` (which duplicated subjects in free-form v1 prompts) was rated `5/6`
   commercial on close/medium shots (`s1_portrait`, `s2_hands`), failing specifically on
   full-body walking (`0/3` on `s3_walk`; paired two-sided McNemar vs LTX-2.5 `p = 0.070`).
4. **`HunyuanVideo 1.5` (`5/7 = 71.4%`, 95% CI `36–92%`) is statistically indistinguishable from
   `LTX-2.5` in visual pass rate at `N=7` (`6/7` vs `5/7` shared pairs, `p = 1.00`),** delivering
   photographic skin and night lighting, but at **US\$ 0.191 / usable take** (`37×` LTX-2.5's
   marginal GPU cost).
5. **Cross-session runtime dropped 23–43% between stock `beach-v2` (PyTorch SDPA) and `Study v3`
   (`--use-sage-attention`):** across ~575–586 W verified RTX 5090 hosts (`Wan 5B` `144 → 111 s`,
   `Wan 14B Lightning` `246 → 151 s`, `Hunyuan 1.5` `1340 → 760 s`), with `< 1 s` warm variance
   (cross-session comparison). A later [same-host A/B](attention-ab-protocol.md) measured **−33%** on
   `Wan 14B Lightning` (`224 → 149 s`) and only **−5%** on `LTX-2.5` (`22.6 → 21.5 s`).
6. **3 of 4 cheapest `verified` RTX 5090 offers on Vast.ai were silently power-capped at
   400–500 W:** our pre-flight gate rejected `400 W`, `450 W`, and `500 W` hosts before we added
   `"gpu_max_power": {"gte": 575}` directly to `scripts/pick_strict.py`.
7. **Marginal vs all-in session cost:** on the 43-clip v3 production instance, pure GPU
   generation was **US\$ 1.58** (`US$ 1.5825` across `8,818 s`) while total settled rental
   (including 17.4 min to download 118.15 GB) was **US\$ 2.29** (**US\$ 0.053/clip all-in**, or
   **US\$ 0.109 per commercial-usable clip** pooled across all 4 models). Symmetric API comparison
   in [docs/costs.md](costs.md).

---

## Earlier exploratory rounds (v1 & v2 — stock PyTorch SDPA, 2026-12-21)

Kept in full with all raw clips and logs as the baseline that exposed the four confounds above
(do not compare wall times across hosts; NJ ran capped at ~417 W, and sequential runs shared
ComfyUI's `umt5_xxl` / prompt cache — see [docs/methodology.md](methodology.md)):

- **Beach v2 (`benchmarks/beach-v2-2026-12-21/`, Puerto Rico `verified` ~586 W, US\$ 0.74074/h,
  PyTorch SDPA, 8 clips = 4 models × 2 seeds):** cold / same-prompt warm — `LTX-2.5`
  `73.7 / 27.2 s` · `Wan 5B` `159.4 / 144.2 s` · `Wan 14B + Lightning` `253.4 / 246.0 s` ·
  `Hunyuan 1.5` `1330.3 / 1345.8 s`. Report: [docs/beach-v2-2026-12-21.md](beach-v2-2026-12-21.md).
- **Night v1 (`benchmarks/night-2026-12-21/`, Texas `deverified` ~585 W, US\$ 0.56222/h, PyTorch
  SDPA, 5 clips incl. 20-step `Wan 14B` at `2355.3 s` vs 4-step `Lightning` at `258.0 s` = `9.1×`):**
  Report: [docs/night-2026-12-21.md](night-2026-12-21.md).
- **Beach v1 (`benchmarks/beach-2026-12-21/`, NJ `verified` ~417 W + Italy `verified` ~582 W,
  4 clips):** Report: [docs/beach-2026-12-21.md](beach-2026-12-21.md).

## Limitations

- **Single human rater & T2V scope:** Study v3 blind ratings (`43/43` clips) were scored by one
  domain evaluator (the author, commercial photography/retouching); multi-rater inter-annotator
  agreement and image-to-video (I2V) workflows are the natural next extensions.
- **Template-default hyperparameters & quantisation:** each model ran its official Comfy-Org
  template defaults (`int8` distilled 8+3 stages on LTX-2.5, `fp8` + 4-step LoRA on Wan A14B
  Lightning, `fp16` 20 steps on Wan 5B and Hunyuan 1.5; `1280×704` vs `1280×720`).
- **Sample size & statistical power:** `12` clips per fast model (`4 scenes × 3 seeds`) and `7`
  clips for `Hunyuan 1.5` clearly separate `LTX-2.5` from `Wan 5B` (`11/12` vs `0/12`, exact
  McNemar `p = 0.001`), provide suggestive evidence against `Wan 14B + Lightning` (`p = 0.070`),
  and do **not** separate `LTX-2.5` from `Hunyuan 1.5` in visual pass rate (`6/7` vs `5/7`,
  `p = 1.00`). Qualitative failure notes were written post-unblinding.
- **Four scenes, not twelve independent samples:** the 3 seeds of a scene share its prompt, so those
  p-values overstate the evidence. Counting each scene once, `LTX-2.5` vs `Wan 5B` is `4` scenes to `0`
  (`p = 0.125`), and vs `Wan 14B + Lightning` `2` to `0` (`p = 0.50`).
- **Blinding and audio:** names, codec and sound were hidden, but brightness alone still told the models
  apart in 2 of 4 scenes. Audio loudness was measured; its quality and sync were not.
