# Contributing

Contributions are accepted to three things: a layer (a new check), a defect in the mutation
corpus, and the documentation. The rules below exist because the package's entire claim is
that a status means something specific; anything that loosens a status devalues every other
one.

## Ground rules

- **Deterministic only.** No clock, no randomness, no third-party imports in
  `research_gate/`, and no network unless a caller asks for it explicitly (the arXiv re-fetch
  is the only such path, and it is off by default). The runtime is the standard library and
  nothing else, so a fresh clone runs the gate offline. Two runs over the same tree must
  produce the same results.
- **No model in the pass path.** A model may propose a binding; the proposal is written to a
  registry as data and checked deterministically afterwards. No layer may call a service or
  infer a status from prose.
- **Never raise on a data defect.** A malformed registry, an unparseable table, a missing
  file, a hostile type — all of those are results, not tracebacks. `run_layers` converts an
  escaping exception into one `FAILED` naming the layer, which keeps a broken checker from
  looking like a clean one; the layer should still catch its own data defects, because only
  the layer can name the subject that broke.
- **A layer that reports `VERIFIED` for something it cannot check is a bug.** This is the one
  review standard everything else follows from.

## Adding a layer

1. **Write `research_gate/layers/<name>.py`** exposing the module-level constants and the
   entry point:

   ```python
   LAYER = "<name>"

   def check(publication, **_opts) -> list[Result]:
       ...
   ```

   `run_layers` calls `check(publication)` with the publication and nothing else, so every
   option needs a default. Return `Result(layer, subject, status, detail, evidence)` from
   `research_gate.status`. `subject` is a stable identifier a reader can act on — a
   measurement id, a claim id, a `bibitem` key, a `rendering:label:row:column` path — and
   `detail` must name both sides of a disagreement when the status is `FAILED`. A failure
   that does not say what disagreed is not actionable.

2. **Register it** in `LAYER_MODULES` and `ORDER` in `research_gate/layers/__init__.py`,
   cheap and structural layers first. Also add the name to the `layers` enum in
   `research_gate/schema/gate.schema.json`, or the schema layer will reject a manifest that
   declares it.

3. **Choose the status that is true, not the one that is convenient.**

   | status | when |
   |---|---|
   | `VERIFIED` | a deterministic check ran and agreed, for this subject |
   | `FAILED` | a deterministic check ran and the evidence or the rendering disagreed |
   | `UNBOUND` | the subject exists but names no evidence that could be checked |
   | `UNAVAILABLE` | the check could not run — a missing file, an inaccessible source |
   | `REVIEW_REQUIRED` | the property needs human or scientific judgement; name the item and say what the judgement is |
   | `WAIVED` | a documented exception with a non-empty reason, printed in the report |

   `UNAVAILABLE` and `REVIEW_REQUIRED` are not failure states and must not be used as a
   softer `FAILED`. `VERIFIED` is not a default: if the layer did not compare two things and
   find them equal, it has not verified anything.

4. **Declared but empty is `UNAVAILABLE`.** A publication that registers nothing for your
   layer must still produce at least one result saying that nothing was checked. Silence
   reads as a pass in every report, and that is the failure mode this project exists to
   remove.

5. **Test it** in `tests/test_<layer>.py`: a clean fixture that verifies, one test per failure
   mode with the exact message or subject asserted, and a malformed-input test that asserts
   the layer does not raise (see `test_rendering.py::test_the_layer_never_raises_on_a_malformed_registry`
   and `test_references.py::test_hostile_registry_types_never_raise`). Fixtures live under
   `tests/fixtures/<name>/` as small publication directories with their own `gate.json`.

6. **Document it** in `docs/LAYERS.md`: what it is for, the enumerated checks, what it cannot
   check, the statuses it produces, and one example with the exact message shape. A layer
   whose limits are not written down is a layer whose results will be over-read.

## Adding a defect to the mutation corpus

The corpus is in `research_gate/mutation/defects.py`. Each entry is

```python
Defect(id, layer, description, mutate, detectable_by=(Status.FAILED,))
```

where `mutate(root: Path) -> bool` edits a publication copy and returns `True` if it changed
anything. Use the existing `_edit_json` / `_edit_text` helpers: they return `False` when the
target is absent, which is what makes `mutate` report `NOT_APPLICABLE` instead of a false
success.

**The rule for admitting a defect: it must be one that actually occurred, or one that could
plausibly occur in this authoring process — never one invented to flatter the verifier.** A
corpus of defects chosen because the gate already catches them measures nothing. State in the
docstring where the defect was found, or the concrete mechanism by which it occurs. The
existing entries name the publication, the commit and the observed failure; `table.cell-value`
even documents why the previous gate could not see it.

Two further rules:

- **`detectable_by` is a claim about the gate, so widen it only with a reason.** The default
  is `(FAILED,)`. `arms.identical-controls` accepts `REVIEW_REQUIRED` as well because two
  arms holding the same number can be a real equality and the gate must not fail it.
- **A defect that is not caught is a finding, not a corpus edit.** If your new defect goes
  `UNDETECTED`, the next commit is a check that catches it, or a documented limit in
  `docs/LIMITS.md`. Weakening the defect until the gate passes defeats the purpose of the
  corpus.

Add a test that the defect applies and is caught on at least one fixture, and list it in the
table in `docs/ARCHITECTURE.md` and on the landing page.

## Test expectations

```bash
python3 -m pytest tests -q
```

The suite is fast (about a second), builds the publications it mutates under
`tmp_path`, and never touches the network — the references layer takes an injectable `fetcher`
for exactly this reason, and its tests assert that the default path fetches nothing. Runtime
code imports nothing outside the standard library; `pytest` is the only test dependency. A
pull request that adds a runtime dependency will be asked to remove it.

## Review standard

A change is merged when all of the following hold.

- Every status the code can produce is one the layer has demonstrated in a test.
- No `VERIFIED` is produced for a property the layer cannot mechanically check. The canonical
  case is the references layer: citation relevance is always `REVIEW_REQUIRED`, because a
  `VERIFIED` there would be "software manufacturing agreement it does not have".
- Every `FAILED` message names the subject and both sides of the disagreement.
- Every `WAIVED` carries a non-empty reason, and the reason is printed by the report.
- The layer's limits are in `docs/LAYERS.md`, and any limit that affects what a reader may
  conclude is in `docs/LIMITS.md`.
- Nothing writes to the publication tree (the opt-in arXiv metadata cache is the one
  exception), and nothing blocks on `UNAVAILABLE` or `REVIEW_REQUIRED`.

If a change makes the gate stricter in a way that would have blocked an already-published
revision, say so in the pull request. A new check that fails a real publication is evidence
about the publication and about the check, and both need to be recorded rather than tuned
away.