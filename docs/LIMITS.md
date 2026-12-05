# LIMITS — what this gate cannot establish

The gate verifies mechanical properties of a publication's evidence and presentation. Every
item below is a property it does **not** verify, stated as plainly as the code makes it. A
reader who takes a green run for more than this list allows has been misled by the reader,
not by the tool.

1. **It cannot establish that an experiment happened.** The chain starts at a receipt: a
   file and its sha256. The gate confirms the bytes still hash as recorded. It cannot confirm
   that the file was produced by the procedure its `note` describes, that the run it records
   happened on the date claimed, or that anyone ran anything at all. A receipt manufactured,
   hashed and registered in one sitting is indistinguishable from a receipt of a real run.

2. **It cannot establish statistical validity.** Which test was used, whether multiplicity
   was corrected, whether `n` is adequate, whether the seeds are representative or
   independent, whether an interval method achieves its nominal coverage — the statistics
   layer checks that a denominator exists and is positive, that an interval increases and
   brackets its point, that a percentage rounds from its value, and that a declared
   per-seed mean matches. Every question that needs a statistician is `REVIEW_REQUIRED`,
   and `REVIEW_REQUIRED` does not block a release.

3. **It cannot establish citation relevance, only citation metadata.** The references layer
   compares title words, first-author surname, year and identifier form. It never returns
   `VERIFIED` for whether a cited work supports the sentence citing it, and it cannot check
   whether the recorded passage says what the manuscript claims. Two works sharing a title
   and a first-author surname would be indistinguishable to it.

4. **It cannot check prose fidelity beyond the bound claim text.** For a claim with a
   `where` list, the check is that the claim's text still appears in that rendering —
   literally, after normalisation. It does not check that the sentence is a true statement
   about the measurement it cites, that a paraphrase elsewhere is faithful, or that a claim
   the registry does not contain was left out of the manuscript on purpose.

5. **Prose binding is per token, not per argument.** Every numeric token in a bound file must
   be a registered rendering (or an explicit exemption), and nothing more. A registered
   number used in the wrong sentence passes. Observed: moving `0.20` out of the results line
   into an unrelated paragraph still produced no blocking defect. This is the difference
   between "no unregistered numbers" and "every number is used correctly", and the gate only
   claims the first.

6. **`UNAVAILABLE` and `REVIEW_REQUIRED` do not block, so a release can ship with work
   unverified.** That is deliberate: a gate that blocks on missing optional evidence gets
   switched off, and one that blocks on judgement is pretending to do science. The report
   prints the counts on every run and `coverage` names each item, but nothing in the exit
   status stops a publication whose difficulty was simply marked `UNAVAILABLE`. A reader who
   looks only at the exit code is looking at the wrong line.

7. **It does not replace peer review or replication.** Not a summary of the above but a
   different claim: peer review judges whether the question, method and interpretation are
   sound, and replication establishes that the result recurs. The gate establishes that the
   publication is internally consistent and that its citations match metadata. Those are
   necessary conditions at best, and none of them is sufficient for either.

8. **A registry is only as good as its derivation expressions.** The measurements layer
   evaluates the expression the registry supplies. `raw.hits / raw.n` is checked; whether
   that is the right quantity to publish, whether the denominator is the one the claim needs,
   and whether the expression was written to match the receipt's semantics are not. A
   derivation that is wrong in the same way as the value verifies perfectly.

9. **The derivation is evaluated over the registry's inline copy of the receipt's fields.**
   The `raw` block is stored in `measurements.json`; no layer re-parses the receipt file and
   compares it with that copy. The receipt is hashed (provenance) and the value is recomputed
   from `raw` (measurements), but the join between them is an act of authorship. Observed:
   with `raw.hits = 10` in the registry and `hits: 3` in the receipt file, the measurement
   reports `VERIFIED`.

10. **The offline citation check compares the bibliography against the author's own
    registry.** With `online=False` — which is what the CLI runs — an invented title that is
    invented consistently, in both `references.json` and the `\bibitem`, verifies. Only the
    online re-fetch compares against retrieved metadata, it is reachable from Python
    from the CLI (`research-gate check --online`, which `report` and `coverage` also accept),
    and it compares only title, first-author surname and year. Earlier revisions of this
    document said the online path was Python-only; it is not. `--online` is also the one check
    that needs the network, so it is the one a publishing pipeline has to switch on deliberately.

11. **Identical renderings make two measurements interchangeable to the gate.** A cell is
    bound to a named measurement and compared token-by-token against that measurement's
    declared renderings. If two measurements both render as `0.20`, a binding that names the
    wrong one still verifies. The gate checks that the printed number is *a* rendering of the
    metric it was told to expect, not that the metric is the right one for that cell.

12. **A registry that lies consistently cannot be detected by any deterministic check.**
    If the receipts, the derivations, the renderings and the claims agree with each other
    and the underlying work was never done, every layer is green. The gate assumes the
    authorship is honest and the *transcription* is what fails. That assumption is exactly
    the one that holds for the incidents this package was built from, and it does not
    generalise to fraud.

13. **The mutation corpus is ten defects from one publication.** Detection coverage is
    therefore measured on a small, unrepresentative sample: one ML report, one authoring
    process, one toolchain. `mutate` reports `NOT_APPLICABLE` whenever a defect's target is
    absent from the publication under test, so a corpus run over a different publication
    measures the overlap between two shapes as much as the gate's sensitivity.

