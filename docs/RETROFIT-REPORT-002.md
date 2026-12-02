# REPORT-002 retrofit: what the framework could and could not express

REPORT-002 (`/home/user/projects/report-002`, Technical Report 002, revision 3) converted
into research-gate's registries. The example is `examples/report-002/`, the converter
`scripts/convert_report002.py` (re-runnable; `--check` is a byte comparison). The
publication's own number gate, `bin/check_numbers.py`, defines the blocks: each block
re-runs that gate's checks for its lines against the source data, asserts the frozen
literals the paper prints, and writes the registries that let `research_gate.cli check`
verify the same chain in-repo.

**This is a findings document, not a pass report.** It is written after every block, and
it grows; findings accumulate rather than get smoothed over.

```
python3 scripts/convert_report002.py            # writes examples/report-002
python3 scripts/convert_report002.py --check    # "check OK: N files identical"
python3 -m research_gate.cli check  examples/report-002
python3 -m research_gate.cli report examples/report-002
```

Block order (mirrors `bin/check_numbers.py`): 1 E8 measurement (lines 67-150), 2 difficulty
gate (151-199), 3 four arms (200-242), 4 token cost (243-260), 5 E5 corrections (261-297),
6 contract + integrity (298-388).

---

## Block 1 — E8 measurement (check_numbers.py lines 67-150)

**Gate state after this block:**

```
report-002 revision 3 — coverage: 272/367 verified (74%) — 272 verified, 1 unavailable,
94 review_required
no blocking defect
```

`python3 scripts/convert_report002.py --check` → `check OK: 15 files identical`.

**What was converted.** Source bytes copied into `examples/report-002/` (byte-for-byte,
`read_bytes`): the two paper revisions (`paper/REPORT-002-v3.tex`, the rendering;
`paper/REPORT-002-v1.tex`, superseded, retained so `supersedes: [1]` has a retrievable
archived file), `docs/DATASET.md`, `docs/CORRECTIONS-LOG.md`, and the four block-1 data
files (`data/e8-sbx-measure.jsonl` 24 records, `data/e8-sbx-screen.jsonl` 9,
`data/e8-sbx-sandbox-check.jsonl` 2, `data/e8-sbx-measure-task5-r4.jsonl` 12).

Reproduced from `bin/check_numbers.py` lines 67-150 (asserted at build time against the
frozen literals, and re-verified by the gate over `raw`): 12/12 vs 6/12 recovery, pooled
medians 10.5/26.0, 12 wins/0 losses/0 ties, pooled exact two-sided sign test
p = 0.00049, 6/0 discordant pairs with McNemar p = 0.03125, per-task medians/means
(9.5/9.17, 25.0/21.67, 12.0/11.00, 26.0/25.67), per-task withheld recovery 4 (67%) /
2 (33%), per-task median diffs −15.5/−13.5 with per-task p = 0.031 (6/6 wins), injected
bytes 780 B (task4 case) / 824 B (task6 case) / 0 (withheld), and the stop-reason
tallies printed in Table 1a. 62 measurements, 6 claims, 4 protocol records, 8 receipts,
15 release-pinned files.

The converter's mirrors of `signtest2(wins, n)` and `mcnemar2(b, c)` are verbatim copies
of the publication's formulas; the paired differences are built from the `(task, pair)`
keys exactly as the publication's checker does.

**Findings.**

1. **`sorted()` results cannot be subscripted in derivations.**
   `(sorted(raw.x)[5] + sorted(raw.x)[6]) / 2` → `is not permitted: subscript of a
   non-receipt value`. Only values reachable through the receipt block (`raw.a.b[i]`)
   may be subscripted. The conversion stores sorted lists in `raw` under explicit names
   (`case_steps_sorted`, …) and derives the median from those. Same class of bend as
   REPORT-001's "telemetry aggregates have no provenance shape": the sorted list is a
   recorded transform, declared in the block `note`.
2. **`and`/`or` do not return operand values in the derivation evaluator.**
   `min(x) == max(x) and min(x)` evaluates to `True`, not `780`. Homogeneity checks
   cannot be expressed as arithmetic; the conversion records the converter-asserted
   homogeneous value in `raw` (`case_inj_all`) and the derivation is a lookup.
