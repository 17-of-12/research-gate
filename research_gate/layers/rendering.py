"""The rendering layer: a number printed in a manuscript must be the number the registry holds.

Pass 2 of the reference gate (`report-nr-001/bin/check_numbers.py`) proved that every
declared rendering appears *somewhere* in the manuscript. That is not enough: a value in the
wrong cell passed, a table cell printed ``0.10`` where the data said ``0.20`` and the prose
said ``0.20`` elsewhere, and a registry binding whose occurrence matched nothing silently
dropped nine cells from the check while the gate stayed green. This layer binds a *place* (a
table cell, a numeric token in a prose file) to a measurement, and it fails when a binding
binds nothing.

Two mechanisms
--------------
**Table cell bindings.** A LaTeX ``table`` float is extracted (the body of the first
``tabular``/``tabularx``/``longtable`` between ``\\begin{table}`` and ``\\end{table}``),
split on ``&`` and ``\\\\`` at brace depth zero, and indexed by its first cell (the *row
key*). A binding names a rendering, a label, an occurrence, a row key and a column, plus
either a measurement id (compared against the measurement's declared renderings, as numeric
tokens) or an explicit exemption with a reason.

**Prose bindings.** Every numeric token in a named file (a README, a manuscript section) must
be a rendering of a registered measurement, or an explicit exemption with a reason. An
exemption may declare ``metric``, ``scale`` and ``fmt``: then it is not merely excused, it is
verified -- a percentage in a README is bound back to the fraction in the registry, and fails
both when the README drifts and when the registry moves out from under it.

Schema (a registry named ``renderings`` in the manifest, conventionally
``data/renderings.json``)::

    {
      "tables": [
        {"rendering": "paper",              # a name in gate.json's "renderings" map,
         "label": "tab:arms",               #   or a path relative to the publication root
         "occurrence": 1,                   # 1-based among floats sharing that label
         "rows": [
           {"key": "real",
            "cells": [{"col": 2, "metric": "kernel.real"},
                      {"col": 3, "exempt": "a protocol constant, not a result"}]},
           {"key": "total", "exempt_row": "a rule row, not a result"}
         ]}
      ],
      "readme": [
        {"rendering": "readme",
         "exempt": [{"tokens": ["2026"], "why": "publication year"},
                    {"tokens": ["15.0"], "metric": "kernel.permuted",
                     "scale": 100, "fmt": "%.1f",
                     "why": "the same fraction printed as a percentage"}]}
      ]
    }

A table entry may also be flat: ``{"rendering", "label", "occurrence", "row", "col",
"metric"|"exempt"}``. Both shapes are accepted because both are natural to write by hand and
neither is ambiguous.

What this layer fails
---------------------
* a bound cell whose numeric tokens are not the measurement's declared renderings;
* a binding that matches no float (unknown label, or an ``occurrence`` past the last float) --
  a binding that silently binds nothing is how nine cells left the check;
* a binding naming a row key the table does not have, or a column the row does not have;
* a numeric cell with no binding and no exemption -- the unregistered number is the defect;
* a float in a bound file that no entry registers, and a registered label whose float count
  disagrees with its entry count;
* the same ``\\label{...}`` on two floats (LaTeX silently overwrites one);
* a numeric token in a bound prose file that is neither a registered rendering nor an
  explicit exemption;
* an exemption with an empty reason, a stale exemption (its token no longer appears, or the
  registry now says something else), or one that names an unknown measurement.

Never raises on a data defect: an unparseable table, an unreadable file and a malformed
registry are statuses, not tracebacks.

Note on the normalisation helpers below: they are the canonical definitions for the layers in
this package (``claims`` and ``corrections`` import ``normalise``/``paragraphs`` from here).
One definition of "normalised" is the point -- two layers disagreeing about what a printed
number is, is itself a defect.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from ..model import Measurement, Publication
from ..status import Result, Status

LAYER = "rendering"


# --------------------------------------------------------------------------- registries
def registry_path(publication: Publication, key: str) -> Path | None:
    """The path a manifest names for registry `key`, or None if it names none."""
    rel = (publication.manifest.get("registries") or {}).get(key)
    return (publication.root / rel) if rel else None


def rendering_path(publication: Publication, name: str) -> Path | None:
    """Resolve a binding's rendering reference: a name from the manifest's `renderings`
    map, or a path relative to the publication root."""
    named = publication.renderings()
    if name in named:
        return named[name]
    if not name:
        return None
    candidate = publication.root / name
    return candidate if candidate.exists() else None


def _read_text(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None


# --------------------------------------------------------------------------- normalisation
_UNICODE = {
    "\u2212": "-",    # minus sign
    "\u2013": "-",    # en dash (used for numeric ranges)
    "\u2014": "-",    # em dash
    "\u2192": "-",    # right arrow (markdown "and then" between numbers)
    "\u2009": " ",    # thin space
    "\u202f": " ",    # narrow no-break space
    "\u00a0": " ",    # nbsp
    "\u200b": "",     # zero-width space
}


def _normalise_block(text: str) -> str:
    """Strip the LaTeX/house-style/markdown spelling of a number so a rendered form
    matches, then collapse all whitespace (including line breaks inside a paragraph)
    to one space.

    Normalisation is not cosmetic: `0.20`, `{0.20}`, `\\textbf{0.20}` and `$0.20$` are the
    same printed number, and a gate that disagreed about that would fail on house style.
    """
    for bad, good in _UNICODE.items():
        text = text.replace(bad, good)
    text = text.replace("{,}", ",")
    text = text.replace("\\%", "%")
    text = text.replace("\\,", "")
    text = text.replace("\\;", "")
    text = text.replace("\\!", "")
    text = text.replace("\\ ", " ")
    text = text.replace("\\pm", "±")
    text = re.sub(r"\\+(textbf|emph|texttt|tw|textit|text|mbox|mathrm|textsc|textsuperscript)"
                  r"\s*\{", "", text)
    text = text.replace("$", "")
    text = text.replace("`", "")            # markdown code span
    text = text.replace("**", "")           # markdown bold
    text = text.replace("__", "")           # markdown bold/italic
    text = text.replace("~", " ")
    text = text.replace("{", "").replace("}", "")
    text = re.sub(r"(?m)^\s*%.*$", "", text)     # a LaTeX comment line is not prose
    text = re.sub(r"\s+", " ", text)
    text = re.sub(r"\s+%", "%", text)            # "85.7 %" and "85.7%" are one rendering
    return text.strip()


def normalise(text: str) -> str:
    """Normalise paragraph by paragraph: a paragraph becomes one long line, so a number
    broken across a source line still matches, while paragraph boundaries survive for the
    correction-context rule in `corrections`."""
    blocks = re.split(r"\n\s*\n", text)
    return "\n\n".join(b for b in (_normalise_block(x) for x in blocks) if b)


def paragraphs(normalised: str) -> list[str]:
    """The paragraphs of an already-normalised text. Distance matters: a correction may
    quote a withdrawn number, a results paragraph may not, and the gate must be able to
    tell those apart -- hence paragraph scope rather than a document-scope allow-list."""
    return [p for p in re.split(r"\n\s*\n", normalised) if p.strip()]


# --------------------------------------------------------------------------- numeric tokens
_TOKEN_RX = re.compile(
    r"(?<![\w.,/\-])[+-]?(?:\d+(?:,\d{3})*(?:\.\d+)?|\.\d+)(?:/\d+(?:,\d{3})*(?:\.\d+)?)?%?(?!\w)"
)


def _clean_token(tok: str) -> str:
    """Drop the spellings that are not the number: a trailing % and an explicit +.
    A leading - is kept, because a sign is part of a result."""
    if tok.endswith("%"):
        tok = tok[:-1]
    if tok.startswith("+"):
        tok = tok[1:]
    return tok


def numeric_tokens(text: str) -> list[str]:
    """The numeric tokens of a cell or a line, in order.

    A token is digits with optional thousands commas, an optional decimal point (a leading
    `.20` is allowed), an optional ``/denominator`` and an optional leading sign.
    Identifiers are not numbers: the lookbehind rejects a digit glued to a word character,
    `.`, ``,``, ``/`` or ``-``, so ``M5b-0``, ``D-026``, ``p95``, ``arXiv:2601.07372`` and
    ``NR-001`` contribute no token.
    """
    return [_clean_token(m.group(0)) for m in _TOKEN_RX.finditer(_normalise_block(text))]


def _token_value(tok: str) -> float | None:
    t = tok.replace(",", "")
    if "/" in t:
        num, _, den = t.partition("/")
        try:
            return float(num) / float(den)
        except (ValueError, ZeroDivisionError):
            return None
    try:
        return float(t)
    except ValueError:
        return None


def tokens_equal(a: str, b: str) -> bool:
    """Numeric-token equality: `0.20`, `.20` and `{0.20}` are the same printed number, so
    they compare equal. A sign is significant. A fraction is compared as its value when both
    sides are fractions."""
    va, vb = _token_value(a), _token_value(b)
    if va is not None and vb is not None and "/" not in a + b:
        return va == vb
    return a == b


def tokens_match(cell_tokens: list[str], expected: list[str]) -> bool:
    """True iff `expected` appears in `cell_tokens` in order and every token in the cell is
    accounted for by `expected`. Order catches a swapped column; coverage catches a number
    the registry does not know about."""
    it = iter(cell_tokens)
    for want in expected:
        if not any(tokens_equal(got, want) for got in it):
            return False
    return all(any(tokens_equal(got, want) for want in expected) for got in cell_tokens)


def show(value) -> str:
    """A value as the gate prints it back to a reader."""
    if isinstance(value, float):
        return f"{value:.10g}"
    if isinstance(value, list):
        return "[" + ", ".join(show(v) for v in value) + "]"
    return str(value)


def _fmt(value, fmt: str | None = None, scale: float | None = None) -> str:
    """Format a number for a prose comparison: `scale` multiplies first (100 turns a
    fraction into a percentage), `fmt` is a printf spec."""
    if isinstance(value, bool):
        value = int(value)
    if not isinstance(value, (int, float)):
        raise ValueError(f"cannot format {value!r}")
    if scale is not None:
        value = value * scale
    if fmt:
        return fmt % value
    if isinstance(value, int):
        return str(value)
    return show(value)


# --------------------------------------------------------------------------- LaTeX tables
class TableError(Exception):
    """The rendering is not parseable as a table. A FAILED result, never a traceback."""


def _consume_group(text: str, i: int) -> int:
    """`text[i]` is '{'; return the index just past its matching '}'."""
    depth = 0
    while i < len(text):
        ch = text[i]
        if ch == "\\":
            i += 2
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1
    raise TableError("unbalanced braces in a tabular")


def _tabular_body(inner: str) -> str | None:
    """The body of the first tabular environment in a float body, column spec stripped."""
    m = re.search(r"\\begin\{(tabularx|tabular|longtable)\}", inner)
    if not m:
        return None
    env = m.group(1)
    i = m.end()
    for _ in range(2 if env == "tabularx" else 1):
        while i < len(inner) and inner[i].isspace():
            i += 1
        if i < len(inner) and inner[i] == "{":
            i = _consume_group(inner, i)
    if env == "longtable":
        while i < len(inner) and inner[i].isspace():
            i += 1
        if i < len(inner) and inner[i] == "{":
            i = _consume_group(inner, i)         # the caption group
    end = inner.find("\\end{%s}" % env, i)
    if end < 0:
        return None
    return inner[i:end]


def _split_top(text: str, sep: str = "&") -> list[str]:
    """Split on `sep` at brace depth 0; `\\&` and `\\\\` are not separators."""
    cells: list[str] = []
    depth, cur, i = 0, [], 0
    while i < len(text):
        ch = text[i]
        if ch == "\\" and i + 1 < len(text):
            nxt = text[i + 1]
            if nxt == "&":
                cur.append("\\&")
            elif nxt == "\\":
                cur.append("\\\\")
            else:
                cur.append(ch + nxt)
            i += 2
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
        if ch == sep and depth == 0:
            cells.append("".join(cur))
            cur = []
            i += 1
            continue
        cur.append(ch)
        i += 1
    cells.append("".join(cur))
    return cells


def _split_rows(body: str) -> list[str]:
    rows, cur, i = [], [], 0
    while i < len(body):
        if body.startswith("\\\\", i):
            rows.append("".join(cur))
            cur = []
            i += 2
            continue
        cur.append(body[i])
        i += 1
    tail = "".join(cur)
    if tail.strip():
        rows.append(tail)
    return rows


_RULE_RX = re.compile(r"\\(toprule|midrule|bottomrule|hline|cmidrule(?:\([^)]*\))?\{[^}]*\})")
_MULTICOL_RX = re.compile(r"\\multicolumn\s*\{")


def _row_cells(raw_row: str) -> list[tuple[int, str, int]]:
    """[(col, text, span)] for one row, col 1-based, `\\multicolumn` collapsed to one cell
    carrying its span."""
    raw_row = _RULE_RX.sub(" ", raw_row)
    out: list[tuple[int, str, int]] = []
    for idx, cell in enumerate(_split_top(raw_row)):
        cell = cell.strip()
        span = 1
        m = _MULTICOL_RX.match(cell)
        if m:
            i = m.end() - 1                    # at the '{' of {n}
            j = _consume_group(cell, i)
            try:
                span = int(cell[i + 1:j - 1].strip() or 1)
            except ValueError:
                span = 1
            for step in range(2):              # the alignment spec, then the content
                while j < len(cell) and cell[j].isspace():
                    j += 1
                if j < len(cell) and cell[j] == "{":
                    k = _consume_group(cell, j)
                    if step == 1:
                        cell = cell[j + 1:k - 1].strip()
                    j = k
        out.append((idx + 1, cell, span))
    return out


def _plain(text: str) -> str:
    """Normalised text with the LaTeX escapes of identifiers resolved."""
    n = _normalise_block(text)
    for bad, good in (("\\_", "_"), ("\\%", "%"), ("\\&", "&"), ("\\#", "#"),
                      ("\\textbackslash", "\\")):
        n = n.replace(bad, good)
    return n


def row_key(text: str) -> str:
    """The registry key for a row: its first cell, normalised, LaTeX identifier escapes
    resolved (`\\_` -> `_`, `\\%` -> `%`)."""
    return re.sub(r"\s+", " ", _plain(text)).strip()


def extract_tables(tex: str) -> list[dict]:
    """Every `table` float in a rendering, in document order.

    Returns ``[{"label", "occurrence", "rows": [[(col, text, span)]]}]`` where `occurrence`
    is the 1-based index among floats sharing that label (so a duplicated label can be
    bound deliberately, and is reported as a defect by `_duplicate_labels`).
    """
    floats: list[dict] = []
    seen: dict = {}
    for m in re.finditer(r"\\begin\{table\*?\}(.*?)\\end\{table\*?\}", tex, re.S):
        inner = m.group(1)
        lab = re.search(r"\\label\{([^}]*)\}", inner)
        label = lab.group(1) if lab else None
        body = _tabular_body(inner)
        if body is None:
            raise TableError(f"table float {label or '(no label)'} has no tabular body")
        rows = []
        for raw_row in _split_rows(body):
            cells = _row_cells(raw_row)
            if not any(c[1].strip() for c in cells):
                continue                        # a rule-only line, not a row
            rows.append(cells)
        occurrence = 1 + seen.get(label, 0)
        seen[label] = occurrence
        floats.append({"label": label, "occurrence": occurrence, "rows": rows})
    return floats


# --------------------------------------------------------------------------- table bindings
def _entry_rows(entry: dict) -> list[dict]:
    """The row specs of one table entry: grouped form (`rows`) or flat form (`row`)."""
    if "rows" in entry:
        return list(entry.get("rows") or [])
    if entry.get("row") is not None:
        cell = {k: entry[k] for k in ("col", "metric", "exempt", "why", "tokens")
                if k in entry}
        return [{"key": entry["row"], "cells": [cell]}]
    return []


def _allowed_sequences(measurement: Measurement) -> list[list[str]]:
    """Every token sequence a cell may print for this measurement: one per declared
    rendering."""
    seqs = []
    for render in measurement.renders:
        toks = numeric_tokens(render)
        if toks:
            seqs.append(toks)
    return seqs


def _looks_numeric(text: str) -> bool:
    """True if the text carries a number a reader would take as a result."""
    return bool(re.search(r"\d", text or ""))


def _registry_numbers(publication) -> set[float]:
    """Every number the publication registers as a rendering. An exempted numeric cell must
    draw its numbers from this set: the exemption says "this cell is not one measurement",
    not "this cell is not evidence"."""
    out: set[float] = set()
    texts = []
    for m in publication.measurements:
        texts.extend(str(r) for r in (getattr(m, "renders", ()) or ()))
    # A frozen decision rule is numbered text, not a result, and it is registered as a
    # protocol record. Its constants (a 0.05 level, an 8-head rung) therefore count as
    # known numbers: the protocol layer is what vouches for them.
    for rec in getattr(publication, "protocol", ()) or ():
        rule = rec.get("rule") if isinstance(rec, dict) else None
        if rule:
            texts.append(str(rule))
    for text in texts:
        for tok in numeric_tokens(text):
            try:
                out.add(float(tok.replace(",", "")))
            except ValueError:
                continue
    return out


def _unknown_numbers(publication, cell_text: str) -> list[str]:
    known = _registry_numbers(publication)
    unknown = []
    for tok in numeric_tokens(cell_text or ""):
        try:
            if float(tok.replace(",", "")) not in known:
                unknown.append(tok)
        except ValueError:
            continue
    return unknown


def _numbers_are_known(publication, cell_text: str) -> bool:
    return not _unknown_numbers(publication, cell_text)


def _names_a_source(publication, reason: str, spec: dict) -> bool:
    """True if an exemption names a registered measurement id or a receipt field."""
    if spec.get("metric") or spec.get("source") or spec.get("from_receipt"):
        return True
    text = reason or ""
    if any(getattr(m, "id", None) and m.id in text for m in publication.measurements):
        return True
    # `<receipt id>:raw.foo.bar` or `receipt.raw.foo` -- a receipt field by name
    receipts = getattr(publication, "receipts", None) or []
    ids = {str(r.get("id")) for r in receipts if isinstance(r, dict) and r.get("id")}
    for rid in ids:
        if rid and (f"{rid}:raw" in text or f"{rid}.raw" in text or f"{rid}:" in text):
            return True
    return bool(re.search(r"\braw\.[A-Za-z_][\w.]*", text))


def _check_cell(publication, name: str, label: str, occurrence: int, key: str,
                header: dict, col: int, cell_text: str, spec: dict) -> Result:
    """One bound cell. VERIFIED when it prints the measurement, WAIVED for a documented
    exemption, FAILED otherwise."""
    subject = f"{name}:{label}:{key}:c{col}"
    where = (f"{name} {label!r} occurrence {occurrence} row {key!r} column {col} "
             f"(header {header.get(col, '?')!r})")
    if "exempt" in spec:
        reason = str(spec["exempt"] or "").strip()
        # An exemption is for non-results: a protocol constant, a licence name, a size. If
        # the exempted cell prints a number, the exemption is a way to publish an unbound
        # number and call it editorial, so it cannot be granted -- the escape used most
        # often in adversarial review was a self-granted cell exemption on a wrong value.
        if not reason:
            return Result(LAYER, subject, Status.FAILED,
                          f"{where}: an exemption without a reason is not an exemption; "
                          f"the cell reads {cell_text!r}")
        # An exemption on a cell that prints a number must name where the number comes from:
        # a registered measurement id, or a receipt field (`receipt:raw.a.b`). Without that,
        # the exemption is a way to publish a wrong number as editorial, which is the escape
        # an adversarial review demonstrated: a corrupted cell, rebound as "exempt", passed
        # with zero blocking findings. Naming the source is not as strong as binding it, but
        # it is checkable, and it makes silence cost a sentence that a reader can refute.
        identifiers = bool(spec.get("identifiers"))
        if _looks_numeric(cell_text) and not identifiers and not (
                _names_a_source(publication, reason, spec)
                or _numbers_are_known(publication, cell_text)):
            unknown = _unknown_numbers(publication, cell_text)
            return Result(LAYER, subject, Status.FAILED,
                          f"{where}: the exemption covers a number that appears in no "
                          f"registered measurement ({', '.join(unknown) or '?'}) and names "
                          f"no source; an exemption may cover a number only if the number "
                          f"is registered somewhere or the reason says where it comes from "
                          f"(the cell reads {cell_text!r})")
        if identifiers:
            # The weakest class of exemption, and it says so in the report: the numbers are
            # names (a layer index, a rung) rather than quantities, and no registry vouches
            # for them. Allowed because forbidding it would force an author to delete the
            # names from a table; printed because a reader has to see it.
            return Result(LAYER, subject, Status.WAIVED,
                          f"{where}: exempt (numbers are identifiers, not results) -- {reason}")
        return Result(LAYER, subject, Status.WAIVED, f"{where}: exempt -- {reason}")
    mid = spec.get("metric")
    if not mid:
        return Result(LAYER, subject, Status.UNBOUND,
                      f"{where}: the binding names neither a metric nor an exemption; "
                      f"the cell reads {cell_text!r}")
    measurement = publication.measurement(mid)
    if measurement is None:
        return Result(LAYER, subject, Status.FAILED,
                      f"{where}: metric {mid!r} does not exist in the measurement registry")
    seqs = _allowed_sequences(measurement)
    if not seqs:
        return Result(LAYER, subject, Status.FAILED,
                      f"{where}: {mid} declares no rendering, so the cell {cell_text!r} "
                      f"cannot be bound to it (value {show(measurement.value)})")
    cell_tokens = numeric_tokens(cell_text)
    if any(tokens_match(cell_tokens, seq) for seq in seqs):
        return Result(LAYER, subject, Status.VERIFIED,
                      f"{where}: {cell_text!r} is {mid} = {show(measurement.value)}")
    expected = " | ".join(" ".join(s) for s in seqs)
    printed = " ".join(cell_tokens) or "no numeric token"
    return Result(LAYER, subject, Status.FAILED,
                  f"{where}: the cell prints {cell_text!r} ({printed}), but {mid} = "
                  f"{show(measurement.value)} renders {expected!r} "
                  f"(declared renderings {measurement.renders!r})")


def _merge_entries(entries: list[dict]) -> list[dict]:
    """Merge flat cell bindings that share a label and occurrence into one row list.

    A hand-written registry is sometimes flat (one entry per cell, naming its own row and
    column) and sometimes grouped (one entry per float, with `rows` and `cells`). Both are
    unambiguous; both must bind the same way, so the flat form is merged before checking.
    """
    groups: dict[tuple, dict] = {}
    order: list[tuple] = []
    for entry in entries:
        label = entry.get("label") or ""
        try:
            occurrence = int(entry.get("occurrence", 1))
        except (TypeError, ValueError):
            occurrence = entry.get("occurrence")
        key = (label, occurrence)
        if key not in groups:
            groups[key] = {"label": label, "occurrence": occurrence, "rows": []}
            order.append(key)
        group = groups[key]
        for row in _entry_rows(entry):
            same = next((r for r in group["rows"]
                         if row_key(str(r.get("key", ""))) == row_key(str(row.get("key", "")))),
                        None)
            if same is None:
                group["rows"].append(dict(row, cells=list(row.get("cells") or [])))
            else:
                same["cells"].extend(row.get("cells") or [])
    return [groups[k] for k in order]


def _check_table_entry(publication, name: str, entry: dict, floats: list[dict]) -> list[Result]:
    """One merged table binding: a label, an occurrence and a list of row specs."""
    label = entry.get("label") or ""
    try:
        occurrence = int(entry.get("occurrence", 1))
    except (TypeError, ValueError):
        return [Result(LAYER, f"{name}:{label}", Status.FAILED,
                       f"{name}: occurrence {entry.get('occurrence')!r} is not an integer")]
    found = [f for f in floats if f["label"] == label]
    spec_rows = _entry_rows(entry)
    if occurrence < 1 or len(found) < occurrence:
        # A binding that binds nothing must fail. Otherwise a stale occurrence silently
        # drops its cells from the check and the gate stays green over less of the table.
        return [Result(LAYER, f"{name}:{label}#{occurrence}", Status.FAILED,
                       f"{name}: the registry entry for {label!r} occurrence {occurrence} "
                       f"matches no float; the rendering has {len(found)} float(s) with that "
                       f"label, so {len(spec_rows)} row binding(s) would go unchecked")]
    float_ = found[occurrence - 1]
    name_occ = f"{label}#{occurrence}" if occurrence > 1 else label
    subject_base = f"{name}:{name_occ}"
    results: list[Result] = []

    header = {c[0]: _plain(c[1]) for c in float_["rows"][0]} if float_["rows"] else {}
    rows_by_key: dict[str, list] = {}
    for cells in float_["rows"][1:]:            # row 0 is the column header
        rows_by_key.setdefault(row_key(cells[0][1]), []).append(cells)

    seen_keys: set[str] = set()
    bound: dict[str, set[int]] = {}
    for spec_row in spec_rows:
        key = row_key(str(spec_row.get("key", "")))
        if key in seen_keys:
            results.append(Result(LAYER, f"{subject_base}:{key}", Status.FAILED,
                                  f"{name}: duplicate registry row key {key!r} for {label!r}"))
        seen_keys.add(key)
        bound.setdefault(key, set())
        if key not in rows_by_key:
            results.append(Result(LAYER, f"{subject_base}:{key}", Status.FAILED,
                                  f"{name}: row key {key!r} is registered for {label!r} but "
                                  f"the table has no such row (it has "
                                  f"{sorted(rows_by_key)[:8]})"))
            continue
        if not rows_by_key[key]:
            results.append(Result(LAYER, f"{subject_base}:{key}", Status.FAILED,
                                  f"{name}: row key {key!r} is bound more often than {label!r} "
                                  f"has rows with that key"))
            continue
        spec_cells = rows_by_key[key].pop(0)
        colmap = {c[0]: c for c in spec_cells}
        if spec_row.get("exempt_row"):
            reason = str(spec_row["exempt_row"]).strip()
            results.append(Result(LAYER, f"{subject_base}:{key}",
                                  Status.WAIVED if reason else Status.FAILED,
                                  f"{name} {label!r} row {key!r}: "
                                  + (f"exempt row -- {reason}" if reason else
                                     "an exempt row without a reason")))
            bound[key].update(colmap)
            continue
        for spec in spec_row.get("cells") or []:
            if not isinstance(spec, dict):
                results.append(Result(LAYER, f"{subject_base}:{key}", Status.FAILED,
                                      f"{name}: a cell binding for row {key!r} is not an "
                                      f"object: {spec!r}"))
                continue
            try:
                col = int(spec.get("col"))
            except (TypeError, ValueError):
                results.append(Result(LAYER, f"{subject_base}:{key}", Status.FAILED,
                                      f"{name} {label!r} row {key!r}: column "
                                      f"{spec.get('col')!r} is not an integer"))
                continue
            bound[key].add(col)
            if col not in colmap:
                results.append(Result(LAYER, f"{subject_base}:{key}:c{col}", Status.FAILED,
                                      f"{name} {label!r} row {key!r} has no column {col} "
                                      f"(it has {sorted(colmap)})"))
                continue
            results.append(_check_cell(publication, name, name_occ, occurrence, key, header,
                                       col, colmap[col][1], spec))
        # a numeric cell with no binding is a number no check would ever look at. This has to
        # happen per row, because a bound row's cells are consumed above.
        for col, cell, span in spec_cells:
            if col == 1 and span == 1:
                continue                            # the row key, matched as a key
            if any(c in bound[key] for c in range(col, col + max(span, 1))):
                continue
            if numeric_tokens(cell):
                results.append(Result(
                    LAYER, f"{subject_base}:{key}:c{col}", Status.FAILED,
                    f"{name} {name_occ} row {key!r} column {col} "
                    f"(header {header.get(col, '?')!r}) prints "
                    f"{_normalise_block(cell)[:70]!r} but has no binding and no "
                    f"exemption; an unregistered number is a number nothing checked"))

    # rows the registry does not bind at all: every cell in them is unchecked
    for key, rows in rows_by_key.items():
        for spec_cells in rows:
            for col, cell, span in spec_cells:
                if col == 1 and span == 1:
                    continue
                if numeric_tokens(cell):
                    results.append(Result(
                        LAYER, f"{subject_base}:{key}:c{col}", Status.FAILED,
                        f"{name} {name_occ} row {key!r} column {col} "
                        f"(header {header.get(col, '?')!r}) prints "
                        f"{_normalise_block(cell)[:70]!r} but has no binding and no "
                        f"exemption; an unregistered number is a number nothing checked"))
        if rows:
            results.append(Result(LAYER, f"{subject_base}:{key}", Status.FAILED,
                                  f"{name}: the table {name_occ} has a row {key!r} that the "
                                  f"registry does not bind"))
    return results


def _duplicate_labels(name: str, floats: list[dict], tex: str | None = None) -> list[Result]:
    """Every label in the document must be defined once.

    Counting per float is not enough: a duplicated label inside one float (a copy-pasted
    body) and a label shared by two floats are both LaTeX errors, and the second was a real
    defect in the publication this package was extracted from. When the raw source is
    available, count every ``\\label{...}`` occurrence in it.
    """
    counts: dict[str, int] = {}
    if tex is not None:
        for m in re.finditer(r"\\label\{([^}]*)\}", tex):
            counts[m.group(1)] = counts.get(m.group(1), 0) + 1
    else:
        for f in floats:
            if f["label"]:
                counts[f["label"]] = counts.get(f["label"], 0) + 1
    return [Result(LAYER, f"{name}:{label}", Status.FAILED,
                   f"{name}: the label {label!r} is defined {n}x; LaTeX silently keeps one "
                   f"and every reference to the others points at the wrong float")
            for label, n in sorted(counts.items()) if n > 1]


# --------------------------------------------------------------------------- prose bindings
_PROSE_STRIP = (
    (re.compile(r"```.*?```", re.S), " "),
    (re.compile(r"`[^`\n]*`"), " "),
    (re.compile(r"\]\([^)]*\)"), "] "),
    (re.compile(r"https?://\S+"), " "),
    (re.compile(r"<!--.*?-->", re.S), " "),
)


def _prose(text: str) -> str:
    """Strip the parts of a file where digits are identifiers rather than prose: fenced
    code, inline code spans, markdown link targets, bare URLs, HTML comments."""
    for rx, repl in _PROSE_STRIP:
        text = rx.sub(repl, text)
    return text


def _registered_tokens(publication: Publication) -> set[str]:
    """Every token a bound prose file may print without an exemption: the tokens of all
    declared renderings, plus integer values. A re-spelling (a fraction printed as a
    percentage) is not admitted by a blanket rule -- it is an explicit exemption that names
    its metric, so it can be verified rather than merely excused."""
    allowed = set()
    for m in publication.measurements:
        for render in m.renders:
            allowed.update(numeric_tokens(render))
        for value in (m.value if isinstance(m.value, list) else [m.value]):
            if isinstance(value, bool):
                continue
            if isinstance(value, int):
                allowed.add(str(value))
    return allowed


def _exemptions(publication, name: str, entries) -> tuple[dict, list[Result]]:
    """Resolve exemption entries to {token: (reason, expected_or_None)} plus the failures
    they themselves carry (empty reason, unknown metric, drifted declaration)."""
    table: dict[str, tuple[str, str | None]] = {}
    results: list[Result] = []
    if isinstance(entries, dict):                 # a single exemption written as an object
        entries = [entries]
    for entry in entries or []:
        if not isinstance(entry, dict):
            results.append(Result(LAYER, f"{name}:exempt", Status.FAILED,
                                  f"{name}: an exemption entry is not an object: {entry!r}"))
            continue
        reason = str(entry.get("why") or entry.get("reason") or "").strip()
        tokens = [str(t) for t in (entry.get("tokens") or [])]
        if not tokens:
            results.append(Result(LAYER, f"{name}:exempt", Status.FAILED,
                                  f"{name}: an exemption declares no token to exempt"))
            continue
        if not reason:
            results.append(Result(LAYER, f"{name}:{','.join(tokens)}", Status.FAILED,
                                  f"{name}: the exemption {tokens} has no reason; a waiver "
                                  f"is printed, so it must say what it waives"))
            continue
        expected = None
        mid = entry.get("metric")
        if mid:
            measurement = publication.measurement(mid)
            if measurement is None:
                results.append(Result(LAYER, f"{name}:{','.join(tokens)}", Status.FAILED,
                                      f"{name}: the exemption {tokens} names metric {mid!r}, "
                                      f"which does not exist"))
                continue
            try:
                expected = _fmt(measurement.value, entry.get("fmt"), entry.get("scale"))
            except (TypeError, ValueError) as exc:
                results.append(Result(LAYER, f"{name}:{','.join(tokens)}", Status.FAILED,
                                      f"{name}: the exemption {tokens} cannot be formatted "
                                      f"from {mid}: {exc}"))
                continue
            if [expected] != tokens:
                results.append(Result(
                    LAYER, f"{name}:{','.join(tokens)}", Status.FAILED,
                    f"{name}: the exemption {tokens} is stale -- {mid} = "
                    f"{show(measurement.value)} now renders {expected!r} with fmt="
                    f"{entry.get('fmt')!r} scale={entry.get('scale')!r}; the file must say "
                    f"that, or the exemption must be withdrawn"))
                continue
        for tok in tokens:
            table[tok] = (reason, expected)
    return table, results


def _check_prose_entry(publication, entry: dict) -> list[Result]:
    name = entry.get("rendering") or entry.get("file") or ""
    results: list[Result] = []
    path = rendering_path(publication, name)
    if path is None:
        return [Result(LAYER, f"{name}:", Status.FAILED,
                       f"the prose binding names {name!r}, which is neither a rendering in "
                       f"gate.json (it names {sorted(publication.renderings())}) nor a file "
                       f"in the publication")]
    text = _read_text(path)
    if text is None:
        return [Result(LAYER, name, Status.UNAVAILABLE,
                       f"{path} could not be read; the numbers it quotes were not checked")]
    exempt, results = _exemptions(publication, name, entry.get("exempt"))
    allowed = _registered_tokens(publication)
    prose = _normalise_block(normalise(_prose(text)))
    seen: set[str] = set()
    for m in _TOKEN_RX.finditer(prose):
        tok = _clean_token(m.group(0))
        if tok in seen:
            continue                # one result per distinct number, so coverage is honest
        seen.add(tok)
        lo, hi = max(0, m.start() - 45), min(len(prose), m.end() + 45)
        context = prose[lo:hi].strip()
        if tok in allowed:
            results.append(Result(LAYER, f"{name}:{tok}", Status.VERIFIED,
                                  f"{name}: {tok!r} is a registered rendering "
                                  f"(...{context}...)"))
        elif tok in exempt:
            reason, expected = exempt[tok]
            if expected is not None:
                results.append(Result(LAYER, f"{name}:{tok}", Status.VERIFIED,
                                      f"{name}: {tok!r} is a re-spelling verified against "
                                      f"its measurement (expected {expected!r}) -- {reason}"))
            else:
                results.append(Result(LAYER, f"{name}:{tok}", Status.WAIVED,
                                      f"{name}: exempt -- {reason} (...{context}...)"))
        else:
            results.append(Result(LAYER, f"{name}:{tok}", Status.FAILED,
                                  f"{name}: the unregistered number {tok!r} appears in a bound "
                                  f"file (...{context}...); it is neither a declared rendering "
                                  f"of a measurement nor an exemption"))
    # a stale exemption is an unverified claim: it guards a number that is no longer there
    for tok, (reason, expected) in exempt.items():
        if tok not in seen:
            results.append(Result(LAYER, f"{name}:{tok}", Status.FAILED,
                                  f"{name}: the exemption for {tok!r} is stale -- that number "
                                  f"no longer appears in the file, so the exemption now guards "
                                  f"nothing (reason on file: {reason!r})"))
    return results


# --------------------------------------------------------------------------- layer entry point
def check(publication: Publication) -> list[Result]:
    """Bind every registered table cell and prose number to its measurement."""
    results: list[Result] = []
    reg = registry_path(publication, "renderings")
    if reg is None or not reg.exists():
        return [Result(LAYER, "renderings", Status.UNAVAILABLE,
                       "the manifest names no renderings registry; no cell or prose binding "
                       "is registered, so the layer checked nothing")]
    try:
        doc = json.loads(reg.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return [Result(LAYER, "renderings", Status.UNAVAILABLE,
                       f"{reg} could not be read ({exc}); no binding was checked")]
    if not isinstance(doc, dict):
        return [Result(LAYER, "renderings", Status.UNAVAILABLE,
                       f"{reg} is not an object; no binding was checked")]

    tables = doc.get("tables") or []
    readme = doc.get("readme") or doc.get("prose") or []
    if isinstance(readme, dict):
        readme = [readme]
    elif not isinstance(readme, list):
        results.append(Result(LAYER, "readme", Status.FAILED,
                              f"{reg}: the prose bindings are not a list: {readme!r}"))
        readme = []
    if not isinstance(tables, list):
        results.append(Result(LAYER, "tables", Status.FAILED,
                              f"{reg}: the table bindings are not a list: {tables!r}"))
        tables = []
    if not tables and not readme:
        return [Result(LAYER, "renderings", Status.UNAVAILABLE,
                       f"{reg} registers no table or prose binding; the layer checked "
                       f"nothing")]

    # extract each rendering's floats once: they feed both the label-multiplicity check and
    # the cell bindings
    floats: dict[str, list[dict]] = {}
    unparseable: set[str] = set()
    for name, path in sorted(publication.renderings().items()):
        text = _read_text(path)
        if text is None:
            continue
        if "\\begin{table}" not in text and "\\begin{table*}" not in text:
            continue
        try:
            floats[name] = extract_tables(text)
        except TableError as exc:
            unparseable.add(name)
            results.append(Result(LAYER, name, Status.FAILED, f"{path}: {exc}"))
    for name, found in floats.items():
        source = (publication.renderings().get(name).read_text(encoding="utf-8")
                  if name in publication.renderings() else None)
        results.extend(_duplicate_labels(name, found, source))

    by_rendering: dict[str, list[dict]] = {}
    for entry in tables:
        if not isinstance(entry, dict):
            results.append(Result(LAYER, "tables", Status.FAILED,
                                  f"a table binding is not an object: {entry!r}"))
            continue
        name = entry.get("rendering") or entry.get("file") or ""
        by_rendering.setdefault(name, []).append(entry)
        if not entry.get("label"):
            results.append(Result(LAYER, f"{name}:", Status.FAILED,
                                  f"a table binding in {name!r} names no label"))

    # A rendering the manifest names but no binding touches is unaccounted, not exempt. The
    # checks above run per *binding*, so a file with no binding carried unlimited
    # unregistered numbers while the release layer pinned its hash -- "declared" read as
    # "checked" in the report, which is the conflation this tool exists to refuse.
    bound_files = set(by_rendering) | {r.get("rendering") or r.get("file") or ""
                                       for r in readme if isinstance(r, dict)}
    for name in sorted(publication.renderings()):
        if name in bound_files:
            continue
        text = _read_text(publication.renderings()[name])
        count = len(numeric_tokens(text or ""))
        results.append(Result(LAYER, name, Status.UNAVAILABLE,
                              f"{name} is declared as a rendering but no binding covers it; "
                              f"its {count} numeric token(s) were not checked against any "
                              f"measurement, and a declared file is not a verified one"))

    for name, entries in sorted(by_rendering.items()):
        path = rendering_path(publication, name)
        if path is None:
            results.append(Result(LAYER, f"{name}:", Status.FAILED,
                                  f"a table binding names {name!r}, which is neither a "
                                  f"rendering in gate.json (it names "
                                  f"{sorted(publication.renderings())}) nor a file in the "
                                  f"publication"))
            continue
        text = _read_text(path)
        if text is None:
            results.append(Result(LAYER, name, Status.UNAVAILABLE,
                                  f"{path} could not be read; its table cells were not "
                                  f"checked"))
            continue
        if name in unparseable:
            continue                        # already reported once, above
        found = floats.get(name)
        if found is None:
            try:
                found = extract_tables(text)
            except TableError as exc:
                results.append(Result(LAYER, name, Status.FAILED, f"{path}: {exc}"))
                continue
            floats[name] = found
        # every float in a bound file must be registered, and in the same multiplicity.
        # Flat cell bindings are merged first: each names one cell, so several of them may
        # cover a single float.
        groups = _merge_entries(entries)
        wanted: dict[str, set] = {}
        for group in groups:
            if group["label"]:
                wanted.setdefault(group["label"], set()).add(group["occurrence"])
        have: dict[str, int] = {}
        for f in found:
            if not f["label"]:
                results.append(Result(LAYER, f"{name}:#unlabelled", Status.FAILED,
                                      f"{name}: a table float carries no \\label{{...}}, so "
                                      f"none of its numeric cells can be bound"))
                continue
            have[f["label"]] = have.get(f["label"], 0) + 1
        for label, n_have in sorted(have.items()):
            n_entry = len(wanted.get(label, ()))
            if not n_entry:
                results.append(Result(LAYER, f"{name}:{label}", Status.FAILED,
                                      f"{name}: the table float {label!r} is registered by no "
                                      f"binding, so all {n_have} of its numeric cells are "
                                      f"unchecked"))
            elif n_entry != n_have:
                results.append(Result(LAYER, f"{name}:{label}", Status.FAILED,
                                      f"{name}: {label!r} appears in {n_have} float(s) but the "
                                      f"registry has {n_entry} entry(ies) for it"))
        for group in groups:
            results.extend(_check_table_entry(publication, name, group, found))

    for entry in readme:
        if not isinstance(entry, dict):
            results.append(Result(LAYER, "readme", Status.FAILED,
                                  f"a prose binding is not an object: {entry!r}"))
            continue
        results.extend(_check_prose_entry(publication, entry))
    return results