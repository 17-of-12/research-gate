"""The corrections layer: a withdrawn value may be described, never printed as current.

When a run is voided, the number it produced does not become false -- it stays in the record,
and a corrections section has to be able to *say* it ("the first matrix printed 0.1543; it is
withdrawn"). What must not happen is the number reappearing as evidence: quoted in a results
paragraph, in an abstract, in a README line, with the correction forgotten. That is exactly
what happened in the incident this package was extracted from, and a deny-list of literal
strings is the wrong shape of answer, because the corrections section legitimately contains
the denied string too.

So the rule is *paragraph-scoped*, not document-scoped. A withdrawn measurement's declared
renderings may appear only inside a paragraph that also names the defect -- one of the words
in `CORRECTION_WORDS`, the vocabulary a corrections note actually uses (void, invalid,
withdrawn, retracted, superseded, corrected, defect, bug, errata). A paragraph that quotes the
number without a correction word is `FAILED`. A document that does not contain the number at
all is `VERIFIED`. Per-paragraph scope is what lets the same value be `VERIFIED` in the
corrections paragraph and `FAILED` in the results paragraph, which is the whole point.

The rest of the layer is structural, and every check fails closed:

* a `withdrawn` id that is not in the measurement registry is `FAILED` -- you cannot withdraw
  something that never existed, and a typo in this field silently withdraws nothing;
* a `replacement` that names an unknown measurement is `FAILED` -- the corrected value has to
  exist, or the correction points at a hole;
* a correction with no `reason` is `FAILED` -- "withdrawn" without a why is not auditable;
* a withdrawn id still cited by a claim's `metrics` is `FAILED` -- the claim is now
  unsupported, and the pointer is the place where a stale citation is visible.

Never raises on a data defect.
"""
from __future__ import annotations

import re

from ..model import Correction, Publication
from ..status import Result, Status
from .rendering import (_normalise_block, normalise, paragraphs, show)

LAYER = "corrections"

#: The vocabulary that makes a paragraph a corrections context. Drawn from the reference
#: gate's deny-list rule; a withdrawn number is allowed to appear only where the prose says,
#: in one of these words, that it is not current.
CORRECTION_WORDS = re.compile(
    r"(?i)\b(void|voided|invalid|withdrawn|retract\w*|superseded|corrected|corrections?|"
    r"defect\w*|errata|erroneous|obsolete)\b"
)

#: How close the correction word has to be to the withdrawn thing. A whole-paragraph test is
#: defeated by one ordinary word anywhere in a paragraph -- "the correct value" in a results
#: paragraph excused a withdrawn number printed three sentences away, and because a LaTeX
#: float has no blank lines, a single "Errata" in a caption excused every cell in the table.
#: Proximity is not a proof, but it makes the excuse local enough to read.
CORRECTION_WINDOW = 240


def _excuses(paragraph: str, start: int, end: int) -> bool:
    lo = max(0, start - CORRECTION_WINDOW)
    hi = min(len(paragraph), end + CORRECTION_WINDOW)
    return bool(CORRECTION_WORDS.search(paragraph[lo:hi]))


def _rendering_texts(publication: Publication) -> tuple[dict[str, str], list[Result]]:
    """name -> normalised text of every rendering the manifest names, plus a result for any
    file the gate could not read (UNAVAILABLE, never a silent pass)."""
    texts: dict[str, str] = {}
    results: list[Result] = []
    for name, path in sorted(publication.renderings().items()):
        try:
            raw = path.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            results.append(Result(LAYER, name, Status.UNAVAILABLE,
                                  f"{path} could not be read ({exc}); its prose was not "
                                  f"searched for withdrawn values"))
            continue
        texts[name] = normalise(raw)
    return texts, results


def _mentions(form: str, text: str) -> bool:
    """Is the normalised `form` present as a whole number (not as part of a longer number or
    identifier)?"""
    if not form:
        return False
    return re.search(r"(?<![\w.,/\-])" + re.escape(form) + r"(?!\w)", text) is not None


