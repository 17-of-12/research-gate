"""A small JSON Schema validator for the publication registries -- stdlib only.

Why not ``jsonschema``? Because a verifier that a fresh clone cannot run is not a
verifier someone will run, and this package's whole argument is that the check must be
cheap enough to survive. So this module implements exactly the subset of draft 2020-12
that ``gate.schema.json`` uses, and no more:

    type  required  properties  items  enum  oneOf  $ref (#/$defs/...)  minimum
    minItems  pattern

Every other keyword -- ``$schema``, ``$id``, ``title``, ``description``, and anything a
future draft or a future publication adds -- is **ignored**, deliberately. A schema that
treats an unknown keyword as an error makes the gate refuse to run against a newer
publication, and a gate that refuses to run gets deleted. The cost is that a typo in a
keyword name is silent; the benefit is forward compatibility, which is worth more here.

What it does not do, and does not pretend to: no ``allOf``/``anyOf``/``not``, no
``additionalProperties`` (so an unknown *field* in a registry is not rejected -- the
schema documents, the layers check), no ``$dynamicRef``, no format assertions, no remote
refs (``$ref`` must be ``#/$defs/Name`` inside this one file).

Two conventions:

* a failure's pointer is a JSON-pointer-ish path rooted at the document, e.g.
  ``/blocks/0/numbers/1/value``; the Result subject is ``<file>#<pointer>``;
* a schema defect (an unresolvable ``$ref``) is reported as a FAILED at the pointer where
  it was used, because a gate that cannot read its own schema is not a pass either.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from ..model import Publication
from ..status import Result, Status

LAYER = "schema"

SCHEMA_FILE = Path(__file__).with_name("gate.schema.json")

#: Registry name in gate.json -> ``$defs`` entry that describes its document.
REGISTRY_DEFS = {
    "receipts": "receipts_document",
    "measurements": "measurements_document",
    "claims": "claims_document",
    "references": "references_document",
    "corrections": "corrections_document",
    "protocol": "protocol_document",
    "hygiene": "hygiene_document",
}

RELEASE_DEF = "release_manifest"

_JSON_TYPES = {"object", "array", "string", "number", "integer", "boolean", "null"}


class SchemaError(Exception):
    """The schema itself is unusable. Reported as a FAILED, never silently ignored."""


# --------------------------------------------------------------------------- load
def load_schema(path: str | Path | None = None) -> dict:
    """Load gate.schema.json (or another schema file). Raises SchemaError if unusable."""
    p = Path(path) if path is not None else SCHEMA_FILE
    try:
        doc = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise SchemaError(f"{p}: schema could not be read as JSON: {exc!r}") from exc
    if not isinstance(doc, dict):
        raise SchemaError(f"{p}: schema root is {type(doc).__name__}, expected an object")
    if not isinstance(doc.get("$defs"), dict):
        raise SchemaError(f"{p}: schema has no '$defs' object")
    return doc


# --------------------------------------------------------------------------- primitives
def _type_name(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, (int, float)):
        return "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "array"
    if isinstance(value, dict):
        return "object"
    return type(value).__name__


def _type_ok(value: Any, expected: str) -> bool:
    if expected not in _JSON_TYPES:                    # unknown type keyword: ignore
        return True
    if expected == "object":
        return isinstance(value, dict)
    if expected == "array":
        return isinstance(value, list)
    if expected == "string":
        return isinstance(value, str)
    if expected == "boolean":
        return isinstance(value, bool)
    if expected == "null":
        return value is None
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return False
    if expected == "integer":
        return isinstance(value, int) or float(value).is_integer()
    return True                                        # "number"


def _same(a: Any, b: Any) -> bool:
    """Equality that does not let ``True`` equal ``1`` (Python's default)."""
    if isinstance(a, bool) != isinstance(b, bool):
        return False
    return a == b


def resolve_ref(ref: str, root: dict) -> dict | None:
    """Resolve ``#/$defs/Name`` (the only form this schema uses) or return None."""
    if not isinstance(ref, str) or not ref.startswith("#/"):
        return None
    node: Any = root
    for token in ref[2:].split("/"):
        token = token.replace("~1", "/").replace("~0", "~")
        if not isinstance(node, dict) or token not in node:
            return None
        node = node[token]
    return node if isinstance(node, dict) else None


def _join(pointer: str, token: Any) -> str:
    return f"{pointer}/{token}"


# --------------------------------------------------------------------------- validation
def validate_instance(instance: Any, schema: Any, root: dict | None = None,
                      pointer: str = "") -> list[tuple[str, str]]:
    """Validate ``instance`` against ``schema``; return ``[(json_pointer, message)]``."""
    if root is None:
        root = schema if isinstance(schema, dict) else {}
    failures: list[tuple[str, str]] = []
    if not isinstance(schema, dict) or not schema:
        return failures

    ref = schema.get("$ref")
    if isinstance(ref, str):
        target = resolve_ref(ref, root)
        if target is None:
            failures.append((pointer, f"schema error: unresolvable $ref {ref!r}"))
        else:
            failures.extend(validate_instance(instance, target, root, pointer))

    expected = schema.get("type")
    if isinstance(expected, str):
        if not _type_ok(instance, expected):
            failures.append((pointer, f"expected {expected}, got {_type_name(instance)}"
                                      f" ({instance!r})"))
            return failures
    elif isinstance(expected, list):
        if not any(_type_ok(instance, t) for t in expected if isinstance(t, str)):
            failures.append((pointer, f"expected one of {expected}, got "
                                      f"{_type_name(instance)} ({instance!r})"))
            return failures

    values = schema.get("enum")
    if isinstance(values, list) and values:
        if not any(_same(instance, v) for v in values):
            failures.append((pointer, f"{instance!r} is not one of {values}"))

    if isinstance(instance, str):
        pattern = schema.get("pattern")
        if isinstance(pattern, str):
            try:
                if re.search(pattern, instance) is None:
                    failures.append((pointer, f"{instance!r} does not match pattern "
                                              f"{pattern!r}"))
            except re.error as exc:                    # a broken pattern is a schema defect
                failures.append((pointer, f"schema error: pattern {pattern!r} does not "
                                          f"compile ({exc})"))

    if isinstance(instance, (int, float)) and not isinstance(instance, bool):
        minimum = schema.get("minimum")
        if isinstance(minimum, (int, float)) and not isinstance(minimum, bool):
            if instance < minimum:
                failures.append((pointer, f"{instance} is below the minimum {minimum}"))

    if isinstance(instance, list):
        min_items = schema.get("minItems")
        if isinstance(min_items, int) and not isinstance(min_items, bool):
            if len(instance) < min_items:
                failures.append((pointer, f"needs at least {min_items} item(s), has "
                                          f"{len(instance)}"))
        items = schema.get("items")
        if isinstance(items, dict):
            for i, element in enumerate(instance):
                failures.extend(validate_instance(element, items, root, _join(pointer, i)))
        elif isinstance(items, list):
            for i, element in enumerate(instance):
                if i < len(items):
                    failures.extend(validate_instance(element, items[i], root,
                                                      _join(pointer, i)))

    if isinstance(instance, dict):
        required = schema.get("required")
        if isinstance(required, list):
            for field in required:
                if isinstance(field, str) and field not in instance:
                    failures.append((_join(pointer, field),
                                     f"required field {field!r} is missing"))
        properties = schema.get("properties")
        if isinstance(properties, dict):
            for field, subschema in properties.items():
                if field in instance:
                    failures.extend(validate_instance(instance[field], subschema, root,
                                                      _join(pointer, field)))

    branches = schema.get("oneOf")
    if isinstance(branches, list) and branches:
        matches = 0
        branch_failures: list[list[tuple[str, str]]] = []
        for branch in branches:
            got = validate_instance(instance, branch, root, pointer)
            branch_failures.append(got)
            if not got:
                matches += 1
        if matches != 1:
            detail = (f"matched {matches} of {len(branches)} oneOf branches, expected "
                      f"exactly 1")
            if matches == 0:
                # name where each branch objected: the parent pointer alone is not
                # actionable for a document with two possible shapes
                named = [f"branch {i}: {'/' + got[0][0].lstrip('/') or '/'}: {got[0][1]}"
                         for i, got in enumerate(branch_failures) if got]
                if named:
                    detail += " -- " + "; ".join(named[:3])
            failures.append((pointer, detail))
    return failures


def validate_document(instance: Any, def_name: str, schema: dict | None = None,
                      pointer: str = "") -> list[tuple[str, str]]:
    """Validate a registry document against ``#/$defs/<def_name>``."""
    schema = schema if schema is not None else load_schema()
    target = resolve_ref(f"#/$defs/{def_name}", schema)
    if target is None:
        raise SchemaError(f"schema has no $defs/{def_name}")
    return validate_instance(instance, target, schema, pointer)


# --------------------------------------------------------------------------- layer check
def _read_json(path: Path) -> tuple[Any, str | None]:
    try:
        return json.loads(path.read_text(encoding="utf-8")), None
    except (OSError, ValueError) as exc:
        return None, f"{type(exc).__name__}: {exc}"


def _failures_to_results(rel: str, failures: list[tuple[str, str]]) -> list[Result]:
    return [Result(LAYER, f"{rel}#{pointer}", Status.FAILED, message,
                   {"document": rel, "pointer": pointer})
            for pointer, message in failures]


def check(publication: Publication, *, schema: dict | None = None,
          **_opts) -> list[Result]:
    """Check gate.json and every declared registry against gate.schema.json.

    Returns one Result per violation (FAILED), one VERIFIED per document that conforms,
    and UNAVAILABLE for a declared registry that is not in the tree. Never raises on a
    data defect; a broken *schema* is reported as FAILED with a schema-error message
    because there is no lower layer to catch it.
    """
    pub = publication
    try:
        schema = schema if schema is not None else load_schema()
    except SchemaError as exc:
        return [Result(LAYER, SCHEMA_FILE.name, Status.FAILED,
                       f"the schema itself is unusable: {exc}",
                       {"check": "schema"})]

    results: list[Result] = []

    def _validate(rel: str, doc: Any, def_name: str | None) -> None:
        try:
            failures = (validate_instance(doc, schema, schema) if def_name is None
                        else validate_document(doc, def_name, schema))
        except SchemaError as exc:
            results.append(Result(LAYER, rel, Status.FAILED,
                                  f"schema error while validating {rel}: {exc}",
                                  {"document": rel, "check": "schema"}))
            return
        if failures:
            results.extend(_failures_to_results(rel, failures))
        else:
            results.append(Result(
                LAYER, rel, Status.VERIFIED,
                f"{rel} conforms to gate.schema.json"
                + (f" ($defs/{def_name})" if def_name else ""),
                {"document": rel, "check": "schema",
                 "definition": def_name or "$"}))
        return

    # ---- the manifest itself
    _validate("gate.json", pub.manifest, None)

    # ---- every declared registry
    validated_docs = 0
    registries = pub.manifest.get("registries")
    if not isinstance(registries, dict):
        registries = {}
    for name, def_name in REGISTRY_DEFS.items():
        rel = registries.get(name)
        if not isinstance(rel, str) or not rel.strip():
            continue
        validated_docs += 1
        rel = rel.strip()
        path = pub.root / rel
        if not path.exists():
            results.append(Result(
                LAYER, rel, Status.UNAVAILABLE,
                f"gate.json names the {name} registry at {rel!r}, which is not in the tree: "
                f"it could not be validated (not a pass)",
                {"document": rel, "registry": name, "check": "presence"}))
            continue
        doc, error = _read_json(path)
        if error is not None:
            results.append(Result(LAYER, rel, Status.FAILED,
                                  f"{rel} is not readable JSON: {error}",
                                  {"document": rel, "registry": name,
                                   "check": "presence"}))
            continue
        _validate(rel, doc, def_name)

    # ---- the release manifest, when one is configured
    release = pub.manifest.get("release")
    rel_man = release.get("manifest") if isinstance(release, dict) else None
    if isinstance(rel_man, str) and rel_man.strip():
        validated_docs += 1
        rel_man = rel_man.strip()
        path = pub.root / rel_man
        if not path.exists():
            results.append(Result(LAYER, rel_man, Status.UNAVAILABLE,
                                  f"gate.json names a release manifest at {rel_man!r}, which "
                                  f"is not in the tree: it could not be validated",
                                  {"document": rel_man, "check": "presence"}))
        else:
            doc, error = _read_json(path)
            if error is not None:
                results.append(Result(LAYER, rel_man, Status.FAILED,
                                      f"{rel_man} is not readable JSON: {error}",
                                      {"document": rel_man, "check": "presence"}))
            else:
                _validate(rel_man, doc, RELEASE_DEF)

    if not validated_docs:
        results.append(Result(
            LAYER, "gate.json", Status.UNAVAILABLE,
            "gate.json declares no registries and no release manifest, so no registry "
            "document was validated: the manifest alone conforming is not a pass over "
            "the publication",
            {"check": "presence"}))
    return results