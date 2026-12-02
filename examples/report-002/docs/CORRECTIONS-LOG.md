# Corrections Log

## 2026-11-25 — E8 sandboxed counterfactual: first gated result voided (replaced by the sandboxed re-run)

**Report-002, section: E8 — the counterfactual.**

**What was measured originally:** the first gated measurement of the case vs withheld
counterfactual on the difficulty-gated fixtures, run with per-episode workspaces as siblings
under one run root and no bound on the agent's filesystem view.

**The result as first made:** case arm wins 15 of 18 paired episodes, p = 0.0005 (two-sided
exact sign test over the pooled non-tied pairs).

**What was wrong:** the control arm was not controlled. An audit of that run found
withheld-arm agents leaving their workspace: at least 2 of 18 withheld episodes are provably
contaminated (one ran the other arm's `./run-tests` and sqlite-dumped the other arm's cases
table, i.e. read the very case the experiment was meant to withhold; a second read another
arm's run root directly). Nothing bounded what the remaining 16 withheld episodes could have
seen. The root cause was structural, not accidental: the case text existed on disk during
withheld episodes (fixture `case.json` files, harness scripts, archived run roots under the
same home tree), and the sandbox boundary did not yet exist.

**The void:** the 15-of-18 / p = 0.0005 result is void and must not be cited. It is recorded
here because the audit that killed it is part of the contribution: an unisolated control arm
is not a control arm.

**How the fix was applied:** every episode now runs inside bubblewrap
(`--die-with-parent --unshare-pid --unshare-ipc`; read-only binds of `/usr /bin /sbin /lib
/lib64 /etc /proc /dev`; tmpfs `/tmp`; the episode workspace as the only writable path,
mounted at `/work` with `HOME` inside it). Four documented additions: the user's python
site-packages bound read-only (pytest lives there, not in `/usr`); the pi agent's own program
files bound read-only; a verbatim copy of the model provider extension into the sandbox home
(without it the agent cannot reach the model under test); `--clearenv` with an explicit
minimal environment so no host variable leaks in. A mandatory sandbox-check episode runs
before any measurement and must show the case file unreachable (`ENOENT`), the home tree
absent, the root filesystem allowlisted, and `/tmp` episode-only. All pre-fix run roots
containing case text were deleted; the session records of the voided run are retained as the
audit trail.

**What replaces it:** the sandboxed measurement in `data/e8-sbx-measure.jsonl` (12 pairs over
the two admitted fixtures, 24 episodes, both arms, interleaved): case arm 12/12 recovered,
median 10.5 steps; withheld arm 6/12, median 26 steps (censored at the 25-call budget);
pooled sign test 12 wins / 0 losses / 0 ties, p = 0.00049. Recompute with
`bin/summarize_e8.py`, which asserts `sandboxed == true` and `contaminated == false` on every
record.

**Known residual risk:** the leak scan is now line-anchored (a rendered block header starts
at column 0; sqlite schema dumps emit unqualified DDL at column 0; the ledger engine's own
source contains the header indented and `CREATE TABLE IF NOT EXISTS` qualified, so reading
the engine source alone is clean). Both directions were verified: a synthetic real leak
still trips the scan; an episode that only read engine source is clean with zero injected
bytes. The first version of the scan false-positived on engine source; that false positive is
documented in the source notes and does not affect any retained result.


## 2026-11-19 — E5 classification pilot table: first-match numbers withdrawn (table rebuilt with the shipped extractor)

**Report-002, section: E5 — the offline evidence (Table 2 of the paper).**

**What was measured originally:** a 5-arm classification table (majority, exact normalised
signature, char-4 TF-IDF on the whole log, char-4 TF-IDF on the signature, dense embeddings
of the signature on a 300M NPU model) in which the embedding arm separated from the lexical
arm decisively: 88.7% vs 75.8% on the random split (a 13-point gap).

**What was wrong:** the signatures in that table were produced by the \emph{first} extractor
variant (first anchored diagnostic line). The extractor was later changed to the terminal-
exception-line variant that ships with the contract, which produces different (longer, more
distinguishing) signatures. The 88.7 / 75.8 cells were measured with the earlier extractor
and do not reproduce under the shipped one: with the shipped extractor the lexical and
embedding arms tie at 71.0% (random) and separate by 4.2 points (temporal, 75.0 vs 70.8,
unadjusted and not significant at n = 48). The method changed after the fact and the old
numbers were left in the table.

**The void:** the 88.7% and 75.8% cells (and any claim that embeddings beat lexical
retrieval on this task) are withdrawn and must not be cited.

**How the fix was applied:** the full table was re-measured with the shipped extractor on the
same corpus, splits and seed (seed 7): 180 labelled failures, 17 classes with at least five
examples, 62 random / 48 temporal test cases. The replacement table is in
`data/e5-corrected.json` and Table 2 of the paper. The re-measurement's own caveat is kept:
it is a pilot (one operator's corpus, one seed), and its consequence for the contract is
that retrieval ships lexical (BM25 + containment floor) with an optional embedding reranker —
the embedding arm is not justified by this data.

## Entry 4 — 2026-11-30 — Revision 2: seven reviewer-verified methodological defects fixed

(Entry 1 is the E8 voided result above, entry 2 the E5 withdrawal; entry 3 unused.)

**Report-002, whole paper.** An external reviewer raised seven issues, all confirmed
against the manuscript and the data. `paper/REPORT-002-v1.tex` is kept in place as the
superseded revision; `paper/REPORT-002-v3.tex` is the revision that fixes all seven, plus
tightened contamination language. Every changed number is recomputed from `data/` (and,
for the token cost, from the raw session JSONLs) and asserted by
`bin/check_numbers.py`.

**1. Equivalence overclaim (S4.5, abstract, conclusion).** Revision 1 said the retrieval
arm "matched the oracle arm ($p = 0.39$)" and called it "the equivalence we wanted,
stated with its n." No significant difference was detected; at $n = 6$ per task that is
not evidence of equivalence. The paper now states the bounded claim: on 12 paired
differences the two-sided exact sign test reaches $p < 0.05$ only when at least 10 of the
12 fall in one direction ($p = 0.039$ at 10/2), so the honest statement is that the
oracle-to-retrieval gap is smaller than this design can resolve. The same discipline was
applied to the other places implying equality (the pilot-table caption's "tied, not
separated" and S3.2's "ties the ~1-ms lexical arm").

**2. Missing test for the recovery endpoint (abstract, Table 1(c), S4.4).** The headline
$p = 0.00049$ covers the paired tool calls only. The recovery endpoint (12/12 vs 6/12)
is now reported as its own endpoint: 6 discordant pairs (case recovered, withheld did
not), 0 in reverse; exact two-sided McNemar/binomial $p = 0.03125$. The paper states that
the two endpoints test different things (budget spent vs task solved) and that the
tool-call test is the primary.

**3. Correct lookup vs actual delivery (S4.5, Table 1 caption).**
`retrieval_correct: 12/12` is a signature lookup against the seeded database, not a
delivery measurement. The data show injection in 11 of 12 retrieval episodes
(`injected_bytes` = [780, 824, 780, 824, 0, 824, 780, 824, 780, 824, 780, 824]); the
zero-injection episode (task4, pair 2) still recovered. The paper now reports three
quantities separately — correct seeded lookup 12/12; delivered to the agent 11/12; and
the attribution note that the zero-injection episode resolved without memory, so the
retrieval arm's median is not attributable to memory in every episode — plus the
sensitivity line "excluding it, the retrieval arm recovered in 9 of 11."

**4. Inconsistent tie handling (S4.2, task5 hardened variant).** Revision 1 reported
$p = 0.688$ "with ties kept" for 4 wins / 0 losses / 2 ties, contradicting the paper's
stated convention (exact two-sided sign test over non-tied pairs), under which the value
is $p = 0.125$ ($2/2^4$). The paper now reports $p = 0.125$ under the stated convention
and states that the earlier value counted the two ties among the six pairs — a different
tie treatment — and is withdrawn. The string "0.688" is now barred from the TeX by
`bin/check_numbers.py`.

**5. Recovery accounting undefined (S4.1, new Table 2, S6).** `recovered` is now defined
in the methods: the fixture verifier exiting 0 in the workspace at episode end, evaluated
after the harness stops for any reason — a budget-stopped episode can therefore count as
recovered. The `stop_reason` x `recovered` cross-tab across the four arms is published
(none: done/rec 4, budget/rec 2, budget/unrec 5, timeout/unrec 1; oracle: done/rec 10,
budget/rec 1, budget/unrec 1; retrieval: done/rec 10, budget/unrec 2; mismatched:
done/rec 4, budget/unrec 7, timeout/unrec 1) so the budget-censoring structure is
visible. The withheld arm's 6/12 is stated to be a lower bound: all six of its
unrecovered episodes stopped at the 25-call budget rather than finishing (8 of the 12
withheld episodes hit the budget).

**6. No inference-cost measurement — new result (new S4.6, new Table 3, new
`bin/token_cost.py`).** Token usage summed from the session JSONLs' `message.usage` per
episode. 2-arm: median input tokens per episode, case 18,809 vs withheld 66,988.5; paired
difference (withheld $-$ case) median 47,535, mean 41,094; 12 wins / 0 losses / 0 ties,
exact two-sided sign test $p = 0.00049$; per-pair case/withheld input ratios task4: 0.67,
0.31, 0.20, 0.18, 0.88, 0.21, task6: 0.23, 0.40, 0.43, 0.28, 0.38, 0.28; output medians
case 815 / 761 (task4 / task6) vs withheld 3,439.5 / 4,580. Four-arm per-task input
medians (k): none 71.5 / 58.8; oracle 25.9 / 19.9; retrieval 58.2 / 18.7; mismatched 51.4
/ 64.7. Two honesty constraints are stated in the paper: (a) input tokens and tool calls
are strongly correlated, so this is not an independent confirmation of the effect, it is
the cost that the call-count result implies; (b) the case arm's prefill is 72% lower,
which is the practical argument for the technique. `bin/token_cost.py` recomputes and
asserts every number from the raw session JSONLs; `bin/check_numbers.py` asserts them as
well.

**7. Stale-status vs environment-mismatch conflation (S4.5, tables, abstract, S6, S7).**
The contract's `stale` status means the re-verification window has expired, and a stale
case is not retrievable at all; the experimental arm instead seeded an **active** case
with the correct signature, the wrong remediation, and a differing environment
fingerprint — a different mechanism. The arm is renamed **mismatched** in prose and
tables (file names and data values unchanged); both mechanisms are defined precisely, and
the paper states that the arm tests the environment verdict, not the status transition.

**Contamination language.** The absolute "0 of the 95 admissible episodes were
contaminated" becomes "no contamination was detected by the leak scan in any of the 95
admissible episodes," with one sentence naming what the scan cannot see (the network,
model-side memory, anything outside the session transcript and the workspace); "the valid
run is 48 episodes, 0 contaminated" is reworded the same way.

**Review-brief numbers that did not reproduce (recomputation trusted, per the brief's
own instruction).**
- The brief's sensitivity line "excluding that episode the retrieval arm is 5/5
  recovered" does not reproduce: the data give **9/11** (task4 pairs 0, 3, 4 recovered;
  all six task6 pairs recovered). The paper states the recomputed 9/11.
- The brief's pooled withheld input median 66,988 recomputes to **66,988.5** (median of
  65,146 and 68,831); the paper states 66,988.5.
