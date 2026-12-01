"""Tests for the protocol layer: structure is deterministic, pre-registration is not.

The NR-001 situation -- a decision record kept in a private tree -- is the case the layer
exists for, so it has its own test: an unpublished record is REVIEW_REQUIRED, never a
pass.
"""
from __future__ import annotations

import json
import pytest
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from research_gate.layers import protocol               # noqa: E402
from research_gate.model import ManifestError, load_publication        # noqa: E402
from research_gate.status import Status                 # noqa: E402

FIXTURES = Path(__file__).resolve().parent / "fixtures"
INTERNAL = ("internal pre-registration: the decision record is not published, so the "
            "reader cannot verify that the rule preceded the measurement")


def make(tmp_path: Path) -> Path:
    dest = tmp_path / "minimal-pub"
    shutil.copytree(FIXTURES / "minimal-pub", dest)
    return dest


def proto_doc(root: Path) -> Path:
    return root / "data" / "protocol.json"


def edit_json(path: Path, mutate) -> None:
    doc = json.loads(path.read_text(encoding="utf-8"))
    mutate(doc)
    path.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")


def run(root: Path):
    return protocol.check(load_publication(root))


def by_subject(results, subject):
    return [r for r in results if r.subject == subject]


def record(results, subject):
    (only,) = by_subject(results, subject)
    return only


# --------------------------------------------------------------------------- clean case
def test_clean_fixture(tmp_path):
    results = run(make(tmp_path))
    assert all(r.layer == "protocol" for r in results)
    assert record(results, "p1").status is Status.VERIFIED
    assert record(results, "measurement:m.accuracy").status is Status.VERIFIED
    assert record(results, "measurement:m.n").status is Status.VERIFIED
    exploratory = record(results, "measurement:m.exploratory_delta")
    assert exploratory.status is Status.REVIEW_REQUIRED
    assert "marked exploratory" in exploratory.detail
    assert Status.FAILED not in {r.status for r in results}
    assert not by_subject(results, "p1#publication")      # public: true asks nothing


# --------------------------------------------------------------------------- structure
def test_missing_pre_registered_before_fails(tmp_path):
    root = make(tmp_path)
    edit_json(proto_doc(root), lambda d: d["records"][0].pop("pre_registered_before"))
    result = record(run(root), "p1")
    assert result.status is Status.FAILED
    assert "pre_registered_before" in result.detail
    assert "retrospective description" in result.detail


def test_missing_rule_and_blank_rule_fail(tmp_path):
    root = make(tmp_path)
    edit_json(proto_doc(root), lambda d: d["records"][0].update(rule="   "))
    result = record(run(root), "p1")
    assert result.status is Status.FAILED
    assert "'rule'" in result.detail


def test_duplicate_record_id_fails(tmp_path):
    root = make(tmp_path)
    edit_json(proto_doc(root), lambda d: d["records"].append(dict(d["records"][0])))
    results = run(root)
    assert any(r.status is Status.FAILED and "cannot be traced to a unique rule"
               in r.detail for r in results)


def test_record_that_is_not_an_object_fails_without_raising(tmp_path):
    root = make(tmp_path)
    edit_json(proto_doc(root), lambda d: d["records"].append("not a record"))
    results = run(root)
    assert any(r.status is Status.FAILED and "not an object" in r.detail
               for r in results)


# --------------------------------------------------------------------------- publication
def test_public_false_is_review_required_with_the_stated_reason(tmp_path):
    root = make(tmp_path)
    edit_json(proto_doc(root), lambda d: d["records"][0].update(public=False))
    result = record(run(root), "p1#publication")
    assert result.status is Status.REVIEW_REQUIRED
    assert INTERNAL in result.detail


def test_absent_public_defaults_to_false_and_is_review_required(tmp_path):
    root = make(tmp_path)
    edit_json(proto_doc(root), lambda d: d["records"][0].pop("public"))
    result = record(run(root), "p1#publication")
    assert result.status is Status.REVIEW_REQUIRED
    assert INTERNAL in result.detail
    assert "public=False" in result.detail


# --------------------------------------------------------------------------- amendments
def test_amendment_after_measurement_is_review_required_not_failed(tmp_path):
    root = make(tmp_path)
    edit_json(proto_doc(root), lambda d: d["records"][0].update(
        amended=True, amendment="the denominator was changed from 40 to 39",
        amended_before_measurement=False, date="2026-11-02"))
    result = record(run(root), "p1#amendment")
    assert result.status is Status.REVIEW_REQUIRED
    assert "post-hoc rule change is a scientific problem, not a formatting one" \
        in result.detail
    assert Status.FAILED not in {r.status for r in run(root)}


