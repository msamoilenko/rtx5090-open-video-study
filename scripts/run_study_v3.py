#!/usr/bin/env python3
"""Autonomous end-to-end orchestrator for the RTX 5090 open-video studies (v3 onwards).

The study is defined by `<study-dir>/prompts.json`. A directory that already holds
`results.csv` is never written again: published evidence cannot be overwritten by a re-run.

- Budget: one ceiling for the whole session, rejected hosts included. Teardown layers: this
  process, a detached local watchdog armed before the rent request, and a deadline process
  inside the container. The watchdog finds contracts by session label, so it also covers a
  contract whose creation response was lost; it is killed only after Vast lists none.
- `VAST_API_KEY` never leaves this machine; the container layer uses the per-instance key.
- Hardware gate before any download: see `preflight_rejection`.
- All checkpoints are downloaded and SHA-256 verified before timing starts.
- ComfyUI is restarted before each `cold` run; a run is never silently moved to another
  attention backend.

Usage:
  python3 scripts/run_study_v3.py --study-dir benchmarks/<study> --dry-run
  LTX_CONFIRM_LICENSE=1 python3 scripts/run_study_v3.py --study-dir benchmarks/<study> --max-usd 3.00
"""
import argparse
import csv
import http.client
import json
import os
import re
import resource
import shutil
import signal
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.error
import urllib.request
import uuid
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
OLD_CPU = re.compile(r"E5-|E3-|E7-|X99|Xeon\(R\) CPU|i[3579]-[2-9]\d{3}[^\d]")
# Jurisdictions excluded by the Tencent Hunyuan Community License (applied when hunyuan15 runs)
HUNYUAN_EXCLUDED = {
    "KR", "GB", "UK",
    "AT", "BE", "BG", "HR", "CY", "CZ", "DK", "EE", "FI", "FR", "DE", "GR", "HU", "IE",
    "IT", "LV", "LT", "LU", "MT", "NL", "PL", "PT", "RO", "SK", "SI", "ES", "SE",
}
# MiniMax H3 Community License: EU, UK, South Korea and US. Vast reports overseas territories under their own code.
H3_EXCLUDED = HUNYUAN_EXCLUDED | {
    "US", "PR", "GU", "VI", "AS", "MP", "UM", "GF", "GP", "MQ", "RE", "YT", "MF", "AX",
    "GI", "IM", "JE", "GG", "BM", "KY", "VG", "FK",
}
# Estimates below are Study v3 measurements with SageAttention; stock SDPA took up to 1.8x longer (v2).
SDPA_EST_FACTOR = 1.8
RUN_OVERHEAD_SEC = 10.0  # copy-back and checks between runs
SETUP_HOURS_EST = 0.75  # boot + gate + download + hashing
H3_BASE_WF = str(REPO / "benchmarks" / "update-2026-12-h3" / "base" / "minimax_h3_t2v.json")
MODELS = [
    {
        "key": "ltx25",
        "name": "LTX-2.5 distilled int8",
        "base_wf": "ltx2_5_t2v.json",
        "est_cold_sec": 66.0,
        "est_warm_prompt_sec": 28.0,
        "est_warm_seed_sec": 24.0,
        "timeout_sec": 900,
    },
    {
        "key": "wan5b",
        "name": "Wan 2.2 TI2V-5B fp16",
        "base_wf": "wan2_2_5B_ti2v.json",
        "est_cold_sec": 122.0,
        "est_warm_prompt_sec": 112.0,
        "est_warm_seed_sec": 112.0,
        "timeout_sec": 1200,
    },
    {
        "key": "wan14b_lightning",
        "name": "Wan 2.2 T2V-A14B fp8 + Lightning 4-step",
        "base_wf": "wan2_2_14B_t2v_lightning.json",
        "est_cold_sec": 164.0,
        "est_warm_prompt_sec": 153.0,
        "est_warm_seed_sec": 153.0,
        "timeout_sec": 1500,
    },
    {
        "key": "hunyuan15",
        "name": "HunyuanVideo 1.5 720p fp16",
        "base_wf": "hunyuan_video_1.5_720p_t2v.json",
        "est_cold_sec": 775.0,
        "est_warm_prompt_sec": 763.0,
        "est_warm_seed_sec": 763.0,
        "timeout_sec": 2400,
    },
    # H3 estimates are third-party figures for an RTX 5090, not ours.
    {
        "key": "minimax_h3_turbo",
        "name": "MiniMax H3 int8 + turbo LoRA 8-step",
        "base_wf": H3_BASE_WF,
        "est_cold_sec": 130.0,
        "est_warm_prompt_sec": 75.0,
        "est_warm_seed_sec": 75.0,
        "timeout_sec": 900,
        "frames": 124,
    },
    {
        "key": "minimax_h3",
        "name": "MiniMax H3 int8 20-step",
        "base_wf": H3_BASE_WF,
        "est_cold_sec": 230.0,
        "est_warm_prompt_sec": 175.0,
        "est_warm_seed_sec": 175.0,
        "timeout_sec": 1200,
        "frames": 124,
    },
]
FRAMES = {m["key"]: m.get("frames", 121) for m in MODELS}
V3_MODELS = ("ltx25", "wan5b", "wan14b_lightning", "hunyuan15")


