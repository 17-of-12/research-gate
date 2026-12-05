# SCHEMA — every field of a publication

A publication is a directory with a `gate.json` manifest. The manifest names six
registries and the renderings; nothing in the shape knows what the research is about.
This file is the reference for that shape, field by field.

The machine-readable form is [`research_gate/schema/gate.schema.json`](../research_gate/schema/gate.schema.json)
(JSON Schema draft 2020-12, stdlib-checked by `research_gate/schema/validate.py`). The
document below and the schema are meant to be read together: the schema is the check, this
file is the meaning. Where they could disagree, the schema wins and this file is a bug.

Two conventions apply everywhere:

- **Unknown fields are allowed.** A publication may carry extra fields; the schema does
  not reject them and the layers ignore them. Forward compatibility is worth more than
  typo detection, because a gate that refuses to run against a newer publication gets
  deleted instead of fixed.
- **Absence is never a pass.** A registry the manifest names but that is not in the tree,
  or a layer that was declared and produced no checks, is reported `UNAVAILABLE`, never
  `VERIFIED`. See `docs/ARCHITECTURE.md`.

---

## `gate.json` — the manifest

| field | type | required | meaning | example |
|---|---|---|---|---|
| `schema` | string | no | Free-form tag for the publication's own use; the gate does not interpret it. | `"research-gate/1"` |
| `id` | string | **yes** | Stable publication identifier. Appears in every report row; `load_publication` refuses a manifest without it. | `"minimal-001"` |
| `title` | string | no | Human-readable title. | `"A minimal publication"` |
| `revision` | string \| integer | no here, **yes** for the release layer | This revision. Must equal the release manifest's `revision`; a mismatch is `FAILED`. | `2` |
| `layers` | array of enum | no | Which layers apply: `provenance`, `measurements`, `statistics`, `claims`, `references`, `corrections`, `protocol`, `release`, `mutation`, `schema`. A layer declared here that yields no checks must report `UNAVAILABLE`. | `["references", "protocol", "release"]` |
| `registries` | object | **yes** | Registry name → path relative to the publication root. Missing registry files load as empty. | `{"measurements": "data/measurements.json"}` |
| `registries.receipts` | string | no | Path to the receipts registry. | `"data/receipts.json"` |
| `registries.measurements` | string | no | Path to the measurements registry. | `"data/measurements.json"` |
| `registries.claims` | string | no | Path to the claims registry. | `"data/claims.json"` |
| `registries.references` | string | no | Path to the references registry. | `"data/references.json"` |
| `registries.corrections` | string | no | Path to the corrections registry. | `"data/corrections.json"` |
| `registries.hygiene` | string | no | Path to the hygiene registry (`forbid`/`allow`/`scan`/`globs`/`private_forbid`). Omit it and the layer reports `UNAVAILABLE`. | `"data/hygiene.json"` |
| `registries.protocol` | string | no | Path to the protocol registry. | `"data/protocol.json"` |
| `renderings` | object | no | Rendering name → path. The references layer scans **every** rendering for `\bibitem`; a named rendering that does not exist is a load error, not a status. | `{"paper": "paper/main.tex"}` |
| `release` | object | no | Release verification block. Omit it and the release layer returns exactly one `UNAVAILABLE` — "not configured" is not a pass. | `{"manifest": "release/manifest.json"}` |
| `release.manifest` | string | **yes** inside `release` | Path to the release manifest. | `"release/manifest.json"` |
| `release.tag` | string | no | Tag of this revision, restated for convenience. | `"v2"` |
| `release.supersedes` | array of string \| integer | no | Previous revisions this one corrects. Each must stay retrievable from the release manifest. | `["1"]` |
| `release.note` | string | no | Free text about the release. | `"corrects the n=40 denominator"` |
| `supersedes` | array of string \| integer | no | Accepted at the top level as well as under `release`; the release layer reads both. | `["1"]` |

