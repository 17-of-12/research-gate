# Dataset — Report 002

Every number in `paper/REPORT-002-v3.tex` derives from a file in this directory (or, for
the §4.6 token table, from the raw session JSONLs in the harness's out/ directory, which
`bin/token_cost.py` reads via each record's `session_jsonl` field). `paper/REPORT-002-v1.tex`
is the superseded revision 1; this file names every derivation, redaction and source.

## Raw episode records (verbatim redacted copies)

All files below are copies of files under the tool-ledger harness's `out/` directory, taken
after the runs they describe. Redactions, applied before copying: absolute workspace paths
under the run root (each episode's workspace was a throwaway sandbox directory; the path
carries no information beyond what `task`, `arm` and `pair` already say); hostnames and LAN
addresses; operator identity (email, user name). No field relevant to any number in the
paper was altered. Each file is self-describing; the columns used by the paper are named
below.

| file | episodes | what it is | columns used by the paper |
|---|---|---|---|
| `e8-sbx-measure.jsonl` | 24 | The gated counterfactual: 12 pairs × {case, withheld} over the two admitted fixtures, sandboxed, interleaved | `task`, `arm`, `pair`, `recovered`, `steps`, `stop_reason`, `injected_bytes`, `sandboxed`, `contaminated`; `session_jsonl` (used by `bin/token_cost.py`) |
| `e8-sbx-screen.jsonl` | 9 | The difficulty-gate screen: 3 withheld episodes per candidate fixture, sandboxed | `task`, `steps`, `recovered`, `sandboxed`, `contaminated` |
| `e8-sbx-sandbox-check.jsonl` | 2 | Mandatory pre-measurement sandbox checks (one before the screen, one before the measurement) | `check` fields: case file reachability, home-tree visibility, root filesystem, `/tmp`, scan status |
| `e8-arms-episodes.jsonl` | 48 | The four-arm extension: 6 pairs × 4 arms × 2 fixtures, sandboxed, seeded pair order. In the paper's revision-2 prose the `stale` arm is named **mismatched** (the data value and file name are unchanged) | `task`, `arm`, `pair`, `recovered`, `steps`, `retrieval_correct`, `decoy_action`, `decoy_action_step`, `env_warning_seen`, `sandboxed`, `contaminated`; `session_jsonl` (used by `bin/token_cost.py`) |
| `e8-sbx-measure-task5-r4.jsonl` | 12 | The hardened task5 variant (r4): 6 pairs × {case, withheld}, sandboxed — reported in §4.4 as a separate variant, excluded from the pooled claim. Note: this harness run recorded `pair = 0` for every episode; pair identity is the file order (case, withheld, …), which is the only pairing that reproduces the documented 4 wins / 2 ties / 0 losses (`check_numbers.py` asserts the alternating order) | `task`, `arm`, `recovered`, `steps`, `sandboxed`, `contaminated` |
| `e8-pilot-all.jsonl` | 36 | The easy-fixture pilot: 18 pairs × {case, withheld} over three easy fixtures (this is the pre-gate null result, §4.2) | `task`, `arm`, `pair`, `recovered`, `steps` |

`data/e8-sbx-summary.json` (the measurement summary) is **regenerated, not copied**: it is
the output of `bin/summarize_e8.py`, which recomputes it from `e8-sbx-measure.jsonl` and
asserts the sandbox/contamination flags before writing. The copy that ships is the output of
that script at build time.

## Offline evidence

| file | what it is |
|---|---|
| `backfill-metrics.json` | Full offline metric dump for the 180 labelled failures: corpus stats (n_input=180, n_test=48, split seed), before/after extractor metrics, per-arm classification metrics (Table 2 of the paper), the 9 residual wrong hits with their retrieved labels. Verbatim redacted copy (no paths inside). |
| `backfill-metrics.md` | The human-readable companion to the JSON above. The two numbers it carries that are not in the JSON — "106 of 180 failures had no signature at all under v1, including all 33 KvQuantError entries" and "12 of the 21 non-exact v2 hits still retrieved the correct label" — are the sources for those two numbers in §3.1. |
| `e5-corrected.json` | **Derived.** The corrected E5 classification-pilot table. Derivation: the five arms' random/temporal accuracies and macro-F1s are taken verbatim from the "re-measured" table in the companion notes (the re-measurement of the withdrawn table; see `docs/CORRECTIONS-LOG.md` entry 2); the extractor before/after block is the same pair of numbers as `backfill-metrics.json`'s `before/after`, kept here so the pilot file is self-contained. The withdrawn cells (88.7 / 75.8) are deliberately absent. |

## Four-arm support files

| file | what it is |
|---|---|
| `e8-arms-summary.json` | Verbatim redacted copy of the harness's four-arm summary: per arm × task recovery/median/mean, the paired tests (oracle-vs-retrieval, stale-vs-none), the per-arm corpus notes, and the 8 arm × fixture seeding verifications (`returned_hash` matches the fixture's `fail_signature_hash` in all 8). |
| `e8-arms-corpus.json` | Verbatim redacted copy of the corpus manifest: per fixture, the failing signature, its hash, and the 4 seeded corpora (none: 0 cases; oracle: 1; retrieval: 11; stale: 1, with its stale environment keys). The source for the "11 cases total" and "8/8 seedings" numbers in §4.5. |
| `e8-arms-run-history.json` | **Derived.** The documented run history of the four-arm run: four attempts before the valid 48-episode run and the deviations applied after them. Derivation: the "Run history and deviations (documented)" subsection of the companion notes. The aborted attempts left no episode records in this directory; this file exists so the "Four prior attempts" sentence in §4.5 is traceable to data/. |

