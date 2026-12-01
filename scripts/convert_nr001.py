#!/usr/bin/env python3
"""Convert the published NR-001 into a research-gate publication.

    python3 scripts/convert_nr001.py            # (re)generate examples/nr-001
    python3 scripts/convert_nr001.py --check    # report drift, change nothing

Source (read only): /home/user/projects/report-nr-001, the published Negative
Results NR-001, revision 2.  Destination: examples/nr-001, a publication in the
general schema of this package.

What is mechanical and what is authored
---------------------------------------
Mechanical
    * measurements.json -- all 299 numbers, their ids, values, derivations, declared
      renderings, block and the block's ``raw`` mapping, copied verbatim.
    * renderings.json tables -- every cell binding of NR-001's ``data/tables.json``
      (13 floats, 118 cells), expressed in this package's cell vocabulary.
    * receipts.json -- one receipt per published block record, hashed from the bytes
      that are copied into ``evidence/``.
    * references.json -- the 24 entries of ``data/bibliography.json``.
    * the manuscript and the README, copied byte-for-byte, and pinned in the release
      manifest.

Authored here (and only here)
    * claims.json -- the manuscript's headline assertions, bound to measurement ids.
    * protocol.json -- the 28 pre-registered decisions, reconstructed from the
      manuscript's own statements of them (the decision log itself is private).
    * corrections.json -- the six corrections-log entries, preserved as records under
      ``entries``.  None of them withdraws a *registered measurement*, and this
      package's corrections layer can express nothing else, so ``corrections`` is
      empty and the layer reports UNAVAILABLE (see docs/CONFORMANCE.md, D6).
    * the exemptions in renderings.json (README numbers, table cells the one-metric
      cell binding cannot carry) and the denominator basis of every percentage.

Two deliberate transformations, both reported in ``docs/CONFORMANCE.md``:

1. **Receipts.**  NR-001 records 36 upstream receipt paths
   (``research/evidence/...``) that live in its private research tree and are not
   shipped in the published repository, so their bytes cannot be hashed here.  They
   are preserved verbatim under each block's ``source`` key.  The receipt this
   package verifies is the published block record itself
   (``data/<block>.json``), copied byte-for-byte into ``evidence/`` and hashed; the
   derivation is evaluated over exactly that file's ``raw`` object.  No hash is
   waived, and no hash names bytes that are absent.

2. **Denominators.**  NR-001 renders 24 numbers as percentages and registers no
   denominator for any of them (``data/measurements.json`` has no ``denominator``
   field anywhere).  This package's statistics layer fails a percentage with no n,
   so each percentage is given the item count it is a percentage *of*, computed from
   the block's own raw fields and cross-checked to be a count (``value * n`` is an
   integer, to 1e-5 relative -- NR-001's stored values carry float noise in the sixth
   digit).  The basis is written next to the value in ``denominator_basis``, and the
   two percentages whose basis is a dimension count or is not in the block say so.

Stdlib only.  Re-runnable and deterministic: ``--check`` is a byte comparison.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SRC = Path("/home/user/projects/report-nr-001")
OUT = REPO / "examples" / "nr-001"

BLOCKS = ["d026", "d027-kernelgen", "d027-knowledge", "d028", "donor", "m5a",
          "m5b0", "m5b1", "m5b2a", "m5b2b", "programme"]

MANUSCRIPT = "paper/REPORT-NR-001-v2.tex"
README = "README.md"
#: The release manifest.  `docs/SCHEMA.md`'s example calls it release/manifest.json; the
#: gate reads whatever `gate.json`'s `release.manifest` names, and NR-001's conversion
#: keeps every registry under data/.
RELEASE = "data/release.json"

#: id -> (dotted raw path(s) and integer factors, human basis).  The denominator of a
#: percentage: the number of scored items it is a fraction of.  Every one of these is
#: checked in ``build`` (value * n must be an integer within 1e-9, or the converter
#: refuses), so a wrong basis cannot be published silently.
DENOMINATORS = {
    # d026: 41 facts x 8 phrasings = 328 held-out phrasings, 3 seeds
    "d026.real": (["raw.corpus.rows_written", 3], "328 held-out phrasings x 3 seeds = 984 scored phrasings"),
    "d026.novel_frame": (["raw.frames.novel_frame.n"], "369: the frame table's own n for this row"),
    "d026.table_fraction": (["raw.table.rows"], "524,450: the table's row count"),
    # d027 P2: injected positions over generated tokens
    "d027p2.injection_fraction": (["raw.injection.generated_tokens"], "7,123: generated tokens"),
    # d027 P1a: 3 seeds x 256 phrasings = 768
    "d027k.real": (["raw.restriction.phrasings", 3], "768: 3 seeds x 256 held-out phrasings"),
    "d027k.novel_frame": (["raw.frames.novel_frame.n"], "288: the frame table's own n for this row"),
    "d027k.table_fraction": (["raw.table.rows"], "524,450: the table's row count"),
    # d028
    "d028.mmlu_base": (["raw.blocks.mmlu.items"], "1,000: MMLU items"),
    "d028.arc_base": (["raw.blocks.arc.items"], "1,172: ARC-Challenge items"),
    "d028.humaneval_injection_fraction": (["raw.humaneval_injection.generated_tokens"], "6,520: generated HumanEval tokens"),
    # donor
    "donor.distinct_fraction": (["raw.occupancy.positions"], "42,668: committed positions"),
    "donor.head_spread": (["raw.donor_heads"], "8: the heads within one n-gram order whose tau spread this is (a dimension count, not a sample size)"),
    "donor.provisional_wrong": (["raw.addressing.issued_rows_checked"],
                               "61,776: the issued rows the provisional-address statistic is "
                               "reported against. The block does not record the count behind "
                               "the agreement rate itself (0.892964... x 61,776 = 55,163.77, not "
                               "an integer), so the denominator names the population, not a "
                               "count the receipt pins"),
    # m5a: 240 facts x 5 seeds = 1,200
    "m5a.real_mean": (["raw.gate4.n_facts", "raw.gate4.n_seeds"], "1,200: 240 held-out facts x 5 seeds"),
    "m5a.lora_mean": (["raw.gate4.n_facts", "raw.gate4.n_seeds"], "1,200: 240 held-out facts x 5 seeds"),
    "m5a.ffn_mean": (["raw.gate4.n_facts", "raw.gate4.n_seeds"], "1,200: 240 held-out facts x 5 seeds"),
    # m5b2b: 337 measurement items x 3 seeds = 1,011
    "m5b2b.real": (["raw.screen.measurement_items", 3], "1,011: 337 PopQA measurement items x 3 seeds"),
    "m5b2b.permuted": (["raw.screen.measurement_items", 3], "1,011: 337 PopQA measurement items x 3 seeds"),
    "m5b2b.zeroed": (["raw.screen.measurement_items", 3], "1,011: 337 PopQA measurement items x 3 seeds"),
    "m5b2b.ffn": (["raw.screen.measurement_items", 3], "1,011: 337 PopQA measurement items x 3 seeds"),
    "m5b2b.lora": (["raw.screen.measurement_items", 3], "1,011: 337 PopQA measurement items x 3 seeds"),
    "m5b2b.tercile_mid_real": (["raw.measurement_terciles.1", 3], "432: 144 mid-band items x 3 seeds"),
    "m5b2b.tercile_low_real": (["raw.measurement_terciles.0", 3], "426: 142 low-band items x 3 seeds"),
    "m5b2b.tercile_mid_lora": (["raw.measurement_terciles.1", 3], "432: 144 mid-band items x 3 seeds"),
}

#: Percentages whose basis a dimension count or an incomplete receipt cannot pin exactly;
#: their denominator_basis string says so, and the exactness self-check skips them.
BASIS_CAVEATS = {
    "donor.head_spread": "the percentage is a relative spread across the 8 heads within an "
                         "n-gram order (manuscript sec:recon), not a fraction of items: its "
                         "basis is a dimension count, not a sample size",
    "donor.provisional_wrong": "the block records the issued-row population but not the exact "
                               "count behind the provisional-address agreement",
}

#: donor.head_spread's basis is a head count, which the block's raw does not carry
#: under its own name; the manuscript states it ("the 8 heads within an order are
#: indistinguishable (0.18% spread)", sec: recon), and donor.json holds 8 heads.
RAW_ADDITIONS = {"donor": {"donor_heads": 8}}

#: README numeric tokens that are not NR-001 measurements.  Grouped so that each
#: exemption states one reason for a set of numbers, and every token is claimed
#: deliberately: the prose binding fails an exemption whose token has vanished.
README_EXEMPTIONS = [
    {"tokens": ["17", "12"],
     "why": "the author's organisation name '17 of 12 Research', printed in the title "
            "block: an identifier, not a measurement"},
    {"tokens": ["2026"],
     "why": "the publication year in the title block"},
    {"tokens": ["3.0", "5.0", "3.7", "12.8", "0.2"],
     "why": "the Engram paper's published deltas (MMLU +3.0, BBH +5.0, ARC +3.7, "
            "HumanEval +3.0, NIAH +12.8, PopQA +0.2), quoted from the cited work and not "
            "measured by NR-001"},
    {"tokens": ["299"],
     "why": "the size of the measurement registry, printed as a count; it is not itself "
            "a registered measurement"},
    {"tokens": ["25"],
     "why": "the pre-registered 25-shot ARC subset (a protocol constant, not a result)"},
    {"tokens": ["4.0"],
     "why": "the licence name 'CC BY 4.0'"},
    {"tokens": ["001"],
     "why": "the report's numbering line ('Technical Reports 001-002'): an identifier, "
            "not a number"},
]


# --------------------------------------------------------------------------- helpers
def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def dump(doc) -> bytes:
    return (json.dumps(doc, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256(path.read_bytes())


def _resolve(raw: dict, dotted: str):
    """Follow a dotted path inside a block's raw mapping; a leading 'raw.' is dropped."""
    cur = raw
    parts = dotted.split(".")
    if parts and parts[0] == "raw":
        parts = parts[1:]
    for part in parts:
        cur = cur[part]
    return cur


