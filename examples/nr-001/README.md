# Grafting Is Not Pretraining

**Can a pretrained language model inherit the benefits of conditional memory without retraining its
backbone?**

17 of 12 Research · **Negative Results NR-001** · Revision 2 · December 2026

[**Read the paper (PDF)**](paper/REPORT-NR-001-v2.pdf) · [Manuscript source](paper/REPORT-NR-001-v2.tex) ·
[Experimental data](data/) · [Corrections and amendments](docs/CORRECTIONS-LOG.md) ·
[Citation](#citation)

---


## The series

<!-- series:begin -->
| Work | Where |
|---|---|
| REPORT-001 — environmental knowledge accumulation during a long unattended run | [REPORT-001](https://github.com/17-of-12/report-001) |
| REPORT-002 — verified operational memory, measured against a control | [REPORT-002](https://github.com/17-of-12/report-002) |
| REPORT-003 — an observational study of autonomous local coding agents | [REPORT-003](https://github.com/17-of-12/report-003) |
| NR-001 — a pre-registered negative result on conditional-memory transplants into frozen language models | this report (revision 2) |
<!-- series:end -->

## Overview

Conditional memory offers an attractive architectural proposition: move some of the work a language
model performs on local, repeated text patterns into an efficiently addressable external table, and
retrieve it instead of recomputing it.

The published gains, however, come from a table **co-trained with its backbone** under an iso-parameter,
iso-FLOPs budget — MMLU +3.0, BBH +5.0, ARC-Challenge +3.7, HumanEval +3.0, multi-query NIAH +12.8,
while a per-fact recall benchmark moves +0.2. The reasoning gain exceeding the retrieval gain is the
paper's own headline.

That invites a cheaper move: keep the frozen model, attach a table, and train only the small reader that
reads it.

**What happens if you take a pretrained memory table from one model and attach it to another?**

This report answers that question with seven pre-registered experiments on a real 26.4-billion-parameter
model. The results are mixed, and the distinction matters:

- **Constructed memory works.** A table explicitly built for the recipient reached **99.75%** mean
  held-out recall across five seeds, on 240 held-out synthetic facts under canonical prompts.
- **New information can be written without touching the backbone.** Gradient writes into the table
  reached **25.5%** and **26.8%** held-out recall across two real-fact domains, with recall surviving
  **28.7%** and **28.5%** of phrasings the write never saw.
- **Pretrained memory did not transfer factual recall.** Permuting the donor table's content gave
  essentially the same result as the real content; two parameter-matched adapters with no table at all
  did better.
- **No broad capability gain was observed.** Across **2,270** paired benchmark items in four blocks, the
  tested graft produced no statistically significant improvement over the frozen base model.

These findings support a distinction between conditional memory as a **narrow, writable recall
mechanism** and conditional memory as a **jointly trained architectural component**.

The contribution is not that a transplant failed. It is an experimental characterisation of what the
tested graft can do, where its benefit ends, and which controls are needed to tell memory content apart
from additional model capacity.

All experiments ran on a single consumer-class APU. This is independent research released for technical
scrutiny and discussion. It has not been peer reviewed.

---

## Why this matters

Two practical claims, both cheap to test and both frequently untested:

1. **If you augment a model with external memory, you need a content-destroyed control at the same
   addresses.** Without it, a memory graft that contributes nothing measurable can look like a success.
2. **If you report a memory graft, you need a parameter-matched adapter that never sees a table.** The
   reader you added is itself a trained module, and its capacity gain can exceed the table's content
   gain by an order of magnitude — here, +0.305 nats of interface capacity against +0.0257 nats of
   content.

The gap between those two numbers is the whole report in miniature.

---

## Experimental architecture

| component | configuration |
|---|---|
| Recipient | Thinking Machines Inkling 2 Mini |
| Recipient size | 26.4 B parameters, 48 layer visits |
| Donor | DeepSeek V4.1 Flash (Engram-style conditional memory) |
| Donor table | 384 M-row layer-1 table, fetched by HTTP range |
| Maximum tested donor configuration | 8 of 24 columns from one layer |
| Backbone | Frozen bf16; only the reader trains (5,909,765 parameters at the synthesis rung, 23,604,485 at the donor rung) |
| Injection site | Pre-head, readout weight 1.0, 8-position carry horizon |
| Hardware | One AMD Strix Halo APU (gfx1151) in a rootless container |
| Experiments | Seven |
| Registered measurements | 299 |

```
        frozen Inkling 2 Mini                     external memory
        ────────────────────                     ───────────────
  tokens ──► hashed n-gram ──► row indices ──► table rows
                  │                                 │
                  │                                 ▼
                  └──────────────► reader (trained) ──► Δh at site 10
                                                          │
                                                          ▼
                                                 logits at position t
```

The experiments vary **what is in the table** (real donor rows, permuted rows, zeroed rows, rows
constructed for the recipient, rows written by gradient) and **what reads it** (trained reader, frozen
reader off, parameter-matched adapters with no table), so that knowledge transfer can be separated from
the effect of adding trained parameters.

The two structural properties shown above decide much of the outcome: the deposit is a **per-position
logit bias** (nothing after site 10 mixes positions) with a reach of about **8 tokens** past the last
committed address. Both bounds follow from the design, and both are measured rather than assumed.

---

## Key findings

### A table built for the recipient works — 99.75%

240 held-out facts whose subjects appear in no training text, five seeds, table frozen during training.
Every content-sabotage arm scored **0.0000**; parameter-matched table-free adapters sat at chance
(1.33% LoRA, 1.08% FFN). Out-of-domain logits were bit-identical to base, with 0 of 512 out-of-domain
positions injecting at all.

*Caveat carried with the number:* this is a **single-canonical-prompt** measurement, with the answer
inside the carry horizon. It was never run on a paraphrase of itself, and it should not be read as a
paraphrase result.

### Facts can be written from text — 25.5% and 26.8%

Two real-fact corpora, written by gradient descent on the subject rows only, with the reader frozen:

| corpus | held-out recall | novel-frame recall | content controls | retention |
|---|---|---|---|---|
| 41 first-party host/artifact facts | 25.5% | 28.7% | 0.0000 | 1.0 |
| 32 gfx1151/ROCm kernel facts | 26.8% | 28.5% | 0.0065 | 1.0 |

Novel-frame recall means the fact was recalled in phrasings the write corpus did not contain. It works
because the address is the last subject token, so the same 8 rows are read whatever the frame — coverage
by construction, not learned semantic invariance. Beyond the 8-token horizon, recall is **0.0000**: the
transport boundary, not a knowledge boundary.

Recall is modest, and 19 of 41 facts in the first corpus never landed at all. Both are stated in the
paper.

### Donor memory did not transfer facts

On 337 base-ignorant PopQA items, the real donor table and a content-destroyed permutation of it are
statistically indistinguishable: **+0.0020**, one item in 337.

---

## Why the controls matter

This is the experiment worth reading even if you never touch conditional memory.

**Does the pretrained memory actually contribute knowledge?**
337 screened PopQA items, mean recall across three seeds:

| arm | mean recall |
|---|---|
| LoRA, no memory (parameter-matched) | 20.2% |
| FFN, no memory (parameter-matched) | 17.4% |
| **pretrained donor memory** | **15.4%** |
| permuted donor memory (content destroyed) | 15.2% |
| zeroed memory (empty rows) | 1.5% |
| frozen base model (screened) | 0.0% |

Real donor content contributed **+0.0020** (one item in 337) over permuted content. Both
parameter-matched, table-free adapters scored **higher**.

Now consider the three experiments you could have run instead:

- **Against the frozen base alone** (0.0%), the graft looks like a dramatic success: 15.4% recall from
  a table swap.
- **Against the zeroed table** (1.5%), it still looks impressive: +13.8 points, which would be read as
  content.
- **Against the permuted table** (15.2%) — the control that preserves addresses, occupancy, carry and
  row magnitudes while destroying only the content — **the effect is one item.**

The lesson generalises beyond Engram. A memory graft, a knowledge-editing intervention or an
architectural modification all add trained parameters, and the parameters alone can produce the apparent
gain. The permuted-content control and the parameter-matched adapters are what separate the two, and
both are cheaper to run than the graft.

---

## What actually failed

**Donor knowledge did not transfer at this rung.** 8 of the donor's 24 columns from one layer, at one
injection site, with one elicitation template. The negative is stated at that interface and rung, not as
a universal claim. The 24-column rung needs address-set materialisation that does not fit resident at
denominator scale and was not run.

**The graft could not condition long-form generation.** A two-stage kernel-writing pilot delivered its
facts at the consult stage (0.400 exact on ten hardware questions) and then failed to improve generated
kernels: 3/10 solved against base 5/10 and a zeroed-rows control 5/10. Inspection of the mechanism says
why: the injection was live at 20 of 7,123 generated positions (0.28%), and changed 0 of 20 probed
tokens despite a 24.0-nat deposit.

**Adding a table did not lift broad benchmarks.** MMLU-1,000, ARC-Challenge-1,172, HumanEval-73 and
Lean-25, three arms, 2,270 paired items. Composite delta **-0.0013** (p = 0.63). The graft fired at the
scored position on all 1,000/1,000 MMLU and 1,172/1,172 ARC items and moved candidate logits by up to 5.76 — so this is a
mechanism result, not a wiring failure. The only significant finding in the suite is that *random* donor
content **hurt** Lean (0/25 against base 7/25, p = 0.0156).

---

## Scope and limitations

The report states sixteen limitations. The ones that most constrain what can be concluded:

- **This is one model, one donor, one architecture, one quantisation.** bf16 weights on one gfx1151 APU;
  the production quantised stack was not used.
- **The 99.75% is single-prompt**, never measured under paraphrase.
- **Real-fact recall is modest and its domain is private.** These are first-party statements about our
  own hosts and artifacts, not public world knowledge — deliberately, because the base model already
  answers public facts. 41 and 32 facts is not a scale claim.
- **The positive is frame-generalised, not surface-invariant and not compositional.** Composition over
  written facts is unmeasured.
- **Internal, not public, pre-registration.** Decision rules were recorded before the measurements, but
  the decision log is private. A reader can check that a rule is stated and applied, not that it preceded
  the result.
- **Verification is not reproduction.** The gate proves every printed number is the registered number and
  derives from a hashed receipt. It does not let you re-run an arm: the corpora, checkpoints and
  per-item records are not published.

---

## Research integrity

Everything that went wrong is published rather than smoothed over. `docs/CORRECTIONS-LOG.md` records six
entries, including:

- **A voided matrix.** The first 8-head knowledge matrix trained three "different" arms into bit-identical
  numbers because an audit reset the row store to the real view. All 15 runs were retrained; the voided
  attempt is kept as evidence and deny-listed in the gate.
- **A transcription defect in the published table.** Revision 1 printed the zeroed arm's `fast_1` as 0.10
  where the data say 0.20. The prose and the JSON were correct; the table cell was not. Fixed, and the
  gate now binds table cells individually so this class of error fails the build.
- **Two protocol amendments** made before the affected numbers existed (ARC ran 0-shot rather than the
  pre-registered 25-shot subset; HumanEval ran a prefix of the fixture rather than all of it).

---

## Verify the published measurements

```bash
git clone https://github.com/17-of-12/report-nr-001 && cd report-nr-001
python3 bin/check_numbers.py          # the gate
python3 bin/check_numbers.py --self-test
```

The gate runs seven passes and exits non-zero on any failure:

| pass | what it establishes |
|---|---|
| 1 recompute | every number equals its derivation over the receipt's `raw` block |
| 2 render | every rendering appears in the manuscript |
| 2b registry | the registry is exactly the set of defined ids — no missing, no extra |
| 2c README | every number this page quotes is a registered one |
| 3 deny-list | no withdrawn or superseded claim appears, except in a corrections context |
| 4 table cells | every numeric table cell is bound to its metric, cell by cell |
| 5 bibliography | every citation has verified metadata; no orphan entries |

**What this establishes:** consistency between the registered measurements, their recorded derivations,
and the published manuscript — every printed number is the registered number, the registry recomputes
from `data/`, and each derives from a receipt whose digest is recorded. **What it does not establish:**
independent authentication of the underlying observations, or reproducibility. The gate cannot tell you
that a measurement was made correctly, only that it is reported consistently; and you cannot re-derive a
receipt from this repository, because the corpora, the checkpoints and the per-item records are not
redistributed.

CI runs both commands on every push (`.github/workflows/verify.yml`).

---

## Repository guide

| path | what is there |
|---|---|
| [`paper/REPORT-NR-001-v2.tex`](paper/REPORT-NR-001-v2.tex) | the manuscript (house LaTeX format) |
| [`paper/REPORT-NR-001-v2.pdf`](paper/REPORT-NR-001-v2.pdf) | the built report |
| [`data/`](data/) | every headline number with its derivation and receipt sha256; [`DATASET.md`](data/DATASET.md) explains what each block is and what is deliberately absent |
| [`bin/check_numbers.py`](bin/check_numbers.py) | the seven-pass gate |
| [`docs/CORRECTIONS-LOG.md`](docs/CORRECTIONS-LOG.md) | every correction, void and amendment |
| [`docs/SECURITY-AUDIT.md`](docs/SECURITY-AUDIT.md) | pre-publication scans and what they cannot see |
| [`docs/LITERATURE-VERIFICATION.md`](docs/LITERATURE-VERIFICATION.md) | every cited work checked against arXiv metadata |
| [`NOTICE.md`](NOTICE.md) | what this report claims and does not claim |

---

## Open research questions

- **The co-trained arm.** Does a small amount of backbone adaptation (reader plus LoRA) recover any of
  the published deltas? Not run; it is the pretraining question, and the parameter-matched controls
  suggest the interface would dominate.
- **The rung above.** 24 columns of one layer, or one column across every layer, needs address-set
  materialisation that does not fit resident.
- **Composition.** Every method in the surveyed literature acquires single-hop facts and fails two-hop.
  Whether a coverage write can be extended to bind a chain is open.
- **Load curve.** The published coverage curve falls steeply with fact count over the range the paper
  measured. Where ours turns is unmeasured; both corpora here are small by design.
- **Long-form reach.** A readout that carries a deposit beyond 8 positions would change what this
  mechanism can be used for. We did not build one.

---

## Citation

```bibtex
@techreport{austin2026grafting,
  title       = {Grafting Is Not Pretraining: A Pre-Registered Negative Result on
                 Post-Hoc Conditional-Memory Grafts},
  author      = {Austin, Shawn},
  institution = {17 of 12 Research},
  type        = {Negative Results},
  number      = {NR-001},
  year        = {2026},
  month       = {12},
  url         = {https://github.com/17-of-12/report-nr-001}
}
```

Machine-readable metadata is in [`CITATION.cff`](CITATION.cff).

## License

Code (`bin/`) is MIT — see [`LICENSE.md`](LICENSE.md). The paper, documentation and the released data
are CC BY 4.0 — see [`LICENSE-CC-BY-4.0`](LICENSE-CC-BY-4.0).

## About the numbering line

`Negative Results` is a separate numbering line from Technical Reports 001–002, which follow one
programme's roadmap. This line carries pre-registered negative and null results — the ones that close a
road rather than open one — so that a reader looking for an investigation of what did not work is not
sent through a programme's back catalogue, and vice versa.