- The brief's withheld task4 output median "3440" recomputes to **3,439.5**; the paper
  states 3,439.5.
- The brief's "12 of 12 withheld episodes hit the budget or timeout rather than
  finishing" does not reproduce: 8 of 12 withheld episodes stopped at the budget, 4
  finished. The paper's lower-bound sentence uses the accurate form (all six unrecovered
  episodes stopped at the budget).
All other brief numbers (18,809; 47,535; 41,094; 12/0/0; $p = 0.00049$; all twelve
ratios; output medians; all eight four-arm token medians; $p = 0.03125$; 11/12 delivery;
the full four-arm `stop_reason` x `recovered` cross-tab; r4 4/2/0) reproduce exactly.

**Additional correction made while verifying entry 4's own prose.** Revision 1 stated that
"7 of those 11" verdict-rendered episodes "still took the decoy"; the data give
**6 of the 7 adopters** with `env_warning_seen` (the 11/12 and 7/12 marginals are both
correct; the joint statement was wrong). Revision 2 states "6 of the 7 adopters saw it."
The same passage's adoption-step range ("steps 8--19", recomputed from `decoy_step`) is
confirmed. The none-arm spontaneous-edit comparison (4/6 task4, 4/6 task6) was verified
against the raw session JSONLs, counting both edit/write tool calls and bash-mediated
writes to the decoy file (task6 pair 1 wrote the file via bash and then restored it from
backup; pair 2 read it only; pair 4 never referenced it).