def _excerpt(paragraph: str, limit: int = 120) -> str:
    """A paragraph fragment for the report, with LaTeX command names stripped so the reader
    sees the prose rather than `\\sectionResults`."""
    return re.sub(r"\\[A-Za-z]+\*?", "", paragraph)[:limit].strip()


def _mention_spans(form: str, paragraph: str) -> list[tuple[int, int]]:
    """Where the rendering appears, as character spans. Used for the proximity test."""
    needle = form.strip()
    if not needle:
        return []
    spans, at = [], paragraph.find(needle)
    while at >= 0:
        spans.append((at, at + len(needle)))
        at = paragraph.find(needle, at + 1)
    return spans


def _deny(name: str, text: str, measurement, correction: Correction) -> Result | None:
    """One withdrawn measurement against one rendering: None if it is absent, else the status
    for the paragraphs that carry it."""
    forms = [f for f in (_normalise_block(r) for r in measurement.renders) if f]
    subject = f"{correction.id}:{measurement.id}@{name}"
    if not forms:
        return Result(LAYER, subject, Status.FAILED,
                      f"{measurement.id} is withdrawn but declares no rendering, so the gate "
                      f"cannot prove it is not printed as current in {name} "
                      f"(value {show(measurement.value)})")
    hits = [p for p in paragraphs(text) if any(_mentions(f, p) for f in forms)]
    if not hits:
        return None
    bad = []
    for para in hits:
        spans = [m for f in forms for m in _mention_spans(f, para)]
        if not spans or not all(_excuses(para, a, b) for a, b in spans):
            bad.append(para)
    if bad:
        frag = next(_excerpt(p) for p in bad if any(_mentions(f, p) for f in forms))
        return Result(LAYER, subject, Status.FAILED,
                      f"{name}: the withdrawn value of {measurement.id} "
                      f"({measurement.renders[0]!r}) appears as current in {len(bad)} "
                      f"paragraph(s) that name no correction: {frag!r}; a withdrawn value may "
                      f"appear only where the prose says it is void, invalid, withdrawn, "
                      f"retracted, superseded, corrected, defective, buggy or errata")
    return Result(LAYER, subject, Status.VERIFIED,
                  f"{name}: the withdrawn value of {measurement.id} appears only in "
                  f"{len(hits)} correction paragraph(s)")



def _deny_literal(correction: Correction, text: str, texts: dict[str, str],
                  note: str = "") -> list[Result]:
    """Deny a literal string (a retracted phrase) outside a corrections context.

    An empty literal with a note means "the withdrawal itself is the claim": report it as
    VERIFIED when every rendering that mentions the claim id does so inside a corrections
    paragraph, and FAILED when it does not.
    """
    needle = text.strip()
    if not needle:
        offenders = []
        for name, body in sorted(texts.items()):
            for para in paragraphs(body):
                spans = _mention_spans(correction.id, para)
                if spans and not all(_excuses(para, a, b) for a, b in spans):
                    offenders.append(name)
        if offenders:
            return [Result(LAYER, correction.id, Status.FAILED,
                           f"{note or 'a withdrawn item'} is presented as current in "
                           f"{', '.join(sorted(set(offenders)))}")]
        return [Result(LAYER, correction.id, Status.VERIFIED,
                       note or "withdrawal recorded and not presented as current")]
    hits = []
    for name, body in sorted(texts.items()):
        for para in paragraphs(body):
            spans = _mention_spans(needle, para)
            if spans and not all(_excuses(para, a, b) for a, b in spans):
                hits.append(name)
    if hits:
        return [Result(LAYER, f"{correction.id}:text", Status.FAILED,
                       f"the retracted phrase {needle!r} is printed as current in "
                       f"{', '.join(sorted(set(hits)))}; only a corrections context may "
                       f"carry it")]
    return [Result(LAYER, f"{correction.id}:text", Status.VERIFIED,
                   f"the retracted phrase {needle!r} appears in no non-corrections paragraph")]

