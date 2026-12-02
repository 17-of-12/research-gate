"""Tests for the invariants layer.

The case that motivated it is a rate above 100 per hundred tool calls, reported twice in
succession, each time with a receipt that reproduced and a rendering that agreed. Every
binding was correct; the quantity was not a rate. These tests pin the arithmetic rules that
would have caught it.
"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from research_gate.layers import invariants          # noqa: E402
from research_gate.model import load_publication     # noqa: E402
from research_gate.status import Status              # noqa: E402

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def make(tmp_path: Path, numbers: list[dict]) -> Path:
    dest = tmp_path / "inv-pub"
    shutil.copytree(FIXTURES / "hygiene-pub", dest)
    man = json.loads((dest / "gate.json").read_text())
    man["layers"] = ["schema", "measurements", "invariants"]
    man["registries"].pop("hygiene", None)
    (dest / "gate.json").write_text(json.dumps(man))
    (dest / "data" / "measurements.json").write_text(json.dumps({
        "blocks": [{"block": "b", "raw": {"n": 10},
                    "numbers": numbers}]}))
    return dest


def statuses(results, mid):
    return [r.status for r in results if r.subject == mid]


def test_a_rate_above_its_basis_fails(tmp_path):
    root = make(tmp_path, [{"id": "r.bad", "value": 140.0, "unit": "per 100 tool calls",
                            "denominator": 10, "derivation": "raw.n * 14"}])
    results = invariants.check(load_publication(root))
    assert Status.FAILED in statuses(results, "r.bad")
    detail = " ".join(r.detail for r in results if r.status is Status.FAILED)
    assert "cannot be outside" in detail


def test_a_fraction_above_one_fails(tmp_path):
    root = make(tmp_path, [{"id": "f.bad", "value": 1.4, "unit": "fraction",
                            "denominator": 10, "derivation": "raw.n * 0.14"}])
    assert Status.FAILED in statuses(invariants.check(load_publication(root)), "f.bad")


def test_a_rate_without_a_denominator_fails(tmp_path):
    root = make(tmp_path, [{"id": "r.nodenom", "value": 3.0, "unit": "per 100 calls",
                            "derivation": "raw.n * 0.3"}])
    results = invariants.check(load_publication(root))
    assert [r for r in results if r.subject == "r.nodenom" and r.status is Status.FAILED]


def test_a_valid_rate_verifies_both_checks(tmp_path):
    root = make(tmp_path, [{"id": "r.ok", "value": 3.0, "unit": "per 100 tool calls",
                            "denominator": 1000, "derivation": "raw.n * 0.3"}])
    results = invariants.check(load_publication(root))
    assert statuses(results, "r.ok").count(Status.VERIFIED) == 2


def test_a_negative_count_fails(tmp_path):
    root = make(tmp_path, [{"id": "c.neg", "value": -2, "unit": "runs",
                            "derivation": "raw.n * -0.2"}])
    assert Status.FAILED in statuses(invariants.check(load_publication(root)), "c.neg")


def test_a_fractional_count_fails(tmp_path):
    root = make(tmp_path, [{"id": "c.frac", "value": 2.5, "unit": "events",
                            "derivation": "raw.n * 0.25"}])
    results = invariants.check(load_publication(root))
    detail = " ".join(r.detail for r in results if r.subject == "c.frac")
    assert "cannot be fractional" in detail


def test_bounded_by_is_enforced(tmp_path):
    root = make(tmp_path, [
        {"id": "sub", "value": 20, "unit": "runs", "bounded_by": "sup", "derivation": "raw.n * 2"},
        {"id": "sup", "value": 10, "unit": "runs", "derivation": "raw.n"},
    ])
    results = invariants.check(load_publication(root))
    failed = [r for r in results if r.status is Status.FAILED and "exceeds" in r.detail]
    assert failed, [r.detail for r in results]


def test_bounded_by_unknown_measurement_fails(tmp_path):
    root = make(tmp_path, [{"id": "sub", "value": 1, "unit": "difference",
                            "bounded_by": "nope", "derivation": "raw.n * 0.1"}])
    results = invariants.check(load_publication(root))
    assert any("not a registered measurement" in r.detail for r in results)


def test_a_difference_without_a_bound_is_unavailable_not_verified(tmp_path):
    root = make(tmp_path, [{"id": "d", "value": -2.0, "unit": "difference",
                            "derivation": "raw.n * -0.2"}])
    results = invariants.check(load_publication(root))
    # one aggregated result names the unit and the measurements it covers
    unknown = [r for r in results if r.status is Status.UNAVAILABLE and r.subject == "unit:difference"]
    assert unknown, [r.detail for r in results]
    assert "d" in unknown[0].evidence.get("measurements", [])


def test_a_unit_less_measurement_is_unavailable(tmp_path):
    root = make(tmp_path, [{"id": "u", "value": 1.0, "derivation": "raw.n * 0.1"}])
    results = invariants.check(load_publication(root))
    assert any(r.status is Status.UNAVAILABLE and r.subject == "unit:<none>" for r in results)


def test_no_measurements_at_all_is_unavailable(tmp_path):
    root = make(tmp_path, [])
    results = invariants.check(load_publication(root))
    assert all(r.status in (Status.UNAVAILABLE, Status.FAILED) for r in results)