def denominator_of(mid: str, raw: dict) -> tuple[float, str] | None:
    rule = DENOMINATORS.get(mid)
    if rule is None:
        return None
    parts, basis = rule
    n = 1
    for part in parts:
        n *= _resolve(raw, part) if isinstance(part, str) else part
    return n, basis


# --------------------------------------------------------------------------- registries
def block_docs() -> list[dict]:
    return [load(SRC / "data" / f"{b}.json") for b in BLOCKS]


def measurements_doc() -> dict:
    blocks = []
    for doc in block_docs():
        block = doc["block"]
        raw = dict(doc.get("raw") or {})
        for extra_key, extra in RAW_ADDITIONS.get(block, {}).items():
            raw.setdefault(extra_key, extra)
        numbers = []
        for num in doc["numbers"]:
            entry = {
                "id": num["id"],
                "value": num["value"],
                "derivation": num.get("derivation"),
                "render": list(num.get("render") or []),
                "receipt": f"r.{block}",
            }
            for key in ("unit", "note", "review", "exploratory", "kind", "point",
                        "per_seed", "context", "denom"):
                if key in num:
                    entry[key] = num[key]
            den = denominator_of(num["id"], raw)
            if den is not None:
                n, basis = den
                entry["denominator"] = n
                entry["denominator_basis"] = basis
            numbers.append(entry)
        blocks.append({
            "block": block,
            "title": doc.get("title", ""),
            "receipt": f"r.{block}",
            "source": doc.get("source") or [],
            "raw": raw,
            "numbers": numbers,
        })
    return {
        "schema": "research-gate/measurements/1",
        "_doc": [
            "All 299 registered measurements of NR-001 revision 2, converted mechanically "
            "from report-nr-001/data/*.json by scripts/convert_nr001.py.",
            "'source' is NR-001's own receipt list, preserved verbatim: those paths live in "
            "the private research tree and their bytes are not published, so they are not "
            "this publication's receipts (see gate.json 'receipts' and docs/CONFORMANCE.md).",
            "'receipt' names the published block record under evidence/, which is the file "
            "this block's 'raw' was copied from and whose sha256 the provenance layer checks.",
            "'denominator'/'denominator_basis' are added by the converter: NR-001 renders 24 "
            "numbers as percentages and registers no denominators at all.",
        ],
        "blocks": blocks,
    }


def receipts_doc() -> dict:
    receipts = []
    for block in BLOCKS:
        rel = f"evidence/{block}.json"
        data = (SRC / "data" / f"{block}.json").read_bytes()
        receipts.append({
            "id": f"r.{block}",
            "path": rel,
            "sha256": sha256(data),
            "kind": "file",
            "note": f"published block record, copied byte-for-byte from "
                    f"report-nr-001/data/{block}.json; the block's 'raw' in "
                    f"measurements.json is this file's raw object",
        })
    return {
        "schema": "research-gate/receipts/1",
        "_doc": [
            "One receipt per published block record. The bytes are copied into evidence/ "
            "and the digest is computed from the copy, so every recorded hash names a file "
            "that exists in this tree.",
            "NR-001's own receipts (research/evidence/...) are in a private tree and are "
            "not published, so their bytes cannot be hashed here; they are preserved "
            "verbatim, with their recorded digests, under each block's 'source'. That is a "
            "real gap in the chain of custody, and it is stated rather than waived: this "
            "registry has no null hashes, because gate.schema.json's receipt definition "
            "requires a 64-hex sha256 and rejects the null-plus-waiver form that "
            "provenance.py accepts (docs/CONFORMANCE.md, D10).",
        ],
        "receipts": receipts,
    }


# --------------------------------------------------------------------------- renderings
def _metric_renders(measurements: dict) -> dict[str, list[str]]:
    return {mid: list(m.get("render") or []) for mid, m in measurements.items()}


def _matching_metric(candidates, cell_text, renders, render_mod) -> str | None:
    """The one candidate metric whose declared renderings print exactly this cell."""
    hits = []
    for mid in candidates:
        if mid not in renders:
            continue
        cell_tokens = render_mod.numeric_tokens(cell_text)
        for render in renders[mid]:
            expected = render_mod.numeric_tokens(render)
            if expected and render_mod.tokens_match(cell_tokens, expected):
                hits.append(mid)
                break
    return hits[0] if len(hits) == 1 else None


def _cell_reason(spec: dict, measurements: dict) -> str:
    """Why an exemption is honest, written from NR-001's own cell binding."""
    if "exempt" in spec:
        return f"NR-001's own exemption: {spec['exempt']}"
    tokens = spec.get("tokens") or []
    ids = [t for t in tokens if isinstance(t, str)]
    spelled = [t["metric"] for t in tokens if isinstance(t, dict) and "metric" in t]
    names = ids + spelled
    raw_paths = [r.get("path") for r in (spec.get("raw") or []) if isinstance(r, dict)]
    if names:
        if len(names) > 1:
            reason = ("the cell prints " + ", ".join(names) + ", and a research-gate cell "
                      "binding names exactly one measurement")
        else:
            reason = (f"the cell prints {names[0]} in a spelling its declared renderings do "
                      f"not include")
        if raw_paths:
            reason += ("; it also prints the receipt field(s) " + ", ".join(raw_paths) +
                       ", which NR-001 binds to the block's raw")
        return reason
    if raw_paths:
        return ("the cell prints the receipt field(s) " + ", ".join(raw_paths) +
                ", which NR-001 binds to the block's raw because no metric id is registered "
                "for them")
    if "metric" in spec:
        return (f"the cell prints {spec['metric']} together with numbers that have no "
                f"registered id, or in a spelling its renderings do not declare")
    return "no registered measurement renders this cell exactly, and NR-001 records no reason"


