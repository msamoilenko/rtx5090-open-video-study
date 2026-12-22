#!/usr/bin/env python3
"""Offer picker that applies the filters from a companion project's offer-ranking script.

Query: verified=True, rentable, not rented, RTX 5090, 1 GPU, reliability2 >= 0.99,
cpu_ram >= 32000, cpu_cores_effective >= 13, disk_bw >= 1000, inet_down >= 500,
disk_space >= disk. Local rules: skip CN geolocation, old CPUs, driver major < 580.

Usage: pick_strict.py [disk_gb] [net_gb]
"""
import json, os, re, sys, urllib.request
OLD_CPU = re.compile(r"E5-|E3-|E7-|X99|Xeon\(R\) CPU|i[3579]-[2-9]\d{3}[^\d]")


def key():
    k = os.environ.get('VAST_API_KEY')
    if k:
        return k.strip()
    p = os.path.expanduser('~/.config/vastai/vast_api_key')
    if os.path.exists(p):
        return open(p).read().strip()
    raise SystemExit('VAST_API_KEY missing')


def main():
    disk = int(sys.argv[1]) if len(sys.argv) > 1 else 120
    net_gb = float(sys.argv[2]) if len(sys.argv) > 2 else 29.0
    q = {"verified": {"eq": True}, "rentable": {"eq": True}, "rented": {"eq": False},
         "gpu_name": {"eq": "RTX 5090"}, "num_gpus": {"eq": 1},
         "gpu_max_power": {"gte": 575},
         "reliability2": {"gte": 0.99}, "cpu_ram": {"gte": 32000},
         "cpu_cores_effective": {"gte": 13}, "disk_bw": {"gte": 1000},
         "inet_down": {"gte": 500}, "disk_space": {"gte": disk},
         "type": "ondemand", "limit": 200, "order": [["dph_total", "asc"]]}
    req = urllib.request.Request('https://console.vast.ai/api/v0/bundles/',
                                 data=json.dumps(q).encode(),
                                 headers={'Authorization': 'Bearer ' + key(),
                                          'Content-Type': 'application/json'})
    offers = json.loads(urllib.request.urlopen(req, timeout=60).read())['offers']
    rows = []
    for o in offers:
        if (o.get('geolocation') or '').endswith(', CN') or OLD_CPU.search(o.get('cpu_name') or ''):
            continue
        drv_major = str(o.get('driver_version') or '').split('.')[0]
        if not drv_major.isdigit() or int(drv_major) < 580:
            continue
        hourly = o['dph_total'] + disk * o['storage_cost'] / 730
        net = net_gb * o.get('inet_down_cost', 0)
        rows.append((hourly * 0.55 + net, o, hourly, net))
    rows.sort(key=lambda x: x[0])
    print(f"strict offers: {len(rows)} of {len(offers)} (verified, reliability>=.99, cpu>=13, ram>=32GB, disk_bw>=1000, inet>=500, no CN, driver>=580)")
    for est, o, hourly, net in rows[:10]:
        print(f"id={o['id']} est30m=${est:.3f} hourly(disk{disk})=${hourly:.3f} net=${net:.3f} "
              f"{o.get('geolocation')} rel={o['reliability2']:.4f} ram={o['cpu_ram']/1000:.0f}GB "
              f"down={o['inet_down']:.0f} bw={o['disk_bw']:.0f} cpu={o['cpu_cores_effective']:.0f} "
              f"ver={o.get('verification')} drv={o['driver_version']}")


if __name__ == '__main__':
    main()
