#!/usr/bin/env python3
"""Build a leak-proof blind evaluation pack and compute cost-per-usable-take.

Subcommands:
  prepare <study_dir> [--reuse-key]
                        Normalize clips to 1280x704 CBR 8 Mbps, strip audio & metadata,
                        measure LTX-2.5 integrated LUFS (`ebur128`), emit shuffled
                        UUID/index clips + browser rater `blind_eval/review.html` +
                        sealed key `blind_eval/.sealed_key.json`. Pass `--reuse-key`
                        to reconstruct the exact committed blind filenames for a 2nd rater.
  score <study_dir> <scorecard.csv>
                        Unblind `scorecard.csv` against `.sealed_key.json` and print
                        per-model approval rate, regime timings, and cost per usable take.
"""
import csv
import hashlib
import json
import os
import random
import re
import subprocess
import sys
from pathlib import Path


def probe_clip(path: Path):
    out = subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", str(path)],
        text=True,
    )
    d = json.loads(out)
    fmt = d.get("format") or {}
    streams = d.get("streams") or []
    vs = next((s for s in streams if s.get("codec_type") == "video"), {})
    as_ = next((s for s in streams if s.get("codec_type") == "audio"), None)
    tags = [
        k for k in (fmt.get("tags") or {})
        if k not in ("major_brand", "minor_version", "compatible_brands", "encoder")
    ]
    return {
        "width": vs.get("width"),
        "height": vs.get("height"),
        "frames": int(vs.get("nb_frames") or 0),
        "fps": vs.get("r_frame_rate"),
        "duration": float(fmt.get("duration") or 0.0),
        "has_audio": as_ is not None,
        "audio_codec": as_.get("codec_name") if as_ else None,
        "extra_tags": tags,
        "size_bytes": path.stat().st_size,
    }


def measure_audio(path: Path):
    p1 = subprocess.run(
        ["ffmpeg", "-hide_banner", "-i", str(path), "-af", "volumedetect", "-vn", "-f", "null", "-"],
        capture_output=True,
        text=True,
    )
    mean_db = max_db = None
    for ln in p1.stderr.splitlines():
        m1 = re.search(r"mean_volume:\s*([-\d.]+)\s*dB", ln)
        m2 = re.search(r"max_volume:\s*([-\d.]+)\s*dB", ln)
        if m1:
            mean_db = float(m1.group(1))
        if m2:
            max_db = float(m2.group(1))

    p2 = subprocess.run(
        ["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-filter_complex", "ebur128=peak=true", "-f", "null", "-"],
        capture_output=True,
        text=True,
    )
    lufs_i = lra = tp = None
    m_i = re.findall(r"\bI:\s*([-\d.]+)\s*LUFS", p2.stderr)
    m_lra = re.findall(r"\bLRA:\s*([-\d.]+)\s*LU", p2.stderr)
    m_tp = re.findall(r"\bPeak:\s*([-\d.]+)\s*dBFS", p2.stderr)
    if m_i:
        lufs_i = float(m_i[-1])
    if m_lra:
        lra = float(m_lra[-1])
    if m_tp:
        tp = float(m_tp[-1])
    return {
        "mean_volume_db": mean_db,
        "max_volume_db": max_db,
        "integrated_lufs": lufs_i,
        "lra_lu": lra,
        "true_peak_dbfs": tp,
    }


def normalize_blind_clip(src: Path, dst: Path, src_info: dict):
    vf = "crop=1280:704:0:8,setsar=1" if src_info["height"] == 720 else "scale=1280:704,setsar=1"
    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-i", str(src),
        "-an", "-sn", "-dn",
        "-map_metadata", "-1",
        "-vf", vf,
        "-r", "24",
        "-frames:v", "121",
        "-c:v", "libx264",
        "-preset", "medium",
        "-pix_fmt", "yuv420p",
        "-b:v", "8M", "-minrate", "8M", "-maxrate", "8M", "-bufsize", "4M",
        "-x264-params", "nal-hrd=cbr:force-cfr=1",
        "-movflags", "+faststart",
        str(dst),
    ]
    subprocess.check_call(cmd)