## Entry 5 — revision numbering

Revision 3 supersedes revision 2. Content changes from the review of rev 2: total-vs-uncached
prompt-token accounting (pi maps `input = prompt_tokens - cacheRead - cacheWrite`), cache-share
figures, wall-clock medians, budget-scoped recovery wording, and the suppression sentence
reduced to what was measured. No claim in rev 2 was withdrawn; one was rescaled (72% -> 85.7%
total prompt, 71.9% uncapped/uncached bounded).

File history: `REPORT-002-v2.tex` was renamed to `REPORT-002-v3.tex` rather than forked, so
there is no stale rev-2 PDF carrying the superseded 72% figure. The shipped artifact is
`paper/REPORT-002-v3.pdf`.

## Entry 6 — review of rev 3: residual-hit breakdown and two accounting details

**The "6 of the 9" sentence was ours, and it is reproducible — but the sentence was
ambiguous.** Re-derived from `bin/backfill.py` over the 180-failure corpus (132/48 temporal
split): 48 test failures, 35 retrieved, 26 correct, **9 wrong**. Of those nine: **6 retrieve
a case labelled FileNotFoundError**, **2 retrieve the collapsed-signature case itself**
(`FileNotFoundError: [Errno <n> ... '<path>'`), and **3 retrieve a seed case whose signature
is a JSON decode error but whose label is FileNotFoundError** — a multi-label collision
recorded in that case's `attempts` field. So seed label collisions are the larger residual
defect and path collapse is second; the old sentence said "that case" (singular) while
counting all FileNotFound-labelled retrievals. Rewritten precisely, and the breakdown is now
committed as `data/residual-hits.json` and asserted by `bin/check_numbers.py`.

