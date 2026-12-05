# LAYERS — what each layer checks, and what it cannot

Every layer is a module under `research_gate/layers/` (the `schema` layer lives in
`research_gate/schema/validate.py`) exposing

```
check(publication) -> list[Result]
```

`run_layers` executes the declared layers in a fixed order — cheap and structural first —
and a layer that raises is recorded as one `FAILED` result naming the exception rather than
crashing the run. A layer that is declared but produces no checks reports `UNAVAILABLE`,
never a pass.

The statuses are defined in `research_gate/status.py`: only `FAILED` and `UNBOUND` block a
release. The aggregate of all the limits below is in [`LIMITS.md`](LIMITS.md).

| layer | question | statuses it can produce |
|---|---|---|
| `schema` | are the manifest and registries the shape the gate expects? | `VERIFIED` `FAILED` `UNAVAILABLE` |
| `provenance` | does every receipt exist, hash as recorded, and cover the measurements that name it? | all six |
| `measurements` | does every value equal its derivation over the receipt's fields? | `VERIFIED` `FAILED` `UNBOUND` `REVIEW_REQUIRED` |
| `statistics` | are denominators present, intervals bracketing, percentages rounding from their value? | `VERIFIED` `FAILED` `REVIEW_REQUIRED` |
| `claims` | is every claim bound to measurements, in the right context, and still printed? | all six |
| `rendering` | does every bound table cell and prose number match its measurement? | `VERIFIED` `FAILED` `UNBOUND` `UNAVAILABLE` `WAIVED` |
| `references` | does every citation match the metadata the publication registers? | `VERIFIED` `FAILED` `UNAVAILABLE` `REVIEW_REQUIRED` |
| `corrections` | is any withdrawn value printed as current? | `VERIFIED` `FAILED` `UNBOUND` `UNAVAILABLE` |
| `protocol` | is every number traceable to a recorded, dated rule? | `VERIFIED` `FAILED` `UNAVAILABLE` `REVIEW_REQUIRED` |
| `release` | is the published tree the tree that was pinned? | `VERIFIED` `FAILED` `UNAVAILABLE` `REVIEW_REQUIRED` |

---

### Release policy for `UNAVAILABLE`

`Status.UNAVAILABLE` never blocks a release on its own: an offline citation must not stop a
publication that is otherwise sound. That is a property of the status, and it stays.

A disclosure scan that did not run is not the same kind of absence. It is indistinguishable, in a
report, from a scan that ran and found nothing — so the hygiene layer stamps every `UNAVAILABLE`
result it produces with `strict`, and `Result.blocks_release` honours it. The net effect:

| what is unavailable | release |
|---|---|
| an offline reference check | proceeds, and says so |
| a private rule file, a scan target, or the registry itself | **blocked** |

The stamp is set in the layer that knows why the absence matters, not in the status enum, so a
future layer can make the same judgement for its own checks without changing the meaning of
`UNAVAILABLE` for everyone.

## `schema` — are the registries the shape the gate expects?

**For.** Stop a malformed registry from being read as an empty one. A gate that silently
validates nothing is worse than no gate, so the shape is checked before the content.

**It checks.**

- `gate.json` itself against the root schema, one `FAILED` per violation with a JSON-pointer
  path (`gate.json#/layers/5`), `VERIFIED` when it conforms.
- Each declared registry — `receipts`, `measurements`, `claims`, `references`,
  `corrections`, `protocol` — against its `$defs` definition in `gate.schema.json`.
- The release manifest, when `release.manifest` names one.
- `UNAVAILABLE` when the manifest declares no registries and no release manifest at all
  ("the manifest alone conforming is not a pass over the publication"), and for a configured
  release manifest that is not in the tree. A named *registry* file that is missing never
  reaches this layer: `load_publication` refuses the manifest and the CLI exits 2.
- The supported keyword set is `type`, `required`, `properties`, `items`, `enum`, `oneOf`,
  `$ref` (only `#/$defs/Name`), `minimum`, `minItems`, `pattern`. Unknown keywords are
  ignored on purpose, so a newer registry does not break an older gate.
- A schema defect — an unresolvable `$ref`, an unreadable schema file, a `pattern` that does
  not compile — is `FAILED`, because there is no lower layer to catch it.

**It cannot check.** What any field *means*, whether a value is true, or whether two
registries agree with each other. There is no `additionalProperties` and no `allOf`/`anyOf`/
`not`: an unknown field is accepted, and a typo in a keyword name is silent. The schema
documents the shape; the layers check the content.

