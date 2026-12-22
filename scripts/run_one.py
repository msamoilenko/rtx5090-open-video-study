#!/usr/bin/env python3
"""Submit one API-format workflow to the local ComfyUI and measure it.

Usage: run_one.py <workflow.json> <label> [timeout_sec]
Writes /root/bench/results/<label>.json + vram_<label>.csv
"""
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

BASE = "http://127.0.0.1:18188"
OUT = Path("/root/bench/results")
OUT.mkdir(parents=True, exist_ok=True)
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def req(method, path, body=None, timeout=120):
    data = json.dumps(body).encode() if body is not None else None
    r = urllib.request.Request(BASE + path, data=data, method=method,
                               headers={"Content-Type": "application/json"})
    try:
        with opener.open(r, timeout=timeout) as resp:
            raw = resp.read()
            return resp.status, (json.loads(raw) if raw else None)
    except urllib.error.HTTPError as e:
        raw = e.read()
        try:
            return e.code, json.loads(raw)
        except Exception:
            return e.code, raw.decode(errors="replace")[:2000]


def main():
    wf_path, label = sys.argv[1], sys.argv[2]
    timeout = int(sys.argv[3]) if len(sys.argv) > 3 else 3600
    wf = json.loads(Path(wf_path).read_text())
    res = {"label": label, "workflow": wf_path, "nodes": len(wf)}

    # make sure nothing else is running / queued
    code, q = req("GET", "/queue")
    res["queue_before"] = {"running": len(q.get("queue_running", [])), "pending": len(q.get("queue_pending", []))}
    if code != 200 or q.get("queue_running") or q.get("queue_pending"):
        print("QUEUE NOT EMPTY", code, str(q)[:500])
        sys.exit(2)

    vram_path = OUT / f"vram_{label}.csv"
    vram_f = open(vram_path, "w")
    sampler = subprocess.Popen(
        ["nvidia-smi", "--query-gpu=timestamp,memory.used,memory.total,utilization.gpu,power.draw",
         "--format=csv,noheader,nounits", "-lms", "500"], stdout=vram_f, stderr=subprocess.DEVNULL)

    t0 = time.time()
    code, d = req("POST", "/prompt", {"prompt": wf, "client_id": "bench5090"})
    t_post = time.time()
    res["submit_code"] = code
    res["submit_t"] = t_post - t0
    if code != 200:
        res["error"] = d
        print("SUBMIT FAILED", code, json.dumps(d)[:3000])
        sampler.terminate(); vram_f.close()
        (OUT / f"{label}.json").write_text(json.dumps(res, indent=1))
        sys.exit(3)
    pid = d["prompt_id"]
    res["prompt_id"] = pid
    res["submit_response"] = d
    print("queued", pid)

    last_q = None
    while True:
        elapsed = time.time() - t0
        if elapsed > timeout:
            res["timeout"] = True
            print("TIMEOUT after", elapsed)
            break
        code, h = req("GET", f"/history/{pid}")
        if code == 200 and h and pid in h:
            entry = h[pid]
            st = entry.get("status", {})
            res["history"] = entry
            res["status_str"] = st.get("status_str")
            res["completed"] = st.get("completed")
            break
        # progress from queue
        c2, q2 = req("GET", "/queue")
        if c2 == 200:
            r = q2.get("queue_running", [])
            p = q2.get("queue_pending", [])
            last_q = {"running": len(r), "pending": len(p)}
            if int(elapsed) % 30 < 5:
                print(f"{elapsed:6.0f}s running={len(r)} pending={len(p)}", flush=True)
        time.sleep(3)

    t_end = time.time()
    res["t_end"] = t_end
    res["wall_sec"] = t_end - t0
    sampler.terminate()
    try:
        sampler.wait(timeout=5)
    except Exception:
        sampler.kill()
    vram_f.close()
    res["vram_csv"] = str(vram_path)
    if res.get("history"):
        msgs = res["history"].get("status", {}).get("messages", [])
        ts = [m[1].get("timestamp") for m in msgs if isinstance(m, list) and len(m) > 1 and isinstance(m[1], dict) and m[1].get("timestamp")]
        if ts:
            res["history_span_sec"] = (max(ts) - min(ts)) / 1000.0
    (OUT / f"{label}.json").write_text(json.dumps(res, indent=1))
    print(json.dumps({k: res.get(k) for k in ("label", "prompt_id", "status_str", "completed", "wall_sec", "history_span_sec", "submit_t")}))
    if res.get("history"):
        if "history_span_sec" in res:
            print("history span sec", res["history_span_sec"])
        outs = res["history"].get("outputs", {})
        print("outputs:", json.dumps(outs)[:1000])


if __name__ == "__main__":
    main()
