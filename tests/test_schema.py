"""Tests for the schema layer: gate.schema.json plus the stdlib validator.

The schema has to be useful without becoming a second gate: it rejects a malformed
registry, accepts a minimal one, and ignores keywords it does not implement, so a newer
publication does not make an older gate refuse to run.

Two notes on scope:

* ``tests/fixtures/`` is shared by every layer, and some fixtures exist to *be* broken
  (a blank waiver, a claim with no binding). Those legitimately violate the schema. So
  the conformance assertion is made over the two publications built to conform
  (``minimal-pub``, ``release-pub``); every other fixture publication is still run
  through the validator, which must report rather than raise.
* ``model.load_publication`` dies with a ``KeyError`` / ``ManifestError`` before any
  layer sees a registry that is missing a hard field or is not JSON at all, so those two
  paths are exercised against an explicitly constructed ``Publication``.
"""
from __future__ import annotations

import dataclasses
import json
import pytest
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from research_gate.model import ManifestError, load_publication   # noqa: E402
from research_gate.schema import validate                         # noqa: E402
from research_gate.status import Result, Status                   # noqa: E402

FIXTURES = Path(__file__).resolve().parent / "fixtures"

#: The fixture publications built to conform to the schema (see module docstring).
CONFORMANT = ("minimal-pub", "release-pub")

#: Keywords that ``validate_instance`` implements. Anything else in the schema file
#: would be silently ignored, so the schema itself must not use one.
KEYWORDS = {"$schema", "$id", "$defs", "$ref", "title", "description", "type",
            "required", "properties", "items", "enum", "oneOf", "minimum", "minItems",
            "pattern"}


def make(tmp_path: Path, fixture: str = "minimal-pub") -> Path:
    dest = tmp_path / fixture
    shutil.copytree(FIXTURES / fixture, dest)
    return dest


def edit_json(path: Path, mutate) -> None:
    doc = json.loads(path.read_text(encoding="utf-8"))
    mutate(doc)
    path.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")


def run(root: Path):
    return validate.check(load_publication(root))


def failed(results):
    return [r for r in results if r.status is Status.FAILED]


def by_subject(results, subject):
    return [r for r in results if r.subject == subject]


# --------------------------------------------------------------------------- the schema
def test_schema_is_draft_2020_12_and_describes_every_registry():
    schema = validate.load_schema()
    assert schema["$schema"] == "https://json-schema.org/draft/2020-12/schema"
    for def_name in ("receipts_document", "measurements_document", "claims_document",
                     "references_document", "corrections_document",
                     "protocol_document", "hygiene_document", "release_manifest"):
        assert def_name in schema["$defs"], def_name


def test_schema_uses_only_the_vocabulary_the_validator_implements():
    def walk(node, where="$"):
        assert isinstance(node, dict)
        for key, value in node.items():
            assert key in KEYWORDS, f"unsupported keyword {key!r} at {where}"
            if key == "properties":
                for name, sub in value.items():
                    walk(sub, f"{where}/properties/{name}")
            elif key == "items":
                for i, sub in enumerate(value if isinstance(value, list) else [value]):
                    walk(sub, f"{where}/items/{i}")
            elif key == "oneOf":
                for i, sub in enumerate(value):
                    walk(sub, f"{where}/oneOf/{i}")
            elif key == "$defs":
                for name, sub in value.items():
                    walk(sub, f"$defs/{name}")

    walk(validate.load_schema())


def test_every_schema_ref_resolves():
    schema = validate.load_schema()
    refs = []

    def walk(node):
        if isinstance(node, dict):
            if isinstance(node.get("$ref"), str):
                refs.append(node["$ref"])
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(schema)
    assert refs
    for ref in refs:
        assert validate.resolve_ref(ref, schema) is not None, ref


# --------------------------------------------------------------------------- fixtures
def test_conformant_fixture_publications_pass_cleanly():
    for name in CONFORMANT:
        pub = load_publication(FIXTURES / name)
        results = validate.check(pub)
        assert not failed(results), (name, [(r.subject, r.detail) for r in failed(results)])
        assert {r.status for r in results} == {Status.VERIFIED}


