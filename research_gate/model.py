"""The publication-independent data model.

A *publication* is a directory with a manifest. The manifest names its own layers and its
own files; nothing here knows what an "Engram" or a "table cell" is. The reference
publication (NR-001) and its retrofit targets (REPORT-002, REPORT-001) differ only in
what they put in the registry.

The chain, from the report this package was extracted from:

    raw observation -> receipt -> measurement -> statistic -> claim -> rendering
                                                              -> release

Each arrow is a layer in `research_gate.layers`. Each node is a registry entry:

    receipt.json      {"id", "path", "sha256", "kind", "note"}
    measurements.json {"id", "block", "value", "derivation", "renders", "receipt",
                       "unit", "denominator", "review"}      (denominator: the n behind a
                                                              percentage; required when the
                                                              value is rendered as %)
    claims.json       {"id", "text", "metrics", "context", "status_hint", "waiver"}
    corrections.json  {"id", "withdrawn", "replacement", "reason", "date", "scope"}
    protocol.json     {"records": [{"id", "rule", "pre_registered_before", "amended", ...}]}
    references.json   {"key", "kind", "title", "authors", "year", "identifier",
                       "evidence": [{"supports", "passage", "locator"}]}

`derivation` is a Python expression over the receipt's parsed fields. It is evaluated by
`research_gate.derive`, which refuses anything that is not a whitelisted AST -- a registry
that can execute arbitrary code is a registry that can lie about arithmetic.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .status import Coverage, Result, Status


class ManifestError(Exception):
    """The manifest is malformed. Never a status: a gate that cannot load is not a pass."""


@dataclass
class Measurement:
    id: str
    value: Any
    derivation: str | None
    renders: list[str]
    block: str
    receipt: str | None = None
    unit: str | None = None
    denominator: float | None = None
    bounded_by: str | list[str] | None = None
    review: str | None = None          # reason this needs human judgement, if it does
    context: str | None = None         # the experiment this number belongs to
    kind: str | None = None            # e.g. "interval", "p"
    point: float | None = None         # for an interval, the point estimate
    per_seed: list | None = None       # per-seed values behind a mean
    exploratory: bool = False          # not tied to a pre-registered rule
    raw: dict = field(default_factory=dict)   # the receipt fields the derivation reads

    @classmethod
    def from_dict(cls, block: str, d: dict, raw: dict | None = None) -> "Measurement":
        _require(d, "id", f"measurements[{block}]")
        _require(d, "value", f"measurement {d.get('id')!r}")
        render = d.get("render", d.get("renders"))
        if render is None:
            renders: list[str] = []
        elif isinstance(render, str):
            renders = [render]          # a scalar render is ONE rendering, not a char list
        else:
            renders = list(render)
        return cls(
            id=d["id"], value=d["value"], derivation=d.get("derivation"),
            renders=renders,
            block=block, receipt=d.get("receipt"), unit=d.get("unit"),
            denominator=d.get("denominator", d.get("denom")),
            bounded_by=d.get("bounded_by"),
            review=d.get("review"), context=d.get("context"), kind=d.get("kind"),
            point=d.get("point"), per_seed=d.get("per_seed"),
            exploratory=bool(d.get("exploratory")),
            raw=dict(raw or {}),
        )


@dataclass
class Claim:
    id: str
    text: str
    metrics: list[str] = field(default_factory=list)
    context: str | None = None
    waiver: str | None = None
    where: list[str] = field(default_factory=list)   # renderings that must carry it

    @classmethod
    def from_dict(cls, d: dict) -> "Claim":
        _require(d, "id", "claims[]")
        _require(d, "text", f"claim {d.get('id')!r}")
        return cls(id=d["id"], text=d["text"], metrics=list(d.get("metrics") or []),
                   context=d.get("context"), waiver=d.get("waiver"),
                   where=list(d.get("where") or []))


@dataclass
class Correction:
    id: str
    withdrawn: list[str]
    replacement: str | None
    reason: str
    date: str | None = None
    scope: str = "claim"

    @classmethod
    def from_dict(cls, d: dict) -> "Correction":
        _require(d, "id", "corrections[]")
        return cls(id=d["id"], withdrawn=list(d.get("withdrawn") or []),
                   replacement=d.get("replacement"), reason=d.get("reason", ""),
                   date=d.get("date"), scope=d.get("scope", "claim"))


@dataclass
class Reference:
    key: str
    kind: str                       # arxiv | repo | dataset | standard
    title: str
    authors: list[str]
    year: int | None
    identifier: str
    evidence: list[dict] = field(default_factory=list)   # [{supports, passage, locator}]

    @classmethod
    def from_dict(cls, d: dict) -> "Reference":
        _require(d, "key", "references[]")
        return cls(key=d["key"], kind=d.get("kind", "other"), title=d.get("title", ""),
                   authors=list(d.get("authors") or []), year=d.get("year"),
                   identifier=d.get("identifier", ""),
                   evidence=list(d.get("evidence") or []))


@dataclass
class Publication:
    """A publication as the gate sees it: a manifest plus registries plus files."""
    root: Path
    manifest: dict
    receipts: list[dict]
    measurements: list[Measurement]
    claims: list[Claim]
    corrections: list[Correction]
    references: list[Reference]
    protocol: list[dict]

    @property
    def id(self) -> str: return self.manifest.get("id", self.root.name)
    @property
    def title(self) -> str: return self.manifest.get("title", "")
    @property
    def revision(self): return self.manifest.get("revision")
    @property
    def layers(self) -> list[str]: return list(self.manifest.get("layers") or [])

    @property
    def release(self) -> dict:
        return dict(self.manifest.get("release") or {})

    @property
    def supersedes(self) -> list:
        return list(self.manifest.get("supersedes") or [])

    def renderings(self) -> dict[str, Path]:
        return {name: (self.root / rel) for name, rel in
                (self.manifest.get("renderings") or {}).items()}

    def measurement(self, mid: str) -> Measurement | None:
        return next((m for m in self.measurements if m.id == mid), None)

    def by_id(self) -> dict[str, Measurement]:
        return {m.id: m for m in self.measurements}


def _require(d: dict, key: str, where: str):
    """A registry entry missing a hard field is a manifest error, not a traceback."""
    if not isinstance(d, dict):
        raise ManifestError(f"{where}: expected an object, got {type(d).__name__}")
    if key not in d or d[key] in (None, ""):
        raise ManifestError(f"{where}: required field {key!r} is missing")
    return d[key]


def _load(path: Path, default):
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ManifestError(f"{path}: not valid JSON ({exc})") from exc


def load_publication(root: str | Path) -> Publication:
    """Load a publication directory. Missing optional registries are empty, not errors.

    A missing *required* file (the manifest, or a rendering it names) raises
    ManifestError, because a gate that silently checks nothing is worse than no gate.
    """
    root = Path(root)
    man_path = root / "gate.json"
    if not man_path.exists():
        raise ManifestError(f"{root}: no gate.json (a publication manifest is required)")
    manifest = _load(man_path, None)
    if not isinstance(manifest, dict):
        raise ManifestError(f"{man_path}: manifest must be an object")
    if not manifest.get("id"):
        raise ManifestError(f"{man_path}: manifest needs an 'id'")

    reg = manifest.get("registries")
    if not isinstance(reg, dict):
        example = '{"measurements": "data/measurements.json"}'
        raise ManifestError(f"{man_path}: manifest needs a 'registries' object naming "
                            f"the files (e.g. {example})")

    def named(key: str):
        rel = reg.get(key)
        if not rel:
            return None
        path = root / rel
        if not path.exists():
            # A typo in a registry path used to collapse the layer to "nothing to check"
            # and report UNAVAILABLE. A named file that is not there is a manifest error.
            raise ManifestError(f"{man_path}: registry {key!r} names {rel}, which does not exist")
        loaded = _load(path, None)
        # JSON `null` and a bare list are broken files, not empty registries. Coerced to {}
        # they made every layer that reads them return nothing, which then read as a clean
        # report (the layers now report UNAVAILABLE, but a reader still needs the reason).
        if loaded is None:
            empty = '{"blocks": []}'
            raise ManifestError(f"{man_path}: registry {key!r} ({rel}) holds null; an empty "
                                f"registry is {empty} or [], and null is a broken file")
        if not isinstance(loaded, (dict, list)):
            raise ManifestError(f"{man_path}: registry {key!r} ({rel}) holds a "
                                f"{type(loaded).__name__}; a registry is an object or a list")
        return loaded

    raw_meas = named("measurements") or {}
    measurements: list[Measurement] = []
    if isinstance(raw_meas, dict) and "blocks" in raw_meas:
        for block in raw_meas["blocks"]:
            raw = block.get("raw") or {}
            for num in block.get("numbers") or block.get("measurements") or []:
                measurements.append(Measurement.from_dict(block.get("block", "?"), num, raw))
    elif isinstance(raw_meas, dict) and "measurements" in raw_meas:
        for num in raw_meas["measurements"]:
            measurements.append(Measurement.from_dict(num.get("block", "?"), num,
                                                      num.get("raw") or {}))
    elif isinstance(raw_meas, list):
        for num in raw_meas:
            measurements.append(Measurement.from_dict(num.get("block", "?"), num,
                                                      num.get("raw") or {}))

    claims_raw = named("claims") or {}
    claims = [Claim.from_dict(d) for d in (claims_raw.get("claims")
                                           if isinstance(claims_raw, dict) else []) or []]
    corr_raw = named("corrections") or {}
    corrections = [Correction.from_dict(d) for d in (corr_raw.get("corrections")
                                                    if isinstance(corr_raw, dict) else []) or []]
    ref_raw = named("references") or {}
    refs = [Reference.from_dict(d) for d in (ref_raw.get("references")
                                             if isinstance(ref_raw, dict) else []) or []]
    proto_raw = named("protocol") or {}
    proto_records = (proto_raw.get("records") if isinstance(proto_raw, dict) else []) or []
    if isinstance(proto_records, dict):
        raise ManifestError("protocol: 'records' must be a list, not an object (it was "
                            "silently coerced to a list of its keys)")
    protocol = list(proto_records)
    receipts_raw = named("receipts") or {}
    receipts = list((receipts_raw.get("receipts") if isinstance(receipts_raw, dict)
                     else receipts_raw) or [])

    pub = Publication(root=root, manifest=manifest, receipts=receipts,
                      measurements=measurements, claims=claims, corrections=corrections,
                      references=refs, protocol=protocol)
    for name, path in pub.renderings().items():
        if not path.exists():
            raise ManifestError(f"{man_path}: rendering {name!r} names {path}, which does "
                                f"not exist")
    return pub
