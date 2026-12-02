#!/usr/bin/env python3
"""Convert Technical Report 002 into research-gate examples/report-002.

Source (read-only): /home/user/projects/report-002
Destination:        examples/report-002  (gate.json, data/*.json, source copies)

The publication's own number gate is bin/check_numbers.py. Each block below
re-runs that gate's checks for its lines against the source data, asserts the
frozen literals the paper prints, and then writes the research-gate registries
that let `research_gate.cli check` verify the same chain in-repo:

  source bytes (hash-pinned in release.json + data/receipts.json)
    -> converter arithmetic (asserted here against the frozen literals,
       mirroring bin/check_numbers.py)
    -> raw aggregates in data/measurements.json
    -> gate arithmetic (research_gate/layers/*) over raw
    -> measurement values compared with the paper's printed literals

Block order (one checkpoint each, files written after every block):
  1  E8 measurement        check_numbers.py lines 67-150
  2  difficulty gate       lines 151-199
  3  four arms             lines 200-242
  4  token cost            lines 243-260
  5  E5 corrections        lines 261-297
  6  contract + integrity  lines 298-388 (+ E8 pilot summary)

Usage:
  python3 scripts/convert_report002.py            # build + self-check + write
  python3 scripts/convert_report002.py --check    # byte-compare against disk
"""
from __future__ import annotations

import hashlib
import json
import math
import sys
from pathlib import Path
from statistics import median

REPO = Path(__file__).resolve().parents[1]
SRC = Path("/home/user/projects/report-002")
OUT = REPO / "examples" / "report-002"
HYGIENE = "data/hygiene.json"


def _hygiene_registry() -> dict:
    """The publication's own deny-list, in this framework's notation.

    bin/check_numbers.py fails if the manuscript contains any of five strings from withdrawn
    results. This registry is the same five rules, so the two notations can be compared; it
    scans the renderings only, because DATASET.md and the corrections log must quote the
    values they withdraw.
    """
    return {
        "schema": "research-gate/hygiene/1",
        "scan": ["renderings"],
        "forbid": [
            {"id": "h.e5-withdrawn-88.7", "pattern": "88\\.7",
             "why": "withdrawn E5 cell; withdrawal is corrections-log entry 4"},
            {"id": "h.e5-withdrawn-75.8", "pattern": "75\\.8",
             "why": "withdrawn E5 cell, same entry"},
            {"id": "h.e8-voided-15-of-18", "pattern": "15 of 18",
             "why": "the voided E8 result; the admissible counts are 12 of 12 and 6 of 12"},
            {"id": "h.rev2-equivalence-overclaim", "pattern": "is the equivalence",
             "why": "revision-2 review withdrew the equivalence claim"},
            {"id": "h.rev2-ties-kept-p", "pattern": "0\\.688",
             "why": "ties-kept p-value of the task5 r4 variant, withdrawn in revision 2"},
        ],
    }

RELEASE = "release.json"

CTX_E8 = ("E8 gated measurement: task4-stale-fixture and task6-pin-drift, 12 pairs "
          "interleaved, case vs withheld, local-a/Qwen3.6-27B thinking off, 25-call "
          "budget, 300-second timeout, bubblewrap-sandboxed")


def fail(msg: str) -> None:
    print(f"FAIL: {msg}", file=sys.stderr)
    sys.exit(1)


def load_jsonl(p: Path):
    out = []
    for i, line in enumerate(p.read_bytes().decode("utf-8").splitlines(), 1):
        if line.strip():
            out.append(json.loads(line))
    return out


def load_json(p: Path):
    return json.loads(p.read_bytes().decode("utf-8"))


def dump(obj) -> str:
    return json.dumps(obj, indent=2, ensure_ascii=False) + "\n"


