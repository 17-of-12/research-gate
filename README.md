# Research Gate

Deterministic verification of the evidence behind a research publication, whatever wrote it.

![status alpha 0.3.0](docs/badges/status-0.3.0.svg)
![licence Apache-2.0](docs/badges/licence-0.3.0.svg)
![python 3.11+](docs/badges/python-0.3.0.svg)
![dependencies none](docs/badges/dependencies-0.3.0.svg)
![network offline](docs/badges/network-0.3.0.svg)
![build deterministic](docs/badges/build-0.3.0.svg)

Research Gate reads a publication directory — a `gate.json` manifest, a set of JSON registries, and the rendered files — and mechanically checks the chain from experimental data to the printed page: every number recomputes from registered evidence, every table cell and prose number is bound to a registered measurement, every claim names the measurements behind it, every citation matches the metadata the publication registers, and the release manifest pins the tree. It reports what it checked, what it could not check, and what needs a human, and it never folds the last of those into the first. Agent-authored research is where the need is most acute — the volume of claims rises faster than the capacity to check each one — but the defects it catches are the ones every publication makes: transcription errors, misattributed citations, wrong denominators, superseded numbers still on the page.

It runs locally and offline, with no runtime dependencies beyond the standard library, and there is no language model in the verification path: an AI judgement is never a verification result.

## Why it exists

| source | recorded value | result |
|---|---|---|
| experimental data | 0.20 | correct |
| manuscript prose | 0.20 | correct |
| manuscript table | 0.10 | incorrect |
| document-wide numeric check | — | passed |
| contextual table-cell check | — | failed |

A correct number appearing somewhere in a manuscript does not establish that it appears in the right place. The same revision also shipped a bibliography entry with an invented title attached to a live, unrelated arXiv id — caught only by an external metadata fetch, invisible to the offline check, which compares the bibliography against the author's own registry. Both defects survived the existing verification scripts.

## From evidence to publication

![architecture](docs/architecture.svg)

```
          experimental data / external sources
                            |
                            v
                    +---------------+
                    |  evidence     |
                    |  registry     |
                    +---------------+
                            |
                            v
                    +---------------+
                    | measurement   |
                    |  registry     |
                    +---------------+
                            |
                            v
+---------------+   +---------------+
|  reference    |   |  claims +     |
|  registry     |-->|  bindings     |
+---------------+   +---------------+
                            |
                            v
+---------------+   +---------------+
|  protocol,    |   | deterministic |
|  corrections, |-->| verification  |
|  release      |   +---------------+
+---------------+           |
                            v
                    +---------------+
                    | manuscript,   |
                    |  tables,      |
                    |  README       |
                    +---------------+
                            |
                            v
                    +---------------+
                    | publication   |
                    |  report       |
                    +---------------+

  (no model in the pass path)
```

- **Experimental data and external sources** enter as evidence: each receipt names a file, its kind, and the sha256 its bytes must still hash to.
- The **measurement registry** stores each value with a derivation expression over the receipt's fields, as recorded in the registry.
- **Claims and bindings** join evidence to prose: every claim names the measurements behind it and the renderings that must still carry it; the reference registry supplies the citation metadata.
- **Deterministic verification** runs the declared layers over all of it; the protocol, corrections and release registries feed the checks.
- The **renderings** — manuscript, tables, README — are where the defects live: a table cell, a prose number, a bibliography line.
- The **publication report** is the multiset of the six statuses over every check, with coverage, not a boolean.

## What it checks

Layers run in this order; a publication declares which apply, and a declared layer that produces no checks reports `UNAVAILABLE`, never a pass.

| layer | what it verifies |
|---|---|
| `schema` | the registry documents match the published JSON schema |
| `provenance` | every receipt exists and its bytes hash to the recorded sha256; every number names a receipt |
| `measurements` | every value equals its derivation, evaluated over the block's `raw` fields by an AST allow-list |
| `statistics` | percentages carry a positive denominator and round from their value; intervals increase and bracket their point; declared per-seed means match |
| `claims` | every claim names at least one existing measurement, agrees with its declared context, and its text is still present in every declared rendering |
| `rendering` | every bound table cell matches the measurement's declared renderings; every numeric token in a bound prose file is registered or explicitly exempt; a binding that matches nothing, or a duplicate float label, fails |
| `references` | every `\bibitem` matches the registered citation metadata (title words, first-author surname, year, identifier form); `--online` re-fetches arXiv metadata; relevance is `REVIEW_REQUIRED` |
| `corrections` | no withdrawn value or phrase reappears in a rendering outside a corrections context |
| `protocol` | every number traces to a recorded pre-registered rule or is marked exploratory; amendments are dated; private records are `REVIEW_REQUIRED` |
| `invariants` | the number is the kind of quantity it claims to be: a fraction in [0,1], a percentage in [0,100], a rate with a positive denominator, a count that is a non-negative integer, a `bounded_by` relation that holds |
| `hygiene` | the publication's own forbid-list of patterns (internal paths, hostnames, in-flight identifiers) does not match any file it selects; a rule without a reason fails |
| `release` | the release manifest's file digests match the tree and the revision is recorded |