def test_every_fixture_publication_is_reported_not_raised():
    roots = sorted(p.parent for p in FIXTURES.glob("*/gate.json"))
    assert len(roots) >= len(CONFORMANT)
    for root in roots:
        try:
            pub = load_publication(root)
        except ManifestError:
            continue        # a fixture that cannot load belongs to another layer's test
        results = validate.check(pub)
        assert results, root
        assert all(isinstance(r, Result) and r.layer == "schema" for r in results)
        subjects = {r.subject for r in results}
        # the schema looked at the manifest and at every registry the manifest declares
        assert any(s == "gate.json" or s.startswith("gate.json#") for s in subjects), root
        registries = pub.manifest.get("registries") or {}
        declared = [registries.get(name) for name in validate.REGISTRY_DEFS
                    if isinstance(registries.get(name), str)]
        for rel in declared:
            assert any(s == rel or s.startswith(rel + "#") for s in subjects), (root, rel)
        # registries outside the six measurement-chain documents (a rendering registry, for
        # instance) belong to another layer and are deliberately not in gate.schema.json
        # a pointer, when there is one, is rooted in the document it names
        for r in results:
            if "#" in r.subject:
                assert r.subject.split("#")[0] == r.evidence["document"]


def test_minimal_publication_is_accepted(tmp_path):
    results = run(make(tmp_path))
    assert {r.status for r in results} == {Status.VERIFIED}
    subjects = {r.subject for r in results}
    assert {"gate.json", "data/measurements.json", "data/claims.json",
            "data/references.json", "data/protocol.json"} <= subjects


# --------------------------------------------------------------------------- rejections
def test_missing_required_protocol_field_is_rejected_with_a_pointer(tmp_path):
    root = make(tmp_path)
    edit_json(root / "data" / "protocol.json",
              lambda d: d["records"][0].pop("id"))
    (failure,) = failed(run(root))
    assert failure.subject == "data/protocol.json#/records/0/id"
    assert "required field 'id'" in failure.detail


def test_wrong_type_is_rejected(tmp_path):
    root = make(tmp_path)
    edit_json(root / "data" / "measurements.json",
              lambda d: d["blocks"][0]["numbers"][0].update(id=17))
    (failure,) = failed(run(root))
    # the registry document has two legal shapes, so the parent pointer alone would not
    # be actionable; the oneOf summary names the branch and the exact path inside it
    assert "/blocks/0/numbers/0/id" in failure.detail
    assert "expected string, got number" in failure.detail


def test_blank_claim_text_is_rejected(tmp_path):
    root = make(tmp_path)
    edit_json(root / "data" / "claims.json",
              lambda d: d["claims"][0].update(text="   "))
    (failure,) = failed(run(root))
    assert failure.subject == "data/claims.json#/claims/0/text"
    assert "does not match pattern" in failure.detail


def test_enum_violation_is_rejected(tmp_path):
    root = make(tmp_path)
    edit_json(root / "data" / "references.json",
              lambda d: d["references"][0].update(kind="blogspot"))
    (failure,) = failed(run(root))
    assert "is not one of" in failure.detail


def test_minimum_is_enforced_through_one_of(tmp_path):
    root = make(tmp_path)
    edit_json(root / "data" / "references.json",
              lambda d: d["references"][0].update(year=1200))
    (failure,) = failed(run(root))
    assert "oneOf" in failure.detail


def test_pattern_is_enforced(tmp_path):
    root = make(tmp_path)
    edit_json(root / "data" / "references.json",
              lambda d: d["references"][0].update(evidence=[{"passage": "   "}]))
    (failure,) = failed(run(root))
    assert failure.subject == "data/references.json#/references/0/evidence/0/passage"
    assert "does not match pattern" in failure.detail


def test_ambiguous_registry_shape_is_rejected(tmp_path):
    root = make(tmp_path)
    edit_json(root / "data" / "measurements.json",
              lambda d: d.update(measurements=[]))
    (failure,) = failed(run(root))
    assert "matched 2 of 2 oneOf branches" in failure.detail


