"""Layer: statistics -- deterministic structural checks on derived quantities.

**This layer does not do statistics.** It checks four mechanical properties of a
derived quantity, and nothing else:

* a percentage declares its denominator (a percentage with no n is a claim with no
  basis) and the denominator is a positive count;
* a percentage render rounds from the stored value (`value * 100`, at the precision
  the render prints);
* an interval is increasing, and a declared point lies inside it;
* the value is a finite real number (NaN and infinity are not measurements), and a
  per-seed list, when declared, has the stored value as its mean.

Every question that needs a statistician is `REVIEW_REQUIRED`, with the reason
stated on the result:

    was the right test used            -> test choice and multiplicity
    is the interval method appropriate -> the gate checks a bracket, not coverage
    is n adequate                      -> n is declared; adequacy is a judgement
    are the seeds representative       -> the gate checks a mean, not a design

The gate never infers a p-value, a confidence interval, a variance or a sampling
assumption from a number. That is the line between deterministic verification and
peer review, and this module stays on the deterministic side of it.

One measurement yields exactly one Result, in this precedence:

    FAILED           a structural check disagreed (both sides printed)
    REVIEW_REQUIRED  the structure holds and a judgement remains (`detail` says what)
    VERIFIED         the structure holds and nothing about the value needs judgement

Optional annotations (`per_seed`, `point`, `kind`) are read from the measurement
entry in the raw registry: `model.Measurement` does not carry them. If the dataclass
grows those fields they win, so this layer keeps working either way.
"""
from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import Any

from ..model import Publication
from ..status import Result, Status

LAYER = "statistics"

TOLERANCE = 1e-9

#: Unicode spellings of a sign that a render may use for the same number.
_SIGNS = {"\u2212": "-", "\u2013": "-", "\u2014": "-", "\u2012": "-"}

_PERCENT = re.compile(r"[+-]?\d+(?:,\d{3})*(?:\.\d+)?\s*%")

#: Measurement kinds that denote a hypothesis test rather than a quantity.
_TEST_KINDS = {"test", "p", "p_value", "pvalue", "significance", "significance_test"}
_TEST_SUFFIXES = {"p", "p_value", "pvalue", "pval", "sig"}


def _show(value: Any) -> str:
    if isinstance(value, float):
        return f"{value:.10g}"
    if isinstance(value, list):
        return "[" + ", ".join(_show(v) for v in value) + "]"
    return str(value)


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _same(expected: Any, actual: Any, tol: float = TOLERANCE) -> bool:
    """Relative-equality, the same rule the measurement layer recomputes with."""
    if isinstance(expected, bool) or isinstance(actual, bool):
        return expected == actual
    if _is_number(expected) and _is_number(actual):
        if expected == actual:
            return True
        return abs(expected - actual) <= tol * max(1.0, abs(expected), abs(actual))
    if isinstance(expected, list) and isinstance(actual, list):
        return (len(expected) == len(actual)
                and all(_same(a, b, tol) for a, b in zip(expected, actual)))
    return expected == actual


def _non_finite(value: Any) -> bool:
    if isinstance(value, bool):
        return False
    if isinstance(value, float):
        return not math.isfinite(value)
    if isinstance(value, list):
        return any(_non_finite(v) for v in value)
    return False


def _numeric(value: Any) -> bool:
    """A number, or a flat list of numbers."""
    if _is_number(value):
        return True
    return isinstance(value, list) and all(_is_number(v) for v in value)


# --------------------------------------------------------------------------- renders
def _normalise(text: str) -> str:
    """Strip the house-style/LaTeX spelling of a number so `25.5\\%` reads as 25.5 %."""
    for bad, good in _SIGNS.items():
        text = text.replace(bad, good)
    for bad in ("{,}", "$", "{", "}"):
        text = text.replace(bad, "")
    # LaTeX spacing and escaping: \%, \, \; \! \  and any doubling of them.
    return re.sub(r"\\+", "", text)


def _percentages(renders: list[str]) -> list[tuple[str, float, int]]:
    """Every percentage a render prints, as (render, percent, decimal places).

    A LaTeX or prose render such as ``25.5\\%`` prints 25.5 with one decimal place.
    The decimal places the render prints are the declared precision, which is where
    all the rounding lives.
    """
    found: list[tuple[str, float, int]] = []
    for render in renders:
        for match in _PERCENT.finditer(_normalise(render)):
            token = match.group(0)[:-1].strip().replace(",", "")
            if token.startswith("+"):
                token = token[1:]
            try:
                percent = float(token)
            except ValueError:      # pragma: no cover - the regex only matches numbers
                continue
            places = len(token.split(".")[1]) if "." in token else 0
            found.append((render, percent, places))
    return found