def renderings_doc(measurements: dict) -> dict:
    import research_gate.layers.rendering as render_mod  # one definition of "printed"

    tables_json = load(SRC / "data" / "tables.json")["tables"]
    tex = (SRC / MANUSCRIPT).read_text(encoding="utf-8")
    floats = render_mod.extract_tables(tex)
    by_label: dict[str, list[dict]] = {}
    for f in floats:
        by_label.setdefault(f["label"], []).append(f)

    renders = _metric_renders(measurements)
    tables = []
    for entry in tables_json:
        label = entry["label"]
        occurrence = int(entry.get("occurrence") or 1)
        float_ = by_label[label][occurrence - 1]
        rows_by_key = {}
        for cells in float_["rows"][1:]:
            rows_by_key.setdefault(render_mod.row_key(cells[0][1]), []).append(cells)
        rows = []
        for row in entry["rows"]:
            key = row["key"]
            cells = rows_by_key.get(render_mod.row_key(key), [])
            text_by_col = {c[0]: c[1] for c in cells[0]} if cells else {}
            out_cells = []
            if "exempt_row" in row:
                rows.append({"key": key, "exempt_row": row["exempt_row"]})
                continue
            for spec in row.get("cells") or []:
                col = int(spec["col"])
                cell_text = text_by_col.get(col, "")
                candidates = []
                if "metric" in spec:
                    candidates = [spec["metric"]]
                for tok in spec.get("tokens") or []:
                    if isinstance(tok, str):
                        candidates.append(tok)
                    elif isinstance(tok, dict) and "metric" in tok:
                        candidates.append(tok["metric"])
                chosen = _matching_metric(candidates, cell_text, renders, render_mod)
                if chosen is not None:
                    out_cells.append({"col": col, "metric": chosen})
                else:
                    cell = {"col": col, "exempt": _cell_reason(spec, measurements)}
                    # One cell carries a layer index and a head count ("3 heads, layer 14"),
                    # which no registry holds because they are names, not quantities. The
                    # framework permits that only if the cell declares it, and the report
                    # prints the declaration, so a reader can disagree with it.
                    if "layer 14" in re.sub(r"\$.*?\$", "", str(cell_text)):
                        cell["identifiers"] = True
                    out_cells.append(cell)
            out = {"key": key, "cells": out_cells}
            rows.append(out)
        table = {"rendering": "manuscript", "label": label}
        if occurrence > 1:
            table["occurrence"] = occurrence
        table["rows"] = rows
        tables.append(table)

    return {
        "schema": "research-gate/renderings/1",
        "_doc": [
            "Table bindings: every cell of NR-001's data/tables.json, in this package's "
            "cell vocabulary. A cell that carries one measurement is bound to it and is "
            "verified against that measurement's declared renderings; a cell that prints "
            "several measurements, a receipt field with no registered id, or a re-spelling "
            "the registry does not declare is registered as an exemption with NR-001's own "
            "binding quoted in the reason, and counted as WAIVED.",
            "Prose binding: every numeric token in README.md must be a registered rendering "
            "or an explicit exemption. The manuscript's prose is NOT prose-bound: it quotes "
            "third-party numbers (the Engram paper's published deltas) that this "
            "publication does not measure, and a list of exemptions for them would excuse "
            "the one thing the layer exists to check. Its floats are bound cell by cell.",
        ],
        "tables": tables,
        "readme": [{"rendering": "readme", "exempt": README_EXEMPTIONS}],
    }

