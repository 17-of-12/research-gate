# research-gate

Deterministic verification of the evidence behind a research publication, built for
research an agent helped write.

> Agents may author research. Deterministic software verifies mechanically checkable
> properties of its evidence and presentation. A model's opinion is never a status.

Apache-2.0. Python 3.11 or newer. Standard library only. Offline by default.

## The problem this solves

An agent can run a legitimate experiment, keep a correct receipt, record a derivation that
recomputes exactly, and then introduce an unsupported claim while writing the work up. The
number is real. The sentence that cites it, the table cell that carries it, or the
bibliography entry beside it is not bound to anything.

The obvious check makes that worse rather than better. "Does this number appear in the
manuscript?" is satisfied whenever the right number appears *anywhere* on the page. In the
publication this package was extracted from (NR-001, revision 1), one table cell printed
`0.10` where its own data said `0.20`; the sentence under the table printed `0.20`
correctly, `0.10` was a legitimate rendering of four other cells, and the document-wide
check passed. That revision also shipped a bibliography entry with an invented title
attached to a live, unrelated arXiv id, and a primary source attributed to the report's own
authors: the gate at the time bound 299 numbers and zero citations.

Neither defect was a falsified measurement. Both were binding failures — a place in the
publication that printed something no evidence supported — and both were invisible to the
checks that existed.

## What it does

It reads a publication directory: a `gate.json` manifest, a set of JSON registries, and the
renderings (the manuscript and the README). It checks that every number has a receipt whose
bytes still hash as recorded, that every number equals its stated derivation over the
receipt's fields as the registry records them, that percentages carry their denominator,
that every claim names the measurements behind it and is still present in the renderings it
declares, that every numeric table cell and every number in a bound prose file is a
registered measurement, that every `\bibitem` matches the citation metadata the publication
registers, that no withdrawn value reappears outside a corrections paragraph, that every
number traces to a protocol record or is marked exploratory, and that the release manifest
pins the files in the tree. It does not read the research.

```
raw observation
  -> receipt        a file, its kind, and its sha256
  -> measurement    a stored value plus a derivation over the receipt fields the
                    registry records
  -> statistic      a denominator, an interval with its point, a per-seed list
  -> claim          an assertion, the measurement ids behind it, its context, the
                    renderings that must still carry it
  -> rendering      a table cell, a number in a prose file, a README line
  -> release        a manifest of hashes, a revision and a tag
```

Each arrow is a layer with its own module and its own checks: `provenance`, `measurements`,
`statistics`, `claims`, `rendering`, `references`, `corrections`, `protocol` and `release`,
behind a `schema` layer that validates the registries themselves. A publication declares
which layers apply. A layer that is declared but produces no checks reports `UNAVAILABLE`
and never a pass, and a registry the manifest names but that is not in the tree is a load
error rather than an empty check. Registries are publication-independent: nothing in the
schema knows what the research is about.

## What it refuses to do

1. **Internal consistency is not authentication.** A `VERIFIED` measurement means the
   printed number equals a derivation over a receipt whose bytes hash as recorded. It does
   not mean the experiment happened as described, that the statistics were appropriate, or
   that the claim is right.
2. **A green run is not peer review.** `check` prints the coverage line before any verdict,
   so no run ends in a verdict without the count it was computed over, and every
   `REVIEW_REQUIRED` and `UNAVAILABLE` is counted and listed rather than folded into a
   total.
3. **No model in the pass path.** Nothing in `research_gate/` imports a model, calls a
   service, or derives a status from prose. A model may propose a claim binding; the
   proposal lands in `claims.json` as data and is checked deterministically from then on.
   There is no code path in which an opinion becomes a `VERIFIED`.

## Quickstart

```bash
pip install -e .                                             # Python 3.11+, stdlib only
research-gate check    tests/fixtures/minimal-pub
research-gate report   tests/fixtures/rendering
research-gate coverage tests/fixtures/rendering
research-gate mutate   tests/fixtures/rendering
```

