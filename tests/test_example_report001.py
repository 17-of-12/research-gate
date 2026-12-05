"""Conformance tests for the report-001 example, ``examples/report-001``.

The example is the published tree of 28 November 2026 (report-001, revision 5) with the
retrofit gate relocated into it by ``scripts/convert_report001.py``.  The tests below are
the example's contract:

* the converter is deterministic -- re-running it changes nothing;
* the example loads and every declared layer runs;
* the copied files are the source publication's bytes, byte for byte;
* the one authorised change from the draft -- the removal of
  ``eng.tte_after_nov25_claim_max`` -- is present, and the claim it supported keeps the
  two measurements that do hold;
* the coverage distribution and the blocking set are exactly the recorded ones: the
  draft's 19 failures minus the one the item-4 fix legitimately resolves.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from research_gate.layers import LAYERS, run_layers          # noqa: E402
from research_gate.status import Coverage, Status            # noqa: E402

EXAMPLE = REPO_ROOT / "examples" / "report-001"
SRC = REPO_ROOT / "scripts" / "report001-source"

#: The source files the converter copies into the example byte-for-byte.
SOURCE_FILES = [
    "paper/REPORT-001-v5.tex",
    "paper/REPORT-001-v5.md",
    "README.md",
    "docs/LEAN-REVIEW.md",
    "data/metrics.json",
    "data/task-engagement.json",
    "data/friction-events.json",
    "data/friction-items.json",
    "data/tokens_by_model.json",
]

#: The one measurement the promotion removed, and why (scripts/convert_report001.py).
REMOVED = "eng.tte_after_nov25_claim_max"

#: The draft's 19 failures minus the one the removal resolves: the paper's per-component
#: costs do not reproduce from the frozen token counts, the category split and the
#: instruction lag conflict with the in-tree item registry and timestamps, the README's
#: 16 references are 14 in-tree, and the published tree cannot retrieve revisions 1-4.
BLOCKING = {
    ("measurements", "cost.flash_out"),
    ("measurements", "cost.flash_total"),
    ("measurements", "cost.pro_cache"),
    ("measurements", "cost.pro_in"),
    ("measurements", "cost.pro_out"),
    ("measurements", "cost.pro_total"),
    ("measurements", "cost.total_exact"),
    ("measurements", "fr.cat_misleading_default"),
    ("measurements", "fr.cat_missing_tooling"),
    ("measurements", "fr.cat_unclear_direction"),
    ("measurements", "fr.classified"),
    ("measurements", "fr.instruction_lag_hours"),
    ("measurements", "fr.prose"),
    ("measurements", "readme.refs_claimed"),
    ("release", "supersedes:1"),
    ("release", "supersedes:2"),
    ("release", "supersedes:3"),
    ("release", "supersedes:4"),
}

#: The coverage distribution the gate produces on the promoted example.  The draft tree
#: verifies 3 more results (the typeset PDF and the two measurements bound to it); the
#: PDF does not ship in the example, so those are UNAVAILABLE, not verified.
COVERAGE = {
    "VERIFIED": 931,
    "FAILED": 18,
    "UNAVAILABLE": 3,
    "REVIEW_REQUIRED": 229,
    "WAIVED": 189,
}


# --------------------------------------------------------------------------- helpers
def cli(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-m", "research_gate.cli", *args],
                          cwd=REPO_ROOT, capture_output=True, text=True)


def results():
    from research_gate.model import load_publication
    return run_layers(load_publication(EXAMPLE))


def coverage(rs) -> Coverage:
    cov = Coverage()
    for r in rs:
        cov.add(r.status)
    return cov


def blocking(rs):
    return {(r.layer, r.subject) for r in rs if r.status.blocks_release}


def measurement_docs():
    return json.loads((EXAMPLE / "data" / "measurements.json").read_text(encoding="utf-8"))


# --------------------------------------------------------------------------- the converter
def test_converter_is_idempotent():
    """`--check` regenerates the example from the sources and compares bytes."""
    if not SRC.is_dir():
        pytest.skip(f"{SRC} is not present; the example cannot be re-derived, so nothing "
                    f"is claimed here")
    proc = subprocess.run([sys.executable, "scripts/convert_report001.py", "--check"],
                          cwd=REPO_ROOT, capture_output=True, text=True)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "up to date" in proc.stdout


# --------------------------------------------------------------------------- loading
def test_example_loads_and_every_declared_layer_runs():
    from research_gate.model import load_publication
    pub = load_publication(EXAMPLE)
    assert pub.id == "report-001"
    assert str(pub.revision) == "5"
    assert pub.layers, "the manifest declares no layers"
    for layer in pub.layers:
        assert layer in LAYERS, f"{layer} is not a layer the gate has"
    rs = results()
    ran = {r.layer for r in rs}
    for layer in pub.layers:
        assert layer in ran, f"declared layer {layer} produced no result at all"


def test_copied_files_are_the_source_bytes():
    """The renderings and the five data files are the frozen source publication's bytes."""
    if not SRC.is_dir():                      # the example stands alone once converted
        pytest.skip("source publication not present")
    for rel in SOURCE_FILES:
        assert (EXAMPLE / rel).read_bytes() == (SRC / rel).read_bytes(), rel
    receipts = json.loads((EXAMPLE / "data" / "receipts.json").read_text(encoding="utf-8"))
    import hashlib
    for receipt in receipts["receipts"]:
        if (EXAMPLE / receipt["path"]).is_file():
            got = hashlib.sha256((EXAMPLE / receipt["path"]).read_bytes()).hexdigest()
            assert got == receipt["sha256"], receipt["path"]
        else:
            # the typeset PDF does not ship in the example: the receipt must still name
            # the published bytes faithfully
            assert (SRC / receipt["path"]).is_file(), receipt["path"]
            got = hashlib.sha256((SRC / receipt["path"]).read_bytes()).hexdigest()
            assert got == receipt["sha256"], receipt["path"]


