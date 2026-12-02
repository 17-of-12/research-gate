"""The invariants layer: is a number arithmetically possible, whatever its evidence?

Every other layer asks whether a value follows from its receipt, its rendering or its
claim. None of them asks whether the value is the kind of quantity it claims to be. Two
successive analyses of the same publication reported rates above 100 per hundred tool
calls, each time with a receipt that reproduced and a rendering that agreed, because the
numerator was counted over a different window from the denominator. A binding layer cannot
see that: the number is bound correctly to a wrong quantity.

This layer is deliberately narrow. It checks only what is decidable from the registry
without domain knowledge:

* a rate lies between zero and its own denominator basis: a fraction in [0, 1], a
  percentage in [0, 100], a `per 100 ...` rate in [0, 100];
* a rate declares a denominator, and the denominator is positive;
* a count is a non-negative integer -- a run cannot number two and a half;
* a declared `bounded_by` relation holds: this value is no greater than the named
  measurement's value, so a subset cannot exceed its superset.

It does not check that a rate's numerator and denominator cover the same population. That
is the defect that produced the two failures above, and no registry-only check can see it:
only an analysis-level test over the data can. docs/LAYERS.md says so at this layer's
section rather than leaving the omission to be discovered by the next reviewer.

A measurement whose unit is not a unit this layer recognises is skipped and reported as
UNAVAILABLE, not as verified: silence is not a pass.
"""
from __future__ import annotations

import re

from ..model import Publication
from ..status import Result, Status

LAYER = "invariants"

#: Units that make a number a rate over a denominator basis, with the maximum possible.
RATE_UNITS = (
    (re.compile(r"^fraction$"), 1.0),
    (re.compile(r"^percent(age)?$"), 100.0),
    (re.compile(r"^per[ _]100(?: |$)"), 100.0),
)

#: Units that make a number a count, which must be a non-negative integer.
COUNT_UNITS = re.compile(
    r"^(runs?|events?|windows?|files?|tokens?|tools?|calls?|sessions?|items?|rows?|"
    r"cases?|boundar(?:y|ies)|deciles?|arms?|compactions?)$"
)


def _num(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    return None


def check(pub: Publication) -> list[Result]:
    if not pub.measurements:
        return [Result(LAYER, "measurements", Status.UNAVAILABLE,
                       "no measurements are registered, so no invariant could be applied",
                       {"check": "presence"})]

    by_id = pub.by_id()
    results: list[Result] = []
    unknown_units: dict[str, list[str]] = {}
    checked = 0
    for m in pub.measurements:
        v = _num(m.value)
        unit = (getattr(m, "unit", None) or "").strip()
        if v is None:
            continue
        if not unit:
            unknown_units.setdefault('<none>', []).append(m.id)
            continue

        rate_max = None
        kind_known = False
        for rx, cap in RATE_UNITS:
            if rx.search(unit):
                rate_max = cap
                break
        if rate_max is not None:
            checked += 1
            denom = getattr(m, "denominator", None)
            if denom is None:
                results.append(Result(LAYER, m.id, Status.FAILED,
                                      f"{m.id} is a rate ({unit!r}) with no denominator: a rate "
                                      f"whose basis is unstated cannot be bounded",
                                      {"check": "denominator"}))
            else:
                d = _num(denom)
                if d is None or d <= 0:
                    results.append(Result(LAYER, m.id, Status.FAILED,
                                          f"{m.id} declares denominator {denom!r}; a rate over a "
                                          f"non-positive or non-numeric basis is not a rate",
                                          {"check": "denominator"}))
                else:
                    results.append(Result(LAYER, m.id, Status.VERIFIED,
                                          f"rate over {d:g}, inside the registry's basis",
                                          {"check": "denominator", "denominator": d}))
            if v < 0 or v > rate_max:
                results.append(Result(
                    LAYER, m.id, Status.FAILED,
                    f"{m.id} = {v:g} with unit {unit!r}: a rate over this basis cannot be "
                    f"outside [0, {rate_max:g}]. Either the numerator covers a different window "
                    f"from the denominator, or the unit is wrong",
                    {"check": "rate-bound", "value": v, "bound": rate_max}))
            else:
                results.append(Result(LAYER, m.id, Status.VERIFIED,
                                      f"{v:g} lies inside [0, {rate_max:g}] for unit {unit!r}",
                                      {"check": "rate-bound", "value": v, "bound": rate_max}))
            kind_known = True
        elif COUNT_UNITS.search(unit):
            checked += 1
            if v < 0:
                results.append(Result(LAYER, m.id, Status.FAILED,
                                      f"{m.id} is a count ({unit!r}) with value {v:g}: a count "
                                      f"cannot be negative", {"check": "count-sign"}))
            elif not float(v).is_integer():
                results.append(Result(LAYER, m.id, Status.FAILED,
                                      f"{m.id} is a count ({unit!r}) with value {v:g}: a count "
                                      f"cannot be fractional, so the value is a rate printed as "
                                      f"a count or the unit is wrong", {"check": "count-integral"}))
            else:
                results.append(Result(LAYER, m.id, Status.VERIFIED,
                                      f"count {v:g} is a non-negative integer",
                                      {"check": "count"}))

        bounded = getattr(m, "bounded_by", None)
        if not bounded:
            if not kind_known:
                unknown_units.setdefault(unit, []).append(m.id)
            continue

        checked += 1
        for target in ([bounded] if isinstance(bounded, str) else list(bounded)):
            other = by_id.get(target)
            if other is None:
                results.append(Result(LAYER, m.id, Status.FAILED,
                                      f"{m.id} declares bounded_by {target!r}, which is not a "
                                      f"registered measurement; the bound checks nothing",
                                      {"check": "bounded-by-unknown"}))
                continue
            ov = _num(other.value)
            if ov is None:
                results.append(Result(LAYER, m.id, Status.UNAVAILABLE,
                                      f"{m.id} is bounded by {target}, whose value is not numeric",
                                      {"check": "bounded-by-value"}))
                continue
            if v > ov:
                results.append(Result(LAYER, m.id, Status.FAILED,
                                      f"{m.id} = {v:g} exceeds its declared bound {target} = "
                                      f"{ov:g}: a subset cannot be larger than its superset",
                                      {"check": "bounded-by", "value": v, "bound": ov}))
            else:
                results.append(Result(LAYER, m.id, Status.VERIFIED,
                                      f"{v:g} <= {target} = {ov:g}",
                                      {"check": "bounded-by", "value": v, "bound": ov}))

    for unit, ids in sorted(unknown_units.items()):
        shown = ', '.join(ids[:4]) + (f' and {len(ids) - 4} more' if len(ids) > 4 else '')
        results.append(Result(
            LAYER, f"unit:{unit}", Status.UNAVAILABLE,
            f"unit {unit!r} is neither a rate nor a count, so these {len(ids)} measurements "
            f"cannot be bounded by this layer ({shown}); declare `bounded_by` on one to make it "
            f"checkable, or accept that the layer does not cover it",
            {"check": "unit", "unit": unit, "measurements": ids}))

    if checked == 0 and not any(r.status is Status.FAILED for r in results):
        results.append(Result(LAYER, "measurements", Status.UNAVAILABLE,
                              "no measurement carried a unit this layer can bound, so nothing "
                              "was checked", {"check": "coverage"}))
    return results
