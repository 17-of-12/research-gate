"""The claims layer: a sentence in the publication must carry evidence, and must still be there.

The hole this layer closes is the sentence with no evidence behind it. A report can print a
number that recomputes perfectly and a sentence that no number supports; a gate that checks
only the numbers is green over the sentence. So every claim in `claims.json` must

1. name at least one measurement id that exists -- no metrics is `UNBOUND` (nothing can be
   checked behind the sentence), an unknown id is `FAILED` (a typo here fails open: the claim
   would silently point at nothing);
2. be found, after normalisation, in every rendering it declares in `where` -- a claim the
   manuscript no longer carries is a claim the reader cannot check;
3. agree with the context of the measurements it cites, when it declares one.

Point 3 is why the layer exists rather than the number layer. A value can be perfectly
derived from its receipt and still be quoted for the wrong experiment: a mean from the
permuted control printed in the real arm's row, a result from the voided run cited as
current. The check is deliberately mechanical -- the claim's `context` string must appear
(normalised) inside the measurement's declared `context`; a measurement that declares no
context conforms, because declaring none is a choice the registry is allowed to make and the
gate does not invent one.

The fourth check is a review flag, not a failure
-------------------------------------------------
If three or more measurements in one block share an id stem (``m5b.real``, ``m5b.permuted``,
``m5b.zeroed``) and two of them hold *bit-identical* values, the result is
``REVIEW_REQUIRED``, naming both. In the incident this package was extracted from, three
"different" control arms trained into identical numbers because of an audit-view bug, and the
published table looked plausible. The gate must not fail that: identical values can be a
genuine result (two arms that cannot differ, a saturated metric), and deciding it is
science, not bookkeeping. Equally it must not pass it silently -- a reproducibility claim
resting on identical arms is the sort of thing a reader is entitled to see flagged. So:
`REVIEW_REQUIRED` does not block a release (`status.py`), is counted separately in coverage,
and names the two measurement ids and the shared value.

A `waiver` is honoured and printed, never silent: a claim with a waiver yields `WAIVED` with
the reason; a waiver without a reason is `FAILED`, because a waiver that says nothing is
indistinguishable from a defect someone hoped would not be noticed.

Never raises on a data defect.
"""
from __future__ import annotations

import json

from ..model import Claim, Measurement, Publication
from ..status import Result, Status
from .rendering import normalise, registry_path

LAYER = "claims"


def _raw_numbers(raw) -> list[dict]:
    """Every measurement dict in any of the registry shapes `model.load_publication` accepts."""
    if isinstance(raw, list):
        return [n for n in raw if isinstance(n, dict)]
    if not isinstance(raw, dict):
        return []
    if isinstance(raw.get("blocks"), list):
        return [n for block in raw["blocks"] if isinstance(block, dict)
                for n in (block.get("numbers") or block.get("measurements") or [])
                if isinstance(n, dict)]
    if isinstance(raw.get("measurements"), list):
        return [n for n in raw["measurements"] if isinstance(n, dict)]
    return []


def measurement_contexts(publication: Publication) -> dict[str, object]:
    """id -> the `context` a measurement declares, if any.

    `Measurement` in `model.py` carries id/value/derivation/renders/block/receipt/unit/
    denominator/review but *not* `context`, so a measurement's declared context never reaches
    a layer through the dataclass. Rather than edit a file another agent owns, the registry
    JSON is read here as a fallback: the dataclass wins when it grows the field, the JSON
    answers today. Reported as a schema gap rather than silently worked around twice.
    """
    out: dict[str, object] = {}
    for m in publication.measurements:
        ctx = getattr(m, "context", None)
        if ctx is not None:
            out[m.id] = ctx
    path = registry_path(publication, "measurements")
    if path is None or not path.exists() or not publication.measurements:
        return out
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return out
    for num in _raw_numbers(raw):
        mid = num.get("id")
        if mid and mid not in out and num.get("context") is not None:
            out[mid] = num["context"]
    return out


def _context_text(ctx) -> str:
    """A declared context as one normalised, case-folded string."""
    if isinstance(ctx, (list, tuple)):
        return " | ".join(_context_text(c) for c in ctx)
    return normalise(str(ctx)).casefold()


def _check_metrics(publication: Publication,
                   claim: Claim) -> tuple[list[Result], list[Measurement]]:
    results: list[Result] = []
    bound: list[Measurement] = []
    for mid in claim.metrics:
        measurement = publication.measurement(mid)
        if measurement is None:
            results.append(Result(
                LAYER, claim.id, Status.FAILED,
                f"the claim cites measurement {mid!r}, which is not in the registry; the "
                f"sentence would point at nothing (a typo here fails open)"))
        else:
            bound.append(measurement)
    return results, bound


def _check_context(claim: Claim, bound: list[Measurement],
                   contexts: dict[str, object]) -> list[Result]:
    if not claim.context:
        return []
    wanted = _context_text(claim.context)
    results: list[Result] = []
    for m in bound:
        declared = contexts.get(m.id, getattr(m, "context", None))
        if declared in (None, ""):
            continue                    # a measurement that declares no context conforms
        if wanted not in _context_text(declared):
            results.append(Result(
                LAYER, f"{claim.id}:{m.id}", Status.FAILED,
                f"the claim is asserted in context {claim.context!r} but {m.id} is measured in "
                f"context {declared!r}; the number is being quoted for a different experiment"))
    return results