3. **A render that spells a percentage requires a `denominator`.** `6 (67\%)` on a
   measurement with no declared n is a blocking statistics failure. The six recovery
   counts that print a percentage all carry denominators (6/6/6/6/12/12).
4. **The pooled means are not printed** (Table 1a leaves those cells blank), so they are
   not registered; the censoring rule is traced through the printed per-task means
   instead. Registering an unprinted number would add a check the paper makes no claim
   for.
5. **Review queue (non-blocking, 94 after block 1).** 78 are the claims layer's
   bit-identical-value pairs (the paper prints 12 as the pair count, the recovery count,
   the win count and the case-arm n in the same sentence — the flag is correct and the
   answer is "different quantities, same value"). 16 are statistics: test choice and
   multiplicity for the five p-values, and n adequacy for the seven percentage renders.
   These are the judgements the gate declines to make, and they stay review.

---

## Block 2 — difficulty gate (check_numbers.py lines 151-199)

**Gate state after this block:**

```
report-002 revision 3 — coverage: 406/510 verified (80%) — 406 verified, 1 unavailable,
103 review_required
no blocking defect
```

`python3 scripts/convert_report002.py --check` → `check OK: 17 files identical`.

**What was converted.** Two more source files copied: `data/e8-pilot-all.jsonl` (36
episodes, 18 pairs × {case, withheld}, pre-sandbox) and `data/e8-sbx-summary.json` —
the one file in the tree that is **regenerated, not copied** (output of
`bin/summarize_e8.py`). The converter re-runs the difficulty-gate and admissibility
computation from the raw episode files and asserts every value equals the shipped
bytes' values before converting; the receipt note says so.

Reproduced: per-fixture screen steps (26/15/23, 13/12/12, 26/26/23), medians
(23/12/26), unrecovered (1/3, 0/3, 2/3), the pilot's 18/18-both-arms / 7.5 vs 8.0 /
7-7-4 / p = 1.00, the r4 hardened variant's 6/6 vs 1/6, 4 wins/2 ties/0 losses,
p = 0.125 (non-tied convention), and the summary's admitted/excluded verdicts plus the
95-episode admissibility count. 31 measurements, 5 claims (pilot null, gate rule,
re-screen, r4 variant, admissibility count), 3 protocol records (gate, r4 separation,
pilot use), 2 receipts, 2 files. The r4 file-order assertion (pair = 0 on every record;
pair identity is the case/withheld alternation) is asserted, not assumed, exactly as
the publication's checker does.

**Findings.**

1. **A regenerated artifact needs a recomputation anchor.** The summary file is not
   evidence of itself: it is derived from five other files. The conversion treats it as
   a *claim* about those files — the receipt carries a note that the converter re-runs
   `bin/summarize_e8.py`'s difficulty section and asserts equality — and the
   admissibility count (95) is measured from it while the per-file sums are asserted
   against the raw JSONLs (47 of 95 here; the remaining 48 land in block 3 with the
   four-arm file). The gate itself can only check the summary's bytes against the
   derivation; the converter is what closes the loop to the transcripts.
2. **Task names are not derivable identifiers.** `raw["task4-stale-fixture"]` is not
   expressible in the derivation language (attribute access only); the raw block uses
   alias keys (t4/t5/t6) and the note states the mapping. Same class of bend as
   finding 1 of block 1: a declared transform, not a hole.
3. **Boolean arithmetic in derivations is a trap.** `A == B and 1` evaluates to `True`,
   not `1` (block 1, finding 2); the admitted/excluded verdicts are therefore measured
   as `len(raw.admitted)` / `len(raw.excluded)` — integers, with the identity of each
   element asserted by the converter. The paper's "two difficulty-gated fixtures /
   excluded" wording is words, not numbers, so these carry no render.
4. **Review queue (non-blocking, 103 after block 2).** 85 claims (value-identical
   pairs; e.g. the 18 that is both pilot pairs and per-arm recovery) and 18 statistics
   (test choice/multiplicity for the seven p-values, n adequacy for percentage
   renders). No protocol-level review items: every measurement is covered by a record
   or is a declared transform.

---

## Block 3 — four arms (check_numbers.py lines 200-242)

**Gate state after this block:**

```
report-002 revision 3 — coverage: 660/786 verified (84%) — 660 verified, 1 unavailable,
125 review_required
no blocking defect
```

`python3 scripts/convert_report002.py --check` → `check OK: 19 files identical`.

