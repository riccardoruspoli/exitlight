import math
from urllib.robotparser import RobotFileParser

from exitlight.crawler.api import visit_privacy_candidates
from exitlight.crawler.models import CandidatePage, CrawlOptions, Link


def test_crawl_sets_sources_and_visited_pages(monkeypatch, browser_manager) -> None:
    def fake_visit_and_extract_links(
        _source_url: str,
        timeout: float,
        *,
        browser: object,
        block_resources: bool,
        user_agent: str,
    ) -> tuple[str, list[Link]]:
        assert math.isclose(timeout, 1.0)
        assert _source_url == "https://example.com"
        assert not block_resources
        assert isinstance(user_agent, str)
        return "https://example.com", [
            Link(
                text="Privacy Policy",
                href="https://example.com/privacy",
                rel="privacy-policy",
            ),
            Link(text="Legal", href="https://example.com/legal", rel=""),
        ]

    def fake_visit_candidate_pages(
        urls: list[str],
        timeout: float,
        *,
        browser: object,
        block_resources: bool,
        delay: float,
        user_agent: str,
    ) -> list[CandidatePage]:
        assert urls == ["https://example.com/privacy"]
        assert math.isclose(timeout, 1.0)
        assert not block_resources
        assert math.isclose(delay, 0.0)
        assert isinstance(user_agent, str)
        return [
            CandidatePage(
                input_url="https://example.com/privacy",
                final_url="https://example.com/privacy",
                status=200,
            )
        ]

    monkeypatch.setattr(
        "exitlight.crawler.api.visit_and_extract_links",
        fake_visit_and_extract_links,
    )
    monkeypatch.setattr(
        "exitlight.crawler.api.visit_candidate_pages",
        fake_visit_candidate_pages,
    )

    result = visit_privacy_candidates(
        "example.com",
        CrawlOptions(
            max_candidates=10,
            timeout=1.0,
            block_resources=False,
            delay=0.0,
            ignore_robots=True,
        ),
        browser_manager=browser_manager,
    )

    assert result.selection_mode == "rel:privacy-policy"
    assert result.final_url == "https://example.com"
    assert result.input_url == "example.com"
    assert result.source_url == "https://example.com"
    assert result.candidates[0].source == "Privacy Policy"
    assert len(result.visited_pages) == 2
    assert result.visited_pages[0].input_url == "https://example.com"
    assert result.visited_pages[1].input_url == "https://example.com/privacy"


def test_crawl_handles_source_visit_failure(monkeypatch, browser_manager) -> None:
    def fake_visit_and_extract_links(
        _source_url: str,
        timeout: float,
        *,
        browser: object,
        block_resources: bool,
        user_agent: str,
    ):
        assert math.isclose(timeout, 2.0)
        assert _source_url == "https://example.com"
        assert block_resources
        assert isinstance(user_agent, str)
        return None

    monkeypatch.setattr(
        "exitlight.crawler.api.visit_and_extract_links",
        fake_visit_and_extract_links,
    )

    result = visit_privacy_candidates(
        "example.com",
        CrawlOptions(timeout=2.0, ignore_robots=True),
        browser_manager=browser_manager,
    )
    assert result.final_url is None
    assert result.candidates == []
    assert result.visited_pages == []


def test_crawl_ignore_robots_skips_checks(monkeypatch, browser_manager) -> None:
    def fake_can_fetch(*_args, **_kwargs):
        raise AssertionError("robots.can_fetch should not be called")

    monkeypatch.setattr("exitlight.crawler.api.robots.can_fetch", fake_can_fetch)
    monkeypatch.setattr(
        "exitlight.crawler.api.visit_and_extract_links",
        lambda _source_url, timeout, *, browser, block_resources, user_agent: (
            "https://example.com",
            [],
        ),
    )

    result = visit_privacy_candidates(
        "example.com",
        CrawlOptions(timeout=1.0, ignore_robots=True),
        browser_manager=browser_manager,
    )

    assert result.final_url == "https://example.com"


def test_robots_disallow_all_blocks_source(
    monkeypatch, browser_manager, robots_cache
) -> None:
    def fake_fetch(
        _robots_url: str, _timeout: float, *, user_agent: str
    ) -> RobotFileParser:
        parser = RobotFileParser()
        parser.parse(["User-agent: *", "Disallow: /"])
        return parser

    monkeypatch.setattr("exitlight.crawler.robots._fetch_robots", fake_fetch)
    monkeypatch.setattr(
        "exitlight.crawler.api.visit_and_extract_links",
        lambda *_args, **_kwargs: ().throw(AssertionError("should not fetch")),
    )
    result = visit_privacy_candidates(
        "example.com",
        CrawlOptions(timeout=1.0),
        browser_manager=browser_manager,
    )
    assert result.final_url is None
    assert result.candidates == []


def test_robots_blocks_specific_candidate_filters(
    monkeypatch, browser_manager, robots_cache
) -> None:
    def fake_fetch(
        _robots_url: str, _timeout: float, *, user_agent: str
    ) -> RobotFileParser:
        parser = RobotFileParser()
        parser.parse(["User-agent: *", "Disallow: /legal"])
        return parser

    def fake_visit_and_extract_links(
        _source_url: str,
        timeout: float,
        *,
        browser: object,
        block_resources: bool,
        user_agent: str,
    ) -> tuple[str, list[Link]]:
        return "https://example.com", [
            Link(text="", href="https://example.com/privacy", rel=""),
            Link(text="", href="https://example.com/legal", rel=""),
        ]

    def fake_visit_candidate_pages(
        urls: list[str],
        timeout: float,
        *,
        browser: object,
        block_resources: bool,
        delay: float,
        user_agent: str,
    ) -> list[CandidatePage]:
        assert urls == ["https://example.com/privacy"]
        assert isinstance(user_agent, str)
        return [
            CandidatePage(
                input_url="https://example.com/privacy",
                final_url="https://example.com/privacy",
                status=200,
            )
        ]

    monkeypatch.setattr("exitlight.crawler.robots._fetch_robots", fake_fetch)
    monkeypatch.setattr(
        "exitlight.crawler.api.visit_and_extract_links",
        fake_visit_and_extract_links,
    )
    monkeypatch.setattr(
        "exitlight.crawler.api.visit_candidate_pages",
        fake_visit_candidate_pages,
    )

    result = visit_privacy_candidates(
        "example.com",
        CrawlOptions(timeout=1.0),
        browser_manager=browser_manager,
    )

    assert result.candidates[0].input_url == "https://example.com/privacy"