def test_a_bare_list_of_measurements_is_not_a_document(tmp_path):
    root = make(tmp_path)
    (root / "data" / "measurements.json").write_text(
        json.dumps([{"id": "m", "value": 1}]), encoding="utf-8")
    (failure,) = failed(run(root))
    assert "matched 0 of 2 oneOf branches" in failure.detail


# --------------------------------------------------------------------------- forward compatibility
def test_unknown_schema_keyword_is_ignored():
    schema = {
        "type": "object",
        "properties": {"x": {"type": "string", "x-future-keyword": 42,
                             "format": "uri", "deprecated": True}},
        "required": ["x"],
        "x-unknown-at-root": {"anything": "goes"},
        "additionalProperties": False,
    }
    assert validate.validate_instance({"x": "v", "unlisted": 1}, schema, schema) == []


def test_unknown_registry_field_is_accepted(tmp_path):
    root = make(tmp_path)
    edit_json(root / "data" / "measurements.json",
              lambda d: d["blocks"][0]["numbers"][0].update(
                  future_field={"whatever": 1}))
    edit_json(root / "data" / "protocol.json",
              lambda d: d["records"][0].update(future_flag=True))
    assert failed(run(root)) == []


def test_unresolvable_ref_is_a_failure_not_an_exception():
    failures = validate.validate_instance({}, {"$ref": "#/$defs/nope"}, {"$defs": {}})
    assert failures and "unresolvable $ref" in failures[0][1]


# --------------------------------------------------------------------------- presence
def test_declared_but_absent_registry_is_a_manifest_error(tmp_path):
    """A registry path that names nothing used to collapse that layer to 'nothing to check'
    and report UNAVAILABLE -- indistinguishable from a clean pass at the summary line. It is
    now a load-time error, which is what a typo in a path deserves."""
    root = make(tmp_path)
    edit_json(root / "gate.json",
              lambda d: d["registries"].update(claims="data/absent.json"))
    (root / "data" / "claims.json").unlink()
    with pytest.raises(ManifestError):
        load_publication(root)


def test_registry_that_is_not_json_fails(tmp_path):
    root = make(tmp_path)
    (root / "data" / "broken.json").write_text("{oops", encoding="utf-8")
    pub = load_publication(root)
    manifest = dict(pub.manifest)
    manifest["registries"] = dict(manifest["registries"], claims="data/broken.json")
    # model.load_publication refuses to load an unparseable registry, so the manifest is
    # swapped on an already-loaded publication to reach the layer's own guard
    pub = dataclasses.replace(pub, manifest=manifest)
    (failure,) = failed(validate.check(pub))
    assert failure.status is Status.FAILED
    assert "not readable JSON" in failure.detail


def test_no_registries_at_all_is_not_a_pass(tmp_path):
    root = make(tmp_path)
    edit_json(root / "gate.json", lambda d: d.update(registries={}))
    results = run(root)
    assert by_subject(results, "gate.json")[0].status is Status.VERIFIED
    (note,) = [r for r in results if r.status is Status.UNAVAILABLE]
    assert "not a pass" in note.detail


def test_result_shape_is_the_layer_contract(tmp_path):
    results = run(make(tmp_path))
    assert all(isinstance(r, Result) and r.layer == "schema" for r in results)
    assert validate.LAYER == "schema"

# --------------------------------------------------------------------------- offline
def test_the_default_path_opens_no_socket(tmp_path, monkeypatch):
    """No layer in this package may touch the network unless online=True was passed.

    This is the strongest form of the offline claim: not "the fetcher was not called" but
    "no socket exists". A fresh clone must verify with the cable unplugged.
    """
    import socket

    from research_gate.layers import protocol, references, release

    def no_network(*args, **kwargs):
        raise AssertionError("the default verification path must not open a socket")

    monkeypatch.setattr(socket, "socket", no_network)
    monkeypatch.setattr(socket, "create_connection", no_network)
    monkeypatch.setattr(socket, "getaddrinfo", no_network)

    pub = load_publication(make(tmp_path))
    for layer in (references, protocol, release, validate):
        results = layer.check(pub)
        assert results and all(isinstance(r, Result) for r in results), layer.__name__
    assert validate.check(pub)          # schema layer, named explicitly for clarity