**What was converted.** Two more source files: `data/e8-arms-episodes.jsonl` (48
episodes, 6 pairs × 4 arms × 2 fixtures, sandboxed, seeded order) and
`data/e8-arms-summary.json` (the verbatim redacted copy of the harness's summary —
unlike `e8-sbx-summary.json` it is *copied*, not regenerated, per DATASET.md).

Reproduced: all 8 arm×task cells (recovery/median/mean, e.g. none 3/6 @ 26.0/24.8,
oracle 5/6 @ 12.5/16.0, retrieval 4/6 @ 22.5/20.3, stale 3/6 @ 22.5/20.5 on task4;
3/6, 6/6, 6/6, 1/6 on task6), the cross-check of every cell against the shipped
summary (recovery, median, 3-dp mean), retrieval lookup 12/12 vs delivery 11/12,
the zero-injection episode (task4 pair 2, recovered), 9/11 recovery excluding it,
oracle-vs-retrieval medians 13.0 vs 10.0, 8 wins / 4 losses, p = 0.39, and the
detectability threshold (a two-sided exact sign test on 12 pairs reaches p < 0.05
only at ≥ 10/12; p = 0.039 at 10/2). 61 measurements, 5 claims, 3 protocol records
(arm design + seeding, detectability/bounded statement, lookup-vs-delivery
attribution), 2 receipts, 2 files. The `stale`-arm/`mismatched`-prose rename is
recorded in the receipt note (CORRECTIONS-LOG entry 4; the data value is unchanged).

**Findings.**

1. **A cross-check receipt measures the summary, not the paper.** The 24 `e8as.*`
   cells verify `e8-arms-summary.json` against itself through derivations; their
   evidentiary weight comes from the converter's build-time assertion that the
   summary equals the recomputation from `e8-arms-episodes.jsonl`. The *printed*
   1-dp paper values are measured separately from the episode receipt (`e8a.*`).
   Two receipts, one quantity, two layers of the chain — the schema has no
   "this measurement corroborates that one" link, so the corroboration lives in the
   converter and the receipt notes.
2. **The summary stores 3-dp means, the paper prints 1-dp.** Measuring the summary
   cells at the paper's 1-dp values would have been a false failure: the summary's
   24.833 *is* the 24.8 that gets printed. The cross-check cells therefore take the
   summary's own 3-dp values (no render), and the converter asserts
   `summary.mean_steps == round(recomputed, 3)`. Precision is part of the provenance,
   not a formatting choice.
3. **Median indices are a standing hazard.** The 12-value arm medians are
   `(s[5] + s[6]) / 2`; I initially wrote the 18-value pilot indices (s[6], s[7]) and
   the gate caught it (12 ≠ 10, 16 ≠ 13). The derivation language has no `median()`
   builtin, so every median is hand-indexed — one wrong index per n, and only the
   gate's value comparison catches it. Worth a schema `median(raw.x)`.
4. **`\S` is not normalised by the gate.** The claims layer leaves `\S4.4` as literal
   text; a claim written with a `§` character does not match. The claim must repeat
   the paper's LaTeX (`\S4.4`), not its printed form. House style that the renderer
   understands but the normaliser does not is a hole the claims layer can only sidestep.
5. **Review queue (non-blocking, 125 after block 3).** 105 claims + 20 statistics;
   no protocol items.

---

## Block 4 — inference cost (check_numbers.py, \"inference cost (sec 4.6)\")

**Gate state after this block:**

```
report-002 revision 3 — coverage: 853/986 verified (87%) — 853 verified, 1 unavailable,
132 review_required
no blocking defect
```

`python3 scripts/convert_report002.py --check` → `check OK: 20 files identical`.

**What was converted.** One new source file: `data/token-usage.jsonl` (72 episodes
× per-call usage, no conversation content). The block imports and runs the
publication's own `bin/token_cost.py` (read-only); on this machine the raw session
JSONLs exist, so `compute()` took the raw-session path and asserted the export
equals the raw sums for every episode before the conversion accepted any number.

