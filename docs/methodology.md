# Methodology

A complete technical record of what ran, on which machine, and how every figure in this
repository was measured by Marcelo Samoilenko on 2026-12-21 and 2026-12-22 (UTC). For the
flagship controlled protocol (single 575 W host, `--use-sage-attention`, WebSocket per-node
timing across 3 isolated regimes, 17-checkpoint SHA-256 manifest + exact byte-size verification,
and 43/43 blind human motion evaluation), see **[docs/study-v3-2026-12-22.md](study-v3-2026-12-22.md)**.

## Hosts and instances

| Round | Vast offer | Verification | Location | GPU | Offer RAM (container view) | Effective CPUs | Peak GPU power (`vram_*.csv`) | Instance | Created → destroyed (UTC) | Rate (GPU+disk) |
|---|---|---|---|---|---:|---:|---:|---|---|---:|
| **Study v3 (43 clips)** | `66660834` | `verified` | Pennsylvania, US | RTX 5090 | 64.4 GB (252 GiB host) | 16 (64 host threads) | **588.4 W** (`575 W` limit) | `67315744` | 2026-12-22 11:40:18 → 14:42:18 (182.0 m) | US\$ 0.64606/h |
| Night (v1) | `66287634` | `deverified` | Texas, US | RTX 5090 | 77 GB (235 GB cgroup) | 51 | 585.0 W | `67162539` | 2026-12-21 17:11:56 → 18:55:32 (103.6 m) | US\$ 0.56222/h |
| Beach v1 (3 fast) | `66716598` | `verified` | New Jersey, US | RTX 5090 | 64 GB (~503 GiB host) | 32 (256 host threads) | **417.4 W** | `67182700` | 2026-12-21 19:32:07 → 19:45:46 (13.7 m) | US\$ 0.72222/h |
| Beach v1 (Hunyuan) | `66194388` | `verified` | Italy | RTX 5090 | 516 GB (~503 GiB) | 128 | 582.3 W | `67189124` | 2026-12-21 20:15:30 → 20:44:48 (29.3 m) | US\$ 0.97467/h |
| Beach v2 (all 4) | `56881594` | `verified` | Puerto Rico | RTX 5090 | 129 GB | 64 | 586.2 W | `67197264` | 2026-12-21 21:13:52 → 22:29:20 (75.5 m) | US\$ 0.74074/h |

- Failed attempt between Night and Beach v1: instance `67181636` on the Texas offer `66287634`
  failed container startup (`failed to inject CDI devices ... gpu=8: unknown`), was destroyed
  after 7.3 min (`19:24:36 → 19:31:53 UTC`), and cost **US\$ 0.0062** (see
  `receipts/state_failed_cdi_67181636.json`).
- Inside a Vast container, `nproc` and `free` sometimes show the physical host (`256` threads
  and `~503 GiB` RAM on New Jersey; `773,299 MB` host RAM limited by cgroup to `234,756 MB` on
  Texas in `logs/comfyui_night.log`), whereas the guaranteed allocation is the offer's
  `cpu_cores_effective` and `cpu_ram`. Both are noted above to avoid confusion across reports.
- Notice the **417.4 W** peak power cap on the New Jersey RTX 5090 versus **578–586 W** on the
  other three hosts: always inspect `nvidia-smi -q -d POWER` before benchmarking on rented GPUs.

## Software stack (from `logs/comfyui_night.log`)

- Container image: `vastai/comfy:v0.49.0-cuda-13.2-py312`
- **ComfyUI v0.49.0**, revision `81ede543` (`2026-12-14`), `comfy-aimdo` v0.6.2 (`DynamicVRAM`
  enabled, `cudaMallocAsync`, async weight offloading with 2 streams)
