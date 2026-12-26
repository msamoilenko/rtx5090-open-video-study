# Update protocol

Written 2026-12-26, after seeing four Muse Video 2 clips and before looking at any MiniMax H3 clip. Every round
answers one question: **how many dollars does each model cost, and what does it give for them?** The repository
measures cost and shows the clips. It does not name a best model, and nobody rates clips any more.

**When a model earns a round.** It generates video from text, it is available today, and it is in use: among the
trending video models on Hugging Face, in the official ComfyUI templates, or a widely used paid API. Before each round,
write down the date and what was checked. Models seen and not tested go in the README's "not tested" list.

**Same for every model**
- The four prompts and three seeds in [prompts.json](../benchmarks/study-v3-2026-12-21/prompts.json): 12 clips,
  about 5 seconds each. If the API takes no seed, use the first three requests per prompt, in time order, and say so.
  A round with fewer clips says how many.
- Each model runs at the resolution and step count of its official default. The table states the differences.
- If a vendor's prompt guide asks for another format, a rewritten prompt is a second, separate set, never a
  replacement.
- No picking. Report delivered, failed, refused and unrun clips out of 12, and log every retry with its cost.

**Open models** run on one rented RTX 5090, in one session, with the same ComfyUI version and attention backend.
LTX-2.5 runs again in every round as the reference. If the host dies midway, times from two hosts are not merged.
Report time per clip and peak VRAM.

**API models:** list price with link and date, and the amount actually charged. They have no VRAM figure. That is
not a failure.

**Cost, both routes:** generation cost per delivered clip, failed attempts included. Session overhead (boot, download,
checks, rejected hosts) goes on its own line, and the total must match the bill.

**Yes/no checks** on what every prompt forbids, counted over the clips checked:

| Check | Who | Known errors |
|---|---|---|
| Another person in frame | By eye, by one named reviewer (the report says if it was an AI), on the same 10 evenly spaced frames of every clip. Doubtful frames are enlarged | Small or brief figures can be missed. Apple's person detector found 1 of 7 known cases, so it is not used |
| A cut inside the clip | ffmpeg scene score above 0.3 between two frames | Caught one artificial hard cut and gave no alert on the 43 study v3 clips. Fades were not tested |

Readable text is not checked: the night prompt asks for shop signs, and the reader that was tried missed Asian characters.

**Before spending:** read the licence or terms at the source, estimate time and cost, set a cap in dollars, and get
the owner's explicit yes for that spend. **Before publishing:** check that the terms allow showing the outputs, and
results, in every country where this repository can be read. If not, keep them local and say only that the model was
left out and why.
