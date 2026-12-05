"""The status model: what a deterministic gate is allowed to say.

A single green checkmark hides coverage. Every check in this package returns one of these
six statuses, and a publication report is the multiset of them, not a boolean.

    VERIFIED         a deterministic check ran and passed
    FAILED           a deterministic check ran and the evidence or rendering disagreed
    UNBOUND          the claim exists but carries no binding to evidence, so nothing can
                     be checked; this is a defect, not an absence of information
    UNAVAILABLE      the underlying evidence is not accessible (missing receipt, missing
                     file, offline reference check) -- distinct from FAILED, because the
                     check could not run rather than running and disagreeing
    REVIEW_REQUIRED  the property needs scientific or human judgement; the gate can name
                     the claim, and cannot decide it
    WAIVED           a documented, justified exception; the justification is required,
                     is printed, and is counted separately

Two rules follow from the model and are enforced in `report`:

1. REVIEW_REQUIRED and UNAVAILABLE never count as passes. A report says
   "n of m bound claims verified, k review required, j unavailable".
2. WAIVED is never silent. Every waiver appears in the report with its reason, and a
   waiver without a reason is a FAILED.

No status may be produced by a language model. Deterministic code assigns these; a model
may propose a claim binding for a human to accept, which lands in the registry as data.
"""
from __future__ import annotations

import enum
from dataclasses import dataclass, field


class Status(enum.Enum):
    VERIFIED = "VERIFIED"
    FAILED = "FAILED"
    UNBOUND = "UNBOUND"
    UNAVAILABLE = "UNAVAILABLE"
    REVIEW_REQUIRED = "REVIEW_REQUIRED"
    WAIVED = "WAIVED"

    @property
    def counts_as_pass(self) -> bool:
        return self is Status.VERIFIED

    @property
    def blocks_release(self) -> bool:
        """Only FAILED and UNBOUND block a release.

        UNAVAILABLE does not block: a gate that refuses to run offline would be abandoned,
        and the report says what it could not check. REVIEW_REQUIRED does not block: the
        gate cannot decide it and must not pretend to. WAIVED does not block: it is a
        documented decision. Both are surfaced prominently in the coverage summary.
        """
        return self in (Status.FAILED, Status.UNBOUND)

    @property
    def rank(self) -> int:
        return {Status.FAILED: 0, Status.UNBOUND: 1, Status.UNAVAILABLE: 2,
                Status.REVIEW_REQUIRED: 3, Status.WAIVED: 4, Status.VERIFIED: 5}[self]


@dataclass
class Result:
    """One check's outcome, with the layer and the subject it speaks about.

    `subject` is a stable identifier (a measurement id, a claim id, a bibitem key, a
    rendering path). `detail` must name what was compared and both sides when the status
    is FAILED -- a failure that does not say what disagreed is not actionable.
    """
    layer: str
    subject: str
    status: Status
    detail: str = ""
    evidence: dict = field(default_factory=dict)
    #: Whether an UNAVAILABLE here means "the check did not run" in a way that must stop a
    #: release. Status.blocks_release is deliberately global and stays as it is -- an offline
    #: citation must not stop a release -- but a privacy scan that never ran is not the same
    #: kind of absence, and a layer says so by setting this.
    strict: bool = False

    @property
    def blocks_release(self) -> bool:
        """This result's verdict on a release, layer policy included."""
        if self.status is Status.UNAVAILABLE:
            return self.strict
        return self.status.blocks_release

    def __str__(self) -> str:  # pragma: no cover - presentation only
        return f"{self.status.value:16} {self.layer:12} {self.subject:40} {self.detail}"


def worst(results) -> Status:
    """The status a set of results collapses to. FAILED beats UNBOUND beats the rest."""
    ranked = sorted(results, key=lambda r: r.status.rank)
    return ranked[0].status if ranked else Status.VERIFIED


@dataclass
class Coverage:
    """What proportion of the publication the gate actually looked at.

    A gate that verifies three numbers out of three hundred is 100% correct and 1%
    useful. Coverage is the number that distinguishes those two reports.
    """
    counts: dict = field(default_factory=dict)

    def add(self, status: Status) -> None:
        self.counts[status.value] = self.counts.get(status.value, 0) + 1

    @property
    def total(self) -> int:
        return sum(self.counts.values())

    @property
    def verified(self) -> int:
        return self.counts.get(Status.VERIFIED.value, 0)

    @property
    def ratio(self) -> float:
        return self.verified / self.total if self.total else 0.0

    def render(self) -> str:
        if not self.total:
            return "coverage: nothing checked"
        parts = [f"{self.counts.get(s.value, 0)} {s.value.lower()}" for s in Status
                 if self.counts.get(s.value)]
        return f"coverage: {self.verified}/{self.total} verified ({self.ratio:.0%}) — " + \
               ", ".join(parts)
