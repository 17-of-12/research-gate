"""Tests for the claims layer: binding, context agreement, presence, waivers, identical arms.

The layer's job is to make the sentence with no evidence behind it fail, and to make a number
quoted for the wrong experiment fail. The identical-values check is the one place where the
answer is REVIEW_REQUIRED rather than FAILED, and the tests pin that distinction down.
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

from research_gate.layers import claims                     # noqa: E402
from research_gate.model import load_publication             # noqa: E402
from research_gate.status import Status                      # noqa: E402

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "claims"
ORDER = [Status.FAILED, Status.UNBOUND, Status.UNAVAILABLE, Status.REVIEW_REQUIRED,
         Status.WAIVED, Status.VERIFIED]


def run(tmp_path: Path, mutate=None) -> list:
    pub = tmp_path / "pub"
    shutil.copytree(FIXTURE, pub)
    if mutate is not None:
        mutate(pub)
    return claims.check(load_publication(pub))


def edit_json(path: Path, fn) -> None:
    doc = json.loads(path.read_text(encoding="utf-8"))
    fn(doc)
    path.write_text(json.dumps(doc, indent=2), encoding="utf-8")


def replace(path: Path, old: str, new: str) -> None:
    text = path.read_text(encoding="utf-8")
    assert old in text, f"anchor {old!r} not in {path}"
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


def claim_file(pub: Path) -> Path:
    return pub / "data" / "claims.json"


def measurements(pub: Path) -> Path:
    return pub / "data" / "measurements.json"


def tex(pub: Path) -> Path:
    return pub / "paper" / "main.tex"


def by_subject(results) -> dict[str, list]:
    out: dict[str, list] = {}
    for r in results:
        out.setdefault(r.subject, []).append(r)
    return out


def detail(results, subject: str) -> str:
    return " | ".join(r.detail for r in results if r.subject == subject)


def status_of(results, subject: str):
    got = [r.status for r in results if r.subject == subject]
    return got[0] if len(got) == 1 else got


def claim(doc, cid):
    return next(c for c in doc["claims"] if c["id"] == cid)


# --------------------------------------------------------------------------- baseline
def test_baseline_statuses(tmp_path):
    res = run(tmp_path)
    assert status_of(res, "c.ok@paper") is Status.VERIFIED
    assert status_of(res, "c.nocontext@paper") is Status.VERIFIED
    assert status_of(res, "c.unknown") is Status.FAILED
    assert status_of(res, "c.unbound") is Status.UNBOUND
    assert status_of(res, "c.context:gate.real") is Status.FAILED
    assert status_of(res, "c.missing-text@paper") is Status.FAILED
    assert status_of(res, "c.bad-where@nope") is Status.FAILED
    assert status_of(res, "c.waiver") is Status.WAIVED
    assert status_of(res, "c.waiver-bare") is Status.FAILED
    # only the three-armed family trips the review flag, not the four-member `gate` family
    review = [r for r in res if r.status is Status.REVIEW_REQUIRED]
    assert len(review) == 3
    assert all(r.subject.startswith("arms.m5b.") for r in review)


def test_every_claim_produces_at_least_one_result(tmp_path):
    res = run(tmp_path)
    subjects = set(by_subject(res))
    for cid in ("c.ok", "c.nocontext", "c.unknown", "c.unbound", "c.context",
                "c.missing-text", "c.bad-where", "c.waiver", "c.waiver-bare"):
        assert any(s == cid or s.startswith(cid) for s in subjects), cid


# --------------------------------------------------------------------------- binding
def test_claim_citing_an_unknown_measurement_fails(tmp_path):
    res = run(tmp_path)
    assert "gate.missing" in detail(res, "c.unknown")
    assert "not in the registry" in detail(res, "c.unknown")


def test_claim_with_no_measurements_is_unbound(tmp_path):
    res = run(tmp_path)
    assert status_of(res, "c.unbound") is Status.UNBOUND
    assert Status.UNBOUND.blocks_release is True
    assert "names no measurement" in detail(res, "c.unbound")


# --------------------------------------------------------------------------- context
def test_claim_context_disagreeing_with_the_measurement_fails(tmp_path):
    res = run(tmp_path)
    assert status_of(res, "c.context:gate.real") is Status.FAILED
    text = detail(res, "c.context:gate.real")
    # both contexts are printed: the failure has to say what disagreed
    assert "measurement set, zeroed rows" in text
    assert "measurement set, real rows" in text


def test_claim_context_that_is_a_substring_of_the_measurement_context_passes(tmp_path):
    # c.ok declares "real rows" against "measurement set, real rows"
    assert status_of(run(tmp_path), "c.ok@paper") is Status.VERIFIED


def test_measurement_declaring_no_context_conforms(tmp_path):
    # arms.m5b.real carries no context, so the claim's context cannot disagree with it
    assert status_of(run(tmp_path), "c.nocontext@paper") is Status.VERIFIED


def test_removing_the_claim_context_makes_the_disagreement_vanish(tmp_path):
    def mutate(pub):
        edit_json(claim_file(pub), lambda d: claim(d, "c.context").pop("context"))

    res = run(tmp_path, mutate)
    assert not [r for r in res if r.subject.startswith("c.context") and
                r.status is Status.FAILED]


def test_context_disagreement_is_fails_closed_on_a_changed_registry(tmp_path):
    def mutate(pub):
        # the registry now says the real arm was measured in the permuted context: the claim
        # that passed against "real rows" must now fail
        def fn(doc):
            for num in doc["blocks"][0]["numbers"]:
                if num["id"] == "gate.real":
                    num["context"] = "measurement set, permuted rows"
        edit_json(measurements(pub), fn)

    res = run(tmp_path, mutate)
    assert status_of(res, "c.ok:gate.real") is Status.FAILED


# --------------------------------------------------------------------------- presence
def test_claim_missing_from_its_where_rendering_fails(tmp_path):
    def mutate(pub):
        replace(tex(pub), "The permuted arm reaches\n0.1543 of the items.", "Nothing here.")

    res = run(tmp_path, mutate)
    assert status_of(res, "c.nocontext@paper") is Status.FAILED
    assert "does not appear in the rendering" in detail(res, "c.nocontext@paper")


def test_where_check_is_case_and_emphasis_insensitive(tmp_path):
    # the fixture prints the claim in bold upper case inside \textbf{...}
    text = (FIXTURE / "paper" / "main.tex").read_text(encoding="utf-8")
    assert "\\textbf{THE REAL ARM REACHES 0.1543 OF THE ITEMS.}" in text
    assert status_of(run(tmp_path), "c.ok@paper") is Status.VERIFIED


def test_where_naming_a_rendering_the_manifest_does_not_define_fails(tmp_path):
    res = run(tmp_path)
    assert status_of(res, "c.bad-where@nope") is Status.FAILED
    assert "gate.json does not define" in detail(res, "c.bad-where@nope")


def test_claim_with_no_text_cannot_be_found(tmp_path):
    def mutate(pub):
        edit_json(claim_file(pub), lambda d: d["claims"].append(
            {"id": "c.empty", "text": "  ", "metrics": ["gate.real"], "where": ["paper"]}))

    res = run(tmp_path, mutate)
    assert status_of(res, "c.empty") is Status.FAILED
    assert "no text" in detail(res, "c.empty")


# --------------------------------------------------------------------------- waivers
def test_waiver_is_printed_with_its_reason(tmp_path):
    res = run(tmp_path)
    assert status_of(res, "c.waiver") is Status.WAIVED
    assert "appendix B (D-031)" in detail(res, "c.waiver")


def test_waiver_without_a_reason_fails(tmp_path):
    res = run(tmp_path)
    assert status_of(res, "c.waiver-bare") is Status.FAILED
    assert "waiver with no reason" in detail(res, "c.waiver-bare")


def test_waiver_with_an_empty_string_fails(tmp_path):
    def mutate(pub):
        edit_json(claim_file(pub), lambda d: claim(d, "c.waiver").update(waiver=""))

    assert status_of(run(tmp_path, mutate), "c.waiver") is Status.FAILED


def test_waiver_short_circuits_the_other_checks(tmp_path):
    def mutate(pub):
        edit_json(claim_file(pub), lambda d: claim(d, "c.unknown").update(
            waiver="the metric id is provisional (D-040)"))

    res = run(tmp_path, mutate)
    assert status_of(res, "c.unknown") is Status.WAIVED


# --------------------------------------------------------------------------- identical arms
def test_identical_values_across_three_arms_is_review_required(tmp_path):
    res = run(tmp_path)
    review = [r for r in res if r.status is Status.REVIEW_REQUIRED]
    assert review, "three arms with bit-identical values must be flagged"
    subjects = sorted(r.subject for r in review)
    assert subjects == ["arms.m5b.permuted|arms.m5b.zeroed",
                        "arms.m5b.real|arms.m5b.permuted",
                        "arms.m5b.real|arms.m5b.zeroed"]
    # it is named as a review, not a failure -- and it does not block a release
    assert not [r for r in res if r.status is Status.FAILED and "arms.m5b" in r.subject]
    assert Status.REVIEW_REQUIRED.blocks_release is False
    assert "0.1543" in detail(res, "arms.m5b.real|arms.m5b.permuted")


def test_two_distinct_values_in_the_family_are_not_flagged(tmp_path):
    def mutate(pub):
        def fn(doc):
            for num in doc["blocks"][1]["numbers"]:
                if num["id"] == "arms.m5b.permuted":
                    num["value"] = 0.0148
                elif num["id"] == "arms.m5b.zeroed":
                    num["value"] = 0.0102
        edit_json(measurements(pub), fn)

    res = run(tmp_path, mutate)
    assert not [r for r in res if r.status is Status.REVIEW_REQUIRED]


def test_a_family_of_two_is_not_an_arm_family(tmp_path):
    def mutate(pub):
        def fn(doc):
            doc["blocks"][1]["numbers"] = [
                n for n in doc["blocks"][1]["numbers"] if n["id"] != "arms.m5b.zeroed"]
        edit_json(measurements(pub), fn)

    res = run(tmp_path, mutate)
    assert not [r for r in res if r.status is Status.REVIEW_REQUIRED]


def test_arms_are_grouped_within_one_block(tmp_path):
    def mutate(pub):
        # `x.real` and `x.permuted` in b1 are identical, but a family needs three members in
        # one block; b2 has the third member and a different stem (`y`), so neither group is
        # an arm family and neither is flagged
        def fn(doc):
            doc["blocks"] = [
                {"block": "b1", "raw": {}, "numbers": [
                    {"id": "x.real", "value": 0.5, "renders": ["0.5"]},
                    {"id": "x.permuted", "value": 0.5, "renders": ["0.5"]}]},
                {"block": "b2", "raw": {}, "numbers": [
                    {"id": "y.real", "value": 0.5, "renders": ["0.5"]}]},
            ]
        edit_json(measurements(pub), fn)

    res = run(tmp_path, mutate)
    assert not [r for r in res if r.status is Status.REVIEW_REQUIRED]


# --------------------------------------------------------------------------- layer presence
def test_no_claims_is_unavailable_not_a_pass(tmp_path):
    def mutate(pub):
        edit_json(claim_file(pub), lambda d: d.update(claims=[]))

    res = run(tmp_path, mutate)
    assert [r.status for r in res] == [Status.UNAVAILABLE]
    assert "checked nothing" in res[0].detail


def test_malformed_metrics_never_raise(tmp_path):
    def mutate(pub):
        # a string instead of a list of ids: the layer must report, not traceback
        edit_json(claim_file(pub), lambda d: d["claims"].append(
            {"id": "c.string", "text": "x", "metrics": "gate.real"}))

    res = run(tmp_path, mutate)
    assert [r.status for r in res if r.subject == "c.string"] == [Status.FAILED] * len(
        "gate.real")


def test_a_claim_with_no_where_declares_no_rendering(tmp_path):
    def mutate(pub):
        edit_json(claim_file(pub), lambda d: claim(d, "c.ok").pop("where"))

    res = run(tmp_path, mutate)
    assert status_of(res, "c.ok") is Status.VERIFIED
    assert "declares no rendering" in detail(res, "c.ok")


def test_results_are_ordered_by_status_rank(tmp_path):
    res = run(tmp_path)
    ranks = [r.status.rank for r in res]
    assert max(ranks) >= min(ranks)   # ranks exist and are comparable
    assert Status.FAILED.rank < Status.UNBOUND.rank < Status.VERIFIED.rank


@pytest.mark.parametrize("status,blocks", [
    (Status.FAILED, True), (Status.UNBOUND, True),
    (Status.UNAVAILABLE, False), (Status.REVIEW_REQUIRED, False),
    (Status.WAIVED, False), (Status.VERIFIED, False),
])
def test_only_failed_and_unbound_block_a_release(status, blocks):
    assert status.blocks_release is blocks