def test_amendment_before_measurement_verifies_structure_only(tmp_path):
    root = make(tmp_path)
    edit_json(proto_doc(root), lambda d: d["records"][0].update(
        amended=True, amendment="the denominator was fixed at 40",
        amended_before_measurement=True, date="2026-10-01"))
    result = record(run(root), "p1#amendment")
    assert result.status is Status.VERIFIED
    assert "structure only" in result.detail


def test_amendment_without_date_fails(tmp_path):
    root = make(tmp_path)
    edit_json(proto_doc(root), lambda d: d["records"][0].update(
        amended=True, amendment="the denominator was fixed at 40",
        amended_before_measurement=True))
    result = record(run(root), "p1#amendment")
    assert result.status is Status.FAILED
    assert "'date'" in result.detail


def test_amendment_without_the_ordering_flag_fails(tmp_path):
    root = make(tmp_path)
    edit_json(proto_doc(root), lambda d: d["records"][0].update(
        amended=True, amendment="text", date="2026-10-01"))
    result = record(run(root), "p1#amendment")
    assert result.status is Status.FAILED
    assert "amended_before_measurement" in result.detail


def test_amended_not_a_boolean_fails(tmp_path):
    root = make(tmp_path)
    edit_json(proto_doc(root), lambda d: d["records"][0].update(amended="yes"))
    result = record(run(root), "p1#amendment")
    assert result.status is Status.FAILED
    assert "not a boolean" in result.detail


# --------------------------------------------------------------------------- coverage
def test_measurement_in_no_record_is_review_required_naming_it(tmp_path):
    root = make(tmp_path)
    edit_json(proto_doc(root), lambda d: d["records"][0].update(
        measurements=["m.accuracy", "m.n"]))
    edit_json(root / "data" / "measurements.json",
              lambda d: d["blocks"][0]["numbers"][2].pop("exploratory"))
    result = record(run(root), "measurement:m.exploratory_delta")
    assert result.status is Status.REVIEW_REQUIRED
    assert "appears in no protocol record" in result.detail
    assert "m.exploratory_delta" in result.detail


def test_record_id_alone_governs_a_measurement_of_the_same_name(tmp_path):
    root = make(tmp_path)
    edit_json(proto_doc(root), lambda d: d["records"][0].update(id="m.exploratory_delta"))
    result = record(run(root), "measurement:m.exploratory_delta")
    assert result.status is Status.VERIFIED


def test_exploratory_measurement_is_review_required_with_a_reason(tmp_path):
    results = run(make(tmp_path))
    result = record(results, "measurement:m.exploratory_delta")
    assert result.status is Status.REVIEW_REQUIRED
    assert "exploratory" in result.detail


def test_empty_registry_is_unavailable_never_a_pass(tmp_path):
    root = make(tmp_path)
    edit_json(proto_doc(root), lambda d: d.update(records=[]))
    results = run(root)
    assert by_subject(results, "protocol")[0].status is Status.UNAVAILABLE
    assert "not a pass" in by_subject(results, "protocol")[0].detail
    # every measurement is then unattributable, and each is named
    assert all(r.status is Status.REVIEW_REQUIRED
               for r in results if r.subject.startswith("measurement:"))


def test_records_wrong_type_is_a_manifest_error(tmp_path):
    """A mapping where the schema wants a list used to be coerced to its keys, so the layer
    saw ['p1'] and reported a defect about a string. It is now refused at load time: a
    registry the gate cannot interpret is not a publication it can verify."""
    root = make(tmp_path)
    edit_json(proto_doc(root), lambda d: d.update(records={"p1": {}}))
    with pytest.raises(ManifestError):
        load_publication(root)


def test_records_none_fails_without_raising(tmp_path):
    import dataclasses
    pub = dataclasses.replace(load_publication(make(tmp_path)), protocol=None)
    results = protocol.check(pub)
    assert any(r.status is Status.FAILED and "expected a list" in r.detail
               for r in results)

# --------------------------------------------------------------------------- never raise
def test_hostile_record_types_never_raise(tmp_path):
    """Records that are numbers, strings, nulls or wrong-typed fields are reported."""
    root = make(tmp_path)
    edit_json(proto_doc(root), lambda d: d.update(records=[
        1, "x", None,
        {"id": 5, "rule": 3, "pre_registered_before": [], "public": "yes",
         "amended": "maybe", "measurements": [{"bad": "entry"}, None]},
    ]))
    results = protocol.check(load_publication(root))     # must not raise
    assert results
    assert any(r.status is Status.FAILED for r in results)
    # every measurement is still named: a broken record does not silence coverage
    assert all(any(r.subject == f"measurement:{m.id}" for r in results)
               for m in load_publication(root).measurements)