def log(msg):
    ts = datetime.now(timezone.utc).strftime("%H:%M:%SZ")
    line = f"[{ts}] {msg}"
    try:
        print(line, flush=True)
        STUDY_DIR.mkdir(parents=True, exist_ok=True)
        with open(STUDY_DIR / "orchestrator.log", "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        pass  # A full disk or a closed terminal must not interrupt teardown.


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
    except (OSError, ValueError, http.client.HTTPException):
        # Network down or truncated body: callers retry; raising here would skip teardown.
        return 0, None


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
    elif model_key in ("minimax_h3", "minimax_h3_turbo"):
        d["140:131"]["inputs"]["prompt"] = prompt_text
        d["140:129"]["inputs"]["noise_seed"] = seed
        d["92"]["inputs"]["filename_prefix"] = f"video/{label}"
        if model_key == "minimax_h3_turbo":
            d["140:124"]["inputs"]["steps"] = 8
            d["140:124"]["inputs"]["model"] = d["140:126"]["inputs"]["model"] = ["140:134", 0]
        else:
            del d["140:134"]
    else:
        raise ValueError(f"Unknown model {model_key}")
    return d


def build_heldout_schedule(prompts_cfg):
    """One seed per scene (the scene is the statistical unit), then the attention A/B blocks."""
    by_key = {m["key"]: m for m in MODELS}
    scenes = []
    by_cat = {}
    for sc in prompts_cfg["scenes"]:
        by_cat.setdefault(sc.get("category"), []).append(sc)
    while any(by_cat.values()):  # One scene per category in turn, so a cut-off stays balanced.
        scenes += [group.pop(0) for group in by_cat.values() if group]
    prefix = prompts_cfg["label_prefix"]

    def item(m, scene, regime, restart, attention, phase, label):
        est = m["est_cold_sec"] if regime == "cold" else m["est_warm_prompt_sec"]
        return {
            "model": m["key"], "model_name": m["name"], "scene": scene["id"], "seed": scene["seed"],
            "regime": regime, "restart_comfy": restart, "attention": attention, "phase": phase,
            "est_sec": est * (SDPA_EST_FACTOR if attention == "sdpa" else 1.0),
            "timeout_sec": m["timeout_sec"], "label": label,
        }

    plan = []
    for mk in prompts_cfg["models"]:
        for i, sc in enumerate(scenes):
            plan.append(item(by_key[mk], sc, "cold" if i == 0 else "warm_new_prompt", i == 0,
                             "sage", "main", f"{prefix}_{mk}_{sc['id']}_s{sc['seed']}"))
    ab = prompts_cfg.get("attention_ab")
    if ab:
        by_scene = {sc["id"]: sc for sc in scenes}
        warmup, timed = (by_scene[x] for x in ab["scenes"])
        for mk in ab["models"]:
            for n, att in enumerate(ab["sequence"], 1):
                for sc, regime in ((warmup, "cold"), (timed, "warm_new_prompt")):
                    plan.append(item(by_key[mk], sc, regime, regime == "cold", att, "ab",
                                     f"{prefix}_ab_{mk}_{n}{att}_{regime}"))
    return plan


def build_schedule(prompts_cfg):
    if all("seed" in sc for sc in prompts_cfg["scenes"]):
        return build_heldout_schedule(prompts_cfg)
    plan = build_v3_schedule(prompts_cfg)
    for x in plan:
        x.update(attention="sage", phase="main")
    return plan


RESULT_FIELDS = [
    "label", "model", "model_name", "scene", "seed", "phase", "regime", "attention", "status", "sanity_ok",
    "sanity_detail", "wall_sec", "history_span_sec", "text_encoder_sec", "sampler_sec", "vae_decode_sec",
    "cached_nodes_count", "start_vram_gib", "peak_vram_gib", "peak_vram_mib", "peak_power_w", "cost_usd",
    "clip_filename",
]


BASE_FIELDS = RESULT_FIELDS[:8]


def observed_regime(planned, text_encoder_sec, cached_nodes):
    """Trust the trace over the plan: v3 filed a run with an evicted prompt as same-prompt, and
    the run after a failed cold start is itself cold."""
    if not cached_nodes:
        return "cold"
    if planned == "cold":
        return "warm_new_prompt"  # cached nodes prove that the old process survived the restart
    if planned == "warm_same_prompt" and (text_encoder_sec or 0) > 0:
        return "warm_new_prompt"
    return planned


def required_checkpoints(workflows, manifest):
    names = sorted({n for wf in workflows for n in re.findall(r'"([^"]+\.safetensors)"', json.dumps(wf))})
    by_name = {Path(e["relpath"]).name: e for e in manifest}
    missing = [n for n in names if n not in by_name]
    if missing:
        raise SystemExit(f"Checkpoints without a SHA-256 manifest entry: {missing}")
    return {n: {"size": by_name[n]["size_bytes"], "sha256": by_name[n]["sha256"]} for n in names}


def build_v3_schedule(prompts_cfg):
    scenes = [s["id"] for s in prompts_cfg["scenes"]]
    seeds = prompts_cfg["seeds"]
    plan = []
    for m in (m for m in MODELS if m["key"] in V3_MODELS):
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


def run_capped(cmd, max_bytes, **kw):
    """subprocess.run that kills `cmd` when an output file passes `max_bytes`. The host belongs to a
    stranger: nothing it sends may fill the disk or the memory of this machine."""
    return subprocess.run(
        cmd, preexec_fn=lambda: resource.setrlimit(resource.RLIMIT_FSIZE, (max_bytes, max_bytes)), **kw)


MAX_OUTPUT_BYTES = 8 << 20  # command output; the largest is about 1 MB of ComfyUI logs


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
    cmd += [f"root@{host}", "bash -s" if via_stdin else remote_script]
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        try:
            rc = run_capped(cmd, MAX_OUTPUT_BYTES, input=(remote_script if via_stdin else "").encode(),
                            stdout=out, stderr=err, timeout=timeout).returncode
        except subprocess.TimeoutExpired:
            return subprocess.CompletedProcess(cmd, 124, "", f"ssh timeout after {timeout}s")
        texts = []
        for f in (out, err):
            f.seek(0)
            texts.append(f.read().decode("utf-8", "replace"))
        return subprocess.CompletedProcess(cmd, rc, *texts)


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
    for attempt in range(3):
        try:
            subprocess.run(cmd, check=True, timeout=timeout)
            return
        except subprocess.SubprocessError:
            if attempt == 2:
                raise
            time.sleep(5)


MAX_FETCH_BYTES = 64 << 20  # the largest clip so far is under 5 MB


def read_run_tar(buf, label):
    """The run's own files from a plain tar, as {name: bytes}. Not `tarfile`: it interprets extension
    headers and negative sizes before the caller can check them. Here every other entry is skipped unread."""
    end = buf.seek(0, os.SEEK_END)
    files, pos = {}, 0
    while pos + 512 <= end:
        buf.seek(pos)
        head = buf.read(512)
        if not head.strip(b"\0"):
            break
        size = re.fullmatch(rb"([0-7]{1,11})[ \0]*", head[124:136])
        if head[257:262] != b"ustar" or not size:
            raise ValueError("not a plain tar header")
        size, data = int(size[1], 8), pos + 512
        if data + size > end:
            raise ValueError("tar entry is longer than what was received")
        name = head[:100].rstrip(b"\0").decode("ascii", "replace")
        if head[156:157] in (b"0", b"\0") and (
                name in (f"{label}.json", f"vram_{label}.csv") or re.fullmatch(re.escape(label) + r"_[0-9_]+\.mp4", name)):
            buf.seek(data)
            files[name] = buf.read(size)
        pos = data + (size + 511) // 512 * 512
    return files


def fetch_run(host, port, ssh_key, label, clips_dir: Path, res_dir: Path, kh_file=None, tries=2):
    """Copy one finished run in a single connection. Returns (json, clip path) or None.
    The VRAM CSV is optional: missing telemetry must not cost a paid clip."""
    remote = (f"cd /opt/workspace-internal/ComfyUI/output/video && "
              f"tar -cf - {label}_*.mp4 -C /root/bench/results {label}.json "
              f"$(cd /root/bench/results && ls vram_{label}.csv 2>/dev/null)")
    cmd = ["ssh", "-o", "BatchMode=yes", *_kh_opts(kh_file), "-o", "ConnectTimeout=15",
           "-o", "ServerAliveInterval=15", "-p", str(port)]
    if ssh_key:
        cmd += ["-i", ssh_key]
    cmd += [f"root@{host}", remote]
    for attempt in range(tries):
        try:
            with tempfile.TemporaryFile() as buf:
                run_capped(cmd, MAX_FETCH_BYTES, stdout=buf, stderr=subprocess.DEVNULL, check=True, timeout=120)
                files = read_run_tar(buf, label)
            rj = json.loads(files[f"{label}.json"])
            if rj.get("status_str") != "success":
                return None
            if not 0 < rj["wall_sec"] < 86400:  # also refuses NaN, which would switch off the budget guard
                raise ValueError("wall_sec out of range")
            clip = Path(rj["output_files"][0]).name
            if not clip.endswith(".mp4"):
                raise ValueError("the result names no clip")
            (clips_dir / clip).write_bytes(files[clip])
            (res_dir / f"{label}.json").write_bytes(files[f"{label}.json"])
            if f"vram_{label}.csv" in files:
                (res_dir / f"vram_{label}.csv").write_bytes(files[f"vram_{label}.csv"])
            else:
                log(f"{label}: clip copied, VRAM trace missing")
            return rj, clips_dir / clip
        except (subprocess.SubprocessError, OSError, ValueError, LookupError, TypeError, AttributeError) as e:
            log(f"Copy-back of {label} failed ({type(e).__name__}), attempt {attempt + 1}/{tries}")
            time.sleep(5)
    return None


def excluded_countries(models):
    out = {"CN"}
    if "hunyuan15" in models:
        out |= HUNYUAN_EXCLUDED
    if any(m.startswith("minimax_h3") for m in models):
        out |= H3_EXCLUDED
    return out


def pick_offers(token, max_usd, net_gb, run_hours, skip_countries):
    q = {
        "verified": {"eq": True}, "rentable": {"eq": True}, "rented": {"eq": False},
        "gpu_name": {"eq": "RTX 5090"}, "num_gpus": {"eq": 1},
        "gpu_max_power": {"gte": MIN_POWER_W}, "pcie_bw": {"gte": MIN_H2D_GBPS},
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
        if "US" in skip_countries and not re.fullmatch("[A-Z]{2}", cc):
            continue  # H3: without a country code the host may be in an excluded country
        if cc in skip_countries or OLD_CPU.search(o.get("cpu_name") or ""):
            continue
        drv_major = str(o.get("driver_version") or "").split(".")[0]
        if not drv_major.isdigit() or int(drv_major) < 580:
            continue
        hourly = o["dph_total"] + DISK_GB * o["storage_cost"] / 730.0
        net = net_gb * (o.get("inet_down_cost") or 0.0) + EGRESS_GB * (o.get("inet_up_cost") or 0.0)
        est_session = hourly * (run_hours + SETUP_HOURS_EST) + net
        if est_session <= max_usd - RESERVE_USD and hourly <= 1.05:
            ranked.append((est_session, hourly, net, o))
    ranked.sort(key=lambda x: x[0])
    return ranked


# Answers that prove no contract was made. Others (408, 5xx, none) may hide one.
REJECTED = {400, 401, 403, 404, 409, 410, 422, 429}


def instance_gone(token, iid):
    code, d = vast_call(token, "GET", f"{API_V0}/instances/{iid}/")
    return code == 200 and isinstance(d, dict) and "instances" in d and d["instances"] is None \
        and not d.get("error")


def update_receipt(path, **fields):
    """Best effort: bookkeeping must never stop a teardown."""
    try:
        if path and path.exists():
            rec = {**json.loads(path.read_text(encoding="utf-8")), **fields}
            path.write_text(json.dumps(rec, indent=1) + "\n", encoding="utf-8")
    except (OSError, ValueError) as e:
        log(f"Receipt not updated ({type(e).__name__}): {fields}")


def destroy_instance_confirmed(token, iid, receipt_path: Path = None, attempts=36):
    """Send DELETE until Vast reports the instance gone. A single DELETE can be lost."""
    log(f"Destroying Vast instance {iid}...")
    for attempt in range(1, attempts + 1):
        st, _ = vast_call(token, "DELETE", f"{API_V0}/instances/{iid}/")
        time.sleep(5)
        if instance_gone(token, iid):
            log(f"Confirmed destroyed: instance {iid} is gone (instances: null, DELETE attempt {attempt})")
            update_receipt(receipt_path, destroyed_utc=datetime.now(timezone.utc).isoformat())
            return True
        log(f"DELETE /instances/{iid}/ -> HTTP {st}; not confirmed yet ({attempt}/{attempts})")
    return False


def release_instance(token, iid, receipt_path, watchdog_proc):
    """Destroy, and disarm the watchdog only once the instance is confirmed gone."""
    if destroy_instance_confirmed(token, iid, receipt_path):
        if watchdog_proc:
            watchdog_proc.kill()
        return True
    log(f"CRITICAL: instance {iid} NOT confirmed destroyed. Watchdog left armed. "
        f"Destroy it by hand: python3 scripts/vast_api.py destroy {iid}")
    return False


def labelled_instances(token, label):
    """IDs carrying the session label, or None when Vast did not give a usable list."""
    code, d = vast_call(token, "GET", f"{API_V1}/instances/")
    if code != 200 or not isinstance(d, dict) or not isinstance(d.get("instances"), list):
        return None
    return [i["id"] for i in d["instances"] if i.get("label") == label]


def sweep_label(token, label, empty_checks=1, attempts=36):
    """Destroy whatever carries the label. Returns (clear, seen): `clear` after `empty_checks`
    consecutive empty listings, `seen` if any contract ever showed up under the label."""
    empty, seen = 0, set()
    for _ in range(attempts):
        left = labelled_instances(token, label)
        seen.update(left or [])
        if left == [] and all(instance_gone(token, i) for i in seen):
            empty += 1
            if empty >= empty_checks:
                return True, bool(seen)
        else:
            empty = 0
            for iid in sorted(seen):
                log(f"Sweep: instance {iid} under {label} is not confirmed gone")
                destroy_instance_confirmed(token, iid, attempts=6)
        time.sleep(10)
    return False, bool(seen)


WATCHDOG_PY = r"""
import json, os, sys, time, urllib.request
api0, api1, label, seconds, retry, log_path = sys.argv[1:7]
deadline = time.time() + float(seconds)
def note(msg):
    try:
        with open(log_path, "a") as f:
            f.write(time.strftime("[%H:%M:%SZ] watchdog: ", time.gmtime()) + msg + "\n")
    except OSError:
        pass
def call(method, url):
    req = urllib.request.Request(url, method=method, headers={"Authorization": "Bearer " + os.environ["VAST_API_KEY"]})
    return json.loads(urllib.request.urlopen(req, timeout=45).read() or b"null")
# Wall clock in short naps: one long sleep does not advance while the laptop is suspended.
while time.time() < deadline:
    time.sleep(min(30.0, max(0.05, deadline - time.time())))
note("deadline reached for " + label)
give_up, seen = time.time() + 86400, set()
while time.time() < give_up:
    try:
        try:
            ids = [i["id"] for i in call("GET", api1 + "/instances/")["instances"] if i.get("label") == label]
            seen.update(ids)
        except Exception as e:  # IDs already seen must still be deleted
            ids = None
            note("listing failed: " + type(e).__name__)
        # A list may omit a live contract, so each ID ever seen must be confirmed gone by itself.
        left = False
        for iid in sorted(seen):
            try:
                d = call("GET", api0 + "/instances/%s/" % iid)
                gone = d.get("instances", 0) is None and not d.get("error")
            except Exception:
                gone = False
            if not gone:
                left = True
                note("DELETE %s" % iid)
                try:
                    call("DELETE", api0 + "/instances/%s/" % iid)
                except Exception as e:
                    note("DELETE failed: " + type(e).__name__)
        if seen and not left and ids == []:
            note("nothing left"); sys.exit(0)
    except Exception as e:
        note("retrying after " + type(e).__name__)
    time.sleep(float(retry))
note("stopped after 24 h; " + ("STILL LISTED" if seen else "no contract ever appeared"))
sys.exit(1 if seen else 0)
"""


def spawn_local_watchdog(token, label, max_seconds, api0=API_V0, api1=API_V1, retry_sec=60.0):
    """Detached process that destroys everything carrying `label` at the budget deadline, even if
    this process is SIGKILLed or never learned the contract ID."""
    dog = subprocess.Popen(
        [sys.executable, "-c", WATCHDOG_PY, api0, api1, label, str(max_seconds), str(retry_sec),
         str(STUDY_DIR / "orchestrator_daemon.log")],
        env={**os.environ, "VAST_API_KEY": token},
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    if shutil.which("caffeinate"):
        # Keeps the Mac awake while the watchdog lives (not with the lid closed on battery).
        subprocess.Popen(["caffeinate", "-is", "-w", str(dog.pid)])
    return dog


# Runs inside the container with the per-instance key, so it still fires if this Mac is offline.
# Vast documents self-destroy but not the key's permissions, so a completed session tests it.
DEADMAN_SH = r"""
set -u
mkdir -p /root/bench
cat > /root/bench/deadman.py <<'PY'
import os, sys, time, urllib.request
env = dict(os.environ)
try:
    for kv in open("/proc/1/environ", "rb").read().split(b"\0"):
        k, _, v = kv.decode("utf-8", "replace").partition("=")
        env.setdefault(k, v)
except OSError:
    pass
key = env.get("CONTAINER_API_KEY")
if not key:
    print("DEADMAN_NO_KEY", flush=True); sys.exit(3)
print("DEADMAN_ARMED", flush=True)
end = time.time() + float(sys.argv[2])
while time.time() < end:
    time.sleep(min(30.0, max(0.05, end - time.time())))
while True:
    try:
        urllib.request.urlopen(urllib.request.Request(
            "https://console.vast.ai/api/v0/instances/%s/" % sys.argv[1], method="DELETE",
            headers={"Authorization": "Bearer " + key}), timeout=45).read()
    except Exception as e:
        print("DEADMAN_ERR", type(e).__name__, getattr(e, "code", ""), flush=True)
    time.sleep(60)
PY
(nohup python3 /root/bench/deadman.py __IID__ __SECONDS__ < /dev/null > /root/bench/deadman___TAG__.log 2>&1 &)
sleep 2
cat /root/bench/deadman___TAG__.log
"""


def deadman_script(iid, seconds, tag):
    return (DEADMAN_SH.replace("__IID__", str(iid)).replace("__SECONDS__", str(int(seconds)))
            .replace("__TAG__", tag))


# Held back from scheduling for copy-back, teardown and the final billing tick (US$ 0.03 in v3).
RESERVE_USD = 0.15
# No generation may run into the last stretch before the watchdog: ssh slack 90 s + copy-back 250 s
# + last-chance copy 125 s + logs 60 s; the self-test (50 s) and the teardown share the rest.
RECOVERY_SEC = 600
EGRESS_GB = 1.0  # 43 v3 clips were 0.1 GB
# 89 GB in the 2700 s download window needs 33 MB/s; the rest is margin for sync and hashing.
MIN_POWER_W, MIN_VRAM_MIB, MIN_H2D_GBPS, MIN_HF_MB_S = 575.0, 32600.0, 20.0, 45.0


def preflight_rejection(pf):
    """Reason to reject the host, or None. v3 measured PCIe but let a 14.46 GB/s host through."""
    # `not >=` instead of `<`: the host may report NaN, and every comparison with NaN is false.
    if not (pf.get("power_limit_w") or 0) >= MIN_POWER_W:
        return f"power-capped: {pf.get('power_limit_w')} W < {MIN_POWER_W:.0f} W"
    if not (pf.get("memory_total_mib") or 0) >= MIN_VRAM_MIB:
        return f"VRAM {pf.get('memory_total_mib')} MiB < {MIN_VRAM_MIB:.0f} MiB"
    if not (pf.get("h2d_pinned_gbps") or 0) >= MIN_H2D_GBPS:
        return f"slow PCIe: {pf.get('h2d_pinned_gbps')} GB/s < {MIN_H2D_GBPS:.0f} GB/s"
    if pf.get("sage_kernel_ok") is not True:
        return f"SageAttention check failed: {pf.get('sage_error')}"
    for flag in ("comfy_has_sdpa_flag", "sources_ok"):
        if pf.get(flag, True) is not True:
            return f"{flag} is {pf[flag]}"
    if not (pf.get("hf_probe_mb_s") or 0) >= MIN_HF_MB_S:
        return f"slow Hugging Face: {pf.get('hf_probe_mb_s')} MB/s < {MIN_HF_MB_S:.0f} MB/s"
    return None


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
out["comfy_has_sdpa_flag"] = "--use-pytorch-cross-attention" in help_txt

# Aggregate throughput of parallel 64 MiB ranges from the real sources, as dl.sh downloads them
import urllib.request
from concurrent.futures import ThreadPoolExecutor
WAN = "https://huggingface.co/Comfy-Org/Wan-2.2/resolve/main/split_files/diffusion_models/wan2.2_ti2v_5B_fp16.safetensors"
LTX = "https://huggingface.co/comfyicu/LTX-2.5/resolve/main/diffusion_models/ltx-2.5-22b-distilled-transformer-comfy-int8-convrot.safetensors"
def pull(job):
    n, url = job
    try:
        req = urllib.request.Request(url, headers={"Range": "bytes=%d-%d" % (n << 26, ((n + 1) << 26) - 1)})
        with urllib.request.urlopen(req, timeout=20) as r:  # A server that ignores Range answers 200.
            return len(r.read(1 << 26)) if r.status == 206 else 0
    except Exception:
        return 0
jobs = list(enumerate([WAN, WAN] + ([LTX, LTX] if __NEED_LTX__ else [WAN, WAN])))
t_hf0 = time.perf_counter()
with ThreadPoolExecutor(4) as ex:
    got = list(ex.map(pull, jobs))
out["hf_probe_mb_s"] = round(sum(got) / 1e6 / max(0.001, time.perf_counter() - t_hf0), 2)
out["sources_ok"] = all(n == 1 << 26 for n in got)
print("PREFLIGHT_JSON:" + json.dumps(out))
"""


def verify_clip_sanity(clip_path: Path, want_frames=121):
    try:
        return _verify_clip_sanity(clip_path, want_frames)
    except (subprocess.SubprocessError, OSError, ValueError) as e:
        return False, f"undecodable: {type(e).__name__}"


def _verify_clip_sanity(clip_path: Path, want_frames):
    """Ensure clip has the expected frames at 24 fps and non-black/non-flat frame content."""
    out = subprocess.check_output(
        ["ffprobe", "-v", "error", "-f", "mov", "-select_streams", "v:0",
         "-show_entries", "stream=width,height,nb_frames", "-of", "json", str(clip_path)],
        text=True, timeout=60,
    )
    st = (json.loads(out).get("streams") or [{}])[0]
    frames = int(st.get("nb_frames") or 0)
    if frames != want_frames:
        return False, f"expected {want_frames} frames, got {frames}"
    # Extract frame 60 raw grayscale bytes and check standard deviation > 4.0
    raw = subprocess.check_output(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-f", "mov", "-ss", "2.5", "-i", str(clip_path),
         "-frames:v", "1", "-vf", "scale=160:90,format=gray", "-f", "rawvideo", "-"], timeout=60,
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
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--dry-run",
        action="store_true",
        help="Write the workflow JSONs to final/ and print schedule estimates locally (no Vast API call or ComfyUI schema check)",
    )
    ap.add_argument("--max-usd", type=float, default=3.00)
    ap.add_argument("--study-dir", type=Path, required=True, help="directory holding prompts.json")
    args = ap.parse_args()
    global STUDY_DIR
    STUDY_DIR = args.study_dir.resolve()

    def _on_term(signum, _frame):
        log(f"Received signal {signum}; triggering clean teardown via finally block...")
        raise SystemExit(128 + signum)

    signal.signal(signal.SIGTERM, _on_term)
    signal.signal(signal.SIGHUP, _on_term)

    if not args.dry_run and (STUDY_DIR / "results.csv").exists():
        raise SystemExit(f"{STUDY_DIR} already holds results.csv; use a new study directory")

    prompts_cfg = json.loads((STUDY_DIR / "prompts.json").read_text(encoding="utf-8"))
    scene_map = {s["id"]: s["prompt"] for s in prompts_cfg["scenes"]}
    schedule = build_schedule(prompts_cfg)

    final_dir = STUDY_DIR / "final"
    final_dir.mkdir(parents=True, exist_ok=True)
    workflows = []
    for item in schedule:
        base_wf = BASE_WF_DIR / next(m["base_wf"] for m in MODELS if m["key"] == item["model"])
        wf = build_workflow(item["model"], base_wf, scene_map[item["scene"]], item["seed"], item["label"])
        workflows.append(wf)
        (final_dir / f"{item['label']}.json").write_text(json.dumps(wf, indent=1) + "\n", encoding="utf-8")

    models = list(dict.fromkeys(x["model"] for x in schedule))
    manifest_path = STUDY_DIR / "checkpoints_sha256.json"
    if not manifest_path.exists():
        manifest_path = REPO / "benchmarks" / "study-v3-2026-12-21" / "checkpoints_sha256.json"
    expected = required_checkpoints(workflows, json.loads(manifest_path.read_text(encoding="utf-8")))
    net_gb = sum(v["size"] for v in expected.values()) / 1e9
    run_hours = sum(x["est_sec"] + RUN_OVERHEAD_SEC for x in schedule) / 3600.0
    if args.dry_run:
        print(f"Dry-run OK: generated {len(schedule)} API workflow JSONs in {final_dir}")
        for key in dict.fromkeys((x["phase"], x["model"]) for x in schedule):
            xs = [x for x in schedule if (x["phase"], x["model"]) == key]
            print(f"  {key[0]:4s} {key[1]:18s} {len(xs):3d} runs, est {sum(x['est_sec'] for x in xs)/60:6.1f} min")
        print(f"  total est {run_hours*60:.1f} min incl. copy-back + {SETUP_HOURS_EST*60:.0f} min setup | "
              f"{len(expected)} checkpoints, {net_gb:.2f} GB | "
              f"at $0.70/h: ${0.70*(run_hours+SETUP_HOURS_EST):.2f} + traffic")
        return
    if "ltx25" in models and os.environ.get("LTX_CONFIRM_LICENSE") != "1":
        raise SystemExit("Review the LTX-2.x Community License at https://huggingface.co/Lightricks/LTX-2.5, "
                         "then export LTX_CONFIRM_LICENSE=1")

    if any(m.startswith("minimax_h3") for m in models) and os.environ.get("H3_CONFIRM_LICENSE") != "1":
        raise SystemExit("Review https://huggingface.co/MiniMaxAI/MiniMax-H3/blob/main/LICENSE (it excludes the EU, UK, "
                         "South Korea and US), then export H3_CONFIRM_LICENSE=1")

    hard_stop_usd = round(args.max_usd - RESERVE_USD, 4)
    watchdog_cap_usd = round(args.max_usd - 0.04, 4)
    token = load_vast_key()

    st_me, me = vast_call(token, "GET", f"{API_V0}/users/current/")
    if st_me != 200 or not isinstance(me, dict):
        raise SystemExit(f"Vast /users/current/ failed: HTTP {st_me}")
    credit_start = float(me.get("credit") or 0.0)
    log(f"Vast account check OK: starting credit=${credit_start:.4f}, budget cap=${args.max_usd:.2f}")
    if credit_start < args.max_usd:
        raise SystemExit(f"Vast credit ${credit_start:.4f} is below --max-usd {args.max_usd:.2f}")
    st_i, inst_d = vast_call(token, "GET", f"{API_V1}/instances/")
    if st_i != 200 or not isinstance(inst_d, dict) or not isinstance(inst_d.get("instances"), list):
        raise SystemExit(f"Cannot list active Vast instances: HTTP {st_i}")
    existing = inst_d["instances"]
    if existing:
        raise SystemExit(f"Aborting: {len(existing)} Vast instance(s) already active: {[i.get('id') for i in existing]}")

    ssh_key = find_matching_ssh_key(str(me.get("ssh_key") or ""))
    log(f"Matched local SSH key: {Path(ssh_key).name if ssh_key else 'ssh-agent/default'}")

    candidates = pick_offers(
        token, args.max_usd, net_gb, run_hours, excluded_countries(models))
    if not candidates:
        raise SystemExit("No strict verified RTX 5090 offers currently fit budget")
    log(f"Found {len(candidates)} strict verified RTX 5090 offers fitting budget")

    # Rent & pass 30-second hardware pre-flight gate (up to 8 offers; the budget is shared)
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
    deadman_armed = False
    spent_prior = 0.0  # hosts already rejected in this session
    rent_requested = lost_response = released = False
    vast_label = f"{prompts_cfg['study_id']}-{uuid.uuid4().hex[:16]}"
    stopped_early = None

    def drop_host(spent):
        """Release a rejected host and return the session spend so far."""
        if not release_instance(token, iid, receipt_path, watchdog_proc):
            raise SystemExit(f"Instance {iid} not released; refusing to rent another")
        spent += (time.monotonic() - rent_t0) / 3600 * hourly_rate + 0.01
        code, acct = vast_call(token, "GET", f"{API_V0}/users/current/")
        if code == 200 and isinstance(acct, dict) and acct.get("credit") is not None:
            spent = max(spent, credit_start - float(acct["credit"]))  # traffic included; may lag
        return spent

    try:
        for attempt_idx, (est2h, hourly, net_est, offer) in enumerate(candidates[:8], 1):
            oid = offer["id"]
            need = (run_hours + SETUP_HOURS_EST) * hourly + net_est
            if spent_prior + need > hard_stop_usd:
                log(f"Skipping offer {oid}: ${spent_prior:.3f} already spent + ${need:.3f} exceeds ${hard_stop_usd:.2f}")
                continue
            ssh_host = ssh_port = None
            deadman_armed = False
            max_wall_sec = int((watchdog_cap_usd - spent_prior - net_est) / hourly * 3600)
            watchdog_proc = spawn_local_watchdog(token, vast_label, max_wall_sec)
            rent_t0 = time.monotonic()
            hourly_rate, net_cost_est = hourly, net_est
            rent_requested = lost_response = True  # until the answer is read: a signal may arrive first
            log(f"Attempt {attempt_idx}: renting offer {oid} ({offer.get('geolocation')}, ${hourly:.4f}/h, net=${net_est:.3f})...")
            c_st, c_d = vast_call(token, "PUT", f"{API_V0}/asks/{oid}/", {
                "image": IMAGE,
                "disk": DISK_GB,
                "runtype": "ssh_direct",
                "label": vast_label,
                "env": {"NVIDIA_DRIVER_CAPABILITIES": "all"},
            })
            if c_st != 200 or not isinstance(c_d, dict) or not c_d.get("new_contract"):
                log(f"Offer {oid} rent HTTP {c_st}")
                if c_st not in REJECTED:
                    raise SystemExit("Rent request has no clear answer; a contract may exist. Stopping for the sweep")
                lost_response = False
                watchdog_proc.kill()
                watchdog_proc = None
                continue

            iid = int(c_d["new_contract"])
            lost_response = False
            kh_file = Path(f"/tmp/vast_known_hosts_{iid}")
            if kh_file.exists():
                kh_file.unlink()
            RECEIPTS_DIR.mkdir(parents=True, exist_ok=True)
            receipt_path = RECEIPTS_DIR / f"state_{prompts_cfg['study_id']}_{iid}.json"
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

            log(f"Rented instance {iid}; watchdog fires in {max_wall_sec}s (${watchdog_cap_usd:.2f} ceiling)")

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
                        boot_ok = iid in (labelled_instances(token, vast_label) or [])
                        if boot_ok:
                            break
                        log(f"Instance {iid} is up but not listed under {vast_label}: watchdog would be blind")

            if not boot_ok:
                log(f"Instance {iid} failed SSH readiness; destroying and trying next offer")
                spent_prior = drop_host(spent_prior)
                iid = watchdog_proc = preflight_data = None
                continue

            # Run 30-second Pre-flight Hardware & Attention Gate
            pf = ssh_cmd(
                ssh_host, ssh_port, ssh_key,
                f"/venv/main/bin/python - <<'PYEOF'\n{PREFLIGHT_REMOTE_PY.replace("__NEED_LTX__", str("ltx25" in models))}\nPYEOF",
                timeout=90,
                kh_file=kh_file,
            )
            m = re.search(r"PREFLIGHT_JSON:(\{.*\})", pf.stdout)
            if pf.returncode != 0 or not m:
                log(f"Pre-flight failed on {iid}: rc={pf.returncode} err={pf.stderr[:200]}")
                spent_prior = drop_host(spent_prior)
                iid = watchdog_proc = preflight_data = None
                continue

            preflight_data = json.loads(m.group(1))
            log(f"Pre-flight {iid}: {preflight_data}")
            why = preflight_rejection(preflight_data)
            if why:
                log(f"REJECTING host {iid}: {why}")
                spent_prior = drop_host(spent_prior)
                iid = watchdog_proc = preflight_data = None
                continue

            dm = ssh_cmd(ssh_host, ssh_port, ssh_key,
                         deadman_script(iid, max_wall_sec - (time.monotonic() - rent_t0), "deadline"),
                         timeout=40, via_stdin=True, kh_file=kh_file)
            deadman_armed = "DEADMAN_ARMED" in dm.stdout
            log(f"In-container deadline process: {'armed' if deadman_armed else 'NOT armed: ' + dm.stdout[-120:]}")

            # Passed hardware pre-flight; now verify ComfyUI clean restart BEFORE the large downloads
            mkdir_p = ssh_cmd(ssh_host, ssh_port, ssh_key, "mkdir -p /root/bench/workflows /root/bench/results", timeout=30, kh_file=kh_file)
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
(nohup /venv/main/bin/python main.py --listen 127.0.0.1 --port 18188 --disable-auto-launch --use-sage-attention < /dev/null > /root/bench/comfy_preflight.log 2>&1 &)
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
                spent_prior = drop_host(spent_prior)
                iid = watchdog_proc = preflight_data = None
                continue
            log(f"Pre-flight ComfyUI smoke test PASSED on {iid}")

            (STUDY_DIR / "host_preflight.json").write_text(
                json.dumps({"instance_id": iid, "offer_id": oid, **preflight_data}, indent=1) + "\n",
                encoding="utf-8",
            )
            break

        if not iid or not preflight_data:
            raise SystemExit("Could not find an operational >=575W RTX 5090 host within 8 offers")

        # Upload runner, downloader, and the workflow JSONs
        ssh_cmd(ssh_host, ssh_port, ssh_key, "mkdir -p /root/bench/workflows /root/bench/results", timeout=30, kh_file=kh_file)
        scp_to(ssh_host, ssh_port, ssh_key, REPO / "scripts" / "remote" / "dl.sh", "/root/bench/dl.sh", kh_file=kh_file)
        scp_to(ssh_host, ssh_port, ssh_key, REPO / "scripts" / "remote" / "run_one_v3.py", "/root/bench/run_one_v3.py", kh_file=kh_file)
        with tempfile.TemporaryDirectory() as td:
            bundle = Path(td) / "workflows.tar"
            with tarfile.open(bundle, "w") as tar:
                for x in schedule:
                    tar.add(final_dir / f"{x['label']}.json", arcname=f"{x['label']}.json")
            scp_to(ssh_host, ssh_port, ssh_key, bundle, "/root/bench/workflows.tar", kh_file=kh_file)
        up = ssh_cmd(ssh_host, ssh_port, ssh_key, "tar -xf /root/bench/workflows.tar -C /root/bench/workflows && ls /root/bench/workflows | wc -l", timeout=60, kh_file=kh_file)
        if up.stdout.strip() != str(len(schedule)):
            raise RuntimeError(f"Workflow upload incomplete: {up.stdout.strip()} of {len(schedule)} {up.stderr[-200:]}")

        log("Starting 100% checkpoint + LoRA downloads before any benchmark run...")
        expected_manifest_json = json.dumps(expected)
        dl_script = f"""
set -e
export LTX_CONFIRM_LICENSE={os.environ.get("LTX_CONFIRM_LICENSE", "0")}
export DL_MODELS="{' '.join(models)}"
bash /root/bench/dl.sh || {{ tail -n 3 /root/bench/dl_*.log; exit 5; }}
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
        p_dl = ssh_cmd(ssh_host, ssh_port, ssh_key, dl_script, timeout=2700, via_stdin=True, kh_file=kh_file)
        if p_dl.returncode != 0:
            raise RuntimeError(f"Model download/SHA-256 verification failed: {p_dl.stdout[-400:]} {p_dl.stderr[-400:]}")
        log(f"All checkpoints downloaded & SHA-256 verified against manifest in {time.monotonic()-t_dl0:.1f}s: {p_dl.stdout.strip().splitlines()[-1]}")

        def restart_comfy(model_tag: str, sage_enabled: bool):
            flag = "--use-sage-attention" if sage_enabled else "--use-pytorch-cross-attention"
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
    echo "BACKEND $(grep -oE 'Using [a-z -]*attention( in VAE)?' /root/bench/comfy_{model_tag}.log | grep -v VAE | head -1)"
    exit 0
  fi
  sleep 2
done
echo "COMFY_TIMEOUT"
cat /root/bench/comfy_{model_tag}.log | tail -30
exit 1
"""
            for _ in range(2):
                pr = ssh_cmd(ssh_host, ssh_port, ssh_key, rcmd, timeout=160, via_stdin=True, kh_file=kh_file)
                if pr.returncode == 0 and "COMFY_UP" in pr.stdout:
                    break
                log(f"ComfyUI restart for {model_tag}: rc={pr.returncode} {pr.stderr[-200:]}")
            else:
                raise RuntimeError(f"ComfyUI restart failed for {model_tag}: {pr.stdout} {pr.stderr}")
            want = "BACKEND Using " + ("sage" if sage_enabled else "pytorch") + " attention"
            if want not in pr.stdout:
                raise RuntimeError(f"ComfyUI for {model_tag} reports another backend: {pr.stdout.strip()}")
            log(f"Fresh ComfyUI started for {model_tag}: {pr.stdout.strip()}")

        runs_manifest = []
        comfy_tags = []
        clips_dir = STUDY_DIR / "clips"
        res_dir = STUDY_DIR / "results"
        logs_dir = STUDY_DIR / "logs"
        clips_dir.mkdir(parents=True, exist_ok=True)
        res_dir.mkdir(parents=True, exist_ok=True)
        logs_dir.mkdir(parents=True, exist_ok=True)

        measured = {}
        need_restart = False
        failures_in_a_row = 0

        def time_left():
            """Seconds a generation may still use: money first, then the recovery stretch."""
            by_money = (hard_stop_usd - spent_prior - net_cost_est) / hourly_rate * 3600
            return min(by_money, max_wall_sec - RECOVERY_SEC) - (time.monotonic() - rent_t0)

        def save(rec):
            runs_manifest[:] = [r for r in runs_manifest if r["label"] != rec["label"]]
            runs_manifest.append({k: rec.get(k, "") for k in RESULT_FIELDS})
            (STUDY_DIR / "runs_manifest.json").write_text(json.dumps(runs_manifest, indent=1) + "\n", encoding="utf-8")
            with open(STUDY_DIR / "results.csv", "w", newline="", encoding="utf-8") as cf:
                w = csv.DictWriter(cf, fieldnames=RESULT_FIELDS, lineterminator="\n")
                w.writeheader()
                w.writerows(runs_manifest)

        def save_success(item, base, fetched):
            rj, local_mp4 = fetched
            clip_fn = local_mp4.name

            ok_clip, clip_msg = verify_clip_sanity(local_mp4, FRAMES[item["model"]])
            if not ok_clip:
                log(f"WARNING: degenerate output for {item['label']}: {clip_msg}")

            wall_s = float(rj["wall_sec"])
            measured[(item["model"], item["regime"], item["attention"])] = wall_s
            run_cost = round((wall_s / 3600.0) * hourly_rate, 4)
            vs = rj.get("vram_summary") or {}
            pb = rj.get("phase_buckets_sec") or {}
            save({
                **base,
                "regime": observed_regime(
                    item["regime"], pb.get("text_encoder_sec"), len(rj.get("ws_cached_nodes") or [])),
                "attention": "sageattention" if item["attention"] == "sage" else "pytorch_sdpa",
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
            })
            log(
                f"Done {item['label']}: wall={wall_s:.1f}s (TE={pb.get('text_encoder_sec')}s, "
                f"samp={pb.get('sampler_sec')}s, VAE={pb.get('vae_decode_sec')}s) | "
                f"VRAM {vs.get('start_gib')}->{vs.get('peak_gib')} GiB | ${run_cost:.4f} | {clip_msg}"
            )

        for idx, item in enumerate(schedule, 1):
            elapsed_h = (time.monotonic() - rent_t0) / 3600.0
            spent_est = spent_prior + elapsed_h * hourly_rate + net_cost_est
            run_key = (item["model"], item["regime"], item["attention"])
            est_run_sec = measured.get(run_key, item["est_sec"])
            projected_after = spent_est + ((est_run_sec + RUN_OVERHEAD_SEC) / 3600.0) * hourly_rate

            if projected_after > hard_stop_usd or time_left() < est_run_sec:
                log(
                    f"Budget guard reached before {item['label']}: spent_est=${spent_est:.4f}, "
                    f"next_run_est=${(est_run_sec/3600)*hourly_rate:.4f} -> projected ${projected_after:.4f} > ${hard_stop_usd:.2f}. Stopping cleanly."
                )
                break

            base = {k: item[k] for k in BASE_FIELDS}
            log(f"[{idx}/{len(schedule)}] Running {item['label']} ({item['regime']}, spent_est=${spent_est:.4f})...")
            fetched, status = None, "interrupted"
            for _ in range(2):  # Only transport problems are retried; a failed generation counts as a result.
                if item["restart_comfy"] or need_restart:
                    comfy_tag = item["model"] if item["phase"] == "main" and not need_restart else f"{item['label']}_r{len(comfy_tags)}"
                    restart_comfy(comfy_tag, item["attention"] == "sage")
                    comfy_tags.append(comfy_tag)
                    need_restart = False
                run_timeout = int(min(item["timeout_sec"], time_left()))
                if run_timeout < est_run_sec:
                    log(f"{item['label']}: {run_timeout}s left, not enough for another try")
                    break
                run_cmd_str = (
                    f"/venv/main/bin/python /root/bench/run_one_v3.py "
                    f"/root/bench/workflows/{item['label']}.json {item['label']} {item['regime']} {run_timeout}"
                )
                pr = ssh_cmd(ssh_host, ssh_port, ssh_key, run_cmd_str, timeout=run_timeout + 90, kh_file=kh_file)
                if pr.returncode == 0:
                    fetched = fetch_run(ssh_host, ssh_port, ssh_key, item["label"], clips_dir, res_dir, kh_file)
                    status = "success" if fetched else "copy_failed"
                    break
                log(f"ERROR on {item['label']}: rc={pr.returncode} out={pr.stdout[-300:]} err={pr.stderr[-300:]}")
                need_restart = True
                if pr.returncode == 4 or (pr.returncode == 6 and run_timeout == item["timeout_sec"]):
                    status = "generation_failed"
                    break
                if pr.returncode == 6:  # Cut short by our budget, so it says nothing about the model.
                    break
                # The connection may have dropped after the clip was finished; paying twice helps nobody.
                fetched = fetch_run(ssh_host, ssh_port, ssh_key, item["label"], clips_dir, res_dir, kh_file, tries=1)
                if fetched:
                    status = "success"
                    break
            if not fetched:
                save({**base, "status": status})
                failures_in_a_row += 1
                if failures_in_a_row == 3:
                    stopped_early = "three runs in a row failed; the host is not usable"
                    break
                continue
            failures_in_a_row = 0
            save_success(item, base, fetched)

        # Last chance for clips that were generated and paid for but not copied.
        for item in schedule:
            row = next((r for r in runs_manifest if r["label"] == item["label"]), None)
            if row and row["status"] == "copy_failed":
                fetched = fetch_run(ssh_host, ssh_port, ssh_key, item["label"], clips_dir, res_dir, kh_file, tries=1)
                if fetched:
                    save_success(item, {k: row[k] for k in BASE_FIELDS}, fetched)
        pending = [r["label"] for r in runs_manifest if r["status"] == "copy_failed"]

        # Pull ComfyUI logs before teardown
        logs = ssh_cmd(ssh_host, ssh_port, ssh_key, "cd /root/bench && tail -c 60000 comfy_*.log", timeout=60, kh_file=kh_file)
        (logs_dir / "comfy_all.log").write_text(logs.stdout, encoding="utf-8")

        # Everything is copied by now, so this is the safe moment to learn whether layer 3 works.
        if pending:
            log(f"Self-destroy test skipped: {pending} still on the host")
        elif deadman_armed:
            st = ssh_cmd(ssh_host, ssh_port, ssh_key, deadman_script(iid, 0, "selftest"),
                         timeout=20, via_stdin=True, kh_file=kh_file)
            gone = False
            for _ in range(6):
                time.sleep(5)
                gone = instance_gone(token, iid)
                if gone:
                    break
            log("Self-destroy with the per-instance key: " + (
                "INDETERMINATE, the request was not confirmed as started" if "DEADMAN_ARMED" not in st.stdout
                else "instance gone within 30 s of the request" if gone else "did NOT work within 30 s"))

    except RuntimeError as e:
        stopped_early = str(e)  # What was already paid for is still packed after the teardown.
        log(f"STOPPED EARLY: {stopped_early}")
    finally:
        for sig in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
            signal.signal(sig, signal.SIG_IGN)
        if isinstance(sys.exc_info()[1], Exception):
            log(f"Unexpected {type(sys.exc_info()[1]).__name__}: {sys.exc_info()[1]}")
        released = not rent_requested
        if rent_requested:
            by_id = destroy_instance_confirmed(token, iid, receipt_path) if iid else True
            clear, seen = sweep_label(token, vast_label, empty_checks=12 if lost_response else 2)
            released = clear and (by_id or instance_gone(token, iid))
            if released and lost_response and not seen:
                # The contract may still be listed late: look every minute for 24 h, starting now.
                spawn_local_watchdog(token, vast_label, 0)
                released = False
            if clear and watchdog_proc and (released or lost_response):
                watchdog_proc.kill()
            if not released:
                log(f"CRITICAL: Vast did not confirm that nothing labelled {vast_label} is running. Watchdog left "
                    f"armed. Check https://cloud.vast.ai/instances/ now")
        if iid:
            time.sleep(3)
            st_end, me_end = vast_call(token, "GET", f"{API_V0}/users/current/")
            if st_end == 200 and isinstance(me_end, dict):
                credit_end = float(me_end.get("credit") or 0.0)
                update_receipt(receipt_path, credit_after=credit_end, net_spent_usd=round(credit_start - credit_end, 4))
                log(f"Final Vast credit=${credit_end:.4f} (total session spend=${credit_start - credit_end:.4f})")
        if kh_file:
            kh_file.unlink(missing_ok=True)
        if not released:
            raise SystemExit(3)  # Inside the finally so that no earlier error can hide it.

    # Build blind evaluation pack automatically
    rows = STUDY_DIR / "runs_manifest.json"
    if prompts_cfg.get("blind_pack", True) and rows.exists() and any(r["status"] == "success" and r["phase"] == "main" for r in json.loads(rows.read_text(encoding="utf-8"))):
        log("Building blind evaluation pack...")
        subprocess.run(
            [sys.executable, str(REPO / "scripts" / "make_blind_pack.py"), "prepare", str(STUDY_DIR)],
            check=True,
        )
    if stopped_early:
        raise SystemExit(f"Stopped early: {stopped_early}")
    log("STUDY COMPLETE.")


if __name__ == "__main__":
    main()
