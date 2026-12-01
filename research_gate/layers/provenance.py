"""Layer: provenance -- does the evidence exist, hash as recorded, and cover the
measurements that claim it?

Three questions, and the distinctions between the answers are the whole point:

    VERIFIED         the receipt's file exists, is readable, and hashes to the
                     recorded sha256
    FAILED           the file exists but hashes to something else (the evidence
                     changed under a frozen claim), or the receipt entry cannot
                     say what evidence it means
    UNAVAILABLE      the file the receipt names is not there (the evidence is
                     inaccessible -- which is not the same as the evidence being
                     wrong, so this must not block a release)
    UNBOUND          a measurement names no receipt at all: a printed number with
                     nothing behind it
    REVIEW_REQUIRED  a measurement names no receipt and the registry says why
                     (`review`); a human must decide whether that is acceptable
    WAIVED           a receipt records `"sha256": null` together with a `waiver`
                     (a third-party corpus whose bytes cannot be redistributed)

A measurement that names a receipt missing from `receipts.json` is FAILED
(dangling provenance), never UNAVAILABLE: the registry contradicts itself, which
the gate can read, instead of naming evidence it merely cannot reach. A null hash
with no waiver is FAILED, because an unexplained waiver is a silent exception.

A bound measurement's provenance result mirrors the status of the receipt it names
(VERIFIED / FAILED / UNAVAILABLE / WAIVED), so coverage counts the numbers that
depend on unobtainable evidence as unobtainable rather than as passes. For a
redistribution-restricted receipt the waiver's reason is printed on the
measurement too, so no waiver is ever silent.

Nothing in this module reads the research claim, the manuscript or the statistics.
It answers only: is the chain of custody intact?
"""
from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

from ..model import Publication
from ..status import Result, Status

LAYER = "provenance"

_CHUNK = 1 << 20


def _digest(path: Path) -> str:
    """sha256 of a file, streamed (receipts may be large)."""
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(_CHUNK), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _resolve(publication: Publication, declared: str) -> Path:
    path = Path(declared)
    return path if path.is_absolute() else publication.root / path


def _subject(receipt: Any, index: int) -> str:
    if isinstance(receipt, dict):
        rid = receipt.get("id")
        if isinstance(rid, str) and rid.strip():
            return rid
        path = receipt.get("path")
        if isinstance(path, str) and path.strip():
            return path
    return f"<receipt#{index}>"


def _check_receipt(publication: Publication, receipt: Any, index: int) -> Result:
    subject = _subject(receipt, index)
    if not isinstance(receipt, dict):
        return Result(LAYER, subject, Status.FAILED,
                      f"receipt entry is a {type(receipt).__name__}, not an object")

    declared_path = receipt.get("path")
    recorded = receipt.get("sha256")
    waiver = receipt.get("waiver")

    # --- redistribution-restricted evidence: the hash is deliberately null -------
    if recorded is None:
        if not (isinstance(waiver, str) and waiver.strip()):
            return Result(
                LAYER, subject, Status.FAILED,
                "sha256 is null and no 'waiver' says why the bytes are withheld; an "
                "unexplained waiver is a silent exception",
                evidence={"path": declared_path, "sha256": None})
        reason = waiver.strip()
        evidence = {"path": declared_path, "sha256": None, "waiver": reason}
        note = "hash waived, and the bytes are not in the tree"
        if isinstance(declared_path, str) and declared_path.strip():
            path = _resolve(publication, declared_path)
            try:
                observed = _digest(path)
            except OSError:
                pass
            else:
                evidence["observed_sha256"] = observed
                note = f"hash waived; file present and hashes to {observed}"
        return Result(LAYER, subject, Status.WAIVED,
                      f"{declared_path or '(no path)'}: {note} -- {reason}",
                      evidence=evidence)

    # --- a recorded hash needs a path and a file ---------------------------------
    if not (isinstance(declared_path, str) and declared_path.strip()):
        return Result(LAYER, subject, Status.FAILED,
                      "receipt records a sha256 but no 'path'; there is nothing to hash",
                      evidence={"sha256": recorded})
    path = _resolve(publication, declared_path)
    if not path.exists():
        return Result(LAYER, subject, Status.UNAVAILABLE,
                      f"{declared_path}: not present under {publication.root} "
                      f"(the evidence is inaccessible, not wrong)",
                      evidence={"path": declared_path, "sha256": recorded})
    if not path.is_file():
        return Result(LAYER, subject, Status.UNAVAILABLE,
                      f"{declared_path}: exists but is not a regular file, so it "
                      f"cannot be hashed",
                      evidence={"path": declared_path, "sha256": recorded})
    try:
        observed = _digest(path)
    except OSError as exc:
        return Result(LAYER, subject, Status.UNAVAILABLE,
                      f"{declared_path}: exists but cannot be read ({exc})",
                      evidence={"path": declared_path, "sha256": recorded})

    expected = recorded.strip().lower() if isinstance(recorded, str) else recorded
    evidence = {"path": declared_path, "recorded": recorded, "observed": observed}
    if isinstance(expected, str) and observed == expected:
        return Result(LAYER, subject, Status.VERIFIED,
                      f"{declared_path}: sha256 {observed[:16]}... matches the recorded "
                      f"digest", evidence=evidence)
    return Result(LAYER, subject, Status.FAILED,
                  f"{declared_path}: recorded sha256 {recorded!r} but the file hashes to "
                  f"{observed}", evidence=evidence)


