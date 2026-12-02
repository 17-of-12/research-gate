# Research Gate — architecture

**Agents may author research. Deterministic software verifies mechanically checkable
properties of its evidence and presentation.**

That sentence is the design constraint, not a slogan. Everything below exists to keep it
true, and the package fails its own tests if a status can be produced by anything other
than deterministic code.

## The chain

```
raw observation
      │  receipt          (a file, a hash, an origin)
      ▼
 registered measurement (a value + a derivation over the receipt's fields)
      │  statistic        (a derived quantity: mean, ratio, interval, with its n)
      ▼
 bound claim            (assertion + metric ids + context + the rendering that carries it)
      │
      ▼
 rendering              (manuscript table cell, prose sentence, README line, figure)
      │
      ▼
 versioned release      (manifest of hashes; immutable once tagged)
```

Each arrow is a **layer** with its own module, its own checks and its own statuses. A layer
may be absent from a publication: the manifest names the layers that apply, and a layer
that is declared but produces no checks is reported as `UNAVAILABLE`, never as a pass.

## Layers

| layer | question it answers | deterministic? |
|---|---|---|
| `provenance` | does every receipt exist, hash as recorded, and cover the measurements that claim it? | yes |
| `measurements` | does every value equal its derivation over the receipt? | yes |
| `statistics` | are denominators present, do intervals bracket points, do percentages match their basis? | yes |
| `claims` | is every claim bound to measurements, and does every rendering that carries it still carry it? | yes |
| `references` | does every citation match retrieved metadata, and does every entry hold a supporting passage? | yes (metadata), judgement (relevance) |
| `corrections` | is any withdrawn value still present in a rendering, outside a corrections context? | yes |
| `protocol` | is every pre-registered rule recorded, with amendments dated against measurements? | yes (structure) |
| `invariants` | is the number arithmetically possible for the quantity it claims to be? | yes |
| `hygiene` | do the publication's own forbidden patterns match any file it selects? | yes |
| `release` | do the release manifest hashes match the tree, and is the revision recorded? | yes |

## What the gate must never say

1. **Internal consistency is not authentication.** A VERIFIED measurement means the printed
   number matches a derivation over a receipt. It does not mean the experiment happened as
   described, that the statistics are appropriate, or that the claim is scientifically
   right.
2. **A green run is not peer review.** The report prints `REVIEW_REQUIRED` counts beside
   verified counts, and the CLI refuses to print a bare "OK" without coverage.
3. **No model in the pass path.** An LLM may propose a claim binding; the proposal lands in
   `claims.json` as data and is checked deterministically thereafter. There is no code path
   in which a model's opinion becomes a VERIFIED status.

## Statuses

`VERIFIED`, `FAILED`, `UNBOUND`, `UNAVAILABLE`, `REVIEW_REQUIRED`, `WAIVED` — see
`research_gate/status.py`. Only `FAILED` and `UNBOUND` block a release, because a gate that
blocks on `UNAVAILABLE` (offline, missing optional evidence) gets disabled, and one that
blocks on `REVIEW_REQUIRED` is pretending to do science.

## Registries

Publication-independent. A publication supplies:

```
gate.json               the manifest: id, revision, layers, registries, renderings
data/receipts.json      evidence files + sha256
data/measurements.json  {blocks: [{block, receipt, raw, numbers: [...]}]}
data/claims.json        {claims: [{id, text, metrics, context, where, waiver}]}
data/references.json    {references: [{key, kind, title, authors, year, identifier, evidence}]}
data/corrections.json   {corrections: [{id, withdrawn, replacement, reason, date}]}
data/protocol.json      {records: [{id, rule, pre_registered_before, amended}]}
data/renderings.json    {tables: [...], readme: {...}}  — cell and line bindings
```

Nothing in the schema knows what the research is about. The reference publication
(`examples/nr-001/`) is an ML result; the retrofit targets are agent-behaviour and
retrieval experiments, and the only thing they share is the shape of an evidence chain.

## Prefer generation to verification

The gate can check a hand-typed table cell, and it will. But the better construction is to
render the cell **from** the measurement, so there is no transcription step to get wrong.
This revision does **not** ship the generator. It checks hand-written renderings, cell by cell.
`research_gate.render` — and a `--check-rendered` flag that would assert a manuscript matches
generated output — was designed and never built; an earlier draft of this document described it
as though it shipped. The construction is still the right one: a publication that generates its
numbers cannot have a transcription defect, which is strictly stronger than detecting one. It
is recorded as a roadmap item rather than a feature, because a conformance example built on an
absent generator would be a claim about software that does not exist.

## Failure of the gate is a finding

The defects this package was built from are kept as a mutation corpus
(`research_gate/mutation/defects.py`), each mapped to the layer that should catch it, and
each one actually happened:

| defect | layer | caught by |
|---|---|---|
| invented title attached to a live arXiv id | `references` | metadata mismatch (title/author) |
| primary source attributed to the report's own author | `references` | author mismatch |
| table cell printed 0.10 where data say 0.20 | `rendering` | cell binding vs measurement |
| a binding that matched no target, silently | `rendering` | unmatched-binding check |
| duplicate LaTeX label | `rendering` | label multiplicity |
| control arms trained the same configuration | `claims` | identical-values-across-arms check |
| a withdrawn value reappearing as current | `corrections` | deny-list with context rule |

Detection coverage over this corpus is measured by `research-gate mutate`, which is a
subcommand rather than a per-publication layer: it mutates a throwaway copy and reports which
layer fired. The counts live in `docs/CONFORMANCE.md`, not in a README sentence.