Reproduced: uncached medians 18,809 vs 66,988.5 (71.9% reduction, 3.6×), total
prompt medians 28,359 vs 198,022.5 (85.7% reduction), paired total-difference
median 178,283.5 / mean 168,870, 12/0/0 with p = 0.00049 (uncached difference
47,535 / 41,094.42, not printed), cache shares 41.6% vs 69.9%, the twelve
per-pair total ratios, output medians 815/761 vs 3,439.5/4,580, wall-clock
medians 13.75/14.0 vs 41.05/59.35 s, and the eight four-arm uncached medians
(71.5/58.8, 25.9/19.9, 58.2/18.7, 51.4/64.7 k). 51 measurements, 5 claims,
3 protocol records (usage accounting, wall-clock independence, correlated-endpoint
honesty), 1 new receipt + reuse of `r.meas` for wall clock, 1 new file.

**Findings.**

1. **The token chain anchors to an export, and the export anchors to logs outside
   the tree.** The session JSONLs are not shipped (redacted `[host]/` paths).
   The in-repo bytes are the usage export; the converter closed the loop at build
   time by running the publication's `compute()` on the machine where the logs
   exist (raw path; export == raw asserted per episode) and recording which path
   was taken in the receipt note. On a fresh clone without the logs, `compute()`
   silently falls back to the export and the assertion vanishes — the receipt
   note is then the only statement of what was and was not checked. A schema
   "evidence may be absent on this checkout, and here is the fallback" would make
   this explicit instead of machine-dependent.
2. **A printed number with no in-repo evidence.** The paper states "4,015 recorded
   usage objects … cacheWrite = 0"; the shipped export holds 1,049 calls
   (339 + 710). 4,015 is a deployment-level count (all sessions, including runs
   whose data is not in the tree) and is checked by neither `check_numbers.py` nor
   `token_cost.py`. It is not registered: registering it would require either
   fabricating an evidence path or a waiver, and the honest treatment is to leave
   it out of the gate and record it here. This is the publication's own limit,
   not the retrofit's.
3. **Rounded printing across two places.** The table prints wall clock
   "13.75 / 14.0 s"; the prose and abstract print "13.8 s". The measurement is
   13.75 (the frozen literal); the 13.8 is a rounding of the same quantity. The
   same pattern as block 1's "4 (67%)" — but here the paper itself uses two
   precisions for one number, which the render layer cannot currently express
   (one measurement, one render). Noted, not forced.
