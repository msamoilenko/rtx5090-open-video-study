#!/usr/bin/env python3
"""Build a blind evaluation pack and score it. Blind means: file names, codec, size, audio and
metadata do not identify the model. Visual style still can, so the primary rater must be someone
who has not seen clips from these models (in v3, brightness alone separated them in 2 of 4 scenes).

Subcommands:
  prepare <study_dir> [--reuse-key]
                        Normalize clips to 1280x704 CBR 8 Mbps, strip audio & metadata,
                        measure LTX-2.5 integrated LUFS (`ebur128`), emit shuffled
                        UUID/index clips + browser rater `blind_eval/review.html`. The key goes to
                        `blind_key.json`, outside `blind_eval/`, so that folder can be handed to a
                        rater as is. An existing key is never replaced: pass `--reuse-key` to
                        rebuild the same pack.
  score <study_dir> <scorecard.csv> --rater NAME
                        Unblind a complete scorecard into `blind_scores_<NAME>.csv`. Refuses
                        missing, duplicate, unknown or out-of-range rows and existing outputs.
                        Statistics: scripts/analyze_scores.py.
"""
import argparse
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
    # What a player or `ffprobe` could show about the source; sizes and hashes are left out.
    look = [(s.get("codec_type"), *(str(s.get(k)) for k in (
        "codec_name", "profile", "level", "pix_fmt", "color_range", "color_space", "color_transfer",
        "color_primaries", "chroma_location", "time_base", "duration", "r_frame_rate", "sample_aspect_ratio")),
        str(sorted((s.get("tags") or {}).items())), str(s.get("side_data_list"))) for s in streams]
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
        "look": str((look, fmt.get("duration"), sorted((fmt.get("tags") or {}).items()))),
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
<title>Avaliação Cega — __STUDY_ID__</title>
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
    <h1>Avaliação Cega — __STUDY_ID__</h1>
    <div id="prog" style="font-size:13px;color:#aaa;">Carregando...</div>
  </div>
  <button class="export" onclick="exportCSV()">Baixar SCORECARD.csv</button>