def _check_where(publication: Publication, claim: Claim) -> list[Result]:
    """The claim text must still be present in every rendering it declares."""
    if not claim.where:
        return []
    results: list[Result] = []
    renderings = publication.renderings()
    needle = normalise(claim.text).casefold()
    if not needle:
        return [Result(LAYER, claim.id, Status.FAILED,
                       "the claim has no text, so no rendering can carry it")]
    for name in claim.where:
        path = renderings.get(name)
        if path is None:
            results.append(Result(
                LAYER, f"{claim.id}@{name}", Status.FAILED,
                f"the claim declares the rendering {name!r}, which gate.json does not define "
                f"(it defines {sorted(renderings)}); the binding names nothing"))
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            results.append(Result(LAYER, f"{claim.id}@{name}", Status.UNAVAILABLE,
                                  f"{path} could not be read ({exc}); the claim was not "
                                  f"looked for"))
            continue
        if needle in normalise(text).casefold():
            results.append(Result(LAYER, f"{claim.id}@{name}", Status.VERIFIED,
                                  f"the claim text is present in {name}"))
        else:
            results.append(Result(
                LAYER, f"{claim.id}@{name}", Status.FAILED,
                f"the claim text {claim.text[:90]!r} does not appear in the rendering "
                f"{name!r}; the sentence the evidence supports is no longer in the paper"))
    return results


def _identical(a, b) -> bool:
    """Bit-identical in the sense that matters here: the same number, to the bit, so that no
    rounding explanation is available. int 1 and float 1.0 count as the same number."""
    if isinstance(a, bool) or isinstance(b, bool):
        return bool(a) is bool(b)
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return float(a) == float(b)
    return a == b


def check_identical_values(publication: Publication) -> list[Result]:
    """REVIEW_REQUIRED when two arms of one family hold bit-identical values.

    The family is a block plus the id stem before the final ``.suffix``; three or more
    members make it an arm family (`m5b.real`, `m5b.permuted`, `m5b.zeroed`). Two identical
    arms in a family of three is a review flag, not a failure: a control arm that reproduces
    another control arm exactly is more often a configuration bug than a finding, but a
    genuine identity is possible (a metric that saturates, two arms that cannot differ).
    """
    families: dict[tuple[str, str], list[Measurement]] = {}
    for m in publication.measurements:
        stem, _sep, suffix = m.id.rpartition(".")
        if not stem or not suffix:
            continue                    # an id with no suffix has no arm family
        families.setdefault((m.block, stem), []).append(m)
    results: list[Result] = []
    for (block, stem), members in sorted(families.items()):
        if len(members) < 3:
            continue
        for i, a in enumerate(members):
            for b in members[i + 1:]:
                if not _identical(a.value, b.value):
                    continue
                results.append(Result(
                    LAYER, f"{a.id}|{b.id}", Status.REVIEW_REQUIRED,
                    f"{a.id} and {b.id} in block {block!r} hold bit-identical values "
                    f"({a.value!r}); {len(members)} arms of {stem!r} were measured and two "
                    f"agree exactly. That is the signature of a control-arm configuration "
                    f"bug (the audit-view incident) as often as it is a result; the gate "
                    f"cannot decide which, and does not fail it"))
    return results


def _check_claim(publication: Publication, claim: Claim,
                 contexts: dict[str, object]) -> list[Result]:
    if claim.waiver is not None:
        reason = str(claim.waiver).strip()
        if not reason:
            return [Result(LAYER, claim.id, Status.FAILED,
                           "the claim declares a waiver with no reason; a waiver is printed in "
                           "the report, so it must justify itself")]
        # A waiver excuses judgement about a claim (whether the measurement supports the
        # sentence); it must not excuse *presence*. Otherwise a claim can be registered,
        # never printed, and waived into silence -- which is how a sentence that was deleted
        # from the paper still counts as published.
        waived = [Result(LAYER, claim.id, Status.WAIVED, f"waived: {reason}")]
        waived.extend(_check_where(publication, claim))
        return waived

    results: list[Result] = []
    if not claim.metrics:
        return [Result(LAYER, claim.id, Status.UNBOUND,
                       f"the claim {claim.text[:70]!r} names no measurement; nothing behind the "
                       f"sentence can be checked")]

    metric_results, bound = _check_metrics(publication, claim)
    results.extend(metric_results)
    results.extend(_check_context(claim, bound, contexts))
    where_results = _check_where(publication, claim)
    results.extend(where_results)

    if not results:
        results.append(Result(LAYER, claim.id, Status.VERIFIED,
                              f"the claim is bound to {len(bound)} measurement(s)"
                              + (" and declares no rendering" if not claim.where else "")))
    return results


def check(publication: Publication) -> list[Result]:
    """Every claim: bound, still present, and asserted in the context it was measured in."""
    if not publication.claims:
        return [Result(LAYER, "claims", Status.UNAVAILABLE,
                       "the publication registers no claims; the layer checked nothing")]
    contexts = measurement_contexts(publication)
    results: list[Result] = []
    for claim in publication.claims:
        results.extend(_check_claim(publication, claim, contexts))
    results.extend(check_identical_values(publication))
    return results