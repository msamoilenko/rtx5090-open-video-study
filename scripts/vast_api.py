#!/usr/bin/env python3
"""Vast.ai API helper for the open-video-bench.

Set VAST_API_KEY in the environment (or write it to ~/.config/vastai/vast_api_key).
The key is only sent in the Authorization header and is never printed.
State (instance id, timestamps) lives in state.json next to this file.
"""
import http.client
import json
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
API = "https://console.vast.ai/api/v0"
STATE = HERE / "state.json"


def key():
    k = os.environ.get("VAST_API_KEY")
    if k:
        return k.strip()
    p = Path.home() / ".config" / "vastai" / "vast_api_key"
    if p.exists():
        return p.read_text().strip()
    raise SystemExit("VAST_API_KEY missing: export VAST_API_KEY=... or write ~/.config/vastai/vast_api_key")


def call(method, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(API + path, data=data, method=method, headers={
        "Authorization": "Bearer " + key(),
        "Content-Type": "application/json",
        "Accept": "application/json",
    })
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            raw = r.read()
            return r.status, (json.loads(raw) if raw else None)
    except urllib.error.HTTPError as e:
        return e.code, e.read()[:800].decode(errors="replace")
    except (OSError, ValueError, http.client.HTTPException) as e:
        return 0, type(e).__name__  # network down: `destroy` must go on trying


def load_state():
    if STATE.exists():
        return json.loads(STATE.read_text())
    return {}


def save_state(s):
    STATE.write_text(json.dumps(s, indent=1) + "\n")


def summarize(o):
    keys = ("id", "actual_status", "cur_state", "gpu_name", "dph_total", "ssh_host",
            "ssh_port", "public_ipaddr", "geolocation", "status_msg", "label",
            "machine_id", "cpu_ram", "disk_space")
    return {k: o.get(k) for k in keys if k in o}


def main():
    cmd = sys.argv[1]
    if cmd == "me":
        code, d = call("GET", "/users/current/")
        print(code, {k: d.get(k) for k in ("balance", "credit", "can_pay")} if isinstance(d, dict) else d)
    elif cmd == "offers":
        # default candidate filter, same as the one that produced the shortlist
        body = {"rentable": {"eq": True}, "rented": {"eq": False}, "type": "ondemand",
                "num_gpus": {"eq": 1}, "gpu_name": {"eq": "RTX 5090"},
                "reliability2": {"gte": 0.98}, "cpu_ram": {"gte": 64000},
                "disk_space": {"gte": 250}, "disk_bw": {"gte": 1000},
                "inet_down": {"gte": 500}, "order": [["dph_total", "asc"]], "limit": 200}
        code, d = call("POST", "/bundles/", body)
        if code != 200:
            raise SystemExit(f"offers HTTP {code}: {d}")
        ids = sys.argv[2:] if len(sys.argv) > 2 else None
        for o in d.get("offers", []):
            if ids and str(o["id"]) not in ids:
                continue
            allin = o["dph_total"] + 200 * o["storage_cost"] / 730 + 116 * o["inet_down_cost"]
            print(f"{o['id']} allin=${allin:.3f}/h gpu=${o['dph_total']:.3f} ram={o['cpu_ram']/1000:.0f}GB "
                  f"disk={o['disk_space']:.0f}GB down={o['inet_down']:.0f}Mbps rel={o['reliability2']:.4f} "
                  f"ver={o.get('verification')} {o.get('geolocation')} cpu={o['cpu_cores_effective']:.0f} "
                  f"st=${o['storage_cost']:.2f}/GBmo net=${o['inet_down_cost']:.4f}/GB")
    elif cmd == "balance":
        code, d = call("GET", "/users/current/")
        print(code, d.get("credit") if isinstance(d, dict) else d)
    elif cmd == "create":
        oid = sys.argv[2]
        disk = int(sys.argv[3]) if len(sys.argv) > 3 else 200
        image = sys.argv[4] if len(sys.argv) > 4 else "vastai/comfy:v0.49.0-cuda-13.2-py312"
        code, d = call("PUT", f"/asks/{oid}/", {
            "image": image,
            "disk": disk,
            "runtype": "ssh_direct",
            "label": "wan5090-bench",
            "env": {"NVIDIA_DRIVER_CAPABILITIES": "all"},
        })
        print("create:", code, json.dumps(d)[:800])
        iid = d.get("new_contract") if isinstance(d, dict) else None
        if code == 200 and iid:
            s = load_state()
            s.update({"instance_id": iid, "offer_id": oid, "image": image, "disk": disk,
                      "created_utc": datetime.now(timezone.utc).isoformat()})
            save_state(s)
            print("instance id", iid)
    elif cmd == "show":
        iid = sys.argv[2] if len(sys.argv) > 2 else load_state().get("instance_id")
        code, d = call("GET", f"/instances/{iid}/")
        i = d.get("instances") if isinstance(d, dict) else None
        print(code, summarize(i) if isinstance(i, dict) else d)
    elif cmd == "destroy":
        iid = sys.argv[2] if len(sys.argv) > 2 else load_state().get("instance_id")
        for _ in range(12):
            code, d = call("DELETE", f"/instances/{iid}/")
            print("destroy:", code, str(d)[:300])
            time.sleep(5)
            c2, d2 = call("GET", f"/instances/{iid}/")
            i = d2.get("instances") if isinstance(d2, dict) else "?"
            if c2 == 200 and isinstance(d2, dict) and "instances" in d2 and d2["instances"] is None \
                    and not d2.get("error"):
                print("after: gone (confirmed)")
                s = load_state()
                s["destroyed_utc"] = datetime.now(timezone.utc).isoformat()
                save_state(s)
                return
        print("after: NOT CONFIRMED", c2, str(d2)[:300])
        sys.exit(1)
    elif cmd == "list":
        req = urllib.request.Request(API.replace("/v0", "/v1") + "/instances/",
                                     headers={"Authorization": "Bearer " + key()})
        with urllib.request.urlopen(req, timeout=60) as r:
            d = json.loads(r.read())
        inst = d.get("instances") or []
        print("instances:", len(inst), [summarize(i) for i in inst])
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