**Statuses.** `VERIFIED`, `FAILED`, `UNAVAILABLE`.

**Example.** A field with the wrong type in a claims registry:

```
FAILED  schema  data/claims.json#/claims/0/text  expected string, got number (123)
```

---

## `provenance` — is the chain of custody intact?

**For.** Every printed number must have a file behind it whose bytes are still the bytes that
were recorded.

**It checks.**

- Per receipt: the entry is an object; a recorded `sha256` needs a `path`; the path exists
  (`UNAVAILABLE` if not); is a regular file (`UNAVAILABLE`); is readable (`UNAVAILABLE`);
  hashes to the recorded digest (`VERIFIED`) or does not (`FAILED`, and both digests are
  printed).
- A `sha256` of `null` needs a non-empty `waiver`. With one it is `WAIVED`, the reason is
  printed, and the observed digest is recorded when the file happens to be present. Without
  one it is `FAILED`: an unexplained waiver is a silent exception.
- Per measurement: no receipt and a `review` note is `REVIEW_REQUIRED`; no receipt at all is
  `UNBOUND`; a receipt id that is not in `receipts.json` is `FAILED` (dangling provenance —
  the registry contradicts itself, which the gate can read); otherwise the measurement
  inherits the receipt's status, `WAIVED` included, so no waiver is ever silent.

**It cannot check.** That the bytes are the *right* evidence rather than the recorded
evidence: a receipt file that was replaced *before* its digest was recorded hashes
perfectly. There is no signature, timestamp, authorship or third-party attestation, and
nothing here can tell whether the file contains what its `note` says.

**Statuses.** All six.

**Example.** A receipt changed after its digest was recorded:

```
FAILED  provenance  r001  data/raw.json: recorded sha256 '00000000…' but the file hashes to
        d52724f1d88d3d6e45abd18388aa5694ff8a28589d91ceddfe438ef1a3f9b35a
```

---

## `measurements` — does every value equal its derivation?

**For.** The published number must equal the arithmetic that reads the receipt's fields. The
check is a recomputation, not a lookup.

**It checks.**

- Duplicate measurement id: `FAILED`, and the derivation is not evaluated (nothing can say
  which row a claim cites).
- No derivation, with a `review` note: `REVIEW_REQUIRED`. No derivation at all: `UNBOUND` —
  the value is asserted, not derived.
- A block that declares no `raw` fields: `FAILED`, because the derivation has nothing to
  read.
- A derivation outside the AST allow-list in `research_gate/derive.py`: `FAILED` carrying
  the rejection. A derivation that raises: `FAILED` carrying the exception.
- Equality at a 1e-9 relative tolerance; lists elementwise with the same tolerance, naming
  the first differing index and both lengths.

**It cannot check.** That `raw` is what the receipt file actually says. The derivation is
evaluated over the inline copy of the receipt's fields stored in the registry; no layer
re-parses the receipt and compares it with that copy. (Observed: with `raw.hits = 10` and a
receipt file containing `hits: 3`, the measurement reports `VERIFIED`.) It also cannot tell
whether the derivation is the right arithmetic for the quantity, or whether the quantity is
worth reporting.

**Statuses.** `VERIFIED`, `FAILED`, `UNBOUND`, `REVIEW_REQUIRED`.

**Example.** A value that no longer equals its derivation:

```
FAILED  measurements  k.real  value 0.25 != raw.hits / raw.n = 0.2
```

---

## `statistics` — are the structural properties of a derived quantity present?

**For.** Mechanical properties of denominators, intervals, means and percentages. *This layer
does not do statistics.*

**It checks.**

- The value is a finite real number, or a flat list of them. `NaN` and infinity are
  `FAILED`.
- A percentage render declares a positive numeric denominator, and the printed percentage
  rounds from `value * 100` at the number of decimal places the render prints. A percentage
  with no `n` is `FAILED`.
- A declared interval (`kind: "interval"` or an id ending `.ci`) is a `[low, high]` pair with
  `low < high`, and a declared `point` lies inside it.
- A declared `per_seed` list is non-empty, numeric and finite, and the stored value is its
  mean (or *is* the list, when the value is a list).
- A test statistic — `kind` in the p-value set, or an id suffix such as `.p_value` — lies in
  `[0,1]`.
- When a percentage renders a value outside `[0,1]`, the rounding check is skipped and a
  `REVIEW_REQUIRED` says why: the gate cannot tell a fraction from an already-scaled percent.

