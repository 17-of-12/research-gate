"""The verification layers. Each exposes `check(publication) -> list[Result]`."""
from __future__ import annotations

from importlib import import_module

from ..model import Publication
from ..status import Result

#: Layer name -> module name under `research_gate.layers`. A publication declares which
#: apply; `run_layers` runs the declared ones in this order (cheap and structural first).
LAYER_MODULES = {
    "schema": "validate",
    "provenance": "provenance",
    "measurements": "measurements",
    "statistics": "statistics",
    "claims": "claims",
    "rendering": "rendering",
    "references": "references",
    "corrections": "corrections",
    "protocol": "protocol",
    "invariants": "invariants",
    "hygiene": "hygiene",
    "release": "release",
}

ORDER = ("schema", "provenance", "measurements", "statistics", "claims", "rendering",
         "references", "corrections", "protocol", "invariants", "hygiene", "release")

LAYERS = ORDER


def _module(name: str):
    if name == "schema":
        return import_module("..schema.validate", __package__)
    return import_module(f".{name}", __package__)


def run_layers(publication: Publication, layers: list[str] | None = None,
               **opts) -> list[Result]:
    """Run the declared layers (or the given ones) and concatenate their results.

    A layer listed in `layers` but not declared by the publication still runs if asked for
    explicitly -- the caller may be auditing a publication against a layer it has not
    adopted, which is how a retrofit starts. A layer that raises is reported as a FAILED
    result rather than crashing the run: a broken checker must not look like a clean one.
    """
    from ..status import Status

    declared = publication.layers
    wanted = list(layers or declared)
    if not wanted:
        return [Result("gate", publication.id, Status.UNAVAILABLE,
                       "the manifest declares no layers, so nothing was checked; "
                       "add \"layers\": [...] to gate.json")]
    results: list[Result] = []
    for name in ORDER:
        if name not in wanted:
            continue
        before = len(results)
        try:
            mod = _module(name)
        except ImportError as exc:  # pragma: no cover - packaging defect
            results.append(Result(name, "<layer>", Status.UNAVAILABLE,
                                  f"layer module could not be imported: {exc}"))
            continue
        try:
            results.extend(mod.check(publication, **opts) if name == "references"
                           else mod.check(publication))
        except Exception as exc:  # noqa: BLE001 - a crashing checker is a finding
            results.append(Result(name, "<layer>", Status.FAILED,
                                  f"the check raised {type(exc).__name__}: {exc}"))
        else:
            # A declared layer that produces nothing would be a silent pass, and a silent
            # pass is the one outcome this tool exists to prevent. Enforced here rather
            # than in each layer, because a per-layer convention covers only the layers
            # someone remembered -- and the three that forgot were measurements,
            # statistics and provenance, where an empty registry lands.
            if len(results) == before:
                results.append(Result(name, "<layer>", Status.UNAVAILABLE,
                                      f"the {name} layer produced no check; an empty or "
                                      f"misshapen registry is not a pass, and this run "
                                      f"cannot say what was verified"))
    unknown = [n for n in wanted if n not in LAYER_MODULES]
    for name in unknown:
        results.append(Result(name, "<layer>", Status.FAILED,
                              f"unknown layer {name!r}; known: {', '.join(ORDER)}"))
    return results
