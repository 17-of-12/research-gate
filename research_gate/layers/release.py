"""The release layer: is the thing that was published the thing that is here?

A release manifest is a list of paths and sha256 digests, plus a revision and a tag. The
check is mechanical: for every listed file, does it exist and hash to the recorded value?
Three statuses fall out of that, and the distinction between them matters:

    VERIFIED     the file is present and hashes correctly
    FAILED       the digest disagreed, or the manifest itself is wrong (an unparseable
                 release manifest, a path that escapes the publication root, a revision
                 that does not match gate.json, a superseded revision nobody can retrieve)
    UNAVAILABLE  the file is not in the tree at all -- it may be large and excluded, or
                 the clone may be partial; the gate cannot say the release is wrong

Two checks are judgement rather than arithmetic and are reported as REVIEW_REQUIRED:

* a file that sits under a directory the manifest controls but is not listed. Unchanged
  files are fine to omit, so an unlisted file is not automatically wrong -- but a reader
  cannot tell an omitted-because-unchanged file from a new, unreviewed one, and only the
  author can. One result per unlisted file, named, so the author can either list it or
  say why not.
* nothing. That is the whole list: everything else here is deterministic.

A superseded revision must be retrievable from the release manifest (a tag, or an
archived file). A correction that deletes the thing it corrects is not a correction, and
the check for it is a FAILED rather than a warning because there is no reading under
which it is acceptable.

A publication with no ``release`` block gets one UNAVAILABLE result naming that release
verification was not configured. It is not a pass: the gate was told nothing to check,
and a silent absence would read as a green result.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from ..model import Publication
from ..status import Result, Status

LAYER = "release"

HEX64 = "0123456789abcdef"

#: Directories never treated as release-controlled content, and never scanned.
SKIP_DIRS = {".git", ".gate-cache", "__pycache__", ".pytest_cache", ".mypy_cache", ".venv"}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


#: A path component that names a revision: "1", "v2", "2026.12".
REVISH = re.compile(r"^v?\d+(?:[-_.]\d+)*$")


def _strip_v(token: str) -> str:
    return token[1:] if token[:1] in "vV" and token[1:2].isdigit() else token


def _valid_digest(value) -> bool:
    return isinstance(value, str) and len(value) == 64 and \
        all(c in HEX64 for c in value.lower())


def _rel_safe(rel: str) -> Path | None:
    """The manifest path as a relative Path, or None if it escapes the publication root."""
    if not isinstance(rel, str) or not rel.strip():
        return None
    p = Path(rel)
    if p.is_absolute() or ".." in p.parts or rel.strip().startswith("~"):
        return None
    return p


def _retrievable(release: dict, files) -> dict[str, str]:
    """Superseded revisions the release manifest records: revision -> how it is retrievable."""
    out: dict[str, str] = {}
    tag = release.get("tag")
    revision = release.get("revision")
    if isinstance(tag, str) and tag.strip():
        out.setdefault(tag.strip(), f"tag {tag!r}")
    if isinstance(revision, (str, int)) and str(revision).strip():
        out.setdefault(str(revision).strip(), f"revision {revision!r}")
    for key in ("tags", "revisions"):
        values = release.get(key)
        if isinstance(values, (str, int)):
            values = [values]
        if not isinstance(values, (list, tuple)):
            continue
        for item in values:
            if isinstance(item, (str, int)) and str(item).strip():
                out.setdefault(str(item).strip(), f"{key[:-1]} {item!r}")
            elif isinstance(item, dict):
                for field in ("revision", "tag"):
                    val = item.get(field)
                    if isinstance(val, (str, int)) and str(val).strip():
                        out.setdefault(str(val).strip(),
                                       f"{key[:-1]} entry {field} {val!r}")
    for entry in files:
        if isinstance(entry, dict) and isinstance(entry.get("path"), str):
            rel = entry["path"].strip()
            out.setdefault(rel, f"archived file {rel!r}")
            # an archived copy of revision 1 usually lives at release/v1/..., so a path
            # component that names a revision makes that revision retrievable
            for token in re.split(r"[^A-Za-z0-9]+", rel):
                if token and REVISH.match(token):
                    out.setdefault(_strip_v(token), f"archived file {rel!r}")
    return out


def _supersedes(release: dict, manifest: dict, release_manifest: dict) -> list[str]:
    """Previous revisions named in ``supersedes``, wherever the publication put it."""
    found: list[str] = []
    for source in (release, manifest, release_manifest):
        value = source.get("supersedes") if isinstance(source, dict) else None
        if isinstance(value, (str, int)):
            value = [value]
        if not isinstance(value, (list, tuple)):
            continue
        for item in value:
            if isinstance(item, (str, int)) and str(item).strip():
                text = str(item).strip()
            elif isinstance(item, dict) and item.get("revision") is not None:
                text = str(item["revision"]).strip()
            else:
                continue
            if text and text not in found:
                found.append(text)
    return found


def _unlisted(pub: Publication, listed: set[str], results: list[Result],
              controlled: set[str]) -> None:
    """REVIEW_REQUIRED for every file under a controlled directory that the manifest omits."""
    for directory in sorted(controlled):
        base = pub.root / directory
        if not base.is_dir():
            continue
        for path in sorted(base.rglob("*")):
            if not path.is_file():
                continue
            rel_parts = path.relative_to(pub.root).parts
            if any(part in SKIP_DIRS or part.startswith(".") for part in rel_parts):
                continue
            rel = path.relative_to(pub.root).as_posix()
            if rel in listed:
                continue
            results.append(Result(
                LAYER, rel, Status.REVIEW_REQUIRED,
                f"{rel!r} is inside release-controlled directory {directory!r} but is not "
                f"listed in the release manifest: unchanged files are fine to omit, so "
                f"this is not automatically a defect -- but the reader cannot tell an "
                f"omitted-because-unchanged file from a new, unreviewed one, and only the "
                f"author knows which this is",
                {"path": rel, "check": "unlisted", "controlled_dir": directory}))


def check(publication: Publication, **_opts) -> list[Result]:
    """Verify the release manifest against the tree. Never raises on a data defect."""
    pub = publication
    manifest = pub.manifest
    results: list[Result] = []

    release = manifest.get("release")
    rel_path = release.get("manifest") if isinstance(release, dict) else None
    if not isinstance(release, dict) or not isinstance(rel_path, str) or not rel_path.strip():
        return [Result(
            LAYER, "release", Status.UNAVAILABLE,
            "release verification was not configured: gate.json declares no "
            "'release.manifest', so no release manifest, hash or tag was checked -- this "
            "is not a pass",
            {"check": "configured"})]

    rel_path = rel_path.strip()
    safe = _rel_safe(rel_path)
    if safe is None:
        return [Result(LAYER, rel_path, Status.FAILED,
                       f"the release manifest path {rel_path!r} escapes the publication "
                       f"root; nothing outside the published tree can be verified",
                       {"check": "manifest", "path": rel_path})]
    man_abs = pub.root / safe
    if not man_abs.exists():
        return [Result(LAYER, rel_path, Status.UNAVAILABLE,
                       f"gate.json names release manifest {rel_path!r}, which is not in the "
                       f"tree: the release cannot be verified (not a pass)",
                       {"check": "manifest", "path": rel_path})]
    try:
        release_manifest = json.loads(man_abs.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return [Result(LAYER, rel_path, Status.FAILED,
                       f"release manifest {rel_path!r} is not readable JSON: {exc!r}",
                       {"check": "manifest", "path": rel_path})]
    if not isinstance(release_manifest, dict):
        return [Result(LAYER, rel_path, Status.FAILED,
                       f"release manifest {rel_path!r} is {type(release_manifest).__name__}, "
                       f"expected an object with revision/date/files/tag",
                       {"check": "manifest", "path": rel_path})]

    # ---- revision: the manifest and gate.json must name the same one
    rev_manifest = release_manifest.get("revision")
    rev_gate = manifest.get("revision")
    if rev_gate is None:
        results.append(Result(LAYER, "revision", Status.FAILED,
                              f"gate.json declares no 'revision', so the release manifest's "
                              f"revision {rev_manifest!r} cannot be tied to a publication "
                              f"version",
                              {"check": "revision", "release_revision": rev_manifest}))
    elif rev_manifest is None:
        results.append(Result(LAYER, "revision", Status.FAILED,
                              f"release manifest {rel_path!r} declares no 'revision' "
                              f"(gate.json has {rev_gate!r})",
                              {"check": "revision", "gate_revision": rev_gate}))
    elif str(rev_manifest).strip() != str(rev_gate).strip():
        results.append(Result(LAYER, "revision", Status.FAILED,
                              f"revision mismatch: gate.json says {rev_gate!r}, release "
                              f"manifest {rel_path!r} says {rev_manifest!r}",
                              {"check": "revision", "gate_revision": rev_gate,
                               "release_revision": rev_manifest}))
    else:
        results.append(Result(LAYER, "revision", Status.VERIFIED,
                              f"gate.json and release manifest {rel_path!r} both name "
                              f"revision {rev_gate!r}",
                              {"check": "revision", "revision": rev_gate}))

    # ---- files: present, inside the root, hashing to the recorded digest
    files = release_manifest.get("files")
    if not isinstance(files, list):
        results.append(Result(LAYER, "files", Status.FAILED,
                              f"release manifest {rel_path!r} has no 'files' list "
                              f"(got {type(files).__name__}), so nothing in the tree is "
                              f"pinned to a digest",
                              {"check": "files"}))
        files = []

    listed: set[str] = set()
    controlled: set[str] = set()
    listed.add(safe.as_posix())          # a manifest cannot pin its own digest
    for i, entry in enumerate(files):
        subject = f"files/{i}"
        if not isinstance(entry, dict):
            results.append(Result(LAYER, subject, Status.FAILED,
                                  f"release manifest entry #{i} is "
                                  f"{type(entry).__name__}, expected {{path, sha256}}",
                                  {"check": "hash", "index": i}))
            continue
        rel = entry.get("path")
        want = entry.get("sha256")
        if isinstance(rel, str) and rel.strip():
            subject = rel.strip()
        rel_file = _rel_safe(rel) if isinstance(rel, str) else None
        if rel_file is None:
            results.append(Result(LAYER, subject, Status.FAILED,
                                  f"release manifest entry #{i} names path {rel!r}, which "
                                  f"escapes the publication root",
                                  {"check": "hash", "index": i, "path": rel}))
            continue
        listed.add(rel_file.as_posix())
        if len(rel_file.parts) > 1:
            # the release controls the top-level directory a listed file lives in; files
            # beside it are reported if unlisted (see _unlisted)
            controlled.add(rel_file.parts[0])
        if not _valid_digest(want):
            results.append(Result(LAYER, subject, Status.FAILED,
                                  f"release manifest entry for {subject!r} has sha256 "
                                  f"{want!r}, which is not 64 hexadecimal characters",
                                  {"check": "hash", "path": subject}))
            continue
        target = pub.root / rel_file
        if not target.exists() or not target.is_file():
            results.append(Result(LAYER, subject, Status.UNAVAILABLE,
                                  f"{subject!r} is listed in the release manifest with "
                                  f"sha256 {want}, but the file is not in the tree: the "
                                  f"digest cannot be checked, which is UNAVAILABLE, not a "
                                  f"pass",
                                  {"check": "hash", "path": subject, "expected": want}))
            continue
        got = sha256_file(target)
        if got != str(want).lower():
            results.append(Result(LAYER, subject, Status.FAILED,
                                  f"{subject!r} hashes to {got}, the release manifest "
                                  f"records {want}: the published file is not the file "
                                  f"this release pinned",
                                  {"check": "hash", "path": subject, "expected": want,
                                   "actual": got}))
        else:
            results.append(Result(LAYER, subject, Status.VERIFIED,
                                  f"{subject!r} matches the release manifest's sha256 {got}",
                                  {"check": "hash", "path": subject, "sha256": got}))

    # ---- unlisted files under a controlled directory
    _unlisted(pub, listed, results, controlled)

    # ---- superseded revisions must remain retrievable
    supersedes = _supersedes(release, manifest, release_manifest)
    retrievable = _retrievable(release_manifest, files)
    for revision in supersedes:
        if revision in retrievable:
            results.append(Result(LAYER, f"supersedes:{revision}", Status.VERIFIED,
                                  f"superseded revision {revision!r} is retrievable from "
                                  f"the release manifest ({retrievable[revision]})",
                                  {"check": "supersedes", "revision": revision}))
        else:
            results.append(Result(
                LAYER, f"supersedes:{revision}", Status.FAILED,
                f"revision {revision!r} is named in 'supersedes' but release manifest "
                f"{rel_path!r} records no tag, revision or archived file for it: a "
                f"correction that deletes the thing it corrects is not a correction",
                {"check": "supersedes", "revision": revision}))
    return results