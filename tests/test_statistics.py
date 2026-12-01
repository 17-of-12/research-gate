"""Tests for the statistics layer: structural checks only.

The module must *not* infer anything. The tests here pin both halves of that: the
mechanical checks fail loudly, and every question of adequacy comes back as
REVIEW_REQUIRED with a reason attached.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from research_gate.layers import statistics
from research_gate.model import load_publication
from research_gate.status import Status


def make_root(tmp_path: Path) -> Path:
    root = tmp_path / "pub"
    (root / "data").mkdir(parents=True)
    (root / "gate.json").write_text(json.dumps({
        "id": "test-publication",
        "layers": ["statistics"],
        "registries": {"measurements": "data/measurements.json"},
    }), encoding="utf-8")
    return root


def publish(root: Path, numbers, *, raw=None):
    doc = {"blocks": [{"block": "b1", "raw": raw or {}, "numbers": list(numbers)}]}
    (root / "data" / "measurements.json").write_text(json.dumps(doc), encoding="utf-8")
    return load_publication(root)


def only(results, subject: str):
    matches = [r for r in results if r.subject == subject]
    assert len(matches) == 1, [str(r) for r in results]
    return matches[0]


def check_one(tmp_path, number):
    root = make_root(tmp_path)
    return only(statistics.check(publish(root, [number])), number["id"])


# --------------------------------------------------------------------------- percentages
def test_percentage_without_a_denominator_is_failed(tmp_path):
    result = check_one(tmp_path, {"id": "m.pct", "value": 0.2551,
                                  "render": ["25.5\\%"]})
    assert result.layer == "statistics"
    assert result.status is Status.FAILED
    assert "denominator" in result.detail


def test_percentage_that_rounds_from_its_value_is_review_required(tmp_path):
    result = check_one(tmp_path, {"id": "m.pct", "value": 0.2551, "denominator": 328,
                                  "render": ["25.5\\%"]})
    assert result.status is Status.REVIEW_REQUIRED
    assert "n adequacy" in result.detail
    assert "n=328" in result.detail


def test_percentage_that_disagrees_with_its_denominator_is_failed(tmp_path):
    result = check_one(tmp_path, {"id": "m.pct", "value": 0.2551, "denominator": 328,
                                  "render": ["25.4\\%"]})
    assert result.status is Status.FAILED
    assert "25.4" in result.detail
    assert "25.5" in result.detail


def test_percentage_at_two_decimal_places_is_checked_at_that_precision(tmp_path):
    result = check_one(tmp_path, {"id": "m.pct", "value": 0.2551, "denominator": 337,
                                  "render": ["25.51 %"]})
    assert result.status is Status.REVIEW_REQUIRED   # matches at 2 dp; n adequacy remains


def test_percentage_render_with_no_readable_number_is_failed(tmp_path):
    result = check_one(tmp_path, {"id": "m.pct", "value": 0.2551, "denominator": 328,
                                  "render": ["not-a-number\\%"]})
    assert result.status is Status.FAILED
    assert "could be read" in result.detail


def test_percentage_render_written_as_one_string_is_still_read(tmp_path):
    # model.Measurement splats a scalar render into characters; the layer re-joins them.
    result = check_one(tmp_path, {"id": "m.pct", "value": 0.2551, "denominator": 328,
                                  "render": "25.5\\%"})
    assert result.status is Status.REVIEW_REQUIRED
    assert "n adequacy" in result.detail


def test_zero_denominator_is_failed(tmp_path):
    result = check_one(tmp_path, {"id": "m.pct", "value": 0.2551, "denominator": 0,
                                  "render": ["25.5\\%"]})
    assert result.status is Status.FAILED
    assert "positive count" in result.detail


def test_percentage_whose_value_is_outside_the_unit_interval_needs_review(tmp_path):
    result = check_one(tmp_path, {"id": "m.pct", "value": 25.5, "denominator": 328,
                                  "render": ["25.5\\%"]})
    assert result.status is Status.REVIEW_REQUIRED
    assert "outside [0,1]" in result.detail


# --------------------------------------------------------------------------- intervals
def test_inverted_interval_is_failed(tmp_path):
    result = check_one(tmp_path, {"id": "m.effect.ci", "value": [0.5, 0.4]})
    assert result.status is Status.FAILED
    assert "not increasing" in result.detail


def test_interval_or_id_suffix_selects_the_interval_check(tmp_path):
    by_kind = check_one(tmp_path / "kind", {"id": "m.effect", "kind": "interval",
                                            "value": [0.5, 0.4]})
    assert by_kind.status is Status.FAILED
    by_id = check_one(tmp_path / "id", {"id": "m.effect.ci", "value": [0.5, 0.4]})
    assert by_id.status is Status.FAILED


def test_point_outside_the_interval_is_failed(tmp_path):
    result = check_one(tmp_path, {"id": "m.effect.ci", "value": [0.4, 0.5],
                                  "point": 0.6})
    assert result.status is Status.FAILED
    assert "0.6" in result.detail and "[0.4, 0.5]" in result.detail


def test_well_formed_interval_is_review_required(tmp_path):
    result = check_one(tmp_path, {"id": "m.effect.ci", "value": [0.4, 0.6],
                                  "point": 0.5})
    assert result.status is Status.REVIEW_REQUIRED
    assert "interval method" in result.detail


def test_interval_declared_over_a_scalar_is_failed(tmp_path):
    result = check_one(tmp_path, {"id": "m.effect.ci", "value": 0.5})
    assert result.status is Status.FAILED
    assert "pair of numbers" in result.detail


# --------------------------------------------------------------------------- values
def test_nan_is_failed(tmp_path):
    result = check_one(tmp_path, {"id": "m.nan", "value": float("nan")})
    assert result.status is Status.FAILED
    assert "not finite" in result.detail


def test_infinity_is_failed(tmp_path):
    result = check_one(tmp_path, {"id": "m.inf", "value": float("inf")})
    assert result.status is Status.FAILED
    assert "not finite" in result.detail


def test_a_plain_finite_scalar_is_verified(tmp_path):
    result = check_one(tmp_path, {"id": "m.plain", "value": 0.25})
    assert result.status is Status.VERIFIED
    assert "finite" in result.detail


# --------------------------------------------------------------------------- per-seed
def test_per_seed_mean_mismatch_is_failed(tmp_path):
    result = check_one(tmp_path, {"id": "m.seed", "value": 0.25,
                                  "per_seed": [0.1, 0.2, 0.3]})
    assert result.status is Status.FAILED
    assert "0.25" in result.detail and "0.2" in result.detail


def test_per_seed_mean_match_is_review_required(tmp_path):
    result = check_one(tmp_path, {"id": "m.seed", "value": 0.2,
                                  "per_seed": [0.1, 0.2, 0.3]})
    assert result.status is Status.REVIEW_REQUIRED
    assert "seed set" in result.detail


def test_empty_per_seed_list_is_failed(tmp_path):
    result = check_one(tmp_path, {"id": "m.seed", "value": 0.2, "per_seed": []})
    assert result.status is Status.FAILED
    assert "non-empty" in result.detail


# --------------------------------------------------------------------------- tests
def test_p_value_outside_the_unit_interval_is_failed(tmp_path):
    result = check_one(tmp_path, {"id": "m.effect.p", "value": 1.5})
    assert result.status is Status.FAILED
    assert "outside [0,1]" in result.detail


def test_p_value_inside_the_unit_interval_needs_review(tmp_path):
    result = check_one(tmp_path, {"id": "m.effect.p", "value": 0.04})
    assert result.status is Status.REVIEW_REQUIRED
    assert "test choice" in result.detail


# --------------------------------------------------------------------------- policy
def test_docstring_states_that_judgement_is_review_required():
    doc = statistics.__doc__ or ""
    assert "REVIEW_REQUIRED" in doc
    assert "judgement" in doc
    assert "does not do statistics" in doc


def test_several_measurements_yield_one_result_each_all_on_this_layer(tmp_path):
    root = make_root(tmp_path)
    pub = publish(root, [
        {"id": "m.plain", "value": 0.25},
        {"id": "m.pct", "value": 0.2551, "denominator": 328, "render": ["25.5\\%"]},
        {"id": "m.nan", "value": float("nan")},
    ])
    results = statistics.check(pub)
    assert {r.layer for r in results} == {"statistics"}
    assert [(r.subject, r.status) for r in results] == [
        ("m.plain", Status.VERIFIED),
        ("m.pct", Status.REVIEW_REQUIRED),
        ("m.nan", Status.FAILED),
    ]