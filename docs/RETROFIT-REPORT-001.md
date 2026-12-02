# REPORT-001 retrofit: what the framework could and could not express

REPORT-001 (`17-of-12/report-001`, Technical Report 001, revision 5) converted into
research-gate's registries. The example is `examples/report-001/`, the converter
`scripts/convert_report001.py` (re-runnable; `--check` is a byte comparison).

**This is a findings document, not a pass.** `check examples/report-001` exits 1. Eighteen
checks fail, and the interesting result is not the number but the fact that the eighteen do
not share a cause. Every failure below was inspected against the source before being
classified, and two of the first three guesses I made were wrong.

```
report-001 revision 5 — coverage: 931/1370 verified (68%) — 931 verified, 18 failed,
3 unavailable, 229 review_required, 189 waived
FAILED: 18 blocking defect(s)
```

Do not read 68% as a quality score for the publication. It is the share of the checks the
conversion registered that passed; the denominator is what the conversion chose to register.

## 1. What was converted

| quantity | count |
|---|---:|
| files copied byte-for-byte from the source (`read_bytes`, never `read_text`) | 9 |
| measurements | 118 |
| table cells and prose numbers checked | 269 verified + 189 waived |
| claims | 24 |
| citations | 0 verified, 1 registry-level UNAVAILABLE (no bibliography registry exists in the source tree) |
| protocol records | 28 |
| receipts pinned by digest | 8 |
| release files pinned | 17 |
| checks run | 1370 |

Commands, run from the repo root:

```
python3 scripts/convert_report001.py            # writes examples/report-001 (18 files)
python3 scripts/convert_report001.py --check    # "up to date (18 files)"
python3 -m research_gate.cli check  examples/report-001   # exit 1, 18 failed
python3 -m research_gate.cli report examples/report-001
```

Three checks are `UNAVAILABLE` and they are the honest kind: `paper/REPORT-001-v5.pdf` is not
among the copied bytes, so the receipt for the typeset PDF and the measurement `paper.pdf_pages`
cannot be checked here. The converter verifies that receipt's digest against the source PDF, so
the omission is a limit of the example, not a hole in the gate.

## 2. Schema limitations

Each of these is a place where the schema had to be bent, not a bug. They are the requirement
list for the evidence-extraction milestone.

**Telemetry aggregates have no provenance shape.** A turn count is a sum over a session log
that is not in the tree. The conversion represents such values as measurements whose derivation
is arithmetic over *recorded* values, with the recording declared in the block's `note`. The
gate then verifies the arithmetic and says nothing about the log. The schema can express
"whole layer UNAVAILABLE"; it cannot express "this one number's evidence is absent by design,
and here is the class of evidence it is". Every count taken from `data/task-engagement.json`
and `data/friction-events.json` is in this position.

**A price is evidence and has nowhere to live.** Seven of the eighteen failures are cost
components. A per-million-token price is neither a receipt field nor a measurement, it changes
over time, and it needs a source. It ends up as a numeric literal inside the derivation string,
which is the least auditable place available: a reader can see the arithmetic but cannot
challenge the rate without editing the derivation.

**A claim's quantity is inferred from its neighbourhood.** The claim `c.tte_claim` asserts
"1-2 calls after 25 November". Nothing in the schema forces a claim to name the *quantity* it
asserts, so the natural move is to bind it to a measurement that looks adjacent. That is how
one measured failure in this retrofit turned out to be a conversion error rather than a
publication defect (section 5).

**Per-revision history is a release concern with no shape for absent archives.** The release
layer insists that a revision named in `supersedes` be retrievable, which is right. The tree
is a single squashed commit with only `v5` tagged, so four superseded revisions fail at once
and there is no way to record "these exist outside the tree, here is where, here is the
digest" short of inventing a field.

## 3. Publication-specific assumptions report-001 exposed

* **`raw.hits / raw.trials` shapes.** NR-001's derivations are ratios over two counts. REPORT-001
  has totals, maxima, sums of durations, epoch differences and category tallies. The evaluator
  handles all of them, but the *idiom* the docs teach does not, and the converter had to invent
  the vocabulary for "sum over this list" and "difference between these two instants".
* **One receipt per block.** REPORT-001's numbers come from five different frozen files, plus
  two documents, and one derivation reads two of them. Blocks map to receipts one-to-one in
  every example so far; here a block's evidence is a set.
* **Percentages with denominators.** The statistics layer expects a `denominator` field. Most
  of this report's percentages are shares of a category tally, where the denominator is a sum
  of sibling fields rather than a recorded number.
* **The rendering layer assumes floats and prose.** REPORT-001's numbers live in markdown
  tables, in LaTeX tables, and in sentences. Markdown heading numbers (`### 8.5`) are not
  measurements and have to be waived 30+ times, which is friction the layer's own docs do not
  predict.

## 4. Evidence missing or inaccessible

Counted, not estimated:

