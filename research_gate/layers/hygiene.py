"""The hygiene layer: does the published tree disclose what it should not?

A gate checks whether a number is true. This checks whether the file that carries the
number is safe to publish. The two failures are unrelated, and a publication can be
perfectly verified and still leak an internal path, a hostname, an in-flight advisory
identifier, or a credential.

The layer is deterministic and offline: it applies literal regular expressions the
publication declares, to files the publication declares, and reports every match with the
author's own reason for forbidding it. It has no opinion about what *should* be
forbidden -- that judgement belongs to a person, and it is recorded in the registry so a
reader can disagree with it.

What it cannot do: it reads the current tree, not the repository history. A value deleted
in the latest commit is still in the history, and no layer of this package can see that.
History scrubbing is a pre-publication operation, not a check. docs/LAYERS.md says so at
the layer's section rather than leaving the omission to be discovered.

The hygiene registry itself is never scanned. It has to contain the patterns it forbids,
so scanning it would report the rule as a violation of the rule.

**That exclusion is a disclosure hole, and this layer now says so and closes it.** A registry that
is published carries its own patterns to the reader: forbidding `acme-internal.example` publishes
the string `acme-internal.example`. The same is true of a redaction script shipped beside the
tree, which must contain the values it substitutes. A publication that needs to forbid a *specific*
private value therefore declares it under `private_forbid` -- a rule file outside the publication
root, read at check time, never copied into the tree, and never echoed into the report (a match
prints the rule id and a redacted excerpt, not the pattern). A private file that resolves inside
the publication root is a `FAILED`, because that copy is published by definition.
"""
from __future__ import annotations

import re
from pathlib import Path

from ..model import Publication
from ..status import Result, Status

LAYER = "hygiene"
REGISTRY = "hygiene"

#: Where to look when the registry does not say. Registries are excluded by default
#: because several of them legitimately carry paths (a receipt's own `path`), and a
#: publication that wants them checked can ask by naming "registries" in `scan`.
DEFAULT_SCAN = ("renderings", "receipts")

SCAN_KINDS = ("renderings", "receipts", "registries", "globs")


def _registry(pub: Publication) -> dict | None:
    rel = (pub.manifest.get("registries") or {}).get(REGISTRY)
    if not isinstance(rel, str) or not rel.strip():
        return None
    path = pub.root / rel.strip()
    if not path.exists():
        return None
    import json

    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return doc if isinstance(doc, dict) else None


