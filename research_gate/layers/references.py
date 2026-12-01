"""The references layer: citation *metadata* is deterministic, citation *relevance* is not.

A citation makes two claims at once, and they have different epistemics.

The first is bibliographic: the key in the manuscript names a work whose title, first
author and year are what the text beside it says they are. That is checkable, and this
module checks it offline against ``references.json`` and the ``\\bibitem`` text, and --
only when asked with ``online=True`` -- against arXiv's own metadata, which is cached on
disk so a repeat run needs no network at all. Two of the defects this package was built
from are of exactly this kind: an invented title attached to a live arXiv id, and a
primary source attributed to the report's own author. Both are caught here by comparing
strings.

The second claim is relevance: that the cited work supports the sentence it is attached
to. No metadata comparison can establish that, and this module therefore *never* returns
VERIFIED for it. An entry that records a supporting passage and a locator has done the
minimum a machine can ask -- it has made the evidence visible and addressable -- but
whether the passage says what the manuscript claims is a reading, and a reading is
judgement. A status of VERIFIED here would be software manufacturing agreement it does
not have; that is the same failure mode as the invented title, one level up. So relevance
is always REVIEW_REQUIRED, and the result names the reference, the claim the registry
records it against, and the passage, so a reviewer knows where to look. An entry with no
evidence list at all is *also* REVIEW_REQUIRED, with the reason spelled out: the
metadata may be perfect and the citation may still be unsupported.

Statuses produced here:

    VERIFIED          bibitem text contains the registered first-author surname, the
                      title's significant words and the year; the identifier is
                      well-formed; (online) arXiv metadata matches
    FAILED            a cited key has no registry entry, a registry entry is uncited, an
                      element of the bibitem disagrees, an arXiv id is malformed, or an
                      evidence entry carries an empty passage
    REVIEW_REQUIRED   citation relevance, always; and the same for a reference with no
                      supporting passage recorded
    UNAVAILABLE       (online) the re-fetch failed -- the network is not the
                      publication's fault, so it is never a FAILED
"""
from __future__ import annotations

import json
import re
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

from ..model import Publication
from ..status import Result, Status

LAYER = "references"

#: arXiv's post-2015 identifier form, ``NNNN.NNNNN``; four-digit pre-2015 ids and an
#: optional version suffix are accepted because real citations carry them ("2608.17050v6").
ARXIV_ID = re.compile(r"^\d{4}\.\d{4,5}(v\d+)?$")

BIBITEM = re.compile(r"\\bibitem(?:\[[^\]]*\])?\{([^}]*)\}")

#: A word in a title is "significant" if it is long enough to be a content word and is
#: not a connective. Title words are then required to appear in the bibitem text, which
#: is the softened form of the reference check in NR-001 (which required the whole title).
TITLE_STOPWORDS = frozenset("""
a an the of for and or to in on with via from by as at is are be been being not no into
over under its it this that these those we you our your their new using used through
toward towards than then so per vs versus how what when why who which while also more
most less least all any can could may might will would should must do does did done
""".split())

SIGNIFICANT_MIN_LEN = 4

#: Why relevance is never VERIFIED. Used verbatim in the result detail.
NO_EVIDENCE_REASON = ("metadata verification cannot establish that the work supports the "
                      "claim")

_LOCATOR_HINT = "a human must read the work"

_ACCENT = re.compile(r"\\[\"'`^~=.uvHcdbkrt]\s*\{?([A-Za-z])\}?")


class FetchError(Exception):
    """The arXiv re-fetch did not produce metadata. Always UNAVAILABLE, never FAILED."""


# --------------------------------------------------------------------------- text helpers
def flatten(text: str) -> str:
    """Case-, accent- and punctuation-insensitive form of a LaTeX/markdown fragment."""
    t = str(text if text is not None else "")
    t = t.replace("\\url{", " ").replace("\\emph{", " ").replace("\\textbf{", " ")
    t = t.replace("\\tw{", " ").replace("\\texttt{", " ")
    t = t.replace("\\&", " and ").replace("\\%", " percent ").replace("~", " ")
    t = _ACCENT.sub(lambda m: m.group(1), t)
    t = t.lower()
    t = re.sub(r"[^a-z0-9]+", " ", t)
    return " ".join(t.split())


