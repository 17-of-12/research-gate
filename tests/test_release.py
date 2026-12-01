"""Tests for the release layer: digests, revision identity, retrievability of corrections.

A digest mismatch is FAILED. A file that is not in the tree is UNAVAILABLE. A file the
manifest does not list, under a directory it controls, is REVIEW_REQUIRED -- unchanged
files are fine to omit, but the reader cannot tell omission from addition.
"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from research_gate.layers import release                # noqa: E402
from research_gate.model import load_publication        # noqa: E402
from research_gate.status import Status                 # noqa: E402

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def make(tmp_path: Path, fixture: str = "release-pub") -> Path:
    dest = tmp_path / fixture
    shutil.copytree(FIXTURES / fixture, dest)
    return dest


def run(root: Path):
    return release.check(load_publication(root))


def manifest_path(root: Path) -> Path:
    return root / "release" / "manifest.json"


def gate_path(root: Path) -> Path:
    return root / "gate.json"


def edit_json(path: Path, mutate) -> None:
    doc = json.loads(path.read_text(encoding="utf-8"))
    mutate(doc)
    path.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")


def by_subject(results, subject):
    return [r for r in results if r.subject == subject]


def only(results, subject):
    (one,) = by_subject(results, subject)
    return one


# --------------------------------------------------------------------------- clean case
def test_clean_release_verifies_revision_file_and_superseded_revision(tmp_path):
    results = run(make(tmp_path))
    assert all(r.layer == "release" for r in results)
    assert only(results, "revision").status is Status.VERIFIED
    assert only(results, "paper/main.tex").status is Status.VERIFIED
    assert only(results, "supersedes:1").status is Status.VERIFIED
    assert {r.status for r in results} == {Status.VERIFIED}


# --------------------------------------------------------------------------- hashes
def test_hash_mismatch_fails_and_names_both_digests(tmp_path):
    root = make(tmp_path)
    with (root / "paper" / "main.tex").open("a", encoding="utf-8") as fh:
        fh.write("\n% an edit that was not released\n")
    result = only(run(root), "paper/main.tex")
    assert result.status is Status.FAILED
    assert result.evidence["expected"] in result.detail
    assert result.evidence["actual"] in result.detail
    assert result.evidence["expected"] != result.evidence["actual"]


def test_missing_file_is_unavailable_not_failed(tmp_path):
    root = make(tmp_path)
    edit_json(manifest_path(root), lambda d: d["files"].append(
        {"path": "paper/absent.tex", "sha256": "a" * 64}))
    result = only(run(root), "paper/absent.tex")
    assert result.status is Status.UNAVAILABLE
    assert "not in the tree" in result.detail
    assert Status.FAILED not in {r.status for r in run(root)}


def test_malformed_digest_fails(tmp_path):
    root = make(tmp_path)
    edit_json(manifest_path(root), lambda d: d["files"][0].update(sha256="deadbeef"))
    result = only(run(root), "paper/main.tex")
    assert result.status is Status.FAILED
    assert "not 64 hexadecimal" in result.detail


def test_path_escaping_the_root_fails(tmp_path):
    root = make(tmp_path)
    edit_json(manifest_path(root), lambda d: d["files"].append(
        {"path": "../outside.txt", "sha256": "a" * 64}))
    result = only(run(root), "../outside.txt")
    assert result.status is Status.FAILED
    assert "escapes the publication root" in result.detail


# --------------------------------------------------------------------------- revision
def test_revision_mismatch_fails(tmp_path):
    root = make(tmp_path)
    edit_json(manifest_path(root), lambda d: d.update(revision=3))
    result = only(run(root), "revision")
    assert result.status is Status.FAILED
    assert "3" in result.detail and "2" in result.detail


def test_missing_gate_revision_fails(tmp_path):
    root = make(tmp_path)
    edit_json(gate_path(root), lambda d: d.pop("revision"))
    result = only(run(root), "revision")
    assert result.status is Status.FAILED
    assert "declares no 'revision'" in result.detail


def test_missing_release_revision_fails(tmp_path):
    root = make(tmp_path)
    edit_json(manifest_path(root), lambda d: d.pop("revision"))
    result = only(run(root), "revision")
    assert result.status is Status.FAILED
    assert "declares no 'revision'" in result.detail


# --------------------------------------------------------------------------- unlisted
def test_unlisted_file_under_a_controlled_directory_is_review_required(tmp_path):
    root = make(tmp_path)
    (root / "paper" / "appendix.tex").write_text("a new file nobody pinned\n",
                                                 encoding="utf-8")
    result = only(run(root), "paper/appendix.tex")
    assert result.status is Status.REVIEW_REQUIRED
    assert "not listed in the release manifest" in result.detail
    assert "unchanged files are fine to omit" in result.detail
    assert Status.FAILED not in {r.status for r in run(root)}


def test_the_manifest_itself_is_not_reported_as_unlisted(tmp_path):
    results = run(make(tmp_path))
    assert not by_subject(results, "release/manifest.json")


# --------------------------------------------------------------------------- supersedes
def test_superseded_revision_missing_from_the_manifest_fails(tmp_path):
    root = make(tmp_path)
    edit_json(gate_path(root), lambda d: d["release"].update(supersedes=["0"]))
    result = only(run(root), "supersedes:0")
    assert result.status is Status.FAILED
    assert "a correction that deletes the thing it corrects is not a correction" \
        in result.detail


def test_superseded_revision_retrievable_as_an_archived_file(tmp_path):
    root = make(tmp_path)
    (root / "release" / "v1").mkdir()
    (root / "release" / "v1" / "main.tex").write_text("revision one\n", encoding="utf-8")
    edit_json(manifest_path(root), lambda d: (d.update(revisions=[]),
                                             d["files"].append(
                                                 {"path": "release/v1/main.tex",
                                                  "sha256": "b" * 64})))
    # the archived file's digest is wrong, so the file result is FAILED, but the
    # superseded revision is retrievable -- two independent facts
    results = run(root)
    assert only(results, "supersedes:1").status is Status.VERIFIED
    assert "archived file" in only(results, "supersedes:1").detail
    assert only(results, "release/v1/main.tex").status is Status.FAILED


# --------------------------------------------------------------------------- not configured
def test_no_release_block_is_a_single_unavailable(tmp_path):
    dest = tmp_path / "minimal-pub"
    shutil.copytree(FIXTURES / "minimal-pub", dest)
    results = release.check(load_publication(dest))
    assert len(results) == 1
    assert results[0].status is Status.UNAVAILABLE
    assert "not configured" in results[0].detail
    assert "not a pass" in results[0].detail


def test_release_block_without_manifest_path_is_unavailable(tmp_path):
    root = make(tmp_path)
    edit_json(gate_path(root), lambda d: d["release"].pop("manifest"))
    results = run(root)
    assert len(results) == 1 and results[0].status is Status.UNAVAILABLE


def test_manifest_file_missing_is_unavailable(tmp_path):
    root = make(tmp_path)
    edit_json(gate_path(root), lambda d: d["release"].update(manifest="release/nope.json"))
    (root / "release" / "manifest.json").unlink()
    results = run(root)
    assert len(results) == 1 and results[0].status is Status.UNAVAILABLE
    assert "not in the tree" in results[0].detail


def test_manifest_with_invalid_json_fails(tmp_path):
    root = make(tmp_path)
    manifest_path(root).write_text("{not json", encoding="utf-8")
    results = run(root)
    assert len(results) == 1 and results[0].status is Status.FAILED
    assert "not readable JSON" in results[0].detail


def test_manifest_without_files_fails(tmp_path):
    root = make(tmp_path)
    edit_json(manifest_path(root), lambda d: d.pop("files"))
    result = only(run(root), "files")
    assert result.status is Status.FAILED
    assert "no 'files' list" in result.detail

# --------------------------------------------------------------------------- never raise
def test_hostile_manifest_shapes_never_raise(tmp_path):
    """Wrong-typed release blocks, files and digest fields are reported, not raised."""
    root = make(tmp_path)
    edit_json(manifest_path(root), lambda d: d.update(
        files=[1, "x", None, {"path": 5}, {"path": "paper/main.tex", "sha256": None},
               {"path": "paper/main.tex", "sha256": "A" * 64}],
        tags="v2", revisions={"one": 1}))
    results = release.check(load_publication(root))       # must not raise
    assert results
    assert Status.FAILED in {r.status for r in results}
    hits = [r for r in by_subject(results, "paper/main.tex")]
    assert any(r.status is Status.FAILED and "not 64 hexadecimal" in r.detail
               for r in hits)                       # None is not a digest
    # an upper-case 64-hex digest is well formed, so it is compared and mismatches
    assert any(r.status is Status.FAILED and "hashes to" in r.detail for r in hits)


def test_hostile_release_block_never_raises(tmp_path):
    import dataclasses
    pub = load_publication(make(tmp_path))
    for value in ("nonsense", 5, [], {"manifest": 7}, {"manifest": "../escape.json"}):
        manifest = dict(pub.manifest, release=value)
        results = release.check(dataclasses.replace(pub, manifest=manifest))
        assert results
        assert {r.status for r in results} <= {Status.UNAVAILABLE, Status.FAILED,
                                               Status.REVIEW_REQUIRED, Status.VERIFIED}
