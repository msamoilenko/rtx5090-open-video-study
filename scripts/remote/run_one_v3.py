#!/usr/bin/env python3
"""Remote ComfyUI runner v3 with WebSocket per-node timing and VRAM/power telemetry.

Run inside the Vast container with `/venv/main/bin/python`:
  run_one_v3.py <workflow.json> <label> <regime> [timeout_sec]

Writes:
  /root/bench/results/<label>.json
  /root/bench/results/vram_<label>.csv
"""
import asyncio
import csv
import json
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

BASE_HTTP = "http://127.0.0.1:18188"
BASE_WS = "ws://127.0.0.1:18188/ws"
OUT = Path("/root/bench/results")
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def http_json(method, path, body=None, timeout=60):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(
        BASE_HTTP + path,
        data=data,
        method=method,
        headers={"Content-Type": "application/json"},
    )
    try:
        with OPENER.open(req, timeout=timeout) as resp:
            raw = resp.read()
            return resp.status, (json.loads(raw) if raw else None)
    except urllib.error.HTTPError as e:
        raw = e.read()
        try:
            return e.code, json.loads(raw)
        except Exception:
            return e.code, raw.decode("utf-8", errors="replace")[:2000]


def query_vram_once():
    out = subprocess.check_output(
        ["nvidia-smi", "--query-gpu=memory.used,memory.total,power.draw", "--format=csv,noheader,nounits"],
        text=True,
    ).strip().splitlines()[0]
    parts = [p.strip() for p in out.split(",")]
    return {
        "used_mib": float(parts[0]),
        "total_mib": float(parts[1]),
        "power_w": float(parts[2]) if parts[2] not in ("[N/A]", "") else None,
    }


async def run_with_ws(wf, client_id, timeout_sec):
    import aiohttp

    node_durations = {}
    node_order = []
    cached_nodes = []
    current_node = None
    current_t0 = None
    exec_error = None

    session_timeout = aiohttp.ClientTimeout(total=None, sock_connect=30, sock_read=timeout_sec)
    async with aiohttp.ClientSession(timeout=session_timeout) as session:
        async with session.ws_connect(f"{BASE_WS}?clientId={client_id}", heartbeat=20) as ws:
            t0 = time.monotonic()
            t0_wall = time.time()
            code, d = http_json("POST", "/prompt", {"prompt": wf, "client_id": client_id})
            t_post = time.monotonic() - t0
            if code != 200:
                return {
                    "ok": False,
                    "submit_code": code,
                    "submit_sec": t_post,
                    "error": d,
                }
            pid = d["prompt_id"]

            while True:
                elapsed = time.monotonic() - t0
                if elapsed > timeout_sec:
                    return {
                        "ok": False,
                        "prompt_id": pid,
                        "timeout": True,
                        "wall_sec": elapsed,
                        "node_durations_sec": node_durations,
                    }
                try:
                    msg = await asyncio.wait_for(ws.receive(), timeout=min(15.0, timeout_sec - elapsed + 1.0))
                except asyncio.TimeoutError:
                    # Check history fallback in case WS missed final frame
                    hc, hd = http_json("GET", f"/history/{pid}")
                    if hc == 200 and hd and pid in hd:
                        break
                    continue

                if msg.type == aiohttp.WSMsgType.TEXT:
                    payload = json.loads(msg.data)
                    mtype = payload.get("type")
                    mdata = payload.get("data") or {}
                    if mdata.get("prompt_id") not in (None, pid):
                        continue
                    now = time.monotonic()
                    if mtype == "execution_cached":
                        for nid in mdata.get("nodes") or []:
                            if nid not in cached_nodes:
                                cached_nodes.append(nid)
                    elif mtype == "executing":
                        nid = mdata.get("node")
                        if current_node is not None and current_t0 is not None:
                            node_durations[current_node] = round(
                                node_durations.get(current_node, 0.0) + (now - current_t0), 4
                            )
                        current_node = nid
                        current_t0 = now if nid is not None else None
                        if nid is not None:
                            node_order.append(nid)
                        else:
                            # node == None signals prompt execution finished
                            break
                    elif mtype == "execution_error":
                        if current_node is not None and current_t0 is not None:
                            node_durations[current_node] = round(
                                node_durations.get(current_node, 0.0) + (now - current_t0), 4
                            )
                        exec_error = mdata
                        break
                elif msg.type in (aiohttp.WSMsgType.CLOSED, aiohttp.WSMsgType.ERROR):
                    break

            wall_sec = time.monotonic() - t0
            t_end_wall = time.time()

    # Fetch ComfyUI history entry
    history_entry = None
    for _ in range(10):
        hc, hd = http_json("GET", f"/history/{pid}")
        if hc == 200 and hd and pid in hd:
            history_entry = hd[pid]
            break
        await asyncio.sleep(0.3)

    return {
        "ok": exec_error is None and history_entry is not None,
        "prompt_id": pid,
        "submit_code": 200,
        "submit_sec": round(t_post, 4),
        "wall_sec": round(wall_sec, 4),
        "t_start_unix": t0_wall,
        "t_end_unix": t_end_wall,
        "ws_cached_nodes": cached_nodes,
        "ws_executed_order": node_order,
        "node_durations_sec": node_durations,
        "execution_error": exec_error,
        "history": history_entry,
    }


