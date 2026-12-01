"""Tests for the corrections layer: a withdrawn value may be described, never printed as current.

The distinction the whole layer exists for is per paragraph: the same number is VERIFIED inside
a corrections paragraph and FAILED in a results paragraph. The tests pin exactly that, plus the
structural checks that make a withdrawal fail closed (unknown id, unknown replacement, no
reason, a claim still citing the withdrawn measurement).
"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from research_gate.layers import corrections                 # noqa: E402
from research_gate.model import load_publication              # noqa: E402
from research_gate.status import Status                       # noqa: E402

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "corrections"
SUBJECT = "corr.zeroed:gate.zeroed_void@paper"

#: The corrections paragraph of the fixture, as it stands.
CORRECTIONS_PARA = ("The first matrix is void: its zeroed arm trained on real rows and printed "
                    "0.1543,\nwhich is withdrawn.")


def run(tmp_path: Path, mutate=None) -> list:
    pub = tmp_path / "pub"
    shutil.copytree(FIXTURE, pub)
    if mutate is not None:
        mutate(pub)
    return corrections.check(load_publication(pub))


def replace(path: Path, old: str, new: str) -> None:
    text = path.read_text(encoding="utf-8")
    assert old in text, f"anchor {old!r} not in {path}"
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


def edit_json(path: Path, fn) -> None:
    doc = json.loads(path.read_text(encoding="utf-8"))
    fn(doc)
    path.write_text(json.dumps(doc, indent=2), encoding="utf-8")


def tex(pub: Path) -> Path:
    return pub / "paper" / "main.tex"


def corrections_file(pub: Path) -> Path:
    return pub / "data" / "corrections.json"


def claims_file(pub: Path) -> Path:
    return pub / "data" / "claims.json"


def measurements(pub: Path) -> Path:
    return pub / "data" / "measurements.json"


def failures(results) -> list:
    return [r for r in results if r.status is Status.FAILED]


def assert_failure(results, *needles) -> None:
    bad = failures(results)
    for needle in needles:
        assert any(needle in r.detail for r in bad), \
            f"{needle!r} not in any FAILED detail: {[r.detail for r in bad]}"


# --------------------------------------------------------------------------- the deny rule
def test_withdrawn_value_in_a_corrections_paragraph_verifies(tmp_path):
    results = run(tmp_path)
    assert [r.status for r in results] == [Status.VERIFIED]
    assert results[0].subject == SUBJECT
    assert "correction paragraph" in results[0].detail


def test_withdrawn_value_in_a_results_paragraph_fails(tmp_path):
    def mutate(pub):
        # the value becomes current again in the results, and leaves the corrections section
        replace(tex(pub), "the published zeroed arm reaches 0.0148.",
                "the published zeroed arm reaches 0.0148; the zeroed arm printed 0.1543.")
        replace(tex(pub), "and printed 0.1543,\nwhich is withdrawn.",
                "and trained on real rows, which is withdrawn.")

    results = run(tmp_path, mutate)
    assert [r.status for r in results] == [Status.FAILED]
    assert_failure(results, "name no correction", "0.1543", "withdrawn")


@pytest.mark.parametrize("marker", [
    "void", "invalid", "withdrawn", "retracted", "superseded", "corrected", "correction",
    "defect", "errata",
])
def test_each_correction_word_makes_the_mention_legitimate(tmp_path, marker):
    def mutate(pub):
        replace(tex(pub), CORRECTIONS_PARA,
                f"The first matrix printed 0.1543 for the zeroed arm and is {marker}.")

    results = run(tmp_path, mutate)
    assert [r.status for r in results] == [Status.VERIFIED], results[0].detail


def test_a_correction_word_in_another_paragraph_does_not_excuse(tmp_path):
    def mutate(pub):
        # the marker word is in one paragraph, the withdrawn number in another
        replace(tex(pub), CORRECTIONS_PARA,
                "The first matrix printed 0.1543 for the zeroed arm.\n\n"
                "The run is void for the reason recorded in D-027.")

    results = run(tmp_path, mutate)
    assert [r.status for r in results] == [Status.FAILED]
    assert_failure(results, "name no correction")


def test_a_withdrawn_number_that_is_absent_verifies(tmp_path):
    def mutate(pub):
        replace(tex(pub), "and printed 0.1543,\nwhich is withdrawn.",
                "and trained on real rows, which is withdrawn.")

    results = run(tmp_path, mutate)
    assert [r.status for r in results] == [Status.VERIFIED]
    assert "does not appear as current" in results[0].detail


def test_a_number_containing_the_withdrawn_digits_does_not_trigger_the_deny(tmp_path):
    def mutate(pub):
        # 10.1543 is not the withdrawn 0.1543, and a substring rule would have said it was
        replace(tex(pub), "and printed 0.1543,\nwhich is withdrawn.",
                "and printed 10.1543 in the audit view, which is withdrawn.")

    results = run(tmp_path, mutate)
    assert not failures(results), [r.detail for r in failures(results)]


# --------------------------------------------------------------------------- structure
def test_withdrawal_naming_an_unknown_id_fails(tmp_path):
    def mutate(pub):
        edit_json(corrections_file(pub),
                  lambda d: d["corrections"][0].update(withdrawn=["gate.zeroed_ghost"]))

    results = run(tmp_path, mutate)
    assert_failure(results, "gate.zeroed_ghost", "withdrawal of nothing")


def test_withdrawal_of_a_measurement_with_no_rendering_fails(tmp_path):
    def mutate(pub):
        def fn(doc):
            for num in doc["blocks"][0]["numbers"]:
                if num["id"] == "gate.zeroed_void":
                    num["renders"] = []
        edit_json(measurements(pub), fn)

    results = run(tmp_path, mutate)
    assert_failure(results, "declares no rendering")


def test_correction_with_an_empty_reason_fails(tmp_path):
    def mutate(pub):
        edit_json(corrections_file(pub), lambda d: d["corrections"][0].update(reason="   "))

    results = run(tmp_path, mutate)
    assert_failure(results, "no reason")


def test_replacement_naming_an_unknown_measurement_fails(tmp_path):
    def mutate(pub):
        edit_json(corrections_file(pub),
                  lambda d: d["corrections"][0].update(replacement="gate.zeroed_ghost"))

    results = run(tmp_path, mutate)
    assert_failure(results, "gate.zeroed_ghost", "not in the measurement registry")


def test_correction_with_no_withdrawn_ids_is_unbound(tmp_path):
    def mutate(pub):
        edit_json(corrections_file(pub), lambda d: d["corrections"][0].update(withdrawn=[]))

    results = run(tmp_path, mutate)
    assert [r.status for r in results] == [Status.UNBOUND]
    assert Status.UNBOUND.blocks_release is True


def test_claim_still_citing_a_withdrawn_measurement_fails(tmp_path):
    def mutate(pub):
        edit_json(claims_file(pub), lambda d: d["claims"].append(
            {"id": "c.stale", "text": "The zeroed arm reaches 0.1543 of the items.",
             "metrics": ["gate.zeroed_void"]}))

    results = run(tmp_path, mutate)
    assert_failure(results, "c.stale", "still cites", "withdrawn")


def test_no_corrections_is_unavailable_not_a_pass(tmp_path):
    def mutate(pub):
        edit_json(corrections_file(pub), lambda d: d.update(corrections=[]))

    results = run(tmp_path, mutate)
    assert [r.status for r in results] == [Status.UNAVAILABLE]
    assert "checked nothing" in results[0].detail


def test_two_corrections_are_checked_independently(tmp_path):
    def mutate(pub):
        def fn(doc):
            doc["corrections"].append(
                {"id": "corr.ghost", "withdrawn": ["gate.real_ok"], "replacement": None,
                 "reason": "a second withdrawal, of the current value"})
        edit_json(corrections_file(pub), fn)

    results = run(tmp_path, mutate)
    # the first correction still verifies; the second fails because 0.1523 is in the results
    assert any(r.status is Status.FAILED and "corr.ghost" in r.subject for r in results)
    assert any(r.status is Status.VERIFIED and r.subject == SUBJECT for r in results)


def test_correction_words_are_word_bounded(tmp_path):
    # "invalidated" is a different word from "invalid"; the regex accepts the stem but a
    # paragraph that only says "voiding" is still a mention of the defect, so this checks the
    # other direction: a word *inside* an unrelated word does not count
    def mutate(pub):
        replace(tex(pub), CORRECTIONS_PARA,
                "The first matrix printed 0.1543 for the zeroed arm; the figure is "
                "asvoided.")
        assert "void" in corrections_pattern()

    results = run(tmp_path, mutate)
    assert [r.status for r in results] == [Status.FAILED]


def corrections_pattern() -> str:
    return corrections.CORRECTION_WORDS.pattern

def test_unreadable_rendering_is_unavailable_not_a_pass(tmp_path):
    def mutate(pub):
        # a rendering that exists but cannot be read: the gate must not call that verified
        target = tex(pub)
        target.unlink()
        target.mkdir()

    results = run(tmp_path, mutate)
    assert {r.status for r in results} == {Status.UNAVAILABLE}
    assert any("cannot prove" in r.detail for r in results)


def test_malformed_correction_entries_never_raise(tmp_path):
    def mutate(pub):
        # `withdrawn` as a string becomes a list of characters, `replacement` as a number is
        # compared as an id: both are defects the layer must report, not tracebacks
        edit_json(corrections_file(pub), lambda d: d.update(corrections=[
            {"id": "c.str", "withdrawn": "gate.zeroed_void", "replacement": 7, "reason": ""},
            {"id": "c.empty", "withdrawn": []},
        ]))

    results = run(tmp_path, mutate)
    assert isinstance(results, list)
    assert any(r.status is Status.FAILED for r in results)


def test_a_bare_correct_does_not_excuse_a_withdrawn_number(tmp_path):
    """`correct` as an adjective is ordinary results prose.

    The word list once matched it, so "the correct value is 0.1543" in a results paragraph
    excused the withdrawn number itself. Only the correction forms count now.
    """
    def mutate(pub):
        replace(tex(pub), CORRECTIONS_PARA,
                "The correct value is 0.1543 for the zeroed arm.")

    results = run(tmp_path, mutate)
    assert [r.status for r in results] == [Status.FAILED], results[0].detail


def test_a_correction_word_far_from_the_number_does_not_excuse_it(tmp_path):
    """Proximity, because a LaTeX float is one paragraph.

    A caption saying "Errata" excused every cell in the table underneath it: the float has
    no blank lines, so the whole caption plus tabular was one paragraph and one word bought
    the lot. The excuse now has to be near the number it excuses.
    """
    filler = " ".join(["The arm was retrained and the run repeated."] * 12)

    def mutate(pub):
        replace(tex(pub), CORRECTIONS_PARA,
                "Errata: the earlier matrix was void. " + filler
                + " The zeroed arm reads 0.1543 in this table.")

    results = run(tmp_path, mutate)
    assert [r.status for r in results] == [Status.FAILED], results[0].detail
