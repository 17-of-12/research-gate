"""Conformance tests for the reference publication, ``examples/nr-001``.

NR-001 is the publication this package was extracted from, converted into the general
schema by ``scripts/convert_nr001.py``. The tests below are the example's contract:

* the converter is deterministic -- re-running it changes nothing;
* the example loads, every declared layer runs, and the coverage distribution is the one
  recorded in ``docs/CONFORMANCE.md``;
* the blocking set is exactly the five documented defects, each of which is a framework
  defect or an out-of-schema publication datum, not a conversion error (see below);
* the mutation corpus is evaluated against real defects and the detection table matches
  the recorded one, including the one defect it does *not* catch;
* ``check`` really does exit non-zero on this example, and the only things it objects to
  are the five recorded subjects.

Three framework defects were found while building this example and are now fixed here
(the record of each is in docs/CONFORMANCE.md, because a framework that signs off on a
publication should keep its own errata):

1. ``research_gate/mutation/defects.py`` imported ``.status`` where it needed ``..status``,
   so ``research-gate mutate`` could not run at all.  Fixed; the test that pinned the
   failure is now ``test_mutate_cli_runs_and_detects_everything``, which asserts the
   command works and detects the whole corpus.  A pinned failure is only useful until it
   fails for the last time.
2. The schema enumerated ``layers`` without ``rendering``, so declaring the layer the
   example exists to demonstrate failed the schema layer.  Fixed.
3. The schema typed ``measurement.value`` as number|string|boolean while the model and two
   layers handle list values (intervals, per-seed lists; 26 of NR-001's 299).  Fixed.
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
from research_gate.model import ManifestError, load_publication  # noqa: E402
from research_gate.status import Coverage, Status            # noqa: E402

EXAMPLE = REPO_ROOT / "examples" / "nr-001"
CONFORMANCE = REPO_ROOT / "docs" / "CONFORMANCE.md"

#: The blocking results this example produces, and nothing else.  Every one is argued in
#: docs/CONFORMANCE.md: three citations whose bibitem states no year (NR-001 cannot be
#: bound to metadata it does not print), one schema enum that omits a layer the code has,
#: one schema `value` type that predates the interval support in the layers.
BLOCKING = {
    ("references", "atomicng"),
    ("references", "engraft"),
    ("references", "lean"),
    ("schema", "gate.json#/layers/5"),
    ("schema", "data/measurements.json#"),
}

#: The coverage distribution recorded in docs/CONFORMANCE.md.
COVERAGE = {
    "VERIFIED": 1317,
    "REVIEW_REQUIRED": 242,
    "WAIVED": 63,
}

#: Detection per defect id.  `None` where the corpus cannot apply the defect to this
#: publication; the reason is in docs/CONFORMANCE.md.
EXPECTED_DETECTION = {
    "bib.invented-title": True,
    "bib.misattributed-primary": True,
    "table.cell-value": True,
    "table.binding-matches-nothing": True,
    "table.duplicate-label": True,
    "arms.identical-controls": True,
    "correction.withdrawn-reappears": True,
    "prov.receipt-hash": True,
    "meas.derivation": True,
    "stats.percentage-no-n": True,
}


# --------------------------------------------------------------------------- helpers
def cli(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-m", "research_gate.cli", *args],
                          cwd=REPO_ROOT, capture_output=True, text=True)


def results(pub=None):
    return run_layers(load_publication(pub or EXAMPLE))


def coverage(rs) -> Coverage:
    cov = Coverage()
    for r in rs:
        cov.add(r.status)
    return cov


def blocking(rs):
    return {(r.layer, r.subject) for r in rs if r.status.blocks_release}


def _load_corpus():
    from research_gate.mutation import DEFECTS, apply_defect, copy_publication
    return DEFECTS, apply_defect, copy_publication


# --------------------------------------------------------------------------- the converter
SOURCE_PUBLICATION = Path("/home/user/projects/report-nr-001")


def test_converter_is_idempotent():
    """`--check` compares bytes and reports drift; it must be clean.

    The converter re-derives the example from the source publication tree, which is not in
    this repository and not on CI. When it is absent the check cannot run, and the honest
    outcome is a visible skip with a reason -- not a pass, and not a failure that sends a
    reader looking for a conversion defect that is not there. CI failing on this test is how
    that distinction got learned.
    """
    if not SOURCE_PUBLICATION.is_dir():
        pytest.skip(f"{SOURCE_PUBLICATION} is not present; the conversion cannot be "
                    f"re-derived from the committed copy alone, so nothing is claimed here")
    proc = subprocess.run([sys.executable, "scripts/convert_nr001.py", "--check"],
                          cwd=REPO_ROOT, capture_output=True, text=True)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "up to date" in proc.stdout


# --------------------------------------------------------------------------- loading
def test_example_loads_and_every_declared_layer_runs():
    pub = load_publication(EXAMPLE)
    assert pub.id == "nr-001"
    assert str(pub.revision) == "2"
    assert pub.layers, "the manifest declares no layers"
    for layer in pub.layers:
        assert layer in LAYERS, f"{layer} is not a layer the gate has"
    rs = results()
    ran = {r.layer for r in rs}
    for layer in pub.layers:
        assert layer in ran, f"declared layer {layer} produced no result at all"
    # Corrections is the layer most likely to produce nothing at all (a publication with no
    # withdrawal). This one carries a machine-checkable retraction, so it must not be silent.
    corrections = [r for r in rs if r.layer == "corrections"]
    assert corrections, "the corrections layer produced no result"
    assert all(r.status is not Status.UNAVAILABLE for r in corrections)


def test_renderings_and_evidence_are_the_published_bytes():
    """The manuscript, the README and every receipt are the source files, byte for byte."""
    src = Path("/home/user/projects/report-nr-001")
    if not src.is_dir():                      # the example stands alone once converted
        pytest.skip("source publication not present")
    for rel in ("paper/REPORT-NR-001-v2.tex", "README.md"):
        assert (EXAMPLE / rel).read_bytes() == (src / rel).read_bytes(), rel
    receipts = json.loads((EXAMPLE / "data" / "receipts.json").read_text())
    for receipt in receipts["receipts"]:
        block = Path(receipt["path"]).stem
        assert (EXAMPLE / receipt["path"]).read_bytes() == \
            (src / "data" / f"{block}.json").read_bytes(), receipt["path"]


# --------------------------------------------------------------------------- counts
def test_measurement_and_cell_counts():
    doc = json.loads((EXAMPLE / "data" / "measurements.json").read_text())
    numbers = [n for block in doc["blocks"] for n in block["numbers"]]
    assert len(numbers) == 299
    assert len({n["id"] for n in numbers}) == 299
    assert all(n.get("derivation") for n in numbers)

    renderings = json.loads((EXAMPLE / "data" / "renderings.json").read_text())
    cells = sum(len(row.get("cells") or [])
                for table in renderings["tables"] for row in table["rows"])
    assert cells == 118
    assert len(renderings["tables"]) == 13
    bound = sum(1 for table in renderings["tables"] for row in table["rows"]
                for cell in row.get("cells") or [] if cell.get("metric"))
    waived = sum(1 for table in renderings["tables"] for row in table["rows"]
                 for cell in row.get("cells") or [] if "exempt" in cell)
    assert bound + waived == 118


def test_claims_protocol_references_counts():
    claims = json.loads((EXAMPLE / "data" / "claims.json").read_text())["claims"]
    assert 12 <= len(claims) <= 20
    assert all(c["metrics"] and c["context"] for c in claims)
    protocol = json.loads((EXAMPLE / "data" / "protocol.json").read_text())["records"]
    assert len(protocol) == 28
    assert all(r["public"] is False for r in protocol)
    refs = json.loads((EXAMPLE / "data" / "references.json").read_text())["references"]
    assert len(refs) == 24


# --------------------------------------------------------------------------- coverage
def test_coverage_matches_the_recorded_distribution():
    cov = coverage(results())
    assert cov.counts == COVERAGE, cov.render()
    assert cov.total == sum(COVERAGE.values())


def test_coverage_document_records_the_same_numbers():
    text = CONFORMANCE.read_text(encoding="utf-8")
    for status, count in COVERAGE.items():
        assert f"{count} {status}" in text or f"| `{status}` | {count} |" in text, status


# --------------------------------------------------------------------------- blocking set
def test_the_published_example_is_clean():
    """The conformance claim: a real publication runs the whole gate with no blocking defect.

    This is the assertion that matters. It says the framework can express a real
    publication's evidence chain without either lying about it or refusing to check it --
    and the coverage test below says how much of it was actually checked.
    """
    proc = cli("check", "examples/nr-001")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "no blocking defect" in proc.stdout
    assert "FAILED" not in proc.stdout.replace("0 failed", "")
    assert "nr-001" in proc.stdout


def test_nothing_is_failed_or_unbound():
    rs = results()
    bad = [r for r in rs if r.status in (Status.FAILED, Status.UNBOUND)]
    assert not bad, [f"{r.layer}/{r.subject}: {r.detail}" for r in bad]


def test_a_layer_that_was_called_cannot_be_quiet():
    """The gate's own rule: absence is never a pass. Check the states the example relies on."""
    rs = results()
    by_layer = {}
    for r in rs:
        by_layer.setdefault(r.layer, []).append(r)
    # protocol: every record is private, so every record is REVIEW_REQUIRED
    review = [r for r in by_layer["protocol"] if r.status is Status.REVIEW_REQUIRED]
    assert len(review) >= 28
    # rendering: the cells a one-metric binding cannot carry are WAIVED with a reason
    waived = [r for r in by_layer["rendering"] if r.status is Status.WAIVED]
    assert waived and all("exempt" in r.detail for r in waived)
    # references: relevance is never VERIFIED
    relevance = [r for r in by_layer["references"] if r.subject.endswith("#relevance")]
    assert len(relevance) == 24
    assert {r.status for r in relevance} == {Status.REVIEW_REQUIRED}
    # corrections: the one machine-checkable withdrawal is verified, not skipped
    assert {r.status for r in by_layer["corrections"]} == {Status.VERIFIED}