def significant_words(title: str, min_len: int = SIGNIFICANT_MIN_LEN) -> list[str]:
    """The content words of a title, in order, deduplicated."""
    out: list[str] = []
    for word in flatten(title).split():
        if len(word) >= min_len and word not in TITLE_STOPWORDS and word not in out:
            out.append(word)
    return out


def parse_bibitems(text: str) -> list[tuple[str, str]]:
    """``[(key, entry_text)]`` for every ``\\bibitem`` in a LaTeX source, in order."""
    if not text:
        return []
    out: list[tuple[str, str]] = []
    parts = BIBITEM.split(text)
    for i in range(1, len(parts) - 1, 2):
        out.append((parts[i].strip(), parts[i + 1]))
    return out


def first_author_surname(authors) -> str | None:
    """The first author's surname, from either ``"Cheng"`` or ``"X. Cheng"``/``"Cheng, X."``."""
    for name in authors or []:
        name = str(name).strip()
        if not name:
            continue
        if "," in name:
            head = name.split(",", 1)[0].strip()
            return flatten(head).split()[-1] if flatten(head) else None
        return flatten(name).split()[-1] if flatten(name) else None
    return None


def normalise_identifier(identifier: str) -> str:
    """Strip the ``arXiv:`` prefix and ``arxiv.org/abs/`` URL form; keep the id itself."""
    ident = str(identifier if identifier is not None else "").strip()
    ident = re.sub(r"^(https?://)?(www\.)?arxiv\.org/(abs|pdf)/", "", ident)
    ident = re.sub(r"^arxiv\s*:\s*", "", ident, flags=re.I)
    return ident.strip()


# --------------------------------------------------------------------------- fetch + cache
def fetch_arxiv(identifier: str, timeout: int = 20) -> dict:
    """Fetch one arXiv id from the export API. Network -- ``online=True`` only.

    Returns ``{"title": str, "authors": [str], "year": int | None}``. Raises FetchError
    on anything else, so the caller can report UNAVAILABLE rather than crash.
    """
    url = f"http://export.arxiv.org/api/query?id_list={identifier}&max_results=1"
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:   # noqa: S310 - fixed host
            payload = resp.read()
    except Exception as exc:                                        # noqa: BLE001
        raise FetchError(f"{url}: {exc!r}") from exc
    try:
        root = ET.fromstring(payload)
    except ET.ParseError as exc:
        raise FetchError(f"arXiv returned unparseable XML for {identifier}: {exc}") from exc
    ns = {"a": "http://www.w3.org/2005/Atom"}
    entries = root.findall("a:entry", ns)
    if not entries:
        raise FetchError(f"arXiv returned no entry for {identifier}")
    title = " ".join((entries[0].findtext("a:title", default="", namespaces=ns) or "").split())
    authors = []
    for a in entries[0].findall("a:author", ns):
        name = (a.findtext("a:name", default="", namespaces=ns) or "").strip()
        if name:
            authors.append(name)
    published = (entries[0].findtext("a:published", default="", namespaces=ns) or "").strip()
    year = int(published[:4]) if published[:4].isdigit() else None
    if not title:
        raise FetchError(f"arXiv returned an entry with no title for {identifier}")
    return {"title": title, "authors": authors, "year": year}


def normalise_metadata(payload) -> dict:
    """Accept the documented dict, or a 2-/3-tuple, and return ``{title, authors, year}``.

    The tuple form exists because an injected fetcher is usually a two-line fake
    (``lambda ident: ("Title", ["A. Cheng"])``); the dict form is the documented contract
    and the only one the default fetcher produces.
    """
    year = None
    if isinstance(payload, dict):
        title = payload.get("title")
        authors = payload.get("authors")
        year = payload.get("year", payload.get("published"))
        if isinstance(year, str):
            year = int(year[:4]) if year[:4].isdigit() else None
    elif isinstance(payload, (tuple, list)) and len(payload) in (2, 3):
        title, authors = payload[0], payload[1]
        year = payload[2] if len(payload) == 3 else None
        if isinstance(year, str):
            year = int(year[:4]) if year[:4].isdigit() else None
    else:
        raise FetchError(f"fetcher returned {type(payload).__name__}, expected a mapping with "
                         f"title/authors/year or a (title, authors[, year]) tuple")
    if not isinstance(title, str) or not title.strip():
        raise FetchError("fetched metadata has no title")
    if not isinstance(authors, (list, tuple)):
        raise FetchError("fetched metadata has no author list")
    return {"title": title, "authors": [str(a) for a in authors], "year": year}


