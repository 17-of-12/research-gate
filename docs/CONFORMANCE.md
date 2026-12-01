# NR-001 as a research-gate publication — conformance record

The published Negative Results NR-001, revision 2, converted into this package's registries by
`scripts/convert_nr001.py` (re-runnable; `--check` is a byte comparison). 22 files: the
manuscript and README copied byte for byte, the 299 measurements, 118 table-cell bindings, 24
references, 28 protocol records, 11 hashed evidence records, and `data/release.json` pinning 21
file digests.

This document is the record of the first conformance run, including the part most conformance
documents leave out: the defects it found in the framework. Those are in
[the errata](#part-2--the-frameworks-own-errata), and they are the reason this file exists in
two parts — the first states what the example demonstrates today, the second states what it
broke on the way.

Everything below is regenerated from a run, not transcribed. Reproduce with the three commands
in [Reproduce](#reproduce).

## Part 1 — what the example demonstrates

### The chain, end to end

`research-gate check examples/nr-001` exits **0** with **no blocking defect**.

| what | count | layer |
|---|---|---|
| numbers recomputed from their derivation over a receipt whose sha256 is checked | 299 | measurements + provenance |
| table cells and prose tokens bound one by one to a measurement or a documented exemption | 118 cells, 59 prose tokens | rendering |
| authored claims bound to measurement ids and still printed where they say they are | 20 | claims |
| citations matched against their bibitem metadata | 24 | references |
| protocol records and amendments | 28 records, 3 amendments | protocol |
| files pinned by digest in the release manifest | 21 | release |
| registries validated against the published JSON schema | 8 documents | schema |
| withdrawals the gate can enforce | 1 | corrections |

### The distribution is the conformance result

A fully green example would be a lie, and the run says so:

| status | count | what it is |
|---|---|---|
| `VERIFIED` | 1317 | checked, and consistent |
| `REVIEW_REQUIRED` | 242 | checkable only by a person: 129 protocol, 64 claim arm-pairs, 25 statistics, 24 citation relevance |
| `WAIVED` | 63 | 62 documented exemptions and 1 identifier-only cell, each printed with its reason |
| `FAILED` | 0 | |
| `UNBOUND` | 0 | |
| `UNAVAILABLE` | 0 | |

1317 of 1622 checks verified (81%). The 242 are not a soft failure — they are the tool declining
to rule on a question it cannot rule on, and the count is printed in every report so no reader
can quote a bare pass:

```
nr-001 revision 2 — coverage: 1317/1622 verified (81%) — 1317 verified, 242 review_required, 63 waived
```

Per layer:

| layer | verified | failed | unavailable | review | waived |
|---|---:|---:|---:|---:|---:|
| `schema` | 8 | 0 | 0 | 0 | 0 |
| `provenance` | 310 | 0 | 0 | 0 | 0 |
| `measurements` | 299 | 0 | 0 | 0 | 0 |
| `statistics` | 274 | 0 | 0 | 25 | 0 |
| `claims` | 20 | 0 | 0 | 64 | 0 |
| `rendering` | 129 | 0 | 0 | 0 | 63 |
| `references` | 24 | 0 | 0 | 24 | 0 |
| `corrections` | 1 | 0 | 0 | 0 | 0 |
| `protocol` | 229 | 0 | 0 | 129 | 0 |
| `release` | 23 | 0 | 0 | 0 | 0 |

### The ten historical defects, all detected

`research-gate mutate examples/nr-001` applies each defect to a throwaway copy and asks which
layer fired. **10/10 detected.** Every defect is one that happened, and two of them are the
reason this package exists.

| # | defect | layer | caught by |
|---|---|---|---|
| 1 | `bib.invented-title` | references | title words absent from the bibitem |
| 2 | `bib.misattributed-primary` | references | first-author surname absent from the bibitem |
| 3 | `table.cell-value` | rendering | the cell prints a value the measurement does not render |
| 4 | `table.binding-matches-nothing` | rendering | a binding matches no float, so rows go unchecked |
| 5 | `table.duplicate-label` | rendering | the label is defined twice |
| 6 | `arms.identical-controls` | claims | two control arms hold bit-identical values |
| 7 | `correction.withdrawn-reappears` | corrections | a withdrawn phrase printed as current |
| 8 | `prov.receipt-hash` | provenance | the recorded digest does not match the bytes |
| 9 | `meas.derivation` | measurements | the value no longer equals its derivation |
| 10 | `stats.percentage-no-n` | statistics | a percentage with no denominator |

Defects 5 and 7 were **not detected** when this document was first written. Both were framework
defects, both are fixed, and both fixes are in the errata below. That is the honest version of a
mutation score: it is a number that changed because the code changed.

### What it does not demonstrate

* **Not authentication.** The verified numbers are consistent with their receipts. The receipts
  are NR-001's published block records; its 36 upstream `research/evidence/...` receipts live in
  a private tree and are preserved verbatim under each block's `source`. A digest proves the
  bytes did not change; it does not prove the experiment was run.
* **Not a receipt-field join.** The registry carries its own copy of the fields a derivation
  reads, and the gate hashes the receipt file. As of this revision it does **not** re-extract
  those fields from the receipt and compare them to the copy — see LIMITS, item 9. A consistent
  edit to both would pass. Deterministic receipt-field extraction is the highest-priority
  roadmap item for exactly this reason.
* **Not citation authenticity offline.** The default run compares each bibitem against the
  author's own registry, so a consistently invented citation verifies. `check --online`
  re-fetches arXiv metadata and catches it; the offline run cannot, and the report does not
  pretend otherwise.
* **Not corrections coverage of everything NR-001 withdrew.** The layer can enforce a withdrawn
  measurement id, a retracted phrase and a withdrawn claim. It cannot check the two protocol
  amendments (they changed a plan, not a value) or the voided matrix (its numbers were never
  registered, so there is nothing to deny). Those four remain audit facts in
  `data/corrections.json`'s `entries`, and the layer's silence about them is visible: it reports
  what it checked, not "corrections: clean".

---

## Part 2 — the framework's own errata

A tool that certifies other people's publications should keep its own errata in the same
document as their results. Every entry below was found by building this example, and every one
of them is a defect in research-gate, not in NR-001.

### Wave 1 — found by the converter (2026-12-01, fixed)

| id | defect | disposition |
|---|---|---|
| D1 | `mutation/defects.py` imported `.status` where it needed `..status`, so `research-gate mutate` could not run at all | **fixed**; the test that pinned the failure now asserts the command works and detects 10/10 |
| D4 | the schema's layer enum omitted `rendering`, so a publication could not declare the layer the example exists to exercise | **fixed** |
| D5 | the schema typed `measurement.value` as scalar while the model and two layers handle lists (26 of 299 values) | **fixed** |
| D6 | corrections could express only a withdrawn measurement id, so a retracted *phrase* was inexpressible | **fixed**: `text:` and `claim:` withdrawals |
| D7 | duplicate labels were counted per float, so a label duplicated *inside* one float passed | **fixed** |
| D8 | three references are a repository, a repository and a toolchain, and the layer demanded a year and first author of all three — which would have forced a fabricated year | **fixed**: the requirement is scoped to dated kinds, and the reason is recorded in the layer |

### Wave 2 — found by adversarial review (2026-12-01, this revision)

Two independent reviews were run against the published 0.1.0 tree: one to break the gate, one to
test whether the suite would notice if the gate were broken. Between them they found thirteen
ways to pass a dishonest publication and ten deliberate cripplings of the source. The ones fixed
here:

| id | escape or defect | disposition |
|---|---|---|
| A1 | a corrupted table cell could be rebound as `exempt` with a prose reason and pass with zero blocking findings | **fixed**: an exempted numeric cell must draw its numbers from the registry (measurements or protocol rule text) or name a source |
| A2 | a claim-level waiver skipped even the presence check, so a claim deleted from the paper still counted as published | **fixed**: a waiver excuses judgement, not presence |
| A3 | a claim could assert a number its bound measurement does not support | **documented limit**: `supports` is a binding, not a proof; see LIMITS item 15 |
| A4 | the correction vocabulary matched the bare adjective "correct", so "the correct value is 0.1543" excused the withdrawn number itself | **fixed**: only `corrected`/`correction`/`corrections` |
| A5 | a LaTeX float is one paragraph, so a caption saying "Errata" excused every cell in the table | **fixed**: the excuse must be within 240 characters of the number |
| A6 | a rendering named in the manifest but touched by no binding was invisible — unlimited unregistered numbers | **fixed**: reported `UNAVAILABLE` with its token count |
| A7 | the receipt file's bytes and the registry's inline `raw` were both verified and never joined | **documented limit**, LIMITS item 9; the fix is roadmap item 2 |
| A8 | a duplicate receipt id resolved first-wins, silently, with no diagnostic | **fixed**: `FAILED`, as duplicate measurement and reference ids already were |
| A9 | a derivation that names no evidence ("`0.2550813`") verified, and `9**9**9` stalled the gate before any status existed | **fixed**: a derivation must read `raw`/`receipt`, and the exponent is bounded |
| A10 | dropping layers from the manifest made the defects need no status at all | **documented limit**: the manifest is self-declared; LIMITS item 16 |
| A12 | a `null` registry made two whole layers vanish with no row in the report | **fixed**: a scalar or null registry is a manifest error, and a declared layer that checks nothing reports `UNAVAILABLE` centrally |
| A13 | an invented title attached to a live arXiv id verified offline | **by design**, and the report says so; `--online` catches it |

And the ones about the code rather than the escapes:

| id | defect | disposition |
|---|---|---|
| T1 | **no test pinned the exit code.** Making `cmd_check` return 0 on blocking defects passed all 251 tests; the one output a CI job reads was untested | **fixed**: `tests/test_cli.py` runs the CLI as a process, across `check`, `report` and `coverage` |
| T2 | `coverage` returned 0 unconditionally, so the command the tool's own advice points at went green on a blocking defect | **fixed** |
| T3 | m4, m6 and m9 were each pinned by exactly one test; `status.Coverage` had no unit tests at all | **fixed**: `tests/test_cli.py` and the predicate tests added here |
| T4 | three tests asserted the implementation back to itself (`max(ranks) >= min(ranks)`, a docstring check, and a parametrised copy of `blocks_release`) | **fixed**: replaced with tests of the behaviour those properties produce |
| T5 | the example's exemptions included a cell whose text was "3 heads, layer 14" labelled as a head count; `14` is a layer index | **found by this framework**, in this example's own conversion: the cell is now marked `identifiers` and the report prints that class by name |
| T6 | ARCHITECTURE.md documented a `research_gate.render` module with a `--check-rendered` flag; no such module exists | **fixed**: the section now describes what ships |
| T7 | README and LIMITS claimed `--online` was "not exposed by the CLI in this revision"; it is `cli.py`'s `common()` | **fixed** |

The pattern in wave 2 is worth naming: **every escape that worked was a place where the tool
trusted a sentence.** A waiver reason, a claim's `supports`, an exemption's justification, a
correction word — each was prose that the author wrote about their own evidence, and prose was
never checked. The fixes move as much of it as possible into countable form (draw your numbers
from the registry; name the receipt field; be near the thing you excuse), and the rest is now
listed in LIMITS rather than implied to be covered.

## Reproduce

```bash
python3 -m pytest tests -q                        # the suite
python3 -m research_gate.cli check  examples/nr-001   # exit 0, no blocking defect
python3 -m research_gate.cli mutate examples/nr-001   # 10/10 applicable defects
python3 -m research_gate.cli report examples/nr-001   # the distribution above
python3 scripts/convert_nr001.py --check              # the conversion has not drifted
```

`check` exits 0 clean, 1 on a blocking defect, 2 on a manifest error. `coverage` and `report`
share that contract, because a reading command that always exits 0 is a green light nothing
earned.