4. **The derivation language cannot express a p-value or a sign count.** No
   `median()`, no `comb()`, no list comprehensions (\"expression element
   ListComp is not permitted\"). The sign counts (12/0/0) and p = 0.00049 are
   therefore converter-asserted aggregates recorded in `raw`, with lookup
   derivations — the same declared-transform class as blocks 1-3, now standing in
   for a whole family of statistics. This is the largest single gap in the
   expression language so far.
5. **Percentage renders require the fraction form.** Registering 85.7 with
   render "85.7%" is a blocking statistics failure (no declared n); registering
   0.857 with render "85.7%" and n = 12 pairs verifies cleanly ("percentage
   matches value x 100"). The four reduction/share percentages use the fraction
   form. The n = 12 is the pair count of the section; whether 12 is adequate is
   the statistics layer's standing review question, not a conversion choice.
6. **Review queue (non-blocking, 132 after block 4).** 107 claims + 25
   statistics; no protocol items.

---

## Block 5 — E5 offline evidence + corpus/seed/run-history (check_numbers.py, "E5 corrections" + corpus/seed/run-history checks)

**Gate state after this block:**

```
report-002 revision 3 — coverage: 1065/1228 verified (87%) — 1065 verified, 1 unavailable,
162 review_required
no blocking defect
```

`python3 scripts/convert_report002.py --check` → `check OK: 25 files identical`.

**What was converted.** Five new source files: `data/backfill-metrics.json`,
`data/e5-corrected.json`, `data/residual-hits.json` (all three patterns-only,
no raw log text) and the two four-arm manifests
`data/e8-arms-corpus.json` (verbatim redacted copy) and
`data/e8-arms-run-history.json` (derived from the companion notes, as its own
`derivation` field says). Reproduced: the 180/11/47/17 corpus description with
seed 7; the v1→v2 extractor tradeoff on the 48-failure test split (label
precision 26%→74%, false match 74%→26%, hit rate 56%→73%, no-signature 20→3,
distinct signatures over 180: 21→128); the v1 defect counts (12 labels
collapsed, 106/180 unsigned, 33 KvQuantError); the residual wrong-hit account
(48/35/9, precision 26/35 = 74%, 6/2/3 breakdown); the full 5-arm × 2-split
pilot table (20 cells); and 11 retrieval-corpus cases, 8/8 seeding
verifications, 4 prior attempts (2 void-trigger aborts, 2 host-pressure
deaths), valid run 48 episodes / 0 contaminated. 62 measurements, 9 claims,
4 protocol records, 5 new receipts, 5 new files.

**Findings.**

1. **The evidence for three printed counts is a note string, not a table.**
   The publication's own checks mark 106, 33 and 12 (non-exact hits still
   correct) as "in e5 note" — they are stated in the prose `note` field of
   `e5-corrected.json` (and the figure caption for the 12), not in any tally
   that `check_numbers.py` recomputes. The converter asserts the note strings
   contain them and records them as converter-asserted aggregates, exactly the
   declared-transform class used for p-values; the note is now a load-bearing
   evidence field, which the receipt note makes explicit.
2. **Two data files carry the same residual account.** `residual-hits.json`
   (per-hit rows + tallies) and `e5-corrected.json →
   residual_normalisation_collisions` (9 wrong, 6 to a FileNotFoundError case,
   same verdict) describe the same 9 hits from the same derivation. The gate
   has no concept of "two receipts describing one fact must agree"; the
   converter asserts equality of the shared numbers at build time, which is
   the only check that exists. A cross-receipt consistency rule would be the
   honest generalisation.
3. **Scaled percents in the source data.** The extractor fractions are stored
   as fractions (0.2593) and register directly as fraction+percent renders
   (verified, n=48). The pilot table is stored already scaled (16.1) with
   `kind: pct`; the gate then cannot re-check the render against a fraction
   and issues its standing "render spells the value" review (20 items). This
   is a source-format fact, not a conversion choice: the receipt's bytes are
   scaled, so the measurement is scaled, and the review is the correct
   residual.
4. **The 12 in "12 exception labels collapsed onto it" and the 12 in "12 of
   the 21 non-exact v2 hits" are different numbers printed identically.** The
   check suite asserts only the latter (caption); the former is in the note.
   One measurement (e5x.note_12) is anchored to the caption's 12; the note's
   12 is asserted as a string. The render layer cannot express "same token,
   two quantities" — the claims disambiguate by context, which is where the
   gate's claim-pair identical-value review will (correctly) look.
5. **Review queue (non-blocking, 162 after block 5).** 110 claims + 52
   statistics; no protocol items.

---

## Block 6 — contract constants + inadmissible strings (check_numbers.py, "contract" + "inadmissible strings")

**Gate state after this block:**

```
report-002 revision 3 — coverage: 1067/1230 verified (87%) — 1067 verified, 1 unavailable,
162 review_required
no blocking defect
```

`python3 scripts/convert_report002.py --check` → `check OK: 25 files identical`.

**What was converted.** No new files: `docs/CORRECTIONS-LOG.md` already ships with
receipt `r.corrections_log` (block 1), and block 6 reuses it. Two protocol
records, both public, both with no measurements (there is no measurement for
them, by design — see findings):

- `p.contract` — the delivery contract as stated before the results: one block
  of ≤1600 bytes (UTF-8) on tool failure only; BM25 over normalised
  signature/symptom/remediation with a 50% containment floor (default);
  25-call tool budget; 300-second wall timeout; episodes capped at 26 steps
  with step counts censored at the cap.
- `p.withdrawals` — voided/withdrawn results recorded verbatim in the
  corrections log (entry 1: the first E8 run, 15-of-18/p=0.0005, voided for a
  contaminated control; entry 2: the earlier pilot table, 88.7 vs 75.8,
  withdrawn; later entries: the "equivalence" wording and p=0.688) and barred
  from the manuscript; the five barred strings — "88.7", "75.8", "15 of 18",
  "is the equivalence", "0.688" — do not appear in the paper.

Build-time asserts: all five contract constants printed in the paper; none of
the five barred strings present in the normalised paper text; each withdrawn
string recorded in the log; "arithmetic throughput" present and "upper bound
on" absent (check 89, the no-bound-claim check). Also added to block 4: the
explicit `cacheWrite == 0` assertion over all 1,049 recorded calls (check 88;
calls rows are `[input, output, cacheRead, cacheWrite]`, so cacheWrite is
index 3 — the first attempt assumed a different column order and failed,
which is how the order got fixed rather than guessed).

**Findings.**

1. **Contract constants have no data bytes.** The five constants (1600, 50,
   25, 300, 26) appear in the paper's system/method sections and in
   `check_numbers.py` literals, but in no file under `data/`. They cannot be
   measurements (a measurement needs a receipt, and there is no receipt to
   hold them) and they cannot be claims (a claim must bind at least one
   existing measurement). The only honest gate expression is a protocol record
   whose rule text carries the values — the protocol layer verifies the
   record's structure (id/rule/pre_registered_before, public) and explicitly
   states that ordering is "attested by the authors, not provable by the
   gate". The value-to-paper link is carried by build-time needle asserts.
   This is a genuine schema gap: pre-registered *parameters* (as opposed to
   pre-registered *rules about measurements*) have no first-class home.
2. **Negative checks have no schema.** "String X does not appear in the
   manuscript" (five barred strings + "upper bound on") is a whole class of
   check that the gate's layers cannot express — every layer verifies
   presence and agreement, none verifies absence. The converter asserts
   absence at build time, and `p.withdrawals` records the rule; on a fresh
   checkout where the paper text changes, only the build-time assert would
   catch a barred string reappearing. A "banned in paper" check on the
   release or corrections layer would be the direct generalisation.
3. **Records with zero measurements are legitimate and pass.** The protocol
   layer requires no measurements on a record; the coverage loop only walks
   measurements. `p.contract`/`p.withdrawals` verify structurally (2 new
   verified items, 0 new reviews). Whether a rule that governs no measurement
   is doing useful work is a scientific question the gate, by design, does
   not ask.

---

## Completion audit

Every `check()` in the publication's `bin/check_numbers.py` (94 checks) is now
accounted for:

| checks | block | treatment |
|---|---|---|
| 1–14 (pooled E8, endpoints, injection bytes) | 1 | measurements + records |
| 15–23 (screen medians) | 1 | measurements + record |
| 24–27 (pilot 18/18, medians, p=1.00) | 2 | measurements + record |
| 28–30 (round-4, p=0.125) | 1 | measurements + record |
| 31–45 (four arms: lookup, delivery, zero-injection, oracle, mismatched) | 3 | measurements + records |
| 46–47 (cross-tab present, recovered definition) | 3 | needle asserts |
| 48–50 (corpus 11, seeding 8/8, run history 4) | 5 | measurements + record |
| 51–70 (token cost: medians, signs, ratios, wall clock, outputs, 4-arm table) | 4 | measurements + records |
| 71–86 (E5: corpus, extractor, v1 defects, residual, pilot table) | 5 | measurements + records |
| 87 (revision label 3) | release layer | revision in release.json |
| 88 (cacheWrite = 0 in every call) | 4 | build-time assert (1,049 calls) |
| 89 (no bound claim on compute) | 6 | build-time assert (presence + absence) |
| 90–94 (1600 B, 50%, 25-call, 300 s, 26 steps) | 6 | protocol record + needle asserts |
| inadmissible strings (5) | 6 | build-time absence asserts + record |

**Residuals, by design, outside the gate:**

- **4,015 recorded usage objects** (paper §4.6): a deployment-level count; the
  shipped export holds 1,049 calls. No in-repo evidence exists; not
  registered (block 4, finding 2).
- **The raw session JSONLs**: absent from the tree by redaction; the usage
  export is anchored to them only on the machine where they exist (block 4,
  finding 1).
- **13.75 s vs 13.8 s**: two precisions for one wall-clock median in the
  paper itself; the measurement carries 13.75 (block 4, finding 3).
- **The renderings registry is empty**: all printed-value bindings ride on
  measurement `render` fields, which the rendering layer verifies against the
  paper text; `renderings.json` registers no table/prose binding, so the
  rendering layer reports UNAVAILABLE (1) — the standing, known state of this
  retrofit, not a defect introduced by any block.

**Final gate state (all six blocks):**

```
report-002 revision 3 — coverage: 1067/1230 verified (87%) — 1067 verified, 1 unavailable,
162 review_required
no blocking defect
```

162 review items: 110 claims (pairwise identical-value + claim-to-claim
agreement, the standing claims-layer question) and 52 statistics (test-choice
and multiplicity for p-values, n-sufficiency and scaled-percent renders).
No protocol, citation or release reviews.
