#!/usr/bin/env python3
"""Autonomous end-to-end orchestrator for RTX 5090 Open Video Study v3.

Features:
- Hard budget cap (`MAX_USD = 3.20`, scheduling cutoff `3.12`, independent local
  watchdog process that calls Vast `DELETE /instances/<id>/` at the exact wall-clock
  budget deadline even if this process is killed).
- `VAST_API_KEY` stays strictly on the local machine (never sent to the rented host).
- 30-second pre-flight hardware gate on boot: rejects power-capped RTX 5090s (< 575 W),
  measures 4 GiB pinned H2D PCIe bandwidth, probes `--use-sage-attention` numerical
  equivalence against PyTorch SDPA on `cuda:0`.
- 100% checkpoint downloads + SHA-256 manifest + `sync` completed before timing starts.
- Clean ComfyUI process restart before each model's `cold` run (`start_mib ~ 500 MiB`,
  zero cross-model `execution_cached` contamination), then measures `cold`,
  `warm_new_prompt`, and `warm_same_prompt` via WebSocket node telemetry.
- Incremental `scp` after every single clip + automatic `make_blind_pack.py prepare`
  at teardown, plus guaranteed `try / finally` instance destruction & `instances: null`
  confirmation.

Usage:
  python3 scripts/run_study_v3.py --dry-run   # writes 48 workflow JSONs to final/ & prints time estimates (no remote schema check)
  python3 scripts/run_study_v3.py [--max-usd 3.20]
"""
import argparse
import csv
import json
import os
import re
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
STUDY_DIR = REPO / "benchmarks" / "study-v3-2026-12-21"
BASE_WF_DIR = REPO / "benchmarks" / "night-2026-12-21" / "final"
RECEIPTS_DIR = REPO / "receipts"
API_V0 = "https://console.vast.ai/api/v0"
API_V1 = "https://console.vast.ai/api/v1"
IMAGE = "vastai/comfy:v0.49.0-cuda-13.2-py312"
DISK_GB = 160
NET_EST_GB = 118.0
OLD_CPU = re.compile(r"E5-|E3-|E7-|X99|Xeon\(R\) CPU|i[3579]-[2-9]\d{3}[^\d]")
# Jurisdictions excluded by Tencent Hunyuan Community License + CN filter
SKIP_COUNTRIES = {
    "CN", "KR", "GB", "UK",
    "AT", "BE", "BG", "HR", "CY", "CZ", "DK", "EE", "FI", "FR", "DE", "GR", "HU", "IE",
    "IT", "LV", "LT", "LU", "MT", "NL", "PL", "PT", "RO", "SK", "SI", "ES", "SE",
}
EXPECTED_SIZES = {
    "wan2.2_ti2v_5B_fp16.safetensors": 9999658848,
    "umt5_xxl_fp8_e4m3fn_scaled.safetensors": 6735906897,
    "wan2.2_vae.safetensors": 1409400960,
    "wan2.2_t2v_high_noise_14B_fp8_scaled.safetensors": 14293923632,
    "wan2.2_t2v_low_noise_14B_fp8_scaled.safetensors": 14293923632,
    "wan_2.1_vae.safetensors": 253815318,
    "wan2.2_t2v_lightx2v_4steps_lora_v1.1_high_noise.safetensors": 1226977424,
    "wan2.2_t2v_lightx2v_4steps_lora_v1.1_low_noise.safetensors": 1226977424,
    "hunyuanvideo1.5_720p_t2v_fp16.safetensors": 16653368128,
    "qwen_2.5_vl_7b_fp8_scaled.safetensors": 9384670680,
    "byt5_small_glyphxl_fp16.safetensors": 438643184,
    "hunyuanvideo15_vae_fp16.safetensors": 2521292758,
    "ltx-2.5-22b-distilled-transformer-comfy-int8-convrot.safetensors": 21504034224,
    "gemma4-12b-with-proj-ltx-2.5-comfy-int8-convrot.safetensors": 15372971786,
    "ltx-2.5-video-vae-bf16.safetensors": 1472223346,
    "ltx-2.5-audio-vae-bf16.safetensors": 364866540,
    "ltx-2.5-latent-spatial-upscaler-x2-bf16-1.0.safetensors": 995778752,
}

MODELS = [
    {
        "key": "ltx25",
        "name": "LTX-2.5 distilled int8",
        "base_wf": "ltx2_5_t2v.json",
        "est_cold_sec": 85.0,
        "est_warm_prompt_sec": 48.0,
        "est_warm_seed_sec": 30.0,
        "timeout_sec": 900,
    },
    {
        "key": "wan5b",
        "name": "Wan 2.2 TI2V-5B fp16",
        "base_wf": "wan2_2_5B_ti2v.json",
        "est_cold_sec": 175.0,
        "est_warm_prompt_sec": 152.0,
        "est_warm_seed_sec": 146.0,
        "timeout_sec": 1200,
    },
    {
        "key": "wan14b_lightning",
        "name": "Wan 2.2 T2V-A14B fp8 + Lightning 4-step",
        "base_wf": "wan2_2_14B_t2v_lightning.json",
        "est_cold_sec": 275.0,
        "est_warm_prompt_sec": 255.0,
        "est_warm_seed_sec": 248.0,
        "timeout_sec": 1500,
    },
    {
        "key": "hunyuan15",
        "name": "HunyuanVideo 1.5 720p fp16",
        "base_wf": "hunyuan_video_1.5_720p_t2v.json",
        "est_cold_sec": 1340.0,
        "est_warm_prompt_sec": 1330.0,
        "est_warm_seed_sec": 1320.0,
        "timeout_sec": 2400,
    },
]


def log(msg):
    ts = datetime.now(timezone.utc).strftime("%H:%M:%SZ")
    line = f"[{ts}] {msg}"
    print(line, flush=True)
    STUDY_DIR.mkdir(parents=True, exist_ok=True)
    with open(STUDY_DIR / "orchestrator.log", "a", encoding="utf-8") as f:
        f.write(line + "\n")


