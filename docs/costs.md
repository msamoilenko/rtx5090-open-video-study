# Costs — Rented RTX 5090 (Vast.ai) vs Commercial Video APIs & Subscriptions

All figures are in USD from **2026-12-21 / 2026-12-22**. Marketplace GPU rates and commercial API
plans change frequently; verify live pricing directly with each provider before budgeting.

This analysis reports three distinct cost layers side-by-side so comparisons against commercial
APIs stay symmetric:
1. **Marginal warm GPU+disk cost per generated clip** (`T_warm_prompt × hourly_rate`, relevant
   only inside a multi-hour batch session after setup/downloads are amortised);
2. **All-in session cost per generated clip** (total Vast.ai account deduction including 118 GB
   model downloads, boot, pre-flight screening, and retries);
3. **Cost per commercial-usable take** (`cost_per_clip / blind_commercial_approval_rate` from
   Study v3's 43/43 blind motion evaluation — the number that actually matters in production).

---

## 1. Complete Vast.ai expenditure ledger (60 clips across v1, v2, and v3)

| Phase / Round | Contracts | Clips | Pure GPU+disk generation | Actual Vast account spend | Notes |
|---|---:|---:|---:|---:|---|
| Exploratory v1 (`night` + `beach` + CDI fail) | 4 | 9 | US\$ 1.1401 | US\$ 2.1445 | Incl. ~147 GB downloads + US\$ 0.0062 CDI fail + US\$ 0.0464 billing tick |
| Exploratory `beach-v2` (PR, PyTorch SDPA) | 1 (`67197264`) | 8 | US\$ 0.7366 | US\$ 1.1985 | 75.5 min container life + ~116 GB downloaded |
| Study v3 pre-flight screenings + SHA-256 capture | 4 (`67310598`..`908`) | 0 | US\$ 0.0000 | US\$ 0.8717 | 3 capped hosts (400/450/500 W) rejected in ~45 s each + 122.4 GB SHA-256 manifest capture on NY host |
| **Study v3 production run (PA 575 W, SageAttention)** | **1 (`67315744`)** | **43** | **US\$ 1.5648** | **US\$ 2.2883** | **182.0 min container life (`US$ 0.64606/h`), 118.15 GB download (`17.4 min`), 43/43 clips succeeded** |
| **Grand Total** | **10 contracts** | **60 clips** | **US\$ 3.4415** | **US\$ 6.5030** | **Overall all-in: US\$ 0.108 / generated clip** (`US$ 0.053 / clip` on the clean 43-clip v3 instance) |

*Receipt reconciliation note:* `receipts/state_study_v3_67310908.json` (`net_spent_usd: 0.7206`)
and `receipts/state_study_v3_67315744.json` (`net_spent_usd: 2.2539`) query `/users/current/`
3 seconds after `DELETE /instances/{id}/`; Vast.ai settles the final ~60 s billing tick shortly
afterward (`3.5244 → 2.6527 = US$ 0.8717` before `67315744` booted, and
`2.6527 → 0.3644 = US$ 2.2883` final settled deduction on `67315744`, matching `US$ 3.1600` total
Study v3 spend).

---

## 2. Cost per clip vs Cost per Commercial-Usable Take (Study v3, `--use-sage-attention`, US\$ 0.646/h)

From Study v3's **43/43 leak-proof blind motion evaluation** ([docs/study-v3-2026-12-22.md](study-v3-2026-12-22.md)):

| Model (`--use-sage-attention`) | Warm new-prompt time | Marginal GPU+disk cost / clip | Blind Commercial-Usable (`subj=1 & mot=2`) | **Marginal GPU Cost / Usable Take** | Blind Acceptable+ (`subj=1 & mot>=1`) | Marginal GPU Cost / Acceptable+ Take |
|---|---:|---:|---:|---:|---:|---:|
| **LTX-2.5 distilled int8** (with stereo audio) | 26.3 s | **US\$ 0.0047** | **11/12 (91.7%)** | **US\$ 0.0052** | 12/12 (100.0%) | **US\$ 0.0047** |
| **Wan 2.2 A14B fp8 + Lightning 4-step** | 151.2 s | **US\$ 0.0271** | **5/12 (41.7%)** | **US\$ 0.0651** | 8/12 (66.7%) | **US\$ 0.0407** |
| **HunyuanVideo 1.5 720p fp16** | 760.0 s | **US\$ 0.1364** | **5/7 (71.4%)** | **US\$ 0.1909** | 6/7 (85.7%) | **US\$ 0.1591** |
| **Wan 2.2 TI2V-5B fp16** | 110.9 s | **US\$ 0.0199** | **0/12 (0.0%)** | **∞ (0/12)** | 4/12 (33.3%) | **US\$ 0.0597** |

- **Why "cost per generated clip" misleads without blind rating:** `Wan 2.2 TI2V-5B` costs only
  US\$ 0.020 per raw clip, yet delivered **0/12 commercial-usable clips** in motion (and cost
  US\$ 0.060 even per minor-artefact clip), whereas `LTX-2.5` cost **US\$ 0.0052 per commercial
  take** (and **~US\$ 0.03–0.05 per commercial take all-in** even if you rent a machine just to
  download LTX-2.5's ~39 GB weights and generate 20 clips).

---

## 3. Commercial API & subscription ballpark (unverified reference ranges, Dec 2026)

*Commercial pricing tiers, credit multipliers, and audio/resolution surcharges were not
billing-tested in this study. Check the linked vendor pricing pages directly before deciding.*

| Commercial option | Official pricing / plan page | Typical ballpark per 5 s / 720p clip |
|---|---|---:|
| Google Veo (Gemini API / Google AI plans) | https://ai.google.dev/gemini-api/docs/pricing · https://one.google.com/about/plans | ~US\$ 0.20 – 2.00 (fast vs full + audio tiers / monthly credit bundles) |
| Runway (API & Standard plan) | https://dev.runwayml.com/ · https://runwayml.com/pricing | ~US\$ 0.50 – 1.50 depending on model tier and credit utilisation |
| Kling AI (API / web plans) | https://klingai.com/ | ~US\$ 0.50 – 1.00 |
| OpenAI Sora (ChatGPT Plus / Pro plans) | https://openai.com/chatgpt/pricing/ | Bundled into US\$ 20 / US\$ 200 monthly subscription quotas |

## 4. Practical decision rule

```text
all_in_cost_per_usable_take = (hourly_rate × instance_hours + download_gb × net_rate)
                              / (clips_generated × usable_approval_rate)
                            + operator_setup_time_cost
```

- **Need < 15–20 clips/month, zero DevOps, 1080p+, or complex dialogue/lip-sync:** pay for a
  **US\$ 15–20 subscription or commercial API**. Setup time and 39–118 GB checkpoint downloads
  outweigh GPU savings on tiny one-off jobs.
- **Batch exploration, 30–500+ clips/session, open-weights privacy/control, or rapid pre-vis
  with native ambient audio:** **LTX-2.5 on a rented >= 575 W RTX 5090** delivered commercial-grade
  720p takes at **US\$ 0.005 marginal (and < US\$ 0.04 all-in at 25+ clips)** — roughly **15–100×
  cheaper per usable take** than US\$ 0.50–1.00 commercial API calls (which themselves also
  require retries).
- **Close-up / medium shots under Apache-2.0 licensing:** **Wan 2.2 A14B + 4-step Lightning**
  with `--use-sage-attention` delivers **US\$ 0.065 per commercial take** on portrait/hand shots,
  with zero commercial revenue-cap clauses (unlike community licences on LTX-2.x and Hunyuan).
