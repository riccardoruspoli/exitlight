from __future__ import annotations

import logging

from exitlight.crawler import browser, robots
from exitlight.crawler.discovery import (
    keyword_candidate_indices,
    rel_privacy_candidate_indices,
    text_priority_candidate_indices,
)
from exitlight.crawler.models import (
    CandidatePage,
    CrawlOptions,
    CrawlResult,
    Link,
    SelectionMode,
    VisitedPageSummary,
)
from exitlight.crawler.visitor import (
    normalize_source_url,
    visit_and_extract_links,
    visit_candidate_pages,
)

logger = logging.getLogger(__name__)


def _select_candidates(links: list[Link]) -> tuple[list[int], SelectionMode]:
    """Choose which discovered links to treat as privacy-policy candidates.

    Selection is intentionally layered:
    - Prefer `rel="privacy-policy"` hints when present.
    - Otherwise prefer strong anchor-text matches ("Privacy Policy", then "privacy").
    - Finally fall back to broad keyword matching across link text and href.
    """
    rel_indices = rel_privacy_candidate_indices(links)
    if rel_indices is not None:
        return rel_indices, "rel:privacy-policy"
    selection = text_priority_candidate_indices(links)
    if selection is not None:
        return selection
    return keyword_candidate_indices(links), "href-or-text:privacy|legal"


def visit_privacy_candidates(
    input_url: str,
    options: CrawlOptions,
    *,
    browser_manager: browser.BrowserManager,
) -> CrawlResult:
    """Visit a URL, discover privacy-policy candidates, and score them.

    This respects robots.txt by default and records all visited/skipped candidates
    in the returned `CrawlResult` (even if they score poorly).
    """
    source_url = normalize_source_url(input_url)
    if not options.ignore_robots and not robots.can_fetch(
        source_url, timeout=options.timeout, user_agent=options.user_agent
    ):
        logger.warning("Robots.txt disallows source URL; results may be incomplete.")
        return CrawlResult(
            input_url=input_url,
            source_url=source_url,
            final_url=None,
            candidates=[],
            selection_mode=None,
            visited_pages=[],
        )
    browser_instance = browser_manager.get_browser()
    source_results = visit_and_extract_links(
        source_url,
        timeout=options.timeout,
        browser=browser_instance,
        block_resources=options.block_resources,
        user_agent=options.user_agent,
    )
    if source_results is None:
        logger.debug("Source visit failed for %s", source_url)
        return CrawlResult(
            input_url=input_url,
            source_url=source_url,
            final_url=None,
            candidates=[],
            selection_mode=None,
            visited_pages=[],
        )

    final_url, links = source_results
    indices, selection_mode = _select_candidates(links)
    candidate_links = [links[i] for i in indices]
    if not options.ignore_robots:
        # Re-check robots per candidate URL since candidates may be off-domain or on different paths.
        allowed_links: list[Link] = []
        for link in candidate_links:
            if robots.can_fetch(
                link.href, timeout=options.timeout, user_agent=options.user_agent
            ):
                allowed_links.append(link)
            else:
                logger.warning(
                    "Robots.txt filtered candidates; results may be incomplete."
                )
        candidate_links = allowed_links
    candidate_links = candidate_links[: options.max_candidates]
    candidate_urls = [link.href for link in candidate_links]

    candidate_pages: list[CandidatePage] = visit_candidate_pages(
        candidate_urls,
        timeout=options.timeout,
        browser=browser_instance,
        block_resources=options.block_resources,
        delay=options.delay,
        user_agent=options.user_agent,
    )
    link_by_href = {link.href: link for link in candidate_links}
    for page in candidate_pages:
        link = link_by_href.get(page.input_url)
        if link is not None:
            page.source = link.text or link.href

    visited_pages = [
        VisitedPageSummary(
            input_url=page.input_url,
            final_url=page.final_url,
            status=page.status,
            skipped_reason=page.skipped_reason,
        )
        for page in candidate_pages
    ]
    if final_url is not None:
        visited_pages.insert(
            0,
            VisitedPageSummary(
                input_url=source_url,
                final_url=final_url,
                status=None,
                skipped_reason=None,
            ),
        )

    return CrawlResult(
        input_url=input_url,
        source_url=source_url,
        final_url=final_url,
        candidates=candidate_pages,
        selection_mode=selection_mode,
        visited_pages=visited_pages,
    )