def cache_path(root: Path, identifier: str, cache_dir: str | Path | None = None) -> Path:
    safe = re.sub(r"[^A-Za-z0-9._-]+", "_", identifier)
    base = Path(cache_dir) if cache_dir is not None else (root / ".gate-cache")
    if not base.is_absolute():
        base = Path(root) / base
    return base / f"arxiv-{safe}.json"


def cached_metadata(root: Path, identifier: str, fetcher, cache_dir=None,
                    timeout: int = 20) -> tuple[dict, str]:
    """Cache first, then fetch. Returns ``(metadata, "cache" | "network")``.

    The cache is what makes a repeat ``online=True`` run offline: an arXiv response,
    once written, is the thing compared against, and a fresh clone with no cache is the
    only run that touches the network.
    """
    path = cache_path(Path(root), identifier, cache_dir)
    try:
        cached = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        cached = None
    if isinstance(cached, dict):
        try:
            return normalise_metadata(cached), "cache"
        except FetchError:
            pass                                    # unreadable cache: fall through to fetch
    try:
        meta = normalise_metadata(fetcher(identifier))
    except FetchError:
        raise
    except Exception as exc:                        # noqa: BLE001 - any fetcher failure
        raise FetchError(f"{type(exc).__name__}: {exc}") from exc
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(meta, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    except OSError:
        pass                                        # a read-only tree still gets a result
    return meta, "network"


# --------------------------------------------------------------------------- checks
def _metadata_problems(ref, texts: list[str]) -> list[str]:
    """Which elements of the bibitem text disagree with the registry entry."""
    flat = flatten(" ".join(texts))
    words = set(flat.split())
    problems: list[str] = []

    # Anonymous artefacts (a toolchain, a specification) have no first author. For those the
    # identifier carries the provenance, and demanding a surname would only invite a wrong one.
    dated_kind_a = (ref.kind or "").lower() in ("arxiv", "standard", "paper")
    surname = first_author_surname(ref.authors)
    if not ref.authors:
        if dated_kind_a:
            problems.append("the registry entry lists no author, so the first-author surname "
                            "cannot be compared with the bibitem")
        elif not normalise_identifier(ref.identifier):
            problems.append(f"kind {ref.kind!r} has no author and no identifier, so nothing "
                            f"in the entry can be checked against the bibitem")
    elif surname and surname not in words:
        problems.append(f"first-author surname {surname!r} does not appear in the bibitem "
                        f"text (registry authors: {list(ref.authors)})")

    if not (str(ref.title or "")).strip():
        problems.append("the registry entry has no title to compare")
    else:
        missing = [w for w in significant_words(str(ref.title)) if w not in words]
        if missing:
            problems.append(f"title words {missing} do not appear in the bibitem text "
                            f"(registry title: {ref.title!r})")

    # A year is required where a year is the identifier's other half (a paper). A repository,
    # a dataset or a tool has no publication year in the same sense, and the bibitem for one
    # legitimately prints a URL and a licence instead. Requiring a year there forced three
    # cited tools in the reference publication to be either fabricated or red.
    dated_kind = (ref.kind or "").lower() in ("arxiv", "standard", "paper")
    if ref.year is None:
        if dated_kind:
            problems.append(f"kind {ref.kind!r} requires a year, and the registry entry has "
                            f"none to compare")
    elif str(ref.year) not in flat and dated_kind:
        problems.append(f"year {ref.year} does not appear in the bibitem text")
    elif str(ref.year) not in flat:
        # not an error for a repository, but the reader should know the bibitem omits it
        problems.append(f"note: year {ref.year} is registered but absent from the bibitem "
                        f"text (allowed for kind {ref.kind!r})")

    ident = normalise_identifier(ref.identifier)
    if (ref.kind or "").lower() == "arxiv":
        if not ident:
            problems.append("kind is 'arxiv' but the registry entry carries no identifier")
        elif not ARXIV_ID.match(ident):
            problems.append(f"arXiv identifier {ident!r} is not of the form NNNN.NNNNN")
    return problems


def _relevance_result(key: str, ref, supports: str | None) -> Result:
    """Relevance is judgement. Name where to look; never claim agreement."""
    claim = supports or "the claim it is cited for (not named in the registry)"
    if not ref.evidence:
        detail = (f"reference {key!r} records no supporting passage for {claim}: "
                  f"{NO_EVIDENCE_REASON}; {_LOCATOR_HINT}")
    else:
        locators = []
        for ev in ref.evidence:
            if not isinstance(ev, dict):
                continue
            loc = ev.get("locator") or "locator not recorded"
            locators.append(f"{loc} (supports: {ev.get('supports') or 'not named'})")
        detail = (f"reference {key!r} records {len(ref.evidence)} supporting passage(s) for "
                  f"{claim} at {', '.join(locators) or 'no recorded locator'}; whether a "
                  f"passage supports the claim is a reading, and {_LOCATOR_HINT}")
    return Result(LAYER, f"{key}#relevance", Status.REVIEW_REQUIRED, detail,
                  {"key": key, "check": "relevance", "supports": supports,
                   "evidence_entries": len(ref.evidence)})


def _evidence_problems(key: str, ref) -> list[Result]:
    out: list[Result] = []
    for i, ev in enumerate(ref.evidence):
        if not isinstance(ev, dict):
            out.append(Result(LAYER, key, Status.FAILED,
                              f"evidence entry #{i} is {type(ev).__name__}, not an object "
                              f"with passage/locator/supports",
                              {"key": key, "check": "evidence", "index": i}))
            continue
        passage = ev.get("passage")
        if not isinstance(passage, str) or not passage.strip():
            supports = ev.get("supports") or "not named"
            out.append(Result(LAYER, key, Status.FAILED,
                              f"evidence entry #{i} (supports: {supports}) has an empty "
                              f"passage: a support claim with no quoted text is not checkable "
                              f"by a reader",
                              {"key": key, "check": "evidence", "index": i}))
    return out


def _online_results(pub: Publication, results: list[Result], fetcher, cache_dir,
                    timeout: int) -> None:
    """Re-fetch each arXiv id (cache first) and compare title, surname and year."""
    arxiv = [r for r in pub.references
             if (r.kind or "").lower() == "arxiv" and ARXIV_ID.match(
                 normalise_identifier(r.identifier))]
    if not arxiv:
        results.append(Result(LAYER, "references", Status.UNAVAILABLE,
                              "online checking requested but the registry holds no "
                              "well-formed arXiv identifier to re-fetch",
                              {"check": "online"}))
        return
    for ref in arxiv:
        ident = normalise_identifier(ref.identifier)
        try:
            meta, origin = cached_metadata(pub.root, ident, fetcher, cache_dir, timeout)
        except FetchError as exc:
            results.append(Result(
                LAYER, f"{ref.key}#online", Status.UNAVAILABLE,
                f"arXiv re-fetch of {ident} failed: {exc}. The network is not the "
                f"publication's fault, so this is UNAVAILABLE, not FAILED; the offline "
                f"metadata check above still ran.",
                {"key": ref.key, "check": "online", "identifier": ident}))
            continue
        problems: list[str] = []
        if flatten(meta["title"]) != flatten(ref.title):
            problems.append(f"title is {meta['title']!r} at arXiv, registry has "
                            f"{ref.title!r}")
        surnames = {flatten(a).split()[-1] for a in meta["authors"] if flatten(a)}
        want = first_author_surname(ref.authors)
        if want and want not in surnames:
            problems.append(f"first-author surname {want!r} is not in the arXiv author list "
                            f"{meta['authors'][:4]}")
        if meta.get("year") is not None and ref.year is not None and \
                int(meta["year"]) != int(ref.year):
            problems.append(f"year is {meta['year']} at arXiv, registry has {ref.year}")
        if problems:
            results.append(Result(LAYER, f"{ref.key}#online", Status.FAILED,
                                  f"arXiv {ident} (from {origin}): " + "; ".join(problems),
                                  {"key": ref.key, "check": "online", "identifier": ident,
                                   "source": origin}))
        else:
            results.append(Result(LAYER, f"{ref.key}#online", Status.VERIFIED,
                                  f"arXiv {ident} re-fetched (from {origin}): title, "
                                  f"first-author surname and year match the registry",
                                  {"key": ref.key, "check": "online", "identifier": ident,
                                   "source": origin}))


def check(publication: Publication, *, online: bool = False, fetcher=None,
          cache_dir=None, timeout: int = 20) -> list[Result]:
    """Check citation metadata offline (default) against ``references.json``.

    ``online=True`` additionally re-fetches each arXiv id. Nothing here raises on a data
    defect: every defect becomes a Result. ``fetcher`` is injectable so tests (and
    air-gapped runs) can supply their own metadata source; the default path never calls
    it.
    """
    pub = publication
    results: list[Result] = []

    # ---- collect every \bibitem in every manuscript rendering
    cited: dict[str, list[str]] = {}          # key -> renderings that cite it
    texts: dict[str, list[str]] = {}          # key -> bibitem bodies, for the comparison
    for name, path in sorted(pub.renderings().items()):
        try:
            text = Path(path).read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            results.append(Result(LAYER, name, Status.UNAVAILABLE,
                                  f"rendering {name!r} ({path}) could not be read: {exc!r}; "
                                  f"its citations were not checked"))
            continue
        for key, body in parse_bibitems(text):
            cited.setdefault(key, []).append(name)
            texts.setdefault(key, []).append(body)

    # ---- registry index, with duplicates reported. Keys are coerced to str: a registry
    # whose key is a number is a data defect, not a reason to raise.
    index: dict[str, object] = {}
    duplicates: set[str] = set()
    for ref in pub.references:
        key = str(ref.key)
        if key in index:
            duplicates.add(key)
        else:
            index[key] = ref

    raw_refs = _raw_reference_entries(pub)
    supports_by_key = {str(d.get("key")): d.get("supports") for d in raw_refs
                       if isinstance(d, dict) and d.get("key") is not None}

    if not cited and not pub.references:
        results.append(Result(LAYER, "references", Status.UNAVAILABLE,
                              "no \\bibitem in any rendering and no references registry "
                              "entry: there is nothing for this layer to check (not a pass)"))
        return results

    # ---- cited keys: registry entry present, and metadata agreeing with the bibitem
    for key in sorted(cited):
        where = ", ".join(sorted(set(cited[key])))
        if key not in index:
            results.append(Result(LAYER, key, Status.FAILED,
                                  f"\\bibitem{{{key}}} is cited in {where} but has no entry "
                                  f"in the references registry",
                                  {"key": key, "check": "metadata", "citing": where}))
            continue
        ref = index[key]
        problems = _metadata_problems(ref, texts.get(key, []))
        if problems:
            results.append(Result(LAYER, key, Status.FAILED,
                                  f"\\bibitem{{{key}}} in {where}: " + "; ".join(problems),
                                  {"key": key, "check": "metadata", "citing": where,
                                   "problems": problems}))
        else:
            results.append(Result(LAYER, key, Status.VERIFIED,
                                  f"\\bibitem{{{key}}} in {where}: first-author surname, "
                                  f"title words, year and identifier agree with the "
                                  f"registry (offline)",
                                  {"key": key, "check": "metadata", "citing": where}))

    # ---- registry entries: cited, unique, evidence present, relevance (never VERIFIED)
    for key in sorted(index):
        ref = index[key]
        if key in duplicates:
            results.append(Result(LAYER, key, Status.FAILED,
                                  f"the references registry lists {key!r} more than once; "
                                  f"which entry the citation resolves to is ambiguous",
                                  {"key": key, "check": "registry"}))
        if key not in cited:
            results.append(Result(LAYER, key, Status.FAILED,
                                  f"{key!r} is registered in the references registry but no "
                                  f"\\bibitem in any rendering cites it (orphan registry "
                                  f"entry: a claim nobody checked)",
                                  {"key": key, "check": "orphan"}))
        results.extend(_evidence_problems(key, ref))
        results.append(_relevance_result(key, ref, supports_by_key.get(key)))

    # ---- online, opt-in, cache-first
    if online:
        _online_results(pub, results, fetcher or (lambda ident: fetch_arxiv(ident, timeout)),
                        cache_dir, timeout)
    return results


def _raw_reference_entries(pub: Publication) -> list[dict]:
    """The raw ``references.json`` entries, for fields ``model.Reference`` does not carry.

    ``model.Reference`` keeps key/kind/title/authors/year/identifier/evidence. Two
    optional reporting fields (``supports`` -- the claim the reference is recorded
    against -- and ``note``) are read here so a REVIEW_REQUIRED result can name the claim.
    Reading rather than editing the model keeps this layer inside its own files.
    """
    rel = ((pub.manifest.get("registries") or {}).get("references"))
    if not rel:
        return []
    try:
        doc = json.loads((pub.root / rel).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    refs = doc.get("references") if isinstance(doc, dict) else doc
    return [d for d in (refs or []) if isinstance(d, dict)]