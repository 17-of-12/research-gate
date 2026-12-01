"""The protocol layer: is every pre-registered rule recorded, and is it *visible*?

The layer answers a structural question and refuses to answer a scientific one.

Structural, and therefore deterministic:

* every protocol record carries an ``id``, a ``rule`` and ``pre_registered_before`` -- a
  description of what had *not yet been measured* when the rule was fixed. A record
  without it is not a pre-registration, it is a retrospective description.
* an amended record carries the amendment text, a boolean
  ``amended_before_measurement`` and a ``date``. An amendment with no date cannot be
  ordered against the measurements it governs.
* every registered measurement either traces to a protocol record or is marked
  exploratory. A number that traces to nothing is not necessarily wrong; it is
  *unattributable*, and the reader deserves to know which numbers those are.

Not structural, and therefore never VERIFIED or FAILED here:

* whether the rule actually preceded the measurement, and whether it was a good rule.
  The gate can read a field that says so; it cannot check a field's truth. That is why
  an **internal** record -- ``public: false``, or no ``public`` field, which defaults to
  false -- is REVIEW_REQUIRED with an explicit reason: the decision record is not
  published, so the reader cannot verify that the rule preceded the measurement. This is
  exactly the NR-001 situation (the decision record lived in a private tree; the
  manuscript described it), and the gate must surface it rather than pass it.
* an amendment declared as *after* the measurement (``amended_before_measurement:
  false``) is REVIEW_REQUIRED, not FAILED. Moving a goalpost is not a formatting error;
  it is a scientific problem a reader has to weigh, and a gate that turned it into a
  hard failure would simply teach authors to stop recording amendments.

Statuses produced here:

    VERIFIED          the record's structure is complete and public; a measurement
                      traces to a named record (linkage only -- never that the rule is
                      right or that it came first)
    FAILED            a required field is missing, an amendment lacks its date or flag,
                      or a record id is duplicated
    REVIEW_REQUIRED   internal (unpublished) pre-registration; a post-hoc amendment; a
                      measurement that traces to no rule and is not exploratory
    UNAVAILABLE       the registry holds no records at all, so pre-registration was not
                      configured (never a pass)
"""
from __future__ import annotations

import json

from ..model import Publication
from ..status import Result, Status

LAYER = "protocol"

REQUIRED_FIELDS = ("id", "rule", "pre_registered_before")

#: The reason attached to every unpublished record. Quoted in docs/SCHEMA.md.
INTERNAL_REASON = ("internal pre-registration: the decision record is not published, so "
                   "the reader cannot verify that the rule preceded the measurement")

#: Record fields that name the measurements a rule governs. ``measurements`` is the
#: documented one; the others are accepted so a retrofit publication need not be renamed.
MEASUREMENT_KEYS = ("measurements", "metrics", "covers", "applies_to")


def _nonempty(value) -> bool:
    return isinstance(value, str) and value.strip() != ""


def _record_ids(record: dict) -> list[str]:
    """Measurement ids a protocol record claims to govern."""
    out: list[str] = []
    rid = record.get("id")
    if _nonempty(rid):
        out.append(rid.strip())
    for key in MEASUREMENT_KEYS:
        value = record.get(key)
        if isinstance(value, str):
            out.append(value.strip())
        elif isinstance(value, (list, tuple)):
            out.extend(str(v).strip() for v in value if str(v).strip())
    return out