def load_vast_key():
    if os.environ.get("VAST_API_KEY"):
        return os.environ["VAST_API_KEY"].strip()
    for p in (
        Path.home() / ".config" / "vastai" / "vast_api_key",
        Path.home() / ".vast_api_key",
    ):
        if p.exists():
            val = p.read_text(encoding="utf-8").strip()
            if val:
                return val
    raise SystemExit(
        "VAST_API_KEY missing: export VAST_API_KEY=... or save mode-600 ~/.config/vastai/vast_api_key"
    )


def vast_call(token, method, url, body=None, timeout=60):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(
        url,
        data=data,
        method=method,
        headers={
            "Authorization": "Bearer " + token,
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read()
            return r.status, (json.loads(raw) if raw else None)
    except urllib.error.HTTPError as e:
        return e.code, None


def build_workflow(model_key, base_wf_path: Path, prompt_text: str, seed: int, label: str):
    d = json.loads(base_wf_path.read_text(encoding="utf-8"))
    if model_key == "ltx25":
        d["405:364"]["inputs"]["text"] = prompt_text
        d["405:338"]["inputs"]["noise_seed"] = seed
        d["405:339"]["inputs"]["noise_seed"] = seed
        d["75"]["inputs"]["filename_prefix"] = f"video/{label}"
    elif model_key == "wan5b":
        d["6"]["inputs"]["text"] = prompt_text
        d["3"]["inputs"]["seed"] = seed
        d["58"]["inputs"]["filename_prefix"] = f"video/{label}"
    elif model_key == "wan14b_lightning":
        d["128:89"]["inputs"]["text"] = prompt_text
        d["128:81"]["inputs"]["noise_seed"] = seed
        d["80"]["inputs"]["filename_prefix"] = f"video/{label}"
    elif model_key == "hunyuan15":
        d["44"]["inputs"]["text"] = prompt_text
        d["129"]["inputs"]["noise_seed"] = seed
        d["102"]["inputs"]["filename_prefix"] = f"video/{label}"
    else:
        raise ValueError(f"Unknown model {model_key}")
    return d


def build_schedule(prompts_cfg):
    scenes = [s["id"] for s in prompts_cfg["scenes"]]
    seeds = prompts_cfg["seeds"]
    plan = []
    for m in MODELS:
        mk = m["key"]
        if mk != "hunyuan15":
            # Full 4 scenes x 3 seeds = 12 runs per fast model
            first_of_model = True
            for sc in scenes:
                first_of_scene = True
                for sd in seeds:
                    if first_of_model:
                        regime = "cold"
                        est = m["est_cold_sec"]
                    elif first_of_scene:
                        regime = "warm_new_prompt"
                        est = m["est_warm_prompt_sec"]
                    else:
                        regime = "warm_same_prompt"
                        est = m["est_warm_seed_sec"]
                    plan.append({
                        "model": mk,
                        "model_name": m["name"],
                        "scene": sc,
                        "seed": sd,
                        "regime": regime,
                        "restart_comfy": first_of_model,
                        "est_sec": est,
                        "timeout_sec": m["timeout_sec"],
                        "label": f"v3_{mk}_{sc}_s{sd}",
                    })
                    first_of_model = False
                    first_of_scene = False
        else:
            # Priority schedule for Hunyuan: cover all 3 regimes + all 4 scenes first, then extra seeds if budget permits
            hy_order = [
                (scenes[0], seeds[0], "cold", True),
                (scenes[0], seeds[1], "warm_same_prompt", False),
                (scenes[1], seeds[0], "warm_new_prompt", False),
                (scenes[2], seeds[0], "warm_new_prompt", False),
                (scenes[3], seeds[0], "warm_new_prompt", False),
                (scenes[0], seeds[2], "warm_same_prompt", False),
                (scenes[1], seeds[1], "warm_new_prompt", False),
                (scenes[1], seeds[2], "warm_same_prompt", False),
                (scenes[2], seeds[1], "warm_new_prompt", False),
                (scenes[2], seeds[2], "warm_same_prompt", False),
                (scenes[3], seeds[1], "warm_new_prompt", False),
                (scenes[3], seeds[2], "warm_same_prompt", False),
            ]
            for sc, sd, reg, rest in hy_order:
                est = (
                    m["est_cold_sec"] if reg == "cold"
                    else m["est_warm_prompt_sec"] if reg == "warm_new_prompt"
                    else m["est_warm_seed_sec"]
                )
                plan.append({
                    "model": mk,
                    "model_name": m["name"],
                    "scene": sc,
                    "seed": sd,
                    "regime": reg,
                    "restart_comfy": rest,
                    "est_sec": est,
                    "timeout_sec": m["timeout_sec"],
                    "label": f"v3_{mk}_{sc}_s{sd}",
                })
    return plan


def find_matching_ssh_key(remote_authorized: str):
    ssh_dir = Path.home() / ".ssh"
    if ssh_dir.exists() and remote_authorized:
        for pub in sorted(ssh_dir.glob("*.pub")):
            parts = pub.read_text(encoding="utf-8", errors="replace").strip().split()
            if len(parts) >= 2 and parts[1] in remote_authorized:
                priv = pub.with_suffix("")
                if priv.exists():
                    return str(priv)
    return None


def _kh_opts(kh_file: Path | None) -> list[str]:
    if kh_file is not None:
        return ["-o", "StrictHostKeyChecking=accept-new", "-o", f"UserKnownHostsFile={kh_file}"]
    return ["-o", "StrictHostKeyChecking=no", "-o", "UserKnownHostsFile=/dev/null"]


def ssh_cmd(host, port, ssh_key, remote_script, timeout=120, via_stdin=False, kh_file: Path | None = None):
    cmd = [
        "ssh",
        "-o", "BatchMode=yes",
        *_kh_opts(kh_file),
        "-o", "ConnectTimeout=15",
        "-o", "ServerAliveInterval=15",
        "-o", "ServerAliveCountMax=4",
        "-p", str(port),
    ]
    if ssh_key:
        cmd += ["-i", ssh_key]
    if via_stdin:
        cmd += [f"root@{host}", "bash -s"]
        return subprocess.run(cmd, input=remote_script, capture_output=True, text=True, timeout=timeout)
    cmd += [f"root@{host}", remote_script]
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)


def scp_to(host, port, ssh_key, local_path: Path, remote_path: str, timeout=120, kh_file: Path | None = None):
    cmd = [
        "scp", "-q",
        "-o", "BatchMode=yes",
        *_kh_opts(kh_file),
        "-o", "ConnectTimeout=15",
        "-P", str(port),
    ]
    if ssh_key:
        cmd += ["-i", ssh_key]
    cmd += [str(local_path), f"root@{host}:{remote_path}"]
    subprocess.run(cmd, check=True, timeout=timeout)


def scp_from(host, port, ssh_key, remote_path: str, local_path: Path, timeout=180, kh_file: Path | None = None):
    local_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "scp", "-q",
        "-o", "BatchMode=yes",
        *_kh_opts(kh_file),
        "-o", "ConnectTimeout=15",
        "-P", str(port),
    ]
    if ssh_key:
        cmd += ["-i", ssh_key]
    cmd += [f"root@{host}:{remote_path}", str(local_path)]
    subprocess.run(cmd, check=True, timeout=timeout)