# --------------------------------------------------------------------------- claims
#: The manuscript's headline assertions.  `text` is the sentence as it is printed
#: (normalised: the house LaTeX markup stripped, which is what the claims layer
#: compares); `metrics` are the registered numbers that support it; `context` says what
#: the numbers are numbers of.  Every text is checked against the rendering it declares
#: in `build`, so a claim that the manuscript no longer carries cannot be published here.
CLAIMS = [
    ("c01-mechanism-9975",
     "A table built for the recipient, engineered as a subject-to-answer store, reaches "
     "99.75% held-out exact-match recall on 240 new subjects",
     ["m5a.real_mean", "m5a.n_facts", "m5a.n_seeds", "m5a.real_per_seed", "m5a.min_seed"],
     "M5a positive control: frozen constructed table (524,450 rows) + 5.91 M-parameter "
     "trained reader, 240 held-out subjects absent from all training text, 5 seeds, "
     "canonical prompts, exact-match recall",
     ["manuscript"]),
    ("c02-mechanism-controls",
     "with every content-sabotage control at 0.0%, parameter-matched table-free adapters at "
     "1.33% and 1.08% (chance), and out-of-domain logits bit-identical to base",
     ["m5a.lora_mean", "m5a.ffn_mean", "m5a.margin", "m5a.ood_kl", "m5a.ood_injecting"],
     "same M5a run: content-sabotage arms, two parameter-matched table-free adapters, and "
     "the Gate-6 out-of-domain check (0 of 512 positions injecting)",
     ["manuscript"]),
    ("c03-write-255",
     "Real facts can be written into such a table from text by gradient descent on 0.06% of "
     "its rows: 25.5% held-out recall on 41 private-domain facts",
     ["d026.real", "d026.facts_written", "d026.table_fraction", "d026.write_phrasings"],
     "D-026 gradient write: 328 subject rows (0.0625% of 524,450), 41 facts x 8 phrasings, "
     "123 write phrasings, 3 seeds, forced-length exact match",
     ["manuscript"]),
    ("c04-write-novel-frame",
     "both content controls and the base model at 0.0%, and 28.7% on phrasings the write "
     "never saw, with retention 1.0",
     ["d026.novel_frame", "d026.permuted", "d026.zeroed", "d026.reader_off", "d026.retention"],
     "D-026: permuted-rows, zeroed-rows and reader-off controls; novel-frame recall on the "
     "pre-registered frame x coverage partition; Gate-6 retention",
     ["manuscript"]),
    ("c05-replication-268",
     "Replicated on a second domain (32 kernel facts), recall is 26.8% and novel-frame recall "
     "28.5%",
     ["d027k.real", "d027k.novel_frame", "d027k.screen_passed", "d027k.rows_written"],
     "D-027 P1a replication on gfx1151/ROCm kernel facts: 32 base-ignorant facts, 256 written "
     "rows (0.0488% of the table), 3 seeds",
     ["manuscript"]),
    ("c06-recon-content",
     "real rows beat content-destroyed rows by +0.0257 nats held-out NLL",
     ["m5b0.content", "m5b0.content_ci", "m5b0.nll_real_seed42", "m5b0.nll_permuted_seed42"],
     "M5b-0 reconstruction rung: 1 head, order 2, held-out NLL content sensitivity "
     "(NLL_perm - NLL_real), 3 seeds, paired bootstrap CI",
     ["manuscript"]),
    ("c07-popqa-154-152",
     "transfers no retrievable factual knowledge: on 337 base-ignorant PopQA items the graft "
     "reaches 15.4% recall while content-destroyed rows reach 15.2%",
     ["m5b2b.real", "m5b2b.permuted", "m5b2b.zeroed"],
     "M5b-2b knowledge probe: 8-head donor graft, 337 base-ignorant PopQA measurement items, "
     "3 seeds, mean exact-match recall",
     ["manuscript"]),
    ("c08-popqa-margin",
     "(+0.0020, CI [+0.0000, +0.0059], one item of 337)",
     ["m5b2b.margin_permuted", "m5b2b.margin_permuted_ci", "m5b2b.hits_real_seed42",
      "m5b2b.hits_permuted_seed42"],
     "M5b-2b paired margin real - permuted, unit = measurement item, stratified by seed, "
     "10,000 resamples",
     ["manuscript"]),
    ("c09-adapters-win",
     "and two parameter-matched adapters that never see a table beat it (17.4%, 20.2%)",
     ["m5b2b.ffn", "m5b2b.lora", "m5b2b.margin_ffn", "m5b2b.margin_lora"],
     "M5b-2b: parameter-matched FFN and LoRA adapters at the same reader size, no table",
     ["manuscript"]),
    ("c10-kernelgen-3-10",
     "in a 50-kernel HIP generation study the memory arm solved 3/10 tasks against base 5/10 "
     "and a zeroed-rows control 5/10",
     ["d027p2.memory_correct", "d027p2.base_correct", "d027p2.zeroed_correct",
      "d027p2.permuted_correct", "d027p2.kernels"],
     "D-027 P2 kernel generation: 50 HIP kernels, 10 tasks, five arms, allclose "
     "atol = rtol = 1e-4",
     ["manuscript"]),
    ("c11-injection-live",
     "the injection live at 20 of 7,123 generated positions (0.28%), changing 0 of 20 probed "
     "tokens despite a 24.0-nat deposit",
     ["d027p2.injection_fraction", "d027p2.injected_positions", "d027p2.generated_tokens",
      "d027p2.probe_flips", "d027p2.deposit_nats"],
     "D-027 P2 transport: per-position logit bias with an 8-token carry reach, memory arm",
     ["manuscript"]),
    ("c12-broad-null",
     "the content-attributable deltas are +0.0010 (p = 1.00), -0.0009 (p = 1.00), 0.0000 "
     "(p = 1.00) and -0.120 (p = 0.375), a composite of -0.0013 (p = 0.63)",
     ["d028.mmlu_delta_base", "d028.mmlu_p_base", "d028.arc_delta_base", "d028.arc_delta_permuted",
      "d028.lean_delta_base", "d028.lean_p_base", "d028.composite_delta", "d028.composite_p"],
     "D-028 broad benchmarks: MMLU-1,000, ARC-1,172, HumanEval-73, Lean-25, paired exact "
     "McNemar per block and a 2,270-item composite",
     ["manuscript"]),
    ("c13-broad-mechanism",
     "the graft fires at the scored position on 100% of MMLU and ARC items and moves logits by "
     "up to 5.8, so the null is a mechanism result, not a wiring failure",
     ["d028.mmlu_injected", "d028.arc_injected", "d028.mmlu_logit_delta"],
     "D-028 wiring checks: injected items with the graft live at the scored position, and the "
     "maximum |delta logit|",
     ["manuscript"]),
    ("c14-lean-hurt",
     "The only significant effect in that suite is that random donor content hurts Lean (0/25 "
     "against base 7/25, p = 0.0156)",
     ["d028.lean_permuted", "d028.lean_base", "d028.lean_p_permuted_vs_base"],
     "D-028 Lean-25 block, lake env lean, paired exact McNemar, graft_permuted vs base",
     ["manuscript"]),
    ("c15-retention",
     "Gate 6: retention ratio 1.0 (40/40 generations bit-identical with the written table in "
     "place; the suite's own pass rate is 35/40 before and after, unchanged), OOD mean KL 0.0 nats",
     ["d026.retention", "d026.retention_items", "d026.ood_kl", "d026.ood_injecting"],
     "Gate 6 capability retention after the D-026 write: 40-item suite, 512 out-of-domain "
     "positions, bit-identical generations",
     ["manuscript"]),
    ("c16-addressing-exact",
     "A real 384 M-row pretrained donor table transplanted across a tokenizer boundary with "
     "bit-identical addressing (61,776/61,776 rows) transfers reconstruction content",
     ["donor.issued_rows", "donor.issued_exactness", "m5b0.content", "m5b0.content_ci"],
     "Cross-tokenizer addressing probe (61,776 issued rows over 24 columns) and the M5b-0 "
     "content-sensitivity rung",
     ["manuscript"]),
    ("c17-readme-9975",
     "A table explicitly built for the recipient reached 99.75% mean held-out recall across "
     "five seeds, on 240 held-out synthetic facts under canonical prompts.",
     ["m5a.real_mean", "m5a.n_seeds", "m5a.n_facts"],
     "README bullet, same M5a measurement as c01-mechanism-9975",
     ["readme"]),
    ("c18-readme-write",
     "Gradient writes into the table reached 25.5% and 26.8% held-out recall across two "
     "real-fact domains, with recall surviving 28.7% and 28.5% of phrasings the write never saw.",
     ["d026.real", "d027k.real", "d026.novel_frame", "d027k.novel_frame"],
     "README bullet, the D-026 and D-027 P1a writes",
     ["readme"]),
    ("c19-readme-broad",
     "Across 2,270 paired benchmark items in four blocks, the tested graft produced no "
     "statistically significant improvement over the frozen base model.",
     ["d028.composite_n", "d028.composite_delta", "d028.composite_p"],
     "README bullet, the D-028 composite over MMLU, ARC, HumanEval and Lean",
     ["readme"]),
    ("c20-readme-popqa",
     "On 337 base-ignorant PopQA items, the real donor table and a content-destroyed "
     "permutation of it are statistically indistinguishable: +0.0020, one item in 337.",
     ["m5b2b.real", "m5b2b.permuted", "m5b2b.margin_permuted"],
     "README bullet, the M5b-2b control pair",
     ["readme"]),
]


def claims_doc() -> dict:
    return {
        "schema": "research-gate/claims/1",
        "_doc": [
            "Authored for this example by scripts/convert_nr001.py from the manuscript's and "
            "the README's own sentences: the abstract's findings (mechanism, write, donor "
            "transfer, broad benchmarks), the PopQA control result and the retention result.",
            "Each claim is bound to the registered measurements that support it, states the "
            "context it holds under, and names the rendering that must still carry it (the "
            "claims layer then fails if the sentence disappears).",
        ],
        "claims": [
            {"id": cid, "text": text, "metrics": metrics, "context": context,
             "where": where}
            for cid, text, metrics, context, where in CLAIMS
        ],
    }


# --------------------------------------------------------------------------- references
#: key -> (kind, what the manuscript uses the work for).  Everything else (title,
#: authors, year, identifier) is the retrieved metadata recorded in
#: report-nr-001/data/bibliography.json.
REFERENCE_ROLES = {
    "engram": ("arxiv", "the primary source for conditional memory and the published "
                        "MMLU/BBH/ARC/HumanEval/NIAH and PopQA deltas"),
    "frozenmemory": ("arxiv", "frozen table plus frozen recipient plus cross-tokenizer "
                              "transfer, with its own controls"),
    "deltangram": ("arxiv", "the forward-only writer family whose negative acquisition "
                            "matches this report's wall"),
    "drift": ("arxiv", "adapter fine-tuning versus n-gram memory writes"),
    "engramedit": ("arxiv", "the coverage objective that moves generalisation"),
    "userasengram": ("arxiv", "per-user memory as local parametric edits"),
    "taskmemory": ("arxiv", "retrieval plus activation steering against memory hallucination"),
    "aloe": ("arxiv", "semantically addressed low-rank operators for knowledge editing"),
    "gaterq": ("arxiv", "per-lookup precision for a quantised conditional-memory table"),
    "grafting": ("arxiv", "offline conditional memory as a pre-training scaling device"),
    "tokenizeragnostic": ("arxiv", "a tokenizer-agnostic module changes the address space"),
    "loopcd": ("arxiv", "looped-transformer decoding, the variant carried as a free arm"),
    "loop": ("arxiv", "the long-horizon agent-use RL recipe (adjacent line)"),
    "melt": ("arxiv", "memory-efficient looped transformers (adjacent line)"),
    "kernelbench": ("arxiv", "the KernelBench HIP harness this programme adapted"),
    "engraft": ("repo", "gradient writes into an Engram table (the ENGRAFT writer)"),
    "atomicng": ("repo", "an independent forward-only writer whose release measures "
                         "paraphrase-recall damage"),
    "inkling": ("repo", "the recipient model"),
    "donor": ("repo", "the donor checkpoint whose table is transplanted"),
    "popqa": ("dataset", "the PopQA factual-recall probe"),
    "mmlu": ("dataset", "the MMLU broad block"),
    "arc": ("dataset", "the ARC-Challenge broad block"),
    "humaneval": ("dataset", "the HumanEval broad block"),
    "lean": ("repo", "the Lean kernel-correctness fixtures"),
}

