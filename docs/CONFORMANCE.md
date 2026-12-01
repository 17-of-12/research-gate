# NR-001 as a research-gate publication — conformance record

The published Negative Results NR-001, revision 2, converted into this package's registries
by `scripts/convert_nr001.py` (re-runnable; `--check` is a byte comparison). 22 files, 430 KB:
the manuscript and README copied byte-for-byte, the 299 measurements, 118 table-cell bindings,
24 references, 28 protocol records, 11 hashed evidence records, and `data/release.json` pinning
21 file digests (`docs/SCHEMA.md`'s example calls that file `release/manifest.json`; the gate
reads whatever `gate.json` names, and here every registry sits under `data/`).

## What it demonstrates

* **The chain, end to end.** 299 numbers recompute from their derivation over a receipt whose
  sha256 is checked (provenance 310 verified, measurements 299 verified), 118 table cells are
  bound one by one, 20 authored claims are bound to measurement ids and are still printed in the
  manuscript or README, 24 citations are matched against their bibitem metadata, and the
  release pins 21 files.
* **The six statuses are all reachable, and the distribution is the conformance result.** A
  green example would be a lie: NR-001's decision log is private (protocol), its literature pass
  never read the cited works (references), most percentages need a judgement (statistics), and
  the general schema binds one measurement per table cell, so the 48 cells that print several
  numbers or an unregistered receipt field (plus 3 rule rows and 12 README tokens) are documented
  exemptions (rendering: WAIVED).

## What it does not demonstrate

* **Not a pass.** `research-gate check examples/nr-001` exits **1**, with exactly five blocking
  results, each reproduced below. Three are NR-001's, two are this package's.
* **Not authentication.** The verified numbers are consistent with their receipts, nothing more.
  The receipts are NR-001's *published* block records: its 36 upstream `research/evidence/...`
  receipts are in a private tree and are preserved verbatim (with their recorded digests) under
  each block's `source`, not hashed (no hash is waived, and no recorded hash names bytes that are
  absent — see D10 for why the documented waiver could not be used instead).
* **Not corrections coverage.** See below: nothing NR-001 withdrew is a registered measurement.

## Coverage (recorded, checked by `tests/test_example_nr001.py`)

`research-gate report examples/nr-001`:

| status | count |
|---|---|
| `VERIFIED` | 1311 |
| `FAILED` | 5 |
| `UNAVAILABLE` | 1 |
| `REVIEW_REQUIRED` | 242 |
| `WAIVED` | 63 |

Per layer (verified / failed / unavailable / review / waived):

| layer | v | f | u | r | w | what the number is |
|---|---|---|---|---|---|---|
| schema | 6 | 2 | 0 | 0 | 0 | 2 of 8 documents disagree with `gate.schema.json` — framework, see D4/D5 |
| provenance | 310 | 0 | 0 | 0 | 0 | 11 receipts hashed + 299 numbers bound to them |
| measurements | 299 | 0 | 0 | 0 | 0 | every value equals its derivation |
| statistics | 274 | 0 | 0 | 25 | 0 | 24 percentages (n declared, judgement remains) + 1 interval |
| claims | 20 | 0 | 0 | 64 | 0 | 20 claims still printed; 64 identical-value arm pairs flagged |
| rendering | 129 | 0 | 0 | 0 | 63 | 70 cells + 59 README tokens verified; 48 cells, 3 rule rows and 12 README tokens waived |
| references | 21 | 3 | 0 | 24 | 0 | 21 metadata matches, 3 missing years, 24 relevance reviews |
| corrections | 0 | 0 | 1 | 0 | 0 | nothing to deny — see D6 |
| protocol | 229 | 0 | 0 | 129 | 0 | 28 records (all private) + 3 amendments; 198 numbers trace to a rule, 101 do not |
| release | 23 | 0 | 0 | 0 | 0 | revision + 21 file digests + 1 superseded revision |

