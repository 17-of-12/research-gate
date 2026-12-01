"""Tests for the measurement layer: recompute every value from its derivation.

The interesting cases are the rejections: an expression that imports, an expression
that opens a file, and an expression that divides by zero must all be FAILED
results, never exceptions escaping the gate.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from research_gate.derive import DerivationError
from research_gate.layers import measurements
from research_gate.model import load_publication
from research_gate.status import Status


def make_root(tmp_path: Path) -> Path:
    root = tmp_path / "pub"
    (root / "data").mkdir(parents=True)
    (root / "gate.json").write_text(json.dumps({
        "id": "test-publication",
        "layers": ["measurements"],
        "registries": {"measurements": "data/measurements.json"},
    }), encoding="utf-8")
    return root


def publish(root: Path, *, blocks=(), shape: str = "blocks"):
    """`blocks` is either a list of blocks (blocks shape) or of flat measurements
    (the single-object shape model.load_publication also accepts)."""
    if shape == "blocks":
        doc = {"blocks": list(blocks)}
    else:
        doc = {"block": "b1", "raw": {"x": 0.1}, "measurements": list(blocks)}
    (root / "data" / "measurements.json").write_text(json.dumps(doc), encoding="utf-8")
    return load_publication(root)


def block(numbers, raw=None, name: str = "b1"):
    return {"block": name, "raw": raw if raw is not None else {"x": 0.1, "y": 0.2},
            "numbers": list(numbers)}


def statuses(results) -> dict:
    return {r.subject: r.status for r in results}


def only(results, subject: str):
    matches = [r for r in results if r.subject == subject]
    assert len(matches) == 1, [str(r) for r in results]
    return matches[0]


# --------------------------------------------------------------------------- recompute
def test_derivation_that_matches_is_verified(tmp_path):
    root = make_root(tmp_path)
    pub = publish(root, blocks=[block([
        {"id": "m.sum", "value": 0.30000000000000004, "derivation": "raw.x + raw.y"}])])
    result = only(measurements.check(pub), "m.sum")
    assert result.layer == "measurements"
    assert result.status is Status.VERIFIED
    assert "0.3" in result.detail


def test_float_arithmetic_within_tolerance_is_verified(tmp_path):
    root = make_root(tmp_path)
    pub = publish(root, blocks=[block([
        {"id": "m.round", "value": 0.3, "derivation": "round(raw.x + raw.y, 10)"}])])
    assert only(measurements.check(pub), "m.round").status is Status.VERIFIED


def test_wrong_value_is_failed_and_prints_both_sides(tmp_path):
    root = make_root(tmp_path)
    pub = publish(root, blocks=[block([
        {"id": "m.bad", "value": 0.5, "derivation": "raw.x + raw.y"}])])
    result = only(measurements.check(pub), "m.bad")
    assert result.status is Status.FAILED
    assert "0.5" in result.detail and "0.3" in result.detail


def test_value_that_differs_by_more_than_the_tolerance_is_failed(tmp_path):
    root = make_root(tmp_path)
    pub = publish(root, blocks=[block([
        {"id": "m.tol", "value": 0.3000001, "derivation": "raw.x + raw.y"}])])
    assert only(measurements.check(pub), "m.tol").status is Status.FAILED


def test_missing_raw_block_is_failed(tmp_path):
    root = make_root(tmp_path)
    pub = publish(root, blocks=[{"block": "no_raw",
                                 "numbers": [{"id": "m.raw", "value": 1,
                                              "derivation": "raw.x"}]}])
    result = only(measurements.check(pub), "m.raw")
    assert result.status is Status.FAILED
    assert "raw" in result.detail


# --------------------------------------------------------------------------- rejections
def test_import_in_a_derivation_is_failed_not_raised(tmp_path):
    root = make_root(tmp_path)
    pub = publish(root, blocks=[block([
        {"id": "m.import", "value": 1,
         "derivation": "__import__('os').getpid()"}])])
    result = only(measurements.check(pub), "m.import")   # would raise if it leaked
    assert result.status is Status.FAILED
    assert "__import__" in result.detail


def test_open_in_a_derivation_is_failed_not_raised(tmp_path):
    root = make_root(tmp_path)
    # The expression names `raw` so that the evidence-reference rule does not refuse it
    # first: the point of this test is the evaluator, not the presence of the word.
    pub = publish(root, blocks=[block([
        {"id": "m.open", "value": 1,
         "derivation": "raw.open('/etc/passwd').read()"}])])
    result = only(measurements.check(pub), "m.open")
    assert result.status is Status.FAILED
    assert "not permitted" in result.detail


def test_underscore_attribute_is_failed(tmp_path):
    root = make_root(tmp_path)
    pub = publish(root, blocks=[block([
        {"id": "m.dunder", "value": 1, "derivation": "raw.__class__"}])])
    assert only(measurements.check(pub), "m.dunder").status is Status.FAILED


def test_empty_derivation_is_failed(tmp_path):
    root = make_root(tmp_path)
    pub = publish(root, blocks=[block([
        {"id": "m.empty", "value": 1, "derivation": ""}])])
    result = only(measurements.check(pub), "m.empty")
    assert result.status is Status.FAILED
    assert "empty derivation" in result.detail


def test_arithmetic_error_is_failed_not_raised(tmp_path):
    root = make_root(tmp_path)
    pub = publish(root, blocks=[block([
        {"id": "m.divzero", "value": 1, "derivation": "raw.x / 0"}],
        raw={"x": 0.1})])
    result = only(measurements.check(pub), "m.divzero")
    assert result.status is Status.FAILED
    assert "ZeroDivisionError" in result.detail


def test_derivation_error_never_propagates_as_an_exception(tmp_path):
    """The contract: a data defect is a Result, not an exception."""
    root = make_root(tmp_path)
    bad = ["__import__('os')", "open('/etc/passwd')", "lambda: 1", "[i for i in r]",
           "raw.x if True else 0", "unknown_name", "raw.x.real"]
    pub = publish(root, blocks=[block([
        {"id": f"m.bad{index}", "value": 0, "derivation": expr}
        for index, expr in enumerate(bad)])])
    results = measurements.check(pub)
    assert len(results) == len(bad)
    assert all(r.status is Status.FAILED for r in results), [str(r) for r in results]

    # and the underlying rejections really are DerivationError inside derive
    from research_gate.derive import evaluate
    for expr in bad:
        try:
            evaluate(expr, {"x": 0.1, "r": [1]})
        except DerivationError:
            continue
        except Exception as exc:  # noqa: BLE001
            raise AssertionError(
                f"{expr!r} raised {type(exc).__name__}, not DerivationError") from exc
        raise AssertionError(f"{expr!r} was permitted")


# --------------------------------------------------------------------------- unbound
def test_measurement_without_a_derivation_is_unbound(tmp_path):
    root = make_root(tmp_path)
    pub = publish(root, blocks=[block([{"id": "m.bare", "value": 1}])])
    result = only(measurements.check(pub), "m.bare")
    assert result.status is Status.UNBOUND
    assert "no derivation" in result.detail


def test_measurement_without_a_derivation_but_with_review_is_review_required(tmp_path):
    root = make_root(tmp_path)
    pub = publish(root, blocks=[block([
        {"id": "m.bare", "value": 1, "review": "value copied from a printed table"}])])
    result = only(measurements.check(pub), "m.bare")
    assert result.status is Status.REVIEW_REQUIRED
    assert "printed table" in result.detail


# --------------------------------------------------------------------------- duplicates
def test_duplicate_ids_are_failed_on_both_rows(tmp_path):
    root = make_root(tmp_path)
    pub = publish(root, blocks=[block([
        {"id": "m.dup", "value": 0.3, "derivation": "raw.x + raw.y"},
        {"id": "m.dup", "value": 0.3, "derivation": "raw.x + raw.y"},
        {"id": "m.fine", "value": 0.3, "derivation": "raw.x + raw.y"}])])
    results = measurements.check(pub)
    dupes = [r for r in results if r.subject == "m.dup"]
    assert [r.status for r in dupes] == [Status.FAILED, Status.FAILED]
    assert "duplicate" in dupes[0].detail
    assert only(results, "m.fine").status is Status.VERIFIED


# --------------------------------------------------------------------------- lists
def test_list_value_that_matches_is_verified(tmp_path):
    root = make_root(tmp_path)
    pub = publish(root, blocks=[block([
        {"id": "m.seeds", "value": [0.1, 0.2],
         "derivation": "[raw.x, raw.y]"}])])
    assert only(measurements.check(pub), "m.seeds").status is Status.VERIFIED


def test_list_value_mismatch_names_the_first_differing_index(tmp_path):
    root = make_root(tmp_path)
    pub = publish(root, blocks=[block([
        {"id": "m.seeds", "value": [0.1, 0.3],
         "derivation": "[raw.x, raw.y]"}])])
    result = only(measurements.check(pub), "m.seeds")
    assert result.status is Status.FAILED
    assert "index 1" in result.detail
    assert "0.3" in result.detail and "0.2" in result.detail


def test_list_length_mismatch_is_failed(tmp_path):
    root = make_root(tmp_path)
    pub = publish(root, blocks=[block([
        {"id": "m.seeds", "value": [0.1],
         "derivation": "[raw.x, raw.y]"}])])
    result = only(measurements.check(pub), "m.seeds")
    assert result.status is Status.FAILED
    assert "lengths differ" in result.detail


# --------------------------------------------------------------------------- shapes
def test_single_block_registry_shape_also_recomputes(tmp_path):
    root = make_root(tmp_path)
    pub = publish(root, shape="measurements", blocks=[
        {"id": "m.one", "value": 0.1, "derivation": "raw.x"}])
    assert only(measurements.check(pub), "m.one").status is Status.VERIFIED


def test_every_result_names_the_layer(tmp_path):
    root = make_root(tmp_path)
    pub = publish(root, blocks=[block([
        {"id": "m.ok", "value": 0.3, "derivation": "raw.x + raw.y"},
        {"id": "m.bare", "value": 1},
        {"id": "m.bad", "value": 9, "derivation": "raw.x"}])])
    results = measurements.check(pub)
    assert {r.layer for r in results} == {"measurements"}
    assert statuses(results) == {"m.ok": Status.VERIFIED, "m.bare": Status.UNBOUND,
                                 "m.bad": Status.FAILED}