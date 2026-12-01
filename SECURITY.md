# Security

## The trust boundary

A publication is a directory of JSON registries, a manifest and renderings. The gate parses
it, reads the files it names, and prints statuses. It runs no code from the publication except
the arithmetic in a measurement's `derivation`, and that under an allow-list.

The boundary assumption is that the publication's **authors are honest and the transcription
is what fails**. The gate is not a fraud detector: a registry that lies consistently — claims,
derivations, receipts and renderings all agreeing with each other while the work was never
done — produces a green run, and no deterministic check can tell. That is stated as a limit in
[`LIMITS.md`](LIMITS.md), not as a vulnerability.

## Registries cannot execute code

`derivation` is a Python expression, and it is evaluated by `research_gate/derive.py` against
an allow-listed AST rather than by `eval`. Permitted:

- constants (numbers, strings, booleans, `None`), list and tuple literals;
- the names `raw` and `receipt`, and dotted or indexed access into them, with no attribute
  whose name starts with `_`;
- `+ - * / // % **`, unary `- + not`, comparisons (including `in` / `not in`), `and` / `or`;
- calls to `len`, `sum`, `min`, `max`, `abs`, `round`, `sorted`, `float`, `int`, `str`, and
  nothing else, with no keyword arguments.

Anything else — an import, a comprehension, a lambda, an f-string, a call to an unknown name,
an underscore attribute, a method on a value — raises `DerivationError`, which the
measurements layer reports as `FAILED` carrying the rejection. A registry therefore cannot
read files, import modules, spawn processes or reach the interpreter's internals through a
derivation.

**Two things about the evaluator matter for review.**

- It bounds what can be *called*, not how much can be *computed*. `**` has no magnitude
  limit, so `2 ** 10**9` is a legal derivation: observed at roughly 3 seconds and about 125 MB
  in one run, growing with the exponent. A hostile publication can make the gate spend CPU and
  memory. That is a denial of service against a run you chose to start, not code execution.
- The evaluator keeps its scope in module-level state and clears it after each evaluation.
  Do not call `derive.evaluate` concurrently from several threads in one process.

**Changes to the allow-list are security changes.** A new permitted function must be pure,
must not accept or return a callable, must not expose an object's attributes, and must be
bounded in time and memory. Reviewers should ask all four questions, and a change to
`_ALLOWED_FUNCS`, `_BIN`, `_CMP` or `_UNARY` should be reviewed by a second maintainer.

## What the gate reads and writes

| operation | detail |
|---|---|
| reads | `gate.json`, the registries it names, the renderings it names, the release manifest, and every receipt file (to hash it) |
| writes to the publication tree | nothing, by any CLI subcommand |
| writes, online mode | an arXiv metadata cache at `<publication>/.gate-cache/arxiv-<id>.json`, only when `references.check(online=True)` is called from Python; a write failure is ignored so a read-only tree still produces a result |
| network | none by default. The only network code is `references.fetch_arxiv`, which queries `export.arxiv.org` and is reached only through `references.check(online=True)` — cache first, network only on a miss. The CLI does not expose online mode in this revision |
| mutations | `research-gate mutate` copies the publication into a `tempfile.TemporaryDirectory`, applies the defect there, and discards the copy. The original tree is never touched |

**Paths are not confined to the publication.** Provenance resolves a receipt path as absolute
when it looks absolute, and a table or prose binding may name a rendering outside the root, so
a publication can cause the gate to read files elsewhere on the machine that runs it. Some
failure messages then quote what was read: observed, a binding naming `/etc/os-release` printed
`...PRETTY_NAME="Ubuntu 26.04 LTS" NAME="Ubuntu" VERSION_ID="26.04" VERSIO...` in a `FAILED`
detail. The disclosure is a short excerpt and only of a file the gate was made to read, but it
is real: **run the gate over publications you trust, or in a container**, and do not run it
over an untrusted publication on a host whose filesystem you would not show a stranger.

## Out of scope

- **A registry that lies consistently.** See the trust boundary above.
- **A receipt fabricated before it was hashed.** The digest proves the bytes have not changed
  since the digest was recorded. It does not prove when that was, who recorded it, or that the
  bytes record anything real.
- **Denial of service from an untrusted publication.** Unbounded derivations (above), very
  large receipt files (streamed, but still read), very large tables, and deeply nested JSON are
  all inputs you control by choosing what to run the gate over.
- **The identity of the gate's output.** Nothing signs a report, and nothing binds a report to
  the tree it was produced from. A release manifest pins file digests; it does not pin the
  report.
- **A citation the author's own registry gets wrong in the same way twice.** With the offline
  check that the CLI runs, an invented title present in both `references.json` and the
  `\bibitem` verifies. Only the online re-fetch compares against retrieved metadata, and it is
  not reachable from the CLI in this revision.

## Reporting

Report anything you believe is exploitable **privately** — a GitHub security advisory on the
project's repository, or the maintainers' private channel if the repository is not public —
rather than in a public issue. That includes: a derivation that escapes the allow-list, an
import path into the package that reaches the network without being asked, a path that makes
the gate write to the publication tree, and any way to obtain a `VERIFIED` status for a check
that did not run.

Bugs that are not security issues are ordinary issues, and they are worth reporting too: a
`FAILED` on a legitimate house style, a message that does not name both sides of a
disagreement, a status that overstates what was checked. The last category is the one this
project cares about most — a layer that reports `VERIFIED` for something it cannot check is a
bug, and the report should name the layer and the input that produced it.

Only the current revision of the code is supported; fixes land on the main branch, and there
is no backport policy for an unpinned pre-1.0 API.