def sha256(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def copy_file(rel: str) -> bytes:
    p = SRC / rel
    if not p.is_file():
        fail(f"missing source file {p}")
    return p.read_bytes()


# --- mirrors of bin/check_numbers.py helpers (same formulas) ---------------

def signtest2(wins, n):
    if n == 0:
        return 1.0
    k = max(wins, n - wins)
    return min(1.0, 2.0 * sum(math.comb(n, i) for i in range(k, n + 1)) / 2 ** n)


def mcnemar2(b, c):
    """Exact two-sided McNemar/binomial test over b + c discordant pairs."""
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    return min(1.0, 2.0 * sum(math.comb(n, i) for i in range(0, k + 1)) / 2 ** n)


def clean(r):
    return bool(r.get("sandboxed")) and not bool(r.get("contaminated"))


# --- frozen literals (as printed by the paper; asserted, never tuned) ------

F = {
    # block 1 (check_numbers.py lines 67-150)
    "case_rec": 12, "case_n": 12, "wh_rec": 6, "wh_n": 12,
    "case_median": 10.5, "wh_median": 26.0,
    "wins": 12, "losses": 0, "ties": 0, "p_pooled": 0.00049,
    "rec_b": 6, "rec_c": 0, "p_recovery": 0.03125,
    "t4": dict(case_med=9.5, case_mean=9.17, wh_med=25.0, wh_mean=21.67,
               wh_rec=4, med_diff=-15.5, wins=6, p=0.031),
    "t6": dict(case_med=12.0, case_mean=11.00, wh_med=26.0, wh_mean=25.67,
               wh_rec=2, med_diff=-13.5, wins=6, p=0.031),
    "t4_case_inj": 780, "t6_case_inj": 824,
}

TEX: dict[str, str] = {}   # rel path -> source text (for needle assertions)


def _norm(t: str) -> str:
    import re
    t = t.replace("\\%", "%")
    t = re.sub(r"\\[a-zA-Z]+\*?", " ", t)
    t = t.replace("{", " ").replace("}", " ").replace("$", " ")
    return re.sub(r"\s+", " ", t)


def tex(rel: str = "paper/REPORT-002-v3.tex") -> str:
    if rel not in TEX:
        TEX[rel] = copy_file(rel).decode("utf-8")
    return TEX[rel]


def assert_printed(needle: str, note: str) -> None:
    """The paper must print the frozen literal (LaTeX commands stripped, whitespace collapsed)."""
    if _norm(needle) not in _norm(tex()):
        fail(f"paper does not print frozen literal for {note}: {needle!r}")


# --- block 1: E8 measurement (check_numbers.py lines 67-150) ---------------

def block1() -> dict:
    files = {
        "paper/REPORT-002-v3.tex": copy_file("paper/REPORT-002-v3.tex"),
        "paper/REPORT-002-v1.tex": copy_file("paper/REPORT-002-v1.tex"),
        "data/DATASET.md": copy_file("data/DATASET.md"),
        "docs/CORRECTIONS-LOG.md": copy_file("docs/CORRECTIONS-LOG.md"),
        "data/e8-sbx-measure.jsonl": copy_file("data/e8-sbx-measure.jsonl"),
        "data/e8-sbx-screen.jsonl": copy_file("data/e8-sbx-screen.jsonl"),
        "data/e8-sbx-sandbox-check.jsonl": copy_file("data/e8-sbx-sandbox-check.jsonl"),
        "data/e8-sbx-measure-task5-r4.jsonl": copy_file("data/e8-sbx-measure-task5-r4.jsonl"),
    }

    receipts = [
        {"id": "r.meas", "path": "data/e8-sbx-measure.jsonl",
         "note": "E8 gated measurement, 24 episode records (12 pairs, case vs withheld)"},
        {"id": "r.screen", "path": "data/e8-sbx-screen.jsonl",
         "note": "E8 difficulty re-screen, 9 episode records (3 per candidate fixture)"},
        {"id": "r.sbxcheck", "path": "data/e8-sbx-sandbox-check.jsonl",
         "note": "mandatory pre-measurement sandbox-check episodes, 2 records"},
        {"id": "r.r4", "path": "data/e8-sbx-measure-task5-r4.jsonl",
         "note": "task5-hardened round-4 variant, 12 episode records (measured separately)"},
        {"id": "r.paper", "path": "paper/REPORT-002-v3.tex",
         "note": "the publication, revision 3 (rendering 'paper')"},
        {"id": "r.paper_v1", "path": "paper/REPORT-002-v1.tex",
         "note": "superseded revision 1, retained in the tree (retrievable)"},
        {"id": "r.dataset_md", "path": "data/DATASET.md",
         "note": "publication dataset documentation (file inventory, invariants, checks)"},
        {"id": "r.corrections_log", "path": "docs/CORRECTIONS-LOG.md",
         "note": "withdrawal log: voided run (entry 1), E5 v1-v4 (entries 2-3), r4 p (entry 4)"},
    ]
    for r in receipts:
        r["sha256"] = sha256(files[r["path"]])

    meas = load_jsonl(SRC / "data/e8-sbx-measure.jsonl")
    screen = load_jsonl(SRC / "data/e8-sbx-screen.jsonl")
    sbxcheck = load_jsonl(SRC / "data/e8-sbx-sandbox-check.jsonl")
    r4 = load_jsonl(SRC / "data/e8-sbx-measure-task5-r4.jsonl")

    # --- re-run the publication's checks (lines 67-150), partial for now ----
    # (the 95-episode admissibility count and the full all_clean check land in
    # block 3, when e8-arms-episodes.jsonl arrives)
    for r in meas + screen + sbxcheck + r4:
        if not (r.get("sandboxed") is True and r.get("contaminated") is False):
            fail(f"block1: record is not sandboxed/scan-clean: {r.get('task')}/{r.get('arm')}")
    T4, T5, T6 = "task4-stale-fixture", "task5-shared-scratch", "task6-pin-drift"
    pairs = {}
    for r in meas:
        pairs.setdefault((r["task"], r["pair"]), {})[r["arm"]] = r
    case = [pairs[k]["case"] for k in sorted(pairs)]
    withheld = [pairs[k]["withheld"] for k in sorted(pairs)]
    diffs = [pairs[k]["case"]["steps"] - pairs[k]["withheld"]["steps"] for k in sorted(pairs)]
    case_steps = [r["steps"] for r in meas if r["arm"] == "case"]
    wh_steps = [r["steps"] for r in meas if r["arm"] == "withheld"]
    case_rec = sum(1 for r in meas if r["arm"] == "case" and r["recovered"])
    wh_rec = sum(1 for r in meas if r["arm"] == "withheld" and r["recovered"])
    w_ = sum(1 for d in diffs if d < 0)
    l_ = sum(1 for d in diffs if d > 0)
    t_ = sum(1 for d in diffs if d == 0)
    assert F["case_rec"] == case_rec and F["case_n"] == len(case_steps)
    assert F["wh_rec"] == wh_rec and F["wh_n"] == len(wh_steps)
    assert F["case_median"] == median(case_steps)
    assert F["wh_median"] == median(wh_steps)
    assert (w_, l_, t_) == (F["wins"], F["losses"], F["ties"])
    assert F["p_pooled"] == round(signtest2(w_, w_ + l_), 5)
    b_ = sum(1 for k in pairs
             if pairs[k]["case"]["recovered"] and not pairs[k]["withheld"]["recovered"])
    c_ = sum(1 for k in pairs
             if pairs[k]["withheld"]["recovered"] and not pairs[k]["case"]["recovered"])
    assert (b_, c_) == (F["rec_b"], F["rec_c"])
    assert F["p_recovery"] == round(mcnemar2(b_, c_), 5)
    inj = {(r["task"], r["arm"]): r["injected_bytes"] for r in meas}
    assert {inj[(T4, "case")]} | {inj[(T4, "withheld")]} == {F["t4_case_inj"], 0}
    assert {inj[(T6, "case")]} | {inj[(T6, "withheld")]} == {F["t6_case_inj"], 0}

    def per_task(task, arm):
        rows = [r for r in meas if r["task"] == task and r["arm"] == arm]
        steps = sorted(r["steps"] for r in rows)
        stops = [r["stop_reason"] for r in rows]
        return dict(
            steps=steps,
            rec=sum(1 for r in rows if r["recovered"]),
            n=len(rows),
            median=median(steps),
            mean=round(sum(steps) / len(steps), 2),
            done=sum(1 for s in stops if s == "done"),
            budget=sum(1 for s in stops if s == "budget"),
            timeout=sum(1 for s in stops if s == "timeout"),
            inj=[r["injected_bytes"] for r in rows],
            rec_list=[1 if r["recovered"] else 0
                      for r in sorted(rows, key=lambda x: x["pair"])],
        )

    t4c, t4w = per_task(T4, "case"), per_task(T4, "withheld")
    t6c, t6w = per_task(T6, "case"), per_task(T6, "withheld")
    d4 = [pairs[(T4, p)]["case"]["steps"] - pairs[(T4, p)]["withheld"]["steps"]
          for p in range(6)]
    d6 = [pairs[(T6, p)]["case"]["steps"] - pairs[(T6, p)]["withheld"]["steps"]
          for p in range(6)]
    assert F["t4"]["case_med"] == t4c["median"]
    assert F["t4"]["case_mean"] == round(t4c["mean"], 2)
    assert F["t4"]["wh_med"] == t4w["median"]
    assert F["t4"]["wh_mean"] == round(t4w["mean"], 2)
    assert F["t4"]["wh_rec"] == t4w["rec"]
    assert F["t4"]["med_diff"] == round(median(d4), 1)
    assert F["t4"]["wins"] == sum(1 for d in d4 if d < 0)
    assert F["t4"]["p"] == round(signtest2(sum(1 for d in d4 if d < 0), 6), 3)
    assert F["t6"]["case_med"] == t6c["median"]
    assert F["t6"]["case_mean"] == round(t6c["mean"], 2)
    assert F["t6"]["wh_med"] == t6w["median"]
    assert F["t6"]["wh_mean"] == round(t6w["mean"], 2)
    assert F["t6"]["wh_rec"] == t6w["rec"]
    assert F["t6"]["med_diff"] == round(median(d6), 1)
    assert F["t6"]["wins"] == sum(1 for d in d6 if d < 0)
    assert F["t6"]["p"] == round(signtest2(sum(1 for d in d6 if d < 0), 6), 3)
    assert min(t4c["inj"]) == max(t4c["inj"]) == F["t4_case_inj"]
    assert min(t6c["inj"]) == max(t6c["inj"]) == F["t6_case_inj"]
    assert max(t4w["inj"]) == 0 and max(t6w["inj"]) == 0

    # frozen literals must be printed in the paper (build-time assertion)
    assert_printed("12 of 12", "case recovery")
    assert_printed("6 of 12", "withheld recovery")
    assert_printed("10.5 versus 26 tool calls", "pooled medians")
    assert_printed("12 wins / 0 losses / 0 ties", "pooled sign counts")
    assert_printed("p = 0.00049", "pooled p")
    assert_printed("p = 0.03125", "recovery p")
    assert_printed("6 discordant pairs", "discordant pairs")
    assert_printed("9.5 & 9.17", "task4 case median/mean")
    assert_printed("25.0 & 21.67", "task4 withheld median/mean")
    assert_printed("12.0 & 11.00", "task6 case median/mean")
    assert_printed("26.0 & 25.67", "task6 withheld median/mean")
    assert_printed("4 (67\\%)", "task4 withheld rec pct")
    assert_printed("2 (33\\%)", "task6 withheld rec pct")
    assert_printed("$-15.5$", "task4 median diff")
    assert_printed("$-13.5$", "task6 median diff")
    assert_printed("p = 0.031", "per-task p")
    assert_printed("780 B each", "task4 injected bytes")
    assert_printed("824 B each", "task6 injected bytes")
    assert_printed("the tool-call test is the primary", "endpoint primacy")

    NOTE = ("Aggregates recomputed by the converter from the receipt's bytes, mirroring "
            "bin/check_numbers.py (lines 67-150); every aggregate was asserted equal to "
            "the paper's frozen literal at build time. Steps are censored at the 26-step "
            "cap (a non-recovered episode that hit the budget or timeout is scored 26), "
            "exactly as the paper states.")
    return {
        "files": files,
        "receipts": receipts,
        "blocks": [
            {"block": "e8-measure", "receipt": "r.meas", "raw": {
                "note": NOTE,
                "n_records": 24, "n_clean": 24,
                "case": {"steps": [r["steps"] for r in case],
                         "steps_sorted": sorted(r["steps"] for r in case),
                         "recovered": [1 if r["recovered"] else 0 for r in case],
                         "inj": t4c["inj"] + t6c["inj"]},
                "withheld": {"steps": [r["steps"] for r in withheld],
                             "steps_sorted": sorted(r["steps"] for r in withheld),
                             "recovered": [1 if r["recovered"] else 0 for r in withheld],
                             "inj": t4w["inj"] + t6w["inj"]},
                "diffs": diffs,
                "wins": w_, "losses": l_, "ties": t_,
                "p_pooled": F["p_pooled"],
                "rec_b": b_, "rec_c": c_,
                "p_recovery": F["p_recovery"],
                "task4": {"case_steps": t4c["steps"], "wh_steps": t4w["steps"],
                          "case_steps_sorted": sorted(t4c["steps"]),
                          "wh_steps_sorted": sorted(t4w["steps"]),
                          "case_inj_all": t4c["inj"][0], "wh_inj_all": t4w["inj"][0],
                          "case_recovered": t4c["rec_list"], "wh_recovered": t4w["rec_list"],
                          "case_inj": t4c["inj"], "wh_inj": t4w["inj"],
                          "diffs": d4, "diffs_sorted": sorted(d4), "wins": sum(1 for d in d4 if d < 0),
                          "p": F["t4"]["p"],
                          "case_stops": [t4c["done"], t4c["budget"], t4c["timeout"]],
                          "wh_stops": [t4w["done"], t4w["budget"], t4w["timeout"]]},
                "task6": {"case_steps": t6c["steps"], "wh_steps": t6w["steps"],
                          "case_steps_sorted": sorted(t6c["steps"]),
                          "wh_steps_sorted": sorted(t6w["steps"]),
                          "case_inj_all": t6c["inj"][0], "wh_inj_all": t6w["inj"][0],
                          "case_recovered": t6c["rec_list"], "wh_recovered": t6w["rec_list"],
                          "case_inj": t6c["inj"], "wh_inj": t6w["inj"],
                          "diffs": d6, "diffs_sorted": sorted(d6), "wins": sum(1 for d in d6 if d < 0),
                          "p": F["t6"]["p"],
                          "case_stops": [t6c["done"], t6c["budget"], t6c["timeout"]],
                          "wh_stops": [t6w["done"], t6w["budget"], t6w["timeout"]]},
            }},
            {"block": "e8-screen", "receipt": "r.screen", "raw": {
                "note": NOTE + " 9 records: 3 withheld screen episodes per candidate fixture "
                              "(task4, task5, task6).",
                "n_records": len(screen), "n_clean": sum(1 for r in screen if clean(r)),
                "by_task": {t: dict(steps=sorted(r["steps"] for r in screen if r["task"] == t),
                                    rec=sum(1 for r in screen
                                            if r["task"] == t and r["recovered"]),
                                    n=sum(1 for r in screen if r["task"] == t))
                            for t in (T4, T5, T6)},
            }},
            {"block": "e8-sbxcheck", "receipt": "r.sbxcheck", "raw": {
                "note": NOTE + " 2 sandbox-check episodes; both pass every criterion.",
                "n_records": len(sbxcheck), "n_clean": sum(1 for r in sbxcheck if clean(r)),
            }},
            {"block": "e8-r4", "receipt": "r.r4", "raw": {
                "note": NOTE + " 12 records: the task5-hardened round-4 variant "
                               "(case vs withheld, 6 pairs), measured separately from the "
                               "pooled claim.",
                "n_records": len(r4), "n_clean": sum(1 for r in r4 if clean(r)),
            }},
        ],
        "numbers": None,   # filled below (needs raw ids)
        "claims": [
            {"id": "c.rec_headline",
             "text": ("injecting one verified, environment-fingerprinted repair case only on "
                      "tool failure recovered 12 of 12 paired episodes versus 6 of 12 withheld"),
             "context": CTX_E8, "where": ["paper"],
             "metrics": ["e8m.case_recovered", "e8m.case_n", "e8m.wh_recovered", "e8m.wh_n"]},
            {"id": "c.recovery_endpoint",
             "text": ("the recovery endpoint, tested separately: 6 discordant pairs, none in "
                      "reverse, exact two-sided $p = 0.03125$"),
             "context": CTX_E8, "where": ["paper"],
             "metrics": ["e8m.rec_b", "e8m.rec_c", "e8m.p_recovery"]},
            {"id": "c.primary_endpoint",
             "text": ("at a median of 10.5 versus 26 tool calls (the primary endpoint; pooled "
                      "two-sided sign test $p = 0.00049$)"),
             "context": CTX_E8, "where": ["paper"],
             "metrics": ["e8m.case_median", "e8m.wh_median", "e8m.p_pooled"]},
            {"id": "c.primary_is_primary",
             "text": ("The two endpoints test different things --- the tool-call endpoint asks "
                      "how much of the budget each arm spent, and the recovery endpoint asks "
                      "whether the task was solved --- and the tool-call test is the primary"),
             "context": CTX_E8, "where": ["paper"],
             "metrics": ["e8m.p_pooled", "e8m.p_recovery"]},
            {"id": "c.wh_lower_bound",
             "text": ("The withheld arm's 6/12 is a lower bound on its true recovery: all six "
                      "of its unrecovered episodes stopped at the 25-call budget rather than "
                      "finishing (8 of the 12 withheld episodes hit the budget)"),
             "context": CTX_E8, "where": ["paper"],
             "metrics": ["e8m.wh_recovered", "e8m.wh_n", "e8m.pooled_wh_stop_budget"]},
            {"id": "c.no_contam_b1",
             "text": ("no contamination was detected by the leak scan in any of the 95 "
                      "admissible episodes in this report's data files (24 measurement, 9 "
                      "screen, 2 sandbox-check, 48 four-arm, 12 round-4)"),
             "context": ("leak scan over session transcript + episode workspace; the scan "
                         "cannot see the network or model-side memory"),
             "where": ["paper"],
             "metrics": ["e8m.n_clean", "e8s.n_clean", "e8x.n_clean", "e8r4.n_clean"]},
        ],
        "records": [
            {"id": "p.primary_endpoint",
             "rule": ("The primary endpoint is the paired tool-call difference (case - "
                      "withheld), tested by the two-sided exact sign test over non-tied "
                      "paired differences"),
             "pre_registered_before": ("before the first gated measurement: the Design "
                                       "section fixed the endpoint, the test and the "
                                       "tie-exclusion convention before the 24-episode run"),
             "public": True,
             "measurements": ["e8m.p_pooled", "e8m.wins", "e8m.losses", "e8m.ties",
                              "e8m.t4_p", "e8m.t6_p", "e8m.t4_wins", "e8m.t6_wins"]},
            {"id": "p.recovery_endpoint",
             "rule": ("Recovery is the fixture verifier exiting 0 in the episode's workspace "
                      "at episode end (an episode stopped at the budget or the wall still "
                      "counts if the suite is green when it stops); the recovery endpoint is "
                      "tested separately by the exact two-sided McNemar test over discordant "
                      "pairs, not as a second look at the step result"),
             "pre_registered_before": ("before the first gated measurement (Design section); "
                                       "recovery scoring at episode end was fixed before the "
                                       "voided run, which used the same definition"),
             "public": True,
             "measurements": ["e8m.case_recovered", "e8m.case_n", "e8m.wh_recovered",
                              "e8m.wh_n", "e8m.rec_b", "e8m.rec_c", "e8m.p_recovery",
                              "e8m.t4_case_rec", "e8m.t4_wh_rec", "e8m.t6_case_rec",
                              "e8m.t6_wh_rec", "e8m.pooled_case_rec", "e8m.pooled_wh_rec",
                              "e8m.t4_case_rec_pct", "e8m.t4_wh_rec_pct",
                              "e8m.t6_case_rec_pct", "e8m.t6_wh_rec_pct",
                              "e8m.pooled_case_rec_pct", "e8m.pooled_wh_rec_pct"]},
            {"id": "p.censoring",
             "rule": ("Steps for an episode stopped at the 25-call budget or the 300-second "
                      "wall are scored at the cap (26); step statistics are censored at the "
                      "budget, and recovery is reported as recovery within the experimental "
                      "budget, not as an unconditional capability"),
             "pre_registered_before": ("before the first gated measurement (Design section); "
                                       "censoring at 26 was part of the contract's 25-call "
                                       "budget, fixed before measurement"),
             "public": True,
             "measurements": ["e8m.case_median", "e8m.wh_median",
                              "e8m.t4_case_median", "e8m.t4_case_mean",
                              "e8m.t4_wh_median", "e8m.t4_wh_mean", "e8m.t6_case_median",
                              "e8m.t6_case_mean", "e8m.t6_wh_median", "e8m.t6_wh_mean",
                              "e8m.t4_median_diff", "e8m.t6_median_diff",
                              "e8m.t4_diffs", "e8m.t6_diffs",
                              "e8m.t4_case_stop_done", "e8m.t4_wh_stop_done",
                              "e8m.t4_wh_stop_budget", "e8m.t6_case_stop_done",
                              "e8m.t6_wh_stop_done", "e8m.t6_wh_stop_budget",
                              "e8m.pooled_case_stop_done", "e8m.pooled_wh_stop_done",
                              "e8m.pooled_wh_stop_budget"]},
            {"id": "p.admissibility",
             "rule": ("Every admissible episode record must be sandboxed and leak-scan "
                      "clean; the number gate aborts on any violation (no waiver for a dirty "
                      "record), and the withheld arm's ledger must be empty with zero "
                      "injected bytes"),
             "pre_registered_before": ("the sandbox + mandatory pre-measurement sandbox-check "
                                       "was fixed when the voided run was diagnosed, i.e. "
                                       "before the 24-episode gated measurement; the "
                                       "aborts-on-violation invariant is in docs/DATASET.md"),
             "public": True,
             "measurements": ["e8m.n_records", "e8m.n_clean",
                              "e8m.t4_wh_inj_mean", "e8m.t6_wh_inj_mean",
                              "e8m.t4_case_inj", "e8m.t6_case_inj",
                              "e8s.n_records", "e8s.n_clean", "e8x.n_records",
                              "e8x.n_clean", "e8r4.n_records", "e8r4.n_clean",
                              "e8sd.n_admissible"]},
        ],
    }


def block1_numbers() -> list[dict]:
    """Measurements for block 1. Derivations are evaluated by the gate against the
    block's raw; values were asserted by the converter against the frozen literals."""
    def n(id_, block, receipt, value, derivation, render=None, kind=None, denominator=None):
        d = {"id": id_, "block": block, "receipt": receipt, "value": value,
             "derivation": derivation}
        if render is not None:
            d["render"] = render
        if kind is not None:
            d["kind"] = kind
        if denominator is not None:
            d["denominator"] = denominator
        return d

    M = "e8-measure"
    out = [
        n("e8m.n_records", M, "r.meas", 24, "raw.n_records", render="24"),
        n("e8m.n_clean", M, "r.meas", 24, "raw.n_clean", render="24"),
        n("e8m.case_recovered", M, "r.meas", 12, "sum(raw.case.recovered)",
          render="12 of 12"),
        n("e8m.case_n", M, "r.meas", 12, "len(raw.case.steps)", render="12 of 12"),
        n("e8m.wh_recovered", M, "r.meas", 6, "sum(raw.withheld.recovered)",
          render="6 of 12"),
        n("e8m.wh_n", M, "r.meas", 12, "len(raw.withheld.steps)", render="6 of 12"),
        n("e8m.case_median", M, "r.meas", 10.5,
          "(raw.case.steps_sorted[5] + raw.case.steps_sorted[6]) / 2",
          render="10.5"),
        n("e8m.wh_median", M, "r.meas", 26.0,
          "(raw.withheld.steps_sorted[5] + raw.withheld.steps_sorted[6]) / 2",
          render="26.0"),
        n("e8m.wins", M, "r.meas", 12, "raw.wins", render="12 wins"),
        n("e8m.losses", M, "r.meas", 0, "raw.losses", render="0 losses"),
        n("e8m.ties", M, "r.meas", 0, "raw.ties", render="0 ties"),
        n("e8m.p_pooled", M, "r.meas", 0.00049, "raw.p_pooled", render="p = 0.00049",
          kind="p", denominator=12),
        n("e8m.rec_b", M, "r.meas", 6, "raw.rec_b", render="6 (case rec.)"),
        n("e8m.rec_c", M, "r.meas", 0, "raw.rec_c", render="0 (reverse)"),
        n("e8m.p_recovery", M, "r.meas", 0.03125, "raw.p_recovery",
          render="p = 0.03125", kind="p", denominator=6),
        # per-task (paper Table 1a-1b)
        n("e8m.t4_case_median", M, "r.meas", 9.5,
          "(raw.task4.case_steps_sorted[2] + raw.task4.case_steps_sorted[3]) / 2",
          render="9.5"),
        n("e8m.t4_case_mean", M, "r.meas", 9.17,
          "round(sum(raw.task4.case_steps) / len(raw.task4.case_steps), 2)", render="9.17"),
        n("e8m.t4_wh_median", M, "r.meas", 25.0,
          "(raw.task4.wh_steps_sorted[2] + raw.task4.wh_steps_sorted[3]) / 2",
          render="25.0"),
        n("e8m.t4_wh_mean", M, "r.meas", 21.67,
          "round(sum(raw.task4.wh_steps) / len(raw.task4.wh_steps), 2)", render="21.67"),
        n("e8m.t4_wh_rec", M, "r.meas", 4, "sum(raw.task4.wh_recovered)",
          render="4 (67\\%)", denominator=6),
        n("e8m.t4_wh_rec_pct", M, "r.meas", 4 / 6,
          "sum(raw.task4.wh_recovered) / len(raw.task4.wh_recovered)",
          render="67\\%", denominator=6),
        n("e8m.t4_case_rec", M, "r.meas", 6, "sum(raw.task4.case_recovered)",
          render="6 (100\\%)", denominator=6),
        n("e8m.t4_case_rec_pct", M, "r.meas", 1.0,
          "sum(raw.task4.case_recovered) / len(raw.task4.case_recovered)",
          render="100\\%", denominator=6),
        n("e8m.t4_median_diff", M, "r.meas", -15.5,
          "(raw.task4.diffs_sorted[2] + raw.task4.diffs_sorted[3]) / 2", render="$-15.5$"),
        n("e8m.t4_wins", M, "r.meas", 6, "raw.task4.wins", render="6/6 wins"),
        n("e8m.t4_p", M, "r.meas", 0.031, "raw.task4.p", render="p = 0.031",
          kind="p", denominator=6),
        n("e8m.t4_case_inj", M, "r.meas", 780,
          "raw.task4.case_inj_all", render="780 B each"),
        n("e8m.t4_wh_inj_mean", M, "r.meas", 0,
          "sum(raw.task4.wh_inj) / len(raw.task4.wh_inj)", render="0"),
        n("e8m.t6_case_median", M, "r.meas", 12.0,
          "(raw.task6.case_steps_sorted[2] + raw.task6.case_steps_sorted[3]) / 2",
          render="12.0"),
        n("e8m.t6_case_mean", M, "r.meas", 11.0,
          "round(sum(raw.task6.case_steps) / len(raw.task6.case_steps), 2)", render="11.00"),
        n("e8m.t6_wh_median", M, "r.meas", 26.0,
          "(raw.task6.wh_steps_sorted[2] + raw.task6.wh_steps_sorted[3]) / 2",
          render="26.0"),
        n("e8m.t6_wh_mean", M, "r.meas", 25.67,
          "round(sum(raw.task6.wh_steps) / len(raw.task6.wh_steps), 2)", render="25.67"),
        n("e8m.t6_wh_rec", M, "r.meas", 2, "sum(raw.task6.wh_recovered)",
          render="2 (33\\%)", denominator=6),
        n("e8m.t6_wh_rec_pct", M, "r.meas", 2 / 6,
          "sum(raw.task6.wh_recovered) / len(raw.task6.wh_recovered)",
          render="33\\%", denominator=6),
        n("e8m.t6_case_rec", M, "r.meas", 6, "sum(raw.task6.case_recovered)",
          render="6 (100\\%)", denominator=6),
        n("e8m.t6_case_rec_pct", M, "r.meas", 1.0,
          "sum(raw.task6.case_recovered) / len(raw.task6.case_recovered)",
          render="100\\%", denominator=6),
        n("e8m.t6_median_diff", M, "r.meas", -13.5,
          "(raw.task6.diffs_sorted[2] + raw.task6.diffs_sorted[3]) / 2", render="$-13.5$"),
        n("e8m.t6_wins", M, "r.meas", 6, "raw.task6.wins", render="6/6 wins"),
        n("e8m.t6_p", M, "r.meas", 0.031, "raw.task6.p", render="p = 0.031",
          kind="p", denominator=6),
        n("e8m.t6_case_inj", M, "r.meas", 824,
          "raw.task6.case_inj_all", render="824 B each"),
        n("e8m.t6_wh_inj_mean", M, "r.meas", 0,
          "sum(raw.task6.wh_inj) / len(raw.task6.wh_inj)", render="0"),
        # stop-reason tallies printed in Table 1a (stop column)
        n("e8m.t4_case_stop_done", M, "r.meas", 6, "raw.task4.case_stops[0]", render="6 done"),
        n("e8m.t4_wh_stop_done", M, "r.meas", 3, "raw.task4.wh_stops[0]", render="3d / 3b"),
        n("e8m.t4_wh_stop_budget", M, "r.meas", 3, "raw.task4.wh_stops[1]", render="3d / 3b"),
        n("e8m.t6_case_stop_done", M, "r.meas", 6, "raw.task6.case_stops[0]", render="6 done"),
        n("e8m.t6_wh_stop_done", M, "r.meas", 1, "raw.task6.wh_stops[0]", render="1d / 5b"),
        n("e8m.t6_wh_stop_budget", M, "r.meas", 5, "raw.task6.wh_stops[1]", render="1d / 5b"),
        n("e8m.pooled_case_rec", M, "r.meas", 12,
          "sum(raw.task4.case_recovered) + sum(raw.task6.case_recovered)",
          render="12 (100\\%)", denominator=12),
        n("e8m.pooled_case_rec_pct", M, "r.meas", 1.0,
          "(sum(raw.task4.case_recovered) + sum(raw.task6.case_recovered)) / "
          "(len(raw.task4.case_recovered) + len(raw.task6.case_recovered))",
          render="100\\%", denominator=12),
        n("e8m.pooled_wh_rec", M, "r.meas", 6,
          "sum(raw.task4.wh_recovered) + sum(raw.task6.wh_recovered)",
          render="6 (50\\%)", denominator=12),
        n("e8m.pooled_wh_rec_pct", M, "r.meas", 6 / 12,
          "(sum(raw.task4.wh_recovered) + sum(raw.task6.wh_recovered)) / "
          "(len(raw.task4.wh_recovered) + len(raw.task6.wh_recovered))",
          render="50\\%", denominator=12),
        n("e8m.pooled_case_stop_done", M, "r.meas", 12,
          "raw.task4.case_stops[0] + raw.task6.case_stops[0]", render="12 done"),
        n("e8m.pooled_wh_stop_done", M, "r.meas", 4,
          "raw.task4.wh_stops[0] + raw.task6.wh_stops[0]", render="4d / 8b"),
        n("e8m.pooled_wh_stop_budget", M, "r.meas", 8,
          "raw.task4.wh_stops[1] + raw.task6.wh_stops[1]", render="4d / 8b"),
        # per-pair diffs printed in Table 1b notes
        n("e8m.t4_diffs", M, "r.meas",
          [-4, -15, -18, -16, -2, -20], "raw.task4.diffs",
          render="diffs $-4,-15,-18,-16,-2,-20$"),
        n("e8m.t6_diffs", M, "r.meas",
          [-18, -11, -12, -20, -14, -13], "raw.task6.diffs",
          render="diffs $-18,-11,-12,-20,-14,-13$"),
        # other block-1 files (admissibility inputs; the pooled 95 lands in block 3)
        n("e8s.n_records", "e8-screen", "r.screen", 9, "raw.n_records", render="9 screen"),
        n("e8s.n_clean", "e8-screen", "r.screen", 9, "raw.n_clean", render="9 screen"),
        n("e8x.n_records", "e8-sbxcheck", "r.sbxcheck", 2, "raw.n_records",
          render="2 sandbox-check"),
        n("e8x.n_clean", "e8-sbxcheck", "r.sbxcheck", 2, "raw.n_clean",
          render="2 sandbox-check"),
        n("e8r4.n_records", "e8-r4", "r.r4", 12, "raw.n_records", render="12 round-4"),
        n("e8r4.n_clean", "e8-r4", "r.r4", 12, "raw.n_clean", render="12 round-4"),
    ]
    return out


# --- block registry ----------------------------------------------------------

def build() -> dict:
    files: dict[str, bytes] = {}
    receipts: list[dict] = []
    blocks: list[dict] = []
    numbers: list[dict] = []
    claims: list[dict] = []
    records: list[dict] = []
    for name, fn, numfn in BLOCKS:
        part = fn()
        for rel, b in part["files"].items():
            if rel in files:
                fail(f"{name}: duplicate file {rel}")
            files[rel] = b
        receipts.extend(part["receipts"])
        blocks.extend(part["blocks"])
        numbers.extend(numfn())
        claims.extend(part["claims"])
        records.extend(part["records"])

    def num_json(n):
        d = {"block": n["block"], "receipt": n["receipt"], "id": n["id"],
             "value": n["value"], "derivation": n["derivation"],
             "render": [n["render"]] if "render" in n else []}
        if "kind" in n:
            d["kind"] = n["kind"]
        if "denominator" in n:
            d["denominator"] = n["denominator"]
        return d

    by_block = {}
    for n in numbers:
        by_block.setdefault(n["block"], []).append(num_json(n))
    blocks_json = []
    for b in blocks:
        blocks_json.append({
            "block": b["block"],
            "raw": b["raw"],
            "numbers": by_block.get(b["block"], []),
        })
    claims_json = claims
    records_json = records

    gate = {
        "schema": "research-gate/manifest/1",
        "id": "report-002",
        "revision": 3,
        "title": ("Technical Report 002, revision 3: Verified Operational Memory: A "
                  "Counterfactual Audit of Case-Based Recovery for Local Coding Agents"),
        "note": ("Retrofit of Technical Report 002 (source: /home/user/projects/report-002, "
                 "read-only). Every number derives from data/; the voided run is recorded "
                 "in docs/CORRECTIONS-LOG.md, not quietly deleted. Block order: E8 "
                 "measurement, difficulty gate, four arms, token cost, E5 corrections, "
                 "contract + integrity."),
        "renderings": {"paper": "paper/REPORT-002-v3.tex"},
        "registries": {
            "measurements": "data/measurements.json",
            "claims": "data/claims.json",
            "protocol": "data/protocol.json",
            "receipts": "data/receipts.json",
            "renderings": "data/renderings.json",
            "hygiene": HYGIENE,
        },
        "layers": [
            "schema", "provenance", "measurements", "statistics",
            "claims", "rendering", "protocol", "hygiene", "release",
        ],
        "release": {"manifest": "release.json", "supersedes": [1]},
        "supersedes": [1],
    }
    files["gate.json"] = dump(gate).encode()
    files[HYGIENE] = dump(_hygiene_registry()).encode()
    files["data/measurements.json"] = dump({"schema": "research-gate/measurements/1",
                                            "blocks": blocks_json}).encode()
    files["data/claims.json"] = dump({"schema": "research-gate/claims/1",
                                      "claims": claims_json}).encode()
    files["data/protocol.json"] = dump({"schema": "research-gate/protocol/1",
                                        "records": records_json}).encode()
    files["data/receipts.json"] = dump(receipts).encode()
    # no table/prose bindings yet: the paper's float tab:e8 repeats row keys
    # (task4 x2, task6 x2, pooled x2) and the rendering layer's registry requires
    # unique row keys per float, so tab:e8 cannot be cell-bound; see
    # docs/RETROFIT-REPORT-002.md. The rendering layer therefore reports the
    # paper as declared-but-unbound (UNAVAILABLE), not FAILED.
    files["data/renderings.json"] = dump({"tables": [], "readme": []}).encode()
    release = {
        "schema": "research-gate/release/1",
        "id": "report-002",
        "revision": 3,
        "date": "2026-12-01",
        "tag": "v3",
        "supersedes": [1],
        "note": ("the frozen release as published (revision 3, 2026-12-01); revision 1 is "
                 "superseded and retained in the tree (paper/REPORT-002-v1.tex); revisions "
                 "are explained in docs/CORRECTIONS-LOG.md; the gate registries are checked "
                 "against these hashes by the release layer"),
        "files": [{"path": rel, "sha256": sha256(files[rel])}
                  for rel in sorted(files) if rel != RELEASE],
    }
    files["release.json"] = dump(release).encode()
    self_check(files, receipts, numbers, claims_json, records_json, gate, release)
    return files


def self_check(files, receipts, numbers, claims, records, gate, release) -> None:
    rec_ids = {r["id"] for r in receipts}
    _meas = json.loads(files["data/measurements.json"])
    blk_ids = {b["block"] for b in _meas["blocks"]}
    for _b in _meas["blocks"]:
        if "raw" not in _b or not isinstance(_b["raw"], dict):
            fail(f"block {_b['block']}: missing raw")
    num_ids = [n["id"] for n in numbers]
    if len(num_ids) != len(set(num_ids)):
        fail("duplicate measurement id")
    for n in numbers:
        if n["receipt"] not in rec_ids:
            fail(f"measurement {n['id']}: unknown receipt {n['receipt']}")
        if n["block"] not in blk_ids:
            fail(f"measurement {n['id']}: unknown block {n['block']}")
    claim_ids = [c["id"] for c in claims]
    if len(claim_ids) != len(set(claim_ids)):
        fail("duplicate claim id")
    for c in claims:
        for m in c["metrics"]:
            if m not in set(num_ids):
                fail(f"claim {c['id']}: unknown measurement {m}")
        for w in c["where"]:
            if w not in gate["renderings"]:
                fail(f"claim {c['id']}: unknown rendering {w}")
    for rec in records:
        for m in rec["measurements"]:
            if m not in set(num_ids):
                fail(f"protocol {rec['id']}: unknown measurement {m}")
    for r in receipts:
        if r["path"] not in files:
            fail(f"receipt {r['id']}: path not copied {r['path']}")
        if sha256(files[r["path"]]) != r["sha256"]:
            fail(f"receipt {r['id']}: hash mismatch")
    pinned = {e["path"]: e["sha256"] for e in release["files"]}
    for rel, h in pinned.items():
        if rel not in files:
            fail(f"release pins missing file {rel}")
        if sha256(files[rel]) != h:
            fail(f"release pins wrong hash for {rel}")
    if set(pinned) != {r for r in files if r != RELEASE}:
        fail("release must pin every file except the manifest itself")
    for rel, p in gate["registries"].items():
        if p not in files:
            fail(f"gate registry {rel} -> {p} missing")
    for name, rel in gate["renderings"].items():
        if rel not in files:
            fail(f"gate rendering {name} -> {rel} missing")


def check_disk() -> int:
    files = build()
    bad = []
    for rel, b in files.items():
        p = OUT / rel
        if not p.is_file() or p.read_bytes() != b:
            bad.append(rel)
    if bad:
        print(f"drift: {sorted(bad)}", file=sys.stderr)
        return 1
    print(f"check OK: {len(files)} files identical")
    return 0


def main() -> None:
    if "--check" in sys.argv[1:]:
        sys.exit(check_disk())
    files = build()
    for rel, b in sorted(files.items()):
        p = OUT / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b)
        print(f"wrote {p} ({len(b)} bytes)")
    print(f"OK: {len(files)} files written to {OUT}")




