"""The mutation corpus: defects that actually occurred, not invented ones.

Every defect below was found in a real publication (17 of 12 report-nr-001, revision 1)
by a real reader or by a check built after the fact. They are kept here because a
verification tool evaluated only on hypothetical errors measures its author's imagination:

| id | what happened | layer that must catch it |
|---|---|---|
| `bib.invented-title` | an invented title was attached to a live, unrelated arXiv id | references |
| `bib.misattributed-primary` | the primary source was attributed to the report's own author | references |
| `table.cell-value` | a table cell printed 0.10 where the data said 0.20 | rendering |
| `table.binding-matches-nothing` | a binding whose occurrence matched no float, silently | rendering |
| `table.duplicate-label` | the same \\label on two floats; LaTeX overwrote one | rendering |
| `arms.identical-controls` | three "different" control arms produced identical numbers | claims |
| `correction.withdrawn-reappears` | a withdrawn value printed as a current result | corrections |
| `prov.receipt-hash` | a receipt changed after its digest was recorded | provenance |
| `meas.derivation` | a value no longer equal to its derivation | measurements |
| `stats.percentage-no-n` | a percentage rendered with no denominator | statistics |

Each entry declares which statuses count as detection. `arms.identical-controls` is
`REVIEW_REQUIRED` because the gate cannot know whether identical arms are a bug or a real
equality; the other nine must be `FAILED`.
"""
from __future__ import annotations

import contextlib
import json
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path

from ..status import Status

FAILED = (Status.FAILED,)


@dataclass(frozen=True)
class Defect:
    id: str
    layer: str
    description: str
    # callable(publication_root) -> bool ; True if the mutation applied
    mutate: object
    detectable_by: tuple = FAILED


def _edit_json(path: Path, fn) -> bool:
    if not path.exists():
        return False
    data = json.loads(path.read_text(encoding="utf-8"))
    changed = fn(data)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return bool(changed)


def _edit_text(path: Path, old: str, new: str) -> bool:
    if not path.exists():
        return False
    text = path.read_text(encoding="utf-8")
    if old not in text:
        return False
    path.write_text(text.replace(old, new, 1), encoding="utf-8")
    return True


def _manifest(root: Path) -> dict:
    return json.loads((root / "gate.json").read_text(encoding="utf-8"))


def _registry(root: Path, name: str) -> Path | None:
    rel = (_manifest(root).get("registries") or {}).get(name)
    return root / rel if rel else None


def _rendering(root: Path, name: str) -> Path | None:
    rel = (_manifest(root).get("renderings") or {}).get(name)
    return root / rel if rel else None


# ---------------------------------------------------------------- the ten defects
def _bib_invented_title(root: Path) -> bool:
    path = _registry(root, "references")
    if not path:
        return False

    def fn(doc):
        for ref in doc.get("references", []):
            if ref.get("kind") == "arxiv":
                ref["title"] = "A Survey of Things the Authors Never Wrote"
                return True
        return False
    return _edit_json(path, fn)


def _bib_misattributed(root: Path) -> bool:
    path = _registry(root, "references")
    if not path:
        return False

    def fn(doc):
        for ref in doc.get("references", []):
            if ref.get("authors"):
                ref["authors"][0] = "17 of 12 Research"
                return True
        return False
    return _edit_json(path, fn)


def _table_cell_value(root: Path) -> bool:
    """Change one bound cell to a plausible wrong value, leaving the prose untouched.

    This is the shape that slipped through a document-wide render check: the right number
    still appears elsewhere, so only a cell-level binding catches it.
    """
    path = _rendering(root, "manuscript")
    bindings = _registry(root, "renderings")
    if not path or not bindings:
        return False
    doc = json.loads(bindings.read_text(encoding="utf-8"))
    tables = doc.get("tables") or []
    if not tables:
        return False
    entry = tables[0]
    meas = _registry(root, "measurements")
    mid = None
    for row in entry.get("rows") or []:
        for cell in row.get("cells") or []:
            if isinstance(cell, dict) and cell.get("metric"):
                mid = cell["metric"]
    if not mid or not meas:
        return False
    renders = None
    md = json.loads(meas.read_text(encoding="utf-8"))
    for block in md.get("blocks") or []:
        for num in block.get("numbers") or []:
            if num.get("id") == mid:
                renders = num.get("render") or num.get("renders")
    if not renders:
        return False
    good = renders[0] if isinstance(renders, list) else renders
    # a wrong value that is arithmetically plausible and different from the truth
    try:
        wrong = f"{float(good) + 0.1:.2f}"
    except ValueError:
        wrong = good + "1"
    return _edit_text(path, good, wrong)


def _table_binding_orphan(root: Path) -> bool:
    path = _registry(root, "renderings")
    if not path:
        return False

    def fn(doc):
        for entry in doc.get("tables") or []:
            entry["occurrence"] = 97          # matches no float
            return True
        return False
    return _edit_json(path, fn)


def _table_duplicate_label(root: Path) -> bool:
    path = _rendering(root, "manuscript")
    if not path:
        return False
    text = path.read_text(encoding="utf-8")
    marker = "\\label{tab:"          # a float label, which is what the layer counts
    idx = text.find(marker)
    if idx < 0:
        return False
    end = text.find("}", idx) + 1
    label = text[idx:end]
    return _edit_text(path, text[:end], text[:end] + "\n" + label)