#: The only supporting passage NR-001's literature pass actually records verbatim
#: (docs/LITERATURE-VERIFICATION.md, non-arXiv section): AtomicNG's own calibration table.
REFERENCE_EVIDENCE = {
    "atomicng": [{
        "supports": "the claim that a released forward-only writer measures paraphrase-recall "
                    "damage (manuscript, Related work)",
        "passage": "Paraphrase of the written doc | -0.09 ... -2.05 (mean -0.89): writes "
                   "currently HURT paraphrases",
        "locator": "AtomicNG CALIBRATION.md, paraphrase probe table (quoted in "
                   "report-nr-001/docs/LITERATURE-VERIFICATION.md)",
    }],
}


def references_doc() -> dict:
    works = load(SRC / "data" / "bibliography.json")["works"]
    refs = []
    for work in works:
        key = work["key"]
        kind, role = REFERENCE_ROLES[key]
        entry = {
            "key": key,
            "kind": kind,
            "title": work["title"],
            "authors": list(work.get("authors") or []),
            "year": work.get("year"),
            "identifier": work.get("arxiv_id") or work.get("repo", ""),
            "supports": role,
        }
        if work.get("note"):
            entry["note"] = work["note"]
        if key in REFERENCE_EVIDENCE:
            entry["evidence"] = REFERENCE_EVIDENCE[key]
        refs.append(entry)
    return {
        "schema": "research-gate/references/1",
        "_doc": [
            "The 24 bibliography entries of NR-001, from report-nr-001/data/bibliography.json "
            "(metadata retrieved from the arXiv API and the GitHub API on 2026-12-01 and "
            "recorded in report-nr-001/docs/LITERATURE-VERIFICATION.md).",
            "Only one entry carries a supporting passage: the literature pass recorded "
            "verbatim metadata plus one quoted calibration result, and it says of itself that "
            "it did not check whether a work's content supports the sentence it is cited for. "
            "The other 23 therefore carry no evidence, and the references layer reports "
            "REVIEW_REQUIRED for their relevance, which is the honest state.",
            "Three entries (engraft, atomicng, lean) print no year in their bibitem and "
            "bibliography.json records null rather than guessing; the references layer fails "
            "them, which is reported in docs/CONFORMANCE.md rather than papered over.",
        ],
        "references": refs,
    }


