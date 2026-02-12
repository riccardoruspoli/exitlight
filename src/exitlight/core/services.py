from __future__ import annotations

import logging
import time
from collections import defaultdict

from exitlight.common.errors import UsageError
from exitlight.core.extract import extract_emails_from_mailto, extract_emails_from_text
from exitlight.core.models import (
    BatchOutputResult,
    CandidateRecord,
    EmailRecord,
    OutputResult,
)
from exitlight.core.output import (
    serialize_batch_output_json,
    serialize_batch_output_plain,
    serialize_output_json,
    serialize_output_plain,
)
from exitlight.crawler.api import visit_privacy_candidates
from exitlight.crawler.browser import BrowserManager
from exitlight.crawler.models import CandidatePage, CrawlOptions, CrawlResult

logger = logging.getLogger(__name__)


def _extract_candidate_emails(candidate: CandidatePage) -> list[str]:
    """Extract normalized email addresses from a candidate page.

    This is skipped for errored/skipped candidates and deduplicates across text
    and `mailto:` hrefs.
    """
    if candidate.skipped_reason or candidate.error:
        return []

    emails: set[str] = set()
    if candidate.body_text:
        emails.update(extract_emails_from_text(candidate.body_text))
    for href in candidate.mailto_hrefs:
        if isinstance(href, str):
            emails.update(extract_emails_from_mailto(href))

    return sorted(emails)


def _build_output_from_crawl(crawl_result: CrawlResult) -> OutputResult:
    """Build the final output structure from a `CrawlResult`.

    This keeps all candidates (including low-score ones) and constructs a
    deduplicated email index mapping each email to the candidate URLs where it
    appeared.
    """
    candidates: list[CandidateRecord] = []
    email_map: dict[str, set[str]] = defaultdict(set)

    for candidate in crawl_result.candidates:
        emails = _extract_candidate_emails(candidate)
        url = candidate.final_url or candidate.input_url
        source = candidate.source or candidate.input_url
        score = candidate.score if candidate.score is not None else 0

        candidates.append(
            CandidateRecord(
                url=url,
                source=source,
                score=score,
                emails=emails,
            )
        )

        for email in emails:
            email_map[email].add(url)

    emails = [
        EmailRecord(email=address, candidate_urls=sorted(urls))
        for address, urls in sorted(email_map.items())
    ]

    stats = {
        "candidate_count": len(candidates),
        "email_count": len(emails),
    }

    return OutputResult(
        input_url=crawl_result.input_url,
        source_url=crawl_result.source_url,
        final_url=crawl_result.final_url,
        candidates=candidates,
        emails=emails,
        stats=stats,
    )


def _validate_options(*, max_candidates: int, timeout: float, delay: float) -> None:
    if max_candidates <= 0:
        raise UsageError("--max-candidates must be greater than zero.")
    if timeout <= 0:
        raise UsageError("--timeout must be greater than zero.")
    if delay < 0:
        raise UsageError("--delay must be zero or greater.")


def _read_batch_urls(input_file: str) -> list[str]:
    """Read a newline-delimited list of URLs from a file."""
    try:
        with open(input_file, encoding="utf-8") as handle:
            urls: list[str] = []
            for raw in handle:
                value = raw.strip()
                if not value:
                    continue
                urls.append(value)
    except OSError as exc:
        raise UsageError(f"Failed to read input file {input_file}: {exc}") from exc

    if not urls:
        raise UsageError(f"Input file {input_file} contains no URLs.")
    return urls


def _generate_url_output(
    source_url: str,
    *,
    max_candidates: int,
    timeout: float,
    block_resources: bool,
    delay: float,
    ignore_robots: bool,
    user_agent: str,
) -> tuple[OutputResult, int]:
    """Crawl a single URL and return `(output, exit_code)`."""
    if not source_url or not source_url.strip():
        raise UsageError("URL is required.")
    _validate_options(max_candidates=max_candidates, timeout=timeout, delay=delay)
    browser_manager = BrowserManager()
    try:
        crawl_result = visit_privacy_candidates(
            source_url,
            CrawlOptions(
                max_candidates=max_candidates,
                timeout=timeout,
                block_resources=block_resources,
                delay=delay,
                ignore_robots=ignore_robots,
                user_agent=user_agent,
            ),
            browser_manager=browser_manager,
        )
    finally:
        browser_manager.shutdown()

    output = _build_output_from_crawl(crawl_result)
    exit_code = 0 if crawl_result.final_url is not None else 1
    return output, exit_code