def _arms_identical(root: Path) -> bool:
    """Make two arms of one family carry the same value (the audit-view bug)."""
    path = _registry(root, "measurements")
    if not path:
        return False

    def fn(doc):
        for block in doc.get("blocks") or []:
            nums = block.get("numbers") or []
            by_suffix: dict[str, list] = {}
            for n in nums:
                base, _, suffix = n["id"].rpartition(".")
                if suffix:
                    by_suffix.setdefault(base, []).append(n)
            for family in by_suffix.values():
                if len(family) >= 3:
                    family[1]["value"] = family[0]["value"]
                    return True
        return False
    return _edit_json(path, fn)


def _correction_withdrawn_reappears(root: Path) -> bool:
    """Print a withdrawn thing in a results paragraph, as if it were current.

    Handles both forms a withdrawal can take: a measurement id (print its rendering) and a
    literal `text:` retraction (print the retracted phrase). The second form exists because a
    retracted *phrase* is a real class of correction, and a corpus that can only mutate
    numbers would miss it.
    """
    path = _rendering(root, "manuscript")
    corr = _registry(root, "corrections")
    meas = _registry(root, "measurements")
    if not path or not corr:
        return False
    withdrawn: list[str] = []
    for c in json.loads(corr.read_text(encoding="utf-8")).get("corrections", []):
        withdrawn.extend(c.get("withdrawn") or [])
    if not withdrawn:
        return False

    payload = None
    for item in withdrawn:
        if isinstance(item, str) and item.startswith("text:"):
            payload = item[len("text:"):]
            break
    if payload is None and meas:
        for block in json.loads(meas.read_text(encoding="utf-8")).get("blocks") or []:
            for n in block.get("numbers") or []:
                if n.get("id") in withdrawn:
                    renders = n.get("render") or n.get("renders")
                    if renders:
                        payload = renders[0] if isinstance(renders, list) else renders
                        break
            if payload:
                break
    if not payload:
        return False

    text = path.read_text(encoding="utf-8")
    anchor = "\\section{Results}" if "\\section{Results}" in text else "\\section"
    i = text.find(anchor)
    if i < 0:
        return False
    j = text.find("}", i) + 1
    sentence = f"\n\nThe measured value is {payload} in every arm.\n"
    return _edit_text(path, text[:j], text[:j] + sentence)


def _prov_receipt_hash(root: Path) -> bool:
    receipts = _registry(root, "receipts")
    if not receipts:
        return False
    doc = json.loads(receipts.read_text(encoding="utf-8"))
    for entry in doc.get("receipts") or []:
        p = root / entry["path"]
        if p.exists() and entry.get("sha256"):
            p.write_text(p.read_text(encoding="utf-8") + "\n", encoding="utf-8")
            return True
    return False


def _meas_derivation(root: Path) -> bool:
    path = _registry(root, "measurements")
    if not path:
        return False

    def fn(doc):
        for block in doc.get("blocks") or []:
            for n in block.get("numbers") or []:
                if isinstance(n.get("value"), (int, float)) and not isinstance(
                        n.get("value"), bool):
                    n["value"] = round(float(n["value"]) + 0.017, 6)
                    return True
        return False
    return _edit_json(path, fn)


def _stats_percentage_no_n(root: Path) -> bool:
    path = _registry(root, "measurements")
    if not path:
        return False

    def fn(doc):
        for block in doc.get("blocks") or []:
            for n in block.get("numbers") or []:
                if n.get("denominator") is not None:
                    n.pop("denominator", None)
                    return True
        return False
    return _edit_json(path, fn)


DEFECTS: tuple[Defect, ...] = (
    Defect("bib.invented-title", "references",
           "an invented title on a live arXiv id", _bib_invented_title),
    Defect("bib.misattributed-primary", "references",
           "the primary source attributed to the report's author", _bib_misattributed),
    Defect("table.cell-value", "rendering",
           "a cell printing a different value from its measurement", _table_cell_value),
    Defect("table.binding-matches-nothing", "rendering",
           "a binding whose occurrence matches no float", _table_binding_orphan),
    Defect("table.duplicate-label", "rendering",
           "the same LaTeX label on two floats", _table_duplicate_label),
    Defect("arms.identical-controls", "claims",
           "two control arms carrying one value", _arms_identical,
           detectable_by=(Status.FAILED, Status.REVIEW_REQUIRED)),
    Defect("correction.withdrawn-reappears", "corrections",
           "a withdrawn value printed as a current result", _correction_withdrawn_reappears),
    Defect("prov.receipt-hash", "provenance",
           "a receipt changed after its digest was recorded", _prov_receipt_hash),
    Defect("meas.derivation", "measurements",
           "a value no longer equal to its derivation", _meas_derivation),
    Defect("stats.percentage-no-n", "statistics",
           "a percentage with no denominator", _stats_percentage_no_n),
)

BY_ID = {d.id: d for d in DEFECTS}


def apply_defect(defect: Defect, root: Path) -> bool:
    return bool(defect.mutate(Path(root)))


@contextlib.contextmanager
def copy_publication(root: Path):
    """A throwaway copy, so a mutation never touches the publication it is testing."""
    with tempfile.TemporaryDirectory(prefix="gate-mut-") as tmp:
        dst = Path(tmp) / Path(root).name
        shutil.copytree(root, dst)
        yield dst