# --------------------------------------------------------------------------- registry
def _raw_records(publication: Publication) -> dict[str, dict]:
    """Measurement id -> its raw registry entry, for the annotations the dataclass drops.

    `model.Measurement` carries id, value, derivation, renders, block, receipt, unit,
    denominator and review; `per_seed`, `point` and `kind` are read from here. The
    three registry shapes `model.load_publication` accepts are handled identically;
    a missing or malformed registry yields an empty map.
    """
    registries = publication.manifest.get("registries")
    rel = registries.get("measurements") if isinstance(registries, dict) else None
    if not isinstance(rel, str) or not rel.strip():
        return {}
    path = Path(rel)
    if not path.is_absolute():
        path = publication.root / path
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}

    records: dict[str, dict] = {}

    def add(num: Any) -> None:
        if not isinstance(num, dict):
            return
        mid = num.get("id")
        if isinstance(mid, str) and mid and mid not in records:
            records[mid] = num             # first registration wins, as in model.py

    if isinstance(doc, dict) and isinstance(doc.get("blocks"), list):
        for block in doc["blocks"]:
            if isinstance(block, dict):
                for num in block.get("numbers") or block.get("measurements") or []:
                    add(num)
    elif isinstance(doc, dict) and isinstance(doc.get("measurements"), list):
        for num in doc["measurements"]:
            add(num)
    elif isinstance(doc, list):
        for num in doc:
            add(num)
    return records


def _declared(measurement, record: dict | None, name: str) -> Any:
    """An optional annotation: the dataclass field if present, else the raw registry."""
    value = getattr(measurement, name, None)
    if value is None and isinstance(record, dict):
        value = record.get(name)
    return value


def _kind(measurement, record: dict | None) -> str:
    kind = _declared(measurement, record, "kind")
    return kind.strip().lower() if isinstance(kind, str) else ""


# --------------------------------------------------------------------------- one check
def _renders(measurement) -> list[str]:
    """The render strings of a measurement, tolerating a lone string.

    `model.Measurement.from_dict` splats a scalar `render` into a character list; a
    registry that writes `"render": "25.5\\%"` therefore arrives as nine one-letter
    renders. "A percent sign appeared in a render" must not become a punctuation
    check, so a list of one-character strings is re-joined.
    """
    renders = [r for r in measurement.renders if isinstance(r, str)]
    if len(renders) > 1 and all(len(r) == 1 for r in renders):
        return ["".join(renders)]
    return renders