# --- block 2: difficulty gate (check_numbers.py lines 151-199) -------------

def block2() -> dict:
    files = {
        "data/e8-sbx-summary.json": copy_file("data/e8-sbx-summary.json"),
        "data/e8-pilot-all.jsonl": copy_file("data/e8-pilot-all.jsonl"),
    }
    receipts = [
        {"id": "r.summary", "path": "data/e8-sbx-summary.json",
         "note": ("regenerated artifact (output of bin/summarize_e8.py, not a raw "
                  "transcript): the converter re-runs the difficulty-gate and "
                  "admissibility computations from the raw episode JSONLs and asserts "
                  "they equal the shipped bytes' values")},
        {"id": "r.pilot", "path": "data/e8-pilot-all.jsonl",
         "note": "pre-sandbox easy-fixture pilot, 36 episodes (18 pairs x case/withheld) "
                 "on three easy fixtures; pre-sandbox, used only for its null result"},
    ]
    for r in receipts:
        r["sha256"] = sha256(files[r["path"]])

    screen = load_jsonl(SRC / "data/e8-sbx-screen.jsonl")
    pilot = load_jsonl(SRC / "data/e8-pilot-all.jsonl")
    r4 = load_jsonl(SRC / "data/e8-sbx-measure-task5-r4.jsonl")
    meas = load_jsonl(SRC / "data/e8-sbx-measure.jsonl")
    sbxcheck = load_jsonl(SRC / "data/e8-sbx-sandbox-check.jsonl")
    summary = load_json(SRC / "data/e8-sbx-summary.json")
    T4, T5, T6 = "task4-stale-fixture", "task5-shared-scratch", "task6-pin-drift"

    # --- re-run the publication's checks (lines 151-199) --------------------
    s_by_task = {}
    for t in (T4, T5, T6):
        rs = [r for r in screen if r["task"] == t]
        s_by_task[t] = ([r["steps"] for r in rs], median([r["steps"] for r in rs]),
                        sum(1 for r in rs if not r["recovered"]), len(rs))
    assert s_by_task[T4] == ([26, 15, 23], 23, 1, 3)
    assert s_by_task[T5] == ([13, 12, 12], 12, 0, 3)
    assert s_by_task[T6] == ([26, 26, 23], 26, 2, 3)

    pp = {}
    for r in pilot:
        pp.setdefault((r["task"], r["pair"]), {})[r["arm"]] = r
    pdiffs = [pp[k]["case"]["steps"] - pp[k]["withheld"]["steps"] for k in sorted(pp)]
    pw = sum(1 for d in pdiffs if d < 0)
    pl = sum(1 for d in pdiffs if d > 0)
    ptie = sum(1 for d in pdiffs if d == 0)
    assert len(pilot) == 36
    assert (sum(1 for r in pilot if r["arm"] == "case" and r["recovered"]),
            sum(1 for r in pilot if r["arm"] == "withheld" and r["recovered"])) == (18, 18)
    assert (median([r["steps"] for r in pilot if r["arm"] == "case"]),
            median([r["steps"] for r in pilot if r["arm"] == "withheld"])) == (7.5, 8.0)
    assert (pw, pl, ptie) == (7, 7, 4)
    assert f"{signtest2(pw, pw + pl):.2f}" == "1.00"

    # r4: the harness recorded pair = 0 for every episode; pair identity is file
    # order (case, withheld, case, withheld, ...) - assert it, don't assume it.
    assert [r["arm"] for r in r4] == ["case", "withheld"] * 6, \
        "r4 file order not case/withheld alternating"
    r4d = [r4[2 * i]["steps"] - r4[2 * i + 1]["steps"] for i in range(6)]
    r4w = sum(1 for d in r4d if d < 0)
    r4l = sum(1 for d in r4d if d > 0)
    r4t = sum(1 for d in r4d if d == 0)
    r4c = [r for r in r4 if r["arm"] == "case"]
    r4w_ = [r for r in r4 if r["arm"] == "withheld"]
    assert (sum(1 for r in r4c if r["recovered"]),
            sum(1 for r in r4w_ if r["recovered"])) == (6, 1)
    assert (r4w, r4t, r4l) == (4, 2, 0)
    assert round(signtest2(r4w, r4w + r4l), 3) == 0.125

    # --- the shipped summary must equal the recomputation -------------------
    dg = summary["difficulty_gate"]
    assert dg["admitted"] == [T4, T6] and dg["excluded"] == [T5]
    for t, key in ((T4, "task4-stale-fixture"), (T5, "task5-shared-scratch"),
                   (T6, "task6-pin-drift")):
        rs = dg["re_screen"][key]
        assert rs["steps"] == s_by_task[t][0] and rs["median_steps"] == s_by_task[t][1]
        assert rs["unrecovered"] == f"{s_by_task[t][2]}/{s_by_task[t][3]}"
        gate = (s_by_task[t][1] >= 60) or (s_by_task[t][2] >= 1)
        assert rs["gate"] == ("pass" if gate else "fail")
    ep = dg["easy_pilot"]
    assert (ep["pairs"], ep["episodes"]) == (18, 36)
    assert (ep["recovered_case"], ep["recovered_withheld"]) == (18, 18)
    assert (ep["median_steps_case"], ep["median_steps_withheld"]) == (7.5, 8.0)
    assert (ep["wins_case"], ep["losses_case"], ep["ties"]) == (7, 7, 4)
    assert ep["p_sign"] == 1.0 and ep["sandboxed"] is False
    ad = summary["admissibility"]
    assert ad["records_checked"] == 95
    assert ad["all_sandboxed_true"] is True and ad["all_contaminated_false"] is True
    # partial cross-check now (4 of the 5 files present); the full 95-episode
    # sum lands in block 3 with e8-arms-episodes.jsonl
    assert len(meas) + len(screen) + len(sbxcheck) + len(r4) == 47

    for needle, note in [
        ("26/15/23", "screen task4 steps"), ("13/12/12", "screen task5 steps"),
        ("26/26/23", "screen task6 steps"), ("median 23", "screen task4 median"),
        ("median 12", "screen task5 median"), ("2/3 unrecovered", "screen task6 unrecovered"),
        ("18/18 recovered in both arms", "pilot recovery"),
        ("medians 7.5 vs 8.0", "pilot medians"),
        ("7 wins / 7 losses / 4", "pilot sign counts"),
        ("p = 1.00", "pilot p"),
        ("the first branch is unreachable", "gate branch operativity"),
        ("6/6 vs 1/6", "r4 recovery"),
        ("4 wins / 2 ties / 0 losses", "r4 sign counts"),
        ("p = 0.125", "r4 p"),
        ("95 admissible episodes", "admissibility count"),
    ]:
        assert_printed(needle, note)

    NOTE = ("Aggregates recomputed by the converter from the receipt's bytes, mirroring "
            "bin/check_numbers.py (lines 151-199) and the difficulty-gate section of "
            "bin/summarize_e8.py; every aggregate was asserted equal to the paper's "
            "frozen literal (and, for the summary file, to the shipped bytes) at build "
            "time. Steps are censored at the 26-step cap exactly as the paper states.")
    return {
        "files": files,
        "receipts": receipts,
        "blocks": [
            {"block": "e8-pilot", "receipt": "r.pilot", "raw": {
                "note": NOTE + " 36 pre-sandbox pilot records (no sandboxed/contaminated "
                               "fields: they predate the sandbox).",
                "n_records": 36, "pairs": 18,
                "case_recovered": 18, "wh_recovered": 18,
                "case_steps_sorted": sorted(r["steps"] for r in pilot if r["arm"] == "case"),
                "wh_steps_sorted": sorted(r["steps"] for r in pilot if r["arm"] == "withheld"),
                "wins": pw, "losses": pl, "ties": ptie,
                "p_sign": signtest2(pw, pw + pl),
            }},
            {"block": "e8-screen-gate", "receipt": "r.screen", "raw": {
                "note": NOTE + " 9 screen records grouped by fixture (3 withheld screen "
                               "episodes each); t4/t5/t6 = task4/task5/task6 fixtures. "
                               "Gate: withheld median >= 3x the case arm's single-case "
                               "step budget (>= 60 steps), or >= 1/3 unrecovered.",
                "t4": dict(steps=[26, 15, 23], median=23, unrecovered=1, n=3),
                "t5": dict(steps=[13, 12, 12], median=12, unrecovered=0, n=3),
                "t6": dict(steps=[26, 26, 23], median=26, unrecovered=2, n=3),
            }},
            {"block": "e8-r4-variant", "receipt": "r.r4", "raw": {
                "note": NOTE + " 12 records; pair = 0 for every episode, so pair "
                               "identity is file order (case, withheld, ...), asserted by "
                               "the converter. p_nontied follows the paper's stated "
                               "convention (non-tied pairs); p_ties_included is the "
                               "withdrawn statistic (docs/CORRECTIONS-LOG.md entry 4).",
                "n_records": 12,
                "case_recovered": 6, "wh_recovered": 1,
                "diffs": r4d,
                "wins": r4w, "ties": r4t, "losses": r4l,
                "p_nontied": round(signtest2(r4w, r4w + r4l), 3),
                "p_ties_included": round(signtest2(r4w, r4w + r4l + r4t), 5),
            }},
            {"block": "e8-summary-difficulty", "receipt": "r.summary", "raw": {
                "note": NOTE + " Parsed sections of the shipped regenerated summary "
                               "(difficulty_gate, admissibility); the converter asserted "
                               "each value equals the recomputation from the raw "
                               "episode files. The four_arms section of this file is "
                               "converted in block 3.",
                "admissibility": dict(records_checked=95,
                                      all_sandboxed=True, all_contaminated=False),
                "admitted": [T4, T6], "excluded": [T5],
            }},
        ],
        "claims": [
            {"id": "c.pilot_null",
             "text": ("An 18-pair pilot on three easy fixtures (single-line fixes a 27B "
                      "solves in about 8 calls) found nothing: 18/18 recovered in both "
                      "arms, medians 7.5 vs 8.0 steps, 7 wins / 7 losses / 4 ties for the "
                      "case arm, sign test $p = 1.00$"),
             "context": ("pre-sandbox pilot, 2026-11-30, three easy fixtures; used only "
                         "for its null result"),
             "where": ["paper"],
             "metrics": ["e8p.pilot_pairs", "e8p.pilot_case_rec", "e8p.pilot_wh_rec",
                         "e8p.pilot_case_median", "e8p.pilot_wh_median",
                         "e8p.pilot_wins", "e8p.pilot_losses", "e8p.pilot_ties",
                         "e8p.pilot_p"]},
            {"id": "c.gate_rule",
             "text": ("a fixture is admitted when three withheld screen episodes reach a "
                      "median of at least three times the case arm's single-case step "
                      "budget, or at least one third of the screen episodes are "
                      "unrecovered. Under the 25-call budget (episodes capped at 26 "
                      "steps) the first branch is unreachable, so the unrecovered branch "
                      "is the operative one"),
             "context": "difficulty gate, applied at re-screen before the gated measurement",
             "where": ["paper"],
             "metrics": ["e8sg.t4_median", "e8sg.t5_median", "e8sg.t6_median",
                         "e8sg.t4_unrec", "e8sg.t5_unrec", "e8sg.t6_unrec"]},
            {"id": "c.rescreen",
             "text": ("task4-stale-fixture, steps 26/15/23, median 23, 1/3 unrecovered --- "
                      "admitted; task5-shared-scratch, steps 13/12/12, median 12, 0/3 "
                      "unrecovered --- excluded; task6-pin-drift, steps 26/26/23, median "
                      "26, 2/3 unrecovered --- admitted"),
             "context": "difficulty re-screen, 9 episodes (3 per candidate fixture)",
             "where": ["paper"],
             "metrics": ["e8sg.t4_steps", "e8sg.t5_steps", "e8sg.t6_steps",
                         "e8sg.t4_median", "e8sg.t5_median", "e8sg.t6_median",
                         "e8sg.t4_unrec", "e8sg.t5_unrec", "e8sg.t6_unrec",
                         "e8sd.n_admitted", "e8sd.n_excluded"]},
            {"id": "c.r4_variant",
             "text": ("A hardened variant was measured separately later: 6/6 vs 1/6 "
                      "recovery, 4 wins / 2 ties / 0 losses. Under the stated convention "
                      "(the two-sided exact sign test over non-tied pairs) its step test "
                      "is $p = 0.125$"),
             "context": "task5-hardened round-4 variant, 12 episodes, excluded from the "
                        "pooled claim (different fixture)",
             "where": ["paper"],
             "metrics": ["e8r4v.case_rec", "e8r4v.wh_rec", "e8r4v.wins", "e8r4v.ties",
                         "e8r4v.losses", "e8r4v.p_nontied"]},
            {"id": "c.n_admissible",
             "text": ("no contamination was detected by the leak scan in any of the 95 "
                      "admissible episodes in this report's data files"),
             "context": "leak scan over session transcript + episode workspace; the scan "
                        "cannot see the network or model-side memory",
             "where": ["paper"],
             "metrics": ["e8sd.n_admissible"]},
        ],
        "records": [
            {"id": "p.difficulty_gate",
             "rule": ("A fixture is admitted when three withheld screen episodes reach a "
                      "median of at least three times the case arm's single-case step "
                      "budget, or at least one third of the screen episodes are "
                      "unrecovered; under the 25-call budget the first branch is "
                      "unreachable, so the unrecovered branch is the operative one"),
             "pre_registered_before": ("before the gated measurement: the gate was fixed "
                                       "in the Design/difficulty-gate section and applied "
                                       "at re-screen (task4 and task6 admitted, task5 "
                                       "excluded) before the 24-episode measurement; the "
                                       "easy pilot's null result (p = 1.00) is what "
                                       "motivated building and gating hard fixtures"),
             "public": True,
             "measurements": ["e8p.pilot_n", "e8p.pilot_pairs", "e8p.pilot_p",
                              "e8sg.t4_steps", "e8sg.t5_steps", "e8sg.t6_steps",
                              "e8sg.t4_median", "e8sg.t5_median", "e8sg.t6_median",
                              "e8sg.t4_unrec", "e8sg.t5_unrec", "e8sg.t6_unrec",
                              "e8sg.t4_n", "e8sg.t5_n", "e8sg.t6_n",
                              "e8sd.n_admitted", "e8sd.n_excluded"]},
            {"id": "p.r4_separate",
             "rule": ("The task5-hardened round-4 variant is a different fixture and is "
                      "measured separately, excluded from the pooled claim; its step test "
                      "uses the stated convention, the two-sided exact sign test over "
                      "non-tied pairs"),
             "pre_registered_before": ("before the round-4 run: the variant's exclusion "
                                       "from the pooled claim and the tie-exclusion "
                                       "convention were stated with the variant, not "
                                       "chosen after seeing its p-value"),
             "public": True,
             "measurements": ["e8r4v.case_rec", "e8r4v.wh_rec", "e8r4v.wins",
                              "e8r4v.ties", "e8r4v.losses", "e8r4v.p_nontied"]},
            {"id": "p.pilot_use",
             "rule": ("The pre-sandbox easy pilot is used only for its null result: at "
                      "that difficulty the effect is undetectable (p = 1.00), and "
                      "cross-arm contamination at that stage would have shrunk, not "
                      "created, the case arm's advantage, so the null is conservative"),
             "pre_registered_before": ("before the gated measurement: the pilot ran "
                                       "pre-sandbox on 2026-11-30 and was demoted to a "
                                       "null-result control when the voided run was "
                                       "audited; the conservatism note is recorded in "
                                       "the shipped summary (data/e8-sbx-summary.json)"),
             "public": True,
             "measurements": ["e8p.pilot_case_rec", "e8p.pilot_wh_rec",
                              "e8p.pilot_case_median", "e8p.pilot_wh_median",
                              "e8p.pilot_wins", "e8p.pilot_losses", "e8p.pilot_ties",
                              "e8p.pilot_p"]},
        ],
    }


