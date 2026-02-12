from __future__ import annotations

import logging
import time
from typing import TypedDict
from urllib.parse import urlparse

from playwright.sync_api import Browser, Error, Page, Response

from exitlight.common.errors import UsageError
from exitlight.crawler import browser as browser_mod
from exitlight.crawler.models import CandidatePage, Link, SkippedReason
from exitlight.crawler.scoring import score_candidate_page

logger = logging.getLogger(__name__)


def normalize_source_url(raw_url: str) -> str:
    """Normalize a user-provided URL into an absolute http(s) URL."""

    raw_url = (raw_url or "").strip()
    if not raw_url:
        raise UsageError("URL is required.")

    if any(ch.isspace() for ch in raw_url):
        raise UsageError(f"Invalid URL: {raw_url!r}")

    parsed = urlparse(raw_url)
    if parsed.scheme and parsed.netloc:
        normalized = raw_url
    else:
        normalized = f"https://{raw_url}"

    parsed2 = urlparse(normalized)
    if parsed2.scheme not in {"http", "https"} or not parsed2.netloc:
        raise UsageError(f"Invalid URL: {raw_url!r}")
    return normalized


def _get_title(page: Page) -> str:
    try:
        return page.title() or ""
    except Exception:
        return ""


def _get_h1(page: Page) -> str:
    try:
        h1 = page.evaluate(
            """() => { 
                const el = document.querySelector('h1'); 
                return el ? (el.innerText || el.textContent || '') : ''; 
            }"""
        )
        return str(h1).strip() if isinstance(h1, str) else ""
    except Exception:
        return ""


def _get_body_text(page: Page) -> str:
    try:
        body_text = page.evaluate(
            "() => (document.body && (document.body.innerText || document.body.textContent) || '')"
        )
        return body_text if isinstance(body_text, str) else ""
    except Exception:
        return ""


def _get_iframe_count(page: Page) -> int:
    try:
        return int(page.evaluate("() => document.querySelectorAll('iframe').length"))
    except Exception:
        return 0


def _is_html_content_type(content_type: str | None) -> bool:
    """Return whether a Content-Type header represents HTML."""

    if not content_type:
        return True
    content_type = content_type.lower()
    return "text/html" in content_type or "application/xhtml+xml" in content_type


def _is_iframe_wrapper(body_text: str, iframe_count: int) -> bool:
    """Return whether a page looks like an iframe wrapper rather than content."""

    if iframe_count <= 0:
        return False
    return len(body_text.strip()) < 200


def _collect_mailto_hrefs(page: Page) -> list[str]:
    try:
        hrefs = page.eval_on_selector_all(
            "a[href^='mailto:']",
            "(els) => els.map(a => a.getAttribute('href') || '')",
        )
        if isinstance(hrefs, list):
            return [str(href) for href in hrefs if isinstance(href, str)]
    except Exception:
        pass
    return []


def _candidate_skip_reason(
    *,
    content_type: str | None,
    body_text: str,
    iframe_count: int,
) -> SkippedReason | None:
    """Return a reason to skip processing a loaded page, if any."""

    if not _is_html_content_type(content_type):
        return "non_html_content_type"
    if _is_iframe_wrapper(body_text, iframe_count):
        return "iframe_wrapper"
    return None


def _score_or_zero(
    *,
    final_url: str | None,
    title: str,
    h1: str,
    body_text: str,
    skipped_reason: SkippedReason | None,
) -> int:
    if skipped_reason is not None:
        return 0
    return score_candidate_page(final_url, title, h1, body_text)


def _build_candidate_page_error(url: str, exc: Exception) -> CandidatePage:
    return CandidatePage(
        input_url=url,
        final_url=None,
        status=None,
        body_text="",
        mailto_hrefs=[],
        score=None,
        error=str(exc),
    )


def _navigate_candidate(
    page: Page, *, url: str, timeout: float
) -> tuple[Response | None, str | None]:
    response = browser_mod.goto(page, url, timeout)
    response = browser_mod.maybe_follow_meta_refresh(page, timeout, response)
    return response, page.url


def _build_candidate_page_from_loaded_page(
    page: Page, *, input_url: str, response: Response | None
) -> CandidatePage:
    """Build a `CandidatePage` record from an already-loaded Playwright page.

    This extracts a small set of signals (title/h1/body, `mailto:` links) and
    applies skip rules for non-HTML content types and iframe-wrapper pages.
    """
    status = response.status if response else None
    content_type = browser_mod.content_type_from_response(response)
    final_url = page.url

    if not _is_html_content_type(content_type):
        logger.debug(
            "Skipping candidate %s (non_html_content_type, content_type=%s)",
            final_url,
            content_type,
        )
        return CandidatePage(
            input_url=input_url,
            final_url=final_url,
            status=status,
            body_text="",
            mailto_hrefs=[],
            score=0,
            skipped_reason="non_html_content_type",
        )

    title = _get_title(page)
    h1 = _get_h1(page)
    body_text = _get_body_text(page)
    iframe_count = _get_iframe_count(page)

    skipped_reason = _candidate_skip_reason(
        content_type=content_type,
        body_text=body_text,
        iframe_count=iframe_count,
    )

    mailto_hrefs: list[str] = []
    if skipped_reason is None:
        mailto_hrefs = _collect_mailto_hrefs(page)

    score = _score_or_zero(
        final_url=final_url,
        title=title,
        h1=h1,
        body_text=body_text,
        skipped_reason=skipped_reason,
    )
    if skipped_reason is not None:
        logger.debug(
            "Skipping candidate %s (%s, content_type=%s)",
            final_url,
            skipped_reason,
            content_type,
        )
    return CandidatePage(
        input_url=input_url,
        final_url=final_url,
        status=status,
        body_text=body_text,
        mailto_hrefs=mailto_hrefs,
        score=score,
        skipped_reason=skipped_reason,
    )