- **PyTorch `2.10.0+cu130`**, Python `3.12.16`
- **Attention backend actually used:**
  - **Exploratory v1/v2 (2026-12-21):** **PyTorch native SDPA** (`Using pytorch attention`,
    including in the VAE). Although `xformers 0.0.36` was installed in the image,
    `logs/comfyui_night.log` records `WARNING[XFORMERS]: ... No module named 'mslk'`, and
    `--use-sage-attention` was not passed.
  - **Controlled Study v3 (2026-12-22):** **SageAttention** (`--use-sage-attention`), validated
    numerically on boot against PyTorch SDPA on RTX 5090 (`max_abs_diff = 0.00867`); compared
    across ~575–586 W sessions (`beach-v2` SDPA → `Study v3` SageAttention), warm generation
    times were **23% to 43%** lower ([docs/study-v3-2026-12-22.md](study-v3-2026-12-22.md)).
    A later same-host A/B measured 33% on Wan A14B and 5% on LTX-2.5 ([result](attention-ab-protocol.md)).
- UI → API workflow converter: `comfyui-workflow-to-api-converter-endpoint` v2.3.0.
- Host NVIDIA drivers noted interactively from `nvidia-smi`: `620.70.06` (Texas), `620.85.02`
  (Italy), `595.99.02` (Puerto Rico); New Jersey driver was not recorded (`receipts/*.json`
  store Vast contract metadata only, not driver versions).

## Standardized output specification

- **121 frames · 24 fps · 5.0417 s · batch size 1**, verified with `ffprobe` on all 76 clip MP4s
  (43 in Study v3, 17 in exploratory v1/v2 and 16 in the attention A/B).
- Resolution: **`1280×704`** for Wan 2.2 (5B, A14B, A14B+Lightning) and LTX-2.5; **`1280×720`**
  (template-native) for HunyuanVideo 1.5.
- Seeds: `42` in `night` and `beach` v1; `42` and `1234` in `beach-v2`.

### Prompts

- **Night (`benchmarks/night-2026-12-21/prompt.txt`):** rainy neon-lit street, a young woman
  with curly dark hair walking toward the camera under a clear umbrella, slow dolly-in, sound
  described in prose.
- **Beach v1 (`benchmarks/beach-2026-12-21/prompt.txt`):** sunny tropical beach at midday, a
  young woman in a light summer dress walking along the shoreline, `"camera tracks alongside
  her, then slowly pushes in"`, sound in prose.
- **Beach v2 (`benchmarks/beach-v2-2026-12-21/prompt.txt`):** prescriptive single-shot prompt:
  `"Exactly one person in frame"`, yellow summer dress, explicit left/right scene layout, a
  **time-coded shot list** (`0-1 s` knees-up wide shot, `1-3 s` walk toward camera with matched
  camera pull-back, `3-5 s` stop + laugh + push-in to face close-up), and `"No cuts, no
  on-screen text, no other people"`.

Negative prompts were kept at each official Comfy-Org template default (Wan: Chinese quality
exclusion list; LTX: `pc game, console game, video game, cartoon, childish, ugly`; Hunyuan:
empty string `""`).

## Per-model settings (verified against `benchmarks/*/final/*.json`)

