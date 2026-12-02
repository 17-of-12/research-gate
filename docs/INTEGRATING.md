# Integrating research-gate into your own publication

This guide takes a one-measurement, one-table-cell publication from an empty directory to a
green `research-gate check`. Every file and every output below was built in a scratch
directory and run against the package at 0.1.0; nothing here is illustrative.

## What a publication directory looks like

A publication is just a directory the gate can read. The smallest one that passes:

```
demo-001/
├── gate.json              manifest: id, revision, layers, registries, renderings
├── data/
│   ├── measurements.json  the values: blocks, raw fields, derivations, renderings
│   ├── claims.json        the sentences, each bound to measurement ids (optional)
│   └── renderings.json    the bindings: which table cell carries which measurement
└── paper/
    └── main.tex           a rendering the gate reads
```

There is no build step and no daemon. `research-gate check demo-001` reads the manifest,
loads the registries, runs the declared layers, and exits.

## The manifest

`gate.json` names everything:

```json
{
  "schema": "research-gate/1",
  "id": "demo-001",
  "title": "A one-measurement demonstration",
  "revision": 1,
  "layers": ["schema", "measurements", "claims", "rendering"],
  "registries": {
    "measurements": "data/measurements.json",
    "claims": "data/claims.json",
    "renderings": "data/renderings.json"
  },
  "renderings": {
    "paper": "paper/main.tex"
  }
}
```

- `id` and `registries` are the only required fields. `title` and `revision` (string or
  integer) are free-form but appear in every report line.
- `layers` declares which checks apply. A declared layer that produces no checks reports
  `UNAVAILABLE`, never a pass; a manifest that declares no layers at all makes `check`
  exit 1 with "an empty gate is not a pass".
- `registries` maps a registry name to a path relative to the directory. A registry the
  manifest names but that is not in the tree is a load error (exit 2); an omitted registry
  loads as empty, and the layer that would read it reports `UNAVAILABLE`.
- `renderings` maps a rendering name to a file path; claims and cell bindings refer to
  renderings by these names.
- `release` (optional block: `manifest` path, `tag`, `supersedes`) turns on the release
  layer. Omit it and the release layer reports a single `UNAVAILABLE` — which is exactly
  what `tests/fixtures/minimal-pub` does.

## The three registries a minimum publication needs

1. **`gate.json`** — the manifest, above.
2. **`data/measurements.json`** — the evidence-backed values. Each `blocks[]` entry holds
   the block's `raw` fields (the inline copy of the receipt's fields) and `numbers[]`; each
   number has an `id`, the printed `value`, a `derivation` expression over `raw`
   (evaluated by an AST allow-list: no imports, no attribute access on dunder names), and
   `renders` — the exact strings the value may appear as in the renderings.
3. **`data/renderings.json`** — the bindings. `tables[]` binds a LaTeX float
   (`rendering`, `label`, `occurrence`) to rows (`key`) and cells (`col` with either
   `metric` or an `exempt` reason); a bound cell must print the measurement's declared
   rendering. The `readme[]` list carries prose exemptions (`tokens` + required `why`);
   an exemption may also name `metric`, `scale` and `fmt`, in which case it is verified —
   a percentage bound back to its fraction — rather than merely excused.

`data/claims.json` is the fourth file and the claims layer is optional: omit both and the
same directory still passes. A claim is a `text` (which must still appear, after
normalisation, in every rendering named in `where`), the `metrics` behind it, and an
optional `context` that must match the context the measurements declare.

## Worked example: one measurement, one cell

`data/measurements.json` — one block, one number that recomputes from its raw fields:

```json
{
  "blocks": [
    {
      "block": "probe",
      "raw": {"hits": 1, "trials": 4},
      "numbers": [
        {
          "id": "probe.accuracy",
          "value": 0.25,
          "derivation": "raw.hits / raw.trials",
          "renders": ["0.25"],
          "unit": "accuracy",
          "context": "one probe, four items"
        }
      ]
    }
  ]
}
```

`data/claims.json` — the sentence, bound to the measurement and to the manuscript:

```json
{
  "claims": [
    {
      "id": "c1",
      "text": "The probe answered one item in four correctly.",
      "metrics": ["probe.accuracy"],
      "context": "one probe, four items",
      "where": ["paper"]
    }
  ]
}
```

`data/renderings.json` — the one cell:

```json
{
  "tables": [
    {
      "rendering": "paper",
      "label": "tab:probe",
      "occurrence": 1,
      "rows": [
        {"key": "probe", "cells": [{"col": 2, "metric": "probe.accuracy"}]}
      ]
    }
  ]
}
```