def _check_correction(publication: Publication, correction: Correction,
                      texts: dict[str, str]) -> list[Result]:
    results: list[Result] = []

    if not str(correction.reason or "").strip():
        results.append(Result(LAYER, correction.id, Status.FAILED,
                              "the correction gives no reason; a withdrawal without a why is "
                              "not auditable and cannot be told from an omission"))
    if not correction.withdrawn:
        results.append(Result(LAYER, correction.id, Status.UNBOUND,
                              "the correction withdraws nothing (no measurement ids), so the "
                              "layer has nothing to deny"))
    if correction.replacement is not None and str(correction.replacement).strip():
        if publication.measurement(correction.replacement) is None:
            results.append(Result(LAYER, f"{correction.id}:replacement", Status.FAILED,
                                  f"the correction replaces the value with "
                                  f"{correction.replacement!r}, which is not in the "
                                  f"measurement registry; the corrected value has to exist"))

    cited: dict[str, list[str]] = {}
    for claim in publication.claims:
        for mid in claim.metrics:
            cited.setdefault(mid, []).append(claim.id)

    for mid in correction.withdrawn:
        # A withdrawal is not always a measurement. A retracted *phrase* ("is a converged
        # reference") or a superseded rendering has to be deniable too, or the only
        # expressible correction is a numeric one and prose retractions go unrecorded.
        # Prefixed forms are explicit; a bare id stays a measurement id so that a typo in
        # one still fails closed.
        if isinstance(mid, str) and mid.startswith("text:"):
            results.extend(_deny_literal(correction, mid[len("text:"):], texts))
            continue
        if isinstance(mid, str) and mid.startswith("claim:"):
            cid = mid[len("claim:"):]
            if not any(c.id == cid for c in publication.claims):
                results.append(Result(LAYER, f"{correction.id}:{mid}", Status.FAILED,
                                      f"the correction withdraws claim {cid!r}, which is not "
                                      f"in the claims registry"))
            else:
                results.extend(_deny_literal(
                    correction, "", texts,
                    note=f"claim {cid!r} is withdrawn and must not be presented as current"))
            continue
        measurement = publication.measurement(mid)
        if measurement is None:
            results.append(Result(LAYER, f"{correction.id}:{mid}", Status.FAILED,
                                  f"the correction withdraws {mid!r}, which is not in the "
                                  f"measurement registry; a withdrawal of nothing is a typo, "
                                  f"and a typo here withdraws nothing at all"))
            continue
        for claim_id in cited.get(mid, []):
            results.append(Result(LAYER, f"{correction.id}:{claim_id}", Status.FAILED,
                                  f"the claim {claim_id!r} still cites {mid!r} in its metrics, "
                                  f"but that measurement is withdrawn; the claim is now "
                                  f"unsupported"))
        if not texts:
            results.append(Result(LAYER, f"{correction.id}:{mid}", Status.UNAVAILABLE,
                                  f"no rendering could be read, so the gate cannot prove that "
                                  f"the withdrawn value of {mid} is not printed as current"))
            continue
        per_rendering = [_deny(name, text, measurement, correction)
                         for name, text in sorted(texts.items())]
        found = [r for r in per_rendering if r is not None]
        if found:
            results.extend(found)
        else:
            results.append(Result(LAYER, f"{correction.id}:{mid}", Status.VERIFIED,
                                  f"the withdrawn value of {mid} "
                                  f"({', '.join(measurement.renders) or 'no rendering'}) does "
                                  f"not appear as current in any of "
                                  f"{sorted(texts)}"))
    return results


def check(publication: Publication) -> list[Result]:
    """Is any withdrawn value still printed as current, outside a corrections context?"""
    if not publication.corrections:
        return [Result(LAYER, "corrections", Status.UNAVAILABLE,
                       "the publication registers no corrections; nothing was withdrawn and "
                       "the layer checked nothing")]
    texts, results = _rendering_texts(publication)
    for correction in publication.corrections:
        results.extend(_check_correction(publication, correction, texts))
    return results