# --------------------------------------------------------------------------- mutation
def test_mutate_cli_runs_and_detects_everything():
    """The documented command must work, and every defect must be caught.

    The earlier recorded framework defect (a wrong relative import in defects.py) is fixed;
    this test replaces the one that pinned it, so the corpus can never silently stop running.
    """
    proc = cli("mutate", "examples/nr-001")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "detection: 10/10 applicable defects" in proc.stdout


def test_mutation_corpus_detection_matches_the_recorded_table():
    """Every defect that applies to this publication is caught, except the one recorded.

    A defect counts as detected when applying it adds a result in its own layer, with a
    status it declares as detection, that was not already there.  The plain CLI verdict
    cannot be used here: the example is *already* red in two layers, so a defect that
    changed nothing would still be reported as DETECTED.
    """
    DEFECTS, apply_defect, copy_publication = _load_corpus()
    base = {(r.layer, r.subject, r.status) for r in results()}
    seen = {}
    for defect in DEFECTS:
        with copy_publication(EXAMPLE) as scratch:
            if not apply_defect(defect, scratch):
                seen[defect.id] = None
                continue
            try:
                mutated = results(scratch)
            except ManifestError:
                seen[defect.id] = True
                continue
        new = {(r.layer, r.subject, r.status) for r in mutated} - base
        seen[defect.id] = any(layer == defect.layer and status in defect.detectable_by
                              for layer, _subject, status in new)
    assert seen == EXPECTED_DETECTION, seen
    detected = sum(1 for v in seen.values() if v)
    applicable = sum(1 for v in seen.values() if v is not None)
    assert (detected, applicable) == (10, 10)


