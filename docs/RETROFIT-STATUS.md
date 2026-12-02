# Retrofit status: REPORT-001 and REPORT-002

State as of 2026-12-01. This file records where the retrofits got to, so a later session does
not have to guess. Nothing here is a claim about the publications that has not been checked;
each item says what was run and what it showed.

## REPORT-001: conversion drafted, findings not yet written

A draft gate exists at `tmp/retrofit-drafts/report-001/` (gitignored): `gate.json`,
`release.json`, seven registries and `scripts/build_gate.py`. It was written by an agent that
has since been aborted, and it was written **into the source publication's tree** rather than
into this repository — a violation of its brief. No tracked file in
`/home/user/projects/report-001` was modified; the ten new paths were moved here and the source
tree verified clean (`git status --porcelain` empty, five original data files byte-identical to
`HEAD`).

Run it:

```bash
cp -r --no-preserve=mode /home/user/projects/report-001 /tmp/r001
cp -r --no-preserve=mode tmp/retrofit-drafts/report-001/. /tmp/r001/
python3 -m research_gate.cli check /tmp/r001
```

Result, pasted from that run:

```
report-001 revision 5 — coverage: 954/1396 verified (68%) — 954 verified, 19 failed,
1 unavailable, 233 review_required, 189 waived
FAILED: 19 blocking defect(s)
```

1396 checks over 12 in-tree data files. The gate runs; the conversion is structurally sound
enough to produce a distribution. **The 19 failures are not yet classified**, and that
classification is the deliverable — a failure is one of three things and they are not
interchangeable:

* a defect in REPORT-001 (a published number that does not follow from its evidence);
* a defect in the conversion (the measurement was bound to the wrong field);
* missing evidence (the number's origin is not in the tree, so nothing can be recomputed).

### Three of the nineteen, triaged by hand

| gate failure | classified as | evidence |
|---|---|---|
| `readme.refs_claimed 16 != raw.bib_items 14` | **publication defect** | README.md:78 says "16 references, each verified against the arXiv API"; the manuscript's own Appendix C says "All fourteen works were verified" (paper/REPORT-001-v5.tex:880) and lists 14. One of the two is wrong, and the tree cannot make them agree. |
| `eng.tte_after_nov25_claim_max 2 != max(raw.after_25_nov_tte) 28` | **conversion defect** | the paper's sentence (paper/REPORT-001-v5.md:317) is about *calls to first task-specific read* — "21 calls in the first session; 1-2 in every dispatched session after 25 November" — and TTE is a different quantity. The measurement was bound to the wrong field. Not a finding about REPORT-001. |
| `cost.flash_out 0.8844 != round(raw.flash["out"] * 1.2 / 1e6, 4) 0.8853` (and the seven other cost rows) | **publication gap, small and real** | the published components sum exactly to the published total ($0.3555 + $0.8844 + $0.9945 = $2.2344, paper §11.1), so the arithmetic is internally consistent. They do not recompute from the frozen token registry: 0.8844 implies 737,000 output tokens, the in-tree counts give 737,750. A 0.1% disagreement is the signature of a different aggregation (per-request versus per-model totals) rather than a 750-token error, and the report never says which aggregation it used. The finding is that the components cannot be reproduced from the tree, not that they are wrong. |

Two of the first three guesses were wrong in one direction or the other, which is the argument
for triaging all nineteen before writing a word of findings.

### What the remaining sixteen look like

* `fr.cat_*`, `fr.classified`, `fr.prose` (5 rows): the paper's friction category split
  (16/8/6/5/34) against an in-tree item registry of 9/9/23/28. Either the paper classifies a
  different unit (turns vs items) or one of the two is stale. **Unclassified.**
* `fr.instruction_lag_hours 17 != 44` (1 row): the paper's "seventeen hours" against in-tree
  timestamps. **Unclassified.**
* `release supersedes:1..4` (4 rows): the release manifest names revisions 1-4 that the
  published tree cannot retrieve. This is the release layer working as designed: a correction
  that deletes what it corrects is not a correction. Whether the revisions are retrievable
  elsewhere (the draft's note says the project's frozen distribution package has 1 and 4, and
  scratch copies have 2 and 3) decides whether this is a defect or an archiving opportunity.
  **Unclassified.**
* six rows not listed above. **Unclassified.**

## REPORT-002: nothing converted

The second agent produced no artefact in either tree before it was aborted. `report-002` is
byte-identical to its last commit; the only touch was its own `bin/summarize_e8.py`, which
rewrites `data/e8-sbx-summary.json` idempotently (verified: rerunning it leaves `git status`
empty). Its own checker still passes.

## What the retrofits have already shown about the framework

Even unclassified, REPORT-001 exercises the framework in ways NR-001 does not, and the draft
conversion needed shapes the schema does not have:

* **Telemetry aggregates.** A turn count is a sum over a session log that is not in the tree.
  The draft represents it as a measurement whose derivation is arithmetic over *recorded*
  values, and says so in the block's `note`. That is honest, but it means the measurement
  verifies against the author's transcription of the log, not against the log. The schema has
  no way to say "this value's evidence is absent by design" — it says UNAVAILABLE for a whole
  layer, not for one number.
* **Costs need a price table as evidence.** Eight of the nineteen failures are cost components.
  A price is an input to a derivation that is neither a receipt field nor a measurement, and
  prices change. The schema has nowhere to put "these prices, from this source, on this date",
  so the prices end up as literals inside the derivation string, which is the least auditable
  place they could be.
* **A claim can cite a number that is not a measurement.** The TTE row is the shape: the
  binding was plausible, the quantity was wrong, and nothing in the schema forces a claim's
  quantity to be named rather than inferred from a nearby table.

None of the three is a bug to patch. They are the first entries for the evidence-extraction
milestone's requirement list, and they came from an unfinished retrofit.

## Next step

Finish REPORT-001: triage the nineteen, write `docs/RETROFIT-REPORT-001.md` with the seven
sections the brief asked for, and promote the draft from `tmp/` to `examples/report-001/` only
once the gate runs without waivers that exist to silence a failure. Then REPORT-002, informed
by what REPORT-001 taught — which is also the order that makes the second retrofit cheap.