`paper/main.tex` — the rendering. The claim sentence appears verbatim; the cell prints
`0.25`, which is the measurement's declared rendering:

```latex
\documentclass{article}
\begin{document}

\section{Result}
The probe answered one item in four correctly.

\begin{table}[t]
\centering
\begin{tabular}{lc}
\toprule
item & accuracy \\
\midrule
probe & 0.25 \\
\bottomrule
\end{tabular}
\caption{Probe accuracy.}
\label{tab:probe}
\end{table}

\end{document}
```

Run it:

```
$ research-gate check demo-001
  demo-001 revision 1 — coverage: 6/6 verified (100%) — 6 verified
  no blocking defect
```

```
$ research-gate report demo-001
A one-measurement demonstration
  id demo-001 | revision 1 | layers: schema, measurements, claims, rendering

  layer          verified  failed  unbound  unavail  review  waived
  claims                1       0        0        0       0      0
  measurements          1       0        0        0       0      0
  rendering             1       0        0        0       0      0
  schema                3       0        0        0       0      0

  coverage: 6/6 verified (100%) — 6 verified
```

Six checks: one per registry document (schema), the recomputation (measurements), the claim
with its rendering presence (claims), and the bound cell (rendering). The three-file minimum
(gate, measurements, renderings — no claims layer) passes with `4/4 verified` on the same
shape. Now break it: change the value to `0.26` and the same command prints

```
  FAILED           measurements probe.accuracy  value 0.26 != raw.hits / raw.trials = 0.25

  demo-001 revision 1 — coverage: 5/6 verified (83%) — 5 verified, 1 failed
  FAILED: 1 blocking defect(s)
```

and exits 1.

## What happens at each status

- **`VERIFIED`** — a deterministic check ran and agreed. Nothing to do; it is counted in
  the coverage line.
- **`FAILED`** — the evidence or the rendering disagreed; the detail names both sides.
  Fix it before release. Blocks: `check` exits 1.
- **`UNBOUND`** — the item exists but names no evidence: a claim with no metric, a number
  with no derivation, a value with no receipt. Register the missing binding. Blocks: exit 1.
- **`UNAVAILABLE`** — the check could not run: a declared layer with no registry, no release
  manifest, a reference fetch that failed offline. It does not block (a gate that refused
  to run offline would be switched off), but it is printed on every run and listed by
  `research-gate coverage`.
- **`REVIEW_REQUIRED`** — the property needs a human or a statistician: citation relevance,
  sample-size adequacy, a private pre-registration, an exploratory number. The gate names
  the item and does not decide it. It does not block; the count is on every run and
  `coverage` lists every item.
- **`WAIVED`** — a documented exception. The reason is required (a waiver without a reason
  is a `FAILED`), printed in `report`, and counted separately from verified.

## Wiring it into CI

The canonical workflow for a 17 of 12 publication repository lives at
[`17-of-12/series/templates/gate.yml`](https://github.com/17-of-12/series/blob/main/templates/gate.yml),
with the failure semantics documented in that repository's `STEWARDSHIP.md`: run the
publication's own checks first, then `check`, then `coverage` so the judgement calls appear in
the log. Copy the template rather than a sibling publication's workflow — a copied workflow that
names a script the repository does not have fails on a missing file and says nothing about why.


Minimal workflow (7 lines is the minimum for a triggered job):

```yaml
on: [push, pull_request]
jobs:
  gate:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - run: pip install -e . && research-gate check examples/your-publication
```

(`ubuntu-latest` ships Python 3.11+; pin a version with `actions/setup-python` if you need
to.) The repository's own CI, `.github/workflows/verify.yml`, runs the tests, then `check`
and `mutate` over the conformance example.

The exit-code contract:

| exit | meaning |
|---|---|
| 0 | no blocking status (`FAILED`/`UNBOUND` absent); `UNAVAILABLE` and `REVIEW_REQUIRED` may be present and are printed |
| 1 | at least one blocking defect (`FAILED` or `UNBOUND`) — or the gate ran and found an empty gate |
| 2 | the gate could not run at all: no manifest, a malformed manifest, an unknown layer, or a registry the manifest names that is not in the tree |

A gate that cannot run must not exit 0 — that is the failure mode that produces "verified"
reports about unpublished files — so a CI pipeline fails on all three non-clean cases, in
different ways: 1 means fix the publication, 2 means fix the plumbing.