</div>
<div id="list"></div>
<script>
const ITEMS = __ITEMS_JSON__;
const STORE = "ovb_blind___STUDY_ID__";
const state = JSON.parse(localStorage.getItem(STORE) || "{}");
function setVal(id, field, val, btn) {
  state[id] = state[id] || {subject_ok: "", motion: "", camera: "", notes: ""};
  state[id][field] = val;
  localStorage.setItem(STORE, JSON.stringify(state));
  if (btn) btn.parentElement.querySelectorAll("button").forEach(b => b.classList.toggle("sel", b === btn));
  progress();
}
function progress() {
  const done = ITEMS.filter(it => { const s = state[it.blind_id] || {}; return ["subject_ok","motion","camera"].every(f => (s[f] ?? "") !== ""); }).length;
  document.getElementById("prog").textContent = `Avaliados: ${done} / ${ITEMS.length} clipes. Assista em tela cheia e em loop. Os vídeos não têm som: ignore a linha "Sound:".`;
}
function render() {
  const root = document.getElementById("list");
  root.innerHTML = "";
  ITEMS.forEach((it, idx) => {
    const s = state[it.blind_id] || {subject_ok: "", motion: "", camera: "", notes: ""};
    const div = document.createElement("div");
    div.className = "card";
    div.innerHTML = `
      <div><video src="${it.blind_file}" controls loop muted preload="metadata"></video></div>
      <div>
        <div style="font-weight:700;margin-bottom:4px;">#${idx+1} · ${it.blind_id} · Cena: ${it.scene}</div>
        <div class="prompt">${it.prompt}</div>
        <div class="row">
          <label>1. Sujeito e contagem conforme o prompt (em close de mãos: só as mãos de uma pessoa; sem duplicação)</label>
          <div class="opts">
            <button class="${s.subject_ok===0?'sel':''}" onclick="setVal('${it.blind_id}','subject_ok',0,this)">0 = Falhou</button>
            <button class="${s.subject_ok===1?'sel':''}" onclick="setVal('${it.blind_id}','subject_ok',1,this)">1 = Passou</button>
          </div>
        </div>
        <div class="row">
          <label>2. A ação pedida acontece até o fim, com movimento, física e forma plausíveis</label>
          <div class="opts">
            <button class="${s.motion===0?'sel':''}" onclick="setVal('${it.blind_id}','motion',0,this)">0 = Quebrado, ou a ação não acontece</button>
            <button class="${s.motion===1?'sel':''}" onclick="setVal('${it.blind_id}','motion',1,this)">1 = Acontece, com artefato leve ou incompleta</button>
            <button class="${s.motion===2?'sel':''}" onclick="setVal('${it.blind_id}','motion',2,this)">2 = Completa, uso comercial</button>
          </div>
        </div>
        <div class="row">
          <label>3. Câmera conforme o prompt (se pede câmera fixa, ela fica fixa)</label>
          <div class="opts">
            <button class="${s.camera===0?'sel':''}" onclick="setVal('${it.blind_id}','camera',0,this)">0 = Ignorou/inverteu</button>
            <button class="${s.camera===1?'sel':''}" onclick="setVal('${it.blind_id}','camera',1,this)">1 = Parcial</button>
            <button class="${s.camera===2?'sel':''}" onclick="setVal('${it.blind_id}','camera',2,this)">2 = Cumpriu</button>
          </div>
        </div>
        <div class="row">
          <label>Notas opcionais</label>
          <input class="note" value="${(s.notes||'').replace(/"/g,'&quot;')}" onchange="setVal('${it.blind_id}','notes',this.value)">
        </div>
      </div>`;
    root.appendChild(div);
  });
  progress();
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


def key_file(study_dir: Path):
    legacy = study_dir / "blind_eval" / ".sealed_key.json"  # v3 published its key inside the pack
    return legacy if legacy.exists() else study_dir / "blind_key.json"


def cmd_prepare(study_dir: Path, reuse_key: bool = False):
    prompts_cfg = json.loads((study_dir / "prompts.json").read_text(encoding="utf-8"))
    scene_prompts = {s["id"]: s["prompt"] for s in prompts_cfg["scenes"]}
    manifest_path = study_dir / "runs_manifest.json"
    runs = [r for r in json.loads(manifest_path.read_text(encoding="utf-8")) if r.get("phase", "main") == "main"]
    key_path = key_file(study_dir)
    if key_path.exists() != reuse_key:
        raise SystemExit(f"{key_path} exists; pass --reuse-key to rebuild the same pack" if key_path.exists()
                         else f"--reuse-key given but {key_path} does not exist")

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

    existing_by_label = {}
    if reuse_key:
        old_sealed = json.loads(key_path.read_text(encoding="utf-8"))
        existing_by_label = {v["label"]: (bid, idx_pos) for idx_pos, (bid, v) in enumerate(old_sealed.items())}

    if reuse_key:
        if {e[0]["label"] for e in entries} != set(existing_by_label):
            raise SystemExit("Clips on disk do not match the labels in the existing key")
        entries.sort(key=lambda x: existing_by_label[x[0]["label"]][1])
    else:
        # Not grouped by scene: consecutive clips of one scene invite telling models apart by look.
        rng.shuffle(entries)

    sealed = {}
    ui_items = []
    sizes, looks = [], set()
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
        assert b_info["frames"] == 121, f"{dst}: {b_info['frames']} frames"
        sizes.append(b_info["size_bytes"])
        looks.add(b_info["look"])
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

    # 5% leaves room for the 1.7% spread that the CBR encode gave in v3.
    if len(looks) > 1 or (sizes and max(sizes) > 1.05 * min(sizes)):
        raise SystemExit(f"Blind clips are told apart by their files: {len(looks)} metadata variants, sizes {min(sizes)}..{max(sizes)}")

    key_path.write_text(json.dumps(sealed, indent=1) + "\n", encoding="utf-8")
    os.chmod(key_path, 0o600)
    digest = hashlib.sha256(key_path.read_bytes()).hexdigest()
    (study_dir / "blind_key.sha256").write_text(digest + "\n", encoding="utf-8")
    print(f"Key SHA-256 (commit blind_key.sha256 before rating starts): {digest}")

    (blind_dir / "review.html").write_text(
        HTML_TEMPLATE.replace("__ITEMS_JSON__", json.dumps(ui_items)).replace("__STUDY_ID__", prompts_cfg["study_id"]),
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


ALLOWED = {"subject_ok": {0, 1}, "motion": {0, 1, 2}, "camera": {0, 1, 2}}


def read_scorecard(path: Path, expected_ids):
    """Return {blind_id: row}; raise on anything short of one valid row per clip."""
    rows, problems = {}, []
    with open(path, encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            bid = (row.get("blind_id") or "").strip()
            if bid not in expected_ids:
                problems.append(f"unknown id {bid!r}")
                continue
            if bid in rows:
                problems.append(f"duplicate id {bid}")
            for field, allowed in ALLOWED.items():
                value = (row.get(field) or "").strip()
                if value not in {str(a) for a in allowed}:
                    problems.append(f"{bid}: {field}={value!r}")
            rows[bid] = row
    problems += [f"missing id {b}" for b in expected_ids if b not in rows]
    if problems:
        raise SystemExit(f"Scorecard rejected, {len(problems)} problem(s): " + "; ".join(problems[:8]))
    return rows


def cmd_score(study_dir: Path, scorecard_path: Path, rater: str):
    if not re.fullmatch(r"[A-Za-z0-9_-]+", rater):
        raise SystemExit("--rater must be letters, digits, _ or -")
    out_csv = study_dir / f"blind_scores_{rater}.csv"
    if out_csv.exists():
        raise SystemExit(f"{out_csv} exists; scores are never overwritten")
    sealed = json.loads(key_file(study_dir).read_text(encoding="utf-8"))
    rows = read_scorecard(scorecard_path, sealed)
    fields = ["blind_id", "label", "model", "scene", "seed", "regime", "wall_sec", "cost_usd",
              "subject_ok", "motion", "camera", "notes"]
    with open(out_csv, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, lineterminator="\n", extrasaction="ignore")
        w.writeheader()
        for bid, meta in sealed.items():
            w.writerow({**meta, **{k: (rows[bid].get(k) or "").strip() for k in (*ALLOWED, "notes")}, "blind_id": bid})
    print(f"Wrote {out_csv} ({len(rows)} clips). Next: python3 scripts/analyze_scores.py {study_dir} {out_csv}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("prepare")
    p.add_argument("study_dir", type=Path)
    p.add_argument("--reuse-key", action="store_true")
    p = sub.add_parser("score")
    p.add_argument("study_dir", type=Path)
    p.add_argument("scorecard", type=Path)
    p.add_argument("--rater", required=True)
    a = ap.parse_args()
    if a.cmd == "prepare":
        cmd_prepare(a.study_dir.resolve(), a.reuse_key)
    else:
        cmd_score(a.study_dir.resolve(), a.scorecard.resolve(), a.rater)


if __name__ == "__main__":
    main()
