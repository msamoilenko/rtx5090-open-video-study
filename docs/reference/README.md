# Reference material (from upstream, not our measurements)

- `ui-to-api.md` — Comfy-Org `workflow_templates` guide "Running an exported workflow against a
  remote instance" (from `.claude/skills/editing-workflow-json/references/`, MIT — see
  [LICENSE-comfy-org](LICENSE-comfy-org)).
- `object_info_comfyui_v0.49.0.json` — the `/object_info` schema captured from our ComfyUI
  v0.49.0 instance (node input definitions; needed to convert UI graphs to API format).
- `comfy-org-benchmark-api/` — the two API-format "benchmark" example workflows published
  in `Comfy-Org/workflow_templates` under `benchmarks/` (Wan 2.2 14B and HunyuanVideo 1.5, MIT —
  see [LICENSE-comfy-org](LICENSE-comfy-org)). Not the exact graphs we submitted (ours are in
  each benchmark's `final/`); kept as the upstream reference.