def pick_offers(token, max_usd):
    q = {
        "verified": {"eq": True}, "rentable": {"eq": True}, "rented": {"eq": False},
        "gpu_name": {"eq": "RTX 5090"}, "num_gpus": {"eq": 1},
        "gpu_max_power": {"gte": 575},
        "reliability2": {"gte": 0.99}, "cpu_ram": {"gte": 64000},
        "cpu_cores_effective": {"gte": 16}, "disk_bw": {"gte": 1000},
        "inet_down": {"gte": 750}, "disk_space": {"gte": DISK_GB},
        "type": "ondemand", "limit": 200, "order": [["dph_total", "asc"]],
    }
    st, d = vast_call(token, "POST", f"{API_V0}/bundles/", q)
    if st != 200 or not isinstance(d, dict):
        raise SystemExit(f"Failed to query Vast offers: HTTP {st}")
    ranked = []
    for o in d.get("offers") or []:
        geo = o.get("geolocation") or ""
        cc = geo.split(",")[-1].strip().upper() if "," in geo else ""
        if cc in SKIP_COUNTRIES or OLD_CPU.search(o.get("cpu_name") or ""):
            continue
        drv_major = str(o.get("driver_version") or "").split(".")[0]
        if not drv_major.isdigit() or int(drv_major) < 580:
            continue
        hourly = o["dph_total"] + DISK_GB * o["storage_cost"] / 730.0
        net = NET_EST_GB * (o.get("inet_down_cost") or 0.0)
        est_session = hourly * 1.9 + net
        if est_session <= max_usd - 0.12 and hourly <= 1.05:
            ranked.append((est_session, hourly, net, o))
    ranked.sort(key=lambda x: x[0])
    return ranked


def destroy_instance_confirmed(token, iid, receipt_path: Path = None):
    log(f"Destroying Vast instance {iid}...")
    st, _ = vast_call(token, "DELETE", f"{API_V0}/instances/{iid}/")
    log(f"DELETE /instances/{iid}/ -> HTTP {st}")
    for attempt in range(18):
        time.sleep(5)
        c2, d2 = vast_call(token, "GET", f"{API_V0}/instances/{iid}/")
        if c2 == 200 and isinstance(d2, dict) and d2.get("instances") is None:
            log(f"Confirmed destroyed: instance {iid} is gone (instances: null)")
            if receipt_path and receipt_path.exists():
                rec = json.loads(receipt_path.read_text(encoding="utf-8"))
                rec["destroyed_utc"] = datetime.now(timezone.utc).isoformat()
                receipt_path.write_text(json.dumps(rec, indent=1) + "\n", encoding="utf-8")
            return True
    log(f"WARNING: instance {iid} termination not yet confirmed after 90s!")
    return False


def spawn_local_watchdog(iid: int, max_seconds: int, key_file_hint: str = ""):
    """Independent local watchdog on macOS that destroys `iid` at budget deadline even on SIGKILL."""
    code = f"""import os, pathlib, time, urllib.request
time.sleep({max(60, int(max_seconds))})
tok = os.environ.get("VAST_API_KEY", "").strip()
if not tok and {key_file_hint!r}:
    p = pathlib.Path({key_file_hint!r})
    if p.exists():
        txt = p.read_text(encoding="utf-8", errors="replace").strip()
        if "=" not in txt and "\\n" not in txt:
            tok = txt
        else:
            for ln in txt.splitlines():
                if "VAST" in ln.upper() and "=" in ln and not ln.strip().startswith("#"):
                    tok = ln.split("=", 1)[1].strip().strip("'\\"")
                    break
if not tok:
    p2 = pathlib.Path.home()/".config"/"vastai"/"vast_api_key"
    if p2.exists():
        tok = p2.read_text().strip()
if tok:
    req = urllib.request.Request("https://console.vast.ai/api/v0/instances/{iid}/", method="DELETE",
                                 headers={{"Authorization": "Bearer " + tok}})
    try:
        urllib.request.urlopen(req, timeout=45).read()
    except Exception:
        pass
"""
    return subprocess.Popen(
        [sys.executable, "-c", code],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )


PREFLIGHT_REMOTE_PY = r"""
import json, subprocess, time
out = {}
smi = subprocess.check_output([
    "nvidia-smi",
    "--query-gpu=name,driver_version,memory.total,power.limit,power.max_limit,pcie.link.gen.max,pcie.link.width.max",
    "--format=csv,noheader,nounits"
], text=True).strip().splitlines()[0]
parts = [x.strip() for x in smi.split(",")]
out["gpu_name"] = parts[0]
out["driver_version"] = parts[1]
out["memory_total_mib"] = float(parts[2])
out["power_limit_w"] = float(parts[3]) if parts[3] not in ("[N/A]", "") else 0.0
out["power_max_limit_w"] = float(parts[4]) if parts[4] not in ("[N/A]", "") else 0.0
out["pcie_gen_max"] = parts[5]
out["pcie_width_max"] = parts[6]

import torch
out["torch_version"] = torch.__version__
t_cpu = torch.empty((1024, 1024, 1024), dtype=torch.uint8, pin_memory=True)  # 1 GiB pinned
torch.cuda.synchronize()
t0 = time.perf_counter()
for _ in range(4):
    t_gpu = t_cpu.to("cuda:0", non_blocking=True)
torch.cuda.synchronize()
dt = time.perf_counter() - t0
out["h2d_pinned_gbps"] = round((4.0 * (1024**3) / 1e9) / dt, 2)
del t_gpu, t_cpu
torch.cuda.empty_cache()

# Probe SageAttention numerical equivalence on RTX 5090
sage_ok = False
sage_err = None
try:
    import sageattention
    q = torch.randn((1, 8, 512, 128), device="cuda:0", dtype=torch.float16)
    k = torch.randn_like(q)
    v = torch.randn_like(q)
    ref = torch.nn.functional.scaled_dot_product_attention(q, k, v)
    fn = getattr(sageattention, "sageattn", None)
    if fn is not None:
        got = fn(q, k, v, tensor_layout="HND", is_causal=False)
        diff = float((ref - got).abs().max().item())
        sage_ok = bool(torch.isfinite(got).all().item() and diff < 0.08)
        out["sage_max_abs_diff"] = round(diff, 5)
    del q, k, v, ref
    torch.cuda.empty_cache()
except Exception as e:
    sage_err = str(e)[:200]
help_txt = subprocess.check_output(["/venv/main/bin/python", "/opt/workspace-internal/ComfyUI/main.py", "--help"], text=True, stderr=subprocess.STDOUT)
out["comfy_has_sage_flag"] = "--use-sage-attention" in help_txt
out["sage_kernel_ok"] = sage_ok and out["comfy_has_sage_flag"]
out["sage_error"] = sage_err

# 32 MiB Hugging Face CDN range throughput check
import urllib.request
hf_url = "https://huggingface.co/Comfy-Org/Wan-2.2/resolve/main/split_files/vae/wan_2.1_vae.safetensors"
req = urllib.request.Request(hf_url, headers={"Range": "bytes=0-33554431"})
t_hf0 = time.perf_counter()
with urllib.request.urlopen(req, timeout=20) as resp:
    nbytes = len(resp.read())
dt_hf = max(0.001, time.perf_counter() - t_hf0)
out["hf_probe_mb_s"] = round((nbytes / 1e6) / dt_hf, 2)
print("PREFLIGHT_JSON:" + json.dumps(out))
"""


def verify_clip_sanity(clip_path: Path):
    """Ensure clip has 121 frames at 24 fps and non-black/non-flat frame content."""
    out = subprocess.check_output(
        ["ffprobe", "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=width,height,nb_frames", "-of", "json", str(clip_path)],
        text=True,
    )
    st = (json.loads(out).get("streams") or [{}])[0]
    frames = int(st.get("nb_frames") or 0)
    if frames != 121:
        return False, f"expected 121 frames, got {frames}"
    # Extract frame 60 raw grayscale bytes and check standard deviation > 4.0
    raw = subprocess.check_output(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-ss", "2.5", "-i", str(clip_path),
         "-frames:v", "1", "-vf", "scale=160:90,format=gray", "-f", "rawvideo", "-"],
    )
    if len(raw) < 1000:
        return False, "empty frame decode"
    mean = sum(raw) / len(raw)
    var = sum((b - mean) ** 2 for b in raw) / len(raw)
    std = var ** 0.5
    if std < 4.0 or mean < 2.0 or mean > 253.0:
        return False, f"degenerate frame luminance mean={mean:.1f} std={std:.1f}"
    return True, f"frames={frames} luma_mean={mean:.1f} luma_std={std:.1f}"


