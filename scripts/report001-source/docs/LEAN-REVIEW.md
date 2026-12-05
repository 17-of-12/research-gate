# LEAN-REVIEW — independent inspection of the verification artifacts

**Scope.** What Qwen 4.19-era Lean code actually establishes, what was independently reproduced on this machine on 2026-11-28, what is recorded evidence only, and where the boundaries of the checking lie.

**Claim vocabulary** follows the project's own standard: `proved_symbolic`, `proved_concrete`, `tested`, `refuted`, `unsupported`, `timeout`, `not_attempted`, always with scope and artifact.

---

## 1. What was reproduced, by me, today

Not read from a log — executed.

```
tmp/venv-lark/bin/lark verify kernels/g_dsp_zero_state/certificates/lark/kernel.loom \
  --reference .../reference.py --task .../task.json --output [home]verify-out \
  --lean [home].elan/toolchains/leanprover--lean4---v4.19.0/bin/lean --timeout 900
```

| field | value |
|---|---|
| exit status | 0 |
| verdict | **`"status": "verified"`** |
| attempts | `[{"attempt": 1, "accepted": true}]` |
| obligations | 6 |
| model profile | `scalar-v1`, model sha256 `3e36db60…` |
| files pinned by hash | `Main.lean`, `kernel.loom`, `reference.py`, `task.json` |
| mutable buffers | `[]` |

**Verdict on the integration claim: `proved_concrete`, independently reproduced.** The certificate verifies on this machine from the shipped artifacts, in one accepted attempt, with the toolchain pinned in the repository.

## 2. What the six obligations actually discharge

This is the part that a casual reading of "certificate verified" would miss, and the generator itself reports it. Each obligation records its mode and, where the mode is weaker, a refusal note:

| obligation | mode | theorem | refusal recorded by the checker |
|---|---|---|---|
| `loom-structural-shape` | structural | — | none |
| `trace_equality` | computed | `LarkCertificate.htrace_unit` | "proved by `rfl` over the full launch (Lean evaluates the 256-thread execution and compares it with `traceData`); **not a structural derivation**" |
| `bounds_in_allocation` | **exhaustive** | `LarkCertificate.bounds_in_allocation` | "decided in a single pass over the 256 concrete accesses (offset < buffer size); **no structural bounds lemma is cited**" |
| `coverage_exactly_once` | structural | `LarkCertificate.coverage_exactly_once` | none |
| `race_free` | structural | `LarkCertificate.race_free` | none |
| `segment_equivalence` | structural | **`LarkCertificate.value_matches_spec`** | none |

Two consequences, both of which belong in the paper and neither of which was in it.

**2.1 Bounds is exhaustive, not structural.** `bounds_in_allocation` is established by enumerating the 256 concrete accesses of this launch shape. That is a real proof about this shape and nothing more: it does not carry to another tile geometry, and no structural bounds lemma is invoked. A reader who takes "bounds proved" to mean "bounds proved for the kernel family" is over-reading it. The checker says so in its own refusal field.

**2.2 `trace_equality` is `rfl` over an evaluated execution.** Lean evaluates the 256-thread execution and compares the result with a recorded trace. That is a computation, not a derivation, and again the checker labels it.

So the honest summary of this certificate is: **three structural obligations, one exhaustive enumeration over a concrete shape, one computation, and one structural obligation discharged by the session's theorem.** That is a stronger result than "we ran some tests" and a weaker one than "the kernel is proved correct".

## 3. Axiom dependencies

From my own run's `axiom_audit` field, 43 declarations audited in this certificate, three distinct axiom sets observed:

| axiom set | meaning |
|---|---|
| `[propext, Quot.sound]` | includes `LarkCertificate.value_matches_spec` |
| `[propext]` | a handful of list lemmas (`rowMajorList_succ`, `rowMajorList_length`) |
| `[propext, Classical.choice, Quot.sound]` | index lemmas that use classical reasoning (`rowMajor_inj`, `rowMajorList_nodup`) |

**The session's theorem depends on exactly two axioms**, `propext` and `Quot.sound`, and does not use `Classical.choice` even though the allowlist permits it. That is a genuine property of this theorem, verified by execution rather than read from a report.

**The allowlist, precisely.** `WaveTheorem/Checks/AxiomAudit.lean` defines `allowedAxioms := [propext, Classical.choice, Quot.sound]` and fails the build on anything else; the rule's teeth are aimed at `native_decide`, which introduces a per-theorem axiom. Independently, `nanoda-check.sh` permits a fourth name, `Lean.trustCompiler`. The earlier draft of the technical report said `Classical.choice` was prohibited, which was wrong and is corrected in revision 3.

**An audit-coverage boundary worth stating.** The project's `AxiomAudit` trusted list holds **236 declarations and none of them is a `LarkCertificate.*` theorem**. The session's theorem is audited by the *certificate generator's* audit (the 43 declarations above), not by the project's own audit list. Two audit surfaces exist and they do not overlap. Nothing is wrong with that, but a reader who assumes "the project audits its axioms" covers the certificate would be mistaken.

## 4. What was created in the session, and what was inherited

Git is the authority, and the timeline is tighter than the paper implies.