def _check_one(measurement, record: dict | None) -> Result:
    mid = measurement.id
    value = measurement.value
    renders = _renders(measurement)
    denominator = measurement.denominator
    kind = _kind(measurement, record)

    failures: list[str] = []
    judgements: list[str] = []
    passed: list[str] = []

    # --- sign/scale sanity: a measurement is a finite real number -----------------
    if not _numeric(value):
        failures.append(f"value {_show(value)} is not a number (or a list of numbers), "
                        f"so no statistic can be checked")
    elif _non_finite(value):
        failures.append(f"value {_show(value)} is not finite; NaN and infinity are not "
                        f"measurements")
    else:
        passed.append(f"finite value {_show(value)}")

    # --- denominator presence and percentage consistency --------------------------
    percent_renders = [r for r in renders if "%" in r]
    percentages = _percentages(renders)
    if percent_renders and not percentages:
        failures.append(f"render(s) {percent_renders!r} look like percentages but no "
                        f"number could be read from them")
    if percentages:
        printed = ", ".join(repr(p[0]) for p in percentages)
        if denominator is None:
            failures.append(f"renders {printed} as a percentage but declares no "
                            f"denominator (n); a percentage with no n is a claim with "
                            f"no basis")
        elif not _is_number(denominator) or denominator <= 0:
            failures.append(f"denominator {_show(denominator)} is not a positive count; "
                            f"a percentage needs a positive n")
        else:
            passed.append(f"percentage with n={_show(denominator)}")
            if _is_number(value) and 0.0 <= value <= 1.0:
                for render, shown, places in percentages:
                    expected = round(value * 100, places)
                    if abs(shown - expected) > 0.5 * 10 ** -places + 1e-12:
                        failures.append(
                            f"render {render!r} prints {_show(shown)}% but value "
                            f"{_show(value)} x 100 = {_show(value * 100)}, which rounds "
                            f"to {_show(expected)}% at {places} decimal place(s)")
                passed.append("percentage matches value x 100")
            elif _is_number(value):
                judgements.append(
                    f"a render spells the value as a percentage ({printed}) but the "
                    f"value {_show(value)} is outside [0,1]; the gate cannot tell "
                    f"whether the value is a fraction or an already-scaled percent, so "
                    f"the ratio is not checked by rounding")
            judgements.append(
                f"n adequacy: n={_show(denominator)} is declared and the percentage "
                f"rounds from the value, but whether that n is large enough for the "
                f"claim, and how it was sampled, is a judgement the gate does not make")

    # --- interval brackets its point ---------------------------------------------
    is_interval = kind == "interval" or mid.lower().endswith(".ci")
    if is_interval:
        if not (isinstance(value, list) and len(value) == 2
                and all(_is_number(v) for v in value)):
            failures.append(f"declared as an interval ({kind or 'id ends .ci'}), but "
                            f"value {_show(value)} is not a [low, high] pair of numbers")
        else:
            low, high = value
            if not low < high:
                failures.append(f"interval [{_show(low)}, {_show(high)}] is not "
                                f"increasing; low < high is required")
            point = _declared(measurement, record, "point")
            if point is not None:
                if not _is_number(point):
                    failures.append(f"point {_show(point)} is not a number")
                elif not (low <= point <= high):
                    failures.append(f"point {_show(point)} lies outside the interval "
                                    f"[{_show(low)}, {_show(high)}]")
            passed.append("interval bracket")
        judgements.append(
            "interval method: the gate checks that the interval increases and brackets "
            "the declared point, not that the interval estimate, its coverage or the "
            "method that produced it are appropriate")

    # --- cross-seed consistency ---------------------------------------------------
    seeds = _declared(measurement, record, "per_seed")
    if seeds is not None:
        if not isinstance(seeds, list) or not seeds:
            failures.append(f"per_seed {_show(seeds)} must be a non-empty list of "
                            f"per-seed values")
        elif not all(_is_number(s) for s in seeds) or _non_finite(seeds):
            failures.append(f"per_seed {_show(seeds)} contains a non-numeric or "
                            f"non-finite value")
        else:
            mean = sum(seeds) / len(seeds)
            if _is_number(value):
                if not _same(mean, value):
                    failures.append(f"value {_show(value)} != mean(per_seed "
                                    f"{_show(seeds)}) = {_show(mean)}")
                passed.append(f"cross-seed mean over {len(seeds)} seed(s)")
            elif isinstance(value, list):
                if not _same(seeds, value):
                    failures.append(f"per_seed {_show(seeds)} is declared, so value "
                                    f"should be their mean {_show(mean)}, but value is "
                                    f"the list {_show(value)}")
                else:
                    passed.append("value is the declared per-seed list")
            judgements.append(
                f"seed set: the gate checks the mean of the {len(seeds)} declared "
                f"seed(s), not that the seeds are representative or independent, that "
                f"they were chosen before the run, or that the spread is reported")

    # --- hypothesis tests: names, not inference -----------------------------------
    suffix = mid.rsplit(".", 1)[-1].lower()
    if kind in _TEST_KINDS or suffix in _TEST_SUFFIXES:
        if _is_number(value) and not 0.0 <= value <= 1.0:
            failures.append(f"a p-value/test statistic ({mid}) has value "
                            f"{_show(value)}, which is outside [0,1]")
        judgements.append(
            "test choice and multiplicity: the gate can see that this measurement is a "
            "test statistic and that it lies in [0,1]; whether the test, its "
            "assumptions and any multiplicity correction are appropriate is a "
            "judgement it does not make")

    if failures:
        detail = "; ".join(failures)
        if judgements:
            detail += " | review required: " + "; ".join(judgements)
        return Result(LAYER, mid, Status.FAILED, detail,
                      evidence={"value": value, "renders": renders,
                                "denominator": denominator})
    if judgements:
        return Result(LAYER, mid, Status.REVIEW_REQUIRED,
                      "structural checks passed (" + "; ".join(passed) +
                      "); review required: " + "; ".join(judgements),
                      evidence={"value": value, "renders": renders,
                                "denominator": denominator})
    return Result(LAYER, mid, Status.VERIFIED,
                  "structural checks passed (" + "; ".join(passed) + "); no "
                  "denominator, interval, seed set or test statistic is declared, so "
                  "nothing statistical needs judgement",
                  evidence={"value": value, "renders": renders})


def check(publication: Publication) -> list[Result]:
    """One Result per measurement: structurally consistent, inconsistent, or reviewable.

    Never raises for a data defect: a NaN, a percentage with no n, an inverted
    interval and a mean that does not match its seeds are all Results.
    """
    records = _raw_records(publication)
    return [_check_one(m, records.get(m.id)) for m in publication.measurements]