def _private_forbid(pub: Publication, doc: dict) -> tuple[list[dict], list[Result]]:
    """Rules held outside the published tree: forbid a value without naming it in public.

    The pattern text never appears in a Result, because a Result is printed and a report of a
    publication is itself publishable. Only the rule id, the reason and a redacted excerpt are
    reported.
    """
    block = doc.get("private_forbid")
    if block in (None, {}, []):
        return [], []
    if not isinstance(block, dict):
        return [], [Result(LAYER, "private_forbid", Status.FAILED,
                           "private_forbid must be an object naming a path and a reason",
                           {"check": "registry"})]
    raw_path = block.get("path")
    why = block.get("why")
    results: list[Result] = []
    if not isinstance(raw_path, str) or not raw_path.strip():
        return [], [Result(LAYER, "private_forbid", Status.FAILED,
                           "private_forbid names no path, so no private rule was applied -- and a "
                           "declared-but-empty private rule set is not a pass",
                           {"check": "registry"})]
    if not isinstance(why, str) or not why.strip():
        return [], [Result(LAYER, "private_forbid", Status.FAILED,
                           "private_forbid carries no reason; why a value may not be published is "
                           "the reviewable part of the declaration", {"check": "registry"})]
    path = Path(raw_path.strip()).expanduser()
    if not path.is_absolute():
        path = (pub.root / path)
    try:
        root = pub.root.resolve()
        resolved = path.resolve()
        inside = resolved == root or root in resolved.parents
    except OSError:
        resolved, inside = path, False
    if inside:
        return [], [Result(LAYER, "private_forbid", Status.FAILED,
                           "the private rule file resolves inside the publication root, so it is "
                           "published with the tree: a private rule that ships is a public rule",
                           {"check": "registry", "path": str(resolved)})]
    if not resolved.exists():
        return [], [Result(LAYER, "private_forbid", Status.UNAVAILABLE,
                           f"the private rule file does not exist ({resolved}); the rules it holds "
                           f"were not applied and nothing was searched for",
                           {"check": "presence"})]
    try:
        import json
        loaded = json.loads(resolved.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return [], [Result(LAYER, "private_forbid", Status.FAILED,
                           f"the private rule file could not be read as JSON ({exc})",
                           {"check": "read"})]
    if isinstance(loaded, list):
        loaded = {"forbid": loaded}
    if not isinstance(loaded, dict):
        return [], [Result(LAYER, "private_forbid", Status.FAILED,
                           "the private rule file is not an object with a forbid list",
                           {"check": "registry"})]
    private_rules, rule_results = _forbid_rules(loaded, echo=False)
    for rule in private_rules:
        rule["private"] = True
        rule["id"] = "private:" + str(rule["id"])
    return private_rules, results + rule_results


def _forbid_rules(doc: dict, echo: bool = True) -> tuple[list[dict], list[Result]]:
    rules: list[dict] = []
    results: list[Result] = []
    for i, entry in enumerate(doc.get("forbid") or []):
        if not isinstance(entry, dict):
            results.append(Result(LAYER, f"forbid[{i}]", Status.FAILED,
                                  "a forbid entry is not an object; the rule cannot be applied",
                                  {"check": "registry"}))
            continue
        pattern = entry.get("pattern")
        why = entry.get("why")
        shown = repr(pattern) if echo else f"forbid[{i}]"
        if not isinstance(pattern, str) or not pattern.strip():
            results.append(Result(LAYER, f"forbid[{i}]", Status.FAILED,
                                  "a forbid entry has no pattern; nothing can match",
                                  {"check": "registry"}))
            continue
        if not isinstance(why, str) or not why.strip():
            results.append(Result(LAYER, f"forbid[{i}]", Status.FAILED,
                                  f"forbid pattern {shown} carries no reason; a rule that "
                                  f"forbids without saying why cannot be reviewed", {"check": "registry"}))
            continue
        try:
            compiled = re.compile(pattern)
        except re.error as exc:
            results.append(Result(LAYER, f"forbid[{i}]", Status.FAILED,
                                  f"forbid pattern {shown} does not compile ({exc})",
                                  {"check": "registry"}))
            continue
        rules.append({"id": entry.get("id") or f"forbid[{i}]", "pattern": pattern,
                      "why": why, "re": compiled})
    return rules, results


def _targets(pub: Publication, doc: dict, registry_rel: str | None) -> tuple[list[Path], list[Result]]:
    kinds = doc.get("scan") or list(DEFAULT_SCAN)
    if not isinstance(kinds, list):
        kinds = list(DEFAULT_SCAN)
    unknown = [k for k in kinds if k not in SCAN_KINDS]
    results = [Result(LAYER, str(k), Status.FAILED,
                      f"unknown scan kind {k!r}; expected one of {list(SCAN_KINDS)}",
                      {"check": "registry"}) for k in unknown]
    seen: dict[Path, str] = {}

    def add(path: Path, why: str) -> None:
        path = path.resolve() if not path.is_absolute() else path
        try:
            rel = path.relative_to(pub.root.resolve())
        except ValueError:
            rel = path
        if registry_rel and Path(str(rel)) == Path(registry_rel):
            return
        seen.setdefault(Path(str(rel)), why)

    if "renderings" in kinds:
        for name, path in pub.renderings().items():
            add(path, f"rendering {name}")
    if "receipts" in kinds:
        for r in pub.receipts:
            p = r.get("path")
            if isinstance(p, str) and p.strip():
                add(pub.root / p.strip(), f"receipt {r.get('id')}")
    if "registries" in kinds:
        for name, rel in (pub.manifest.get("registries") or {}).items():
            if isinstance(rel, str) and rel.strip() and name != REGISTRY:
                add(pub.root / rel.strip(), f"registry {name}")
    for pattern in (doc.get("globs") or []):
        if not isinstance(pattern, str) or not pattern.strip():
            continue
        for path in sorted(pub.root.glob(pattern)):
            if path.is_file():
                add(path, f"glob {pattern}")
    return list(seen), results


def check(pub: Publication) -> list[Result]:
    doc = _registry(pub)
    if doc is None:
        return [Result(LAYER, REGISTRY, Status.UNAVAILABLE,
                       "no hygiene registry is declared, so no disclosure rule was applied; "
                       "a publication that has not said what it must not disclose has not "
                       "been checked for disclosure",
                       {"check": "configuration"})]

    rules, results = _forbid_rules(doc)
    private_rules, private_results = _private_forbid(pub, doc)
    rules = rules + private_rules
    results.extend(private_results)
    registry_rel = (pub.manifest.get("registries") or {}).get(REGISTRY)
    targets, target_results = _targets(pub, doc, registry_rel)
    results.extend(target_results)
    if not rules:
        results.append(Result(LAYER, REGISTRY, Status.UNAVAILABLE,
                              "the hygiene registry declares no usable forbid pattern, so "
                              "nothing was searched for", {"check": "configuration"}))
        return results

    allowed: dict[str, str] = {}
    for i, entry in enumerate(doc.get("allow") or []):
        if not isinstance(entry, dict):
            continue
        path = entry.get("path")
        why = entry.get("why")
        if isinstance(path, str) and path.strip() and isinstance(why, str) and why.strip():
            allowed[str(Path(path.strip()))] = why
        else:
            results.append(Result(LAYER, f"allow[{i}]", Status.FAILED,
                                  "an allow entry needs both a path and a reason; an exception "
                                  "without a reason is a FAILED", {"check": "registry"}))

    matched_paths: set[str] = set()
    for rel in targets:
        rel_s = str(rel)
        path = pub.root / rel_s
        if not path.exists():
            results.append(Result(LAYER, rel_s, Status.UNAVAILABLE,
                                  "the target named for scanning is not in the tree; it was "
                                  "not scanned (not a pass)", {"check": "presence"}))
            continue
        try:
            raw = path.read_bytes()
        except OSError as exc:
            results.append(Result(LAYER, rel_s, Status.UNAVAILABLE,
                                  f"could not be read ({exc}); it was not scanned",
                                  {"check": "read"}))
            continue
        if b"\x00" in raw[:4096]:
            results.append(Result(LAYER, rel_s, Status.UNAVAILABLE,
                                  "binary file; the forbid patterns are text patterns, so this "
                                  "file was not scanned", {"check": "binary"}))
            continue
        text = raw.decode("utf-8", errors="replace")
        hits: list[tuple[dict, int, str]] = []
        for rule in rules:
            for m in rule["re"].finditer(text):
                line_no = text.count("\n", 0, m.start()) + 1
                line = text.splitlines()[line_no - 1] if line_no - 1 < len(text.splitlines()) else ""
                hits.append((rule, line_no, line.strip()[:160]))
                break  # one hit per rule per file is enough to fail it, and keeps output small
        if not hits:
            results.append(Result(LAYER, rel_s, Status.VERIFIED,
                                  f"none of the {len(rules)} forbid patterns matched",
                                  {"check": "scan", "patterns": len(rules)}))
            continue
        matched_paths.add(rel_s)
        if rel_s in allowed:
            results.append(Result(LAYER, rel_s, Status.WAIVED,
                                  "allowed: " + allowed[rel_s] + " | matched "
                                  + ", ".join(sorted({h[0]['id'] for h in hits})),
                                  {"check": "scan", "target": rel_s}))
            continue
        for rule, line_no, line in hits:
            if rule.get("private"):
                excerpt = rule["re"].sub("[REDACTED]", line)
                results.append(Result(
                    LAYER, f"{rel_s}:{line_no}", Status.FAILED,
                    f"{rule['id']} matched: {rule['why']} | {excerpt!r} "
                    f"(the matched text is not printed: this report is publishable)",
                    {"check": "scan", "target": rel_s, "private": True, "line": line_no}))
            else:
                results.append(Result(
                    LAYER, f"{rel_s}:{line_no}", Status.FAILED,
                    f"{rule['id']} matched: {rule['why']} | {line!r}",
                    {"check": "scan", "target": rel_s, "pattern": rule["pattern"],
                     "line": line_no}))

    for path, why in allowed.items():
        if path not in matched_paths and path not in {str(t) for t in targets}:
            results.append(Result(LAYER, path, Status.FAILED,
                                  "the allow entry names a path that is not a scan target, so "
                                  "it excuses nothing", {"check": "stale-allow"}))
    return results