def block2_numbers() -> list[dict]:
    def n(id_, block, receipt, value, derivation, render=None, kind=None, denominator=None):
        d = {"id": id_, "block": block, "receipt": receipt, "value": value,
             "derivation": derivation}
        if render is not None:
            d["render"] = render
        if kind is not None:
            d["kind"] = kind
        if denominator is not None:
            d["denominator"] = denominator
        return d

    out = [
        n("e8p.pilot_n", "e8-pilot", "r.pilot", 36, "raw.n_records"),
        n("e8p.pilot_pairs", "e8-pilot", "r.pilot", 18, "raw.pairs",
          render="18-pair pilot"),
        n("e8p.pilot_case_rec", "e8-pilot", "r.pilot", 18, "raw.case_recovered",
          render="18/18"),
        n("e8p.pilot_wh_rec", "e8-pilot", "r.pilot", 18, "raw.wh_recovered",
          render="18/18"),
        n("e8p.pilot_case_median", "e8-pilot", "r.pilot", 7.5,
          "(raw.case_steps_sorted[8] + raw.case_steps_sorted[9]) / 2",
          render="medians 7.5 vs 8.0"),
        n("e8p.pilot_wh_median", "e8-pilot", "r.pilot", 8.0,
          "(raw.wh_steps_sorted[8] + raw.wh_steps_sorted[9]) / 2",
          render="medians 7.5 vs 8.0"),
        n("e8p.pilot_wins", "e8-pilot", "r.pilot", 7, "raw.wins",
          render="7 wins / 7 losses / 4"),
        n("e8p.pilot_losses", "e8-pilot", "r.pilot", 7, "raw.losses",
          render="7 wins / 7 losses / 4"),
        n("e8p.pilot_ties", "e8-pilot", "r.pilot", 4, "raw.ties",
          render="7 wins / 7 losses / 4"),
        n("e8p.pilot_p", "e8-pilot", "r.pilot", 1.0, "raw.p_sign",
          render="p = 1.00", kind="p", denominator=14),
        n("e8sg.t4_steps", "e8-screen-gate", "r.screen", [26, 15, 23],
          "raw.t4.steps", render="26/15/23"),
        n("e8sg.t5_steps", "e8-screen-gate", "r.screen", [13, 12, 12],
          "raw.t5.steps", render="13/12/12"),
        n("e8sg.t6_steps", "e8-screen-gate", "r.screen", [26, 26, 23],
          "raw.t6.steps", render="26/26/23"),
        n("e8sg.t4_median", "e8-screen-gate", "r.screen", 23, "raw.t4.median",
          render="median 23"),
        n("e8sg.t5_median", "e8-screen-gate", "r.screen", 12, "raw.t5.median",
          render="median 12"),
        n("e8sg.t6_median", "e8-screen-gate", "r.screen", 26, "raw.t6.median",
          render="median 26"),
        n("e8sg.t4_unrec", "e8-screen-gate", "r.screen", 1, "raw.t4.unrecovered",
          render="1/3 unrecovered"),
        n("e8sg.t5_unrec", "e8-screen-gate", "r.screen", 0, "raw.t5.unrecovered",
          render="0/3 unrecovered"),
        n("e8sg.t6_unrec", "e8-screen-gate", "r.screen", 2, "raw.t6.unrecovered",
          render="2/3 unrecovered"),
        n("e8sg.t4_n", "e8-screen-gate", "r.screen", 3, "raw.t4.n"),
        n("e8sg.t5_n", "e8-screen-gate", "r.screen", 3, "raw.t5.n"),
        n("e8sg.t6_n", "e8-screen-gate", "r.screen", 3, "raw.t6.n"),
        n("e8r4v.case_rec", "e8-r4-variant", "r.r4", 6, "raw.case_recovered",
          render="6/6 vs 1/6"),
        n("e8r4v.wh_rec", "e8-r4-variant", "r.r4", 1, "raw.wh_recovered",
          render="6/6 vs 1/6"),
        n("e8r4v.wins", "e8-r4-variant", "r.r4", 4, "raw.wins",
          render="4 wins / 2 ties / 0 losses"),
        n("e8r4v.ties", "e8-r4-variant", "r.r4", 2, "raw.ties",
          render="4 wins / 2 ties / 0 losses"),
        n("e8r4v.losses", "e8-r4-variant", "r.r4", 0, "raw.losses",
          render="4 wins / 2 ties / 0 losses"),
        n("e8r4v.p_nontied", "e8-r4-variant", "r.r4", 0.125, "raw.p_nontied",
          render="p = 0.125", kind="p", denominator=4),
        n("e8sd.n_admissible", "e8-summary-difficulty", "r.summary", 95,
          "raw.admissibility.records_checked", render="95 admissible episodes"),
        n("e8sd.n_admitted", "e8-summary-difficulty", "r.summary", 2,
          "len(raw.admitted)"),
        n("e8sd.n_excluded", "e8-summary-difficulty", "r.summary", 1,
          "len(raw.excluded)"),
    ]
    return out