| class | count | note |
|---|---:|---|
| session transcripts (the log a turn count is a sum over) | 0 of N in tree | the reason `eng.*` measurements verify arithmetic but not provenance |
| the 6,110-turn archive the report cites | absent | cited in the gate manifest's note, retained verbatim |
| bibliography registry | absent | the references layer reports one UNAVAILABLE, correctly |
| typeset PDF | present in source, not copied | 3 UNAVAILABLE checks in the example |
| superseded revisions 1-4 | absent from the tree | archives exist outside it (`~/textest/REPORT-001-v2..v4`, and a distribution package under `~/vh.7XFS/`); v1 not located |

## 5. Failures in the publication, and failures in the conversion

The eighteen fall into four groups. Each was inspected; the inspection changed the answer twice.

**a. A real inconsistency, unresolved (1 row).** `readme.refs_claimed 16 != raw.bib_items 14`.
README.md:78 says "16 references, each verified against the arXiv API"; the manuscript's own
Appendix C says "All fourteen works were verified" (`.tex:880`) and lists fourteen. One is
wrong and the tree cannot say which. This is a publication defect: two documents in the same
release disagree about a count.

**b. Cost components that do not recompute (7 rows).** The published components sum exactly to
the published total ($0.3555 + $0.8844 + $0.9945 = $2.2344, §11.1), so the arithmetic is
internally consistent. They do not follow from the frozen token registry: $0.8844 implies
737,000 output tokens against 737,750 in the tree. A 0.1% disagreement is the signature of a
different aggregation (per-request versus per-model totals), and §11.1 never says which. The
finding is that the components cannot be reproduced from the published data, not that they are
wrong.

**c. Friction category figures that cannot be reconciled (5 rows).** The paper reports 35 items
self-classified as 16 missing tooling / 8 misleading default / 6 unclear direction / 5 prompt
defect. The in-tree registry of 69 items carries 23 unclear directions, 9 surprising defaults,
9 missing tooling, 17 unspecified and 11 single-item labels, plus a `category_norm` field that
relabels 28 of them. No partition of the registry yields 16/8/6/5. Either the paper counts a
different unit or an earlier classification, and nothing in the tree records which. Single
commit, so git cannot date the normalisation. **Unreconcilable from the published evidence** —
a contextual-integrity failure, not an arithmetic one.

**d. Release hygiene (4 rows).** `supersedes:1..4`. Correct behaviour by the release layer: a
correction that deletes what it corrects is not a correction. Not fixed here, because fixing it
means shipping four old revisions into a public repository, which is the owner's call.

**And one that looked like a fifth group and was mine.** The claim behind `eng.tte_after_nov25_claim_max`
("1-2 calls after 25 November") is about calls to first task-specific read, and the draft bound it
to a max over time-to-edit. The draft's own derivation computed 28, not the registered 2, so the
row was a conversion error, not a publication defect. The measurement could not be rebound: the
raw records TTE for *every* session after 25 November and carries no field that identifies the
*dispatched* subset, so the quantity the sentence asserts is not reconstructable from the tree.
It was therefore removed from the example, together with its claim binding and protocol entry.

That removal is a judgement call with a cost, recorded here rather than hidden: the claim now
carries two measurements, neither of which is the disputed quantity, and the conflict survives
only as prose in the gate manifest's note. The alternative — keeping the row and inventing a
`raw.dispatched_after_25_nov_tti` field so the gate could report "no such field" — would have
represented "missing evidence" honestly and is what a later revision should do.

## 6. False positives and friction

* A rendering waiver is needed for every markdown heading number (`### 8.5`), 30+ of them. The
  message is clear, but the volume is friction the docs do not warn about.
* `references` reports UNAVAILABLE for the whole layer because the source has no bibliography
  registry; the message names the registry, which is the right shape.
* The claims layer's identical-value check fired 24 times on this report, for the same reason as
  on NR-001 (a flat id namespace), and is noise at this density.
* `release` pinned 17 files rather than the source's 35, because the example does not carry the
  licence, notice, figures or the nine `docs/*.md` files. The converter regenerates the manifest
  over the example's own tree rather than inheriting digests it cannot check.

## 7. Effort

Mechanical: copying nine files and their digests, converting 118 measurements, mapping table
cells to metrics, and threading five source files into blocks. Judgement: deciding what a block
is when one number reads two files; deciding whether a category tally is a measurement or a
summary; and every one of the eighteen classifications in section 5, where the naive reading was
wrong twice out of three.

## 8. Requirements for the evidence-extraction milestone

| requirement | from |
|---|---|
| a per-number evidence class: `recorded`, `extracted`, `absent-by-design`, `absent-unexpectedly` | every `eng.*` measurement |
| prices, rates and other unit constants as first-class evidence with a source and a date, not literals in a derivation | 7 cost failures |
| a claim names the quantity it asserts, so a binding can be checked for quantity as well as for existence | the TTE conversion error |
| a block may cite several receipts, and a derivation may read more than one | cost block |
| derived denominators: a share of a category tally whose denominator is a sum of siblings | `fr.*` |
| an archive locator on a superseded revision, so "retrievable elsewhere" is representable | `supersedes:1..4` |
| a findings register as a first-class registry, so classification of a failure is data rather than prose | this whole document |