## Quickstart

```bash
git clone https://github.com/17-of-12/research-gate.git
cd research-gate
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
research-gate report examples/nr-001
research-gate check examples/nr-001
```

From `research-gate report examples/nr-001`, run 2026-12-01:

```
Grafting Is Not Pretraining — Negative Results NR-001, revision 2
  id nr-001 | revision 2 | layers: schema, provenance, measurements, statistics, claims, rendering, references, corrections, protocol, release

  layer          verified  failed  unbound  unavail  review  waived
  claims               20       0        0        0      64      0
  corrections           1       0        0        0       0      0
  measurements        299       0        0        0       0      0
  protocol            229       0        0        0     129      0
  provenance          310       0        0        0       0      0
  references           24       0        0        0      24      0
  rendering           129       0        0        0       0     63
  ...
  coverage: 1317/1622 verified (81%) — 1317 verified, 242 review_required, 63 waived
```

To point it at your own publication, a minimum is a manifest, one measurement bound to a receipt, and one table cell bound to that measurement:

```json
{"id": "my-paper", "revision": 1,
 "layers": ["schema", "measurements", "rendering"],
 "registries": {"measurements": "data/measurements.json",
                "renderings": "data/renderings.json",
                "receipts": "data/receipts.json",
                "release": "data/release.json"},
 "renderings": {"paper": "paper.tex"}}
```

```json
{"blocks": [{"block": "b1", "receipt": "r1", "raw": {"hits": 25, "trials": 100},
  "numbers": [{"id": "acc", "value": 0.25, "derivation": "raw.hits / raw.trials",
               "render": ["0.25"]}]}]}
```

```json
{"tables": [{"rendering": "paper", "label": "tab:main",
  "rows": [{"key": "accuracy", "cells": [{"col": 3, "metric": "acc"}]}]}]}
```

Then `research-gate check my-paper` recomputes 0.25 from the receipt, hashes it, and compares it to the cell in column 3 of `tab:main`:

```
my-paper revision 1 — coverage: 5/5 verified (100%) — 5 verified
no blocking defect
```

Change that cell to `0.35` and it exits 1 with `the cell prints '0.35', but acc = 0.25 renders '0.25'`. The derivation is an expression over the receipt's fields, not a stored copy of the answer. Walkthrough, including the release manifest and the CI wiring: [docs/INTEGRATING.md](docs/INTEGRATING.md).

## The six statuses

| status | meaning | blocks a release |
|---|---|---|
| `VERIFIED` | a deterministic check ran and agreed | no |
| `FAILED` | a deterministic check ran and the evidence or the rendering disagreed | **yes** |
| `UNBOUND` | the item exists but names no evidence to check — a claim with no measurement, a number with no derivation, a value with no receipt | **yes** |
| `UNAVAILABLE` | the evidence could not be reached, so the check could not run — distinct from `FAILED`, which ran and disagreed | no: a gate that refuses to run offline gets switched off, and the report says what it could not check |
| `REVIEW_REQUIRED` | the property needs scientific or human judgement; the gate names the item and does not decide it | no: a gate that blocks on judgement is pretending to do science |
| `WAIVED` | a documented exception; the reason is required, printed, and counted separately | no: a gate that blocked on its own documented exceptions would make the exception a dead letter |

## Conformance: what it currently says about NR-001

`examples/nr-001/` is a complete publication — manifest, registries, manuscript, README and release manifest. Figures from live runs on 2026-12-01 (the Quickstart commands, plus `mutate` and a read of the measurements and renderings registries):