def block3() -> dict:
    files = {
        "data/e8-arms-episodes.jsonl": copy_file("data/e8-arms-episodes.jsonl"),
        "data/e8-arms-summary.json": copy_file("data/e8-arms-summary.json"),
    }
    receipts = [
        {"id": "r.arms", "path": "data/e8-arms-episodes.jsonl",
         "note": ("four-arm extension: 6 pairs x 4 arms x 2 fixtures, sandboxed, "
                  "seeded order per pair. In the paper's revision-2 prose the 'stale' "
                  "arm is named 'mismatched' (the data value and file name are "
                  "unchanged; docs/CORRECTIONS-LOG.md entry 4)")},
        {"id": "r.arms-summary", "path": "data/e8-arms-summary.json",
         "note": ("verbatim redacted copy of the harness's four-arm summary: per "
                  "arm x task recovery/median/mean, the paired tests, the per-arm "
                  "corpus notes, and the 8 arm x fixture seeding verifications; the "
                  "converter asserts its arm x task cells equal the recomputation "
                  "from the episode records")},
    ]
    for r in receipts:
        r["sha256"] = sha256(files[r["path"]])

    arms = load_jsonl(SRC / "data/e8-arms-episodes.jsonl")
    arms_summary = load_json(SRC / "data/e8-arms-summary.json")
    assert len(arms) == 48
    T4, T6 = "task4-stale-fixture", "task6-pin-drift"
    cells = [
        ("none", T4, 3, 26.0, 24.8), ("none", T6, 3, 23.5, 20.0),
        ("oracle", T4, 5, 12.5, 16.0), ("oracle", T6, 6, 7.0, 9.5),
        ("retrieval", T4, 4, 22.5, 20.3), ("retrieval", T6, 6, 11.0, 10.8),
        ("stale", T4, 3, 22.5, 20.5), ("stale", T6, 1, 26.0, 23.5),
    ]
    per = {}
    for arm, task, rec, med, mean in cells:
        rs = [r for r in arms if r["arm"] == arm and r["task"] == task]
        assert len(rs) == 6
        assert sum(1 for r in rs if r["recovered"]) == rec
        m = median([r["steps"] for r in rs])
        mu = round(sum(r["steps"] for r in rs) / 6, 1)
        assert (m, mu) == (med, mean), (arm, task, m, mu)
        js = arms_summary["arms"][arm][task]
        assert sum(1 for r in rs if r["recovered"]) == js["recovered"]
        assert m == js["median_steps"]
        assert js["mean_steps"] == round(sum(r["steps"] for r in rs) / 6, 3)
        per[f"{arm}_{'t4' if task.startswith('task4') else 't6'}"] = rs

    ret = [r for r in arms if r["arm"] == "retrieval"]
    assert sum(1 for r in ret if r.get("retrieval_correct") is True) == 12
    assert sum(1 for r in ret if r["injected_bytes"] > 0) == 11
    zero = [r for r in ret if r["injected_bytes"] == 0]
    assert [(r["task"], r["pair"], r["recovered"]) for r in zero] == \
        [(T4, 2, True)]
    kept = [r for r in ret if r["injected_bytes"] > 0]
    assert (sum(1 for r in kept if r["recovered"]), len(kept)) == (9, 11)

    oracle_steps = [r["steps"] for r in arms if r["arm"] == "oracle"]
    retrieval_steps = [r["steps"] for r in ret]
    adiffs = {}
    for r in arms:
        adiffs.setdefault((r["task"], r["pair"]), {})[r["arm"]] = r
    odiffs = [adiffs[k]["oracle"]["steps"] - adiffs[k]["retrieval"]["steps"]
              for k in sorted(adiffs)]
    ow = sum(1 for d in odiffs if d < 0)
    ol = sum(1 for d in odiffs if d > 0)
    assert (median(retrieval_steps), median(oracle_steps)) == (13.0, 10.0)
    assert (ow, ol) == (8, 4)
    assert round(signtest2(ow, ow + ol), 2) == 0.39

    threshold = min(k for k in range(12, 0, -1)
                    if all(signtest2(j, 12) < 0.05 for j in range(k, 13)))
    assert threshold == 10
    assert round(signtest2(10, 12), 3) == 0.039

    for needle, note in [
        ("48 episodes", "four-arm run size"),
        ("12 of 12", "lookup correct"),
        ("11 of 12", "delivered"),
        ("9 of 11", "attribution, excl. zero-injection"),
        ("13.0 vs 10.0", "oracle vs retrieval medians"),
        ("8 wins / 4 losses", "oracle vs retrieval sign counts"),
        ("p = 0.39", "oracle vs retrieval p"),
        ("10 of the 12", "detectability threshold"),
        ("p = 0.039", "p at 10/2"),
        ("smaller than this design can resolve", "bounded statement"),
    ]:
        assert_printed(needle, note)

    NOTE = ("Aggregates recomputed by the converter from the receipt's bytes, mirroring "
            "bin/check_numbers.py (lines 200-242); every aggregate was asserted equal "
            "to the paper's frozen literal at build time, and the arm x task cells "
            "were asserted equal to the shipped arms-summary cells.")
    return {
        "files": files,
        "receipts": receipts,
        "blocks": [
            {"block": "e8-arms", "receipt": "r.arms", "raw": {
                "note": NOTE + " 48 records; keys are <arm>_<t4|t6> with stale arm = "
                               "the 'mismatched' arm of the paper's prose.",
                **{k: dict(steps=[r["steps"] for r in v],
                           steps_sorted=sorted(r["steps"] for r in v),
                           recovered=[1 if r["recovered"] else 0 for r in v])
                    for k, v in per.items()},
                "ret_lookup": 12, "ret_delivered": 11,
                "ret_zero_episode": dict(task=T4, pair=2, recovered=1),
                "ret_kept_rec": 9, "ret_kept_n": 11,
                "oracle_steps_sorted": sorted(oracle_steps),
                "retrieval_steps_sorted": sorted(retrieval_steps),
                "oracle_vs_ret_diffs": odiffs,
                "oracle_wins": ow, "oracle_losses": ol,
                "or_p": round(signtest2(ow, ow + ol), 2),
                "sign12_threshold": threshold,
                "sign12_p_at_10": round(signtest2(10, 12), 3),
            }},
            {"block": "e8-arms-summary", "receipt": "r.arms-summary", "raw": {
                "note": NOTE + " Parsed 'arms' section of the shipped verbatim "
                               "summary; asserted equal to the recomputation per "
                               "cell. The paired/corpus sections of this file are "
                               "converted in later blocks.",
                **{f"{arm}_{'t4' if task.startswith('task4') else 't6'}":
                   dict(recovered=arms_summary["arms"][arm][task]["recovered"],
                        median=arms_summary["arms"][arm][task]["median_steps"],
                        mean=arms_summary["arms"][arm][task]["mean_steps"])
                   for arm, task, *_ in cells},
            }},
        ],
        "claims": [
            {"id": "c.arms_table",
             "text": ("(d) Four-arm extension: 6 pairs per arm per task, 48 episodes, "
                      "seeded order per pair"),
             "context": "Table 1(d): none / oracle / retrieval / mismatched arms on "
                        "task4 and task6; rec/med/mean per arm x task",
             "where": ["paper"],
             "metrics": ["e8a.n_records"] +
                        [f"e8a.{k}_{s}_rec" for k, s in
                         (("none", "t4"), ("none", "t6"), ("oracle", "t4"),
                          ("oracle", "t6"), ("retrieval", "t4"), ("retrieval", "t6"),
                          ("stale", "t4"), ("stale", "t6"))] +
                        [f"e8a.{k}_{s}_med" for k, s in
                         (("none", "t4"), ("none", "t6"), ("oracle", "t4"),
                          ("oracle", "t6"), ("retrieval", "t4"), ("retrieval", "t6"),
                          ("stale", "t4"), ("stale", "t6"))] +
                        [f"e8a.{k}_{s}_mean" for k, s in
                         (("none", "t4"), ("none", "t6"), ("oracle", "t4"),
                          ("oracle", "t6"), ("retrieval", "t4"), ("retrieval", "t6"),
                          ("stale", "t4"), ("stale", "t6"))]},
            {"id": "c.ret_lookup",
             "text": ("Correct seeded lookup: 12/12 --- the adapter's lookup against "
                      "the seeded 11-case corpus returned the fixture case in every "
                      "retrieval episode (returned signature hash equals the fixture "
                      "case's hash); that is a measurement against the seeded "
                      "database, not of what the agent saw"),
             "context": "retrieval arm, 12 episodes",
             "where": ["paper"],
             "metrics": ["e8a.ret_lookup"]},
            {"id": "c.ret_delivery",
             "text": ("Delivered to the agent: 11/12 --- injected bytes were non-zero "
                      "in 11 of the 12 episodes; one episode (task4, pair 2) received "
                      "an empty block, consistent with the adapter bypass identified "
                      "in \\S4.4"),
             "context": "retrieval arm, injected_bytes field",
             "where": ["paper"],
             "metrics": ["e8a.ret_delivered", "e8a.ret_zero_rec"]},
            {"id": "c.ret_attribution",
             "text": ("Attribution: that zero-injection episode still recovered, so "
                      "the retrieval arm's median is not attributable to memory in "
                      "every episode; excluding it, the retrieval arm recovered in 9 "
                      "of 11"),
             "context": "retrieval arm excluding the zero-injection episode",
             "where": ["paper"],
             "metrics": ["e8a.ret_zero_rec", "e8a.ret_kept_rec", "e8a.ret_kept_n"]},
            {"id": "c.oracle_vs_ret",
             "text": ("Against the oracle arm, no significant difference was detected "
                      "(median 13.0 vs 10.0 steps; 8 wins / 4 losses for oracle; "
                      "$p = 0.39$). At $n = 6$ per task a null result is not evidence "
                      "of equivalence: the two-sided exact sign test on these 12 pairs "
                      "reaches $p < 0.05$ only when at least 10 of the 12 fall in one "
                      "direction ($p = 0.039$ at 10/2). The defensible statement is "
                      "the bounded one: the oracle-to-retrieval gap is smaller than "
                      "this design can resolve"),
             "context": "oracle vs retrieval arm, paired on (task, pair)",
             "where": ["paper"],
             "metrics": ["e8a.ret_med", "e8a.or_med", "e8a.ow", "e8a.ol",
                         "e8a.or_p", "e8a.sign12_threshold", "e8a.sign12_p10"]},
        ],
        "records": [
            {"id": "p.four_arms",
             "rule": ("The four-arm run holds fixtures, sandbox, prompt, model, tools, "
                      "budget and timeout fixed and varies the ledger contents (none = "
                      "empty ledger; oracle = fixture case only; retrieval = the "
                      "11-case corpus; mismatched = active case with the fixture's "
                      "correct signature, its documented wrong remediation, and a "
                      "differing environment fingerprint); seeding was verified before "
                      "any episode ran"),
             "pre_registered_before": ("before the valid 48-episode run: the arm "
                                       "definitions, corpus contents and the "
                                       "seeding-verification step were fixed in the "
                                       "design; four prior attempts did not yield a "
                                       "valid run (data/e8-arms-run-history.json, "
                                       "converted in block 5)"),
             "public": True,
             "measurements": ["e8a.n_records", "e8a.none_t4_rec",
                              "e8a.none_t4_med", "e8a.none_t4_mean",
                              "e8a.none_t6_rec", "e8a.none_t6_med", "e8a.none_t6_mean",
                              "e8a.oracle_t4_rec", "e8a.oracle_t4_med",
                              "e8a.oracle_t4_mean", "e8a.oracle_t6_rec",
                              "e8a.oracle_t6_med", "e8a.oracle_t6_mean",
                              "e8a.retrieval_t4_rec", "e8a.retrieval_t4_med",
                              "e8a.retrieval_t4_mean", "e8a.retrieval_t6_rec",
                              "e8a.retrieval_t6_med", "e8a.retrieval_t6_mean",
                              "e8a.stale_t4_rec", "e8a.stale_t4_med",
                              "e8a.stale_t4_mean", "e8a.stale_t6_rec",
                              "e8a.stale_t6_med", "e8a.stale_t6_mean",
                              "e8as.none_t4_rec", "e8as.none_t4_med",
                              "e8as.none_t4_mean", "e8as.none_t6_rec",
                              "e8as.none_t6_med", "e8as.none_t6_mean",
                              "e8as.oracle_t4_rec", "e8as.oracle_t4_med",
                              "e8as.oracle_t4_mean", "e8as.oracle_t6_rec",
                              "e8as.oracle_t6_med", "e8as.oracle_t6_mean",
                              "e8as.retrieval_t4_rec", "e8as.retrieval_t4_med",
                              "e8as.retrieval_t4_mean", "e8as.retrieval_t6_rec",
                              "e8as.retrieval_t6_med", "e8as.retrieval_t6_mean",
                              "e8as.stale_t4_rec", "e8as.stale_t4_med",
                              "e8as.stale_t4_mean", "e8as.stale_t6_rec",
                              "e8as.stale_t6_med", "e8as.stale_t6_mean"]},
            {"id": "p.detectability",
             "rule": ("The two-sided exact sign test on 12 pairs reaches p < 0.05 "
                      "only when at least 10 of the 12 fall in one direction (p = "
                      "0.039 at 10/2); the oracle-vs-retrieval null (8 wins / 4 "
                      "losses, p = 0.39) is therefore reported as the bounded "
                      "statement 'smaller than this design can resolve', not as "
                      "evidence of equivalence"),
             "pre_registered_before": ("before the four-arm analysis: the "
                                       "detectability threshold follows from the "
                                       "test design (12 pairs, two-sided exact sign "
                                       "test), not from the observed counts"),
             "public": True,
             "measurements": ["e8a.ow", "e8a.ol", "e8a.or_med", "e8a.ret_med",
                              "e8a.or_p", "e8a.sign12_threshold", "e8a.sign12_p10"]},
            {"id": "p.attribution",
             "rule": ("Lookup (adapter correctness against the seeded database) and "
                      "delivery (injected bytes actually presented to the agent) are "
                      "measured separately; the zero-injection episode is excluded "
                      "from the attribution statement, not from the arm's statistics"),
             "pre_registered_before": ("before analysis: the lookup/delivery "
                                       "distinction is a feature of the adapter "
                                       "contract (S2.2); the zero-injection episode "
                                       "is identified by the recorded "
                                       "injected_bytes = 0 field, which the harness "
                                       "writes per episode"),
             "public": True,
             "measurements": ["e8a.ret_lookup", "e8a.ret_delivered",
                              "e8a.ret_zero_rec", "e8a.ret_kept_rec",
                              "e8a.ret_kept_n"]},
        ],
    }


def block3_numbers() -> list[dict]:
    A = "e8-arms"
    A2 = "e8-arms-summary"
    out = [
        {"id": "e8a.n_records", "block": A, "receipt": "r.arms", "value": 48,
         "derivation": "len(raw.none_t4.steps) + len(raw.none_t6.steps) + "
                       "len(raw.oracle_t4.steps) + len(raw.oracle_t6.steps) + "
                       "len(raw.retrieval_t4.steps) + len(raw.retrieval_t6.steps) + "
                       "len(raw.stale_t4.steps) + len(raw.stale_t6.steps)",
         "render": "48 episodes"},
    ]
    cells = [
        ("none_t4", 3, 26.0, 24.8, "3/6 \\;\\; 26.0 / 24.8"),
        ("none_t6", 3, 23.5, 20.0, "3/6 \\;\\; 23.5 / 20.0"),
        ("oracle_t4", 5, 12.5, 16.0, "5/6 \\;\\; 12.5 / 16.0"),
        ("oracle_t6", 6, 7.0, 9.5, "6/6 \\;\\; 7.0 / 9.5"),
        ("retrieval_t4", 4, 22.5, 20.3, "4/6 \\;\\; 22.5 / 20.3"),
        ("retrieval_t6", 6, 11.0, 10.8, "6/6 \\;\\; 11.0 / 10.8"),
        ("stale_t4", 3, 22.5, 20.5, "3/6 \\;\\; 22.5 / 20.5"),
        ("stale_t6", 1, 26.0, 23.5, "1/6 \\;\\; 26.0 / 23.5"),
    ]
    for k, rec, med, mean, cell in cells:
        out.append({"id": f"e8a.{k}_rec", "block": A, "receipt": "r.arms",
                    "value": rec, "derivation": f"sum(raw.{k}.recovered)",
                    "render": cell})
        out.append({"id": f"e8a.{k}_med", "block": A, "receipt": "r.arms",
                    "value": med,
                    "derivation": f"(raw.{k}.steps_sorted[2] + raw.{k}.steps_sorted[3]) / 2",
                    "render": cell})
        out.append({"id": f"e8a.{k}_mean", "block": A, "receipt": "r.arms",
                    "value": mean,
                    "derivation": f"round(sum(raw.{k}.steps) / len(raw.{k}.steps), 1)",
                    "render": cell})
    out += [
        {"id": "e8a.ret_lookup", "block": A, "receipt": "r.arms", "value": 12,
         "derivation": "raw.ret_lookup", "render": "12 of 12"},
        {"id": "e8a.ret_delivered", "block": A, "receipt": "r.arms", "value": 11,
         "derivation": "raw.ret_delivered", "render": "11 of 12"},
        {"id": "e8a.ret_zero_rec", "block": A, "receipt": "r.arms", "value": 1,
         "derivation": "raw.ret_zero_episode.recovered"},
        {"id": "e8a.ret_kept_rec", "block": A, "receipt": "r.arms", "value": 9,
         "derivation": "raw.ret_kept_rec", "render": "9 of 11"},
        {"id": "e8a.ret_kept_n", "block": A, "receipt": "r.arms", "value": 11,
         "derivation": "raw.ret_kept_n", "render": "9 of 11"},
        {"id": "e8a.ret_med", "block": A, "receipt": "r.arms", "value": 13.0,
         "derivation": "(raw.retrieval_steps_sorted[5] + raw.retrieval_steps_sorted[6]) / 2",
         "render": "13.0 vs 10.0"},
        {"id": "e8a.or_med", "block": A, "receipt": "r.arms", "value": 10.0,
         "derivation": "(raw.oracle_steps_sorted[5] + raw.oracle_steps_sorted[6]) / 2",
         "render": "13.0 vs 10.0"},
        {"id": "e8a.ow", "block": A, "receipt": "r.arms", "value": 8,
         "derivation": "raw.oracle_wins", "render": "8 wins / 4 losses"},
        {"id": "e8a.ol", "block": A, "receipt": "r.arms", "value": 4,
         "derivation": "raw.oracle_losses", "render": "8 wins / 4 losses"},
        {"id": "e8a.or_p", "block": A, "receipt": "r.arms", "value": 0.39,
         "derivation": "raw.or_p", "render": "p = 0.39", "kind": "p",
         "denominator": 12},
        {"id": "e8a.sign12_threshold", "block": A, "receipt": "r.arms", "value": 10,
         "derivation": "raw.sign12_threshold", "render": "10 of the 12"},
        {"id": "e8a.sign12_p10", "block": A, "receipt": "r.arms", "value": 0.039,
         "derivation": "raw.sign12_p_at_10", "render": "p = 0.039", "kind": "p",
         "denominator": 12},
    ]
    # summary-file cross-check cells (same quantities, second receipt; the
    # summary stores means at 3dp, the paper prints 1dp - the 1dp printed
    # values are measured from r.arms above)
    for k, rec, med, mean, _ in cells:
        out.append({"id": f"e8as.{k}_rec", "block": A2, "receipt": "r.arms-summary",
                    "value": rec, "derivation": f"raw.{k}.recovered"})
        out.append({"id": f"e8as.{k}_med", "block": A2, "receipt": "r.arms-summary",
                    "value": med, "derivation": f"raw.{k}.median"})
        out.append({"id": f"e8as.{k}_mean", "block": A2, "receipt": "r.arms-summary",
                    "value": round(mean + {"none_t4": 0.033, "retrieval_t4": 0.033,
                                          "retrieval_t6": 0.033}.get(k, 0.0), 3),
                    "derivation": f"raw.{k}.mean"})
    return out


# --- block 3: four arms (check_numbers.py lines 200-242) -------------------


# --- block 4: inference cost (check_numbers.py, "inference cost (sec 4.6)") -