def _exploratory_measurements(pub: Publication) -> set[str]:
    """Measurement ids the publication marks as exploratory (no rule governs them).

    ``model.Measurement`` keeps only ``review``; an ``exploratory: true`` flag (or a
    ``kind: "exploratory"``) is read from the raw registry rather than added to the data
    model, so this layer stays inside its own files. A measurement with a ``review`` note
    is treated as exploratory too: the publication has already said it needs judgement.
    """
    out = {m.id for m in pub.measurements if _nonempty(m.review)}
    rel = ((pub.manifest.get("registries") or {}).get("measurements"))
    if not rel:
        return out
    try:
        doc = json.loads((pub.root / rel).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return out
    blocks = []
    if isinstance(doc, dict) and isinstance(doc.get("blocks"), list):
        blocks = doc["blocks"]
    elif isinstance(doc, dict) and isinstance(doc.get("measurements"), list):
        blocks = [{"numbers": doc["measurements"]}]
    elif isinstance(doc, list):
        blocks = [{"numbers": doc}]
    for block in blocks:
        if not isinstance(block, dict):
            continue
        for num in (block.get("numbers") or block.get("measurements") or []):
            if not isinstance(num, dict) or not _nonempty(num.get("id")):
                continue
            if num.get("exploratory") is True or str(num.get("kind", "")).lower() == \
                    "exploratory":
                out.add(str(num["id"]).strip())
    return out


def _check_record(index: int, record, seen: dict, results: list[Result]) -> None:
    if not isinstance(record, dict):
        results.append(Result(LAYER, f"record#{index}", Status.FAILED,
                              f"protocol record #{index} is {type(record).__name__}, not an "
                              f"object with id/rule/pre_registered_before",
                              {"record_index": index}))
        return

    rid = record.get("id")
    subject = rid.strip() if _nonempty(rid) else f"record#{index}"
    evidence = {"record": subject, "record_index": index, "check": "structure"}

    missing = [f for f in REQUIRED_FIELDS if not _nonempty(record.get(f))]
    if missing:
        results.append(Result(
            LAYER, subject, Status.FAILED,
            f"protocol record {subject!r} is missing {missing}: "
            + ("pre_registered_before must describe what had not yet been measured, "
               "otherwise the record is a retrospective description"
               if "pre_registered_before" in missing else
               "a record needs an id and a stated rule"),
            {**evidence, "missing": missing}))
    else:
        results.append(Result(
            LAYER, subject, Status.VERIFIED,
            f"protocol record {subject!r} carries id, rule and pre_registered_before "
            f"(structure only: whether the rule preceded the measurement is attested by "
            f"the authors, not provable by the gate)",
            evidence))

    if _nonempty(rid):
        key = rid.strip()
        if key in seen:
            results.append(Result(
                LAYER, key, Status.FAILED,
                f"protocol record id {key!r} is used by record #{seen[key]} and record "
                f"#{index}; a measurement cannot be traced to a unique rule",
                {**evidence, "check": "duplicate"}))
        else:
            seen[key] = index

    # ---- publication: absent means private, and private is REVIEW_REQUIRED, not a pass
    public = record.get("public", False)
    if public is not True:
        results.append(Result(
            LAYER, f"{subject}#publication", Status.REVIEW_REQUIRED,
            f"{INTERNAL_REASON} (record {subject!r}; public={public!r})",
            {**evidence, "check": "public", "public": public}))

    # ---- amendment: complete, dated, and declared before or after the measurement
    amended = record.get("amended")
    if amended is None or amended is False:
        return
    if not isinstance(amended, bool):
        results.append(Result(
            LAYER, f"{subject}#amendment", Status.FAILED,
            f"protocol record {subject!r} has amended={amended!r}, which is "
            f"not a boolean: whether a rule changed cannot be read from a non-boolean",
            {**evidence, "check": "amendment"}))
        return
    amendment_missing = []
    if not _nonempty(record.get("amendment")):
        amendment_missing.append("amendment")
    if not isinstance(record.get("amended_before_measurement"), bool):
        amendment_missing.append("amended_before_measurement")
    if not _nonempty(record.get("date")):
        amendment_missing.append("date")
    if amendment_missing:
        results.append(Result(
            LAYER, f"{subject}#amendment", Status.FAILED,
            f"protocol record {subject!r} declares an amendment but is missing "
            f"{amendment_missing}: an amendment without its text, its ordering against "
            f"the measurement, and a date cannot be checked by a reader",
            {**evidence, "check": "amendment", "missing": amendment_missing}))
        return
    if record["amended_before_measurement"] is False:
        results.append(Result(
            LAYER, f"{subject}#amendment", Status.REVIEW_REQUIRED,
            f"protocol record {subject!r} declares an amendment dated {record['date']!r} "
            f"that followed the measurement (amended_before_measurement=false): a post-hoc "
            f"rule change is a scientific problem, not a formatting one -- the reader must "
            f"weigh whether the result it governs survives it",
            {**evidence, "check": "amendment", "date": record.get("date")}))
    else:
        results.append(Result(
            LAYER, f"{subject}#amendment", Status.VERIFIED,
            f"protocol record {subject!r} declares an amendment dated {record['date']!r} "
            f"recorded as preceding the measurement (structure only)",
            {**evidence, "check": "amendment", "date": record.get("date")}))


def check(publication: Publication, **_opts) -> list[Result]:
    """Check the protocol registry. Never raises on a data defect."""
    pub = publication
    results: list[Result] = []
    records = pub.protocol

    if records is None or not isinstance(records, (list, tuple)):
        results.append(Result(LAYER, "protocol", Status.FAILED,
                              f"the protocol registry's 'records' is "
                              f"{type(records).__name__}, expected a list",
                              {"check": "structure"}))
        records = []

    if not records:
        results.append(Result(
            LAYER, "protocol", Status.UNAVAILABLE,
            "the protocol registry holds no records: pre-registration was not configured "
            "for this publication, so no rule can be checked against a measurement (this "
            "is not a pass)",
            {"check": "structure"}))

    seen: dict[str, int] = {}
    for i, record in enumerate(records):
        _check_record(i, record, seen, results)

    # ---- measurement coverage: every number traces to a rule, or is marked exploratory
    governed: set[str] = set()
    for record in records:
        if isinstance(record, dict):
            governed.update(_record_ids(record))
    exploratory = _exploratory_measurements(pub)

    for meas in pub.measurements:
        mid = str(meas.id).strip()
        if mid in governed:
            record_id = next((str(r.get("id")).strip() for r in records
                              if isinstance(r, dict) and mid in _record_ids(r)
                              and _nonempty(r.get("id"))), mid)
            results.append(Result(
                LAYER, f"measurement:{mid}", Status.VERIFIED,
                f"measurement {mid!r} traces to protocol record {record_id!r} (linkage "
                f"only: the gate confirms the rule names the number, not that the rule is "
                f"right or that it came first)",
                {"measurement": mid, "record": record_id, "check": "coverage"}))
        elif mid in exploratory:
            results.append(Result(
                LAYER, f"measurement:{mid}", Status.REVIEW_REQUIRED,
                f"measurement {mid!r} is marked exploratory: no pre-registered rule "
                f"governs it, which is legitimate for an exploratory number and must be "
                f"read as such -- no confirmation of a hypothesis, no rule to have "
                f"preceded it",
                {"measurement": mid, "check": "coverage", "exploratory": True}))
        else:
            results.append(Result(
                LAYER, f"measurement:{mid}", Status.REVIEW_REQUIRED,
                f"measurement {mid!r} (block {meas.block!r}) appears in no protocol record "
                f"and is not marked exploratory: not every number traces to a rule, and "
                f"the reader cannot tell whether this one does",
                {"measurement": mid, "check": "coverage", "exploratory": False}))
    return results