def visit_candidate_pages(
    candidate_urls: list[str],
    timeout: float,
    *,
    browser: Browser,
    block_resources: bool,
    delay: float,
    user_agent: str,
) -> list[CandidatePage]:
    """Visit candidate URLs and extract privacy-related signals.

    This records the final URL, status, body text, `mailto:` hrefs (when not
    skipped), and an overall heuristic score.
    """

    results: list[CandidatePage] = []
    if not candidate_urls:
        return results

    context = None
    resource_blocking_state = None
    try:
        context = browser_mod.new_context(browser, user_agent=user_agent)
        resource_blocking_state = browser_mod.configure_resource_blocking(
            context, enabled=block_resources
        )
        page = browser_mod.new_page(context, timeout=timeout)
        # Different input URLs can redirect to the same final URL; dedupe to avoid repeated work/output.
        seen_final_urls: set[str] = set()

        for i, url in enumerate(candidate_urls):
            try:
                response, final_url = _navigate_candidate(
                    page, url=url, timeout=timeout
                )
                if final_url and final_url in seen_final_urls:
                    logger.debug(
                        "Skipping candidate %s (duplicate_final_url)", final_url
                    )
                    continue
                if final_url:
                    seen_final_urls.add(final_url)

                results.append(
                    _build_candidate_page_from_loaded_page(
                        page,
                        input_url=url,
                        response=response,
                    )
                )
            except Exception as exc:
                logger.debug("Candidate visit failed for %s: %s", url, exc)
                results.append(_build_candidate_page_error(url, exc))
            finally:
                if delay > 0 and i < len(candidate_urls) - 1:
                    logger.debug("Rate limit: sleeping %ss", delay)
                    time.sleep(delay)
    finally:
        if context is not None:
            if resource_blocking_state is not None:
                browser_mod.finalize_resource_blocking(resource_blocking_state)
            context.close()

    return results


class _AnchorDict(TypedDict):
    """A lightweight representation of a DOM anchor element."""

    text: str
    href: str
    rel: str


def _extract_anchor_dicts(page: Page) -> list[_AnchorDict]:
    """Extract anchor attributes from the page DOM via JS evaluation.

    This normalizes whitespace in anchor text, resolves relative hrefs to absolute
    URLs, and skips empty/fragment-only/invalid URLs.
    """
    anchors = page.eval_on_selector_all(
        "a[href]",
        """(els) => {
            const out = [];

            for (const a of els) {
                let href = a.getAttribute('href') || '';
                let rel = a.getAttribute('rel') || '';
                let text = (a.innerText || a.textContent || '').replace(/\\s+/g, ' ').trim();
                try {
                    if (!href) continue;
                    if (href.startsWith('#')) continue;
                    href = new URL(href, window.location.href).toString();
                    out.push({ text, href, rel });
                } catch (e) { /* URL not valid: skip */ }
            }
            return out;
        }""",
    )
    if not isinstance(anchors, list):
        return []
    anchor_dicts: list[_AnchorDict] = []
    for anchor in anchors:
        if not isinstance(anchor, dict):
            continue
        anchor_dicts.append(
            {
                "text": str(anchor.get("text") or "").strip(),
                "href": str(anchor.get("href") or "").strip(),
                "rel": str(anchor.get("rel") or "").strip(),
            }
        )
    return anchor_dicts


def _build_unique_links(anchors: list[_AnchorDict]) -> list[Link]:
    seen: set[str] = set()
    links: list[Link] = []
    for anchor in anchors:
        href = anchor["href"]
        if not href or href in seen:
            continue
        seen.add(href)
        text = anchor["text"]
        rel = anchor["rel"]
        links.append(Link(text=text, href=href, rel=rel))
    return links


def visit_and_extract_links(
    url: str,
    timeout: float,
    *,
    browser: Browser,
    block_resources: bool,
    user_agent: str,
) -> tuple[str, list[Link]] | None:
    """Visit `url` and extract unique outgoing links.

    If the page is non-HTML or appears to be an iframe wrapper, this returns the
    final URL with an empty link list.
    """

    context = None
    resource_blocking_state = None
    try:
        context = browser_mod.new_context(browser, user_agent=user_agent)
        resource_blocking_state = browser_mod.configure_resource_blocking(
            context, enabled=block_resources
        )
        page = browser_mod.new_page(context, timeout=timeout)

        response = None
        try:
            response = browser_mod.goto(page, url, timeout)
        except Error as exc:
            logger.debug("Playwright error visiting %s: %s", url, exc)
            return None

        response = browser_mod.maybe_follow_meta_refresh(page, timeout, response)

        final_url = page.url
        content_type = browser_mod.content_type_from_response(response)

        if not _is_html_content_type(content_type):
            # Non-HTML sources are "visited but unsuitable for link extraction", not a hard failure.
            logger.debug(
                "Skipping source link extraction %s (non_html_content_type, content_type=%s)",
                final_url or url,
                content_type,
            )
            return final_url, []

        body_text = _get_body_text(page)
        iframe_count = _get_iframe_count(page)
        if _is_iframe_wrapper(body_text, iframe_count):
            # Iframe wrappers are treated as non-content for link extraction and yield zero links.
            logger.debug(
                "Skipping source link extraction %s (iframe_wrapper)", final_url or url
            )
            return final_url, []

        anchors = _extract_anchor_dicts(page)
        links = _build_unique_links(anchors)
        return final_url, links
    except Exception as exc:
        logger.debug("Unexpected error visiting %s: %s", url, exc)
        return None
    finally:
        if context is not None:
            if resource_blocking_state is not None:
                browser_mod.finalize_resource_blocking(resource_blocking_state)
            context.close()