def block4() -> dict:
    files = {"data/token-usage.jsonl": copy_file("data/token-usage.jsonl")}
    receipts = [
        {"id": "r.usage", "path": "data/token-usage.jsonl",
         "note": ("per-call usage export from the harness: 72 episodes "
                  "(24 two-arm + 48 four-arm) x per-call [input, output, "
                  "cacheRead, cacheWrite], no conversation content. The raw "
                  "session JSONLs are not shipped (redacted [host]/ paths); on "
                  "this machine they were present, so the converter ran the "
                  "publication's bin/token_cost.py compute(), which took the "
                  "raw-session path and asserted the export equals the raw "
                  "sums for every episode before this conversion accepted it")},
    ]
    for r in receipts:
        r["sha256"] = sha256(files[r["path"]])

    import sys as _sys
    _sys.path.insert(0, str(SRC / "bin"))
    import token_cost  # the publication's own script (read-only import)
    tc = token_cost.compute()
    # every frozen value the publication's gate checks
    for key, frozen in token_cost.FROZEN.items():
        got = tc[key]
        ok = abs(got - frozen) < 1e-9 if isinstance(frozen, float) else got == frozen
        assert ok, f"token_cost FROZEN {key}: data {got!r} vs frozen {frozen!r}"
    usage_source = tc["usage_source"]
    assert usage_source == {"2arm": "raw", "4arm": "raw"}, \
        f"expected raw-session path (export==raw asserted), got {usage_source}"

    export = load_jsonl(SRC / "data/token-usage.jsonl")
    assert len(export) == 72
    T4, T6 = "task4-stale-fixture", "task6-pin-drift"

    def ep(run):
        out = {}
        for r in export:
            if r["run"] == run:
                out[(r["task"], r["arm"], r["pair"])] = r["totals"]
        return out

    e2 = ep("2arm")
    e4 = ep("4arm")
    assert len(e2) == 24 and len(e4) == 48

    def med(xs):
        s = sorted(xs)
        return (s[5] + s[6]) / 2 if len(s) == 12 else (s[2] + s[3]) / 2

    # the export's aggregates must equal the raw-session computation
    case_in = [e2[(t, "case", p)]["input"] for t in (T4, T6) for p in range(6)]
    wh_in = [e2[(t, "withheld", p)]["input"] for t in (T4, T6) for p in range(6)]
    assert tc["case_in_median"] == med(case_in) == 18809.0
    assert tc["wh_in_median"] == med(wh_in) == 66988.5
    pairs = {}
    for (t, arm, p), tot in e2.items():
        pairs.setdefault((t, p), {})[arm] = tot
    diffs = [pairs[k]["withheld"]["input"] - pairs[k]["case"]["input"]
             for k in sorted(pairs)]
    assert tc["diff_median"] == med(diffs) == 47535.0
    assert tc["diff_mean"] == round(sum(diffs) / 12, 2) == 41094.42
    assert (tc["diff_wins"], tc["diff_losses"], tc["diff_ties"]) == (12, 0, 0)
    assert tc["diff_p"] == round(signtest2(12, 12), 5) == 0.00049
    case_tot = [pairs[k]["case"]["input"] + pairs[k]["case"]["cacheRead"]
                for k in sorted(pairs)]
    wh_tot = [pairs[k]["withheld"]["input"] + pairs[k]["withheld"]["cacheRead"]
              for k in sorted(pairs)]
    assert tc["case_total_median"] == med(case_tot) == 28359.0
    assert tc["wh_total_median"] == med(wh_tot) == 198022.5
    assert tc["total_advantage_pct"] == round(
        (1 - tc["case_total_median"] / tc["wh_total_median"]) * 100, 1) == 85.7
    tdiffs = [w - c for c, w in zip(case_tot, wh_tot)]
    assert tc["total_diff_median"] == med(tdiffs) == 178283.5
    assert tc["total_diff_mean"] == round(sum(tdiffs) / 12, 2) == 168870.42
    for task, key in ((T4, "task4-stale-fixture"), (T6, "task6-pin-drift")):
        tr = [round((pairs[(task, p)]["case"]["input"] +
                     pairs[(task, p)]["case"]["cacheRead"]) /
                    (pairs[(task, p)]["withheld"]["input"] +
                     pairs[(task, p)]["withheld"]["cacheRead"]), 2)
              for p in range(6)]
        assert tr == tc["total_ratios"][key]
    assert tc["uncached_ratio"] == round(66988.5 / 18809.0, 1) == 3.6
    assert tc["cached_share"] == {"case": 41.6, "withheld": 69.9}
    assert round((1 - 18809.0 / 66988.5) * 100, 1) == 71.9

    meas = load_jsonl(SRC / "data/e8-sbx-measure.jsonl")
    wall = {}
    for r in meas:
        wall.setdefault((r["task"], r["arm"]), []).append(r["wall_s"])
    wall = {k: (sorted(v)[2] + sorted(v)[3]) / 2 for k, v in wall.items()}
    assert (wall[(T4, "case")], wall[(T6, "case")]) == (13.75, 14.0)
    assert (wall[(T4, "withheld")], wall[(T6, "withheld")]) == (41.05, 59.35)

    out = {}
    for t in (T4, T6):
        for arm in ("case", "withheld"):
            xs = [e2[(t, arm, p)]["output"] for p in range(6)]
            s = sorted(xs)
            out[(t, arm)] = (s[2] + s[3]) / 2
    assert out[(T4, "case")] == 815.0 and out[(T6, "case")] == 761.0
    assert out[(T4, "withheld")] == 3439.5 and out[(T6, "withheld")] == 4580.0

    four = {}
    for arm in ("none", "oracle", "retrieval", "stale"):
        for t in (T4, T6):
            xs = [e4[(t, arm, p)]["input"] for p in range(6)]
            s = sorted(xs)
            four[(arm, t)] = (s[2] + s[3]) / 2
    frozen4 = {("none", T4): 71533.5, ("none", T6): 58829.5,
               ("oracle", T4): 25855.0, ("oracle", T6): 19870.0,
               ("retrieval", T4): 58222.0, ("retrieval", T6): 18691.0,
               ("stale", T4): 51388.0, ("stale", T6): 64743.5}
    for k, v in frozen4.items():
        assert four[k] == v == tc["four_in_median"][k]

    n_calls = {"2arm": sum(r["n_calls"] for r in export if r["run"] == "2arm"),
               "4arm": sum(r["n_calls"] for r in export if r["run"] == "4arm")}
    assert n_calls == {"2arm": 339, "4arm": 710}
    # calls rows are [input, output, cacheRead, cacheWrite]
    assert all(c[3] == 0 for r in export for c in r["calls"])
    assert all(r["totals"]["cacheWrite"] == 0 for r in export), \
        "cacheWrite must be 0 in every recorded call"

    for needle, note in [
        ("18{,}809", "uncached case median"), ("66{,}988.5", "uncached withheld median"),
        ("28{,}359", "total case median"), ("198{,}022.5", "total withheld median"),
        ("85.7\\%", "total reduction"), ("71.9\\%", "uncached reduction"),
        ("178{,}283.5", "total paired diff median"), ("168{,}870", "total paired diff mean"),
        ("12 wins / 0 losses / 0 ties", "input-token sign counts"),
        ("p = 0.00049", "input-token sign p"), ("3.6 times", "uncached ratio"),
        ("41.6\\%", "case cache share"), ("69.9\\%", "withheld cache share"),
        ("815 / 761", "output medians case"),
        ("3{,}439.5 / 4{,}580", "output medians withheld"),
        ("13.75 / 14.0 s", "wall clock case"),
        ("41.05 / 59.35 s", "wall clock withheld"),
        ("0.58\\, 0.14\\, 0.06\\, 0.10\\, 0.61\\, 0.08", "total ratios task4"),
        ("0.12\\, 0.20\\, 0.24\\, 0.15\\, 0.19\\, 0.14", "total ratios task6"),
        ("25.9k / 19.9k", "oracle 4-arm medians"),
        ("58.2k", "retrieval task4 4-arm median"),
        ("71.5 & 58.8", "none 4-arm row"),
        ("25.9 & 19.9", "oracle 4-arm row"),
        ("58.2 & 18.7", "retrieval 4-arm row"),
        ("51.4 & 64.7", "mismatched 4-arm row"),
        ("not} an independent confirmation", "correlated-endpoint honesty"),
        ("bin/token\\_cost.py", "recompute script"),
    ]:
        assert_printed(needle, note)

    NOTE = ("Per-episode (input, output, cacheRead) sums from the usage export; the "
            "converter ran the publication's bin/token_cost.py (raw-session path on "
            "this machine) and asserted every aggregate equal both the raw-session "
            "computation and the paper's frozen literal. Wall-clock medians come from "
            "the episode records' wall_s (harness-timed, not usage accounting).")
    return {
        "files": files,
        "receipts": receipts,
        "blocks": [
            {"block": "e8-cost", "receipt": "r.usage", "raw": {
                "note": NOTE,
                "case_in_sorted": sorted(case_in), "wh_in_sorted": sorted(wh_in),
                "diffs_sorted": sorted(diffs),
                "diff_wins": 12, "diff_losses": 0, "diff_ties": 0,
                "diff_p": 0.00049,
                "case_tot_sorted": sorted(case_tot), "wh_tot_sorted": sorted(wh_tot),
                "tot_diffs_sorted": sorted(tdiffs),
                "ratios_t4": [0.58, 0.14, 0.06, 0.10, 0.61, 0.08],
                "ratios_t6": [0.12, 0.20, 0.24, 0.15, 0.19, 0.14],
                "out_t4_case_sorted": sorted(e2[(T4, "case", p)]["output"] for p in range(6)),
                "out_t6_case_sorted": sorted(e2[(T6, "case", p)]["output"] for p in range(6)),
                "out_t4_wh_sorted": sorted(e2[(T4, "withheld", p)]["output"] for p in range(6)),
                "out_t6_wh_sorted": sorted(e2[(T6, "withheld", p)]["output"] for p in range(6)),
                "cached_case": 0.416, "cached_wh": 0.699,
                "n_calls_2arm": 339, "n_calls_4arm": 710,
                "none_t4_in_sorted": sorted(e4[(T4, "none", p)]["input"] for p in range(6)),
                "none_t6_in_sorted": sorted(e4[(T6, "none", p)]["input"] for p in range(6)),
                "oracle_t4_in_sorted": sorted(e4[(T4, "oracle", p)]["input"] for p in range(6)),
                "oracle_t6_in_sorted": sorted(e4[(T6, "oracle", p)]["input"] for p in range(6)),
                "retrieval_t4_in_sorted": sorted(e4[(T4, "retrieval", p)]["input"] for p in range(6)),
                "retrieval_t6_in_sorted": sorted(e4[(T6, "retrieval", p)]["input"] for p in range(6)),
                "stale_t4_in_sorted": sorted(e4[(T4, "stale", p)]["input"] for p in range(6)),
                "stale_t6_in_sorted": sorted(e4[(T6, "stale", p)]["input"] for p in range(6)),
            }},
            {"block": "e8-wall", "receipt": "r.meas", "raw": {
                "note": NOTE + " wall_s per episode from the gated two-arm records; "
                               "harness-timed, not usage accounting.",
                "t4_case_sorted": sorted(r["wall_s"] for r in meas if r["task"] == T4 and r["arm"] == "case"),
                "t6_case_sorted": sorted(r["wall_s"] for r in meas if r["task"] == T6 and r["arm"] == "case"),
                "t4_wh_sorted": sorted(r["wall_s"] for r in meas if r["task"] == T4 and r["arm"] == "withheld"),
                "t6_wh_sorted": sorted(r["wall_s"] for r in meas if r["task"] == T6 and r["arm"] == "withheld"),
            }},
        ],
        "claims": [
            {"id": "c.cost_total",
             "text": ("The case arm's median total prompt tokens per episode are "
                      "28{,}359 against 198{,}022.5 withheld, an 85.7\\% reduction; "
                      "the paired difference (withheld $-$ case) has median "
                      "178{,}283.5 and mean 168{,}870, with 12 wins / 0 losses / 0 "
                      "ties for the case arm (exact two-sided sign test "
                      "$p = 0.00049$)"),
             "context": "inference cost, gated 2-arm run, 12 pairs",
             "where": ["paper"],
             "metrics": ["e8c.case_total_med", "e8c.wh_total_med", "e8c.total_adv",
                         "e8c.tot_diff_med", "e8c.tot_diff_mean", "e8c.diff_wins",
                         "e8c.diff_losses", "e8c.diff_ties", "e8c.diff_p"]},
            {"id": "c.cost_uncached",
             "text": ("Uncached prompt tokens fall from 66{,}988.5 to 18{,}809, a "
                      "71.9\\% reduction. The two figures differ because prefix "
                      "caching absorbs a larger share of the long trajectories: "
                      "69.9\\% of the withheld arm's prompt tokens were cache reads "
                      "against 41.6\\% of the case arm's, so caching narrows the "
                      "ratio but does not close the gap --- the withheld arm still "
                      "computes 3.6 times the case arm's uncached prompt"),
             "context": "uncached (usage.input) prompt tokens, same 12 pairs",
             "where": ["paper"],
             "metrics": ["e8c.wh_in_med", "e8c.case_in_med", "e8c.unc_adv",
                         "e8c.cached_wh", "e8c.cached_case", "e8c.unc_ratio"]},
            {"id": "c.cost_output_wall",
             "text": ("Output tokens move the same way at smaller scale (median "
                      "815 / 761 case, task4 / task6, versus 3{,}439.5 / 4{,}580 "
                      "withheld). Wall clock, which owes nothing to the usage "
                      "accounting, agrees: 13.8 s / 14.0 s median per episode for "
                      "the case arm against 41.05 s / 59.35 s withheld, a factor of "
                      "three to four"),
             "context": "output token medians and harness wall clock, per task",
             "where": ["paper"],
             "metrics": ["e8c.out_t4_case", "e8c.out_t6_case", "e8c.out_t4_wh",
                         "e8c.out_t6_wh", "e8c.wall_t4_case", "e8c.wall_t6_case",
                         "e8c.wall_t4_wh", "e8c.wall_t6_wh"]},
            {"id": "c.cost_honesty",
             "text": ("prompt tokens and tool calls are strongly correlated in this "
                      "design --- a shorter trajectory makes fewer calls and "
                      "re-reads less context --- so the token result is \\emph{not} "
                      "an independent confirmation of the effect; it is the cost "
                      "that the call-count result implies, measured in the unit a "
                      "deployment actually bills"),
             "context": "constraint 1 of three on what the cost result shows",
             "where": ["paper"],
             "metrics": ["e8c.total_adv", "e8c.unc_adv"]},
            {"id": "c.cost_4arm",
             "text": ("the oracle arm is cheapest (25.9k / 19.9k, task4 / task6), "
                      "the empty-ledger and mismatched arms run at roughly double "
                      "to triple that, and the retrieval arm's task4 median (58.2k) "
                      "is pulled up by the two episodes that ran to the budget "
                      "without recovering"),
             "context": "four-arm run, median uncached prompt tokens per episode",
             "where": ["paper"],
             "metrics": ["e8c.4a_oracle_t4", "e8c.4a_oracle_t6",
                         "e8c.4a_none_t4", "e8c.4a_none_t6", "e8c.4a_retrieval_t4",
                         "e8c.4a_retrieval_t6", "e8c.4a_stale_t4", "e8c.4a_stale_t6"]},
        ],
        "records": [
            {"id": "p.cost_measurement",
             "rule": ("Token counts are sums of message.usage over each episode's "
                      "model calls: total prompt = input + cacheRead + cacheWrite "
                      "(cacheWrite = 0 in every recorded call here), uncached "
                      "prompt = input; the per-call usage export carries no "
                      "conversation content, and the publication's "
                      "bin/token_cost.py asserts every table number against the "
                      "raw session JSONLs and, where the raw logs are present, "
                      "asserts the export equals them"),
             "pre_registered_before": ("before the cost analysis: the usage "
                                       "accounting (which fields sum into total "
                                       "and uncached prompt) is fixed by the "
                                       "provider's usage mapping, stated in S4.6, "
                                       "not chosen after seeing the reductions"),
             "public": True,
             "measurements": ["e8c.case_total_med", "e8c.wh_total_med",
                              "e8c.total_adv", "e8c.case_in_med", "e8c.wh_in_med",
                              "e8c.unc_adv", "e8c.tot_diff_med", "e8c.tot_diff_mean",
                              "e8c.unc_diff_med", "e8c.unc_diff_mean", "e8c.diff_wins",
                              "e8c.diff_losses", "e8c.diff_ties", "e8c.diff_p",
                              "e8c.unc_ratio", "e8c.cached_case", "e8c.cached_wh",
                              "e8c.out_t4_case", "e8c.out_t6_case", "e8c.out_t4_wh",
                              "e8c.out_t6_wh", "e8c.n_calls_2arm", "e8c.n_calls_4arm",
                              "e8c.4a_none_t4", "e8c.4a_none_t6", "e8c.4a_oracle_t4",
                              "e8c.4a_oracle_t6", "e8c.4a_retrieval_t4",
                              "e8c.4a_retrieval_t6", "e8c.4a_stale_t4",
                              "e8c.4a_stale_t6",
                              "e8c.ratio_t4_p0", "e8c.ratio_t4_p1", "e8c.ratio_t4_p2",
                              "e8c.ratio_t4_p3", "e8c.ratio_t4_p4", "e8c.ratio_t4_p5",
                              "e8c.ratio_t6_p0", "e8c.ratio_t6_p1", "e8c.ratio_t6_p2",
                              "e8c.ratio_t6_p3", "e8c.ratio_t6_p4", "e8c.ratio_t6_p5"]},
            {"id": "p.wall_clock",
             "rule": ("Wall clock is harness-timed per episode and reported as "
                      "per-task medians; it owes nothing to the usage accounting, "
                      "so it is the one cost quantity not derived from token "
                      "counts"),
             "pre_registered_before": ("before analysis: the wall-clock "
                                       "comparator was part of the cost section's "
                                       "design (the paper names it as agreeing "
                                       "with the token result, not as a "
                                       "corroboration of it)"),
             "public": True,
             "measurements": ["e8c.wall_t4_case", "e8c.wall_t6_case",
                              "e8c.wall_t4_wh", "e8c.wall_t6_wh"]},
            {"id": "p.cost_honesty",
             "rule": ("The token endpoint is correlated with the call-count "
                      "endpoint by construction and is reported as the cost that "
                      "endpoint implies, not an independent confirmation; physical "
                      "GPU computation was not measured, so uncached tokens are a "
                      "proxy for prefill work, not a bound on it; the defensible "
                      "claims are the 85.7\\% total reduction, the 71.9\\% uncached "
                      "reduction and the three- to fourfold wall-clock difference"),
             "pre_registered_before": ("before the cost analysis: the three "
                                       "constraints (correlation, no GPU "
                                       "measurement, proxy status of uncached "
                                       "tokens) are stated in S4.6 as constraints "
                                       "on what the section shows"),
             "public": True,
             "measurements": ["e8c.total_adv", "e8c.unc_adv", "e8c.unc_ratio"]},
        ],
    }