HTML_TEMPLATE = """<!doctype html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<title>Avaliação Cega — RTX 5090 Open Video Study v3</title>
<style>
  body { font-family: -apple-system, BlinkMacSystemFont, sans-serif; background: #111; color: #eee; margin: 24px; }
  h1 { font-size: 20px; margin-bottom: 6px; }
  .bar { position: sticky; top: 0; background: #1b1b1b; padding: 12px 16px; border-radius: 8px; z-index: 10; display: flex; justify-content: space-between; align-items: center; border: 1px solid #333; margin-bottom: 20px; }
  button.export { background: #2ea043; color: #fff; border: 0; padding: 10px 18px; border-radius: 6px; font-weight: 600; cursor: pointer; }
  .card { background: #1a1a1a; border: 1px solid #2d2d2d; border-radius: 10px; padding: 16px; margin-bottom: 20px; display: grid; grid-template-columns: 640px 1fr; gap: 20px; }
  video { width: 640px; height: 352px; background: #000; border-radius: 6px; }
  .prompt { font-size: 12px; color: #aaa; margin-bottom: 12px; line-height: 1.4; }
  .row { margin-bottom: 12px; }
  .row label { display: block; font-size: 13px; font-weight: 600; margin-bottom: 4px; }
  .opts button { margin-right: 6px; padding: 6px 12px; border-radius: 5px; border: 1px solid #444; background: #262626; color: #ddd; cursor: pointer; }
  .opts button.sel { background: #1f6feb; border-color: #388bfd; color: #fff; font-weight: 600; }
  input.note { width: 95%; padding: 6px 8px; border-radius: 5px; border: 1px solid #444; background: #111; color: #eee; }
</style>
</head>
<body>
<div class="bar">
  <div>
    <h1>Avaliação Cega — RTX 5090 Video Study v3</h1>
    <div id="prog" style="font-size:13px;color:#aaa;">Carregando...</div>
  </div>
  <button class="export" onclick="exportCSV()">Baixar SCORECARD.csv</button>
</div>
<div id="list"></div>
<script>
const ITEMS = __ITEMS_JSON__;
const state = JSON.parse(localStorage.getItem("ovb_v3_blind") || "{}");
function setVal(id, field, val) {
  state[id] = state[id] || {subject_ok: "", motion: "", camera: "", notes: ""};
  state[id][field] = val;
  localStorage.setItem("ovb_v3_blind", JSON.stringify(state));
  render();
}
function render() {
  let done = 0;
  const root = document.getElementById("list");
  root.innerHTML = "";
  ITEMS.forEach((it, idx) => {
    const s = state[it.blind_id] || {subject_ok: "", motion: "", camera: "", notes: ""};
    if (s.subject_ok !== "" && s.motion !== "" && s.camera !== "") done++;
    const div = document.createElement("div");
    div.className = "card";
    div.innerHTML = `
      <div><video src="${it.blind_file}" controls loop muted preload="metadata"></video></div>
      <div>
        <div style="font-weight:700;margin-bottom:4px;">#${idx+1} · ${it.blind_id} · Cena: ${it.scene}</div>
        <div class="prompt">${it.prompt}</div>
        <div class="row">
          <label>1. Sujeito / Contagem sem falha dura (1 pessoa, sem duplicação bizarra)</label>
          <div class="opts">
            <button class="${s.subject_ok===0?'sel':''}" onclick="setVal('${it.blind_id}','subject_ok',0)">0 = Falhou</button>
            <button class="${s.subject_ok===1?'sel':''}" onclick="setVal('${it.blind_id}','subject_ok',1)">1 = Passou</button>
          </div>
        </div>
        <div class="row">
          <label>2. Movimento, física e anatomia</label>
          <div class="opts">
            <button class="${s.motion===0?'sel':''}" onclick="setVal('${it.blind_id}','motion',0)">0 = Quebrado</button>
            <button class="${s.motion===1?'sel':''}" onclick="setVal('${it.blind_id}','motion',1)">1 = Artefato leve</button>
            <button class="${s.motion===2?'sel':''}" onclick="setVal('${it.blind_id}','motion',2)">2 = Uso comercial</button>
          </div>
        </div>
        <div class="row">
          <label>3. Enquadramento e câmera</label>
          <div class="opts">
            <button class="${s.camera===0?'sel':''}" onclick="setVal('${it.blind_id}','camera',0)">0 = Ignorou/inverteu</button>
            <button class="${s.camera===1?'sel':''}" onclick="setVal('${it.blind_id}','camera',1)">1 = Parcial</button>
            <button class="${s.camera===2?'sel':''}" onclick="setVal('${it.blind_id}','camera',2)">2 = Cumpriu</button>
          </div>
        </div>
        <div class="row">
          <label>Notas opcionais</label>
          <input class="note" value="${(s.notes||'').replace(/"/g,'&quot;')}" onchange="setVal('${it.blind_id}','notes',this.value)">
        </div>
      </div>`;
    root.appendChild(div);
  });
  document.getElementById("prog").textContent = `Avaliados: ${done} / ${ITEMS.length} clipes (todos padronizados 1280×704 CBR 8 Mbps sem áudio/metadados)`;
}
function exportCSV() {
  const rows = [["blind_id","scene","subject_ok","motion","camera","notes"]];
  ITEMS.forEach(it => {
    const s = state[it.blind_id] || {};
    rows.push([it.blind_id, it.scene, s.subject_ok ?? "", s.motion ?? "", s.camera ?? "", `"${(s.notes||"").replace(/"/g,'""')}"`]);
  });
  const blob = new Blob([rows.map(r => r.join(",")).join("\\n") + "\\n"], {type: "text/csv"});
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = "SCORECARD.csv";
  a.click();
}
render();
</script>
</body>
</html>
"""


