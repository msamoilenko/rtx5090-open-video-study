# Provenance and consolidation note

This repository was consolidated on 2026-12-21 and 2026-12-22 by Marcelo Samoilenko from the
exploratory v1/v2 sessions (`17` clips) and the controlled Study v3 execution (`43` clips) into a
single self-contained tree.

Included in the published tree:

- Raw ComfyUI `/history` JSON responses, Study v3 WebSocket per-node phase traces, and 500 ms
  `nvidia-smi` VRAM/power CSV traces (`benchmarks/*/results/`)
- Exact API-format prompt graphs submitted to ComfyUI (`benchmarks/*/final/`), locked
  Study v3 prompts (`benchmarks/study-v3-2026-12-21/prompts.json`), 17-file SHA-256 checkpoint
  manifest (`checkpoints_sha256.json`), committed blind-evaluation key & browser rater
  (`benchmarks/study-v3-2026-12-21/blind_eval/{.sealed_key.json,review.html,SCORECARD_TEMPLATE.csv}`),
  and upstream UI + converted API templates (`benchmarks/night-2026-12-21/workflows/`)
- *Changed on 2026-12-26:* the 11 HunyuanVideo 1.5 clips, their frames and every comparison showing them were
  removed because of the model's licence ([NOTICE](../NOTICE.md)). The list below describes the original publication.
- All 76 generated MP4 clips (`43` Study v3 + `17` exploratory v1/v2 + `16` attention A/B), synchronized `2×2` and
  side-by-side comparison MP4s, contact sheets (`benchmarks/*/contactsheets/`), and Study v3 raw
  and unblinded blind-evaluation scorecards (`blind_scorecard_raw.csv`,
  `blind_scores_unblinded.csv`)
- Vast.ai contract lifecycle snapshots (`receipts/`), raw ComfyUI logs (`logs/` and
  `benchmarks/study-v3-2026-12-21/logs/`), and sanitized live session screenshots
  (`docs/assets/v3_session_*.png`, with macOS EXIF/XMP chunks and the third-party Vast host IPv4
  stripped)
- Sanitized automation, blind-pack, and download scripts (`scripts/`), installable agent runbook
  (`skills/rtx5090-open-video/SKILL.md`), plus upstream Comfy-Org reference material and MIT
  licence notice (`docs/reference/`)

Deliberately excluded before publication:

- Local Python virtual environments (`.venv/`), `__pycache__/`, `.DS_Store`, intermediate
  archive `.zip` bundles, and the ~206 MiB `1280×704` CBR blind-pack duplicate MP4s
  (`blind_eval/*.mp4`, reproducible with exact filenames via
  `python3 scripts/make_blind_pack.py prepare benchmarks/study-v3-2026-12-21 --reuse-key`)
- Ephemeral SSH `known_hosts` files and local daemon PID/stderr trace files
- Local `.env` / `~/.config/vastai/vast_api_key` credentials (`scripts/` reads `VAST_API_KEY`
  from the environment or `~/.config/vastai/vast_api_key` only)