**Correction to our own review response, not to the paper.** In responding to review we said
the precision figure was computed "on 96 held-out failures". That was wrong and invented; the
test split is **48**, with 35 retrievals and 26 correct (0.7429). No number in the manuscript
changed.

**`cacheWrite` in the prompt reconstruction.** The reviewer is right that
`total = input + cacheRead + cacheWrite`. Checked across all 4,015 recorded usage objects in
the E8 runs: `cacheWrite == 0` in every one, so the published numbers stand, and the
manuscript now says so explicitly and includes the term for other deployments.

**"Upper bound on compute saving" removed.** Uncached tokens are a proxy for prefill work, not
a bound on it. The paper now claims only: 85.7% fewer cumulative logical prompt tokens, 71.9%
fewer reported uncached prompt tokens, 3-4x wall clock, and no claim about arithmetic
throughput.

**Revision label.** The title block said revision 2; now revision 3.

**Barrier requirements adopted.** Review proposed five requirements beyond a uid/socket split:
peer-credential authentication with episode-scoped authorization, server-side-only retrieval
policy, independently derived environment fingerprints, separate permissions for lookup vs
verification/promotion, and socket traffic included in the contamination audit. Recorded as
acceptance criteria in `tool-ledger/docs/MEMORY-BOUNDARY.md`.
