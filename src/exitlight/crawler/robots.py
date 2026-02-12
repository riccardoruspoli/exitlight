from __future__ import annotations

import logging
import re
from urllib.error import HTTPError
from urllib.parse import urlparse
from urllib.request import Request, urlopen
from urllib.robotparser import RobotFileParser

from exitlight.crawler.browser import DEFAULT_UA

logger = logging.getLogger(__name__)

_ROBOTS_PATH = "/robots.txt"
_ROBOTS_CACHE: dict[tuple[str, str], RobotFileParser | None] = {}

_DIRECTIVE_RE = re.compile(
    r"^\s*(?P<key>user-agent|disallow|allow|crawl-delay|sitemap|host)\s*:(?P<rest>.*)$",
    re.I,
)
_CANONICAL_KEYS = {
    "user-agent": "User-agent",
    "disallow": "Disallow",
    "allow": "Allow",
    "crawl-delay": "Crawl-delay",
    "sitemap": "Sitemap",
    "host": "Host",
}


def _build_robots_url(url: str) -> str | None:
    parsed = urlparse(url)
    if not parsed.scheme or not parsed.netloc:
        return None
    return f"{parsed.scheme}://{parsed.netloc}{_ROBOTS_PATH}"


def _normalize_robots_lines(lines: list[str]) -> list[str]:
    """Normalize robots.txt lines for `RobotFileParser`.

    `RobotFileParser` is fairly strict about directive formatting. This:
    - drops blank lines
    - preserves comments and unknown lines as-is
    - canonicalizes known directive keys (case/spacing)
    - drops known directives with empty values (except User-agent)
    """
    normalized: list[str] = []
    for line in lines:
        raw = line.rstrip("\r\n")
        stripped = raw.lstrip()
        if not stripped:
            continue
        if stripped.startswith("#"):
            normalized.append(raw)
            continue

        match = _DIRECTIVE_RE.match(raw)
        if not match:
            normalized.append(raw)
            continue

        key_raw = (match.group("key") or "").casefold()
        canonical = _CANONICAL_KEYS.get(key_raw, match.group("key") or "")
        rest = match.group("rest") or ""
        value = rest.strip()
        if not value:
            if key_raw in {"allow", "disallow", "crawl-delay", "sitemap", "host"}:
                continue
            normalized.append(f"{canonical}:")
            continue

        normalized.append(f"{canonical}: {value}")
    return normalized


def _parse_robots_content(robots_url: str, content: str) -> RobotFileParser:
    parser = RobotFileParser()
    parser.set_url(robots_url)
    parser.parse(_normalize_robots_lines(content.splitlines()))
    return parser


def _disallow_all_parser(robots_url: str) -> RobotFileParser:
    parser = RobotFileParser()
    parser.set_url(robots_url)
    parser.parse(["User-agent: *", "Disallow: /"])
    return parser


def _fetch_robots(
    robots_url: str, timeout: float, *, user_agent: str
) -> RobotFileParser | None:
    try:
        request = Request(robots_url, headers={"User-Agent": user_agent})
        with urlopen(request, timeout=timeout) as response:
            content = response.read().decode("utf-8", errors="replace")
            return _parse_robots_content(robots_url, content)
    except HTTPError as exc:
        if exc.code in {401, 403}:
            logger.debug(
                "Robots fetch denied for %s (status=%s, ua=%s); denying by default",
                robots_url,
                exc.code,
                user_agent,
            )
            return _disallow_all_parser(robots_url)
        logger.debug(
            "Robots fetch failed for %s (status=%s): %s", robots_url, exc.code, exc
        )
        return None
    except Exception as exc:
        logger.debug("Robots fetch failed for %s: %s", robots_url, exc)
        return None


def _get_robots_parser(
    url: str, *, timeout: float, user_agent: str
) -> RobotFileParser | None:
    """Fetch and cache the robots.txt parser for `url` and `user_agent`."""

    robots_url = _build_robots_url(url)
    if not robots_url:
        logger.debug("Robots URL unavailable for %s", url)
        return None
    # Cache includes user agent since rules can differ between crawlers.
    cache_key = (robots_url, user_agent)
    if cache_key in _ROBOTS_CACHE:
        return _ROBOTS_CACHE[cache_key]
    parser = _fetch_robots(robots_url, timeout, user_agent=user_agent)
    _ROBOTS_CACHE[cache_key] = parser
    if parser is None:
        logger.debug(
            "Robots unavailable for %s (ua=%s); allowing by default",
            robots_url,
            user_agent,
        )
    return parser


def can_fetch(url: str, *, timeout: float, user_agent: str = DEFAULT_UA) -> bool:
    """Return whether `url` is allowed by robots.txt for `user_agent`.

    Results are cached per (robots_url, user_agent). If robots.txt cannot be
    fetched, this allows by default. If fetching is denied with HTTP 401/403, it
    denies by default.
    """
    parser = _get_robots_parser(url, timeout=timeout, user_agent=user_agent)
    if parser is None:
        return True
    return parser.can_fetch(user_agent, url)