def _check_binding(measurement, receipts: dict[str, Result]) -> Result:
    """Does this measurement name evidence, and is that evidence known?"""
    mid = measurement.id
    rid = measurement.receipt
    if not (isinstance(rid, str) and rid.strip()):
        if measurement.review:
            return Result(LAYER, mid, Status.REVIEW_REQUIRED,
                          f"no receipt bound; review requested: {measurement.review}",
                          evidence={"receipt": None})
        return Result(LAYER, mid, Status.UNBOUND,
                      "no receipt bound; a value with no provenance cannot be checked",
                      evidence={"receipt": None})

    bound = receipts.get(rid)
    if bound is None:
        known = ", ".join(sorted(receipts)[:8]) or "(none declared)"
        return Result(LAYER, mid, Status.FAILED,
                      f"names receipt {rid!r}, which is not in receipts.json (known: "
                      f"{known}); dangling provenance",
                      evidence={"receipt": rid})
    # The measurement inherits the receipt's outcome: its provenance is exactly as
    # good as the evidence it points at, and a waiver stays visible here.
    return Result(LAYER, mid, bound.status,
                  f"bound to receipt {rid!r}, which is {bound.status.value}: {bound.detail}",
                  evidence={"receipt": rid, "receipt_status": bound.status.value})


def check(publication: Publication) -> list[Result]:
    """One Result per receipt, then one per measurement that does or does not bind one.

    Never raises for a data defect: a missing file, a changed hash, a dangling
    reference and an unexplained waiver are all Results, not exceptions.
    """
    results: list[Result] = []
    receipts: dict[str, Result] = {}
    for index, receipt in enumerate(publication.receipts):
        result = _check_receipt(publication, receipt, index)
        results.append(result)
        if isinstance(receipt, dict):
            rid = receipt.get("id")
            if isinstance(rid, str) and rid.strip():
                if rid in receipts:
                    # Two files under one id, first wins: every measurement bound to that id
                    # then reports against a receipt the author may not have meant, and the
                    # duplicate can carry the waiver the real one lacks. Measurements and
                    # references already fail a duplicate id; receipts did not.
                    results.append(Result(
                        LAYER, rid, Status.FAILED,
                        f"duplicate receipt id: 2 rows declare {rid!r}; a measurement bound "
                        f"to it cannot say which file it was checked against"))
                else:
                    receipts[rid] = result
    for measurement in publication.measurements:
        results.append(_check_binding(measurement, receipts))
    return results