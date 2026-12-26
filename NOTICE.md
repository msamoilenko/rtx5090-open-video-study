# Third-party notices and repository licensing

This repository contains **generated outputs, prompt graphs, scripts and measurements** —
it does not redistribute model weights. Upstream references below were recorded on
2026-12-21; always check the upstream source for the binding legal text.

## Repository licence map

| Path / artefact | Licence | File |
|---|---|---|
| `scripts/` (original Python & shell scripts) | MIT | [LICENSE](LICENSE) |
| Original prose, tables, CSV/JSON measurements, `receipts/`, contact-sheet layouts | CC BY 4.0 | [LICENSE-CC-BY-4.0](LICENSE-CC-BY-4.0) |
| Upstream workflow templates (`benchmarks/night-2026-12-21/workflows/video_*.json`, `benchmarks/update-2026-12-h3/base/`), `docs/reference/ui-to-api.md`, `docs/reference/comfy-org-benchmark-api/*.json` | MIT (Comfy Org) | [docs/reference/LICENSE-comfy-org](docs/reference/LICENSE-comfy-org) |
| Generated clips (`benchmarks/*/*.mp4`, `benchmarks/*/clips/*.mp4`) and extracted frames (`benchmarks/*/contactsheets/`) | Research outputs — compilation/annotations CC BY 4.0; model output terms below apply | This file |

## Third-party components used in the experiments

| Component | Source | Licence (as listed upstream) |
|---|---|---|
| Wan 2.2 TI2V-5B | https://huggingface.co/Wan-AI/Wan2.2-TI2V-5B | Apache-2.0 |
| Wan 2.2 T2V-A14B | https://huggingface.co/Wan-AI/Wan2.2-T2V-A14B | Apache-2.0 |
| ComfyUI repack of Wan 2.2 | https://huggingface.co/Comfy-Org/Wan-2.2 | Apache-2.0 |
| Wan 2.2 Lightning LoRA (v1.1, 4-step) | https://huggingface.co/lightx2v/Wan2.2-Distill-Loras | Apache-2.0 |
| HunyuanVideo 1.5 | https://huggingface.co/tencent/HunyuanVideo-1.5 · repack: https://huggingface.co/Comfy-Org/Hunyuan-Video-1.5 | Tencent Hunyuan Community License |
| LTX-2.5 | https://huggingface.co/Lightricks/LTX-2.5 (gated) · ComfyUI int8 repack used during the 2026-12-21 runs: `comfyicu/LTX-2.5` | LTX-2.x Community License |
| ComfyUI workflow templates & reference guide | https://github.com/Comfy-Org/workflow_templates | MIT ([docs/reference/LICENSE-comfy-org](docs/reference/LICENSE-comfy-org)) |
| Workflow → API converter endpoint | https://github.com/SethRobinson/comfyui-workflow-to-api-converter-endpoint | Unlicense |
| ComfyUI (runtime) | https://github.com/comfyanonymous/ComfyUI | GPL-3.0 |
| Vast.ai `vastai/comfy` image (runtime) | Docker Hub `vastai/comfy` | Vast.ai terms |

## Model-licence and provenance notes

- **LTX-2.x Community License** — upstream `Lightricks/LTX-2.5` is gated and requires
  accepting the LTX-2.x Community License (which includes revenue thresholds and competing-use
  restrictions for commercial entities). During the December 2026 sessions, the ComfyUI
  int8-convrot checkpoint files were pulled from `comfyicu/LTX-2.5`; exact byte sizes and
  SHA-256 digests of all 17 `.safetensors` files (`118.15 GB`) used in Study v3 are recorded in
  [benchmarks/study-v3-2026-12-21/checkpoints_sha256.json](benchmarks/study-v3-2026-12-21/checkpoints_sha256.json)
  (hashed from the download URLs on instance `67310908` on `2026-12-22`, size-checked on
  production instance `67315744`, and SHA-256 verified by `scripts/run_study_v3.py` on subsequent
  runs).
  To reproduce LTX-2.5 runs, review and accept the upstream licence at `Lightricks/LTX-2.5`
  first; the download scripts in `scripts/remote/` require explicit opt-in
  (`LTX_CONFIRM_LICENSE=1`).
- **Tencent Hunyuan Community License** — its upstream text excludes certain jurisdictions
  (including the EU, the UK and South Korea) and adds terms above 100 million monthly active
  users. Read the upstream licence before commercial or regional use.
- **Wan 2.2** — listed upstream as Apache-2.0 (including the Comfy-Org repack and the
  lightx2v 4-step LoRA).

Text encoders bundled in the repacks (UMT5-XXL, Qwen 2.5-VL 7B, ByT5, Gemma 4 12B) keep their
own upstream terms. The workflow JSON files reference checkpoint filenames only and contain no
weights.

The experiments were not sponsored, reviewed or endorsed by any model vendor or by Vast.ai.