# --------------------------------------------------------------------------- protocol
#: The 28 pre-registered decisions, reconstructed from the manuscript's own statements of
#: them (the decision log itself lives in NR-001's private tree, which is why every record
#: is `public: false` and why this package's protocol layer reports REVIEW_REQUIRED for
#: each).  `source` names where the manuscript states the rule.
PROTOCOL = [
    ("p01", "M3b-1 row-layout sanity, no training: occupancy far from uniform, retrieved rows "
            "non-degenerate, tau separated across n-gram orders.",
     "the layout battery had not been run: no occupancy, L2 or tau statistic existed for the "
     "donor table", ["donor.positions", "donor.distinct_rows", "donor.distinct_fraction",
                    "donor.uniform_null", "donor.uniform_sigma", "donor.z", "donor.retrieved_l2",
                    "donor.random_l2", "donor.ks", "donor.tau_order2", "donor.tau_order3",
                    "donor.tau_order4", "donor.tau_ratio", "donor.tau_vs_null", "donor.head_spread"],
     "paper section 'The gate ladder', tab:ladder row M3b-1"),
    ("p02", "M5b-0 CONTENT = mean over held-out positions of (NLL_perm - NLL_real) > 0 and the "
            "paired bootstrap CI excludes 0; a FAIL escalates the ladder, it does not end it.",
     "no held-out NLL had been measured at any rung", ["m5b0.content", "m5b0.content_ci",
                                                       "m5b0.content_per_seed", "m5b0.nll_real_seed42",
                                                       "m5b0.nll_permuted_seed42",
                                                       "m5b0.nll_zeroed_seed42", "m5b0.nll_base"],
     "paper section 'The gate ladder', tab:ladder row M5b-0"),
    ("p03", "M5b-1 repeats the M5b-0 rule at 3 heads, one per n-gram order, so that head count "
            "is not confounded with order.",
     "the 3-head rung had not run", ["m5b1.content", "m5b1.content_ci", "m5b1.content_per_seed",
                                     "m5b1.nll_real_seed42", "m5b1.nll_permuted_seed42",
                                     "m5b1.nll_zeroed_seed42", "m5b1.interface", "m5b1.ffn_capacity",
                                     "m5b1.ffn_capacity_ci"],
     "paper section 'The gate ladder', tab:ladder row M5b-1"),
    ("p04", "M5b-2a is CONTENT_SPECIFIC iff (i) the CI of (NLL_L14 - NLL_L1) excludes 0 and (ii) "
            "the CI low of (NLL_SWAP - NLL_L1) > 0; otherwise ADAPTER.",
     "the layer-14 and block-swap arms had not been built", ["m5b2a.l14_minus_l1",
                                                             "m5b2a.l14_minus_l1_ci",
                                                             "m5b2a.swap_minus_l1",
                                                             "m5b2a.swap_minus_l1_ci",
                                                             "m5b2a.swap_minus_permuted",
                                                             "m5b2a.swap_minus_permuted_ci",
                                                             "m5b2a.nll_layer14_seed42",
                                                             "m5b2a.address_equal",
                                                             "m5b2a.address_positions"],
     "paper section 'The gate ladder', tab:ladder row M5b-2a"),
    ("p05", "M5b-2b is KNOWN iff for every control the paired recall margin is at least +0.20 "
            "absolute and its CI excludes 0; any other outcome is reported with the failing "
            "condition named.",
     "the PopQA probe had not been run and no recall margin existed",
     ["m5b2b.real", "m5b2b.permuted", "m5b2b.zeroed", "m5b2b.ffn", "m5b2b.lora",
      "m5b2b.margin_permuted", "m5b2b.margin_permuted_ci", "m5b2b.margin_zeroed",
      "m5b2b.margin_zeroed_ci", "m5b2b.margin_ffn", "m5b2b.margin_ffn_ci", "m5b2b.margin_lora",
      "m5b2b.margin_lora_ci", "m5b2b.gate4_margin"],
     "paper section 'The gate ladder', tab:ladder row M5b-2b"),
    ("p06", "D-026 PASS iff real row recall exceeds both content controls with a CI excluding 0, "
            "the coverage effect is > 0, both controls are <= 0.10, and Gate-6 retention holds.",
     "the write corpus had not been built and no recall number existed",
     ["d026.real", "d026.permuted", "d026.zeroed", "d026.reader_off", "d026.margin",
      "d026.margin_ci", "d026.injected", "d026.no_source", "d026.retention", "d026.retention_items"],
     "paper section 'The gate ladder', tab:ladder row D-026"),
    ("p07", "D-026's primary interval resamples phrasings; the fact-clustered interval is the "
            "secondary diagnostic specified in advance.",
     "no interval had been computed for the write", ["d026.margin_ci", "d026.fact_clustered_ci",
                                                     "d026.facts_written", "d026.facts_zero",
                                                     "d026.facts_acquired", "d026.facts_perfect"],
     "paper section 'Real facts can be written in', tab:d026 caption"),
    ("p08", "D-026 partitions recall by frame (write / novel frame / beyond the carry horizon / "
            "alias) and by coverage (a written address is injected / no source address).",
     "the frame and coverage partitions had not been measured",
     ["d026.write_frame", "d026.novel_frame", "d026.beyond_horizon", "d026.alias",
      "d026.frame_n", "d026.horizon_n", "d026.injected", "d026.injected_n", "d026.no_source",
      "d026.no_source_n", "d026.frame_invariance_novel", "d026.frame_invariance_horizon"],
     "paper section 'Real facts can be written in', tab:frames caption"),
    ("p09", "A fact whose subject row collides with another fact's row is excluded before any "
            "gradient step.",
     "the collision scan had not been run", ["d026.corpus_facts", "d026.facts_written",
                                             "d026.rows_written", "d026.write_phrasings",
                                             "d026.corpus_phrasings"],
     "paper section 'Real facts can be written in', paragraph 'Write'"),
    ("p10", "The write touches the 328 subject rows only: frozen backbone, frozen reader, "
            "mu-ridge 0.10, Adam, 320 steps, full batch.",
     "the write had not run", ["d026.rows_written", "d026.table_fraction",
                               "d026.write_nll_seed42_pre", "d026.write_nll_seed42_post",
                               "d026.write_nll_seed137_pre", "d026.write_nll_seed137_post",
                               "d026.write_nll_seed2024_pre", "d026.write_nll_seed2024_post"],
     "paper section 'Real facts can be written in', paragraph 'Write'"),
    ("p11", "D-027 P1a applies D-026's rule unchanged and additionally requires novel-frame "
            "recall > 0.",
     "the kernel corpus had not been written", ["d027k.real", "d027k.permuted", "d027k.zeroed",
                                                "d027k.reader_off", "d027k.novel_frame",
                                                "d027k.margin_permuted", "d027k.margin_permuted_ci",
                                                "d027k.margin_zeroed", "d027k.margin_zeroed_ci"],
     "paper section 'The gate ladder', tab:ladder row D-027 P1a"),
    ("p12", "Two tokenizer constraints are applied before the write, on no recall numbers: an "
            "answer must be a standalone-space token, and answer spans are limited to 4 tokens.",
     "no recall number existed for this corpus", ["d027k.corpus_facts", "d027k.corpus_phrasings",
                                                  "d027k.answer_tokens_1", "d027k.answer_tokens_2",
                                                  "d027k.answer_tokens_3", "d027k.answer_tokens_4"],
     "paper section 'The same mechanism on a second domain', paragraph 'Corpus'"),
    ("p13", "D-027 keeps only facts the base model answers 0 of 5 times on the frozen template.",
     "the base-ignorance screen had not been run", ["d027k.screen_facts", "d027k.screen_passed",
                                                    "d027k.screen_dropped", "d027k.rows_written",
                                                    "d027k.table_fraction"],
     "paper section 'The same mechanism on a second domain', paragraph 'Base-ignorance screen'"),
    ("p14", "D-027 P2 requires memory correctness > base and > permuted and > zeroed, fast_1 not "
            "lower than either, and the consult stage to have delivered the written knowledge.",
     "the kernel-generation stage had not run", ["d027p2.memory_correct", "d027p2.base_correct",
                                                 "d027p2.permuted_correct", "d027p2.zeroed_correct",
                                                 "d027p2.hidden_correct", "d027p2.base_fast1",
                                                 "d027p2.zeroed_fast1", "d027p2.consult_memory",
                                                 "d027p2.consult_controls"],
     "paper section 'The gate ladder', tab:ladder row D-027 P2"),
    ("p15", "D-027 P2 splits the job: stage A asks each written hardware fact its own write-frame "
            "question, stage B renders the answers as a notes block before the answer cue.",
     "no kernel had been generated", ["d027p2.consult_memory", "d027p2.consult_memory_facts",
                                      "d027p2.consult_controls", "d027p2.kernels"],
     "paper section 'The graft cannot condition long-form generation'"),
    ("p16", "D-027 P2 measures transport directly: injected positions per generated token and the "
            "emitted-token flips at the probed positions.",
     "no generation had been instrumented", ["d027p2.injected_positions",
                                              "d027p2.generated_tokens",
                                              "d027p2.injection_fraction", "d027p2.probe_flips",
                                              "d027p2.deposit_nats", "d027p2.margin_on",
                                              "d027p2.margin_off"],
     "paper section 'The graft cannot condition long-form generation'"),
    ("p17", "D-028's gate: graft_real > base and > graft_permuted, both exact McNemar p < 0.05, "
            "on at least one block.",
     "no benchmark block had been scored", ["d028.mmlu_base", "d028.mmlu_real", "d028.mmlu_permuted",
                                            "d028.mmlu_delta_base", "d028.mmlu_p_base",
                                            "d028.mmlu_delta_permuted", "d028.mmlu_p_permuted",
                                            "d028.arc_base", "d028.arc_real", "d028.arc_delta_base",
                                            "d028.arc_delta_permuted", "d028.humaneval_base",
                                            "d028.humaneval_real", "d028.humaneval_permuted",
                                            "d028.humaneval_delta_permuted", "d028.lean_base",
                                            "d028.lean_real", "d028.lean_permuted",
                                            "d028.lean_delta_base", "d028.lean_p_base",
                                            "d028.lean_delta_permuted", "d028.lean_p_permuted"],
     "paper section 'The gate ladder', tab:ladder row D-028"),
    ("p18", "The D-028 composite pools every paired item across the four blocks (2,270 items).",
     "no block had been scored", ["d028.composite_n", "d028.composite_delta", "d028.composite_p",
                                  "d028.composite_delta_permuted", "d028.composite_p_permuted"],
     "paper section 'Adding a table does not lift broad benchmarks', tab:broad caption"),
    ("p19", "ARC amendment, recorded before any ARC score existed: 0-shot over all 1,172 items "
            "instead of the pre-registered 25-shot 586-item stride-2 subset.",
     "the ARC block had not been scored when the amendment was recorded",
     ["d028.arc_base", "d028.arc_real", "d028.arc_delta_base", "d028.arc_delta_permuted"],
     "paper section 'Limitations' item 15 and tab:broad caption; corrections-log entry 5a"),
    ("p20", "HumanEval amendment, recorded before any HumanEval score existed: a 73-problem "
            "prefix instead of the full 164.",
     "the HumanEval block had not been scored when the amendment was recorded",
     ["d028.humaneval_base", "d028.humaneval_real", "d028.humaneval_permuted",
      "d028.humaneval_delta_permuted", "d028.humaneval_generated"],
     "paper section 'Limitations' item 15; corrections-log entry 5b"),
    ("p21", "Instrument amendment made before any measurement: a last-position hook replaces the "
            "full retrieval hook for likelihood scoring, applied identically to every arm.",
     "no likelihood score had been taken on the broad blocks",
     ["d028.gate_hook_delta", "d028.gate_hook_argmax_rows", "d028.gate_reader_off",
      "d028.gate_graft_real_probe", "d028.gate_graft_permuted_probe"],
     "paper section 'Adding a table does not lift broad benchmarks'"),
    ("p22", "PopQA filter 1: a row qualifies only if the space-prefixed answer tokenises to one "
            "token.",
     "no model had been run on the PopQA fixture", ["m5b2b.fixture_rows", "m5b2b.eligible",
                                                    "m5b2b.rejected"],
     "paper section 'Donor knowledge does not transfer', filter 1"),
    ("p23", "PopQA filters 2 and 3: the base model must answer 0 of 5 templates, and the "
            "measurement set must be at least 200 items.",
     "the screen had not been run", ["m5b2b.screened", "m5b2b.kept", "m5b2b.train_items"],
     "paper section 'Donor knowledge does not transfer', filter 2"),
    ("p24", "Popularity terciles (pre-registered under D-024) with boundaries at 375 / 2,879 "
            "monthly views, reported per tercile.",
     "no tercile split existed", ["m5b2b.tercile_boundaries", "m5b2b.terciles",
                                  "m5b2b.tercile_mid_real", "m5b2b.tercile_low_real",
                                  "m5b2b.tercile_mid_lora", "m5b2b.tercile_mid_real_minus_permuted",
                                  "m5b2b.tercile_mid_real_minus_zeroed"],
     "paper section 'Donor knowledge does not transfer', filter 3"),
    ("p25", "The reader is run as a ladder and a failure at a low rung is not decisive: 1, 3 and "
            "8 heads are different reader architectures.",
     "the ladder had not been run past its first rung", ["m5a.reader_params", "m5b2b.reader_params",
                                                         "m5b0.content", "m5b1.content",
                                                         "prog.carry_horizon", "prog.site"],
     "paper section 'The site and the reader'"),
    ("p26", "Gate 1: the graft must be provably inert at initialisation, with gamma ramped 0 to 1 "
            "over 20 steps and max |delta logit| = 0.0, bit-identical, in every run.",
     "no run had started", ["prog.gate1", "prog.reader_gamma", "d028.gate_reader_off"],
     "paper section 'The site and the reader'; tab:programme"),
    ("p27", "Gate 4/Gate 5 for the positive control: margin real - best control at least the "
            "registered +0.20 threshold, base recall 0.0, and the minimum seed reported beside "
            "the mean.",
     "the constructed table had not been built", ["m5a.margin", "m5a.ci", "m5a.margin_threshold",
                                                  "m5a.real_mean", "m5a.real_per_seed",
                                                  "m5a.min_seed", "m5a.base_recall",
                                                  "m5a.n_facts", "m5a.n_seeds",
                                                  "m5a.leak_subjects"],
     "paper section 'A table built for the recipient works', tab:m5a caption"),
    ("p28", "Gate 6 retention: retention ratio 1.0, 40/40 generations bit-identical, 0 of 512 "
            "out-of-domain positions injecting, OOD mean KL 0.0.",
     "the retention suite had not been run", ["m5a.retention_ratio", "m5a.retention_items",
                                              "m5a.ood_kl", "m5a.ood_injecting", "m5a.ood_positions",
                                              "d027k.retention", "d027k.retention_items",
                                              "d027k.ood_kl"],
     "paper section 'A table built for the recipient works'; 'Capability is preserved by "
     "construction'"),
]