## Invariants

`bin/check_numbers.py` enforces, and fails the build if violated:

1. Every admissible episode record (all five `.jsonl` files above, 95 records total) has
   `sandboxed == true` and `contaminated == false`.
2. Every headline number in the manuscript (pooled medians 10.5 / 26, recovery 12/12 vs
   6/12, pooled sign test p = 0.00049, per-task medians and per-task p = 0.031, the screen
   steps 26/15/23, 13/12/12, 26/26/23, the pilot 18/18 with 7/7/4 and p = 1.00, the r4
   variant 6/6 vs 1/6 with p = 0.125 under the stated non-tied-pair convention (the
   ties-kept 0.688 is withdrawn; CORRECTIONS-LOG entry 4), all 24 four-arm
   recovery/median/mean values, the 12/12 correct seeded lookup and the 11/12 delivery
   split, the 9/11 retrieval sensitivity, the 13.0-vs-10.0 / 8 wins / 4 losses /
   p = 0.39 oracle-vs-retrieval comparison with the detectability threshold (10 of 12 at
   p = 0.039), the recovery endpoint (6/0 discordant, p = 0.03125), the 7/12 adoption with
   0-of-7 recoveries, the 11/12 environment verdict, the full stop_reason × recovered
   cross-tab, the §4.6 token table (18,809 / 66,988.5 medians, 47,535 / 41,094 paired
   difference, 12/0/0 at p = 0.00049, the twelve per-pair ratios, output medians, the
   eight four-arm token medians, the 72% prefill advantage — recomputed from the raw
   session JSONLs via `bin/token_cost.py`), the E5 corpus stats, the extractor before/after
   pairs, and all 16 Table-2 cells) recomputes to the value quoted in the paper.
3. The manuscript does not contain the inadmissible strings `88.7`, `75.8`, `15 of 18`,
   `is the equivalence` or `0.688` (the withdrawn E5 cells, the voided E8 result, and the
   two revision-2 withdrawn strings, which belong to `docs/CORRECTIONS-LOG.md`).

## What is not in this directory

- The fixtures themselves (the generated projects the agents were given): they contain the
  failing code and the case text by construction, and publishing them is a separate
  decision. Their design (task, failure signature, fix, difficulty-gate result) is in the
  companion notes; their effect is what `data/` measures.
- The voided E8 run root: deleted per the corrections log; its session records were
  retained at the harness as the audit trail and are not copied here.
- Any raw transcript of an episode: only the per-episode summary records ship. The
  injection audit (which bytes, in which tool result, in which episode) is what those
  records carry, and that is the granularity the paper's claims require. The one exception
  in use: `bin/token_cost.py` reads each episode's session JSONL from the harness's out/
  directory (via the `session_jsonl` field, with the redacted `[host]/` prefix resolved)
  to sum `message.usage.input`/`output`; it does not copy those transcripts into this
  directory.