A `renderings.json` registry may also be named by a publication; its internal shape
belongs to the rendering layer and is deliberately **not** part of `gate.schema.json`,
which describes only the manifest and the six measurement-chain registries.

Each registry document may additionally carry two metadata keys, which every layer
ignores: `schema` (a free-form tag such as `"research-gate/measurements/1"`) and `_doc`
(an array of strings explaining the file, printed nowhere and enforced nowhere). They are
allowed by the schema and documented here only so that a reader meeting them knows they
are commentary.

---

## `data/receipts.json` — raw evidence

Document shape: either `{"receipts": [...]}` or a bare array of receipts.

| field | type | required | meaning | example |
|---|---|---|---|---|
| `receipts` | array of receipt | yes (object form) | The receipts. | `[{"id": "r001", ...}]` |
| `receipts[].id` | string | **yes** | Receipt id, referenced by a measurement's `receipt`. | `"r001"` |
| `receipts[].path` | string | **yes** | Where the raw observation lives, relative to the publication root or to a recorded origin. | `"data/raw/d001.json"` |
| `receipts[].sha256` | string, 64 hex chars | **yes** | Digest of the file's bytes. This is the only thing that ties a number to an artefact. | `"0f3a…9c1e"` |
| `receipts[].kind` | string | no | Conventional values `file`, `http`, `command`, `dataset`, `repo`, `model`. Free-form: the schema does not enumerate it. | `"file"` |
| `receipts[].note` | string | no | Anything a reader needs to interpret the receipt. | `"one JSON object per item"` |

---

## `data/measurements.json` — numbers and their derivations

Document shape (exactly one of):

- `{"blocks": [ {block, receipt, raw, numbers: [...]} ]}` — the canonical form, one entry
  per experiment block, with the receipt's parsed fields inline under `raw`;
- `{"measurements": [ measurement, ... ]}` — a flat list, for a publication with no blocks.

| field | type | required | meaning | example |
|---|---|---|---|---|
| `blocks` | array of block | yes (canonical form) | The experiment blocks. | `[{"block": "d001-pilot", ...}]` |
| `blocks[].block` | string | **yes** | Block name; becomes `Measurement.block` for every number inside. | `"d001-pilot"` |
| `blocks[].receipt` | string | no | Default receipt for the numbers in the block. | `"r001"` |
| `blocks[].raw` | object \| array | no | Inline copy of the receipt's parsed fields, when the derivation is evaluated against it. | `{"n": 40, "hits": 10}` |
| `blocks[].numbers` | array of measurement | no | The numbers. `measurements` is accepted as an alias. | `[{"id": "m.accuracy", ...}]` |
| `id` | string | **yes** | Measurement id. Unique, stable, referenced by claims and protocol records. | `"m.accuracy"` |
| `value` | number \| string \| boolean | **yes** | The published value. | `0.25` |
| `derivation` | string \| null | no | Python expression over `raw`, evaluated by `research_gate.derive` under a whitelisted AST. `null` means "reported, not derived". | `"raw.hits / raw.n"` |
| `render` | array of string | no | Rendering identifiers that must carry this value. | `["table:accuracy"]` |
| `renders` | array of string | no | Alias of `render`; `model.Measurement.from_dict` reads either. | `["table:accuracy"]` |
| `receipt` | string | no | Receipt this number derives from (overrides the block default). | `"r001"` |
| `unit` | string | no | Unit of the value. | `"fraction"` |
| `denominator` | number \| null | no | The *n* behind a percentage. `denom` is accepted as an alias. | `40` |
| `bounded_by` | string \| array of string | no | Measurement id(s) this value cannot exceed. Checked by the `invariants` layer; a bound naming nothing is a `FAILED`. | `"t.events"` |
| `review` | string | no | Reason this number needs human judgement. A measurement with a review note is treated as exploratory by the protocol layer. | `"two seeds only"` |
| `exploratory` | boolean | no | `true` when no pre-registered rule governs this number. Read by the protocol layer. | `true` |
| `block` | string | no | Normally taken from the enclosing block; accepted inline. | `"d001-pilot"` |