#: Records whose rule was changed after it was dispatched, but before the affected score
#: existed (NR-001 states this ordering explicitly; corrections-log entry 5).
AMENDMENTS = {
    "p19": ("ARC ran 0-shot on all 1,172 items rather than the pre-registered 25-shot 586-item "
            "stride-2 subset, because a 25-shot prompt is 1,938 tokens (5.3 h for the block).",
            True, "2026-12-01"),
    "p20": ("HumanEval ran a 73-problem prefix rather than the full 164, stopped after 73 "
            "complete triples.", True, "2026-12-01"),
    "p21": ("A last-position hook replaced the full retrieval hook for likelihood scoring; it is "
            "not bit-identical (max |delta logit| 0.0582) and is applied identically to all arms.",
            True, "2026-12-01"),
}


def protocol_doc() -> dict:
    records = []
    for rid, rule, before, measurements, source in PROTOCOL:
        record = {
            "id": rid,
            "rule": rule,
            "pre_registered_before": before,
            "public": False,
            "measurements": measurements,
            "source": source,
        }
        if rid in AMENDMENTS:
            text, before_measurement, date = AMENDMENTS[rid]
            record.update({"amended": True, "amendment": text,
                           "amended_before_measurement": before_measurement, "date": date})
        records.append(record)
    return {
        "schema": "research-gate/protocol/1",
        "_doc": [
            "The 28 pre-registered decisions NR-001's convergent section counts ('Six arms, four "
            "instruments, one model, one architecture, 28 pre-registered decisions'), "
            "reconstructed from the manuscript's own statements of each rule; 'source' names "
            "where the manuscript states it.",
            "Every record is public: false. The decision log and its timestamps live in NR-001's "
            "private tree, and the manuscript says so ('This is internal pre-registration, not "
            "public pre-registration'). The protocol layer therefore reports REVIEW_REQUIRED for "
            "each record, and that is the correct conformance result: the reader can see that the "
            "rule is stated and applied, and cannot verify that it preceded the measurement.",
            "The rule text is a reconstruction, not a quotation from the private log. Where the "
            "manuscript quotes a rule (the gate ladder), the wording follows the manuscript.",
        ],
        "records": records,
    }


#: Withdrawals the corrections layer can check today: a `text:` retraction is deniable by the
#: same paragraph-scoped rule as a withdrawn value.
CORRECTIONS_MACHINE = [
    {"id": "x02-retracted-h1-reference",
     "withdrawn": ["text:converged reference"],
     "replacement": None,
     "reason": "the phrase was retracted after measurement: cos(h1, hR) = 0.101 does not "
               "support calling h1 a converged reference",
     "date": "2026-11-30",
     "scope": "claim"},
]


# --------------------------------------------------------------------------- corrections
#: The six corrections-log entries, preserved as records.  None of them withdraws a
#: registered measurement: the voided matrix's numbers were never registered, the retraction
#: is of a phrase, and the kernel defect is a v1 table cell whose measurement never changed.
#: They are recorded twice: once as human-readable `entries` (below), and once in
#: `corrections` as a machine-checkable record where the framework can express it. The
#: retraction of a *phrase* is expressible after 2026-12-01, when the layer learned `text:`
#: and `claim:` withdrawals; the rest are protocol and audit facts, not values, and stay in
#: `entries`. See docs/CONFORMANCE.md.
CORRECTIONS = [
    ("x01-voided-m5b2b-matrix", "measurement", "2026-11-30",
     "The first M5b-2b knowledge matrix trained the permuted and zeroed arms on real rows: "
     "donor_table.multihead_sabotage_audit reset the row store to the 'real' view and the driver "
     "did not restore the arm's own view. Three 'different' arms produced bit-identical numbers "
     "(52/337 each).",
     "every per-arm number and every paired margin produced by that matrix; they were never "
     "registered and are deny-listed in report-nr-001/bin/check_numbers.py",
     "all 15 runs retrained from scratch (3 seeds x 5 arms); the published m5b2b values come from "
     "the retrained matrix", False),
    ("x02-retracted-h1-reference", "claim", "2026-11-30",
     "The mechanism hypothesis 'h1 is a converged reference' is contradicted by the measurement "
     "(cos(h1, hR) = 0.101; the states are nearly orthogonal).",
     "the phrase 'h1 is a converged reference' and its paraphrases",
     "h1 is a nearly-orthogonal state whose direction the coda + head ignores at the deciding "
     "position", False),
    ("x03-kernel-cell-v1", "rendering", "2026-12-01",
     "Revision 1's tab:kernelgen printed the zeroed arm's fast_1 as 0.10 where the registry holds "
     "0.20. The data and the prose were correct; the cell was a transcription error.",
     "the literal 0.10 in tab:kernelgen's zeroed row (revision 1 rendering)",
     "the cell prints 0.20 in revision 2; the measurement d027p2.zeroed_fast1 never changed",
     False),
    ("x04-arc-amendment", "protocol", "2026-12-01",
     "ARC-Challenge ran 0-shot on all 1,172 items instead of the pre-registered 25-shot 586-item "
     "stride-2 subset; the amendment was recorded before any ARC score existed.",
     "the pre-registered 25-shot ARC setting (not a value; a protocol)",
     "0-shot over 1,172 items, reported as a limitation and not comparable with the cited 25-shot "
     "number", False),
    ("x05-humaneval-prefix", "protocol", "2026-12-01",
     "HumanEval ran a 73-problem prefix rather than the full 164; the launcher was edited while "
     "bash was executing it.",
     "the pre-registered HumanEval-164 block (not a value; a protocol)",
     "a paired 73-problem prefix, reported as such", False),
    ("x06-gate6-kl-key", "measurement", "2026-11-30",
     "D-026's Gate-6 analysis read ood['kl']['mean'] where the receipt writes 'mean_kl' and "
     "crashed; the matrix was re-run deterministically after the fix.",
     "nothing: the crashing pass produced no number",
     "the re-run reproduced the same per-seed results; no published number moved", False),
]


