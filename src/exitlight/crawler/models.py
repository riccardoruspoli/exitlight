from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal, TypeAlias

from exitlight.crawler.browser import DEFAULT_UA

SelectionMode: TypeAlias = Literal[
    "rel:privacy-policy",
    "text:privacy-policy",
    "text:privacy",
    "href-or-text:privacy|legal",
]
SkippedReason: TypeAlias = Literal[
    "non_html_content_type",
    "iframe_wrapper",
]


@dataclass(frozen=True)
class CrawlOptions:
    """Configure crawling behavior and request policy."""

    max_candidates: int = 10
    timeout: float = 20.0
    block_resources: bool = True
    delay: float = 1.0
    ignore_robots: bool = False
    user_agent: str = DEFAULT_UA


@dataclass(frozen=True)
class CrawlResult:
    """Capture the outcome of candidate discovery and visits.

    `candidates` includes all attempted candidate pages, including ones skipped due
    to non-HTML content or iframe-wrapper pages.
    """

    input_url: str
    source_url: str
    final_url: str | None
    candidates: list[CandidatePage]
    selection_mode: SelectionMode | None = None
    visited_pages: list[VisitedPageSummary] = field(default_factory=list)


@dataclass(frozen=True)
class Link:
    """Represent a discovered link from the source page."""

    text: str
    href: str
    rel: str = ""


@dataclass
class CandidatePage:
    """Represent a visited candidate page and extracted signals.

    `mailto_hrefs` may contain personal data (email addresses); avoid logging it
    verbatim by default.
    """

    input_url: str
    final_url: str | None
    status: int | None
    body_text: str = ""
    mailto_hrefs: list[str] = field(default_factory=list)
    score: int | None = None
    error: str | None = None
    skipped_reason: SkippedReason | None = None
    source: str | None = None


@dataclass(frozen=True)
class VisitedPageSummary:
    """Summarize a visited page for reporting/debugging."""

    input_url: str
    final_url: str | None
    status: int | None
    skipped_reason: SkippedReason | None = None