---

## `data/claims.json` — assertions bound to measurements

| field | type | required | meaning | example |
|---|---|---|---|---|
| `claims` | array of claim | **yes** | The claims. | `[{"id": "c1", ...}]` |
| `claims[].id` | string | **yes** | Claim id. | `"c1"` |
| `claims[].text` | string, non-blank | **yes** | The assertion as published. | `"One retrieved fact in four was answered correctly."` |
| `claims[].metrics` | array of string | no | Measurement ids the claim is bound to. Empty means the claim is `UNBOUND`, which is a defect, not an absence. | `["m.accuracy", "m.n"]` |
| `claims[].context` | string | no | The conditions the claim holds under (model, quant, hardware, n). A bare number is not a claim. | `"8-head graft, PopQA-derived fixture, n=40"` |
| `claims[].waiver` | string, non-blank if present | no | Justification for an exception. A waiver without a reason is a `FAILED`, and every waiver is printed with its reason. | `"the donor arm was not seeded"` |
| `claims[].where` | array of string | no | Renderings that must still carry this claim. | `["table:accuracy"]` |
| `claims[].status_hint` | string | no | Authors' own hint; the gate does not read it as a status. | `"headline"` |

---

## `data/hygiene.json` — what the published tree must not contain

| field | type | required | meaning | example |
|---|---|---|---|---|
| `forbid` | array of rule | yes (an empty list is `UNAVAILABLE`) | Rules applied to the scan targets. A rule is `{id, pattern, why}`; `pattern` is a Python regular expression and a rule without `why` is a `FAILED`. | `[{"id": "home", "pattern": "/home/[a-z]+", "why": "absolute paths"}]` |
| `private_forbid` | object | no | `{path, why}`: rules held in a file **outside the publication root**, read at check time and never published. Same rule shape inside. A `path` that resolves inside the root is a `FAILED`; a missing file is `UNAVAILABLE`; a match reports the rule id and a `[REDACTED]` excerpt rather than the matched text. | `{"path": "~/.config/acme/disclosure.json", "why": "customer mailboxes"}` |
| `allow` | array of object | no | `{path, why}` exceptions. A reason is required and an entry naming nothing in the tree is a `FAILED`. | `[{"path": "bin/build.py", "why": "names the values it replaces"}]` |
| `scan` | array of string | no | Which target kinds to read: `renderings`, `receipts`, `registries`, `globs`. Default `["renderings", "receipts"]`; an unknown kind is a `FAILED`. | `["renderings", "receipts", "globs"]` |
| `globs` | array of string | no | Path globs, relative to the publication root, used when `scan` names `globs`. | `["**/*.md", "**/*.json"]` |
| `exclude` | array of exemption | no | `{glob, why}`: files that may go uninspected. An exemption without `why` is a `FAILED`, for the same reason an `allow` entry without one is. | `[{"glob": "assets/*.png", "why": "binary artwork, no text to scan"}]` |

**Every file in the tree is accounted for.** The layer enumerates the publication root, scans
every file that is not exempted, and emits a `coverage` result:

```
VERIFIED   hygiene   coverage  22 file(s) discovered, 22 inspected, 0 exempted, 0 unavailable, 11 rule(s) loaded (0 private), 0 file(s) matched
```

A file that is neither inspected nor exempted makes that result `FAILED`. The earlier design
enumerated *declarations* — renderings, receipts, registries — so a file nothing named was never
read, and "clean" meant "clean among the files someone remembered".

The registry is scanned like every other file. It must contain the patterns it forbids, so a
public rule matching its own declaration is reported as a self-reference and does not fail the
file; a private rule matching it does, because a published registry quoting a private value
discloses it exactly as any other file would. A private value a published registry must forbid
still belongs in `private_forbid`, because writing it there prints it.

## `data/references.json` — citations