def cmd_prepare(study_dir: Path, reuse_key: bool = False):
    prompts_cfg = json.loads((study_dir / "prompts.json").read_text(encoding="utf-8"))
    scene_prompts = {s["id"]: s["prompt"] for s in prompts_cfg["scenes"]}
    manifest_path = study_dir / "runs_manifest.json"
    runs = json.loads(manifest_path.read_text(encoding="utf-8"))

    blind_dir = study_dir / "blind_eval"
    blind_dir.mkdir(parents=True, exist_ok=True)

    rng = random.SystemRandom()
    audio_rows = []
    entries = []
    for r in runs:
        if r.get("status") != "success":
            continue
        clip_path = study_dir / "clips" / r["clip_filename"]
        if not clip_path.exists():
            continue
        info = probe_clip(clip_path)
        if info["has_audio"]:
            am = measure_audio(clip_path)
            audio_rows.append({
                "label": r["label"],
                "model": r["model"],
                "scene": r["scene"],
                "seed": r["seed"],
                **am,
            })
        entries.append((r, clip_path, info))

    # Write LTX audio CSV
    if audio_rows:
        acsv = study_dir / "ltx_audio_metrics.csv"
        with open(acsv, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(audio_rows[0].keys()), lineterminator="\n")
            w.writeheader()
            w.writerows(audio_rows)
        print(f"Wrote {acsv} ({len(audio_rows)} audio clips)")

    key_path = blind_dir / ".sealed_key.json"
    existing_by_label = {}
    if reuse_key and key_path.exists():
        old_sealed = json.loads(key_path.read_text(encoding="utf-8"))
        existing_by_label = {v["label"]: (bid, idx_pos) for idx_pos, (bid, v) in enumerate(old_sealed.items())}

    if existing_by_label:
        entries.sort(key=lambda x: existing_by_label[x[0]["label"]][1])
    else:
        # Shuffle within each scene so scenes are grouped for side-by-side mental baseline while models/seeds are blind
        rng.shuffle(entries)
        entries.sort(key=lambda x: x[0]["scene"])

    sealed = {}
    ui_items = []
    sizes = []
    for idx, (r, clip_path, info) in enumerate(entries, 1):
        if r["label"] in existing_by_label:
            blind_id = existing_by_label[r["label"]][0]
        else:
            token = hashlib.sha256(f"{idx}-{rng.getrandbits(128)}".encode()).hexdigest()[:8]
            blind_id = f"{r['scene']}_{idx:02d}_{token}"
        blind_fn = f"{blind_id}.mp4"
        dst = blind_dir / blind_fn
        normalize_blind_clip(clip_path, dst, info)
        b_info = probe_clip(dst)
        assert b_info["width"] == 1280 and b_info["height"] == 704, f"bad dims {b_info}"
        assert not b_info["has_audio"], f"audio leaked {dst}"
        assert not b_info["extra_tags"], f"tags leaked {b_info['extra_tags']}"
        sizes.append(b_info["size_bytes"])
        sealed[blind_id] = {
            "label": r["label"],
            "model": r["model"],
            "scene": r["scene"],
            "seed": r["seed"],
            "regime": r["regime"],
            "wall_sec": r["wall_sec"],
            "cost_usd": r["cost_usd"],
            "blind_size_mb": round(b_info["size_bytes"] / 1048576.0, 3),
        }
        ui_items.append({
            "blind_id": blind_id,
            "blind_file": blind_fn,
            "scene": r["scene"],
            "prompt": scene_prompts.get(r["scene"], ""),
        })

    key_path.write_text(json.dumps(sealed, indent=1) + "\n", encoding="utf-8")
    os.chmod(key_path, 0o644)

    (blind_dir / "review.html").write_text(
        HTML_TEMPLATE.replace("__ITEMS_JSON__", json.dumps(ui_items)),
        encoding="utf-8",
    )
    with open(blind_dir / "SCORECARD_TEMPLATE.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["blind_id", "scene", "subject_ok", "motion", "camera", "notes"])
        for it in ui_items:
            w.writerow([it["blind_id"], it["scene"], "", "", "", ""])

    if sizes:
        print(
            f"Prepared {len(ui_items)} blind clips in {blind_dir} | "
            f"size range: {min(sizes)/1048576:.2f}..{max(sizes)/1048576:.2f} MiB | "
            f"open {blind_dir / 'review.html'}"
        )


def cmd_score(study_dir: Path, scorecard_path: Path):
    sealed = json.loads((study_dir / "blind_eval" / ".sealed_key.json").read_text(encoding="utf-8"))
    by_model = {}
    unblinded_rows = []
    with open(scorecard_path, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            bid = row["blind_id"].strip()
            meta = sealed[bid]
            subj = int(row["subject_ok"])
            mot = int(row["motion"])
            cam = int(row["camera"])
            usable = int(subj == 1 and mot == 2)
            acceptable_cam_ok = int(subj == 1 and mot >= 1 and cam >= 1)
            rec = {
                **meta,
                "subject_ok": subj,
                "motion": mot,
                "camera": cam,
                "usable": usable,
                "acceptable_cam_ok": acceptable_cam_ok,
                "notes": row.get("notes", ""),
            }
            unblinded_rows.append(rec)
            by_model.setdefault(meta["model"], []).append(rec)

    out_csv = study_dir / "blind_scores_unblinded.csv"
    with open(out_csv, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(unblinded_rows[0].keys()), lineterminator="\n")
        w.writeheader()
        w.writerows(unblinded_rows)

    print("model | clips | usable_rate | warm_new_prompt_cost | cost_per_usable_take")
    for model, items in sorted(by_model.items()):
        n = len(items)
        u = sum(x["usable"] for x in items)
        rate = u / n if n else 0.0
        warm_p = [x["cost_usd"] for x in items if x["regime"] == "warm_new_prompt"]
        ref_cost = (sum(warm_p) / len(warm_p)) if warm_p else (sum(x["cost_usd"] for x in items) / n)
        cput = (ref_cost / rate) if rate > 0 else None
        cput_str = f"${cput:.4f}" if cput is not None else "inf (0 usable)"
        print(f"{model:20s} | {u}/{n} ({rate*100:5.1f}%) | ${ref_cost:.4f} | {cput_str}")


def main():
    sub = sys.argv[1]
    study_dir = Path(sys.argv[2]).resolve()
    if sub == "prepare":
        cmd_prepare(study_dir, reuse_key=("--reuse-key" in sys.argv[3:]))
    elif sub == "score":
        cmd_score(study_dir, Path(sys.argv[3]).resolve())
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
