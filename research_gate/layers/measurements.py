"""Layer: measurements -- does every stored value equal its derivation over the
receipt?

The check is a recomputation, not a lookup. A measurement's `derivation` is an
expression over its block's `raw` fields; it is evaluated by
`research_gate.derive.evaluate`, whose AST allow-list refuses imports, calls to
anything but a handful of pure builtins, comprehensions, lambdas and any attribute
whose name starts with `_`. A rejected derivation is a FAILED carrying the
rejection -- never an exception escaping the gate -- because a registry that can
execute code is a registry that can lie about arithmetic while looking auditable.

    VERIFIED         the derivation evaluates and equals the stored value
    FAILED           it does not (both sides are printed), it is not allowed, or the
                     registry is ambiguous (two rows for one id, no raw block)
    UNBOUND          there is no derivation, so there is nothing to recompute
    REVIEW_REQUIRED  there is no derivation and the registry says why (`review`)

A value may be a list (per-seed results, an interval): every element is compared at
the same 1e-9 relative tolerance and a mismatch names the first differing index.

`model.Measurement` keeps the block's *name* but not the block's `raw` mapping, so
this layer reads the measurements registry once itself. Reported upstream rather
than worked around in `model.py`, which this layer does not own.
"""
from __future__ import annotations

import re

import json
from collections import Counter
from pathlib import Path
from typing import Any

from ..derive import DerivationError, evaluate
from ..model import Publication
from ..status import Result, Status

LAYER = "measurements"

TOLERANCE = 1e-9


def _show(value: Any) -> str:
    if isinstance(value, float):
        return f"{value:.10g}"
    if isinstance(value, list):
        return "[" + ", ".join(_show(v) for v in value) + "]"
    if isinstance(value, dict):
        return "{" + ", ".join(f"{k!r}: {_show(v)}" for k, v in value.items()) + "}"
    return str(value)


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def same(expected: Any, actual: Any, tol: float = TOLERANCE) -> bool:
    """Relative-equality, as the reference gate defines it.

    Numbers compare with a relative tolerance (so 0.1 + 0.2 equals the 0.3 a receipt
    stores); bools compare by identity (True is not 1); lists compare elementwise and
    must have the same length.
    """
    if isinstance(expected, bool) or isinstance(actual, bool):
        return expected == actual
    if _is_number(expected) and _is_number(actual):
        if expected == actual:
            return True
        return abs(expected - actual) <= tol * max(1.0, abs(expected), abs(actual))
    if isinstance(expected, list) and isinstance(actual, list):
        return (len(expected) == len(actual)
                and all(same(a, b, tol) for a, b in zip(expected, actual)))
    return expected == actual


def _first_difference(expected: Any, actual: Any) -> str:
    """Where two values first disagree, for a failure that says what to fix."""
    if isinstance(expected, list) and isinstance(actual, list):
        for index, (want, got) in enumerate(zip(expected, actual)):
            if not same(want, got):
                return f"; first difference at index {index}: value {_show(want)} != {_show(got)}"
        if len(expected) != len(actual):
            return (f"; lengths differ: value has {len(expected)} element(s), the "
                    f"derivation produced {len(actual)}")
    return ""


def _registry_path(publication: Publication) -> Path | None:
    registries = publication.manifest.get("registries")
    rel = registries.get("measurements") if isinstance(registries, dict) else None
    if not isinstance(rel, str) or not rel.strip():
        return None
    path = Path(rel)
    return path if path.is_absolute() else publication.root / path


def _raw_blocks(publication: Publication) -> dict[str, Any]:
    """block name -> the block's `raw` mapping, for every block that declares one.

    Mirrors the three registry shapes `model.load_publication` accepts (`blocks`,
    a single `measurements` object, a flat list of measurements). A missing or
    malformed registry yields an empty map: the measurement layer then reports each
    derivation as un-evaluable rather than raising.
    """
    path = _registry_path(publication)
    if path is None:
        return {}
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}

    raws: dict[str, Any] = {}

    def put(name: Any, raw: Any) -> None:
        key = name if isinstance(name, str) and name else "?"
        raws.setdefault(key, raw)     # first registration wins; order is stable

    if isinstance(doc, dict) and isinstance(doc.get("blocks"), list):
        for block in doc["blocks"]:
            if isinstance(block, dict) and "raw" in block:
                put(block.get("block"), block.get("raw"))
    elif isinstance(doc, dict) and isinstance(doc.get("measurements"), list):
        if "raw" in doc:
            for num in doc["measurements"]:
                if isinstance(num, dict):
                    # model.py names this block from the measurement entry itself
                    put(num.get("block", "?"), doc.get("raw"))
    elif isinstance(doc, list):
        for num in doc:
            if isinstance(num, dict) and "raw" in num:
                put(num.get("block"), num.get("raw"))
    return raws