def summarize_vram_csv(vram_path):
    rows = []
    with open(vram_path, encoding="utf-8") as f:
        for r in csv.reader(f):
            if len(r) >= 5:
                try:
                    used = float(r[1].strip())
                    tot = float(r[2].strip())
                    util = float(r[3].strip()) if r[3].strip() not in ("[N/A]", "") else 0.0
                    pwr = float(r[4].strip()) if r[4].strip() not in ("[N/A]", "") else 0.0
                    rows.append((used, tot, util, pwr))
                except ValueError:
                    continue
    if not rows:
        return {}
    used_vals = [x[0] for x in rows]
    pwr_vals = [x[3] for x in rows if x[3] > 0]
    return {
        "samples": len(rows),
        "total_mib": rows[0][1],
        "start_mib": used_vals[0],
        "peak_mib": max(used_vals),
        "end_mib": used_vals[-1],
        "start_gib": round(used_vals[0] / 1024.0, 3),
        "peak_gib": round(max(used_vals) / 1024.0, 3),
        "end_gib": round(used_vals[-1] / 1024.0, 3),
        "peak_power_w": round(max(pwr_vals), 2) if pwr_vals else None,
        "mean_power_w": round(sum(pwr_vals) / len(pwr_vals), 2) if pwr_vals else None,
    }


