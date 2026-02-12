from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class CandidateRecord:
    """Represent a candidate privacy page in the final output."""

    url: str
    source: str
    score: int
    emails: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class EmailRecord:
    """Represent a unique email address and where it was found.

    This value may be personal data; avoid logging it verbatim by default.
    """

    email: str
    candidate_urls: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class OutputResult:
    """Represent the processed crawl output for a single input URL."""

    input_url: str
    source_url: str
    final_url: str | None
    candidates: list[CandidateRecord]
    emails: list[EmailRecord]
    stats: dict[str, int] = field(default_factory=dict)


@dataclass(frozen=True)
class BatchOutputResult:
    """Represent the processed crawl output for a batch input file."""

    input_file: str
    results: list[OutputResult]
    stats: dict[str, int] = field(default_factory=dict)
