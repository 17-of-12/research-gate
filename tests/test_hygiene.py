"""Tests for the hygiene layer: disclosure rules are the author's, the check is mechanical.

The case that motivated it: a publication whose numbers all verify and whose data files
still name internal projects, hosts, or in-flight advisory identifiers. No other layer
looks at the text a reader actually receives, so before this layer a clean report said
nothing about whether the tree was safe to publish.
"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from research_gate.layers import hygiene                    # noqa: E402
from research_gate.model import load_publication            # noqa: E402
from research_gate.status import Status                      # noqa: E402

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def make(tmp_path: Path) -> Path:
    dest = tmp_path / "hygiene-pub"
    shutil.copytree(FIXTURES / "hygiene-pub", dest)
    return dest


def statuses(results):
    return {r.subject: r.status for r in results}


def write_hygiene(root: Path, doc: dict) -> None:
    (root / "data" / "hygiene.json").write_text(json.dumps(doc), encoding="utf-8")


def test_no_registry_is_unavailable_not_a_pass(tmp_path: Path) -> None:
    root = make(tmp_path)
    (root / "data" / "hygiene.json").unlink()
    man = json.loads((root / "gate.json").read_text())
    man["registries"].pop("hygiene")
    (root / "gate.json").write_text(json.dumps(man))
    results = hygiene.check(load_publication(root))
    assert [r.status for r in results] == [Status.UNAVAILABLE]
    assert "has not been checked for disclosure" in results[0].detail


def test_clean_tree_verifies_every_target(tmp_path: Path) -> None:
    root = make(tmp_path)
    write_hygiene(root, {"forbid": [{"id": "home", "pattern": r"/home/[a-z]+",
                                     "why": "absolute home paths name a person"}]})
    results = hygiene.check(load_publication(root))
    assert all(r.status is Status.VERIFIED for r in results), results
    assert any("rendering" in r.subject or r.subject.endswith(".tex") for r in results)


def test_a_match_fails_with_the_authors_reason(tmp_path: Path) -> None:
    root = make(tmp_path)
    write_hygiene(root, {"forbid": [{"id": "host", "pattern": r"\bcombustion\b",
                                     "why": "internal host naming"}]})
    tex = root / "paper" / "main.tex"
    tex.write_text(tex.read_text() + "\n% measured on combustion\n")
    results = hygiene.check(load_publication(root))
    failed = [r for r in results if r.status is Status.FAILED]
    assert failed, results
    assert "internal host naming" in failed[0].detail
    assert "main.tex:" in failed[0].subject, failed[0].subject


def test_the_registry_is_never_scanned_against_itself(tmp_path: Path) -> None:
    root = make(tmp_path)
    write_hygiene(root, {"forbid": [{"id": "self", "pattern": "self-matching-token",
                                     "why": "the registry contains the pattern it forbids"}],
                         "scan": ["renderings", "registries", "receipts"]})
    results = hygiene.check(load_publication(root))
    assert not [r for r in results if r.status is Status.FAILED], results


def test_an_allow_entry_is_a_waiver_with_a_printed_reason(tmp_path: Path) -> None:
    root = make(tmp_path)
    write_hygiene(root, {"forbid": [{"id": "home", "pattern": r"/home/[a-z]+",
                                     "why": "absolute home paths"}],
                         "allow": [{"path": "paper/main.tex",
                                    "why": "the paths are placeholders in a code sample"}]})
    tex = root / "paper" / "main.tex"
    tex.write_text(tex.read_text() + "\n% see /home/example/proj\n")
    results = hygiene.check(load_publication(root))
    waived = [r for r in results if r.status is Status.WAIVED]
    assert waived and "placeholders" in waived[0].detail


def test_a_stale_allow_entry_fails(tmp_path: Path) -> None:
    root = make(tmp_path)
    write_hygiene(root, {"forbid": [{"id": "home", "pattern": r"/home/[a-z]+", "why": "paths"}],
                         "allow": [{"path": "data/absent.json", "why": "no longer in the tree"}]})
    results = hygiene.check(load_publication(root))
    assert [r for r in results if r.status is Status.FAILED and "stale" in (r.evidence or {}).get("check", "")], results


def test_a_rule_without_a_reason_fails(tmp_path: Path) -> None:
    root = make(tmp_path)
    write_hygiene(root, {"forbid": [{"pattern": "x"}, {"pattern": "y", "why": "  "}]})
    results = hygiene.check(load_publication(root))
    failed = [r for r in results if r.status is Status.FAILED]
    assert len(failed) == 2
    assert all("reason" in r.detail or "cannot" in r.detail for r in failed)


def test_bad_regex_fails_rather_than_crashing(tmp_path: Path) -> None:
    root = make(tmp_path)
    write_hygiene(root, {"forbid": [{"pattern": "([unclosed", "why": "typo"}]})
    results = hygiene.check(load_publication(root))
    assert any(r.status is Status.FAILED and "does not compile" in r.detail for r in results)


def test_unknown_scan_kind_fails(tmp_path: Path) -> None:
    root = make(tmp_path)
    write_hygiene(root, {"forbid": [{"pattern": "z", "why": "r"}], "scan": ["everything"]})
    results = hygiene.check(load_publication(root))
    assert any(r.status is Status.FAILED and "unknown scan kind" in r.detail for r in results)


def test_globs_scan_reaches_files_outside_the_registries(tmp_path: Path) -> None:
    root = make(tmp_path)
    (root / "csv").mkdir(exist_ok=True)
    (root / "csv" / "runs.tsv").write_text("run\tcwd\n1\t/home/someone/projects/secret\n")
    write_hygiene(root, {"forbid": [{"id": "home", "pattern": r"/home/[a-z]+",
                                     "why": "absolute home paths"}],
                         "scan": ["globs"], "globs": ["csv/*.tsv"]})
    results = hygiene.check(load_publication(root))
    assert any(r.status is Status.FAILED and "runs.tsv" in r.subject for r in results), results


# --- private_forbid: forbid a value without publishing it -----------------------------
#
# The case that motivated it: a publication whose hygiene registry is itself published, so a
# rule naming a customer mailbox publishes the mailbox. The same publication shipped a redaction
# script containing every value it substituted. Both are the registry-as-disclosure hole.

def _private_file(tmp_path: Path, rules: list[dict]) -> Path:
    p = tmp_path / "private-rules.json"
    p.write_text(json.dumps({"forbid": rules}), encoding="utf-8")
    return p


def test_private_rules_match_without_naming_the_pattern(tmp_path: Path) -> None:
    root = make(tmp_path)
    secret = "someone.private@customer-mailbox.example"
    (root / "data" / "leak.json").write_text(json.dumps({"contact": secret}), encoding="utf-8")
    rules = _private_file(tmp_path, [{"id": "customer-mailbox", "pattern": secret,
                                      "why": "a customer's mailbox address"}])
    write_hygiene(root, {"forbid": [{"id": "home", "pattern": r"/home/[a-z]+", "why": "paths"}],
                         "private_forbid": {"path": str(rules), "why": "published reports"},
                         "scan": ["globs"], "globs": ["data/*.json"]})
    results = hygiene.check(load_publication(root))
    failed = [r for r in results if r.status is Status.FAILED]
    assert failed, results
    blob = " ".join(r.detail + r.subject for r in results)
    assert secret not in blob, "the private pattern leaked into a report that may itself be published"
    assert "private:customer-mailbox" in blob
    assert "[REDACTED]" in blob


def test_a_private_rule_file_inside_the_publication_is_a_failure(tmp_path: Path) -> None:
    root = make(tmp_path)
    inside = root / "data" / "private-rules.json"
    inside.write_text(json.dumps({"forbid": [{"id": "x", "pattern": "x", "why": "y"}]}), encoding="utf-8")
    write_hygiene(root, {"forbid": [{"id": "home", "pattern": r"/home/[a-z]+", "why": "paths"}],
                         "private_forbid": {"path": "data/private-rules.json", "why": "published reports"}})
    results = hygiene.check(load_publication(root))
    assert any(r.status is Status.FAILED and "inside the publication root" in r.detail for r in results), results


def test_a_missing_private_rule_file_is_unavailable_not_a_pass(tmp_path: Path) -> None:
    root = make(tmp_path)
    write_hygiene(root, {"forbid": [{"id": "home", "pattern": r"/home/[a-z]+", "why": "paths"}],
                         "private_forbid": {"path": str(tmp_path / "absent.json"), "why": "published reports"}})
    results = hygiene.check(load_publication(root))
    assert any(r.status is Status.UNAVAILABLE and "does not exist" in r.detail for r in results), results


def test_a_private_rule_without_a_reason_fails_without_echoing_it(tmp_path: Path) -> None:
    root = make(tmp_path)
    rules = _private_file(tmp_path, [{"id": "nameless", "pattern": "specific-value"}])
    write_hygiene(root, {"forbid": [{"id": "home", "pattern": r"/home/[a-z]+", "why": "paths"}],
                         "private_forbid": {"path": str(rules), "why": "published reports"},
                         "scan": ["globs"], "globs": ["data/*.json"]})
    results = hygiene.check(load_publication(root))
    failed = [r for r in results if r.status is Status.FAILED]
    assert failed, results
    assert all("specific-value" not in r.detail for r in results), [r.detail for r in results]


def test_private_rules_do_not_leak_through_a_broken_regex(tmp_path: Path) -> None:
    root = make(tmp_path)
    rules = _private_file(tmp_path, [{"id": "typo", "pattern": "([specific-value", "why": "typo"}])
    write_hygiene(root, {"forbid": [{"id": "home", "pattern": r"/home/[a-z]+", "why": "paths"}],
                         "private_forbid": {"path": str(rules), "why": "published reports"}})
    results = hygiene.check(load_publication(root))
    assert any(r.status is Status.FAILED and "does not compile" in r.detail for r in results)
    assert all("specific-value" not in r.detail for r in results)