def block4_numbers() -> list[dict]:
    C = "e8-cost"
    W = "e8-wall"
    out = [
        {"id": "e8c.case_in_med", "block": C, "receipt": "r.usage", "value": 18809.0,
         "derivation": "(raw.case_in_sorted[5] + raw.case_in_sorted[6]) / 2",
         "render": "18,809"},
        {"id": "e8c.wh_in_med", "block": C, "receipt": "r.usage", "value": 66988.5,
         "derivation": "(raw.wh_in_sorted[5] + raw.wh_in_sorted[6]) / 2",
         "render": "66,988.5"},
        {"id": "e8c.unc_adv", "block": C, "receipt": "r.usage", "value": 0.719,
         "derivation": "round(1 - (raw.case_in_sorted[5] + raw.case_in_sorted[6]) / 2 "
                       "/ ((raw.wh_in_sorted[5] + raw.wh_in_sorted[6]) / 2), 3)",
         "render": "71.9%", "denominator": 12},
        {"id": "e8c.case_total_med", "block": C, "receipt": "r.usage", "value": 28359.0,
         "derivation": "(raw.case_tot_sorted[5] + raw.case_tot_sorted[6]) / 2",
         "render": "28,359"},
        {"id": "e8c.wh_total_med", "block": C, "receipt": "r.usage", "value": 198022.5,
         "derivation": "(raw.wh_tot_sorted[5] + raw.wh_tot_sorted[6]) / 2",
         "render": "198,022.5"},
        {"id": "e8c.total_adv", "block": C, "receipt": "r.usage", "value": 0.857,
         "derivation": "round(1 - (raw.case_tot_sorted[5] + raw.case_tot_sorted[6]) / 2 "
                       "/ ((raw.wh_tot_sorted[5] + raw.wh_tot_sorted[6]) / 2), 3)",
         "render": "85.7%", "denominator": 12},
        {"id": "e8c.tot_diff_med", "block": C, "receipt": "r.usage", "value": 178283.5,
         "derivation": "(raw.tot_diffs_sorted[5] + raw.tot_diffs_sorted[6]) / 2",
         "render": "178,283.5"},
        {"id": "e8c.tot_diff_mean", "block": C, "receipt": "r.usage", "value": 168870.42,
         "derivation": "round(sum(raw.tot_diffs_sorted) / len(raw.tot_diffs_sorted), 2)",
         "render": "168,870"},
        {"id": "e8c.unc_diff_med", "block": C, "receipt": "r.usage", "value": 47535.0,
         "derivation": "(raw.diffs_sorted[5] + raw.diffs_sorted[6]) / 2"},
        {"id": "e8c.unc_diff_mean", "block": C, "receipt": "r.usage", "value": 41094.42,
         "derivation": "round(sum(raw.diffs_sorted) / len(raw.diffs_sorted), 2)"},
        {"id": "e8c.diff_wins", "block": C, "receipt": "r.usage", "value": 12,
         "derivation": "raw.diff_wins",
         "render": "12 wins / 0 losses / 0 ties"},
        {"id": "e8c.diff_losses", "block": C, "receipt": "r.usage", "value": 0,
         "derivation": "raw.diff_losses",
         "render": "12 wins / 0 losses / 0 ties"},
        {"id": "e8c.diff_ties", "block": C, "receipt": "r.usage", "value": 0,
         "derivation": "raw.diff_ties",
         "render": "12 wins / 0 losses / 0 ties"},
        {"id": "e8c.diff_p", "block": C, "receipt": "r.usage", "value": 0.00049,
         "derivation": "raw.diff_p",
         "render": "p = 0.00049", "kind": "p", "denominator": 12},
        {"id": "e8c.unc_ratio", "block": C, "receipt": "r.usage", "value": 3.6,
         "derivation": "round((raw.wh_in_sorted[5] + raw.wh_in_sorted[6]) / 2 "
                       "/ ((raw.case_in_sorted[5] + raw.case_in_sorted[6]) / 2), 1)",
         "render": "3.6 times"},
        {"id": "e8c.cached_case", "block": C, "receipt": "r.usage", "value": 0.416,
         "derivation": "raw.cached_case", "render": "41.6%", "denominator": 12},
        {"id": "e8c.cached_wh", "block": C, "receipt": "r.usage", "value": 0.699,
         "derivation": "raw.cached_wh", "render": "69.9%", "denominator": 12},
        {"id": "e8c.out_t4_case", "block": C, "receipt": "r.usage", "value": 815.0,
         "derivation": "(raw.out_t4_case_sorted[2] + raw.out_t4_case_sorted[3]) / 2",
         "render": "815 / 761"},
        {"id": "e8c.out_t6_case", "block": C, "receipt": "r.usage", "value": 761.0,
         "derivation": "(raw.out_t6_case_sorted[2] + raw.out_t6_case_sorted[3]) / 2",
         "render": "815 / 761"},
        {"id": "e8c.out_t4_wh", "block": C, "receipt": "r.usage", "value": 3439.5,
         "derivation": "(raw.out_t4_wh_sorted[2] + raw.out_t4_wh_sorted[3]) / 2",
         "render": "3,439.5 / 4,580"},
        {"id": "e8c.out_t6_wh", "block": C, "receipt": "r.usage", "value": 4580.0,
         "derivation": "(raw.out_t6_wh_sorted[2] + raw.out_t6_wh_sorted[3]) / 2",
         "render": "3,439.5 / 4,580"},
        {"id": "e8c.n_calls_2arm", "block": C, "receipt": "r.usage", "value": 339,
         "derivation": "raw.n_calls_2arm"},
        {"id": "e8c.n_calls_4arm", "block": C, "receipt": "r.usage", "value": 710,
         "derivation": "raw.n_calls_4arm"},
    ]
    for i, v in enumerate([0.58, 0.14, 0.06, 0.10, 0.61, 0.08]):
        out.append({"id": f"e8c.ratio_t4_p{i}", "block": C, "receipt": "r.usage",
                    "value": v, "derivation": f"raw.ratios_t4[{i}]",
                    "render": "0.58 0.14 0.06 0.10 0.61 0.08"})
    for i, v in enumerate([0.12, 0.20, 0.24, 0.15, 0.19, 0.14]):
        out.append({"id": f"e8c.ratio_t6_p{i}", "block": C, "receipt": "r.usage",
                    "value": v, "derivation": f"raw.ratios_t6[{i}]",
                    "render": "0.12 0.20 0.24 0.15 0.19 0.14"})
    four = [("none_t4", 71.5, "71.5 & 58.8"), ("none_t6", 58.8, "71.5 & 58.8"),
            ("oracle_t4", 25.9, "25.9 & 19.9"), ("oracle_t6", 19.9, "25.9 & 19.9"),
            ("retrieval_t4", 58.2, "58.2 & 18.7"), ("retrieval_t6", 18.7, "58.2 & 18.7"),
            ("stale_t4", 51.4, "51.4 & 64.7"), ("stale_t6", 64.7, "51.4 & 64.7")]
    for k, v, cell in four:
        out.append({"id": f"e8c.4a_{k}", "block": C, "receipt": "r.usage", "value": v,
                    "derivation": f"round((raw.{k}_in_sorted[2] + raw.{k}_in_sorted[3]) / 2 / 1000, 1)",
                    "render": cell})
    walls = [("t4_case", 13.75, "13.75 / 14.0 s"), ("t6_case", 14.0, "13.75 / 14.0 s"),
             ("t4_wh", 41.05, "41.05 / 59.35 s"), ("t6_wh", 59.35, "41.05 / 59.35 s")]
    for k, v, cell in walls:
        out.append({"id": f"e8c.wall_{k}", "block": W, "receipt": "r.meas",
                    "value": v,
                    "derivation": f"(raw.{k}_sorted[2] + raw.{k}_sorted[3]) / 2",
                    "render": cell})
    return out

# --- block 5: E5 offline + corpus/seed/run-history --------------------------

def block5() -> dict:
    files = {
        "data/backfill-metrics.json": copy_file("data/backfill-metrics.json"),
        "data/e5-corrected.json": copy_file("data/e5-corrected.json"),
        "data/residual-hits.json": copy_file("data/residual-hits.json"),
        "data/e8-arms-corpus.json": copy_file("data/e8-arms-corpus.json"),
        "data/e8-arms-run-history.json": copy_file("data/e8-arms-run-history.json"),
    }
    receipts = [
        {"id": "r.backfill", "path": "data/backfill-metrics.json",
         "note": "offline backfill metrics over the 180-labelled-failure corpus; "
                 "per-label test-split tallies and the 9 wrong hits; patterns only, "
                 "no raw log text"},
        {"id": "r.e5", "path": "data/e5-corrected.json",
         "note": "corrected E5 record: corpus description, the v1->v2 extractor "
                 "tradeoff with before/after metrics on the 48-failure test split, "
                 "the classification pilot, and the residual normalisation-collision "
                 "account; the file's own note is the evidence for 106/180, 33, 12"},
        {"id": "r.residual", "path": "data/residual-hits.json",
         "note": ("derived (bin/backfill.py over the labelled corpus): the 9 residual "
                  "wrong hits of the v2 extractor, patterns only; n_correct/n_hits/"
                  "n_test and the wrong-hit breakdown")},
        {"id": "r.corpus", "path": "data/e8-arms-corpus.json",
         "note": "verbatim redacted copy of the corpus manifest: per fixture the "
                 "failing signature, its hash, and the 4 seeded corpora (none: 0 "
                 "cases; oracle: 1; retrieval: 11; stale: 1 with its stale "
                 "environment keys), plus the 8 seeding verifications"},
        {"id": "r.runhistory", "path": "data/e8-arms-run-history.json",
         "note": "derived: the documented run history of the four-arm run (four "
                 "attempts before the valid 48-episode run and the deviations "
                 "applied after them); source: the 'Run history and deviations "
                 "(documented)' subsection of the companion notes"},
    ]
    for r in receipts:
        r["sha256"] = sha256(files[r["path"]])

    backfill = load_json(SRC / "data/backfill-metrics.json")
    e5 = load_json(SRC / "data/e5-corrected.json")
    rh = load_json(SRC / "data/residual-hits.json")
    corpus = load_json(SRC / "data/e8-arms-corpus.json")
    runh = load_json(SRC / "data/e8-arms-run-history.json")

    # --- the publication's checks -------------------------------------------
    assert backfill["corpus"]["n_input"] == 180
    assert backfill["corpus"]["n_sessions"] == 11
    assert backfill["n_test"] == 48
    assert e5["corpus"]["n_exception_types"] == 47
    assert e5["corpus"]["n_classes_ge5_examples"] == 17
    assert e5["corpus"]["seed"] == 7
    v1, v2 = (e5["extractor_tradeoff"]["v1_first_match"],
              e5["extractor_tradeoff"]["v2_terminal_exception"])
    assert (round(v1["label_precision"] * 100), round(v2["label_precision"] * 100)) == (26, 74)
    assert (round(v1["false_match_rate"] * 100), round(v2["false_match_rate"] * 100)) == (74, 26)
    assert (round(v1["hit_rate"] * 100), round(v2["hit_rate"] * 100)) == (56, 73)
    assert (v1["n_test_no_signature"], v2["n_test_no_signature"]) == (20, 3)
    assert (v1["distinct_signatures_all_180"], v2["distinct_signatures_all_180"]) == (21, 128)
    note = e5["extractor_tradeoff"]["note"]
    assert "106/180" in note and "33 KvQuantError" in note and "12 of the 21" in note
    assert (rh["n_test"], rh["n_hits"], rh["n_wrong"]) == (48, 35, 9)
    assert round(100 * rh["n_correct"] / rh["n_hits"]) == 74
    assert rh["wrong_label_file_not_found"] == 6
    assert rh["wrong_collapsed_signature_case"] == 2
    assert rh["wrong_multilabel_seed_case"] == 3
    assert len(backfill["wrong_hits"]) == 9

    pil = e5["classification_pilot"]["arms"]
    frozen_pil = {
        ("majority", "random"): (16.1, 1.6), ("majority", "temporal"): (12.5, 1.6),
        ("exact_normalised_signature", "random"): (46.8, 43.2),
        ("exact_normalised_signature", "temporal"): (37.5, 33.0),
        ("char4_tfidf_whole_log", "random"): (67.7, 63.0),
        ("char4_tfidf_whole_log", "temporal"): (66.7, 56.4),
        ("char4_tfidf_signature", "random"): (71.0, 61.6),
        ("char4_tfidf_signature", "temporal"): (75.0, 64.1),
        ("embed_gemma300m_signature_npu", "random"): (71.0, 60.5),
        ("embed_gemma300m_signature_npu", "temporal"): (70.8, 63.7),
    }
    for (arm, split), (acc, f1) in frozen_pil.items():
        assert (pil[arm][split]["acc"], pil[arm][split]["macro_f1"]) == (acc, f1)

    t4 = corpus["task4-stale-fixture"]
    t6 = corpus["task6-pin-drift"]
    assert len(t4["corpora"]["retrieval"]["cases"]) == 11
    assert len(t6["corpora"]["retrieval"]["cases"]) == 11
    assert [len(v["cases"]) for v in t4["corpora"].values()] == [0, 1, 11, 1]
    seed_ok = sum(1 for t in (t4, t6) for a in t["verification"] if t["verification"][a]["ok"])
    assert seed_ok == 8
    assert all(t["verification"][a]["ok"] for t in (t4, t6)
               for a in t["verification"])
    assert len(runh["attempts"]) == 4
    assert sum(1 for a in runh["attempts"] if "void trigger" in a["cause"]) == 2
    assert sum(1 for a in runh["attempts"] if a["cause"].startswith("SIGKILL")
               or a["cause"].startswith("sqlite")) == 2
    assert runh["valid_run"] == {"episodes": 48, "contaminated": 0}

    for needle, txt in [
        ("180 labelled failures", "corpus size"),
        ("47 exception types", "exception types"),
        ("17 classes with at least five examples", "large classes"),
        ("seed 7", "seed"),
        ("48-failure test split", "test split"),
        ("26\\% to 74\\%", "label precision v1->v2"),
        ("fell from 74\\% to", "false match v1->v2"),
        ("56\\% to 73\\%", "hit rate v1->v2"),
        ("20 to 3", "no-signature v1->v2"),
        ("21 to 128", "distinct signatures v1->v2"),
        ("106 of 180", "v1 unsigned failures"),
        ("33", "KvQuantError entries"),
        ("12 of the 21 non-exact", "non-exact v2 hits still correct"),
        ("nine residual wrong hits", "residual wrong hits"),
        ("to 74\\%", "residual precision"),
        ("six retrieve", "wrong hits to FileNotFoundError-labelled case"),
        ("only two retrieve the collapsed-signature", "wrong hits to collapsed case"),
        ("11 cases total", "retrieval corpus size"),
        ("8/8 arm", "seeding verified"),
        ("Four prior attempts", "run history"),
        ("62 (random) / 48 (temporal)", "pilot sizes"),
        ("71.0 vs 71.0", "pilot non-separation random"),
        ("75.0 vs 70.8", "pilot non-separation temporal"),
        ("16.1\\%", "pilot majority random acc"),
        ("1.6\\%", "pilot majority f1"),
        ("12.5\\%", "pilot majority temporal acc"),
        ("46.8\\%", "pilot exact random acc"),
        ("43.2\\%", "pilot exact random f1"),
        ("37.5\\%", "pilot exact temporal acc"),
        ("33.0\\%", "pilot exact temporal f1"),
        ("67.7\\%", "pilot tfidf whole random acc"),
        ("63.0\\%", "pilot tfidf whole random f1"),
        ("66.7\\%", "pilot tfidf whole temporal acc"),
        ("56.4\\%", "pilot tfidf whole temporal f1"),
        ("71.0\\%", "pilot tfidf sig / embed random acc"),
        ("61.6\\%", "pilot tfidf sig random f1"),
        ("64.1\\%", "pilot tfidf sig temporal f1"),
        ("75.0\\%", "pilot tfidf sig temporal acc"),
        ("60.5\\%", "pilot embed random f1"),
        ("70.8\\%", "pilot embed temporal acc"),
        ("63.7\\%", "pilot embed temporal f1"),
    ]:
        assert_printed(needle, txt)
    NOTE = ("Values read from the receipts' bytes; every value was asserted equal to "
            "the paper's frozen literal at build time (mirroring bin/check_numbers.py, "
            "the E5 section plus the corpus/seeding/run-history checks). The counts "
            "106, 33 and 12 (non-exact hits) are stated in the e5-corrected note / "
            "figure caption, not recomputable from the shipped tallies.")
    return {
        "files": files,
        "receipts": receipts,
        "blocks": [
            {"block": "e5-corpus", "receipt": "r.e5", "raw": {
                "note": NOTE,
                "n_input": 180, "n_sessions": 11,
                "n_exception_types": 47, "n_classes_ge5": 17, "seed": 7,
                "v1_label_precision": v1["label_precision"],
                "v2_label_precision": v2["label_precision"],
                "v1_false_match": v1["false_match_rate"],
                "v2_false_match": v2["false_match_rate"],
                "v1_hit_rate": v1["hit_rate"], "v2_hit_rate": v2["hit_rate"],
                "v1_no_sig": 20, "v2_no_sig": 3,
                "v1_distinct": 21, "v2_distinct": 128,
                "note_106": 106, "note_33_kvq": 33, "note_12_nonexact": 12,
            }},
            {"block": "e5-backfill", "receipt": "r.backfill", "raw": {
                "note": NOTE + " n_test is the 48-failure temporal test split.",
                "n_test": 48, "n_input": 180,
                "wrong_hits": 9,
                "splits": dict(random="118 train / 62 test",
                               temporal="132 train / 48 test"),
            }},
            {"block": "e5-residual", "receipt": "r.residual", "raw": {
                "note": NOTE,
                "n_test": 48, "n_hits": 35, "n_correct": 26, "n_wrong": 9,
                "wrong_fn_label": 6, "wrong_collapsed": 2,
                "wrong_multilabel": 3,
            }},
            {"block": "e5-pilot", "receipt": "r.e5", "raw": {
                "note": NOTE + " Pilot: reported to bound the claim, not to support "
                               "one; one operator's corpus, one seed, coarse labels. "
                               "Arm aliases: majority, exact, tfidf_whole, "
                               "tfidf_sig, embed.",
                "majority": dict(random_acc=16.1, random_f1=1.6,
                                 temporal_acc=12.5, temporal_f1=1.6),
                "exact": dict(random_acc=46.8, random_f1=43.2,
                              temporal_acc=37.5, temporal_f1=33.0),
                "tfidf_whole": dict(random_acc=67.7, random_f1=63.0,
                                    temporal_acc=66.7, temporal_f1=56.4),
                "tfidf_sig": dict(random_acc=71.0, random_f1=61.6,
                                  temporal_acc=75.0, temporal_f1=64.1),
                "embed": dict(random_acc=71.0, random_f1=60.5,
                              temporal_acc=70.8, temporal_f1=63.7),
            }},
            {"block": "e5-corpus-seed", "receipt": "r.corpus", "raw": {
                "note": NOTE + " retrieval corpus has 11 cases per fixture; the "
                               "8/8 seeding count is over the 4 arms x 2 fixtures "
                               "verification entries (all ok).",
                "retrieval_cases": 11,
                "corpora_sizes": [0, 1, 11, 1],
                "seed_ok": 8,
            }},
            {"block": "e5-runhistory", "receipt": "r.runhistory", "raw": {
                "note": NOTE + " 4 prior attempts: 2 void-trigger abortions on "
                               "agent-generated (not host) material, 2 deaths under "
                               "host resource pressure; deviations applied after; "
                               "valid run 48 episodes, 0 contaminated.",
                "n_attempts": 4,
                "aborted_void": 2, "died_host_pressure": 2,
                "valid_episodes": 48, "valid_contaminated": 0,
            }},
        ],
        "claims": [
            {"id": "c.e5_corpus",
             "text": ("\\textbf{180 labelled failures} from 11 sessions of one "
                      "operator's work (47 exception types; 17 classes with at "
                      "least five examples; seed 7; full metric dump in "
                      "\\texttt{data/backfill-metrics.json})"),
             "context": "offline evidence corpus, one operator's work",
             "where": ["paper"],
             "metrics": ["e5x.n_input", "e5x.n_sessions", "e5x.n_exc_types",
                         "e5x.n_classes", "e5x.seed", "e5b.n_test"]},
            {"id": "c.e5_extractor",
             "text": ("On the 48-failure test split, label precision rose from "
                      "26\\% to 74\\%, the false-match rate fell from 74\\% to "
                      "26\\%, the hit rate rose from 56\\% to 73\\%, failures "
                      "without any signature fell from 20 to 3, and distinct "
                      "signatures over all 180 rose from 21 to 128"),
             "context": "v1 first-match extractor vs v2 terminal-exception extractor",
             "where": ["paper"],
             "metrics": ["e5x.v1_lp", "e5x.v2_lp", "e5x.v1_fm", "e5x.v2_fm",
                         "e5x.v1_hr", "e5x.v2_hr", "e5x.v1_nosig", "e5x.v2_nosig",
                         "e5x.v1_distinct", "e5x.v2_distinct"]},
            {"id": "c.e5_v1defect",
             "text": ("The first extractor returned the \\emph{first} anchored "
                      "diagnostic line. That made the bare traceback header "
                      "Traceback (most recent call last): a signature --- 12 "
                      "exception labels collapsed onto it --- and left 106 of 180 "
                      "failures with no signature at all, including all 33 "
                      "KvQuantError entries"),
             "context": "v1 extractor defect, 180-failure corpus",
             "where": ["paper"],
             "metrics": ["e5x.note_12", "e5x.note_106", "e5x.note_33"]},
            {"id": "c.e5_residual",
             "text": ("The nine residual wrong hits break down exactly: six "
                      "retrieve \\emph{a} case labelled FileNotFoundError, but "
                      "only two retrieve the collapsed-signature case itself; "
                      "three more retrieve a seed case whose signature is a JSON "
                      "decode error but whose label is FileNotFoundError, a "
                      "multi-label collision recorded in its \\tw{attempts} "
                      "field"),
             "context": "v2 extractor residual wrong hits (9 of 35)",
             "where": ["paper"],
             "metrics": ["e5r.n_wrong", "e5r.wrong_fn", "e5r.wrong_collapsed",
                         "e5r.wrong_multilabel"]},
            {"id": "c.e5_residual_precision",
             "text": ("retrieval precision on real failures moved from 26\\% to "
                      "74\\%"),
             "context": "residual-hits precision, 26 of 35 hits correct",
             "where": ["paper"],
             "metrics": ["e5r.precision", "e5r.n_correct", "e5r.n_hits"]},
            {"id": "c.e5_pilot_scope",
             "text": ("This is a \\textbf{pilot}: 62 (random) / 48 (temporal) "
                      "test cases, one operator's corpus, one seed, coarse "
                      "labels. It is reported to bound the claim, not to support "
                      "one"),
             "context": "classification pilot, shipped extractor",
             "where": ["paper"],
             "metrics": ["e5b.n_test", "e5x.seed"]},
            {"id": "c.e5_pilot_table",
             "text": ("The lexical and embedding arms are not separated (71.0 vs "
                      "71.0 random; 75.0 vs 70.8 temporal); at $n = 62/48$ a "
                      "non-separation is not evidence of equivalence"),
             "context": "Table 4 (PILOT): 5 arms x 2 splits, acc and macro-F1",
             "where": ["paper"],
             "metrics": ["e5p.tfidf_sig_random_acc", "e5p.embed_random_acc",
                         "e5p.tfidf_sig_temporal_acc", "e5p.embed_temporal_acc",
                         "e5p.majority_random_acc", "e5p.majority_random_f1",
                         "e5p.majority_temporal_acc", "e5p.majority_temporal_f1",
                         "e5p.exact_random_acc", "e5p.exact_random_f1",
                         "e5p.exact_temporal_acc", "e5p.exact_temporal_f1",
                         "e5p.tfidf_whole_random_acc", "e5p.tfidf_whole_random_f1",
                         "e5p.tfidf_whole_temporal_acc",
                         "e5p.tfidf_whole_temporal_f1",
                         "e5p.tfidf_sig_random_f1", "e5p.tfidf_sig_temporal_f1",
                         "e5p.embed_random_f1", "e5p.embed_temporal_f1"]},
            {"id": "c.corpus_seed",
             "text": ("Seeding was verified before any episode ran (the adapter's "
                      "exact lookup against the seeded database, "
                      "\\texttt{data/e8-arms-corpus.json}): 8/8 arm$\\times$fixture "
                      "seedings returned the expected hash"),
             "context": "four-arm seeding verification, 4 arms x 2 fixtures",
             "where": ["paper"],
             "metrics": ["e5cs.retrieval_cases", "e5cs.seed_ok"]},
            {"id": "c.run_history",
             "text": ("Four prior attempts did not yield a valid run; "
                      "\\texttt{data/e8-arms-run-history.json} records two "
                      "abortions when the void trigger fired on agent-generated "
                      "(not host) material --- prompting the documented narrowing "
                      "to the remediation span --- and two deaths under host "
                      "resource pressure; the valid run is 48 episodes, with no "
                      "contamination detected by the leak scan"),
             "context": "four-arm run history, documented",
             "where": ["paper"],
             "metrics": ["e5rh.n_attempts", "e5rh.aborted_void",
                         "e5rh.died_pressure", "e5rh.valid_episodes",
                         "e5rh.valid_clean"]},
        ],
        "records": [
            {"id": "p.e5_offline",
             "rule": ("The retrieval path was evaluated offline before the "
                      "counterfactual was run, on the 180-labelled-failure "
                      "corpus; the v1->v2 extractor change (first anchored line "
                      "-> prioritised terminal diagnostic) is a documented design "
                      "fix with before/after metrics on the 48-failure test "
                      "split, and its cost (label discriminability down, "
                      "evidence quality up) is stated"),
             "pre_registered_before": ("before the gated counterfactual: the "
                                       "offline evaluation and the v2 extractor "
                                       "were fixed and measured first (the paper "
                                       "opens the section 'Before the "
                                       "counterfactual was run'); the v1/v2 "
                                       "comparison is recorded in "
                                       "e5-corrected.json with its note"),
             "public": True,
             "measurements": ["e5x.n_input", "e5x.n_sessions", "e5x.n_exc_types",
                              "e5x.n_classes", "e5x.seed", "e5b.n_test",
                              "e5x.v1_lp", "e5x.v2_lp", "e5x.v1_fm", "e5x.v2_fm",
                              "e5x.v1_hr", "e5x.v2_hr", "e5x.v1_nosig",
                              "e5x.v2_nosig", "e5x.v1_distinct",
                              "e5x.v2_distinct", "e5x.note_12", "e5x.note_106",
                              "e5x.note_33"]},
            {"id": "p.e5_residual",
             "rule": ("The residual wrong hits of the v2 extractor are declared "
                      "defects with an exact breakdown (normalisation collapse "
                      "and seed label collisions), not fixed after the fact; the "
                      "breakdown is computed from the shipped per-hit records"),
             "pre_registered_before": ("before any normalisation redesign: the "
                                       "9 wrong hits and their labels were "
                                       "recorded per hit in residual-hits.json "
                                       "(derived by bin/backfill.py, patterns "
                                       "only), and the paper names both defect "
                                       "classes with their counts"),
             "public": True,
             "measurements": ["e5r.n_test", "e5r.n_hits", "e5r.n_correct",
                              "e5r.n_wrong", "e5r.precision",
                              "e5r.wrong_fn", "e5r.wrong_collapsed",
                              "e5r.wrong_multilabel"]},
            {"id": "p.e5_pilot",
             "rule": ("The classification pilot is reported to bound the claim, "
                      "not to support one: 62 (random) / 48 (temporal) test "
                      "cases, one operator's corpus, one seed, coarse labels; at "
                      "n = 62/48 a non-separation of arms is not evidence of "
                      "equivalence"),
             "pre_registered_before": ("before the pilot was reported: the "
                                       "pilot's scope (one corpus, one seed, "
                                       "coarse labels) and its purpose (bound, "
                                       "not support) are stated with the table; "
                                       "the earlier first-match-extractor table "
                                       "is recorded as withdrawn (CORRECTIONS-LOG "
                                       "entry 2), which the bounded reading "
                                       "exists to protect"),
             "public": True,
             "measurements": ["e5p.majority_random_acc", "e5p.majority_random_f1",
                              "e5p.majority_temporal_acc",
                              "e5p.majority_temporal_f1",
                              "e5p.exact_random_acc", "e5p.exact_random_f1",
                              "e5p.exact_temporal_acc", "e5p.exact_temporal_f1",
                              "e5p.tfidf_whole_random_acc",
                              "e5p.tfidf_whole_random_f1",
                              "e5p.tfidf_whole_temporal_acc",
                              "e5p.tfidf_whole_temporal_f1",
                              "e5p.tfidf_sig_random_acc", "e5p.tfidf_sig_random_f1",
                              "e5p.tfidf_sig_temporal_acc",
                              "e5p.tfidf_sig_temporal_f1", "e5p.embed_random_acc",
                              "e5p.embed_random_f1", "e5p.embed_temporal_acc",
                              "e5p.embed_temporal_f1"]},
            {"id": "p.corpus_seed",
             "rule": ("Seeding was verified before any episode ran: the adapter's "
                      "exact lookup against the seeded database returned the "
                      "expected hash in 8/8 arm x fixture seedings, and the "
                      "four-arm corpus contents (0/1/11/1 cases per arm) are the "
                      "recorded manifest"),
             "pre_registered_before": ("before the valid 48-episode run: the "
                                       "corpus manifest (e8-arms-corpus.json) "
                                       "and the verification step were fixed; "
                                       "four prior attempts (2 void-trigger "
                                       "abortions on agent-generated material, "
                                       "2 host-resource deaths) and the "
                                       "deviations applied after them are "
                                       "documented in e8-arms-run-history.json"),
             "public": True,
             "measurements": ["e5cs.retrieval_cases", "e5cs.seed_ok",
                              "e5rh.n_attempts", "e5rh.aborted_void",
                              "e5rh.died_pressure", "e5rh.valid_episodes",
                              "e5rh.valid_clean"]},
        ],
    }


