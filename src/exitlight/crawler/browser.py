from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from functools import partial
from urllib.parse import urljoin

from playwright.sync_api import (
    Browser,
    BrowserContext,
    Locator,
    Page,
    Playwright,
    Request,
    Response,
    Route,
    sync_playwright,
)

from exitlight.common.errors import DependencyError

DEFAULT_UA = "Mozilla/5.0 (compatible; ExitLightBot/0.1.0; +https://github.com/riccardoruspoli/exitlight)"

_DEFAULT_BLOCKED_RESOURCE_TYPES: frozenset[str] = frozenset({"image", "media", "font"})
_ANY_URL_PATTERN = "**/*"

logger = logging.getLogger(__name__)


class BrowserManager:
    """Manage a shared Playwright browser instance.

    This lazily starts Playwright and launches a Chromium browser on first use.
    Call `shutdown()` to release resources.
    """

    def __init__(self, *, headless: bool = True) -> None:
        self._headless = headless
        self._playwright: Playwright | None = None
        self._browser: Browser | None = None

    def get_browser(self) -> Browser:
        if self._browser is not None:
            return self._browser

        self._playwright = sync_playwright().start()
        try:
            self._browser = _launch_browser(self._playwright, headless=self._headless)
        except Exception:
            try:
                self._playwright.stop()
            finally:
                self._playwright = None
            raise
        return self._browser

    def shutdown(self) -> None:
        if self._browser is not None:
            try:
                self._browser.close()
            finally:
                self._browser = None
        if self._playwright is not None:
            try:
                self._playwright.stop()
            finally:
                self._playwright = None


@dataclass
class _ResourceBlockingState:
    blocked_resource_types: frozenset[str]
    counts: dict[str, int]


def _resource_blocking_handle(
    state: _ResourceBlockingState,
    route: Route,
    request: Request,
) -> None:
    resource_type = getattr(request, "resource_type", None)
    if resource_type in state.blocked_resource_types:
        state.counts[resource_type] += 1
        route.abort()
    else:
        route.continue_()


def finalize_resource_blocking(state: _ResourceBlockingState) -> None:
    """Log a one-line summary of resource blocking counts."""

    total = sum(state.counts.values())
    if total <= 0:
        return
    summary = ", ".join(f"{k}={state.counts[k]}" for k in sorted(state.counts))
    logger.debug("Resource blocking summary (%s)", summary)


def _launch_browser(playwright: Playwright, *, headless: bool) -> Browser:
    try:
        return playwright.chromium.launch(headless=headless)
    except Exception as exc:
        raise DependencyError(
            "Playwright browser launch failed. Ensure browsers are installed."
        ) from exc


def new_context(browser: Browser, *, user_agent: str = DEFAULT_UA) -> BrowserContext:
    """Create a new browser context configured for crawling."""

    try:
        return browser.new_context(
            user_agent=user_agent,
            locale="en-US",
            java_script_enabled=True,
            extra_http_headers={"Accept-Language": "en,en-US;q=0.9"},
        )
    except Exception as exc:
        raise DependencyError("Playwright context creation failed.") from exc


def new_page(context: BrowserContext, *, timeout: float) -> Page:
    """Create a page with default navigation timeout (seconds)."""

    page = context.new_page()
    page.set_default_navigation_timeout(timeout * 1000)
    return page


def configure_resource_blocking(
    context: BrowserContext,
    *,
    enabled: bool,
    blocked_resource_types: frozenset[str] = _DEFAULT_BLOCKED_RESOURCE_TYPES,
) -> _ResourceBlockingState | None:
    """Enable optional resource blocking to speed up crawling.

    When enabled, Playwright aborts requests for `blocked_resource_types` and the
    counts are recorded for debugging.
    """

    if not enabled:
        logger.debug("Resource blocking disabled")
        return None

    route_method = getattr(context, "route", None)
    if not callable(route_method):
        logger.debug("Resource blocking unavailable (context has no route())")
        return None

    state = _ResourceBlockingState(
        blocked_resource_types=blocked_resource_types,
        counts=dict.fromkeys(blocked_resource_types, 0),
    )

    route_method(_ANY_URL_PATTERN, partial(_resource_blocking_handle, state))
    logger.debug(
        "Resource blocking enabled (types=%s)",
        ", ".join(sorted(blocked_resource_types)),
    )
    return state


def goto(page: Page, url: str, timeout: float) -> Response | None:
    """Navigate to `url` and wait for DOMContentLoaded."""

    return page.goto(url, wait_until="domcontentloaded", timeout=timeout * 1000)


def content_type_from_response(response: Response | None) -> str | None:
    """Extract the Content-Type header from a Playwright response."""

    headers = response.headers if response else {}
    if isinstance(headers, dict):
        return headers.get("content-type")
    return None


def maybe_follow_meta_refresh(
    page: Page,
    timeout: float,
    response: Response | None,
) -> Response | None:
    """Follow a simple HTML meta refresh redirect when present."""

    try:
        meta: Locator = page.locator('meta[http-equiv="refresh" i]')
        if meta.count() > 0:
            content_attr = meta.first.get_attribute("content") or ""

            match = re.search(r"url\s*=\s*([^;]+)", content_attr, re.I)
            if match:
                target = match.group(1).strip().strip('"').strip("'")
                target_abs = urljoin(page.url, target)
                response = goto(page, target_abs, timeout)
    except Exception:
        pass
    return response