Metadata here is checked deterministically against the `\bibitem` text (and, with
`online=True`, against arXiv). **Relevance is never verified** — see
`research_gate/layers/references.py` for why.

| field | type | required | meaning | example |
|---|---|---|---|---|
| `references` | array of reference | **yes** | The reference entries, one per `\bibitem` key. | `[{"key": "sparsity", ...}]` |
| `references[].key` | string, `[A-Za-z0-9][A-Za-z0-9_.:-]*` | **yes** | The `\bibitem` key this entry answers for. | `"sparsity"` |
| `references[].kind` | enum `arxiv` \| `repo` \| `dataset` \| `standard` \| `other` | no (default `other`) | Citation kind. `arxiv` makes the identifier a mandatory `NNNN.NNNNN`. | `"arxiv"` |
| `references[].title` | string, non-blank | **yes** | Registered title. Its significant words (length ≥ 4, connectives excluded) must appear in the bibitem text. | `"Conditional Memory via Scalable Lookup: A New Axis of Sparsity"` |
| `references[].authors` | array of string | no, but needed for the binding | Author **surnames**, first author first, as printed. The first element must appear in the bibitem text. | `["Cheng", "Tian"]` |
| `references[].year` | integer ≥ 1800 \| null | no, but needed for the binding | Publication year; must appear in the bibitem text. | `2026` |
| `references[].identifier` | string | **yes** for `kind: arxiv` | arXiv id, repository URL, DOI or dataset URL. | `"2601.07372"` |
| `references[].supports` | string | no | The claim this entry is recorded against. Used only to name the claim in a `REVIEW_REQUIRED` relevance result. | `"the claim that lookup memory is a sparsity axis"` |
| `references[].evidence` | array of evidence | no | The supporting passages. Absent or empty means relevance is `REVIEW_REQUIRED` with nothing for a reader to read. | see below |
| `evidence[].supports` | string | no | The claim (or claim id) this passage is recorded against. | `"c1"` |
| `evidence[].passage` | string, non-blank | **yes** inside `evidence` | Quoted supporting text. An empty passage is a `FAILED`: a support claim with no text is uncheckable. | `"we introduce conditional memory as a new axis of sparsity"` |
| `evidence[].locator` | string | no | Where in the work the passage is. | `"sec. 1"` |

---

## `data/corrections.json` — withdrawn values

| field | type | required | meaning | example |
|---|---|---|---|---|
| `corrections` | array of correction | **yes** | The corrections. | `[{"id": "x1", ...}]` |
| `corrections[].id` | string | **yes** | Correction id. | `"x1"` |
| `corrections[].withdrawn` | array of string, ≥ 1 item | **yes** | Measurement ids, claim ids or rendered strings that must no longer appear as current. | `["m.old_accuracy"]` |
| `corrections[].replacement` | string \| null | no | The surviving id or value, when there is one. | `"m.accuracy"` |
| `corrections[].reason` | string | no here; a correction without one is worth a reviewer's attention | Why the value was withdrawn. | `"the denominator included the pilot items"` |
| `corrections[].date` | string | no | Date of the correction. | `"2026-11-20"` |
| `corrections[].scope` | string | no (default `claim`) | Conventional values `claim`, `measurement`, `statistic`, `rendering`, `reference`. | `"measurement"` |

---

## `data/protocol.json` — pre-registered rules