def main():
    def _on_term(signum, _frame):
        log(f"Received signal {signum}; triggering clean teardown via finally block...")
        raise SystemExit(128 + signum)

    signal.signal(signal.SIGTERM, _on_term)
    signal.signal(signal.SIGHUP, _on_term)

    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--dry-run",
        action="store_true",
        help="Write all 48 workflow JSONs to final/ and print schedule estimates locally (no Vast API call or ComfyUI schema check)",
    )
    ap.add_argument("--max-usd", type=float, default=3.20)
    args = ap.parse_args()

    prompts_cfg = json.loads((STUDY_DIR / "prompts.json").read_text(encoding="utf-8"))
    scene_map = {s["id"]: s["prompt"] for s in prompts_cfg["scenes"]}
    schedule = build_schedule(prompts_cfg)

    final_dir = STUDY_DIR / "final"
    final_dir.mkdir(parents=True, exist_ok=True)
    for item in schedule:
        base_wf = BASE_WF_DIR / next(m["base_wf"] for m in MODELS if m["key"] == item["model"])
        wf = build_workflow(item["model"], base_wf, scene_map[item["scene"]], item["seed"], item["label"])
        (final_dir / f"{item['label']}.json").write_text(json.dumps(wf, indent=1) + "\n", encoding="utf-8")

    if args.dry_run:
        fast_sec = sum(x["est_sec"] for x in schedule if x["model"] != "hunyuan15")
        hy4_sec = sum(x["est_sec"] for x in schedule if x["model"] == "hunyuan15")[:4] if False else sum(
            x["est_sec"] for x in [s for s in schedule if s["model"] == "hunyuan15"][:4]
        )
        print(f"Dry-run OK: generated {len(schedule)} API workflow JSONs in {final_dir}")
        print(f"  Fast 3 models (36 clips): est {fast_sec/60:.1f} min")
        print(f"  Hunyuan first 4 clips (SDPA): est {hy4_sec/60:.1f} min | total est {(fast_sec+hy4_sec)/60:.1f} min")
        return

    hard_stop_usd = round(args.max_usd - 0.08, 4)
    watchdog_cap_usd = round(args.max_usd - 0.04, 4)
    token = load_vast_key()

    st_me, me = vast_call(token, "GET", f"{API_V0}/users/current/")
    if st_me != 200 or not isinstance(me, dict):
        raise SystemExit(f"Vast /users/current/ failed: HTTP {st_me}")
    credit_start = float(me.get("credit") or 0.0)
    log(f"Vast account check OK: starting credit=${credit_start:.4f}, budget cap=${args.max_usd:.2f}")
    if credit_start < 2.00:
        raise SystemExit(f"Insufficient Vast credit (${credit_start:.4f}) for v3 study")

    st_i, inst_d = vast_call(token, "GET", f"{API_V1}/instances/")
    existing = (inst_d or {}).get("instances") or [] if isinstance(inst_d, dict) else []
    if existing:
        raise SystemExit(f"Aborting: {len(existing)} Vast instance(s) already active: {[i.get('id') for i in existing]}")

    ssh_key = find_matching_ssh_key(str(me.get("ssh_key") or ""))
    log(f"Matched local SSH key: {Path(ssh_key).name if ssh_key else 'ssh-agent/default'}")

    candidates = pick_offers(token, args.max_usd)
    if not candidates:
        raise SystemExit("No strict verified RTX 5090 offers currently fit budget")
    log(f"Found {len(candidates)} strict verified RTX 5090 offers fitting budget")

    # Rent & pass 30-second hardware pre-flight gate (up to 3 offer attempts if a host has CDI/400W cap)
    iid = None
    hourly_rate = 0.0
    net_cost_est = 0.0
    ssh_host = None
    ssh_port = None
    receipt_path = None
    watchdog_proc = None
    preflight_data = None
    rent_t0 = None
    kh_file = None

    try:
        for attempt_idx, (est2h, hourly, net_est, offer) in enumerate(candidates[:4], 1):
            oid = offer["id"]
            log(f"Attempt {attempt_idx}: renting offer {oid} ({offer.get('geolocation')}, ${hourly:.4f}/h, net116=${net_est:.3f})...")
            c_st, c_d = vast_call(token, "PUT", f"{API_V0}/asks/{oid}/", {
                "image": IMAGE,
                "disk": DISK_GB,
                "runtype": "ssh_direct",
                "label": "study-v3-5090",
                "env": {"NVIDIA_DRIVER_CAPABILITIES": "all"},
            })
            if c_st != 200 or not isinstance(c_d, dict) or not c_d.get("new_contract"):
                log(f"Offer {oid} rent HTTP {c_st}; trying next offer")
                continue

            iid = int(c_d["new_contract"])
            kh_file = Path(f"/tmp/vast_known_hosts_{iid}")
            if kh_file.exists():
                kh_file.unlink()
            rent_t0 = time.monotonic()
            hourly_rate = hourly
            net_cost_est = net_est
            RECEIPTS_DIR.mkdir(parents=True, exist_ok=True)
            receipt_path = RECEIPTS_DIR / f"state_study_v3_{iid}.json"
            receipt_path.write_text(json.dumps({
                "instance_id": iid,
                "offer_id": str(oid),
                "geolocation": offer.get("geolocation"),
                "hourly_gpu_plus_disk_usd": round(hourly, 5),
                "inet_down_cost_per_gb": offer.get("inet_down_cost"),
                "image": IMAGE,
                "disk": DISK_GB,
                "credit_before": credit_start,
                "created_utc": datetime.now(timezone.utc).isoformat(),
            }, indent=1) + "\n", encoding="utf-8")

            max_wall_sec = int(((watchdog_cap_usd - net_cost_est) / hourly_rate) * 3600)
            watchdog_proc = spawn_local_watchdog(iid, max_wall_sec)
            log(f"Rented instance {iid}; local watchdog armed for {max_wall_sec}s (${watchdog_cap_usd:.2f} ceiling)")

            # Wait up to 240s for running + SSH ready
            boot_ok = False
            for _ in range(48):
                time.sleep(5)
                s_code, s_d = vast_call(token, "GET", f"{API_V0}/instances/{iid}/")
                inst = (s_d or {}).get("instances") if isinstance(s_d, dict) else None
                if not isinstance(inst, dict):
                    continue
                msg = str(inst.get("status_msg") or "")
                if "Error" in msg or "failed to inject CDI" in msg:
                    log(f"Instance {iid} host boot error: {msg[:160]}")
                    break
                if inst.get("actual_status") == "running" and inst.get("ssh_host") and inst.get("ssh_port"):
                    ssh_host = inst["ssh_host"]
                    ssh_port = inst["ssh_port"]
                    p = ssh_cmd(ssh_host, ssh_port, ssh_key, "echo SSH_READY", timeout=20, kh_file=kh_file)
                    if p.returncode == 0 and "SSH_READY" in p.stdout:
                        boot_ok = True
                        break

            if not boot_ok:
                log(f"Instance {iid} failed SSH readiness; destroying and trying next offer")
                if watchdog_proc:
                    watchdog_proc.kill()
                    watchdog_proc = None
                destroy_instance_confirmed(token, iid, receipt_path)
                iid = None
                continue

            # Run 30-second Pre-flight Hardware & Attention Gate
            pf = ssh_cmd(
                ssh_host, ssh_port, ssh_key,
                f"/venv/main/bin/python - <<'PYEOF'\n{PREFLIGHT_REMOTE_PY}\nPYEOF",
                timeout=90,
                kh_file=kh_file,
            )
            m = re.search(r"PREFLIGHT_JSON:(\{.*\})", pf.stdout)
            if pf.returncode != 0 or not m:
                log(f"Pre-flight failed on {iid}: rc={pf.returncode} err={pf.stderr[:200]}")
                if watchdog_proc:
                    watchdog_proc.kill()
                    watchdog_proc = None
                destroy_instance_confirmed(token, iid, receipt_path)
                iid = None
                continue

            preflight_data = json.loads(m.group(1))
            log(f"Pre-flight {iid}: {preflight_data}")
            if preflight_data.get("power_limit_w", 0) < 575.0:
                log(f"REJECTING power-capped host {iid} ({preflight_data.get('power_limit_w')} W < 575 W)")
                if watchdog_proc:
                    watchdog_proc.kill()
                    watchdog_proc = None
                destroy_instance_confirmed(token, iid, receipt_path)
                iid = None
                preflight_data = None
                continue
            if preflight_data.get("hf_probe_mb_s", 0) < 25.0:
                log(f"REJECTING slow-HF host {iid} ({preflight_data.get('hf_probe_mb_s')} MB/s < 25 MB/s)")
                if watchdog_proc:
                    watchdog_proc.kill()
                    watchdog_proc = None
                destroy_instance_confirmed(token, iid, receipt_path)
                iid = None
                preflight_data = None
                continue

            # Passed hardware pre-flight; now verify ComfyUI clean restart BEFORE downloading 118 GB!
            mkdir_p = ssh_cmd(ssh_host, ssh_port, ssh_key, "mkdir -p /root/bench/workflows /root/bench/results", timeout=30, kh_file=kh_file)
            use_sage_pf = bool(preflight_data.get("sage_kernel_ok"))
            flag_pf = "--use-sage-attention" if use_sage_pf else ""
            smoke_comfy = f"""
/venv/main/bin/python - <<'PY'
import os, signal
me = os.getpid()
for p in os.listdir("/proc"):
    if not p.isdigit() or int(p) == me:
        continue
    try:
        cmd = open(f"/proc/{{p}}/cmdline", "rb").read().decode("utf-8", "replace")
        if "main.py" in cmd and ("ComfyUI" in cmd or "18188" in cmd or "8188" in cmd):
            os.kill(int(p), signal.SIGKILL)
    except Exception:
        pass
PY
sleep 2
cd /opt/workspace-internal/ComfyUI
(nohup /venv/main/bin/python main.py --listen 127.0.0.1 --port 18188 --disable-auto-launch {flag_pf} < /dev/null > /root/bench/comfy_preflight.log 2>&1 &)
for i in $(seq 1 60); do
  if curl -sf --noproxy '*' http://127.0.0.1:18188/queue >/dev/null 2>&1; then
    echo "PREFLIGHT_COMFY_UP"
    exit 0
  fi
  sleep 2
done
cat /root/bench/comfy_preflight.log | tail -30
exit 1
"""
            psmoke = ssh_cmd(ssh_host, ssh_port, ssh_key, smoke_comfy, timeout=140, via_stdin=True, kh_file=kh_file)
            if psmoke.returncode != 0 or "PREFLIGHT_COMFY_UP" not in psmoke.stdout:
                log(f"Pre-flight ComfyUI start failed on {iid}: {psmoke.stdout[-250:]} {psmoke.stderr[-250:]}")
                if watchdog_proc:
                    watchdog_proc.kill()
                    watchdog_proc = None
                destroy_instance_confirmed(token, iid, receipt_path)
                iid = None
                preflight_data = None
                continue
            log(f"Pre-flight ComfyUI smoke test PASSED on {iid} (sage={use_sage_pf})")

            (STUDY_DIR / "host_preflight.json").write_text(
                json.dumps({"instance_id": iid, "offer_id": oid, **preflight_data}, indent=1) + "\n",
                encoding="utf-8",
            )
            break

        if not iid or not preflight_data:
            raise SystemExit("Could not find an operational >=575W RTX 5090 host within 4 attempts")

        # Upload runner, downloader, and all 48 workflow JSONs
        ssh_cmd(ssh_host, ssh_port, ssh_key, "mkdir -p /root/bench/workflows /root/bench/results", timeout=30, kh_file=kh_file)
        scp_to(ssh_host, ssh_port, ssh_key, REPO / "scripts" / "remote" / "dl.sh", "/root/bench/dl.sh", kh_file=kh_file)
        scp_to(ssh_host, ssh_port, ssh_key, REPO / "scripts" / "remote" / "run_one_v3.py", "/root/bench/run_one_v3.py", kh_file=kh_file)
        # Also upload 4-step Lightning LoRAs in dl.sh
        for wf_file in sorted(final_dir.glob("*.json")):
            scp_to(ssh_host, ssh_port, ssh_key, wf_file, f"/root/bench/workflows/{wf_file.name}", kh_file=kh_file)

        log("Starting 100% checkpoint + LoRA downloads before any benchmark run...")
        manifest_entries = json.loads((STUDY_DIR / "checkpoints_sha256.json").read_text(encoding="utf-8"))
        expected_manifest_json = json.dumps({
            Path(e["relpath"]).name: {"size": e["size_bytes"], "sha256": e["sha256"]}
            for e in manifest_entries
        })
        dl_script = f"""
set -e
export LTX_CONFIRM_LICENSE=1
bash /root/bench/dl.sh
W=https://huggingface.co/Comfy-Org/Wan-2.2/resolve/main/split_files
M=/opt/workspace-internal/ComfyUI/models
for lora in wan2.2_t2v_lightx2v_4steps_lora_v1.1_high_noise.safetensors wan2.2_t2v_lightx2v_4steps_lora_v1.1_low_noise.safetensors; do
  if [ ! -s "$M/loras/$lora" ]; then
    wget -q -c --tries=20 -O "$M/loras/$lora.part" "$W/loras/$lora" && mv "$M/loras/$lora.part" "$M/loras/$lora"
  fi
done
sync
/venv/main/bin/python - <<'PY'
import glob, hashlib, json, os, sys
root = "/opt/workspace-internal/ComfyUI/models"
expected = json.loads({expected_manifest_json!r})
found = {{}}
for p in sorted(glob.glob(root + "/**/*.safetensors", recursive=True)):
    found[os.path.basename(p)] = p
bad = []
for name, spec in sorted(expected.items()):
    fp = found.get(name)
    if not fp:
        bad.append((name, "MISSING", None))
        continue
    got_sz = os.path.getsize(fp)
    if got_sz != spec["size"]:
        bad.append((name, f"SIZE {{got_sz}} != {{spec['size']}}", None))
        continue
    h = hashlib.sha256()
    with open(fp, "rb") as f:
        while chunk := f.read(16 * 1024 * 1024):
            h.update(chunk)
    dig = h.hexdigest()
    if dig != spec["sha256"]:
        bad.append((name, "SHA256_MISMATCH", dig))
if bad:
    print("MANIFEST_VERIFICATION_FAILED:", bad)
    sys.exit(2)
print("SHA256_VERIFIED_FILES:", len(expected), "TOTAL_GB:", round(sum(v["size"] for v in expected.values())/1e9, 2))
PY
"""
        t_dl0 = time.monotonic()
        p_dl = ssh_cmd(ssh_host, ssh_port, ssh_key, dl_script, timeout=2100, via_stdin=True, kh_file=kh_file)
        if p_dl.returncode != 0:
            raise RuntimeError(f"Model download/SHA-256 verification failed: {p_dl.stdout[-400:]} {p_dl.stderr[-400:]}")
        log(f"All checkpoints downloaded & SHA-256 verified against manifest in {time.monotonic()-t_dl0:.1f}s: {p_dl.stdout.strip().splitlines()[-1]}")

        use_sage = bool(preflight_data.get("sage_kernel_ok"))
        # If SageAttention works, Hunyuan estimate drops ~45% so budget planner can schedule more Hunyuan seeds
        hy_speed_factor = 0.55 if use_sage else 1.0
        log(f"Attention mode for matrix: {'--use-sage-attention' if use_sage else 'PyTorch native SDPA'}")

        def restart_comfy(model_tag: str, sage_enabled: bool):
            flag = "--use-sage-attention" if sage_enabled else ""
            rcmd = f"""
/venv/main/bin/python - <<'PY'
import os, signal
me = os.getpid()
for p in os.listdir("/proc"):
    if not p.isdigit() or int(p) == me:
        continue
    try:
        cmd = open(f"/proc/{{p}}/cmdline", "rb").read().decode("utf-8", "replace")
        if "main.py" in cmd and ("ComfyUI" in cmd or "18188" in cmd or "8188" in cmd):
            os.kill(int(p), signal.SIGKILL)
    except Exception:
        pass
PY
sleep 3
DC="denied"
if sync && (echo 3 > /proc/sys/vm/drop_caches) 2>/dev/null; then DC="dropped"; fi
cd /opt/workspace-internal/ComfyUI
(nohup /venv/main/bin/python main.py --listen 127.0.0.1 --port 18188 --disable-auto-launch {flag} < /dev/null > /root/bench/comfy_{model_tag}.log 2>&1 &)
for i in $(seq 1 60); do
  if curl -sf --noproxy '*' http://127.0.0.1:18188/queue >/dev/null 2>&1; then
    echo "COMFY_UP drop_caches=$DC"
    exit 0
  fi
  sleep 2
done
echo "COMFY_TIMEOUT"
cat /root/bench/comfy_{model_tag}.log | tail -30
exit 1
"""
            pr = ssh_cmd(ssh_host, ssh_port, ssh_key, rcmd, timeout=160, via_stdin=True, kh_file=kh_file)
            if pr.returncode != 0 or "COMFY_UP" not in pr.stdout:
                raise RuntimeError(f"ComfyUI restart failed for {model_tag}: {pr.stdout} {pr.stderr}")
            log(f"Fresh ComfyUI started for {model_tag} (sage={sage_enabled}): {pr.stdout.strip()}")

        runs_manifest = []
        clips_dir = STUDY_DIR / "clips"
        res_dir = STUDY_DIR / "results"
        logs_dir = STUDY_DIR / "logs"
        clips_dir.mkdir(parents=True, exist_ok=True)
        res_dir.mkdir(parents=True, exist_ok=True)
        logs_dir.mkdir(parents=True, exist_ok=True)

        measured_hy_sec = None
        current_model_sage = use_sage

        for idx, item in enumerate(schedule, 1):
            elapsed_h = (time.monotonic() - rent_t0) / 3600.0
            spent_est = elapsed_h * hourly_rate + net_cost_est
            est_run_sec = item["est_sec"]
            if item["model"] == "hunyuan15":
                est_run_sec = measured_hy_sec if measured_hy_sec else (item["est_sec"] * hy_speed_factor)
            projected_after = spent_est + (est_run_sec / 3600.0) * hourly_rate

            if projected_after > hard_stop_usd:
                log(
                    f"Budget guard reached before {item['label']}: spent_est=${spent_est:.4f}, "
                    f"next_run_est=${(est_run_sec/3600)*hourly_rate:.4f} -> projected ${projected_after:.4f} > ${hard_stop_usd:.2f}. Stopping cleanly."
                )
                break

            if item["restart_comfy"]:
                current_model_sage = use_sage
                restart_comfy(item["model"], current_model_sage)

            log(f"[{idx}/{len(schedule)}] Running {item['label']} ({item['regime']}, spent_est=${spent_est:.4f})...")
            run_cmd_str = (
                f"/venv/main/bin/python /root/bench/run_one_v3.py "
                f"/root/bench/workflows/{item['label']}.json {item['label']} {item['regime']} {item['timeout_sec']}"
            )
            pr = ssh_cmd(ssh_host, ssh_port, ssh_key, run_cmd_str, timeout=item["timeout_sec"] + 90, kh_file=kh_file)
            if pr.returncode != 0:
                log(f"ERROR on {item['label']}: rc={pr.returncode} out={pr.stdout[-300:]} err={pr.stderr[-300:]}")
                if item["restart_comfy"] and current_model_sage:
                    log(f"Retrying {item['label']} with stock PyTorch SDPA fallback...")
                    current_model_sage = False
                    restart_comfy(item["model"] + "_sdpa", False)
                    pr = ssh_cmd(ssh_host, ssh_port, ssh_key, run_cmd_str, timeout=item["timeout_sec"] + 90, kh_file=kh_file)
                if pr.returncode != 0:
                    continue

            # Pull JSON, VRAM CSV, and MP4 immediately
            local_json = res_dir / f"{item['label']}.json"
            local_vram = res_dir / f"vram_{item['label']}.csv"
            scp_from(ssh_host, ssh_port, ssh_key, f"/root/bench/results/{item['label']}.json", local_json, kh_file=kh_file)
            scp_from(ssh_host, ssh_port, ssh_key, f"/root/bench/results/vram_{item['label']}.csv", local_vram, kh_file=kh_file)
            rj = json.loads(local_json.read_text(encoding="utf-8"))
            remote_mp4 = (rj.get("output_files") or [None])[0]
            if not remote_mp4:
                log(f"WARNING: no output MP4 recorded for {item['label']}")
                continue
            clip_fn = Path(remote_mp4).name
            local_mp4 = clips_dir / clip_fn
            scp_from(ssh_host, ssh_port, ssh_key, remote_mp4, local_mp4, kh_file=kh_file)

            ok_clip, clip_msg = verify_clip_sanity(local_mp4)
            if not ok_clip and item["restart_comfy"] and current_model_sage:
                log(f"WARNING: degenerate output under SageAttention ({clip_msg}); falling back to PyTorch SDPA for {item['model']}")
                current_model_sage = False
                restart_comfy(item["model"] + "_sdpa", False)
                pr = ssh_cmd(ssh_host, ssh_port, ssh_key, run_cmd_str, timeout=item["timeout_sec"] + 90, kh_file=kh_file)
                scp_from(ssh_host, ssh_port, ssh_key, f"/root/bench/results/{item['label']}.json", local_json, kh_file=kh_file)
                scp_from(ssh_host, ssh_port, ssh_key, f"/root/bench/results/vram_{item['label']}.csv", local_vram, kh_file=kh_file)
                rj = json.loads(local_json.read_text(encoding="utf-8"))
                remote_mp4 = rj["output_files"][0]
                clip_fn = Path(remote_mp4).name
                local_mp4 = clips_dir / clip_fn
                scp_from(ssh_host, ssh_port, ssh_key, remote_mp4, local_mp4, kh_file=kh_file)
                ok_clip, clip_msg = verify_clip_sanity(local_mp4)

            wall_s = float(rj["wall_sec"])
            if item["model"] == "hunyuan15":
                measured_hy_sec = wall_s
            run_cost = round((wall_s / 3600.0) * hourly_rate, 4)
            vs = rj.get("vram_summary") or {}
            pb = rj.get("phase_buckets_sec") or {}
            rec = {
                "label": item["label"],
                "model": item["model"],
                "model_name": item["model_name"],
                "scene": item["scene"],
                "seed": item["seed"],
                "regime": item["regime"],
                "attention": "sageattention" if current_model_sage else "pytorch_sdpa",
                "status": rj.get("status_str"),
                "sanity_ok": ok_clip,
                "sanity_detail": clip_msg,
                "wall_sec": round(wall_s, 2),
                "history_span_sec": rj.get("history_span_sec"),
                "text_encoder_sec": pb.get("text_encoder_sec"),
                "sampler_sec": pb.get("sampler_sec"),
                "vae_decode_sec": pb.get("vae_decode_sec"),
                "cached_nodes_count": len(rj.get("ws_cached_nodes") or []),
                "start_vram_gib": vs.get("start_gib"),
                "peak_vram_gib": vs.get("peak_gib"),
                "peak_vram_mib": vs.get("peak_mib"),
                "peak_power_w": vs.get("peak_power_w"),
                "cost_usd": run_cost,
                "clip_filename": clip_fn,
            }
            runs_manifest.append(rec)
            (STUDY_DIR / "runs_manifest.json").write_text(
                json.dumps(runs_manifest, indent=1) + "\n", encoding="utf-8"
            )
            with open(STUDY_DIR / "results.csv", "w", newline="", encoding="utf-8") as cf:
                w = csv.DictWriter(cf, fieldnames=list(rec.keys()), lineterminator="\n")
                w.writeheader()
                w.writerows(runs_manifest)
            log(
                f"Done {item['label']}: wall={wall_s:.1f}s (TE={pb.get('text_encoder_sec')}s, "
                f"samp={pb.get('sampler_sec')}s, VAE={pb.get('vae_decode_sec')}s) | "
                f"VRAM {vs.get('start_gib')}->{vs.get('peak_gib')} GiB | ${run_cost:.4f} | {clip_msg}"
            )

        # Pull ComfyUI logs before teardown
        for m in MODELS:
            for suffix in ("", "_sdpa"):
                p_log = logs_dir / f"comfy_{m['key']}{suffix}.log"
                try:
                    scp_from(ssh_host, ssh_port, ssh_key, f"/root/bench/comfy_{m['key']}{suffix}.log", p_log, timeout=45, kh_file=kh_file)
                except Exception:
                    pass

    finally:
        if kh_file and kh_file.exists():
            kh_file.unlink()
        if watchdog_proc:
            watchdog_proc.kill()
        if iid:
            destroy_instance_confirmed(token, iid, receipt_path)
            time.sleep(3)
            st_end, me_end = vast_call(token, "GET", f"{API_V0}/users/current/")
            if st_end == 200 and isinstance(me_end, dict) and receipt_path and receipt_path.exists():
                credit_end = float(me_end.get("credit") or 0.0)
                rec = json.loads(receipt_path.read_text(encoding="utf-8"))
                rec["credit_after"] = credit_end
                rec["net_spent_usd"] = round(credit_start - credit_end, 4)
                receipt_path.write_text(json.dumps(rec, indent=1) + "\n", encoding="utf-8")
                log(f"Final Vast credit=${credit_end:.4f} (total session spend=${credit_start - credit_end:.4f})")

    # Build blind evaluation pack automatically
    if (STUDY_DIR / "runs_manifest.json").exists():
        log("Building leak-proof blind evaluation pack...")
        subprocess.run(
            [sys.executable, str(REPO / "scripts" / "make_blind_pack.py"), "prepare", str(STUDY_DIR)],
            check=True,
        )
        log("STUDY v3 COMPLETE.")


if __name__ == "__main__":
    main()
