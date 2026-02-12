from __future__ import annotations

from urllib.error import HTTPError
from urllib.robotparser import RobotFileParser

from exitlight.crawler import robots
from exitlight.crawler.browser import DEFAULT_UA


def test_can_fetch_allows_when_robots_unavailable(monkeypatch, robots_cache) -> None:
    def fake_fetch(
        _robots_url: str, _timeout: float, *, user_agent: str
    ) -> RobotFileParser | None:
        return None

    monkeypatch.setattr(robots, "_fetch_robots", fake_fetch)

    assert robots.can_fetch("https://example.com/path", timeout=1.0)


def test_can_fetch_uses_cache(monkeypatch, robots_cache) -> None:
    calls: list[str] = []

    def fake_fetch(
        robots_url: str, _timeout: float, *, user_agent: str
    ) -> RobotFileParser | None:
        calls.append(f"{robots_url}|{user_agent}")
        parser = RobotFileParser()
        parser.set_url(robots_url)
        parser.parse(["User-agent: *", "Disallow: /private"])
        return parser

    monkeypatch.setattr(robots, "_fetch_robots", fake_fetch)

    assert not robots.can_fetch("https://example.com/private", timeout=1.0)
    assert robots.can_fetch("https://example.com/public", timeout=1.0)
    assert len(calls) == 1


def test_parse_robots_content_handles_missing_space_after_disallow() -> None:
    content = """User-Agent: *
Disallow:

Disallow:/privacy-policy
Disallow:/privacy-data-subjects
Sitemap: https://example.com/sitemap.xml
"""
    parser = robots._parse_robots_content("https://example.com/robots.txt", content)
    assert not parser.can_fetch(DEFAULT_UA, "https://example.com/privacy-policy")
    assert parser.can_fetch(DEFAULT_UA, "https://example.com/public")


def test_can_fetch_denies_when_robots_forbidden(monkeypatch, robots_cache) -> None:
    calls: list[str] = []

    def fake_urlopen(request, timeout: float):
        calls.append(str(getattr(request, "full_url", request)))
        raise HTTPError(
            url=str(getattr(request, "full_url", request)),
            code=403,
            msg="Forbidden",
            hdrs=None,
            fp=None,
        )

    monkeypatch.setattr(robots, "urlopen", fake_urlopen)

    assert not robots.can_fetch(
        "https://example.com/path", timeout=1.0, user_agent="BlockedUA/1.0"
    )
    assert not robots.can_fetch(
        "https://example.com/other", timeout=1.0, user_agent="BlockedUA/1.0"
    )
    assert len(calls) == 1


def test_can_fetch_denies_when_robots_unauthorized(monkeypatch, robots_cache) -> None:
    def fake_urlopen(request, timeout: float):
        raise HTTPError(
            url=str(getattr(request, "full_url", request)),
            code=401,
            msg="Unauthorized",
            hdrs=None,
            fp=None,
        )

    monkeypatch.setattr(robots, "urlopen", fake_urlopen)

    assert not robots.can_fetch(
        "https://example.com/path", timeout=1.0, user_agent="BlockedUA/1.0"
    )


def test_can_fetch_cache_is_user_agent_specific(monkeypatch, robots_cache) -> None:
    calls: list[str] = []

    def fake_fetch(
        robots_url: str, _timeout: float, *, user_agent: str
    ) -> RobotFileParser | None:
        calls.append(f"{robots_url}|{user_agent}")
        parser = RobotFileParser()
        parser.set_url(robots_url)
        parser.parse(["User-agent: *", "Allow: /"])
        return parser

    monkeypatch.setattr(robots, "_fetch_robots", fake_fetch)

    assert robots.can_fetch(
        "https://example.com/public", timeout=1.0, user_agent="UA/1.0"
    )
    assert robots.can_fetch(
        "https://example.com/public", timeout=1.0, user_agent="UA/2.0"
    )
    assert len(calls) == 2


def test_fetch_robots_sets_user_agent_header(urlopen_recorder) -> None:
    calls = urlopen_recorder(body="User-agent: *\nAllow: /")

    parser = robots._fetch_robots(
        "https://example.com/robots.txt",
        timeout=1.0,
        user_agent="AgentX/1.0",
    )

    assert parser is not None
    assert calls
    request = calls[0]
    ua = None
    if hasattr(request, "get_header"):
        ua = request.get_header("User-agent")
    if ua is None and hasattr(request, "headers"):
        ua = request.headers.get("User-Agent") or request.headers.get("User-agent")
    assert ua == "AgentX/1.0"
