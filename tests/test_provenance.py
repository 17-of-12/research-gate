"""Tests for the provenance layer.

Fixtures are tiny publications written to `tmp_path`: a manifest, a receipts
registry, a measurements registry and the evidence files themselves. Nothing here
knows what the research is about.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from research_gate.layers import provenance
from research_gate.model import load_publication
from research_gate.status import Status

LAYERS = ["provenance"]


def make_root(tmp_path: Path) -> Path:
    root = tmp_path / "pub"
    (root / "data").mkdir(parents=True)
    (root / "gate.json").write_text(json.dumps({
        "id": "test-publication",
        "revision": "r1",
        "layers": LAYERS,
        "registries": {"receipts": "data/receipts.json",
                       "measurements": "data/measurements.json"},
    }), encoding="utf-8")
    return root


def publish(root: Path, *, receipts=(), blocks=()):
    (root / "data" / "receipts.json").write_text(
        json.dumps({"receipts": list(receipts)}), encoding="utf-8")
    (root / "data" / "measurements.json").write_text(
        json.dumps({"blocks": list(blocks)}), encoding="utf-8")
    return load_publication(root)


def write_evidence(root: Path, rel: str = "data/evidence.json",
                   body: str = '{"x": 0.1}\n') -> Path:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")
    return path


def sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def statuses(results) -> dict:
    return {r.subject: r.status for r in results}


def single(results):
    assert len(results) == 1, [str(r) for r in results]
    return results[0]


# --------------------------------------------------------------------------- receipts
def test_receipt_hash_match_is_verified(tmp_path):
    root = make_root(tmp_path)
    evidence = write_evidence(root)
    pub = publish(root, receipts=[{"id": "rcpt.ev", "path": "data/evidence.json",
                                   "sha256": sha256(evidence)}])
    result = single(provenance.check(pub))
    assert result.layer == "provenance"
    assert result.subject == "rcpt.ev"
    assert result.status is Status.VERIFIED
    assert "matches" in result.detail


def test_receipt_hash_mismatch_is_failed_and_prints_both_hashes(tmp_path):
    root = make_root(tmp_path)
    evidence = write_evidence(root)
    recorded = "0" * 64 if sha256(evidence) != "0" * 64 else "1" * 64
    pub = publish(root, receipts=[{"id": "rcpt.ev", "path": "data/evidence.json",
                                   "sha256": recorded}])
    result = single(provenance.check(pub))
    assert result.status is Status.FAILED
    assert recorded in result.detail
    assert sha256(evidence) in result.detail


def test_receipt_with_uppercase_digest_still_matches(tmp_path):
    root = make_root(tmp_path)
    evidence = write_evidence(root)
    pub = publish(root, receipts=[{"id": "rcpt.ev", "path": "data/evidence.json",
                                   "sha256": sha256(evidence).upper()}])
    assert single(provenance.check(pub)).status is Status.VERIFIED


def test_missing_evidence_file_is_unavailable_not_failed(tmp_path):
    root = make_root(tmp_path)
    pub = publish(root, receipts=[{"id": "rcpt.gone", "path": "data/gone.bin",
                                   "sha256": "ab" * 32}])
    result = single(provenance.check(pub))
    assert result.status is Status.UNAVAILABLE
    assert "data/gone.bin" in result.detail


def test_path_that_is_not_a_file_is_unavailable(tmp_path):
    root = make_root(tmp_path)
    (root / "data" / "a-directory").mkdir()
    pub = publish(root, receipts=[{"id": "rcpt.dir", "path": "data/a-directory",
                                   "sha256": "ab" * 32}])
    assert single(provenance.check(pub)).status is Status.UNAVAILABLE


def test_receipt_with_hash_but_no_path_is_failed(tmp_path):
    root = make_root(tmp_path)
    pub = publish(root, receipts=[{"id": "rcpt.nopath", "sha256": "ab" * 32}])
    result = single(provenance.check(pub))
    assert result.status is Status.FAILED
    assert "path" in result.detail


def test_null_hash_with_waiver_is_waived_and_prints_the_reason(tmp_path):
    root = make_root(tmp_path)
    reason = "third-party corpus: licence forbids redistributing the bytes"
    pub = publish(root, receipts=[{"id": "rcpt.third_party", "path": "data/corpus.bin",
                                   "sha256": None, "waiver": reason}])
    result = single(provenance.check(pub))
    assert result.status is Status.WAIVED
    assert reason in result.detail
    assert result.evidence["waiver"] == reason


def test_null_hash_without_waiver_is_failed(tmp_path):
    root = make_root(tmp_path)
    pub = publish(root, receipts=[{"id": "rcpt.third_party", "path": "data/corpus.bin",
                                   "sha256": None}])
    result = single(provenance.check(pub))
    assert result.status is Status.FAILED
    assert "waiver" in result.detail


def test_receipt_entry_that_is_not_an_object_is_failed(tmp_path):
    root = make_root(tmp_path)
    pub = publish(root, receipts=["not a receipt"])
    result = single(provenance.check(pub))
    assert result.status is Status.FAILED
    assert result.subject == "<receipt#0>"


# --------------------------------------------------------------------------- bindings
def test_dangling_receipt_reference_is_failed_not_unavailable(tmp_path):
    root = make_root(tmp_path)
    pub = publish(root,
                  receipts=[{"id": "rcpt.known", "path": "data/gone.bin",
                             "sha256": "ab" * 32}],
                  blocks=[{"block": "b1", "raw": {"x": 1},
                           "numbers": [{"id": "m.one", "value": 1,
                                        "receipt": "rcpt.nowhere"}]}])
    result = single([r for r in provenance.check(pub) if r.subject == "m.one"])
    assert result.status is Status.FAILED
    assert "rcpt.nowhere" in result.detail
    assert "dangling" in result.detail


def test_measurement_without_a_receipt_is_unbound(tmp_path):
    root = make_root(tmp_path)
    pub = publish(root, receipts=[],
                  blocks=[{"block": "b1", "raw": {"x": 1},
                           "numbers": [{"id": "m.bare", "value": 1}]}])
    result = single(provenance.check(pub))
    assert result.status is Status.UNBOUND
    assert "no receipt" in result.detail


def test_measurement_without_a_receipt_but_with_review_is_review_required(tmp_path):
    root = make_root(tmp_path)
    pub = publish(root, receipts=[],
                  blocks=[{"block": "b1", "raw": {"x": 1},
                           "numbers": [{"id": "m.bare", "value": 1,
                                        "review": "hand-labelled example"}]}])
    result = single(provenance.check(pub))
    assert result.status is Status.REVIEW_REQUIRED
    assert "hand-labelled example" in result.detail


def test_bound_measurement_mirrors_a_verified_receipt(tmp_path):
    root = make_root(tmp_path)
    evidence = write_evidence(root)
    pub = publish(root,
                  receipts=[{"id": "rcpt.ev", "path": "data/evidence.json",
                             "sha256": sha256(evidence)}],
                  blocks=[{"block": "b1", "receipt": "rcpt.ev", "raw": {"x": 1},
                           "numbers": [{"id": "m.one", "value": 1,
                                        "receipt": "rcpt.ev"}]}])
    results = provenance.check(pub)
    assert statuses(results) == {"rcpt.ev": Status.VERIFIED, "m.one": Status.VERIFIED}


def test_bound_measurement_inherits_unavailable_evidence(tmp_path):
    root = make_root(tmp_path)
    pub = publish(root,
                  receipts=[{"id": "rcpt.gone", "path": "data/gone.bin",
                             "sha256": "ab" * 32}],
                  blocks=[{"block": "b1", "raw": {"x": 1},
                           "numbers": [{"id": "m.one", "value": 1,
                                        "receipt": "rcpt.gone"}]}])
    results = provenance.check(pub)
    assert statuses(results) == {"rcpt.gone": Status.UNAVAILABLE,
                                 "m.one": Status.UNAVAILABLE}


def test_bound_measurement_inherits_a_waiver_and_its_reason(tmp_path):
    root = make_root(tmp_path)
    reason = "corpus is licensed, not redistributable"
    pub = publish(root,
                  receipts=[{"id": "rcpt.tp", "path": "data/corpus.bin",
                             "sha256": None, "waiver": reason}],
                  blocks=[{"block": "b1", "raw": {"x": 1},
                           "numbers": [{"id": "m.one", "value": 1,
                                        "receipt": "rcpt.tp"}]}])
    results = provenance.check(pub)
    assert statuses(results) == {"rcpt.tp": Status.WAIVED, "m.one": Status.WAIVED}
    assert all(reason in r.detail for r in results)


def test_dangling_receipt_is_failed_even_when_a_review_is_declared(tmp_path):
    root = make_root(tmp_path)
    pub = publish(root, receipts=[],
                  blocks=[{"block": "b1", "raw": {"x": 1},
                           "numbers": [{"id": "m.one", "value": 1,
                                        "receipt": "rcpt.nope",
                                        "review": "believed to be in a notebook"}]}])
    result = single(provenance.check(pub))
    assert result.status is Status.FAILED   # review cannot excuse a missing receipt


def test_every_result_names_the_layer_and_one_result_per_subject(tmp_path):
    root = make_root(tmp_path)
    evidence = write_evidence(root)
    pub = publish(root,
                  receipts=[{"id": "rcpt.ev", "path": "data/evidence.json",
                             "sha256": sha256(evidence)},
                            {"id": "rcpt.gone", "path": "data/gone.bin",
                             "sha256": "ab" * 32}],
                  blocks=[{"block": "b1", "raw": {"x": 1},
                           "numbers": [{"id": "m.one", "value": 1,
                                        "receipt": "rcpt.ev"},
                                       {"id": "m.two", "value": 2},
                                       {"id": "m.three", "value": 3,
                                        "review": "no raw file"}]}])
    results = provenance.check(pub)
    assert {r.layer for r in results} == {"provenance"}
    assert sorted(r.subject for r in results) == sorted(
        ["rcpt.ev", "rcpt.gone", "m.one", "m.two", "m.three"])
    assert statuses(results) == {
        "rcpt.ev": Status.VERIFIED,
        "rcpt.gone": Status.UNAVAILABLE,
        "m.one": Status.VERIFIED,
        "m.two": Status.UNBOUND,
        "m.three": Status.REVIEW_REQUIRED,
    }