The 242 `REVIEW_REQUIRED` break down as 129 protocol, 64 claims (identical-value arm pairs), 25
statistics, 24 references. The 64 claims reviews are the audit-view heuristic firing on NR-001's
flat id namespace: every `d026.*` number shares the stem `d026`, so different quantities that
both equal `0.0` (a control's recall, the OOD KL, the count of perfectly recalled facts) are
reported as "identical arms". That is the layer's designed behaviour, and on this publication it
is mostly noise.

## The ten defects

`research-gate mutate` cannot run as shipped (D1). The table below is produced with the corpus
loaded through a two-line `sys.modules` alias in `tests/test_example_nr001.py`, and each defect
is scored by *diffing* the mutated publication against the unmutated one — the plain CLI verdict
is not usable here because the example is already red in `references` and `schema`.

| # | defect | layer | verdict | evidence |
|---|---|---|---|---|
| 1 | `bib.invented-title` | references | DETECTED | new `FAILED engram`: "title words ['survey','things','authors','never','wrote'] do not appear in the bibitem text" |
| 2 | `bib.misattributed-primary` | references | DETECTED | new `FAILED engram`: "first-author surname 'research' does not appear in the bibitem text" |
| 3 | `table.cell-value` | rendering | DETECTED | new `FAILED manuscript:tab:addressing:…:c2`: the cell prints `10.7\%1`, the measurement renders `10.7\%` |
| 4 | `table.binding-matches-nothing` | rendering | DETECTED | new `FAILED manuscript:tab:addressing#97`: "matches no float … 5 row binding(s) would go unchecked" |
| 5 | `table.duplicate-label` | rendering | **UNDETECTED** | see D7: the mutation duplicates the first `\label{` in the file, which is `\label{sec:contract-ablation}`, a section label; only table floats are counted, so nothing fires |
| 6 | `arms.identical-controls` | claims | DETECTED | new `REVIEW_REQUIRED d026.real\|d026.permuted`: "hold bit-identical values (0.2550813008130081)" |
| 7 | `correction.withdrawn-reappears` | corrections | **NOT_APPLICABLE** | see D6: the corrections registry is empty, so the mutation has no withdrawn value to print |
| 8 | `prov.receipt-hash` | provenance | DETECTED | new `FAILED r.d026` and 42 measurements that inherit it: "recorded sha256 … but the file hashes to …" |
| 9 | `meas.derivation` | measurements | DETECTED | new `FAILED d026.real`: "value 0.272081 != raw.arms.real = 0.2550813008" |
| 10 | `stats.percentage-no-n` | statistics | DETECTED | new `FAILED d026.real`: "renders '25.5\%' … but declares no denominator" |

**8 of 9 applicable defects caught; 1 not applicable; 1 undetected (D7).**

## The five blocking results, and what each one is

`research-gate check examples/nr-001` → exit 1:

1. `FAILED references atomicng` — "the registry entry has no year to compare"
2. `FAILED references engraft` — same
3. `FAILED references lean` — "lists no author … has no year to compare"

   **This is NR-001's, not the converter's.** Three bibitems state no year (two of them no author
   either: a repository, a repository, and a tool). `references.py` requires the first-author
   surname and the year of *every* entry to appear in the bibitem text, and
   `docs/SCHEMA.md` calls both "needed for the binding". To clear these one would have to invent
   a publication year, which is exactly what `bibliography.json` refuses to do ("'year' is empty
   rather than guessed"). **The conformance result is that NR-001 is not fully conformant**: 21 of
   its 24 citations bind, 3 cannot.
4. `FAILED schema gate.json#/layers/5` — "'rendering' is not one of [... enum ...]"

   **Framework (D4).** `research_gate/layers/__init__.py` defines the `rendering` layer, `cli.py`
   offers it in `--layers`, and `research_gate/layers/rendering.py` is the layer this example
   exists to exercise — but `gate.schema.json`'s `layers.items.enum` omits it, and so does
   `docs/SCHEMA.md`. A publication cannot declare the layer it needs. Omitting it would silence
   three of the defects above (`mutate` runs only the declared layers), so the example declares it
   and reports the schema failure.
5. `FAILED schema data/measurements.json#` — `value` is an array, `$defs/measurement.value` is
   `oneOf number|string|boolean`

   **Framework (D5).** `model.Measurement.value` is `Any`, `measurements.py` says "a value may be
   a list (per-seed results, an interval)" and `statistics.py` checks list values; 26 of NR-001's
   299 values are lists (intervals and per-seed lists). The schema is behind the layers.

Everything else is clean: with the two red layers excluded,
`research-gate check examples/nr-001 --layers provenance measurements statistics claims rendering
corrections protocol release` prints "no blocking defect" and exits 0, and with only the five
subjects removed the full run has no `FAILED` or `UNBOUND` left (asserted by
`test_every_other_layer_is_clean`).

## Recorded defects, not patched

* **D1 — `mutate` cannot run.** `research_gate/mutation/defects.py:33` does
  `from .status import Status` inside the `research_gate.mutation` package. The module is
  `research_gate.status`, so `python3 -m research_gate.cli mutate examples/nr-001` dies with
  `ModuleNotFoundError: No module named 'research_gate.mutation.status'` before any defect runs.
  Fix: `from ..status import Status`. The tests install the alias in `sys.modules` and fail if the
  shim ever becomes unnecessary.
* **D4 — `rendering` missing from the schema's layer enum** (blocking result 4).
* **D5 — `measurement.value` does not admit arrays** (blocking result 5), although the layers do.
* **D6 — the corrections layer cannot express NR-001's corrections.**
  `layers/corrections.py` takes measurement ids in `withdrawn` and denies their rendered forms
  outside a correction paragraph. NR-001 withdraws (a) a whole voided matrix whose numbers were
  never registered, (b) a phrase ("h₁ is a converged reference"), (c) a revision-1 table cell whose
  measurement never changed value, and (d) two protocol amendments. None is a registered
  measurement, so `corrections` is `[]`, the layer reports `UNAVAILABLE`, and defect 7 is not
  applicable. `docs/SCHEMA.md` says `withdrawn` may hold "measurement ids, claim ids or rendered
  strings"; the layer accepts only the first. The six log entries are preserved in
  `data/corrections.json` under `entries`.
* **D7 — `table.duplicate-label` is not detected on a real manuscript.**
  `mutation/defects.py:_table_duplicate_label` duplicates the first `\label{` in the file, which in
  any house-style `article` is a section label; `rendering._duplicate_labels` counts only table
  floats. The mutation should target a float label (`\label{tab:...}`).
* **D8 — `blocks[].receipt` is documented as a default and never applied.**
  `model.load_publication` builds `Measurement.from_dict(block, num, raw)`, which reads
  `receipt` off the *number* only; the block-level receipt is ignored, so a publication that
  follows `docs/SCHEMA.md` and sets it once per block gets 299 `UNBOUND` measurements. The
  converter therefore writes the receipt on every number.
* **D10 — the receipt waiver is unusable with the schema layer declared.**
  `layers/provenance.py` documents `"sha256": null` plus a `waiver` as the WAIVED case for
  evidence whose bytes cannot be redistributed, and produces `WAIVED` for it — but
  `gate.schema.json`'s `$defs/receipt` requires a 64-hex `sha256`, so the same registry is a
  schema `FAILED` (`/receipts/11/sha256: expected string, got null`, observed). NR-001's 36
  upstream receipt paths therefore cannot be registered as receipts at all; they live under each
  block's `source` and the receipt that *is* registered is the published block record.
* **D9 — a percentage has no denominator anywhere in NR-001.** 24 of the 299 values render as
  percentages and none declares an `n`; `statistics.py` fails a percentage with no denominator.
  The converter supplies the item count each percentage is a fraction of, computed from the
  block's raw fields, cross-checked to be a count (`value × n` is an integer, to 1e-5 relative),
  and written beside the value in `denominator_basis`. Two are caveated: `donor.head_spread` is a
  relative spread across 8 heads (a dimension count, not a sample size) and
  `donor.provisional_wrong`'s exact count is not in its block.

## Reproduce

```sh
python3 scripts/convert_nr001.py --check     # clean: "22 files up to date", exit 0
python3 -m research_gate.cli report examples/nr-001   # the tables above; exit 1
python3 -m research_gate.cli check  examples/nr-001   # exit 1, "5 blocking defect(s)"
python3 -m research_gate.cli check  examples/nr-001 \
  --layers provenance measurements statistics claims rendering corrections protocol release
                                             # exit 0: with the two red layers out, nothing is wrong
python3 -m pytest tests/test_example_nr001.py -q      # 15 passed
```

`research-gate mutate examples/nr-001` does not run (D1).

## Recorded distribution (regenerated 2026-12-01, after the framework fixes)

| status | count |
|---|---:|
| `VERIFIED` | 1317 |
| `REVIEW_REQUIRED` | 242 |
| `WAIVED` | 63 |

Total checks: **1622** — 1317/1622 verified (81%).

This block is the authority the test `test_coverage_document_records_the_same_numbers`
checks against; if the counts above and the run disagree, the document is stale.
