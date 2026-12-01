# Why this exists

`research-gate` was extracted from one publication's verification gate, after that gate's
own blind spots shipped two integrity defects in a published revision. This file records
what happened, what the checks were doing at the time, and what the incident implies beyond
the one report.

## The publication

NR-001 — *Grafting Is Not Pretraining: A Pre-Registered Negative Result on Post-Hoc
Conditional-Memory Grafts* — is a negative result about attaching a pretrained conditional-memory
table from one language model to another. Seven pre-registered experiments, one frozen
26.4-billion-parameter model, 299 registered measurements. Revision 1 was committed as
`52bd675`, with the manuscript and PDF in `paper/`.

The programme already took verification seriously. Every headline number in the report
carried a derivation and a receipt whose sha256 was recorded, and a seven-pass gate
recomputed the numbers on every push. The gate was not decorative: it deny-listed the
voided matrix's signature and refused withdrawn or retracted phrasings outside a corrections
context.

## What a reader found

Within a day of publication, an external reader reported two bibliography defects:

- **The primary source was attributed to the report's own authors.** The entry for
  arXiv:2601.07372 — the Engram paper the programme is built on — read *"17 of 12 Research
  (2026). Conditional memory via scalable lookup…"*. The authors are Cheng, Tian, Zeng, Dai,
  Chen, Wang and others.
- **A reference did not describe the work it pointed at.** Entry `rl` read *"Reinforcement
  learning for LLM agents: a survey of the POMDP formulation. arXiv:2503.09572"*. That
  identifier resolves to a real, unrelated paper — *Plan-and-Act: Improving Planning of
  Agents for Long-Horizon Tasks* — so the title was invented and attached to a live
  identifier. Unlike a dead identifier, this one sends a reader to the wrong work.

A third defect in the same revision was in Table 10
(`tab:kernelgen`), the `zeroed` row printed `fast_1` as **0.10** where the registry held
`d027p2.zeroed_fast1 = 0.2`, rendered `0.20`. The paragraph immediately below the table
printed both numbers correctly, in a sentence explaining that `0.20 against 0.10` was the
one cell that differed. The data were right. The prose was right. The cell was a
transcription error, and the published table disagreed with the data it cited.

## What the verification was doing

Both failures are instances of the same shape: the publication was internally consistent
*somewhere*, and the check did not require consistency at the place that made the claim.

**The render check passed because the right number appeared elsewhere.** Pass 2 of the gate
asked whether each registered rendering appeared *somewhere* in the manuscript. `0.20` did:
it is in the sentence below the table. `0.10` is itself a legitimate rendering of four other
cells and of the abstract's "no arm reaches it above 0.10". So a wrong cell passed whenever
the right number appeared anywhere on the page — which is exactly what happened. A second,
quieter version of the same defect: one registry binding named an occurrence that matched no
float, so nine cells silently dropped out of the check while the gate stayed green.

**The bibliography layer did not exist.** The gate bound 299 numbers and zero citations.
The bibliography was assembled last, in the writing pass, from recall of the programme's own
research notes rather than from retrieved metadata. A file that did hold correct author
metadata for the same identifiers had been written in an earlier session and was not
consulted. Nothing in the release process could see either entry.

Two facts about this are worth keeping. First, the limit of the substring test had already
been written down in the dataset documentation before the defect shipped; knowing the limit
did not prevent it. Second, neither correction moved a number: the measurement stood, the
prose stood, and one printed cell and two bibliography entries were wrong. The science was
not the failure. The reporting of it was.

## Design conclusions

Four, each of which is now a property of this package rather than a note in a post-mortem.

1. **Bind the cell, not the document.** A number's position is part of its meaning. `0.10`
   and `0.20` were both, individually, numbers that manuscript printed legitimately; only the
   row and column a digit sat in made one of them false. The `rendering` layer therefore
   extracts each LaTeX float, indexes it by label, occurrence, row key and column, and
   compares a bound cell's numeric tokens against the measurement's declared renderings. A
   correctly-derived value in the wrong place fails.
2. **A citation is a measurement.** A bibliographic entry is derived from retrieved metadata
   or it is not written. The `references` layer binds every `\bibitem` to a registry entry
   and every registry entry to a `\bibitem`; an entry with no citation fails, a citation with
   no entry fails, and a mismatch in title words, first-author surname or year fails.
3. **Every binding that matches nothing must fail.** A registry entry that points at no
   float is a hole in the check, and holes are how a green run covers less of the
   publication than it claims. A binding that binds nothing is `FAILED` in the `rendering`
   layer, and a registry that binds no numeric cell in a table fails with it.
4. **Coverage must be printed.** A gate that verifies three numbers out of three hundred is
   100% correct and 1% useful, and a report that says "passed" cannot tell those apart. Every
   run prints `n of m verified` with the counts of what was not verified, `coverage` lists
   each item that needs a human or could not be reached, and a layer that was declared but
   checked nothing reports `UNAVAILABLE` rather than silence.

## Why this is a class of problem for agent-authored research

The defects above are not the signature of a careless author. Each one is the natural output
of the process that produced it: a writing pass that transcribes numbers, composes prose
around them, and assembles a bibliography at the end.

That process now runs at machine speed, and with a machine in the authoring role. An agent
asked to write up a result will produce a fluent paragraph containing the correct number.
The sentence is not required to be *about* the measurement that supports it, and nothing in
the text records which measurement it is about. An agent asked to build a bibliography will
produce entries whose identifiers are well-formed and whose titles read like the paper's
title; whether the identifier resolves to that work is a fact about the world, not about the
text. When a number is transcribed into a cell, the number and its position are produced by
different steps and nothing forces them to agree.

So the failure is not falsified data and not sloppy science. It is **unbound prose**: a
claim, a cell, a citation or a percentage that exists in the publication and points at
nothing. It has three properties that make ordinary review bad at catching it:

- the publication usually contains the right number *somewhere*, so any document-level check
  passes;
- the defect is invisible in a diff, because both versions read plausibly;
- the volume of such claims per revision grows with the volume of text generated, while the
  capacity to check each one does not.

A deterministic gate is the right instrument for exactly this class and no other. It is
cheap enough to run on every revision, so it does not get skipped. It is location-aware, so
"the number appears on the page" is not an acceptable answer. It is offline and
standard-library-only, so it survives a fresh clone and a bad network. And it is explicit
about its own coverage, so nobody can mistake a green run for a guarantee it never made.

What it cannot do — establish that an experiment happened, that a test was well chosen, that
a cited work supports the sentence citing it — is the subject of `docs/LIMITS.md`. The point
of this file is narrower: the defects that motivated the framework were mechanical, they
were real, and they were in the writing rather than in the science.