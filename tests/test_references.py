"""Tests for the references layer -- offline metadata, opt-in online, judgement relevance.

The network is never touched here: the only fetcher that runs is an injected fake, and
one test injects a fake that fails if it is called at all, to prove the default path is
offline.
"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:                       # run from anywhere, stdlib only
    sys.path.insert(0, str(ROOT))

from research_gate.layers import references          # noqa: E402
from research_gate.model import load_publication     # noqa: E402
from research_gate.status import Status              # noqa: E402

FIXTURES = Path(__file__).resolve().parent / "fixtures"


# --------------------------------------------------------------------------- helpers
def make(tmp_path: Path, fixture: str = "minimal-pub") -> Path:
    dest = tmp_path / fixture
    shutil.copytree(FIXTURES / fixture, dest)
    return dest


def load(root: Path):
    return load_publication(root)


def edit_json(path: Path, mutate) -> None:
    doc = json.loads(path.read_text(encoding="utf-8"))
    mutate(doc)
    path.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")


def refs_doc(root: Path) -> Path:
    return root / "data" / "references.json"


def tex(root: Path) -> Path:
    return root / "paper" / "main.tex"


def by_subject(results, subject: str):
    return [r for r in results if r.subject == subject]


def statuses(results):
    return {r.status for r in results}


# --------------------------------------------------------------------------- offline
def test_clean_fixture_verifies_metadata_and_never_verifies_relevance(tmp_path):
    results = references.check(load(make(tmp_path)))
    assert all(r.layer == "references" for r in results)
    metadata = by_subject(results, "sparsity")
    assert [r.status for r in metadata] == [Status.VERIFIED]
    # relevance exists, and it is never VERIFIED
    relevance = by_subject(results, "sparsity#relevance")
    assert len(relevance) == 1 and relevance[0].status is Status.REVIEW_REQUIRED
    assert not [r for r in results if r.subject.endswith("#relevance")
                and r.status is Status.VERIFIED]
    assert Status.FAILED not in statuses(results)


def test_cited_bibitem_without_registry_entry_fails(tmp_path):
    root = make(tmp_path)
    tex(root).write_text(tex(root).read_text().replace(
        "\\end{thebibliography}",
        "\\bibitem{ghost}\nA. Nobody (2020). A work that was never registered.\n"
        "\\end{thebibliography}"), encoding="utf-8")
    results = references.check(load(root))
    ghost = by_subject(results, "ghost")
    assert len(ghost) == 1
    assert ghost[0].status is Status.FAILED
    assert "no entry in the references registry" in ghost[0].detail


def test_registered_but_uncited_entry_fails_as_orphan(tmp_path):
    root = make(tmp_path)
    edit_json(refs_doc(root), lambda d: d["references"].append({
        "key": "orphan", "kind": "standard", "title": "An uncited standard",
        "authors": ["Nobody"], "year": 2020, "identifier": "urn:example",
        "evidence": [{"supports": "c1", "passage": "a passage", "locator": "p. 1"}]}))
    results = references.check(load(root))
    orphan = by_subject(results, "orphan")
    assert any(r.status is Status.FAILED and "orphan registry entry" in r.detail
               for r in orphan)
    assert any("a claim nobody checked" in r.detail for r in orphan)


def test_wrong_first_author_surname_fails(tmp_path):
    root = make(tmp_path)
    edit_json(refs_doc(root), lambda d: d["references"][0].update(authors=["Tian"]))
    results = references.check(load(root))
    (failed,) = by_subject(results, "sparsity")
    assert failed.status is Status.FAILED
    assert "surname 'tian'" in failed.detail


def test_wrong_year_fails(tmp_path):
    root = make(tmp_path)
    edit_json(refs_doc(root), lambda d: d["references"][0].update(year=2025))
    results = references.check(load(root))
    (failed,) = by_subject(results, "sparsity")
    assert failed.status is Status.FAILED
    assert "year 2025" in failed.detail


def test_wrong_title_word_fails(tmp_path):
    root = make(tmp_path)
    edit_json(refs_doc(root), lambda d: d["references"][0].update(
        title="Conditional Memory via Scalable Lookup: A New Axis of Ubiquity"))
    results = references.check(load(root))
    (failed,) = by_subject(results, "sparsity")
    assert failed.status is Status.FAILED
    assert "title words ['ubiquity']" in failed.detail


def test_malformed_arxiv_identifier_fails(tmp_path):
    root = make(tmp_path)
    edit_json(refs_doc(root), lambda d: d["references"][0].update(identifier="2601.737"))
    results = references.check(load(root))
    (failed,) = by_subject(results, "sparsity")
    assert failed.status is Status.FAILED
    assert "NNNN.NNNNN" in failed.detail


def test_arxiv_entry_without_identifier_fails(tmp_path):
    root = make(tmp_path)
    edit_json(refs_doc(root), lambda d: d["references"][0].pop("identifier"))
    results = references.check(load(root))
    (failed,) = by_subject(results, "sparsity")
    assert failed.status is Status.FAILED
    assert "carries no identifier" in failed.detail


def test_reference_without_evidence_is_review_required_with_the_reason(tmp_path):
    root = make(tmp_path)
    edit_json(refs_doc(root), lambda d: d["references"][0].pop("evidence"))
    results = references.check(load(root))
    (relevance,) = by_subject(results, "sparsity#relevance")
    assert relevance.status is Status.REVIEW_REQUIRED
    assert "metadata verification cannot establish that the work supports the claim" \
        in relevance.detail
    # the claim the reference is recorded against is named in the result
    assert "lookup memory is a sparsity axis" in relevance.detail


def test_empty_evidence_passage_fails(tmp_path):
    root = make(tmp_path)
    edit_json(refs_doc(root), lambda d: d["references"][0]["evidence"][0].update(passage="  "))
    results = references.check(load(root))
    (failed,) = [r for r in by_subject(results, "sparsity")
                 if r.status is Status.FAILED]
    assert "empty passage" in failed.detail
    # relevance is still judgement, never a pass and never a failure
    (relevance,) = by_subject(results, "sparsity#relevance")
    assert relevance.status is Status.REVIEW_REQUIRED


def test_duplicate_registry_key_fails(tmp_path):
    root = make(tmp_path)
    edit_json(refs_doc(root), lambda d: d["references"].append(
        dict(d["references"][0])))
    results = references.check(load(root))
    assert any(r.status is Status.FAILED and "more than once" in r.detail
               for r in results)


def test_nothing_to_check_is_unavailable_not_a_pass(tmp_path):
    root = make(tmp_path)
    edit_json(root / "gate.json",
              lambda d: d["registries"].pop("references"))
    refs_doc(root).unlink()
    tex(root).write_text("\\documentclass{article}\\begin{document}no citations\n"
                         "\\end{document}", encoding="utf-8")
    results = references.check(load(root))
    assert len(results) == 1
    assert results[0].status is Status.UNAVAILABLE
    assert "not a pass" in results[0].detail


def test_bibitem_in_a_second_rendering_is_scanned(tmp_path):
    root = make(tmp_path)
    edit_json(root / "gate.json",
              lambda d: d["renderings"].update(readme="README.md"))
    (root / "README.md").write_text(
        "\\bibitem{sparsity}\nCheng (2026). Conditional memory via scalable lookup, "
        "a new axis of sparsity. arXiv:2601.07372.\n", encoding="utf-8")
    results = references.check(load(root))
    (verified,) = by_subject(results, "sparsity")
    assert verified.status is Status.VERIFIED
    assert "paper" in verified.detail and "readme" in verified.detail


# --------------------------------------------------------------------------- offline proof
def test_default_path_makes_no_network_call(tmp_path, monkeypatch):
    def boom(*args, **kwargs):
        raise AssertionError("the default path must not fetch anything")

    monkeypatch.setattr(references, "fetch_arxiv", boom, raising=True)
    calls = []

    def injected(identifier):
        calls.append(identifier)
        raise AssertionError("the default path must not call the injected fetcher")

    results = references.check(load(make(tmp_path)), fetcher=injected)
    assert calls == []
    assert not [r for r in results if r.subject.endswith("#online")]
    assert Status.VERIFIED in statuses(results)


# --------------------------------------------------------------------------- online
GOOD = {"title": "Conditional memory via scalable lookup: a new axis of sparsity",
        "authors": ["X. Cheng", "R. Tian"], "year": 2026}


def test_online_match_verifies_then_cache_serves_the_repeat_run(tmp_path):
    root = make(tmp_path)
    calls = []

    def fetcher(identifier):
        calls.append(identifier)
        return dict(GOOD)

    first = references.check(load(root), online=True, fetcher=fetcher)
    online = [r for r in first if r.subject == "sparsity#online"]
    assert [r.status for r in online] == [Status.VERIFIED]
    assert online[0].evidence["source"] == "network"
    assert calls == ["2601.07372"]
    cache = root / ".gate-cache" / "arxiv-2601.07372.json"
    assert cache.exists()

    def offline_fetcher(identifier):
        calls.append(identifier)
        raise AssertionError("a warm cache must not fetch")

    second = references.check(load(root), online=True, fetcher=offline_fetcher)
    online2 = [r for r in second if r.subject == "sparsity#online"]
    assert [r.status for r in online2] == [Status.VERIFIED]
    assert online2[0].evidence["source"] == "cache"
    assert calls == ["2601.07372"]           # unchanged: the second run used the cache


def test_online_fetch_failure_is_unavailable_never_failed(tmp_path):
    def fetcher(identifier):
        raise RuntimeError("connection refused")

    results = references.check(load(make(tmp_path)), online=True, fetcher=fetcher)
    online = [r for r in results if r.subject == "sparsity#online"]
    assert [r.status for r in online] == [Status.UNAVAILABLE]
    assert "connection refused" in online[0].detail
    assert "not FAILED" in online[0].detail
    # the offline metadata check still ran and still passed
    assert by_subject(results, "sparsity")[0].status is Status.VERIFIED
    assert Status.FAILED not in statuses(results)


def test_online_title_mismatch_fails(tmp_path):
    def fetcher(identifier):
        return {"title": "Some entirely different paper", "authors": ["X. Cheng"],
                "year": 2026}

    results = references.check(load(make(tmp_path)), online=True, fetcher=fetcher)
    (failed,) = [r for r in results if r.subject == "sparsity#online"]
    assert failed.status is Status.FAILED
    assert "title is" in failed.detail


def test_online_surname_and_year_mismatch_fails(tmp_path):
    def fetcher(identifier):
        return {"title": GOOD["title"], "authors": ["A. Villain"], "year": 2019}

    results = references.check(load(make(tmp_path)), online=True, fetcher=fetcher)
    (failed,) = [r for r in results if r.subject == "sparsity#online"]
    assert failed.status is Status.FAILED
    assert "surname 'cheng'" in failed.detail and "year is 2019" in failed.detail


def test_online_accepts_a_two_tuple_fetcher_and_does_not_invent_a_year(tmp_path):
    results = references.check(load(make(tmp_path)), online=True,
                              fetcher=lambda ident: (GOOD["title"], GOOD["authors"]))
    (online,) = [r for r in results if r.subject == "sparsity#online"]
    assert online.status is Status.VERIFIED


def test_online_without_any_arxiv_identifier_is_unavailable(tmp_path):
    root = make(tmp_path)
    edit_json(refs_doc(root), lambda d: d["references"][0].update(kind="repo",
                                                                 identifier="https://x/y"))
    results = references.check(load(root), online=True,
                              fetcher=lambda i: pytest.fail("must not fetch"))
    (note,) = by_subject(results, "references")
    assert note.status is Status.UNAVAILABLE
    assert "no well-formed arXiv identifier" in note.detail

# --------------------------------------------------------------------------- never raise
def test_hostile_registry_types_never_raise(tmp_path):
    """A data defect is a Result, never an exception, even when the types are wrong."""
    root = make(tmp_path)
    edit_json(refs_doc(root), lambda d: d.update(references=[
        {"key": 1, "title": 12, "authors": "Cheng", "year": "2026", "evidence": "x"},
        {"key": "sparsity", "title": None, "authors": [None, 3], "year": None,
         "identifier": 5, "evidence": [None, "s", {"passage": 7}]},
    ]))
    results = references.check(load(root))       # must not raise
    assert results
    assert Status.FAILED in statuses(results)
    assert any(r.subject == "1" for r in results)     # a numeric key is still addressable


def test_unreadable_rendering_is_unavailable_and_does_not_hide_the_rest(tmp_path):
    import dataclasses
    root = make(tmp_path)
    pub = load_publication(root)
    manifest = dict(pub.manifest)
    manifest["renderings"] = dict(manifest["renderings"], gone="paper/gone.tex")
    results = references.check(dataclasses.replace(pub, manifest=manifest))
    (gone,) = by_subject(results, "gone")
    assert gone.status is Status.UNAVAILABLE
    assert by_subject(results, "sparsity")[0].status is Status.VERIFIED
