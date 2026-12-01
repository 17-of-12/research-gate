"""CLI for research-gate.

    research-gate check    PUB   run every declared layer; exit 1 on FAILED or UNBOUND
    research-gate report   PUB   the human summary: statuses, coverage, what needs a reader
    research-gate mutate   PUB   apply known defects to a copy and report which layer caught them
    research-gate coverage PUB   per-layer counts, and every REVIEW_REQUIRED named

Exit codes: 0 no blocking status; 1 blocking (FAILED or UNBOUND); 2 the gate could not run
(manifest error, unknown layer, missing directory). A gate that cannot run must not exit 0 --
that is the defect that produces "verified" reports about unpublished files.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__
from .layers import LAYERS, run_layers
from .model import ManifestError, load_publication
from .status import Coverage, Result, Status, worst

BOLD, DIM, RESET = "\033[1m", "\033[2m", "\033[0m"


def _wants_colour(stream) -> bool:
    return stream.isatty()


def _paint(text: str, colour: str, stream) -> str:
    return f"{colour}{text}{RESET}" if _wants_colour(stream) else text


def _print_results(results: list[Result], stream, quiet_passes: bool = True) -> None:
    width = max((len(r.subject) for r in results), default=10)
    for r in sorted(results, key=lambda r: (r.status.rank, r.layer, r.subject)):
        if quiet_passes and r.status is Status.VERIFIED:
            continue
        status = r.status.value.ljust(16)
        if r.status is Status.FAILED:
            status = _paint(status, "\033[1;31m", stream)
        elif r.status in (Status.UNBOUND, Status.UNAVAILABLE):
            status = _paint(status, "\033[1;33m", stream)
        print(f"  {status} {r.layer.ljust(12)} {r.subject.ljust(width)}  {r.detail}",
              file=stream)


def _coverage(results: list[Result]) -> Coverage:
    cov = Coverage()
    for r in results:
        cov.add(r.status)
    return cov


def cmd_check(args) -> int:
    pub = load_publication(args.publication)
    results = run_layers(pub, layers=args.layers, online=getattr(args, 'online', False))
    blocking = [r for r in results if r.status.blocks_release]
    cov = _coverage(results)
    if not (args.layers or pub.layers):
        print("  FAILED: the manifest declares no layers, so nothing was checked. "
              "An empty gate is not a pass.", file=sys.stdout)
        return 1
    _print_results(results, sys.stdout)
    print(file=sys.stdout)
    print(f"  {pub.id} revision {pub.revision} — {cov.render()}", file=sys.stdout)
    review = [r for r in results if r.status is Status.REVIEW_REQUIRED]
    if review:
        print(f"  {len(review)} item(s) need a human: `research-gate coverage` lists them",
              file=sys.stdout)
    if blocking:
        print(_paint(f"  FAILED: {len(blocking)} blocking defect(s)", "\033[1;31m",
                     sys.stdout), file=sys.stdout)
        return 1
    if not cov.total:
        print("  FAILED: no checks ran — an empty gate is not a pass", file=sys.stdout)
        return 1
    print("  no blocking defect", file=sys.stdout)
    return 0


def cmd_report(args) -> int:
    pub = load_publication(args.publication)
    results = run_layers(pub, layers=args.layers)
    cov = _coverage(results)
    out = sys.stdout
    print(f"{BOLD}{pub.title or pub.id}{RESET}", file=out)
    print(f"  id {pub.id} | revision {pub.revision} | layers: "
          f"{', '.join(args.layers or pub.layers) or '(none declared)'}", file=out)
    print(file=out)

    per_layer: dict[str, Coverage] = {}
    for r in results:
        per_layer.setdefault(r.layer, Coverage()).add(r.status)
    print("  layer          verified  failed  unbound  unavail  review  waived", file=out)
    for layer in sorted(per_layer):
        c = per_layer[layer]
        n = lambda s: c.counts.get(s.value, 0)  # noqa: E731
        print(f"  {layer:14} {n(Status.VERIFIED):8} {n(Status.FAILED):7} "
              f"{n(Status.UNBOUND):8} {n(Status.UNAVAILABLE):8} "
              f"{n(Status.REVIEW_REQUIRED):7} {n(Status.WAIVED):6}", file=out)
    print(file=out)
    print(f"  {cov.render()}", file=out)
    failures = [r for r in results if r.status.blocks_release]
    if failures:
        print(file=out)
        print(_paint("  blocking defects", "\033[1;31m", out), file=out)
        _print_results(failures, out, quiet_passes=True)
    waivers = [r for r in results if r.status is Status.WAIVED]
    if waivers and not args.quiet:
        print(file=out)
        print("  waivers (documented exceptions, each counted separately)", file=out)
        _print_results(waivers, out, quiet_passes=False)
    print(file=out)
    print(DIM + "  This report establishes consistency between registered measurements, their "
          "recorded derivations and the published renderings. It does not authenticate the "
          "underlying observations, and it is not peer review." + RESET, file=out)
    return 1 if failures else 0


def cmd_coverage(args) -> int:
    pub = load_publication(args.publication)
    results = run_layers(pub, layers=args.layers)
    cov = _coverage(results)
    print(f"  {cov.render()}")
    for status in (Status.REVIEW_REQUIRED, Status.UNAVAILABLE, Status.UNBOUND):
        items = [r for r in results if r.status is status]
        if not items:
            continue
        print(f"\n  {status.value} ({len(items)})")
        for r in items:
            print(f"    {r.layer:12} {r.subject:40} {r.detail[:110]}")
    blocking = [r for r in results if r.status.blocks_release]
    if blocking:
        print(f"\n  FAILED: {len(blocking)} blocking defect(s)")
        return 1
    return 0


def cmd_mutate(args) -> int:
    from .mutation import DEFECTS, apply_defect, copy_publication
    pub_root = Path(args.publication)
    rows = []
    for defect in DEFECTS:
        if args.only and defect.id not in args.only:
            continue
        with copy_publication(pub_root) as scratch:
            applied = apply_defect(defect, scratch)
            if not applied:
                rows.append((defect.id, defect.layer, "NOT_APPLICABLE",
                             "the target the defect mutates is absent from this publication"))
                continue
            try:
                mutated = load_publication(scratch)
                results = run_layers(mutated)
            except ManifestError as exc:
                rows.append((defect.id, defect.layer, "DETECTED",
                             f"refused at load: {exc}"))
                continue
            caught = [r for r in results
                      if r.layer == defect.layer and r.status in defect.detectable_by]
            rows.append((defect.id, defect.layer,
                         "DETECTED" if caught else "UNDETECTED",
                         caught[0].detail if caught else "no check in that layer fired"))
    width = max((len(r[0]) for r in rows), default=10)
    for did, layer, verdict, detail in rows:
        paint = {"DETECTED": "\033[32m", "UNDETECTED": "\033[1;31m",
                 "NOT_APPLICABLE": "\033[33m"}.get(verdict, "")
        print(f"  {_paint(verdict.ljust(14), paint, sys.stdout)} {did.ljust(width)} "
              f"{layer.ljust(12)} {detail[:120]}")
    detected = sum(1 for r in rows if r[2] == "DETECTED")
    applicable = sum(1 for r in rows if r[2] != "NOT_APPLICABLE")
    print(f"\n  detection: {detected}/{applicable} applicable defects"
          + ("" if detected == applicable else
             f"  — {applicable - detected} undetected, which is a finding, not a pass"))
    return 0 if detected == applicable else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="research-gate",
                                 description="Deterministic verification of the evidence "
                                             "behind a research publication.")
    ap.add_argument("--version", action="version", version=f"research-gate {__version__}")
    sub = ap.add_subparsers(dest="command", required=True)

    def common(p):
        p.add_argument("publication", nargs="?", default=".",
                       help="publication directory (default: the current directory)")
        p.add_argument("--layers", nargs="*", choices=LAYERS,
                       help="restrict to these layers (default: every declared layer)")
        p.add_argument("--online", action="store_true",
                       help="re-fetch reference metadata (default: offline, cache-first); "
                            "a fetch failure is UNAVAILABLE, never FAILED")

    p_check = sub.add_parser("check", help="run the gate; exit 1 on a blocking defect")
    common(p_check)
    p_check.set_defaults(func=cmd_check)

    p_report = sub.add_parser("report", help="human summary with per-layer coverage")
    common(p_report)
    p_report.add_argument("--quiet", action="store_true", help="omit the waiver list")
    p_report.set_defaults(func=cmd_report)

    p_cov = sub.add_parser("coverage", help="per-layer counts and every review item")
    common(p_cov)
    p_cov.set_defaults(func=cmd_coverage)

    p_mut = sub.add_parser("mutate", help="apply known defects; measure detection")
    p_mut.add_argument("publication", nargs="?", default=".")
    p_mut.add_argument("--only", nargs="*", help="run only these defect ids")
    p_mut.set_defaults(func=cmd_mutate)

    args = ap.parse_args(argv)
    try:
        return args.func(args)
    except ManifestError as exc:
        print(f"research-gate: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
