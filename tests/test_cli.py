"""The command-line contract: exit codes, and silence that must not read as success.

A test-validity audit found the weakest point in the suite here. Nine of ten deliberate
cripplings of the gate were caught; making ``cmd_check`` return 0 on blocking defects was
caught by nothing, which means the one output a CI job actually reads was untested. These
tests exercise the CLI as a process, not the layers as functions.

Statuses are the vocabulary; exit codes are the contract.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
FIXTURES = REPO_ROOT / "tests" / "fixtures"


def cli(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-m", "research_gate.cli", *args],
                          cwd=REPO_ROOT, capture_output=True, text=True, timeout=120)


# --------------------------------------------------------------------- exit codes
def test_a_clean_publication_exits_zero():
    proc = cli("check", "examples/nr-001")
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_a_publication_with_a_blocking_defect_exits_one():
    """The whole point of the tool. If this passes under a mutation that returns 0, the
    suite cannot tell a working gate from a decorative one."""
    proc = cli("check", str(FIXTURES / "claims"))
    assert proc.returncode == 1, proc.stdout + proc.stderr
    assert "FAILED" in proc.stdout
    assert "blocking defect" in proc.stdout


def test_a_missing_manifest_exits_two_and_names_the_file():
    proc = cli("check", str(REPO_ROOT / "does-not-exist"))
    assert proc.returncode == 2, proc.stdout + proc.stderr
    assert "does-not-exist" in proc.stdout + proc.stderr


@pytest.mark.parametrize("command", ["report", "coverage", "check"])
def test_every_reading_command_honours_the_exit_code(command):
    """`coverage` used to return 0 unconditionally.

    It is the command the tool's own advice points readers at ("coverage lists what needs a
    human"), so a CI wired to it went green on a blocking defect. All three commands that
    read a publication now share one contract.
    """
    assert cli(command, "examples/nr-001").returncode == 0
    assert cli(command, str(FIXTURES / "claims")).returncode == 1


# --------------------------------------------------------------------- silence
def test_a_declared_layer_that_checks_nothing_is_unavailable(tmp_path):
    """An empty registry must not read as a clean layer.

    Three layers returned no results at all when their registry was empty, so a publication
    that nulled its evidence produced a report with no row for measurements, statistics or
    provenance and no blocking defect. Enforced centrally now.
    """
    pub = tmp_path / "pub"
    pub.mkdir()
    (pub / "gate.json").write_text(json.dumps({
        "id": "silent", "revision": 1, "layers": ["measurements"],
        "registries": {"measurements": "data/measurements.json"},
    }), encoding="utf-8")
    (pub / "data").mkdir()
    (pub / "data" / "measurements.json").write_text(json.dumps({"blocks": []}),
                                                    encoding="utf-8")
    proc = cli("check", str(pub))
    assert proc.returncode == 0, proc.stdout + proc.stderr   # UNAVAILABLE does not block
    assert "UNAVAILABLE" in proc.stdout, proc.stdout
    assert "produced no check" in proc.stdout


def test_a_null_registry_is_a_manifest_error_not_an_empty_one(tmp_path):
    """`null` is a broken file, not an empty one, and the difference is the whole report."""
    pub = tmp_path / "pub"
    (pub / "data").mkdir(parents=True)
    (pub / "gate.json").write_text(json.dumps({
        "id": "nulled", "revision": 1, "layers": ["measurements"],
        "registries": {"measurements": "data/measurements.json"},
    }), encoding="utf-8")
    (pub / "data" / "measurements.json").write_text("null", encoding="utf-8")
    proc = cli("check", str(pub))
    assert proc.returncode == 2, proc.stdout + proc.stderr
    assert "measurements" in proc.stdout + proc.stderr


# --------------------------------------------------------------------- the report
def test_the_report_never_prints_a_bare_pass():
    """A reader must not be able to quote this tool as saying "verified" without a count."""
    proc = cli("report", "examples/nr-001")
    out = proc.stdout
    assert "verified" in out
    assert any("/" in line and "verified" in line for line in out.splitlines()), out
    assert "not peer review" in out.replace("\n", " ")


def test_the_declared_version_matches_packaging():
    """Two places name the version, so they drift.

    The first commit here called itself 0.1.1 while both files still said 0.1.0. A version
    that disagrees with itself is small, but it is the kind of small that makes a bug report
    unanswerable.
    """
    import research_gate
    from research_gate import __file__ as init

    pyproject = (Path(init).resolve().parent.parent / "pyproject.toml").read_text(encoding="utf-8")
    declared = pyproject.split('version = "', 1)[1].split('"', 1)[0]
    assert research_gate.__version__ == declared


def test_the_badges_fit_their_canvas():
    """Geometry that only a browser can catch, pinned so it stays caught.

    The first generated badges ran the label into the value ("licenceApache-2.0") and let the
    value panel overflow the canvas, where it was clipped. Neither is visible in the source,
    both are obvious in a render, so this asserts the arithmetic that produces the layout:
    every text anchor lies inside the canvas, and the two halves tile it exactly.
    """
    import re

    static = Path(__file__).resolve().parent.parent / "docs" / "badges"
    svgs = sorted(static.glob("*.svg"))
    assert len(svgs) == 6, [p.name for p in svgs]
    for path in svgs:
        body = path.read_text(encoding="utf-8")
        width = float(re.search(r'width="([\d.]+)"', body).group(1))
        height = float(re.search(r'height="([\d.]+)"', body).group(1))
        xs = [float(x) for x in re.findall(r'<text x="([\d.]+)"', body)]
        assert len(xs) == 2, path.name
        for x in xs:
            assert 0 < x < width, f"{path.name}: text anchor {x} outside 0..{width}"
        # the value panel starts where the label panel ends, so nothing overlaps
        panel = float(re.search(r'<path d="M ([\d.]+) 0', body).group(1))
        assert xs[0] < panel < xs[1], f"{path.name}: value anchor not in the right half"
        assert height == 20


def test_every_file_compiles_on_a_real_python_311():
    """pyproject promises 3.11, and CI has already caught two files that broke it.

    Both were f-strings holding an escaped quote or a nested same-type quote. PEP 701 made
    those legal in 3.12, so they parse here and fail there -- and `ast.parse(...,
    feature_version=(3, 11))` does NOT catch them, because feature_version does not re-run
    the string lexer under the older rules. The first version of this test used exactly that
    and passed while `pip install` on 3.11 could not import the package, which is worse than
    no test at all.

    So: find a real 3.11 and compile every file with it. If none is installed the test skips,
    and the CI matrix is the guard -- stated rather than implied.
    """
    import shutil
    import subprocess

    candidates = ["python3.11"]
    uv_python = Path.home() / ".local" / "share" / "uv" / "python"
    if uv_python.is_dir():
        candidates += sorted(str(p) for p in uv_python.glob("cpython-3.11*/bin/python3.11"))
    interpreter = next((c for c in candidates if shutil.which(c) or Path(c).exists()), None)
    if interpreter is None:
        pytest.skip("no Python 3.11 on this machine; the CI matrix (3.11/3.12/3.13) is the "
                    "guard against syntax that only a newer interpreter accepts")

    root = Path(__file__).resolve().parent.parent
    script = (
        "import pathlib, py_compile, sys, tempfile\n"
        "bad = []\n"
        "for p in sorted(pathlib.Path(sys.argv[1]).rglob('*.py')):\n"
        "    if any(x in {'.git', '.venv', 'build', 'dist'} or x.endswith('egg-info') "
        "for x in p.parts): continue\n"
        "    try:\n"
        "        py_compile.compile(str(p), "
        "cfile=str(pathlib.Path(tempfile.mkdtemp()) / 'x.pyc'), doraise=True)\n"
        "    except py_compile.PyCompileError as exc:\n"
        "        bad.append(str(exc).splitlines()[-1])\n"
        "print('\\n'.join(bad))\n"
        "sys.exit(1 if bad else 0)\n"
    )
    proc = subprocess.run([interpreter, "-c", script, str(root)],
                          capture_output=True, text=True, timeout=120)
    assert proc.returncode == 0, (
        f"{interpreter} cannot compile these:\n{proc.stdout}{proc.stderr}")


def test_the_map_is_current():
    """docs/MAP.md is generated; a stale map is worse than none because it is trusted."""
    import subprocess
    import sys

    root = Path(__file__).resolve().parent.parent
    proc = subprocess.run([sys.executable, "scripts/make_map.py", "--check"],
                          cwd=root, capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0, (proc.stdout + proc.stderr)


def test_every_document_an_agent_needs_exists():
    """The entry points a cold reader uses, asserted so they cannot be deleted quietly."""
    root = Path(__file__).resolve().parent.parent
    for rel in ("AGENTS.md", "README.md", "docs/MAP.md", "docs/LAYERS.md", "docs/LIMITS.md",
                "docs/SCHEMA.md", "docs/INTEGRATING.md", "docs/WHY.md"):
        assert (root / rel).exists(), f"{rel} is missing; an agent lands here first"


def test_the_map_survives_a_checkout_under_tmp(tmp_path: Path) -> None:
    """A repository that lives under /tmp must not produce an empty map.

    The skip set contains "tmp", "build" and "dist", and the walk used to test the *absolute*
    path against it — so a clone at /tmp/x skipped every file and wrote a map with no package
    section, which `--check` then reported as drift on a fresh checkout only.
    """
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "make_map_under_tmp", REPO_ROOT / "scripts" / "make_map.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    tmp_repo = tmp_path / "tmp" / "checkout"
    (tmp_repo / "research_gate").mkdir(parents=True)
    (tmp_repo / "research_gate" / "mod.py").write_text('"""A module."""\n')
    (tmp_repo / "research_gate" / "__pycache__").mkdir()
    (tmp_repo / "research_gate" / "__pycache__" / "mod.py").write_text('"""Bytecode stand-in."""\n')

    assert mod.walk(tmp_repo / "research_gate") == [tmp_repo / "research_gate" / "mod.py"], (
        "a checkout under /tmp must still list its modules, and detritus must still be skipped")