| quantity | value |
|---|---:|
| measurements | 299 |
| table cells | 118 (70 bound to a measurement, 48 exempted with a reason, 3 exempted rows) |
| citations | 24 |
| claims | 20 |
| total checks | 1622 |
| verified | 1317 — 81% of the 1622 *registered checks*, which is not 81% of the publication |
| review-required | 242 |
| waived | 63 |
| failed | 0 |
| mutation detection | 10/10 applicable defects |

`check` exits 0 ("no blocking defect"); 242 items need a human and the tool says so rather than hiding them — `coverage` lists each.

**On the 81%.** It is registered-check coverage: the share of the checks the registries declare that passed. It is not a measure of how much of the publication is verified, and the two numbers are not close. A publication can register one measurement per chapter and report a high ratio over prose nobody bound; a publication can register every cell and report a lower one. The denominator is what the author chose to register, and choosing it is the part the gate cannot check. Full record, including what the example does not demonstrate: [docs/CONFORMANCE.md](docs/CONFORMANCE.md).

## Verification is not peer review

The gate does not establish that the experiment happened, that the interpretation is right, or that the result reproduces. Internal consistency is not authentication: a `VERIFIED` measurement means the printed number equals a derivation over a receipt whose bytes hash as recorded, and nothing more. Two known gaps, by name:

- **Receipt fields are copied, not re-extracted.** The derivation is evaluated over the registry's inline copy of the receipt's fields (`raw`); no layer re-parses the receipt file and compares it field-by-field, so the join between the hashed receipt and the arithmetic is an act of authorship ([docs/LIMITS.md, item 9](docs/LIMITS.md)).
- **The offline citation check compares against the author's own registry.** An invented title, invented consistently in both `references.json` and the `\bibitem`, verifies offline; `research-gate check --online` re-fetches arXiv metadata and is the check that catches invention ([docs/LIMITS.md, item 10](docs/LIMITS.md)).

## Limits

- It cannot establish that an experiment happened: a receipt manufactured, hashed and registered in one sitting is indistinguishable from a receipt of a real run ([docs/LIMITS.md, item 1](docs/LIMITS.md)).
- It cannot establish statistical validity; every question that needs a statistician is `REVIEW_REQUIRED`, which does not block ([item 2](docs/LIMITS.md)).
- A release can ship with work unverified: `UNAVAILABLE` and `REVIEW_REQUIRED` do not block, and nothing in the exit status stops a publication whose difficulty was simply marked ([item 6](docs/LIMITS.md)).
- A registry that lies consistently — receipts, derivations, renderings and claims all agreeing, the work never done — verifies perfectly; the gate assumes honest authorship with faulty transcription ([item 12](docs/LIMITS.md)).
- Coverage is measured per check, not per sentence: a small, carefully chosen set of registrations can produce a high verified ratio over a publication with many more assertions ([item 15](docs/LIMITS.md)).

## Status, roadmap, contributing, citation, licence

**Status.** Alpha, 0.1.1. The package gates a real publication end to end; the limits above are live, not aspirational.

**Roadmap.**

1. A mandatory layer set, so a publication cannot silence a check by omitting a layer.
2. Receipt-field re-extraction: re-parse each receipt file and compare it field-by-field with the registry's `raw` copy.
3. `research-gate init`: scaffold a new publication directory — manifest, empty registries, one bound measurement.
4. A non-ML conformance publication: the corpus and the example are one ML report; a second, differently shaped publication is the only test that the schema is publication-independent.
5. A published report evaluating the tool itself, measured against the criteria in [docs/LIMITS.md](docs/LIMITS.md)'s "what would change our mind".

**Contributing.** [CONTRIBUTING.md](CONTRIBUTING.md) — the ground rules: deterministic only, no model in the pass path, never raise on a data defect, and a layer that reports `VERIFIED` for something it cannot check is a bug.

**Citation.** [CITATION.cff](CITATION.cff) — cite the software; cite Negative Results NR-001 (revision 2) as well if you use the conformance example or the findings it is built from.

**Name.** This project is Research Gate, two words, independent work by 17 of 12 Research. It is not affiliated with, endorsed by or connected to ResearchGate GmbH, the academic networking site. The PyPI name `research-gate` is unclaimed as of 2026-12-01; the similarity is a reason to check before distributing under a name that reads like an existing service, not a reason the software is unclear.

**Licence.** Apache-2.0, with [NOTICE](NOTICE) recording the provenance of code extracted from the NR-001 gate (MIT).