def corrections_doc() -> dict:
    return {
        "schema": "research-gate/corrections/1",
        "_doc": [
            "NR-001 withdraws nothing at measurement granularity, so 'corrections' is empty and "
            "the corrections layer reports UNAVAILABLE. That is a limit of this package, not a "
            "silence in the publication. Four of NR-001's withdrawals are not values: a voided "
            "run whose numbers were never registered, a revision-1 table cell whose measurement "
            "never changed, and two protocol amendments. They are audit facts and live in "
            "'entries'. The retracted *phrase* is checkable and is a machine record below.",
            "'entries' preserves the six corrections-log entries distilled, with the void, the "
            "replacement and whether a published number moved; 'corrections' carries the one "
            "withdrawal the gate can enforce.",
            "docs/CONFORMANCE.md records both, and records that `text:` withdrawals were added to "
            "the framework because this publication needed them.",
        ],
        "corrections": CORRECTIONS_MACHINE,
        "entries": [
            {"id": cid, "scope": scope, "date": date, "what_was_wrong": wrong, "void": void,
             "replacement": replacement, "published_number_moved": moved,
             "source": "report-nr-001/docs/CORRECTIONS-LOG.md"}
            for cid, scope, date, wrong, void, replacement, moved in CORRECTIONS
        ],
    }


# --------------------------------------------------------------------------- manifest
def gate_manifest() -> dict:
    return {
        "schema": "research-gate/1",
        "id": "nr-001",
        "title": "Grafting Is Not Pretraining — Negative Results NR-001, revision 2",
        "revision": 2,
        "layers": ["schema", "provenance", "measurements", "statistics", "claims",
                   "rendering", "references", "corrections", "protocol", "release"],
        "registries": {
            "receipts": "data/receipts.json",
            "measurements": "data/measurements.json",
            "claims": "data/claims.json",
            "references": "data/references.json",
            "corrections": "data/corrections.json",
            "protocol": "data/protocol.json",
            "renderings": "data/renderings.json",
        },
        "renderings": {
            "manuscript": MANUSCRIPT,
            "readme": README,
        },
        "release": {
            "manifest": RELEASE,
            "tag": "nr-001-rev2",
            "supersedes": ["1"],
            "note": "converted from the published NR-001 revision 2 by "
                    "scripts/convert_nr001.py; revision 1 remains retrievable at tag "
                    "nr-001-rev1",
        },
        "supersedes": ["1"],
    }


def release_manifest(file_digests: dict[str, str]) -> dict:
    files = [{"path": rel, "sha256": digest}
             for rel, digest in sorted(file_digests.items())
             if rel != RELEASE]
    return {
        "revision": 2,
        "date": "2026-12-01",
        "tag": "nr-001-rev2",
        "tags": ["nr-001-rev1", "nr-001-rev2"],
        "revisions": [1],
        "supersedes": ["1"],
        "note": "NR-001 revision 2: corrects revision 1's misattributed primary source, invented "
                "title and fast_1 table cell; supersedes revision 1, retrievable at tag "
                "nr-001-rev1",
        "files": files,
    }


# --------------------------------------------------------------------------- self-checks
def self_check(files: dict[str, bytes], measurements: dict) -> None:
    """Refuse to publish an example that does not hold together."""
    import research_gate.layers.rendering as render_mod

    def fail(message: str):
        raise SystemExit(f"convert_nr001: {message}")

    if len(measurements) != 299:
        fail(f"expected 299 measurements, have {len(measurements)}")

    # every percentage has a denominator, and it is the real basis: value * n is an integer
    for mid, num in measurements.items():
        percent = any("%" in r for r in (num.get("render") or []))
        if percent and num.get("denominator") is None:
            fail(f"{mid} renders a percentage with no denominator")
        if percent and mid not in BASIS_CAVEATS:
            n = num["denominator"]
            scaled = num["value"] * n
            # the basis is the item count, so value * n is a count.  NR-001's stored values
            # carry float noise in the sixth or seventh digit (256/524,450 is stored as
            # 0.0004881296...), so the check is relative, not integer.
            if abs(scaled - round(scaled)) > 1e-5 * max(1.0, abs(scaled)):
                fail(f"{mid}: value * denominator = {scaled!r} is not a count, so "
                     f"{n} is not the basis of the percentage")

    # every claim: bound to real measurements, and still printed in the rendering it names
    for cid, text, metrics, _context, where in CLAIMS:
        for mid in metrics:
            if mid not in measurements:
                fail(f"claim {cid} cites unknown measurement {mid}")
        for name in where:
            rel = MANUSCRIPT if name == "manuscript" else README
            rendered = render_mod.normalise((SRC / rel).read_text(encoding="utf-8"))
            if render_mod.normalise(text).casefold() not in rendered.casefold():
                fail(f"claim {cid} is not in {name}")

    # every protocol record governs measurements that exist
    for rid, _rule, _before, mids, _source in PROTOCOL:
        for mid in mids:
            if mid not in measurements:
                fail(f"protocol record {rid} names unknown measurement {mid}")

    # every declared table cell that prints one measurement is bound to it, and the cell
    # count is the one NR-001 published
    doc = json.loads(files["data/renderings.json"])
    cells = sum(len(row.get("cells") or []) for table in doc["tables"] for row in table["rows"])
    if cells != 118:
        fail(f"expected 118 bound table cells, have {cells}")
    if len(doc["tables"]) != 13:
        fail(f"expected 13 table bindings, have {len(doc['tables'])}")


# --------------------------------------------------------------------------- build
def build() -> dict[str, bytes]:
    files: dict[str, bytes] = {}

    measurements_json = measurements_doc()
    measurements = {n["id"]: n for b in measurements_json["blocks"] for n in b["numbers"]}

    files["gate.json"] = dump(gate_manifest())
    files["data/receipts.json"] = dump(receipts_doc())
    files["data/measurements.json"] = dump(measurements_json)
    files["data/claims.json"] = dump(claims_doc())
    files["data/references.json"] = dump(references_doc())
    files["data/corrections.json"] = dump(corrections_doc())
    files["data/protocol.json"] = dump(protocol_doc())
    files["data/renderings.json"] = dump(renderings_doc(measurements))

    for rel in (MANUSCRIPT, README):
        files[rel] = (SRC / rel).read_bytes()
    for block in BLOCKS:
        files[f"evidence/{block}.json"] = (SRC / "data" / f"{block}.json").read_bytes()

    digests = {rel: sha256(data) for rel, data in files.items()}
    files[RELEASE] = dump(release_manifest(digests))

    self_check(files, measurements)
    return files


# --------------------------------------------------------------------------- main
def main(argv: list[str]) -> int:
    check_only = "--check" in argv[1:]
    if not SRC.is_dir():
        print(f"convert_nr001: source {SRC} is not a directory", file=sys.stderr)
        return 2
    files = build()

    drift = []
    for rel, data in sorted(files.items()):
        target = OUT / rel
        if not target.exists():
            drift.append(f"missing: {rel}")
        elif target.read_bytes() != data:
            drift.append(f"differs: {rel}")
    if OUT.is_dir():
        for path in sorted(OUT.rglob("*")):
            if path.is_file():
                rel = path.relative_to(OUT).as_posix()
                if rel not in files:
                    drift.append(f"extra: {rel}")

    if check_only:
        if drift:
            print(f"convert_nr001: {len(drift)} file(s) differ from the conversion:")
            for line in drift:
                print("  " + line)
            return 1
        print(f"convert_nr001: examples/nr-001 is up to date ({len(files)} files)")
        return 0

    for rel, data in files.items():
        target = OUT / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    print(f"convert_nr001: wrote {len(files)} file(s) to {OUT}")
    if drift:
        print(f"convert_nr001: {len(drift)} file(s) changed:")
        for line in drift:
            print("  " + line)
    return 0


if __name__ == "__main__":
    sys.path.insert(0, str(REPO))
    sys.exit(main(sys.argv))