| Model / configuration | Checkpoint(s) | Steps | CFG | Sampler / scheduler | Shift & notes |
|---|---|---:|---:|---|---|
| Wan 2.2 TI2V-5B | `wan2.2_ti2v_5B_fp16` + `umt5_xxl_fp8_e4m3fn_scaled` + `wan2.2_vae` | 20 | 5.0 | `uni_pc` / `simple` | `ModelSamplingSD3` shift `8` |
| Wan 2.2 T2V-A14B (20 steps) | `wan2.2_t2v_{high,low}_noise_14B_fp8_scaled` + `umt5_xxl_fp8` + `wan_2.1_vae` | 20 (`10` high + `10` low) | 3.5 | `euler` / `simple` | shift `5`; stage 2 `noise_seed=0`, `add_noise=disable` |
| Wan 2.2 A14B + Lightning | same + `wan2.2_t2v_lightx2v_4steps_lora_v1.1_{high,low}_noise` (strength `1.0`) | 4 (`2` high + `2` low) | 1.0 | `euler` / `simple` | shift `5` |
| HunyuanVideo 1.5 720p T2V | `hunyuanvideo1.5_720p_t2v_fp16` + `qwen_2.5_vl_7b_fp8_scaled` + `byt5_small_glyphxl_fp16` + `hunyuanvideo15_vae_fp16` | 20 | 6.0 | `euler` / `simple` | `ModelSamplingSD3` shift `7`; `1280×720` |
| LTX-2.5 distilled int8 | `ltx-2.5-22b-distilled-transformer-comfy-int8-convrot` + `gemma4-12b-with-proj-ltx-2.5-comfy-int8-convrot` + video/audio bf16 VAEs + x2 spatial latent upscaler | `8 + 3` (manual sigmas: 9 then 4 values) | `1.0` (video & audio) | `euler_ancestral` | joint audio+video latent generation + 2nd-stage latent upsample |

Model weights came from `Comfy-Org/Wan-2.2`, `Comfy-Org/Hunyuan-Video-1.5`, and (for the
2026-12-21 sessions) `comfyicu/LTX-2.5` (see [NOTICE.md](../NOTICE.md) regarding upstream
`Lightricks/LTX-2.5` licence acceptance and unrecorded weight checksums).

## Graph edits relative to upstream Comfy-Org templates

- Set positive prompt text, seed(s), and `SaveVideo.filename_prefix`.
- Standardized resolution/duration to `1280×704`, `24 fps`, `121 frames` on Wan A14B (template
  shipped `640×640` @ `16 fps`) and LTX-2.5 (template shipped `768×512`, `97 frames`), while
  keeping Wan 5B (`1280×704`) and Hunyuan 1.5 (`1280×720`) at their template resolutions.
- Resolved `ComfySwitchNode` branches statically (selecting non-LoRA vs 4-step Lightning LoRA on
  Wan A14B, and bypassing the optional LLM prompt-enhancer branch on LTX-2.5) and pruned
  unreachable nodes from `SaveVideo` backward (`scripts/make_final.py`).
- Fixed an automated UI→API converter bug on LTX-2.5: `LTXVEmptyLatentAudio.batch_size` had been
  emitted as `25` (shifted from the frame-rate widget), causing a `RuntimeError` in
  `comfy.utils.pack_latents` (`Expected size 1 but got size 25`) after `107.96 s` on the first
  night attempt (`logs/comfyui_night.log`). Setting `batch_size` to `1` fixed it.

## Measurement definitions and known instrumentation artefacts

- **Wall time (`wall_sec`):** client-side elapsed time in `scripts/run_one.py` from
  `POST /prompt` until polling `GET /history/{prompt_id}` (every 3 s) observes completion.
  Because of the 3 s polling interval, `wall_sec` is `0.5–2.8 s` longer than ComfyUI's internal
  `execution_start → execution_success` timestamp span (`~7%` overhead on the 27.2 s warm LTX
  run, `<2%` on all runs `>= 73 s`). Both timestamps exist inside `benchmarks/*/results/*.json`.
- **VRAM (`vram_*.csv`):** `nvidia-smi --query-gpu=timestamp,memory.used,memory.total,utilization.gpu,power.draw --format=csv,noheader,nounits -lms 500`.
  `nvidia-smi` reports binary **MiB** (`memory.total = 32607` MiB = `31.84 GiB`; CUDA visible
  total in ComfyUI log = `32171` MiB = `31.42 GiB`). Early drafts divided MiB by `1000` and
  labelled the result "GB"; all current tables standardize on **GiB (`MiB / 1024`)** while
  keeping raw MiB in `results.csv` and `vram_*.csv`.
