#!/usr/bin/env python3
"""Build the final API-format prompts for the 4-model 5090 benchmark.

Input: workflows/api_video_*.json (output of ComfyUI /workflow/convert)
Output: final/*.json
"""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROMPT = (HERE / "prompt.txt").read_text().strip()
OUT = HERE / "final"
OUT.mkdir(exist_ok=True)
SEED = 42


def walk_refs(value, out):
    if isinstance(value, list):
        if len(value) == 2 and isinstance(value[0], str) and isinstance(value[1], int) and value[0]:
            out.add(value[0])
        else:
            for v in value:
                walk_refs(v, out)


def resolve_switches(d):
    """Replace ComfySwitchNode consumers with the branch selected by its PrimitiveBoolean."""
    switched = []
    for nid, node in list(d.items()):
        if node.get("class_type") != "ComfySwitchNode":
            continue
        sw = node["inputs"].get("switch")
        sw_node = d.get(sw[0]) if sw else None
        if not sw_node or sw_node.get("class_type") != "PrimitiveBoolean":
            raise SystemExit(f"switch {nid} not driven by a literal PrimitiveBoolean")
        val = sw_node["inputs"]["value"]
        chosen = "on_true" if val else "on_false"
        target = node["inputs"][chosen]
        for _, other in d.items():
            for k, v in other.get("inputs", {}).items():
                if isinstance(v, list) and len(v) == 2 and v[0] == nid:
                    other["inputs"][k] = list(target)
                    switched.append((other["class_type"], k, nid, chosen, target))
    print("  switches:", switched)
    return d


def prune(d):
    """Keep only nodes reachable from SaveVideo."""
    sinks = [k for k, v in d.items() if v.get("class_type") == "SaveVideo"]
    keep = set()
    stack = list(sinks)
    while stack:
        nid = stack.pop()
        if nid in keep or nid not in d:
            continue
        keep.add(nid)
        refs = set()
        for v in d[nid].get("inputs", {}).values():
            walk_refs(v, refs)
        stack.extend(refs - keep)
    dropped = sorted(set(d) - keep)
    print(f"  prune: keep {len(keep)} / drop {len(dropped)}: {dropped[:30]}")
    return {k: d[k] for k in d if k in keep}


def set_text(d, nodes):
    for nid in nodes:
        d[nid]["inputs"]["text"] = PROMPT
        print("  prompt ->", nid, d[nid]["class_type"])


def finalize(name, fn):
    p = HERE / "workflows" / f"api_video_{name}.json"
    d = json.loads(p.read_text())
    print("==", name, f"(nodes {len(d)})")
    fn(d)
    d = resolve_switches(d)
    d = prune(d)
    out = OUT / f"{name}.json"
    out.write_text(json.dumps(d, indent=1))
    print("  wrote", out.name, len(d), "nodes")


def wan5(d):
    set_text(d, ["6"])
    d["3"]["inputs"]["seed"] = SEED
    d["58"]["inputs"]["filename_prefix"] = "video/bench_wan5b"
    print("  5b:", d["55"]["inputs"], d["3"]["inputs"], d["57"]["inputs"]["fps"])


def wan14(d):
    set_text(d, ["128:89"])
    d["128:81"]["inputs"]["noise_seed"] = SEED
    d["128:78"]["inputs"]["noise_seed"] = 0
    d["128:74"]["inputs"]["width"] = 1280
    d["128:74"]["inputs"]["height"] = 704
    d["128:125"]["inputs"]["value"] = 24  # fps -> floor(5*24)+1 = 121 frames
    d["128:126"]["inputs"]["value"] = 5
    d["80"]["inputs"]["filename_prefix"] = "video/bench_wan14b"
    print("  14b: fps", d["128:125"]["inputs"], "len inputs", d["128:74"]["inputs"])


def hunyuan(d):
    set_text(d, ["44"])
    d["129"]["inputs"]["noise_seed"] = SEED
    d["102"]["inputs"]["filename_prefix"] = "video/bench_hunyuan"
    print("  hy:", d["124"]["inputs"], d["128"]["inputs"], d["131"]["inputs"])


def ltx(d):
    # point the CLIPTextEncode at our literal prompt instead of the if/else switch
    d["405:364"]["inputs"]["text"] = PROMPT
    # exact 720p-class latent: bypass ResolutionSelector math
    d["405:372"]["inputs"]["value"] = 1280  # width
    d["405:360"]["inputs"]["value"] = 704   # height
    d["405:338"]["inputs"]["noise_seed"] = SEED
    d["405:339"]["inputs"]["noise_seed"] = SEED
    d["75"]["inputs"]["filename_prefix"] = "video/bench_ltx25"
    print("  ltx: 372(w)=", d["405:372"]["inputs"], "360(h)=", d["405:360"]["inputs"],
          "362(sec)=", d["405:362"]["inputs"], "361(fps)=", d["405:361"]["inputs"])


if __name__ == "__main__":
    finalize("wan2_2_5B_ti2v", wan5)
    finalize("wan2_2_14B_t2v", wan14)
    finalize("hunyuan_video_1.5_720p_t2v", hunyuan)
    finalize("ltx2_5_t2v", ltx)