| field | type | required | meaning | example |
|---|---|---|---|---|
| `records` | array of record | **yes** | The decision records. An empty list makes every measurement `REVIEW_REQUIRED` and adds one `UNAVAILABLE`: pre-registration was not configured. | see below |
| `records[].id` | string | **yes** | Record id. Duplicates are a `FAILED`: a measurement must trace to a unique rule. | `"p1"` |
| `records[].rule` | string, non-blank | **yes** | The decision rule, stated so a reader can apply it. | `"Report the fraction of correct items over the 40-item fixture, with its denominator."` |
| `records[].pre_registered_before` | string, non-blank | **yes** | What had **not yet been measured** when the rule was fixed. Missing is a `FAILED`; without it the record is a retrospective description. | `"the fixture had not been built and no accuracy number had been measured"` |
| `records[].public` | boolean | no (default `false`) | Whether the decision record is published. `false` or absent → `REVIEW_REQUIRED`: "internal pre-registration: the decision record is not published, so the reader cannot verify that the rule preceded the measurement". | `true` |
| `records[].amended` | boolean | no | Whether the rule was changed. | `true` |
| `records[].amendment` | string | **yes** when `amended` | The change, in words. | `"the denominator was fixed at 40"` |
| `records[].amended_before_measurement` | boolean | **yes** when `amended` | Ordering against the measurement. `false` → `REVIEW_REQUIRED` (a post-hoc rule change is a scientific problem, not a formatting one); missing → `FAILED`. | `true` |
| `records[].date` | string | **yes** when `amended` | Date of the amendment, so it can be ordered against measurements. | `"2026-10-01"` |
| `records[].measurements` | array of string | no | Measurement ids this rule governs. `metrics`, `covers` and `applies_to` are accepted as aliases; a non-empty record `id` also governs the measurement of the same name. | `["m.accuracy", "m.n"]` |

---

## `release/manifest.json` — the release

| field | type | required | meaning | example |
|---|---|---|---|---|
| `revision` | string \| integer | **yes** | Must equal `gate.json`'s `revision`; a mismatch is `FAILED`. Compared as text, so `2` and `"2"` agree. | `2` |
| `date` | string | no | Release date. | `"2026-12-01"` |
| `tag` | string | no | Tag of this release. | `"v2"` |
| `tags` | array of string | no | Every tag this release can retrieve, **including superseded ones**. | `["v1", "v2"]` |
| `revisions` | array of string \| integer | no | Previous revisions still retrievable from this release. | `[1]` |
| `files` | array of file | **yes** | The pinned files. No list → `FAILED`: nothing in the tree is pinned to a digest. | see below |
| `files[].path` | string | **yes** | Path relative to the publication root. Absolute paths and `..` are `FAILED`. | `"paper/main.tex"` |
| `files[].sha256` | string, 64 hex chars | **yes** | Expected digest. | `"522bd56c…f26a9c"` |
| `supersedes` | array of string \| integer | no | Also read from the release manifest. Each name must resolve to a tag, a revision entry, or a file whose path component names it (`release/v1/...`). | `["1"]` |
| `note` | string | no | Free text about the release. | `"re-pins the appendix"` |

---

## What a publication must supply

- [ ] `gate.json` with `id` and a `registries` object.
- [ ] One measurement registry, in either documented shape, with at least one number that
      carries a `derivation` or a `receipt`.
- [ ] A receipts registry whose `sha256` values match the files they name, if any number
      claims provenance.
- [ ] A claims registry: every claim has `text` and at least one id in `metrics` (otherwise
      it is `UNBOUND`), and `context` thick enough to know what the number is a number of.
- [ ] A references registry with one entry per `\bibitem` key, carrying `title`,
      `authors` (surnames), `year`, `identifier`, and at least one `evidence` entry with a
      non-empty `passage` and a `locator`. Uncited entries are `FAILED`; cited keys with no
      entry are `FAILED`.
- [ ] A protocol registry in which every measurement either traces to a record or is
      marked `exploratory: true`; records carry `rule`, `pre_registered_before`, and
      `public: true` if the decision record is published. An internal record is
      `REVIEW_REQUIRED`, and the gate will say so on every run.
- [ ] A corrections registry if anything was ever withdrawn.
- [ ] `renderings` pointing at the manuscripts the gate should scan.
- [ ] A release block and manifest if the publication is tagged. Without one the release
      layer reports `UNAVAILABLE`, and the report says release verification was not
      configured.

---

## A worked minimal example