- **Why peak `nvidia-smi` VRAM is not a model's minimum VRAM floor:** ComfyUI v0.49.0 uses
  `comfy-aimdo` (`DynamicVRAM`) with `cudaMallocAsync`, staging weights up to the available GPU
  budget and retaining allocations across runs (`0 models unloaded` in `comfyui_night.log`).
  Many runs began with `6–25 GiB` already allocated from the preceding model, and even clean
  first-in-session runs (`start = 508 MiB`) filled `27.1–31.3 GiB`. For LTX-2.5, staged model
  components alone sum to `~38.1 GB` (`14,612 + 20,484 + 949 + 693 + 1,404 MB`), proving active
  host-RAM offloading on 32 GiB.
- **Session-level ComfyUI node caching (`execution_cached`) and background I/O:**
  1. **Cross-model cache in single-session runs:** `Wan 5B` and `Wan 14B` share
     `umt5_xxl_fp8_e4m3fn_scaled.safetensors`. Whenever `Wan 14B` or `Wan 14B + Lightning` ran
     after `Wan 5B` with the same prompt, ComfyUI served `CLIPLoader` (`128:71`) and positive
     `CLIPTextEncode` (`128:89`) from `execution_cached`. Similarly, `night/ltx25` (`162.3 s`)
     reused 22 cached nodes (including Gemma 4 12B and both prompt encodings) from the failed
     108.0 s `batch_size=25` run right before it.
  2. **Seed-42 vs seed-1234 in `beach-v2`:** because seed 1234 used the **same prompt** as seed
     42 right after it, ComfyUI cached every upstream loader and `CLIPTextEncode` node (`25/31`
     nodes cached on LTX-2.5, `17/22` on Lightning, `10/14` on Hunyuan, `7/11` on Wan 5B). Thus
     the seed-1234 timings measure **same-prompt warm re-sampling** (text encoder skipped), not
     a multi-prompt warm queue.
  3. **Background download in `beach-v2`:** `scripts/remote/run_all_v2.sh` ran `ltx25_s1234`,
     `wan5b` (both seeds), and `wan14b_lightning` (both seeds) while `dl_hunyuan.sh` was
     downloading ~29 GB of Hunyuan weights in four background `wget` streams on the same disk.
- **Audio verification (`ffmpeg -af volumedetect`):** only the 4 LTX-2.5 clips carry an audio
  stream (`aac`, stereo). Measured levels:
  - `night` (`bench_ltx25_00001_.mp4`): `mean_volume -38.6 dB`, `max_volume -18.6 dB`
  - `beach` v1 (`beach_ltx25_00001_.mp4`): `mean_volume -36.3 dB`, `max_volume -13.9 dB`
  - `beach-v2` seed 42 (`v2_ltx25_s42_00001_.mp4`): `mean_volume -45.3 dB`, `max_volume -23.2 dB`
  - `beach-v2` seed 1234 (`v2_ltx25_s1234_00001_.mp4`): `mean_volume -49.4 dB`, `max_volume -27.7 dB`

## Vast.ai offer filter (`scripts/pick_strict.py`)

- Round 1 (`night`) omitted `verified=True` and rented a `deverified` host (`66287634`), which
  later threw a CDI GPU injection error when re-rented.
- From the Italy round onward, offers were filtered with `scripts/pick_strict.py`:
  `verified=True`, `rentable=True`, `rented=False`, `1× RTX 5090`, `reliability2 >= 0.99`,
  `cpu_ram >= 32000`, `cpu_cores_effective >= 13`, `disk_bw >= 1000`, `inet_down >= 500`,
  `disk_space >= requested`, excluding `, CN` geolocation, older Xeon/Core CPUs, and drivers
  `< 580`. In Study v3 (`2026-12-22`), `scripts/pick_strict.py` and `scripts/run_study_v3.py`
  added `"gpu_max_power": {"gte": 575}` directly to the `/bundles/` query plus a mandatory
  post-boot `nvidia-smi --query-gpu=power.limit` gate (`>= 575 W`), after catching 400 W, 450 W,
  and 500 W caps on three verified offers.
