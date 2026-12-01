"""Generate the README badges as SVGs in the repository.

Two reasons this is a script and not six files by hand:

* the values are facts about the package (version from `__init__`, licence from
  pyproject), and a badge that disagrees with the code is a small lie printed at the top of
  the page;
* the first version of these badges were shields.io URLs, and three of them returned
  "404: badge not found" because shields parses a trailing dot in the path as a file
  extension. A tool that exists to stop a publication printing a number nobody checked
  should not depend on a third party to render its own claims. These are local files: they
  cannot 404, and they render offline.

Run from the repo root: `python3 scripts/make_badges.py`. Rerunning must be byte-identical.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "badges"

#: label -> (value, shade). Shades are neutrals and one blue; none of them encode good or
#: bad, because the operator is colourblind and a badge is not a verdict.
GREY, DARK, BLUE = "#eeeeee", "#d6d6d6", "#cfe0f2"

LABELS = [
    ("status", "alpha", None),
    ("licence", "Apache-2.0", None),
    ("python", "3.11+", None),
    ("dependencies", "none", None),
    ("network", "offline", None),
    ("build", "deterministic", None),
]


def text_width(text: str, size: float = 11.0) -> float:
    """Width of a monospace label. 0.6 em per glyph, the usual DejaVu Sans Mono advance."""
    return round(len(text) * size * 0.6 + 1, 1)


def badge(label: str, value: str) -> str:
    """One two-part badge: label on the left, value on the right.

    The geometry is the whole bug that made the first version unreadable. The label area is
    `lw + 2*pad` wide and the value area `vw + 2*pad`, so the canvas is their sum, the label
    sits at the centre of its own area and the value at the centre of the rest. The first
    version put the value one pad too far left, which ran "licence" straight into
    "Apache-2.0", and it started the value rect inside the label area, so the blue panel
    overflowed the canvas and was clipped. Both defects were invisible in the file and
    obvious in a browser, which is the argument for looking at the rendering.
    """
    pad = 6
    lw = text_width(label)
    vw = text_width(value)
    label_w = lw + pad * 2
    value_w = vw + pad * 2
    total = label_w + value_w
    h = 20
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{total}" height="{h}" role="img" aria-label="{label}: {value}">
  <title>{label}: {value}</title>
  <rect width="{total}" height="{h}" rx="3" fill="{GREY}"/>
  <path d="M {label_w} 0 h {value_w - 3} a 3 3 0 0 1 3 3 v {h - 6} a 3 3 0 0 1 -3 3 h -{value_w - 3} z" fill="{BLUE}"/>
  <g font-family="DejaVu Sans Mono, Menlo, Consolas, monospace" font-size="11" fill="#222222">
    <text x="{label_w / 2}" y="14" text-anchor="middle">{label}</text>
    <text x="{label_w + value_w / 2}" y="14" text-anchor="middle">{value}</text>
  </g>
</svg>
'''


def main() -> int:
    sys.path.insert(0, str(ROOT))
    import research_gate

    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    licence = pyproject.split("license = { text = \"", 1)[1].split("\"", 1)[0]
    values = {
        "status": f"alpha {research_gate.__version__}",
        "licence": licence,
        "python": "3.11+",
        "dependencies": "none",
        "network": "offline",
        "build": "deterministic",
    }
    # The README names each badge with ?v=<version> so a regenerated badge is never served
    # from GitHub's edge cache as the previous drawing. Rewrite the query in README.md here,
    # where the version is already known, so the two cannot drift.
    readme = ROOT / "README.md"
    text = readme.read_text(encoding="utf-8")
    for label, _, _ in LABELS:
        text = re.sub(rf"docs/badges/{label}(?:-[\w.]+)?\.svg(?:\?v=[\w.]+)?\)",
                      f"docs/badges/{label}-{research_gate.__version__}.svg)", text)
    if text != readme.read_text(encoding="utf-8"):
        readme.write_text(text, encoding="utf-8")
        print(f"  updated   README.md badge URLs (?v={research_gate.__version__})")

    OUT.mkdir(parents=True, exist_ok=True)
    keep = {f"{label}-{research_gate.__version__}.svg" for label, _, _ in LABELS}
    for stale in sorted(OUT.glob("*.svg")):
        if stale.name not in keep:
            stale.unlink()
            print(f"  removed   {stale.relative_to(ROOT)}  (a previous version)")
    for label, _, _ in LABELS:
        # The version is in the *filename*, not a query string: GitHub strips the query from
        # a relative image src, so "?v=" never reached the server and the fixed badges kept
        # rendering from the edge cache's copy of the old path. A different path is a
        # different cache key everywhere, with no server semantics to rely on.
        path = OUT / f"{label}-{research_gate.__version__}.svg"
        body = badge(label, values[label])
        if path.exists() and path.read_text(encoding="utf-8") == body:
            print(f"  unchanged {path.relative_to(ROOT)}")
            continue
        path.write_text(body, encoding="utf-8")
        print(f"  wrote     {path.relative_to(ROOT)}  ({label}: {values[label]})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
