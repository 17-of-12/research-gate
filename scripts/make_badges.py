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
    pad = 6
    lw = text_width(label)
    vw = text_width(value)
    total = lw + vw + pad * 2
    h = 20
    label_x = lw / 2 + pad
    value_x = lw + pad + vw / 2
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{total}" height="{h}" role="img" aria-label="{label}: {value}">
  <title>{label}: {value}</title>
  <rect width="{total}" height="{h}" rx="3" fill="{GREY}"/>
  <rect x="{lw + pad * 2}" width="{vw + pad * 2}" height="{h}" rx="3" fill="{BLUE}"/>
  <rect x="{lw + pad * 2}" width="4" height="{h}" fill="{BLUE}"/>
  <g font-family="DejaVu Sans Mono, Menlo, Consolas, monospace" font-size="11" fill="#222222">
    <text x="{label_x}" y="14" text-anchor="middle">{label}</text>
    <text x="{value_x}" y="14" text-anchor="middle">{value}</text>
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
    OUT.mkdir(parents=True, exist_ok=True)
    for label, _, _ in LABELS:
        path = OUT / f"{label}.svg"
        body = badge(label, values[label])
        if path.exists() and path.read_text(encoding="utf-8") == body:
            print(f"  unchanged {path.relative_to(ROOT)}")
            continue
        path.write_text(body, encoding="utf-8")
        print(f"  wrote     {path.relative_to(ROOT)}  ({label}: {values[label]})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
