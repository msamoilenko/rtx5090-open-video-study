#!/usr/bin/env python3
"""Rate a blind pack with an AI model and write a scorecard like the one from review.html.

  ai_rate.py <study_dir> --rater gemini|astra|claude --out DIR [--jobs 3] [--limit N]

One clip per call, in an empty temporary directory, as `clip.mp4`: the rater sees neither file
names nor other clips. Answers are cached in DIR/<rater>/, so an interrupted run resumes.
Feed DIR/<rater>_scorecard.csv to `make_blind_pack.py score`.
"""
import argparse
import csv
import json
import random
import re
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

RUBRIC = """You are rating one AI-generated 5-second video clip for commercial use. Be strict and literal.

The clip was requested with this prompt (the clip is silent: ignore any "Sound:" line):
<<<
__PROMPT__
>>>

__INPUT__

Look for defects a client would notice in playback: feet sliding, hands or faces morphing, objects
merging, appearing or vanishing, impossible physics, duplicated subjects, frozen motion.

Score:
- subject_ok: 1 if subject and count match the prompt (in a close-up of hands: only one person's hands; no duplication), else 0.
- motion: 0 = broken, or the requested action does not happen; 1 = it happens, with a slight artefact or incomplete; 2 = the requested action completes with plausible movement, physics and shape, fit for commercial use.
- camera: 0 = ignored or reversed the camera request; 1 = partial; 2 = followed (if a fixed camera is requested, it stays fixed).

Use only the clip. Do not open any other file or search the web. Answer with one JSON object and nothing else:
{"subject_ok": 0 or 1, "motion": 0, 1 or 2, "camera": 0, 1 or 2, "notes": "main defect seen and when, or none"}"""
INPUTS = {
    "gemini": "The clip is the file clip.mp4 in the current directory. Watch all of it, and rewatch at a higher frame rate wherever hands, feet or contact between objects matter.",
    "claude": "The files sheet1.png to sheet4.png in the current directory show 31 frames of the clip in order, one every 1/6 second. Open all four. Read each sheet left to right, top to bottom, two frames per row. Judge motion by comparing consecutive frames.",
    "astra": "The attached sheets show 31 frames of the clip in order, one every 1/6 second. Read each sheet left to right, top to bottom, two frames per row. Judge motion by comparing consecutive frames.",
}
ALLOWED = {"subject_ok": {0, 1}, "motion": {0, 1, 2}, "camera": {0, 1, 2}}


def parse(text):
    """Last valid rating object in the text, or None."""
    for m in reversed(re.findall(r"\{[^{}]*\}", text)):
        try:
            d = json.loads(m)
        except ValueError:
            continue
        if all(type(d.get(k)) is int and d[k] in v for k, v in ALLOWED.items()):
            return {**{k: d[k] for k in ALLOWED}, "notes": str(d.get("notes", ""))}
    return None


def ask(rater, clip, prompt_text, timeout=600):
    prompt = RUBRIC.replace("__PROMPT__", prompt_text).replace("__INPUT__", INPUTS[rater])
    with tempfile.TemporaryDirectory() as td, tempfile.TemporaryDirectory() as logs:
        if rater == "gemini":
            (Path(td) / "clip.mp4").write_bytes(clip.read_bytes())
            log = Path(logs) / "agy.log"
            r = subprocess.run(["agy", "-p", prompt, "--model", "gemini-helium-xhigh", "--mode", "plan", "--output-format",
                                "json", "--print-timeout", f"{timeout}s", "--log-file", str(log)], cwd=td,
                               stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=timeout + 60)
            try:
                text = str(json.loads(r.stdout).get("response", ""))
            except ValueError:
                text = ""
            if 'label="Gemini Helium (XHigh)"' not in (log.read_text(errors="replace") if log.exists() else ""):
                return None, "model label not confirmed: " + r.stdout[-300:] + r.stderr[-300:]
        else:
            subprocess.run(["ffmpeg", "-v", "error", "-i", str(clip), "-vf",
                            "select='not(mod(n,4))',scale=768:-2,tile=2x4:padding=8", "-fps_mode", "passthrough",
                            f"{td}/sheet%d.png"], check=True)
            if rater == "claude":
                r = subprocess.run(["claude", "-p", prompt, "--model", "claude-sonnet-5-6", "--safe-mode", "--strict-mcp-config",
                                    "--tools", "Read", "--no-session-persistence", "--output-format", "json"], cwd=td,
                                   stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=timeout)
                try:
                    text = str(json.loads(r.stdout).get("result", ""))
                except ValueError:
                    text = ""
                return parse(text), (text or r.stdout + r.stderr)[-600:]
            images = [x for p in sorted(Path(td).glob("sheet*.png")) for x in ("-i", str(p))]
            r = subprocess.run(["codex", "exec", "--strict-config", "--ephemeral", "--sandbox", "read-only", "--skip-git-repo-check",
                                "-C", td, "-m", "gpt-6.3-astra", "-c", 'model_reasoning_effort="low"',
                                "-o", f"{logs}/out.txt", *images, "--", prompt],
                               stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=timeout)
            out = Path(logs) / "out.txt"
            text = out.read_text() if out.exists() else ""
        return parse(text), (text or r.stdout + r.stderr)[-600:]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("study_dir", type=Path)
    ap.add_argument("--rater", choices=INPUTS, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--jobs", type=int, default=3)
    ap.add_argument("--limit", type=int)
    a = ap.parse_args()
    blind = a.study_dir / "blind_eval"
    prompts = {s["id"]: s["prompt"] for s in json.loads((a.study_dir / "prompts.json").read_text())["scenes"]}
    with open(blind / "SCORECARD_TEMPLATE.csv", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    cache = a.out / a.rater
    cache.mkdir(parents=True, exist_ok=True)

    def one(row):
        dst = cache / f"{row['blind_id']}.json"
        if dst.exists():
            return True
        try:
            got, raw = ask(a.rater, blind / f"{row['blind_id']}.mp4", prompts[row["scene"]])
        except subprocess.SubprocessError as e:
            got, raw = None, type(e).__name__
        if got is None:
            print(f"FAILED {row['blind_id']}: {raw!r}", flush=True)
            return False
        dst.write_text(json.dumps(got, indent=1) + "\n", encoding="utf-8")
        return True

    todo = random.Random(0).sample(rows, len(rows))[:a.limit]
    with ThreadPoolExecutor(a.jobs) as ex:
        done = sum(ex.map(one, todo))
    print(f"{a.rater}: {done}/{len(todo)} clips rated")
    if done < len(rows):
        raise SystemExit(1)
    with open(a.out / f"{a.rater}_scorecard.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        for row in rows:
            w.writerow({**row, **json.loads((cache / f"{row['blind_id']}.json").read_text())})


if __name__ == "__main__":
    main()