**It cannot check.** Whether the right test was used, whether multiplicity was corrected,
whether `n` is adequate, whether the seeds are representative or independent, whether the
interval method is appropriate or achieves its nominal coverage. It never infers a p-value,
a confidence interval, a variance or a sampling assumption from a number. Each of those is
`REVIEW_REQUIRED` with the reason stated on the result.

**Statuses.** `VERIFIED`, `FAILED`, `REVIEW_REQUIRED`.

**Example.** A percentage with no denominator:

```
FAILED  statistics  kernel.real  renders '20.0\\%' as a percentage but declares no
        denominator (n); a percentage with no n is a claim with no basis
```

---

## `claims` — does every sentence carry evidence, and is it still there?

**For.** The sentence is the part of a publication no number check covers. A claim must name
its measurements, hold in their context, and still be printed where it says it is.

**It checks.**

- A `waiver` with a reason is `WAIVED` and the reason is printed; a waiver with an empty
  reason is `FAILED`.
- A claim with no `metrics` is `UNBOUND` — nothing behind the sentence can be checked. A
  metric id not in the registry is `FAILED`: a typo here would otherwise fail open.
- When a claim declares a `context`, that string must appear inside each bound measurement's
  declared `context`. A measurement that declares no context conforms.
- For each rendering named in `where`, the claim's text must appear after normalisation:
  `VERIFIED` when it does, `FAILED` when it does not ("the sentence the evidence supports is
  no longer in the paper"), `UNAVAILABLE` when the file cannot be read, `FAILED` when the
  name is not a rendering `gate.json` defines.
- Identical-value flag: if three or more measurements in one block share an id stem (a block
  plus the text before the final `.suffix`) and two of them hold bit-identical values, the
  pair is `REVIEW_REQUIRED`, naming both ids and the shared value.
- A publication that registers no claims gets one `UNAVAILABLE`.

**It cannot check.** Whether the sentence is a faithful statement of the numbers it cites —
it checks that the ids exist and that the text is present, not that the text is true of
those numbers. Whether the context string being a substring of the measurement's context
means the claim holds under those conditions. Whether an identical-value pair is a
configuration bug or a real equality; that is why it is `REVIEW_REQUIRED` and not `FAILED`.

**Statuses.** All six.

**Example.** A number quoted for a different experiment:

```
FAILED  claims  c.perm:k.real  the claim is asserted in context 'permuted rows, n=10' but
        k.real is measured in context 'real rows, n=10'; the number is being quoted for a
        different experiment
```

---

## `rendering` — does the number in this place match the registry?

**For.** The defect class the package was extracted from: a number that is correct somewhere
and wrong in the cell that carries it.

**It checks.** Table cells:

- Each LaTeX `table` float is extracted, split on `&` and `\\` at brace depth zero, and
  indexed by label, occurrence, first-cell row key and column.
- A bound cell's numeric tokens must match one of the measurement's declared renderings, in
  order and with every token accounted for.
- A numeric cell with no binding and no exemption: `FAILED` — an unregistered number is a
  number nothing checked.
- A row with no binding, a float no binding registers, a label with no `\label`, a label
  count that disagrees with the registry's entry count: `FAILED`.
- A binding whose label/occurrence matches no float: `FAILED`. This is the specific hole
  that silently dropped nine cells from the reference gate.
- A registry row key the table does not have, a column the row does not have, a duplicate
  registry row key: `FAILED`. An exemption with no reason: `FAILED`. A bound metric that does
  not exist, or that declares no rendering: `FAILED`.
- The same `\label` on two floats: `FAILED` (LaTeX keeps one and the reference points at the
  other). An unparseable table: `FAILED`, not a traceback.
- A row spec carrying `exempt_row`: `WAIVED` with a reason, `FAILED` without one.

Prose:

- Every distinct numeric token in a bound file must be a declared rendering token, an
  integer measurement value, or an exemption with a reason. Anything else is `FAILED`.
- An exemption that names a `metric` with `scale` and `fmt` is not merely excused: the token
  is re-derived from the measurement and fails if the file or the registry moves. An
  exemption whose token no longer appears is `FAILED` (stale).
- A missing or empty renderings registry, or an unreadable bound file: `UNAVAILABLE`.

**It cannot check.** The meaning of a number in prose. Binding is per token, not per
argument: a registered number used in the wrong sentence passes. (Observed: moving `0.20`
into an unrelated paragraph and leaving `15.0` in the results line still reports no blocking
defect.) It cannot check numbers in files the manifest does not name, whether a row or column
header means what the registry says it means, or whether a cell's number is *described*
correctly by the prose beside it.

**Statuses.** `VERIFIED`, `FAILED`, `UNBOUND`, `UNAVAILABLE`, `WAIVED`.

**Example.** A cell printing a different value from its measurement:

```
FAILED  rendering  paper:tab:arms:zeroed:c2  paper 'tab:arms' occurrence 1 row 'zeroed'
        column 2 (header 'accuracy'): the cell prints '0.10' (0.10), but kernel.zeroed =
        0.05 renders '0.05' (declared renderings ['0.05'])
```

---

## `references` — does every citation match its registered metadata?

**For.** A citation makes two claims at once: that the key names a work with the stated
title, author and year (deterministic), and that the work supports the sentence citing it
(judgement). Only the first is checked.

**It checks.**

- Every `\bibitem` in every rendering is collected. A cited key with no registry entry is
  `FAILED`.
- The bibitem text must contain the registered first-author surname, the title's significant
  words (four characters or more, connectives removed) and the year; each absence is named.
  An arXiv identifier must be well-formed. Otherwise `VERIFIED`.
- A registry entry no `\bibitem` cites is `FAILED` (orphan); a duplicate registry key is
  `FAILED`; an evidence entry that is not an object or that quotes an empty passage is
  `FAILED`.
- Relevance is **always** `REVIEW_REQUIRED`, naming each recorded passage and locator, or
  stating that no supporting passage is recorded when there is none.
- An unreadable rendering, or a publication with no `\bibitem` and no registry, gets
  `UNAVAILABLE`.
- Online mode (`references.check(online=True)`, library only — the CLI does not expose it in
  this revision) re-fetches each well-formed arXiv id cache-first and compares title,
  first-author surname and year: match `VERIFIED`, mismatch `FAILED`, fetch failure
  `UNAVAILABLE`.

**It cannot check.** Whether the cited work supports the claim — no metadata comparison can,
and this layer never returns `VERIFIED` for relevance because that would be software
manufacturing agreement it does not have. It cannot check whether the recorded passage says
what the manuscript claims, whether the rest of the bibliographic detail (venue, volume,
pages) is right, whether an identifier resolves to the intended work beyond the strings
compared, or whether two distinct works share a title.

**Statuses.** `VERIFIED`, `FAILED`, `UNAVAILABLE`, `REVIEW_REQUIRED`.

**Example.** An invented title attached to a live identifier:

```
FAILED  references  sparsity  \bibitem{sparsity} in paper: title words ['survey', 'things',
        'authors', 'never', 'wrote'] do not appear in the bibitem text
        (registry title: 'A Survey of Things the Authors Never Wrote')
```

---

## `corrections` — is a withdrawn value still printed as current?

**For.** A withdrawn value must be able to appear in a corrections paragraph and nowhere
else. The rule is paragraph-scoped, not document-scoped, so the same digits can be
`VERIFIED` in the correction and `FAILED` in the results section.

**It checks.**

- A correction with no reason: `FAILED`. A correction that withdraws nothing: `UNBOUND`.
- A `replacement` naming a measurement that does not exist: `FAILED`. A withdrawn id that
  does not exist: `FAILED` — a typo here withdraws nothing at all.
- A withdrawn id still named in a claim's `metrics`: `FAILED`, because the claim is now
  unsupported.
- A withdrawn measurement that declares no rendering: `FAILED` (the gate cannot prove it is
  not printed).
- Per rendering, paragraph by paragraph: a paragraph containing a withdrawn rendering form
  and none of *void, voided, invalid, withdrawn, retract\*, superseded, correct(ed|ion|ions),
  defect\*, bug\*, errata, erroneous, obsolete* is `FAILED`, and the offending paragraph is
  quoted. If the form appears only in correction paragraphs, or does not appear at all,
  `VERIFIED`.
- No readable rendering: `UNAVAILABLE`. No corrections registered: `UNAVAILABLE`.

**It cannot check.** Whether the correction is complete or honest, or whether the correction
paragraphs cover everything from a voided run: only the declared renderings of declared
withdrawn ids are searched. A withdrawn value re-spelled differently — rounded to fewer
places, or printed as a percentage — does not match, and a paraphrase that does not contain
the digits is invisible.

**Statuses.** `VERIFIED`, `FAILED`, `UNBOUND`, `UNAVAILABLE`.

**Example.** A withdrawn value printed as a current result:

```
FAILED  corrections  corr.1:k.zeroed_void@paper  paper: the withdrawn value of
        k.zeroed_void ('0.1543') appears as current in 1 paragraph(s) that name no
        correction: 'The zeroed arm reaches 0.1543 of the items, which is the best arm.';
        a withdrawn value may appear only where the prose says it is void, invalid,
        withdrawn, retracted, superseded, corrected, defective, buggy or errata
```

---

## `protocol` — is every number traceable to a recorded rule?

**For.** Pre-registration is a record a reader can inspect: which rule governed which number,
and whether the rule changed before or after the measurement.

**It checks.**

- Every record carries `id`, `rule` and `pre_registered_before`; a missing field is
  `FAILED`. A duplicate record id is `FAILED`.
- `public` must be `true`; anything else, including absence, is `REVIEW_REQUIRED` with the
  reason spelled out: an unpublished decision record cannot be checked by a reader.
- `amended` must be a boolean. An amendment needs its text, a boolean
  `amended_before_measurement` and a `date`; a missing one is `FAILED`. An amendment declared
  as following the measurement is `REVIEW_REQUIRED` — a post-hoc rule change is a scientific
  problem, not a formatting one.
- Every registered measurement either traces to a record that names it (`VERIFIED`, linkage
  only), is marked exploratory or carries a `review` note (`REVIEW_REQUIRED`), or traces to
  nothing (`REVIEW_REQUIRED`, named individually).
- A registry with no records gets one `UNAVAILABLE`.

**It cannot check.** Whether the rule actually preceded the measurement — the gate can read a
field that attests it and cannot check the field's truth. Whether the rule was a good one,
whether the published record matches a private decision log, or whether a post-hoc amendment
invalidates the result that depends on it.

**Statuses.** `VERIFIED`, `FAILED`, `UNAVAILABLE`, `REVIEW_REQUIRED`.

**Example.**

```
FAILED  protocol  p1  protocol record 'p1' is missing ['pre_registered_before']:
        pre_registered_before must describe what had not yet been measured, otherwise the
        record is a retrospective description
```

---

## `invariants` — is a number arithmetically possible?

Every other layer asks whether a value follows from its receipt, its rendering or its claim.
This one asks whether the value is the kind of quantity it says it is. A rate of 135 per
hundred tool calls can be bound perfectly to a receipt that reproduces; it is still not a
rate. Two successive analyses of the same publication shipped such numbers, and no binding
layer could see it.

What it checks, without domain knowledge:

- a `fraction` lies in [0, 1], a `percent` in [0, 100], a `per 100 ...` rate in [0, 100];
- a rate declares a positive denominator;
- a count is a non-negative integer, so a run cannot number two and a half;
- a declared `bounded_by` holds: this value is no greater than the named measurement's, so a
  subset cannot exceed its superset.

What it cannot check, and says so here: **whether a rate's numerator and denominator cover
the same population.** That defect — a 40-turn numerator over a 20-turn denominator — passes
every rule above, because each number is individually legal. Only an analysis-level test
over the data catches it, which is why the publication that motivated this layer carries
end-to-end tests that run synthetic sessions through the aggregation.

A measurement whose unit is neither a rate nor a count, and which declares no `bounded_by`,
is `UNAVAILABLE`: this layer cannot bound it, and silence is not a pass.

## `hygiene` — does the published tree disclose what it should not?

This layer exists because a publication can verify perfectly and still be unsafe to
publish. It applies the literal regular expressions it is given to the files it is told to
scan, and it reports every match with the author's own reason for forbidding it.

The registry (`registries.hygiene`) is a `forbid` list of `{id, pattern, why}` and an
optional `allow` list of `{path, why}`, a `scan` selection from `renderings`, `receipts`,
`registries` and `globs`, and the `globs` themselves. Default scope is renderings and
receipts; registries are opt-in because several of them legitimately carry paths.

- A rule without `why` is a `FAILED`: a prohibition nobody can review is not a policy.
- An `allow` entry without a reason is a `FAILED`, and an `allow` that names nothing in
  the tree is a `FAILED` — a stale exception excuses whatever is written next.
- The hygiene registry is never scanned against its own patterns, because it has to
  contain them.
- **A published registry discloses the literals it names.** Forbidding
  `acme-internal.example` prints that hostname in the registry a reader downloads. A
  publication that must forbid a *specific* private value declares it under
  `private_forbid` instead: `{path, why}`, where `path` is expanded with `~`, resolved, and
  must lie **outside the publication root** — a copy inside it is published by definition
  and is a `FAILED`.
- Private rules are applied to the same scan targets as published ones, and a private file
  that is missing reports `UNAVAILABLE` ("nothing was searched for"), never a pass. A
  private entry without a reason is a `FAILED` like any other.
- A private match never prints what it matched: the report names the rule id, the reason
  and the line, and substitutes `[REDACTED]` for the matched text, because the report of a
  publication is itself publishable.
- Binary files are `UNAVAILABLE`, not `VERIFIED`: a text pattern did not look for it.
- No registry means `UNAVAILABLE`, never a pass.

What it cannot do, and says so here rather than in a footnote: **it reads the tree, not
the history.** A path deleted in the latest commit is still in the git history, and no
layer of this package can see it. Scrubbing history is a pre-publication operation. Run
it, then verify with `git log -p | grep` over the range you are about to publish.

What it also cannot do: decide what should be forbidden. A pattern that is too narrow
passes, and the report will say only that N patterns found no match. The list is a
judgement, and the layer's value is that the judgement is written down where a reader can
disagree with it.

What it cannot do even with `private_forbid`: keep a value out of a redaction *script* that
the publication chooses to ship. A script that substitutes a literal must contain it, and an
`allow` entry naming that script excuses it from the scan. The pattern to avoid is the one
that produced this feature — a published exporter and a published registry both carrying the
values they exist to remove. Keep the dictionary private, ship the mechanism, and let
`private_forbid` hold the list.

## `release` — is the published tree the tree that was pinned?

**For.** The last arrow of the chain: what a reader downloads must hash to what the release
recorded.

**It checks.**

- No `release.manifest` in the manifest: one `UNAVAILABLE` — "not configured" is not a pass.
- A release manifest path that escapes the publication root: `FAILED`. A manifest named but
  absent: `UNAVAILABLE`. Unparseable or non-object: `FAILED`.
- `revision` present in both `gate.json` and the release manifest and equal, else `FAILED`.
- Per listed file: path inside the root, digest 64 hexadecimal characters, file present
  (`UNAVAILABLE` when it is not, e.g. a partial clone), and hashing to the recorded value
  (`FAILED` with both digests when it does not).
- Every file under a directory the release controls but does not list: `REVIEW_REQUIRED`,
  one per file. Unchanged files are fine to omit, but a reader cannot tell an
  omitted-because-unchanged file from a new, unreviewed one.
- A revision named in `supersedes` that no tag, revision or archived file makes retrievable:
  `FAILED` — a correction that deletes the thing it corrects is not a correction.

**It cannot check.** That a tag or archived path really contains those bytes: retrievability
is established from strings the manifest records, not by fetching anything. Nor whether a
copy published elsewhere is this tree, or whether the digests were recorded before
publication.

**Statuses.** `VERIFIED`, `FAILED`, `UNAVAILABLE`, `REVIEW_REQUIRED`.

**Example.**

```
FAILED  release  paper/main.tex  'paper/main.tex' hashes to d922e394…, the release manifest
        records 0000000000000000000000000000000000000000000000000000000000000000: the
        published file is not the file this release pinned
```

---

## The mutation corpus is not a layer

`research_gate/mutation/defects.py` holds the ten defects this package was built from, each
with the layer that must catch it and the statuses that count as detection. `research-gate
mutate` copies a publication to a temporary directory, applies each defect, reruns every
layer and prints `DETECTED`, `UNDETECTED` or `NOT_APPLICABLE`.

It is not in the layer list: `research_gate/layers/__init__.py` registers no `mutation`
layer, and a manifest that declares `"mutation"` in `layers` is reported `FAILED` as an
unknown layer. (`docs/ARCHITECTURE.md` lists `mutation` in its layer table, so a reader
meeting both documents should note that the manifest value has no module behind it.)
Detection is a property of the whole gate, measured from outside it, not a check that a
publication runs.

## What these layers do not add up to

Ten layers of structural agreement are not a scientific result. They cannot establish that
an experiment happened, that a test was well chosen, that a citation is relevant, or that a
sentence is a faithful reading of the numbers behind it. That list, with what would change
our mind about the framework's value, is [`LIMITS.md`](LIMITS.md).