def categorize_node_times(wf, node_durations):
    buckets = {
        "text_encoder_sec": 0.0,
        "model_load_patch_sec": 0.0,
        "sampler_sec": 0.0,
        "vae_decode_sec": 0.0,
        "save_video_sec": 0.0,
        "other_sec": 0.0,
    }
    detailed = {}
    for nid, dur in node_durations.items():
        ct = (wf.get(nid) or {}).get("class_type", "Unknown")
        detailed[f"{nid}:{ct}"] = dur
        ctl = ct.lower()
        if "clip" in ctl or ctl == "minimaxh3imagetovideo":  # the H3 node encodes the prompt itself
            buckets["text_encoder_sec"] += dur
        elif "sampler" in ctl:
            buckets["sampler_sec"] += dur
        elif "vaedecode" in ctl or "audiovaedecode" in ctl or "upsampler" in ctl:
            buckets["vae_decode_sec"] += dur
        elif "savevideo" in ctl or "createvideo" in ctl:
            buckets["save_video_sec"] += dur
        elif "loader" in ctl or "modelsampling" in ctl:
            buckets["model_load_patch_sec"] += dur
        else:
            buckets["other_sec"] += dur
    return {k: round(v, 4) for k, v in buckets.items()}, detailed


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    wf_path = sys.argv[1]
    label = sys.argv[2]
    regime = sys.argv[3] if len(sys.argv) > 3 else "unspecified"
    timeout_sec = int(sys.argv[4]) if len(sys.argv) > 4 else 2400

    wf = json.loads(Path(wf_path).read_text(encoding="utf-8"))
    code, q = http_json("GET", "/queue")
    if code != 200 or q.get("queue_running") or q.get("queue_pending"):
        print("QUEUE_NOT_EMPTY", code, str(q)[:400])
        sys.exit(2)

    pre_vram = query_vram_once()
    vram_path = OUT / f"vram_{label}.csv"
    vram_f = open(vram_path, "w", encoding="utf-8")
    sampler = subprocess.Popen(
        [
            "nvidia-smi",
            "--query-gpu=timestamp,memory.used,memory.total,utilization.gpu,power.draw",
            "--format=csv,noheader,nounits",
            "-lms",
            "500",
        ],
        stdout=vram_f,
        stderr=subprocess.DEVNULL,
    )

    client_id = f"studyv3-{uuid.uuid4().hex[:10]}"
    try:
        ws_res = asyncio.run(run_with_ws(wf, client_id, timeout_sec))
    finally:
        sampler.terminate()
        try:
            sampler.wait(timeout=5)
        except Exception:
            sampler.kill()
        vram_f.close()

    vram_stats = summarize_vram_csv(vram_path)
    buckets, detailed = categorize_node_times(wf, ws_res.get("node_durations_sec") or {})

    history = ws_res.get("history") or {}
    st = history.get("status") or {}
    msgs = st.get("messages") or []
    ts = [
        m[1].get("timestamp")
        for m in msgs
        if isinstance(m, list) and len(m) > 1 and isinstance(m[1], dict) and m[1].get("timestamp")
    ]
    history_span_sec = round((max(ts) - min(ts)) / 1000.0, 4) if ts else None

    out_files = []
    for nid, nout in (history.get("outputs") or {}).items():
        for kind in ("images", "videos", "gifs"):
            for item in nout.get(kind) or []:
                sub = item.get("subfolder") or ""
                fn = item.get("filename") or ""
                if fn:
                    rel = f"{sub}/{fn}".lstrip("/")
                    out_files.append(f"/opt/workspace-internal/ComfyUI/output/{rel}")

    res = {
        "label": label,
        "regime": regime,
        "workflow": wf_path,
        "nodes_total": len(wf),
        "pre_vram": pre_vram,
        "vram_summary": vram_stats,
        "status_str": st.get("status_str"),
        "completed": st.get("completed"),
        "wall_sec": ws_res.get("wall_sec"),
        "history_span_sec": history_span_sec,
        "submit_sec": ws_res.get("submit_sec"),
        "prompt_id": ws_res.get("prompt_id"),
        "ws_cached_nodes": ws_res.get("ws_cached_nodes"),
        "ws_executed_order": ws_res.get("ws_executed_order"),
        "phase_buckets_sec": buckets,
        "node_durations_sec": detailed,
        "output_files": out_files,
        "execution_error": ws_res.get("execution_error"),
        "history": history,
    }
    (OUT / f"{label}.json").write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8")
    summary_line = {
        "label": label,
        "regime": regime,
        "status": res["status_str"],
        "wall_sec": res["wall_sec"],
        "history_span_sec": history_span_sec,
        "phase_buckets_sec": buckets,
        "start_gib": vram_stats.get("start_gib"),
        "peak_gib": vram_stats.get("peak_gib"),
        "peak_power_w": vram_stats.get("peak_power_w"),
        "cached_count": len(ws_res.get("ws_cached_nodes") or []),
        "output_files": out_files,
    }
    print(json.dumps(summary_line))
    if res["status_str"] != "success" or not out_files:
        # 4 = the model failed (a result); 6 = out of time; 5 = lost connection (worth a retry).
        sys.exit(4 if res["execution_error"] or res["status_str"] == "error" else 6 if ws_res.get("timeout") else 5)


if __name__ == "__main__":
    main()