def generate_url_report_json(
    source_url: str,
    *,
    max_candidates: int,
    timeout: float,
    block_resources: bool,
    delay: float,
    ignore_robots: bool,
    user_agent: str,
) -> tuple[str, int]:
    """Generate a single-URL JSON report plus an exit code."""
    output, exit_code = _generate_url_output(
        source_url,
        max_candidates=max_candidates,
        timeout=timeout,
        block_resources=block_resources,
        delay=delay,
        ignore_robots=ignore_robots,
        user_agent=user_agent,
    )
    return serialize_output_json(output), exit_code


def generate_url_report_plain(
    source_url: str,
    *,
    max_candidates: int,
    timeout: float,
    block_resources: bool,
    delay: float,
    ignore_robots: bool,
    user_agent: str,
) -> tuple[str, int]:
    """Generate a single-URL plain-text report plus an exit code."""
    output, exit_code = _generate_url_output(
        source_url,
        max_candidates=max_candidates,
        timeout=timeout,
        block_resources=block_resources,
        delay=delay,
        ignore_robots=ignore_robots,
        user_agent=user_agent,
    )
    return serialize_output_plain(output), exit_code


def _generate_batch_output(
    input_file: str,
    *,
    max_candidates: int,
    timeout: float,
    block_resources: bool,
    delay: float,
    ignore_robots: bool,
    user_agent: str,
) -> tuple[BatchOutputResult, int]:
    """Crawl a batch input file and return `(batch_output, exit_code)`."""
    if not input_file or not input_file.strip():
        raise UsageError("Input file path is required.")
    _validate_options(max_candidates=max_candidates, timeout=timeout, delay=delay)

    urls = _read_batch_urls(input_file)
    options = CrawlOptions(
        max_candidates=max_candidates,
        timeout=timeout,
        block_resources=block_resources,
        delay=delay,
        ignore_robots=ignore_robots,
        user_agent=user_agent,
    )

    results: list[OutputResult] = []
    success_count = 0
    browser_manager = BrowserManager()
    try:
        for i, url in enumerate(urls):
            crawl_result = visit_privacy_candidates(
                url, options, browser_manager=browser_manager
            )
            if crawl_result.final_url is not None:
                success_count += 1
            results.append(_build_output_from_crawl(crawl_result))
            if delay > 0 and i < len(urls) - 1:
                logger.debug("Rate limit: sleeping %ss", delay)
                time.sleep(delay)
    finally:
        browser_manager.shutdown()

    failure_count = len(results) - success_count
    batch = BatchOutputResult(
        input_file=input_file,
        results=results,
        stats={
            "source_count": len(results),
            "success_count": success_count,
            "failure_count": failure_count,
        },
    )
    exit_code = 0 if success_count > 0 else 1
    return batch, exit_code


def generate_batch_report_json(
    input_file: str,
    *,
    max_candidates: int,
    timeout: float,
    block_resources: bool,
    delay: float,
    ignore_robots: bool,
    user_agent: str,
) -> tuple[str, int]:
    """Generate a batch JSON report plus an exit code."""
    batch, exit_code = _generate_batch_output(
        input_file,
        max_candidates=max_candidates,
        timeout=timeout,
        block_resources=block_resources,
        delay=delay,
        ignore_robots=ignore_robots,
        user_agent=user_agent,
    )
    return serialize_batch_output_json(batch), exit_code


def generate_batch_report_plain(
    input_file: str,
    *,
    max_candidates: int,
    timeout: float,
    block_resources: bool,
    delay: float,
    ignore_robots: bool,
    user_agent: str,
) -> tuple[str, int]:
    """Generate a batch plain-text report plus an exit code."""
    batch, exit_code = _generate_batch_output(
        input_file,
        max_candidates=max_candidates,
        timeout=timeout,
        block_resources=block_resources,
        delay=delay,
        ignore_robots=ignore_robots,
        user_agent=user_agent,
    )
    return serialize_batch_output_plain(batch), exit_code
