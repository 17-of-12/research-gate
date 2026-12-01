"""Tests for the rendering layer: table-cell bindings and prose-number bindings.

Every case here corresponds to a defect the reference gate actually had or actually missed:
the cell that printed 0.10 where the data said 0.20, the binding whose occurrence matched no
float and silently dropped nine cells, the duplicate LaTeX label, the unregistered number.
"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:              # allows `pytest tests/...` from anywhere
    sys.path.insert(0, str(REPO_ROOT))

from research_gate.layers import rendering          # noqa: E402
from research_gate.model import load_publication    # noqa: E402
from research_gate.status import Status             # noqa: E402

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "rendering"


# --------------------------------------------------------------------------- helpers
def run(tmp_path: Path, mutate=None) -> list:
    pub = tmp_path / "pub"
    shutil.copytree(FIXTURE, pub)
    if mutate is not None:
        mutate(pub)
    return rendering.check(load_publication(pub))


def replace(path: Path, old: str, new: str) -> None:
    text = path.read_text(encoding="utf-8")
    assert old in text, f"anchor {old!r} not in {path}"
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


def edit_json(path: Path, fn) -> None:
    doc = json.loads(path.read_text(encoding="utf-8"))
    fn(doc)
    path.write_text(json.dumps(doc, indent=2), encoding="utf-8")


def failures(results) -> list:
    return [r for r in results if r.status is Status.FAILED]


def assert_failure(results, *needles) -> None:
    bad = failures(results)
    for needle in needles:
        assert any(needle in r.detail for r in bad), \
            f"{needle!r} not in any FAILED detail: {[r.detail for r in bad]}"


def tex(pub: Path) -> Path:
    return pub / "paper" / "main.tex"


def bindings(pub: Path) -> Path:
    return pub / "data" / "renderings.json"


def measurements(pub: Path) -> Path:
    return pub / "data" / "measurements.json"


# --------------------------------------------------------------------------- the clean case
def test_clean_fixture_verifies_every_cell_and_number(tmp_path):
    results = run(tmp_path)
    assert not failures(results), [r.detail for r in failures(results)]
    assert Status.UNBOUND not in {r.status for r in results}
    verified = [r for r in results if r.status is Status.VERIFIED]
    # six table cells plus two registered README tokens (0.20 and the verified percentage)
    assert len(verified) >= 8
    waived = [r for r in results if r.status is Status.WAIVED]
    # 2026 and CC BY 4.0 are documented exceptions, and both print their reason
    assert len(waived) == 2
    assert all("exempt --" in r.detail for r in waived)


# --------------------------------------------------------------------------- table cells
def test_table_cell_printing_the_wrong_number_fails(tmp_path):
    def mutate(pub):
        # the historical defect: the data say 0.20, the cell prints 0.10, and 0.20 also
        # appears in the prose -- which is exactly why a document-wide render check missed it
        replace(tex(pub), "real     & 0.20    & 0.02573", "real     & 0.10    & 0.02573")

    results = run(tmp_path, mutate)
    assert_failure(results, "tab:arms", "'real'", "accuracy", "0.10", "0.20")
    subject = [r for r in failures(results) if r.detail.count("'real'")]
    assert subject[0].subject == "paper:tab:arms:real:c2"


def test_cell_spelling_variants_still_match(tmp_path):
    def mutate(pub):
        replace(tex(pub), "real     & 0.20    & 0.02573",
                "real     & \\textbf{0.20} & {.02573}")

    results = run(tmp_path, mutate)
    assert not failures(results), [r.detail for r in failures(results)]


def test_binding_naming_a_missing_label_fails(tmp_path):
    def mutate(pub):
        edit_json(bindings(pub), lambda d: d["tables"][0].update(label="tab:gone"))

    results = run(tmp_path, mutate)
    # the binding binds nothing, and the float it was meant to cover is now unregistered
    assert_failure(results, "tab:gone", "matches no float", "would go unchecked")
    assert_failure(results, "tab:arms", "registered by no binding")


def test_stale_occurrence_fails(tmp_path):
    def mutate(pub):
        edit_json(bindings(pub), lambda d: d["tables"][0].update(occurrence=7))

    results = run(tmp_path, mutate)
    assert_failure(results, "occurrence 7", "matches no float")
    assert_failure(results, "3 row binding(s) would go unchecked")


def test_duplicate_latex_label_fails(tmp_path):
    def mutate(pub):
        text = tex(pub).read_text(encoding="utf-8")
        start, end = text.index("\\begin{table}"), text.index("\\end{table}") + len("\\end{table}")
        tex(pub).write_text(text[:end] + "\n\n" + text[start:end] + "\n" + text[end:],
                            encoding="utf-8")

    results = run(tmp_path, mutate)
    assert_failure(results, "'tab:arms' is defined 2x", "silently keeps one")


def test_unregistered_numeric_cell_fails(tmp_path):
    def mutate(pub):
        replace(tex(pub), "permuted & 0.15    & 0.01000",
                "permuted & 0.15    & 0.01000 & 0.7")

    results = run(tmp_path, mutate)
    assert_failure(results, "column 4", "no binding and no exemption",
                   "an unregistered number is a number nothing checked")


def test_unregistered_row_fails(tmp_path):
    def mutate(pub):
        replace(tex(pub), "zeroed   & 0.05    & 0.00400",
                "zeroed   & 0.05    & 0.00400 \\\\\naudit    & 0.42    & 0.42000")

    results = run(tmp_path, mutate)
    assert_failure(results, "no binding and no exemption", "'audit'")
    assert_failure(results, "the registry does not bind")


def test_binding_naming_a_row_the_table_does_not_have_fails(tmp_path):
    def mutate(pub):
        edit_json(bindings(pub),
                  lambda d: d["tables"][0]["rows"][1].update(key="control"))

    results = run(tmp_path, mutate)
    assert_failure(results, "'control' is registered", "no such row")
    # and the row it stopped binding is now unregistered
    assert_failure(results, "'permuted'", "no binding and no exemption")


def test_binding_naming_a_column_the_row_does_not_have_fails(tmp_path):
    def mutate(pub):
        edit_json(bindings(pub),
                  lambda d: d["tables"][0]["rows"][0]["cells"][0].update(col=9))

    results = run(tmp_path, mutate)
    assert_failure(results, "has no column 9")


def test_binding_naming_an_unknown_measurement_fails(tmp_path):
    def mutate(pub):
        edit_json(bindings(pub),
                  lambda d: d["tables"][0]["rows"][0]["cells"][0].update(metric="kernel.ghost"))

    results = run(tmp_path, mutate)
    assert_failure(results, "kernel.ghost", "does not exist")


def test_bound_measurement_without_renderings_fails(tmp_path):
    def mutate(pub):
        def fn(doc):
            doc["blocks"][0]["numbers"][0]["renders"] = []
        edit_json(measurements(pub), fn)

    results = run(tmp_path, mutate)
    assert_failure(results, "declares no rendering")


def test_cell_exemption_requires_a_reason(tmp_path):
    def no_reason(pub):
        edit_json(bindings(pub),
                  lambda d: d["tables"][0]["rows"][2]["cells"].__setitem__(
                      0, {"col": 2, "exempt": "  "}))

    assert_failure(run(tmp_path, no_reason), "exemption without a reason")

    def with_reason(pub):
        edit_json(bindings(pub),
                  lambda d: d["tables"][0]["rows"][2]["cells"].__setitem__(
                      0, {"col": 2, "exempt": "zeroed arm is a protocol constant"}))

    # A reason plus a number the registry already contains is allowed: the exemption says
    # "this cell is not one measurement", not "this cell is not evidence". A number that is
    # in no registry and a source that is not named is still a failure -- that case is
    # pinned by test_an_exemption_cannot_launder_an_unregistered_number below, and by
    # test_verifiable_exemption_that_drifts_from_the_registry_fails.
    waived_plain = [r for r in run(tmp_path / "b", with_reason) if r.status is Status.WAIVED]
    assert any("protocol constant" in r.detail for r in waived_plain)

    def with_source(pub):
        edit_json(bindings(pub),
                  lambda d: d["tables"][0]["rows"][2]["cells"].__setitem__(
                      0, {"col": 2,
                          "exempt": "the zeroed arm's protocol constant; source is "
                                    "donor.commit_lag in the receipt"}))

    waived = [r for r in run(tmp_path / "c", with_source) if r.status is Status.WAIVED]
    assert any("protocol constant" in r.detail for r in waived)


def test_flat_binding_form_is_accepted(tmp_path):
    def mutate(pub):
        def fn(doc):
            doc["tables"] = [
                {"rendering": "paper", "label": "tab:arms", "row": "real", "col": 2,
                 "metric": "kernel.real"},
                {"rendering": "paper", "label": "tab:arms", "row": "real", "col": 3,
                 "metric": "kernel.dreal"},
                {"rendering": "paper", "label": "tab:arms", "row": "permuted", "col": 2,
                 "metric": "kernel.permuted"},
                {"rendering": "paper", "label": "tab:arms", "row": "permuted", "col": 3,
                 "metric": "kernel.dperm"},
                {"rendering": "paper", "label": "tab:arms", "row": "zeroed", "col": 2,
                 "metric": "kernel.zeroed"},
                {"rendering": "paper", "label": "tab:arms", "row": "zeroed", "col": 3,
                 "metric": "kernel.dzero"},
            ]
        edit_json(bindings(pub), fn)

    results = run(tmp_path, mutate)
    assert not [r for r in failures(results) if "tab:arms" in r.subject]


def test_unparseable_table_is_a_failure_not_an_exception(tmp_path):
    def mutate(pub):
        replace(tex(pub), "\\end{tabular}\n", "")

    results = run(tmp_path, mutate)
    assert_failure(results, "no tabular body")


def test_binding_naming_an_unknown_file_fails(tmp_path):
    def mutate(pub):
        edit_json(bindings(pub), lambda d: d["tables"][0].update(rendering="docs/nowhere.tex"))

    results = run(tmp_path, mutate)
    assert_failure(results, "docs/nowhere.tex", "neither a rendering in gate.json")


# --------------------------------------------------------------------------- prose bindings
def test_readme_unregistered_number_fails(tmp_path):
    def mutate(pub):
        path = pub / "README.md"
        path.write_text(path.read_text(encoding="utf-8")
                        + "\nThe audit arm reaches 0.42 of the items.\n", encoding="utf-8")

    results = run(tmp_path, mutate)
    assert_failure(results, "unregistered number", "0.42", "audit arm")


def test_readme_registered_cell_number_verifies(tmp_path):
    def mutate(pub):
        path = pub / "README.md"
        path.write_text("The zeroed arm reaches 0.05 of the items.\n", encoding="utf-8")
        edit_json(bindings(pub), lambda d: d["readme"][0].__setitem__("exempt", []))

    results = run(tmp_path, mutate)
    assert not failures(results), [r.detail for r in failures(results)]
    assert any(r.status is Status.VERIFIED and r.subject == "readme:0.05" for r in results)


def test_stale_readme_exemption_fails(tmp_path):
    def mutate(pub):
        (pub / "README.md").write_text(
            "The real arm reaches **0.20** accuracy and the permuted arm 15.0 % of the "
            "items.\n", encoding="utf-8")

    results = run(tmp_path, mutate)
    # 2026 and the licence 4.0 no longer appear, so two exemptions guard nothing
    assert_failure(results, "exemption for '2026' is stale")
    assert_failure(results, "exemption for '4.0' is stale")


def test_verifiable_exemption_that_drifts_from_the_registry_fails(tmp_path):
    def mutate(pub):
        def fn(doc):
            for num in doc["blocks"][0]["numbers"]:
                if num["id"] == "kernel.permuted":
                    num["value"] = 0.16
        edit_json(measurements(pub), fn)

    results = run(tmp_path, mutate)
    assert_failure(results, "is stale", "renders '16.0'")


def test_readme_exemption_without_a_reason_fails(tmp_path):
    def mutate(pub):
        def fn(doc):
            doc["readme"][0]["exempt"][0]["why"] = ""
        edit_json(bindings(pub), fn)

    results = run(tmp_path, mutate)
    assert_failure(results, "no reason")


def test_readme_exemption_naming_an_unknown_measurement_fails(tmp_path):
    def mutate(pub):
        def fn(doc):
            doc["readme"][0]["exempt"][2]["metric"] = "kernel.ghost"
        edit_json(bindings(pub), fn)

    results = run(tmp_path, mutate)
    assert_failure(results, "kernel.ghost", "does not exist")


# --------------------------------------------------------------------------- layer presence
def test_missing_renderings_registry_is_unavailable(tmp_path):
    def mutate(pub):
        (pub / "data" / "renderings.json").unlink()

    results = run(tmp_path, mutate)
    assert [r.status for r in results] == [Status.UNAVAILABLE]
    assert "no renderings registry" in results[0].detail


def test_empty_bindings_are_unavailable_not_a_pass(tmp_path):
    def mutate(pub):
        (pub / "data" / "renderings.json").write_text(
            json.dumps({"tables": [], "readme": []}), encoding="utf-8")

    results = run(tmp_path, mutate)
    assert [r.status for r in results] == [Status.UNAVAILABLE]
    assert "checked nothing" in results[0].detail


# --------------------------------------------------------------------------- normaliser units
@pytest.mark.parametrize("src,expected", [
    ("\\textbf{0.20}", ["0.20"]),
    ("{0.20}", ["0.20"]),
    (".20", [".20"]),
    ("$0.20$", ["0.20"]),
    ("52/337", ["52/337"]),
    ("M5b-0, D-026, p95, NR-001", []),
])
def test_numeric_tokens(src, expected):
    assert rendering.numeric_tokens(src) == expected


@pytest.mark.parametrize("a,b,equal", [
    ("0.20", ".20", True),
    ("0.20", "0.2", True),
    ("0.10", "0.20", False),
    ("-0.20", "0.20", False),
])
def test_token_equality(a, b, equal):
    assert rendering.tokens_equal(a, b) is equal

def test_float_without_a_label_fails(tmp_path):
    def mutate(pub):
        replace(tex(pub), "\\label{tab:arms}", "% label removed")

    results = run(tmp_path, mutate)
    assert_failure(results, "carries no \\label")
    assert_failure(results, "tab:arms", "matches no float")


def test_a_malformed_exemption_is_a_failure_not_a_crash(tmp_path):
    def mutate(pub):
        def fn(doc):
            doc["readme"][0]["exempt"] = ["junk"]
        edit_json(bindings(pub), fn)

    results = run(tmp_path, mutate)
    assert_failure(results, "not an object")


@pytest.mark.parametrize("payload", [
    {"tables": "nope", "readme": 5},
    {"tables": [1, "x", None], "readme": ["junk"]},
    {"tables": [{"rendering": "paper", "label": None}], "readme": None},
    {"tables": [{"rendering": "paper", "label": "tab:arms",
                 "rows": [{"key": "real", "cells": ["junk", {"col": "x"}]}]}]},
    {"tables": [{"rendering": "paper", "label": "tab:arms", "occurrence": "many"}]},
    [1, 2, 3],
])
def test_the_layer_never_raises_on_a_malformed_registry(tmp_path, payload):
    def mutate(pub):
        (pub / "data" / "renderings.json").write_text(json.dumps(payload), encoding="utf-8")

    results = run(tmp_path, mutate)
    assert isinstance(results, list)
    assert results


def test_an_exemption_cannot_launder_an_unregistered_number(tmp_path):
    """The escape an adversarial review found: corrupt a bound cell, rebind it as exempt.

    The rule is that an exempted numeric cell must draw its numbers from the registry or
    name a source, so "editorial" is not a synonym for "unbound". Pin the predicate
    directly: it is the whole check, and it is cheaper to test than a corrupted manuscript.
    """
    from research_gate.layers.rendering import _names_a_source, _unknown_numbers

    pub = load_publication(FIXTURE)
    # a number the registry holds is allowed; one that appears nowhere is not
    assert _unknown_numbers(pub, "0.20") == []
    assert _unknown_numbers(pub, "0.77") == ["0.77"]
    assert _unknown_numbers(pub, "0.20 and 0.77") == ["0.77"]
    # naming the source is the other way out, and it has to name something real
    assert _names_a_source(pub, "prints kernel.real", {}) is True
    assert _names_a_source(pub, "editorial: value under review", {}) is False
    assert _names_a_source(pub, "", {"metric": "kernel.real"}) is True


def test_an_exempt_cell_may_print_an_identifier_number(tmp_path):
    """A layer index is a name. That exemption exists, and the report says which it is."""
    def mark(pub):
        edit_json(bindings(pub),
                  lambda d: d["tables"][0]["rows"][2]["cells"].__setitem__(
                      0, {"col": 2, "identifiers": True,
                          "exempt": "a layer index, not a quantity"}))

    waived = [r for r in run(tmp_path, mark) if r.status is Status.WAIVED]
    assert any("numbers are identifiers" in r.detail for r in waived), [r.detail for r in waived]