Copy this tree; the layer checks (`schema.validate.check`, `references.check`,
`protocol.check`, `release.check`) run on it with no network. Three measurements, one claim, one
reference, one published protocol record — the smallest publication that is not trivial.

```
example/
├── gate.json
├── data/
│   ├── measurements.json
│   ├── claims.json
│   ├── references.json
│   └── protocol.json
└── paper/
    └── main.tex
```

`gate.json`

```json
{
  "id": "minimal-001",
  "title": "A minimal publication",
  "revision": "1",
  "layers": ["references", "protocol", "release"],
  "registries": {
    "measurements": "data/measurements.json",
    "claims": "data/claims.json",
    "references": "data/references.json",
    "protocol": "data/protocol.json"
  },
  "renderings": {"paper": "paper/main.tex"}
}
```

`data/measurements.json` — two numbers governed by rule `p1`, one exploratory.

```json
{
  "blocks": [
    {
      "block": "d001-pilot",
      "receipt": "r001",
      "raw": {"n": 40, "hits": 10},
      "numbers": [
        {"id": "m.accuracy", "value": 0.25, "derivation": "raw.hits / raw.n",
         "render": ["table:accuracy"], "denominator": 40},
        {"id": "m.n", "value": 40, "derivation": "raw.n", "render": ["table:accuracy"]},
        {"id": "m.exploratory_delta", "value": 0.01, "derivation": null,
         "render": [], "exploratory": true}
      ]
    }
  ]
}
```

`data/claims.json`

```json
{
  "claims": [
    {
      "id": "c1",
      "text": "One retrieved fact in four was answered correctly.",
      "metrics": ["m.accuracy", "m.n"],
      "context": "8-head graft, PopQA-derived fixture, n=40",
      "where": ["table:accuracy"]
    }
  ]
}
```

`data/references.json` — one entry, one supporting passage.

```json
{
  "references": [
    {
      "key": "sparsity",
      "kind": "arxiv",
      "title": "Conditional Memory via Scalable Lookup: A New Axis of Sparsity",
      "authors": ["Cheng"],
      "year": 2026,
      "identifier": "2601.07372",
      "supports": "the claim that lookup memory is a sparsity axis",
      "evidence": [
        {"supports": "c1",
         "passage": "we introduce conditional memory as a new axis of sparsity",
         "locator": "sec. 1"}
      ]
    }
  ]
}
```

`data/protocol.json`

```json
{
  "records": [
    {
      "id": "p1",
      "rule": "Report the fraction of correctly answered items over the 40-item fixture, with its denominator.",
      "pre_registered_before": "the fixture had not been built and no accuracy number had been measured",
      "public": true,
      "measurements": ["m.accuracy", "m.n"]
    }
  ]
}
```

`paper/main.tex` — the bibitem text must carry the registered surname, the title's
significant words and the year, or the references layer fails it.

```latex
\documentclass{article}
\begin{document}
\section{Result}

One retrieved fact in four was answered correctly; the lookup table is a sparsity axis,
as the primary source argues \cite{sparsity}.

\begin{thebibliography}{9}

\bibitem{sparsity}
X. Cheng et al. (2026). Conditional memory via scalable lookup: a new axis of sparsity.
arXiv:2601.07372.

\end{thebibliography}
\end{document}
```

What the gate says about it:

| layer | result |
|---|---|
| `references` | `VERIFIED` for `sparsity` (surname, title words, year and identifier agree); `REVIEW_REQUIRED` for `sparsity#relevance` (a passage is recorded, but whether it supports the claim is a reading) |
| `protocol` | `VERIFIED` for `p1` (structure) and for `m.accuracy`/`m.n` (trace to `p1`); `REVIEW_REQUIRED` for `m.exploratory_delta` (no rule governs it) |
| `release` | one `UNAVAILABLE`: no release block, so release verification was not configured |
| `schema` | `VERIFIED` for `gate.json` and each registry |

Nothing in that table is green-by-default, which is the point: three of the six statuses
appear in a publication whose author did everything right.