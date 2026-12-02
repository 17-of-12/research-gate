#!/usr/bin/env python3
"""Promote the report-001 retrofit draft into examples/report-001.

    python3 scripts/convert_report001.py            # (re)generate examples/report-001
    python3 scripts/convert_report001.py --check    # report drift, change nothing

Sources (read only)
    /home/user/projects/report-001         the published tree of 28 November 2026
    tmp/retrofit-drafts/report-001         the retrofit draft: gate.json, release.json,
                                           data/*.json, scripts/build_gate.py
Destination
    examples/report-001 -- a self-contained publication in the general schema of this
    package.  Every receipt path resolves inside the example, and every release digest
    is the digest of the copy that is in it.

What this converter does (a relocation, not a re-derivation)
------------------------------------------------------------
* copies the source bytes the gate reads, byte for byte (read_bytes/write_bytes, never
  read_text -- every one of these is hashed by the provenance layer):
  paper/REPORT-001-v5.tex, paper/REPORT-001-v5.md, README.md, docs/LEAN-REVIEW.md and
  the five data/*.json files;
* carries the draft's gate.json and its registries over unchanged, except the one fix
  authorised by the promotion (REMOVED below): receipts, references, corrections and
  renderings are byte copies; measurements, claims and protocol lose exactly one entry
  and nothing else (self_check refuses any other difference, byte for byte);
* regenerates release.json over the example's own tree: the draft's manifest listed the
  35 files of the publication tree, which do not all ship in the example.  Here every
  file of the example except the manifest itself is pinned to the digest of the copy
  that is in it.  schema, revision, date, supersedes and note are the draft's, verbatim.

The one fix (REMOVED)
---------------------
The draft registered ``eng.tte_after_nov25_claim_max`` (value 2, derivation
``max(raw.after_25_nov_tte)``, exploratory) against the paper's sentence "21 calls in
the first session; 1-2 in every dispatched session after 25 November" (section 8.3,
"does time to first task-specific read fall?").  The sentence's quantity is the TTE of
the *dispatched* sessions after 25 November, and the engagement block's raw does not
hold it:

* ``after_25_nov_tte`` is the TTE of ALL 60 sessions started on/after 25 November (the
  raw's own note says so); its max is 28 -- which is what the draft's derivation
  evaluates to, and what ``eng.tte_after_nov25_max`` registers.  It is not 2.
* No field of the raw identifies which of those sessions were dispatched: there is no
  dispatch flag and no per-session id in the raw, and the three ``session`` values in
  data/friction-events.json do not join to the engagement session files.  The
  dispatched subset is therefore not reconstructable from the tree at all.
* The TTFI quantities in the raw (ttfi_by_day, ttfi_valid) are a different metric --
  first *implementation*, not first *task-specific read* -- and range 6-99, so no TTFI
  quantity prints 2 either.

The measurement therefore has no value the raw supports: its registered value (2) is
not what its derivation computes (28), and the quantity the sentence actually asserts
is absent from the receipt.  It is removed from measurements, from claim c.tte_claim's
metrics and from protocol record p2.  The claim keeps ``eng.first_session_tte`` (21,
the sentence's first clause) and ``eng.tte_after_nov25_max`` (28, the in-tree maximum
the sentence's "1-2" conflicts with).  The paper is not touched; the conflict stays
visible to the gate instead of being registered as a number.

Stdlib only, plus ``research_gate.derive`` for the self-check.  Re-runnable and
deterministic: ``--check`` is a byte comparison.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SRC = Path("/home/user/projects/report-001")
DRAFT = REPO / "tmp" / "retrofit-drafts" / "report-001"
OUT = REPO / "examples" / "report-001"

#: The release manifest, at the publication root (as the draft's gate.json names it).
RELEASE = "release.json"

#: Source files copied byte-for-byte.  The first four are the renderings and the Lean
#: review record; the five data files are the frozen evidence the receipts hash.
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

#: Draft files carried over byte-for-byte.  gate.json's paths are all relative and
#: resolve inside the example; it carries no digests of its own.
VERBATIM_DRAFT_FILES = [
    "gate.json",
    "data/receipts.json",
    "data/references.json",
    "data/corrections.json",
    "data/renderings.json",
]

#: The one measurement the promotion removes (and why): see the module docstring.
REMOVED = "eng.tte_after_nov25_claim_max"


# --------------------------------------------------------------------------- helpers
def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def dump(doc) -> bytes:
    return (json.dumps(doc, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def fail(message: str) -> None:
    raise SystemExit(f"convert_report001: {message}")


def _numbers_of(doc: dict) -> list:
    """The measurement entries of a measurements document, flat."""
    if "blocks" not in doc:
        return []
    return [n for b in doc["blocks"] or [] for n in b.get("numbers") or []]


def _removed_element(x) -> bool:
    """True for the list element the draft holds at the removed id."""
    return x == REMOVED or (isinstance(x, dict) and x.get("id") == REMOVED)


def _only_removed(draft, new) -> bool:
    """True iff `new` can be obtained from `draft` by deleting REMOVED references.

    A list may lose elements, and every lost element must be the removal (the string
    id, or the object with that id); kept elements must themselves be only-removal
    diffs, in order.  Everything else -- keys, scalars, notes, values, derivations --
    must be unchanged.  No additions, no rewrites.
    """
    if type(draft) is not type(new):
        return False
    if isinstance(draft, dict):
        if set(draft) != set(new):
            return False
        return all(_only_removed(draft[k], new[k]) for k in draft)
    if isinstance(draft, list):
        i = 0
        for x in draft:
            if i < len(new) and _only_removed(x, new[i]):
                i += 1
            elif _removed_element(x):
                continue                        # the authorised deletion
            else:
                return False
        return i == len(new)
    return draft == new


def _check_only_removed(draft_doc: dict, new_doc: dict, rel: str) -> None:
    """The surgical contract: the emitted registry is the draft minus the removal."""
    if not _only_removed(draft_doc, new_doc):
        fail(f"{rel} differs from the draft beyond the {REMOVED} removal")
    draft_entries = (draft_doc.get("claims") or draft_doc.get("records")
                     or _numbers_of(draft_doc))
    if not any(_removed_element(x) for x in draft_entries):
        # the removal sits inside an entry (a metrics/measurements list), not as a
        # top-level element: check the entries' serialised form instead
        if REMOVED not in (DRAFT / rel).read_text(encoding="utf-8"):
            fail(f"{rel} did not mention {REMOVED}; nothing was removed")
        return
    # a top-level entry was removed: the new doc must no longer hold it
    if any(_removed_element(x) for x in
           (new_doc.get("claims") or new_doc.get("records") or _numbers_of(new_doc))):
        fail(f"{rel} still holds a {REMOVED} entry")


# --------------------------------------------------------------------------- registries
def measurements_doc() -> dict:
    doc = load(DRAFT / "data" / "measurements.json")
    for block in doc["blocks"]:
        block["numbers"] = [n for n in block.get("numbers") or []
                            if n.get("id") != REMOVED]
    return doc


def claims_doc() -> dict:
    doc = load(DRAFT / "data" / "claims.json")
    for claim in doc["claims"]:
        if REMOVED in (claim.get("metrics") or []):
            claim["metrics"] = [m for m in claim["metrics"] if m != REMOVED]
    return doc


def protocol_doc() -> dict:
    doc = load(DRAFT / "data" / "protocol.json")
    for record in doc["records"]:
        if REMOVED in (record.get("measurements") or []):
            record["measurements"] = [m for m in record["measurements"] if m != REMOVED]
    return doc


# --------------------------------------------------------------------------- release
def release_doc(draft_release: dict, digests: dict[str, str]) -> dict:
    """The draft's release manifest re-pinned over the example's own files."""
    files = [{"path": rel, "sha256": digest}
             for rel, digest in sorted(digests.items())
             if rel != RELEASE]
    return {
        "schema": draft_release["schema"],
        "revision": draft_release["revision"],
        "date": draft_release["date"],
        "supersedes": draft_release["supersedes"],
        "note": draft_release["note"],
        "files": files,
    }


# --------------------------------------------------------------------------- self-check
def self_check(files: dict[str, bytes]) -> None:
    """Refuse to publish an example that does not hold together."""
    from research_gate.derive import evaluate

    # -- the copied source bytes are the bytes the receipts hash
    receipts = load(DRAFT / "data" / "receipts.json")["receipts"]
    for receipt in receipts:
        want = receipt["sha256"]
        if receipt["path"] in files:
            got = sha256(files[receipt["path"]])
        else:
            # the one receipt whose file does not ship in the example: the typeset
            # PDF.  The receipt must still name the published bytes faithfully.
            if not (SRC / receipt["path"]).is_file():
                fail(f"receipt {receipt['id']}: {receipt['path']} is neither in the "
                     f"example nor in the source tree")
            got = sha256((SRC / receipt["path"]).read_bytes())
        if got != want:
            fail(f"receipt {receipt['id']}: the copied bytes hash to {got}, the "
                 f"receipt records {want}")

    # -- the three edited registries differ from the draft only by the removal
    for rel in ("data/measurements.json", "data/claims.json", "data/protocol.json"):
        draft_doc = load(DRAFT / rel)
        new_doc = json.loads(files[rel])
        _check_only_removed(draft_doc, new_doc, rel)
        if REMOVED.encode() in files[rel]:
            fail(f"{rel} still mentions {REMOVED}")

    # -- the verbatim files really are verbatim
    for rel in VERBATIM_DRAFT_FILES:
        if files[rel] != (DRAFT / rel).read_bytes():
            fail(f"{rel} is not byte-identical to the draft's copy")

    # -- gate.json wiring resolves inside the example
    manifest = json.loads(files["gate.json"])
    for name, rel in (manifest.get("renderings") or {}).items():
        if rel not in files:
            fail(f"gate.json rendering {name!r} names {rel}, which is not in the example")
    for key, rel in (manifest.get("registries") or {}).items():
        if rel not in files:
            fail(f"gate.json registry {key!r} names {rel}, which is not in the example")
    if (manifest.get("release") or {}).get("manifest") not in files:
        fail("gate.json's release.manifest is not in the example")

    # -- referential integrity after the removal
    meas = json.loads(files["data/measurements.json"])
    mids = {n["id"] for b in meas["blocks"] for n in b["numbers"]}
    if REMOVED in mids:
        fail("the removed measurement is still registered")
    if len(mids) != sum(len(b["numbers"]) for b in meas["blocks"]):
        fail("duplicate measurement ids")
    receipt_ids = {r["id"] for r in receipts}
    for b in meas["blocks"]:
        for n in b["numbers"]:
            if n.get("receipt") not in receipt_ids:
                fail(f"measurement {n['id']} names unknown receipt {n.get('receipt')!r}")
    claims = json.loads(files["data/claims.json"])["claims"]
    for claim in claims:
        for mid in claim.get("metrics") or []:
            if mid not in mids:
                fail(f"claim {claim['id']} cites unknown measurement {mid}")
    for record in json.loads(files["data/protocol.json"])["records"]:
        for mid in record.get("measurements") or []:
            if mid not in mids:
                fail(f"protocol record {record['id']} names unknown measurement {mid}")

    # -- the claim the fix is about: sentence, first clause and in-tree maximum survive
    c_tte = next((c for c in claims if c["id"] == "c.tte_claim"), None)
    if c_tte is None:
        fail("claim c.tte_claim is missing")
    draft_claims = load(DRAFT / "data" / "claims.json")["claims"]
    draft_tte = next(c for c in draft_claims if c["id"] == "c.tte_claim")
    if c_tte["text"] != draft_tte["text"]:
        fail("c.tte_claim's text was changed; the paper is not touched, neither is the claim")
    if c_tte["metrics"] != ["eng.first_session_tte", "eng.tte_after_nov25_max"]:
        fail(f"c.tte_claim's metrics are {c_tte['metrics']!r}, not the surviving pair")
    by_id = {n["id"]: n for b in meas["blocks"] for n in b["numbers"]}
    eng_raw = next(b["raw"] for b in meas["blocks"] if b["block"] == "engagement")
    if evaluate("raw.first_main.tte", eng_raw) != by_id["eng.first_session_tte"]["value"]:
        fail("eng.first_session_tte no longer derives from the block's raw")
    if evaluate("max(raw.after_25_nov_tte)", eng_raw) != by_id["eng.tte_after_nov25_max"]["value"]:
        fail("eng.tte_after_nov25_max no longer derives from the block's raw")
    if by_id["eng.tte_after_nov25_max"]["value"] == by_id["eng.first_session_tte"]["value"]:
        fail("sanity: the in-tree maximum equals the first session; the raw changed")

    # -- release manifest: pins exactly the example's files, and only them
    rel_doc = json.loads(files[RELEASE])
    want_files = [{"path": rel, "sha256": sha256(data)}
                  for rel, data in sorted(files.items()) if rel != RELEASE]
    if rel_doc.get("files") != want_files:
        fail("release.json does not pin exactly the example's files to their digests")
    draft_release = load(DRAFT / RELEASE)
    for key in ("schema", "revision", "date", "supersedes", "note"):
        if rel_doc.get(key) != draft_release.get(key):
            fail(f"release.json {key!r} is not the draft's")


# --------------------------------------------------------------------------- build
def build() -> dict[str, bytes]:
    files: dict[str, bytes] = {}

    for rel in SOURCE_FILES:
        if not (SRC / rel).is_file():
            fail(f"source file {rel} is not in {SRC}")
        files[rel] = (SRC / rel).read_bytes()

    for rel in VERBATIM_DRAFT_FILES:
        if not (DRAFT / rel).is_file():
            fail(f"draft file {rel} is not in {DRAFT}")
        files[rel] = (DRAFT / rel).read_bytes()

    files["data/measurements.json"] = dump(measurements_doc())
    files["data/claims.json"] = dump(claims_doc())
    files["data/protocol.json"] = dump(protocol_doc())

    digests = {rel: sha256(data) for rel, data in files.items()}
    files[RELEASE] = dump(release_doc(load(DRAFT / RELEASE), digests))

    self_check(files)
    return files


# --------------------------------------------------------------------------- main
def main(argv: list[str]) -> int:
    check_only = "--check" in argv[1:]
    if not SRC.is_dir():
        print(f"convert_report001: source {SRC} is not a directory", file=sys.stderr)
        return 2
    if not (DRAFT / "gate.json").is_file():
        print(f"convert_report001: draft {DRAFT} has no gate.json", file=sys.stderr)
        return 2
    try:
        files = build()
    except SystemExit as exc:
        print(str(exc), file=sys.stderr)
        return 2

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
            print(f"convert_report001: {len(drift)} file(s) differ from the conversion:")
            for line in drift:
                print("  " + line)
            return 1
        print(f"convert_report001: examples/report-001 is up to date ({len(files)} files)")
        return 0

    for rel, data in files.items():
        target = OUT / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    print(f"convert_report001: wrote {len(files)} file(s) to {OUT}")
    if drift:
        print(f"convert_report001: {len(drift)} file(s) changed:")
        for line in drift:
            print("  " + line)
    return 0


if __name__ == "__main__":
    sys.path.insert(0, str(REPO))
    sys.exit(main(sys.argv))