The transcripts below are from `python3 -m research_gate.cli <subcommand>` — the same entry
point, run from a clone without installing anything.

`check` runs every declared layer, prints what is not a pass, and exits 1 on a blocking
status:

```
  UNAVAILABLE      release      release                          release verification was not configured: gate.json declares no 'release.manifest', so no release manifest, hash or tag was checked -- this is not a pass
  REVIEW_REQUIRED  protocol     measurement:m.exploratory_delta  measurement 'm.exploratory_delta' is marked exploratory: no pre-registered rule governs it, which is legitimate for an exploratory number and must be read as such -- no confirmation of a hypothesis, no rule to have preceded it
  REVIEW_REQUIRED  references   sparsity#relevance               reference 'sparsity' records 1 supporting passage(s) for the claim that lookup memory is a sparsity axis at sec. 1 (supports: c1); whether a passage supports the claim is a reading, and a human must read the work

  minimal-001 revision 1 — coverage: 9/12 verified (75%) — 9 verified, 1 unavailable, 2 review_required
  2 item(s) need a human: `research-gate coverage` lists them
  no blocking defect
```

`report` prints per-layer counts, then the waivers, then a statement of what the report does
and does not establish:

```
Fixture: table cells and prose numbers
  id fixture-rendering | revision 1 | layers: claims, rendering, corrections

  layer          verified  failed  unbound  unavail  review  waived
  claims                0       0        0        1       0      0
  corrections           0       0        0        1       0      0
  rendering             8       0        0        0       0      2

  coverage: 8/12 verified (67%) — 8 verified, 2 unavailable, 2 waived

  waivers (documented exceptions, each counted separately)
  WAIVED           rendering    readme:2026  readme: exempt -- publication year in the revision line (...ermuted arm 15.0% of the items. Published in 2026 under CC BY 4.0....)
  WAIVED           rendering    readme:4.0   readme: exempt -- licence identifier in CC BY 4.0 (...of the items. Published in 2026 under CC BY 4.0....)

  This report establishes consistency between registered measurements, their recorded derivations and the published renderings. It does not authenticate the underlying observations, and it is not peer review.
```

`coverage` names every item that needs a human and every item that could not be checked:

```
  coverage: 8/12 verified (67%) — 8 verified, 2 unavailable, 2 waived

  UNAVAILABLE (2)
    claims       claims                                   the publication registers no claims; the layer checked nothing
    corrections  corrections                              the publication registers no corrections; nothing was withdrawn and the layer checked nothing
```

`mutate` copies the publication to a temporary directory, applies each defect in the corpus,
reruns every layer, and prints one row per defect with a verdict of `DETECTED`, `UNDETECTED`
or `NOT_APPLICABLE` (the target that defect mutates is absent from this publication). It
exits non-zero if any applicable defect went undetected. A defect that escapes is a
finding, not a pass.

Exit codes across the tool: `0` no blocking status, `1` at least one `FAILED` or `UNBOUND`,
`2` the gate could not run at all (no manifest, a malformed manifest, or a registry file the
manifest names that is not in the tree).

## Statuses

| status | meaning | blocks a release |
|---|---|---|
| `VERIFIED` | a deterministic check ran and agreed | no |
| `FAILED` | a deterministic check ran and the evidence or the rendering disagreed | **yes** |
| `UNBOUND` | the thing exists but names no evidence to check — a claim with no measurement, a number with no derivation, a value with no receipt | **yes** |
| `UNAVAILABLE` | the evidence could not be reached, so the check could not run; distinct from `FAILED`, which ran and disagreed | no |
| `REVIEW_REQUIRED` | the property needs scientific or human judgement; the gate names the item and does not decide it | no |
| `WAIVED` | a documented exception; the reason is required, printed, and counted separately | no |