| commit | local time (UTC-5) | lines | `^theorem` count | what |
|---|---|---:|---:|---|
| `5e6c4c3` stage 1 | 07:51 | 347 | 12 | module created: list/warp-span/tiling arithmetic |
| `279084e` stage 2 | 08:26 | 731 | 21 | lane store, lane fill steps |
| `a5298cf` stage 3 | 08:49 | 833 | 25 | fuel-generalized lane lemmas |
| `e5ddc01` stage 4a | 09:13 | 980 | 30 | lane-list level |
| `7140b10` stage 4b | 09:53 | 1,225 | 33 | warp level |
| `466c26f` stage 4c | 10:29 | 1,454 | 36 | warp list |
| `275569b` stage 5a | 10:48 | 1,706 | 43 | block level |
| `ca5ccf6` stage 5b | 10:57 | 1,820 | 44 | block list |
| `c9a912a` stage 5c | 11:02 | 1,913 | 45 | grid level |
| `a4fe0b5` stage 6a | 11:15 | 1,975 | 46 | extraction (`extract_fill`) |
| `079e1c0` stage 6b | 11:35 | 1,975 | 46 | rendering theorem `value_matches_spec` |
| `034d07a`, `1e12ac5` | 11:47, 11:55 | 1,975 | 46 | obligation bound to the theorem; lint |

The session began at 11:51:42Z = **06:51 local**, and ended at 21:06:50Z = **16:06 local**. Every one of the twelve commits above falls inside that window; the first landed 60 minutes in and the last 11 minutes before the end.

**Created in-session:** the entire `Lark/ZeroStateValue.lean` module — 1,975 lines, 46 public theorems plus 8 private theorems and lemmas (54 declarations total, matching the figure quoted in the report), zero `sorry`, zero `admit`, zero `axiom` declarations, zero `native_decide`; plus 107 lines in `loom_structural.py` and 23 in `certificate.py` for the rendering and obligation binding.

**Inherited:** the design note (`docs/35`), which specifies the lemma ladder, the route that times out, and the two approaches that do not work; the structural certificate half that verified in 18.6 s before the session; and the entire verification toolchain.

So the accurate attribution is: **the session implemented a specified design end to end and produced 54 proofs, on a route it did not choose.** The intellectual scaffolding was human and prior; the formalisation was the session's. That distinction is the one a reviewer will test, and it is stated here rather than defended.

## 5. What was not reproduced, and is therefore recorded evidence only

| claim | status here |
|---|---|
| certificate verifies in 18.272 s | **not reproduced.** My run was not instrumented for duration. The figure is the session's own measurement and should be quoted as such. |
| challenge comparator 5/5 | **not reproduced.** The comparator is a separate script; its run is in `qwen-final/logs/challenge.txt`. |
| patch re-proves from a pristine upstream base | **not reproduced.** Would require a clean clone at the base commit plus a full build; the patch and base commit are shipped, and the reproduction note describes the steps. |
| full regression gate exit 0 | **not reproduced.** Gate output is recorded; the gate's own inputs include out-of-tree state. |
| 92 + 22 + 58 tests pass | **not reproduced.** Recorded. |
| `nanoda` independent re-check with sabotage control | **not reproduced.** Recorded in the gate log. |

One reproduction is enough to change the status of the central claim from "reported" to "verified here", and it did. The others remain exactly what the report says they are.

## 6. Boundaries of what this certificate proves

Compiled from the checker's own scope and assumption lists, not from interpretation:

- **Bounded concrete shapes only**: one-dimensional launches at the demo shape; not a family.
- **Scalar arithmetic only**: float32 buffers, scalar `+ - * max`; "no PTX, tensor-core collectives" appear in the scope list.
- **Trusted beyond the kernel**: Lean 4.19.0 and its kernel; the pinned scalar GPU machine model and its per-operation definitions; the Python CUDA/HIP parser, the fixed lowering, and the token read-back formatter; the Python PyTorch AST formalisation of the reference module.
- **Not attempted**: `preserves_outside`, declared `not_attempted` in the manifest.
- **No statement about compiled machine code.** The certificate reasons about a modelled machine; the device is covered by the L1/L2/L3 ladder, and the card remains the only authority on speed.

The `bounds_in_allocation` and `trace_equality` modes from §2 belong on this list too: one is an enumeration over a concrete shape, the other a computation.

## 7. What this review changes in the report

1. **§10 gains an obligation table with modes and refusals.** "Verified" without the mode breakdown overstates the bounds result.
2. **Axiom claim corrected** in revision 3: allowlist is three axioms including `Classical.choice`; the two-axiom footprint is a property of this theorem, verified by execution.
3. **Attribution sharpened**: 54 proofs implemented in-session against an inherited design; the report already credits the design note, and §4 now says which lines are the session's.
4. **Audit coverage stated**: 236 declarations in the project audit, none from the certificate; the certificate carries its own 43-declaration audit.
5. **Reproduction status stated per claim**: one thing reproduced, six recorded. The distinction is in the paper rather than in a reader's assumption.

## 8. Friction

**Unclear directions.** The instruction "reproduce the verification results where possible" does not say whether to install a toolchain. I used the pinned one already in the repository (`tmp/venv-lark`, elan 4.19.0) rather than installing anything, which reproduced the verdict but not the timing.

**Surprising defaults.** `lark verify` without arguments prints a usage error but exits 0, so a shell `&&` chain would treat a malformed invocation as success. Worth knowing for anyone scripting the check.

**Missing tooling.** There is no recorded wall-clock for a verification run in the logs, so the report's 18.272 s cannot be checked against anything. A `time` wrapper in the run harness would make that claim auditable; it does not exist today.