def _check_one(measurement, raws: dict[str, Any]) -> Result:
    mid = measurement.id
    derivation = measurement.derivation
    value = measurement.value

    if derivation is None:
        if measurement.review:
            return Result(LAYER, mid, Status.REVIEW_REQUIRED,
                          f"no derivation; review requested: {measurement.review}",
                          evidence={"value": value})
        return Result(LAYER, mid, Status.UNBOUND,
                      f"no derivation to recompute; value {_show(value)} is asserted, "
                      f"not derived", evidence={"value": value})

    if measurement.block not in raws:
        return Result(LAYER, mid, Status.FAILED,
                      f"block {measurement.block!r} declares no 'raw' fields, so "
                      f"{derivation!r} cannot be evaluated over anything",
                      evidence={"block": measurement.block, "derivation": derivation})

    # A derivation that names no evidence is the number restated: `0.2550813` "derives"
    # any value equal to itself, and the row verifies without the receipt being read. An
    # adversarial review used exactly this to pass a measurement whose receipt said
    # something else. Requiring the expression to touch the evidence costs nothing and
    # makes "recomputed from the receipt" mean what it says.
    if not str(derivation or "").strip():
        return Result(LAYER, mid, Status.FAILED,
                      f"empty derivation for {mid!r}: a measurement with nothing behind it is "
                      f"unbound, not verified",
                      evidence={"block": measurement.block})
    if not re.search(r"\b(raw|receipt)\b", str(derivation)):
        return Result(LAYER, mid, Status.FAILED,
                      f"derivation {derivation!r} names no evidence; a derivation has to read "
                      f"the receipt's raw fields, or it is the registered value restated and "
                      f"the receipt was never consulted",
                      evidence={"block": measurement.block, "derivation": derivation})

    raw = raws[measurement.block]
    try:
        got = evaluate(derivation, raw)
    except DerivationError as exc:
        return Result(LAYER, mid, Status.FAILED,
                      f"derivation {derivation!r} is not permitted: {exc}",
                      evidence={"block": measurement.block, "derivation": derivation})
    except Exception as exc:  # noqa: BLE001 - an arithmetic defect is a FAILED, not a crash
        return Result(LAYER, mid, Status.FAILED,
                      f"derivation {derivation!r} raised {type(exc).__name__}: {exc}",
                      evidence={"block": measurement.block, "derivation": derivation})

    if same(value, got):
        return Result(LAYER, mid, Status.VERIFIED,
                      f"value {_show(value)} == {derivation} = {_show(got)}",
                      evidence={"value": value, "derived": got,
                                "block": measurement.block})
    return Result(LAYER, mid, Status.FAILED,
                  f"value {_show(value)} != {derivation} = {_show(got)}"
                  f"{_first_difference(value, got)}",
                  evidence={"value": value, "derived": got,
                            "block": measurement.block})


def check(publication: Publication) -> list[Result]:
    """One Result per measurement: recomputed, unbound, or ambiguous.

    Never raises for a data defect: a disallowed expression, a missing raw block and
    a duplicate id are Results, not exceptions.
    """
    raws = _raw_blocks(publication)
    counts = Counter(m.id for m in publication.measurements)
    results: list[Result] = []
    for measurement in publication.measurements:
        if counts[measurement.id] > 1:
            results.append(Result(
                LAYER, measurement.id, Status.FAILED,
                f"duplicate measurement id: {counts[measurement.id]} rows declare "
                f"{measurement.id!r}, so no claim can say which value it cites; "
                f"derivation {measurement.derivation!r} not evaluated",
                evidence={"occurrences": counts[measurement.id]}))
            continue
        results.append(_check_one(measurement, raws))
    return results