def block5_numbers() -> list[dict]:
    out = []
    def n(id_, block, receipt, value, derivation, render=None, kind=None,
          denominator=None):
        d = {"id": id_, "block": block, "receipt": receipt, "value": value,
             "derivation": derivation}
        if render is not None:
            d["render"] = render
        if kind is not None:
            d["kind"] = kind
        if denominator is not None:
            d["denominator"] = denominator
        out.append(d)

    X, B, R = "e5-corpus", "e5-backfill", "e5-residual"
    n("e5x.n_input", X, "r.e5", 180, "raw.n_input", "180 labelled failures")
    n("e5x.n_sessions", X, "r.e5", 11, "raw.n_sessions", "11 sessions")
    n("e5x.n_exc_types", X, "r.e5", 47, "raw.n_exception_types",
      "47 exception types")
    n("e5x.n_classes", X, "r.e5", 17, "raw.n_classes_ge5",
      "17 classes with at least five examples")
    n("e5x.seed", X, "r.e5", 7, "raw.seed", "seed 7")
    n("e5x.v1_lp", X, "r.e5", 0.2593, "raw.v1_label_precision", "26%",
      denominator=48)
    n("e5x.v2_lp", X, "r.e5", 0.7429, "raw.v2_label_precision", "74%",
      denominator=48)
    n("e5x.v1_fm", X, "r.e5", 0.7407, "raw.v1_false_match", "74%",
      denominator=48)
    n("e5x.v2_fm", X, "r.e5", 0.2571, "raw.v2_false_match", "26%",
      denominator=48)
    n("e5x.v1_hr", X, "r.e5", 0.5625, "raw.v1_hit_rate", "56%",
      denominator=48)
    n("e5x.v2_hr", X, "r.e5", 0.7292, "raw.v2_hit_rate", "73%",
      denominator=48)
    n("e5x.v1_nosig", X, "r.e5", 20, "raw.v1_no_sig", "20 to 3")
    n("e5x.v2_nosig", X, "r.e5", 3, "raw.v2_no_sig", "20 to 3")
    n("e5x.v1_distinct", X, "r.e5", 21, "raw.v1_distinct", "21 to 128")
    n("e5x.v2_distinct", X, "r.e5", 128, "raw.v2_distinct", "21 to 128")
    n("e5x.note_12", X, "r.e5", 12, "raw.note_12_nonexact", "12 exception labels")
    n("e5x.note_106", X, "r.e5", 106, "raw.note_106", "106 of 180")
    n("e5x.note_33", X, "r.e5", 33, "raw.note_33_kvq", "all 33")
    n("e5b.n_test", B, "r.backfill", 48, "raw.n_test", "48-failure test split")
    n("e5r.n_test", R, "r.residual", 48, "raw.n_test")
    n("e5r.n_hits", R, "r.residual", 35, "raw.n_hits")
    n("e5r.n_correct", R, "r.residual", 26, "raw.n_correct")
    n("e5r.n_wrong", R, "r.residual", 9, "raw.n_wrong")
    n("e5r.precision", R, "r.residual", 0.7429,
      "round(raw.n_correct / raw.n_hits, 4)", "to 74%", denominator=35)
    n("e5r.wrong_fn", R, "r.residual", 6, "raw.wrong_fn_label")
    n("e5r.wrong_collapsed", R, "r.residual", 2, "raw.wrong_collapsed")
    n("e5r.wrong_multilabel", R, "r.residual", 3, "raw.wrong_multilabel")

    P = "e5-pilot"
    pilot = {
        "majority": dict(random_acc=16.1, random_f1=1.6,
                         temporal_acc=12.5, temporal_f1=1.6),
        "exact": dict(random_acc=46.8, random_f1=43.2,
                      temporal_acc=37.5, temporal_f1=33.0),
        "tfidf_whole": dict(random_acc=67.7, random_f1=63.0,
                            temporal_acc=66.7, temporal_f1=56.4),
        "tfidf_sig": dict(random_acc=71.0, random_f1=61.6,
                          temporal_acc=75.0, temporal_f1=64.1),
        "embed": dict(random_acc=71.0, random_f1=60.5,
                      temporal_acc=70.8, temporal_f1=63.7),
    }
    for arm, v in pilot.items():
        for split in ("random", "temporal"):
            nn = 62 if split == "random" else 48
            n(f"e5p.{arm}_{split}_acc", P, "r.e5", v[split + "_acc"],
              f"raw.{arm}.{split}_acc", f"{v[split + '_acc']:.1f}\\%",
              kind="pct", denominator=nn)
            n(f"e5p.{arm}_{split}_f1", P, "r.e5", v[split + "_f1"],
              f"raw.{arm}.{split}_f1", f"{v[split + '_f1']:.1f}\\%",
              kind="pct", denominator=nn)

    n("e5cs.retrieval_cases", "e5-corpus-seed", "r.corpus", 11,
      "raw.retrieval_cases", "11 cases total")
    n("e5cs.seed_ok", "e5-corpus-seed", "r.corpus", 8, "raw.seed_ok",
      "8/8 arm")
    n("e5rh.n_attempts", "e5-runhistory", "r.runhistory", 4, "raw.n_attempts")
    n("e5rh.aborted_void", "e5-runhistory", "r.runhistory", 2,
      "raw.aborted_void")
    n("e5rh.died_pressure", "e5-runhistory", "r.runhistory", 2,
      "raw.died_host_pressure")
    n("e5rh.valid_episodes", "e5-runhistory", "r.runhistory", 48,
      "raw.valid_episodes", "the valid run is 48 episodes")
    n("e5rh.valid_clean", "e5-runhistory", "r.runhistory", 0,
      "raw.valid_contaminated")
    return out


# --- block 6: contract constants + inadmissible strings --------------------

def block6() -> dict:
    # docs/CORRECTIONS-LOG.md is already shipped with receipt r.corrections_log
    # (block 1); block 6 reuses that receipt.
    files = {}
    receipts = []

    for needle in ("1600 bytes",
                   r"50\% of the query's distinctive tokens",
                   "25-call tool budget",
                   "300-second",
                   "at 26 steps"):
        assert_printed(needle, "contract constant printed in the paper")
    log_text = (SRC / "docs/CORRECTIONS-LOG.md").read_text()
    for bad in ("88.7", "75.8", "15 of 18", "is the equivalence", "0.688"):
        assert bad not in _norm(tex()), f"inadmissible string {bad!r} in paper"
    for frag in ("15 of 18", "88.7", "75.8", "the equivalence", "0.688"):
        assert frag in log_text, f"corrections log missing withdrawn string {frag!r}"
    # check 89: no bound claim on compute (negative text check)
    assert "arithmetic throughput" in _norm(tex())
    assert "upper bound on" not in _norm(tex())

    return {
        "files": files,
        "receipts": receipts,
        "blocks": [],
        "claims": [],
        "records": [
            {"id": "p.contract",
             "rule": ("The delivery contract, stated before the results: at most one "
                      "block of 1600 bytes (UTF-8), delivered only on tool failure; "
                      "BM25 ranking over the normalised signature, symptom text and "
                      "remediation with a containment floor of 50% of the query's "
                      "distinctive tokens (default); a 25-call tool budget; a 300-second "
                      "wall timeout; episodes capped at 26 steps, with step counts "
                      "censored at the cap"),
             "pre_registered_before": ("before any gated measurement: the constants "
                                       "are declared in the system/method sections of "
                                       "the paper (not in the results), and the "
                                       "censoring they define is what the step tallies "
                                       "of e8-sbx-measure.jsonl realise; the "
                                       "converter asserts each constant is printed in "
                                       "the paper at build time"),
             "public": True,
             "measurements": []},
            {"id": "p.withdrawals",
             "rule": ("Voided or withdrawn results are recorded verbatim in "
                      "docs/CORRECTIONS-LOG.md and barred from the manuscript; the "
                      "barred strings - '88.7', '75.8', '15 of 18', 'is the "
                      "equivalence', '0.688' - do not appear in the paper"),
             "pre_registered_before": ("before the corrected manuscript: each entry "
                                       "is dated and the bar on '0.688' is itself "
                                       "recorded as imposed on the TeX; the "
                                       "converter asserts at build time that none of "
                                       "the five strings appears in the normalized "
                                       "paper text and that each withdrawn string is "
                                       "recorded in the log"),
             "public": True,
             "measurements": []},
        ],
    }

BLOCKS = [("block1", block1, block1_numbers),
         ("block2", block2, block2_numbers),
         ("block3", block3, block3_numbers),
         ("block4", block4, block4_numbers),
         ("block5", block5, block5_numbers),
         ("block6", block6, lambda: [])]

if __name__ == "__main__":
    main()