14. **It cannot tell whether the tree it checked is the tree that was published.** The
    release layer compares the tree against a manifest of hashes. Whether that tree is what
    was uploaded, or whether the upload happened after the check, is outside the process. A
    release tag the manifest records is treated as retrievable from the strings recorded in
    the manifest; nothing is fetched to confirm it.

15. **Coverage is measured per check, not per sentence.** A publication that registers no
    claims gets one `UNAVAILABLE` from the claims layer, not a failure. Coverage counts what
    the layers looked at, so a publication can reach a high verified ratio over a small and
    carefully chosen set of registrations. The ratio is honest about the checks that ran; it
    is not a statement about the publication's total number of assertions.

## What would change our mind

The framework is worth its cost if it catches defects that would otherwise ship, at a price
a real revision cycle pays without being tempted to disable it. Evidence to the contrary:

- **The corpus does not transfer.** Apply the ten defects to publications they were not
  derived from and find `NOT_APPLICABLE` or `UNDETECTED` dominating. Detection measured on
  the publication a gate was written against is the least informative test available, and one
  bad result there should end the claim.
- **Generation beats verification.** The stronger construction is to render every table and
  number *from* the registry, so there is no transcription step to get wrong. If a
  publication that generates its renderings shows the same defect rate the gate catches, the
  verification half is decorative and the effort belongs in generation.
- **The reports are ignored.** Track what happens to every `REVIEW_REQUIRED` item across
  revisions. If most are never read, or are resolved by deleting the registration, the gate
  is producing paperwork rather than verification.
- **Blocking is routed around.** If a publication ships by removing the offending layer from
  `layers` or by adding a waiver, then the blocking statuses are a formality and the tool's
  value is the coverage line alone. That is measurable: count layer-list edits against
  waiver edits in release diffs.
- **The cost exceeds the defect.** Measure wall-clock and author time per revision against
  the cost of the defects actually caught. A gate that costs more to run than the errors it
  prevents is a hobby, and `mutate`'s honest handling of an undetected defect — report it, do
  not tune the check to the corpus — is the only thing that keeps that measurement meaningful.
- **Independent review finds what the gate should have caught.** If readers keep finding
  binding defects the gate had a layer for, the layers are checking the wrong places, and the
  next version should be judged by that rate rather than by the corpus.
13. **A waiver is the author's own sentence, and the gate now only partly constrains it.**
    Adversarial review found that a corrupted table cell could be rebound as `exempt` with a
    prose reason and pass with zero blocking findings. The rule is now: an exempted numeric
    cell must draw every number it prints from the registry (a measurement's rendering, or a
    protocol rule's text) or name the measurement or receipt field it comes from. That still
    leaves room — a wrong number that *is* registered somewhere passes, and a cell may declare
    `identifiers: true` to say its numbers are names. Both are printed in the report, at the
    cost of the author having to write a sentence a reader can refute.

14. **A claim's `supports` is a binding, not a proof.** The claims layer checks that the
    measurement ids exist, that the claim is still printed where it says it is, and that its
    context agrees with the measurement's. It does not check that the measurement's value
    supports the sentence. A claim may assert "99.75% recall" and bind the real arm's 99.75%
    while describing a control arm. Requiring every numeric token in a claim's text to be a
    rendering of one of its bound metrics would close this, and is not implemented.

15. **The manifest is self-declared, so layers can be omitted.** A publication that drops
    `measurements` from `layers` produces no measurement checks and no blocking finding. The
    report prints which layers ran, and an empty layer list is refused (`FAILED`, "an empty
    gate is not a pass"), but a partial list is accepted: a reader has to notice what is
    missing. A mandatory layer set — the registries present imply the layers that check them —
    is the fix, and it is not implemented.

16. **`REVIEW_REQUIRED` is counted, never resolved.** 242 items in the conformance example are
    human-judgement calls. The gate prints them every run, and nothing tracks whether a human
    ever looked. A review can be skipped for a year and the report will read the same.

17. **The gate cannot see what it was not told about.** A number in a file named in `gate.json`
    is checked only if a binding covers it, and a file not named there is not read at all.
    Rendering files with no binding now report `UNAVAILABLE` with a token count, which is the
    best available answer to "did you check everything" — it is a count of what it did not.

18. **The hygiene layer reads the tree, not the history.** A hostname deleted in the latest
    commit is still in every clone, and no check here can see it: history scrubbing is a
    pre-publication operation, not a layer. The layer also cannot judge whether a pattern
    *should* be forbidden; that is the author's judgement, recorded in the registry so a
    reader can disagree with it, and a rule with no stated reason is a `FAILED` for exactly
    that reason.

19. **A redaction list is a disclosure list.** The hygiene registry is excluded from its own
    scan because it must contain the patterns it forbids — which is fine when the registry is
    private and a leak when it is published, because the reader receives the literals. The same
    is true of any substitution script shipped beside a tree: it must name the value it replaces.
    `private_forbid` moves the specific values to a file outside the publication root, but the
    layer still cannot stop a publication from shipping a script or a registry that contains
    them; it can only refuse a private rule file that resolves inside the root. Deciding what
    the published tree may name is the author's judgement, and this layer is where that
    judgement is written down, not where it is made.

20. **The invariants layer checks that a number is possible, not that it measures what its
    name says.** A rate inside [0, 100] can still be computed over a numerator window that
    differs from its denominator window — that is exactly the defect the layer was built
    after, and it cannot see it. Only an analysis-level test over the data can, which is why
    the layer's own section says so rather than letting a green run imply more. The layer is
    also `UNAVAILABLE` whenever no measurement declares a `bounded_by` or a rate basis, and an
    unconfigured layer is not a pass.
