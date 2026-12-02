# AGENTS.md — research-gate

Deterministic verification of the evidence behind a research publication. You are in the tool,
not in a publication that uses it.

## Commands (run from the repository root)

```bash
python3 -m pytest tests -q                       # 296 tests, ~7 s, the gate for any change
python3 -m research_gate.cli check examples/nr-001        # exit 0, no blocking defect
python3 -m research_gate.cli check examples/report-001    # exit 1, 18 findings, by design
python3 -m research_gate.cli check examples/report-002    # exit 0
python3 -m research_gate.cli mutate examples/nr-001       # 10/10 defects detected
python3 -m research_gate.cli coverage examples/nr-001     # the items that need a human
python3 scripts/convert_nr001.py --check          # a converted example has not drifted
python3 scripts/convert_report001.py --check
python3 scripts/convert_report002.py --check
python3 scripts/make_map.py --check               # docs/MAP.md is current
```

Exit codes are the contract: **0** clean, **1** blocking defect, **2** manifest error. Every
reading command (`check`, `report`, `coverage`) honours them.

## Where things are

`docs/MAP.md` is a generated index: every module with its purpose, every doc, every example, and
a "where to look" table. Read that instead of listing the tree. Do not edit it by hand; run
`scripts/make_map.py`.

## The rules that are not obvious

- **One layer, one module.** A layer's rules live in `research_gate/layers/<name>.py`, and its
  module docstring states what it checks **and what it cannot**. That second half is a
  requirement, not a courtesy: a layer that does not say its limit gets read as a guarantee.
- **Add a layer and five documents change in the same commit**: `README.md` (layer matrix),
  `docs/ARCHITECTURE.md` (layer table), `docs/SCHEMA.md` (its registry), `docs/LAYERS.md` (its
  section), `docs/LIMITS.md` (its limit). Two layers shipped without this and were invisible to
  anyone reading the docs. There is a test that the docs enumerate `ORDER` exactly.
- **The examples are generated.** `examples/*` come from `scripts/convert_*.py` against a source
  publication. Editing an example by hand fails its converter's `--check` and its own tests. Fix
  the converter, or fix the source, then regenerate.
- **Never raise on a data defect.** A malformed registry, a refused derivation, a duplicate id —
  each is a `Result` with a status, never an exception. `run_layers` converts a raising layer to
  `FAILED`, so a crash is visible, but a layer that raises has still failed its contract.
- **No model in the pass path.** Derivations are evaluated by an AST allow-list. Nothing in
  `check` may consult a network or a model. `--online` is the one exception and it is opt-in,
  fetches citation metadata only, and reports `UNAVAILABLE` when it cannot reach the API.
- **Do not weaken a rule to make an example pass.** If a real publication cannot be expressed,
  that is a finding in `docs/RETROFIT-*.md`, not a waiver. report-001 failing 18 checks is the
  artifact working.
- **`REVIEW_REQUIRED` and `UNAVAILABLE` do not block, and that is deliberate.** A gate that
  blocks on "a human should look at this" gets turned off. Every report prints the counts, so no
  reader can quote a bare pass.

## Boundaries

- Do not edit `tests/` to match a broken implementation. Say which side you think is wrong.
- Do not add publication-specific logic to `research_gate/`. A publication's shape belongs in its
  registries.
- Do not put a framework rule in a converter. Converters translate; the layer decides.
- Before claiming a state of this repository, read it: `git fetch -q && git log --oneline -3
  origin/main`. Other sessions push to `main`.

## If you are dispatching subagents

Read `/home/user/skills/agent-dispatch.md`. The short version: recon and put paths in the brief;
name the destination and the prohibition; require a written artifact at each checkpoint; state
that a waiver which silences a failure is not a waiver; ask for a report that cites commands, and
re-run the claim rather than trusting it.