Only `FAILED` and `UNBOUND` block. `UNAVAILABLE` does not, because a gate that refuses to
run offline gets switched off; `REVIEW_REQUIRED` does not, because the gate cannot decide it
and must not pretend to. Both are surfaced in the coverage line of every run and listed in
full by `coverage`, which is what keeps "does not block" from meaning "is not seen".

## The ten defects it was built from

Each of these occurred in a real publication, and each is kept as a mutation in
`research_gate/mutation/defects.py` with the layer that must catch it.

| defect | what happened | layer that catches it |
|---|---|---|
| `bib.invented-title` | an invented title attached to a live, unrelated arXiv id | `references` |
| `bib.misattributed-primary` | the primary source attributed to the report's own author | `references` |
| `table.cell-value` | a table cell printed `0.10` where the data said `0.20` | `rendering` |
| `table.binding-matches-nothing` | a binding whose `occurrence` matched no float, silently | `rendering` |
| `table.duplicate-label` | the same `\label` on two floats; LaTeX kept one | `rendering` |
| `arms.identical-controls` | three "different" control arms produced identical numbers | `claims` |
| `correction.withdrawn-reappears` | a withdrawn value printed as a current result | `corrections` |
| `prov.receipt-hash` | a receipt changed after its digest was recorded | `provenance` |
| `meas.derivation` | a value no longer equal to its derivation | `measurements` |
| `stats.percentage-no-n` | a percentage rendered with no denominator | `statistics` |

`arms.identical-controls` is caught as `REVIEW_REQUIRED`, because two arms holding the same
number can be a real equality; the other nine must be `FAILED`. Detection over this corpus
is measured by `mutate` and reported, not asserted here.

## The conformance example

`examples/nr-001/` is the conformance publication: a complete publication — manifest,
registries, manuscript, README and release manifest — that every command in the quickstart
can run against, producing each status in the table above at least once. What each scenario
must print is recorded in `docs/CONFORMANCE.md`.

**It proves** that the chain is executable end to end: a reader can run the gate over a
publication, obtain the documented statuses, and see coverage and waivers reported rather
than summarised away.

**It does not prove** that any claim in that publication is true, that its statistics were
well chosen, that its citations are relevant, or that the gate detects defects outside the
ten in the corpus. The example tests the software; it does not test the research.

## Installation

```bash
pip install -e .            # the package has no runtime dependencies
python3 -m pytest tests -q  # pytest is the only test dependency
```

| requirement | detail |
|---|---|
| Python | 3.11 or newer |
| runtime dependencies | none outside the standard library |
| network | none by default; the only network code is the arXiv metadata re-fetch in the references layer, which is reachable from Python (`references.check(online=True)`) and is not exposed by the CLI in this revision |
| writes | none from the CLI; `mutate` works on a temporary copy. The only write in the package is the optional arXiv metadata cache, reachable from Python with `online=True` |
| tests | `python3 -m pytest tests -q` |

## Who this is for

- **Researchers publishing numbers they have to defend** — where the manuscript, the data
  and the bibliography are edited in different passes, and where the reviewer's first
  question is "is this number what you actually measured?".
- **Anyone reviewing agent-authored work** — where the volume of claims rises faster than
  the capacity to check each one against its evidence, and where a cheap, deterministic,
  rerun-on-every-revision check is the only kind that survives contact with a deadline.

## Documentation

| file | what it covers |
|---|---|
| `docs/WHY.md` | the incident this was extracted from, and the design conclusions drawn from it |
| `docs/ARCHITECTURE.md` | the chain, the layers, and the three rules the gate must never break |
| `docs/LAYERS.md` | one section per layer: what it checks, what it cannot check, the statuses it produces |
| `docs/LIMITS.md` | the honest limits, as a numbered list |
| `docs/SCHEMA.md` | every field of a publication, and the JSON Schema that checks it |
| `docs/CONFORMANCE.md` | what the conformance example must produce |