# --------------------------------------------------------------------------- the one fix
def test_the_removed_measurement_is_gone_and_the_claim_keeps_what_holds():
    for rel in ("data/measurements.json", "data/claims.json", "data/protocol.json"):
        assert REMOVED.encode() not in (EXAMPLE / rel).read_bytes(), rel

    doc = measurement_docs()
    ids = [n["id"] for b in doc["blocks"] for n in b["numbers"]]
    assert REMOVED not in ids
    by_id = {n["id"]: n for b in doc["blocks"] for n in b["numbers"]}

    # the sentence's first clause: 21, from the first main session's TTE
    first = by_id["eng.first_session_tte"]
    assert first["value"] == 21 and first["derivation"] == "raw.first_main.tte"

    # the in-tree maximum the sentence's "1-2" conflicts with
    tmax = by_id["eng.tte_after_nov25_max"]
    assert tmax["value"] == 28 and tmax["derivation"] == "max(raw.after_25_nov_tte)"
    eng_raw = next(b["raw"] for b in doc["blocks"] if b["block"] == "engagement")
    assert max(eng_raw["after_25_nov_tte"]) == 28
    assert eng_raw["first_main"]["tte"] == 21

    claims = json.loads((EXAMPLE / "data" / "claims.json").read_text(encoding="utf-8"))
    claim = next(c for c in claims["claims"] if c["id"] == "c.tte_claim")
    assert claim["metrics"] == ["eng.first_session_tte", "eng.tte_after_nov25_max"]
    # the claim's sentence is the paper's, unchanged
    md = (EXAMPLE / "paper" / "REPORT-001-v5.md").read_text(encoding="utf-8")
    assert "21 calls in the first session" in md


# --------------------------------------------------------------------------- counts
def test_coverage_matches_the_recorded_distribution():
    cov = coverage(results())
    assert cov.counts == COVERAGE, cov.render()
    assert cov.total == sum(COVERAGE.values())


def test_blocking_set_is_exactly_the_recorded_one():
    """The draft's 19 failures minus the one the removal resolves, and nothing else."""
    assert blocking(results()) == BLOCKING


def test_nothing_is_unbound():
    rs = results()
    unbound = [r for r in rs if r.status is Status.UNBOUND]
    assert not unbound, [f"{r.layer}/{r.subject}: {r.detail}" for r in unbound]


def test_check_cli_exits_nonzero_on_the_recorded_defects_only():
    proc = cli("check", "examples/report-001")
    assert proc.returncode == 1, proc.stdout + proc.stderr
    failed_lines = [ln for ln in proc.stdout.splitlines()
                    if ln.split() and ln.split()[0] == "FAILED"]
    subjects = {ln.split()[2] for ln in failed_lines if len(ln.split()) > 2}
    expected = {subject for _layer, subject in BLOCKING}
    assert subjects == expected, subjects ^ expected
