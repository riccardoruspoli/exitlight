from __future__ import annotations

import pytest

from exitlight.common.errors import UsageError
from exitlight.crawler.models import Link
from exitlight.crawler.scoring import score_candidate_page
from exitlight.crawler.visitor import (
    normalize_source_url,
    visit_and_extract_links,
    visit_candidate_pages,
)


def test_visit_candidate_pages_scores_and_skips(
    dummy_browser_factory, test_user_agent
) -> None:
    body_text = "Privacy policy. Contact dpo@example.com. " + ("x" * 500)
    data_by_url = {
        "https://example.com/privacy": {
            "status": 200,
            "final_url": "https://example.com/privacy",
            "headers": {"content-type": "text/html"},
            "title": "Privacy Policy",
            "h1": "Privacy Policy",
            "body_text": body_text,
            "iframe_count": 0,
            "mailtos": ["mailto:help@example.org"],
        },
        "https://example.com/privacy.pdf": {
            "status": 200,
            "final_url": "https://example.com/privacy.pdf",
            "headers": {"content-type": "application/pdf"},
            "title": "Privacy Policy",
            "h1": "Privacy Policy",
            "body_text": "Privacy policy",
            "iframe_count": 0,
            "mailtos": ["mailto:privacy@example.com"],
        },
        "https://example.com/iframe": {
            "status": 200,
            "final_url": "https://example.com/iframe",
            "headers": {"content-type": "text/html"},
            "title": "Privacy Policy",
            "h1": "Privacy Policy",
            "body_text": "Read more",
            "iframe_count": 1,
            "mailtos": ["mailto:privacy@example.com"],
        },
    }

    results = visit_candidate_pages(
        [
            "https://example.com/privacy",
            "https://example.com/privacy.pdf",
            "https://example.com/iframe",
        ],
        timeout=1,
        browser=dummy_browser_factory(data_by_url),
        block_resources=True,
        delay=0.0,
        user_agent=test_user_agent,
    )

    expected_score = score_candidate_page(
        "https://example.com/privacy",
        "Privacy Policy",
        "Privacy Policy",
        body_text,
    )
    assert results[0].score == expected_score
    assert results[0].mailto_hrefs == ["mailto:help@example.org"]

    assert results[1].skipped_reason == "non_html_content_type"
    assert results[1].score == 0
    assert results[1].mailto_hrefs == []

    assert results[2].skipped_reason == "iframe_wrapper"
    assert results[2].score == 0
    assert results[2].mailto_hrefs == []


def test_visit_candidate_pages_skips_duplicate_final_url(
    dummy_browser_factory, test_user_agent
) -> None:
    body_text = "Privacy policy. Contact dpo@example.com. " + ("x" * 500)
    data_by_url = {
        "https://example.com/privacy": {
            "status": 200,
            "final_url": "https://example.com/privacy",
            "headers": {"content-type": "text/html"},
            "title": "Privacy Policy",
            "h1": "Privacy Policy",
            "body_text": body_text,
            "iframe_count": 0,
            "mailtos": ["mailto:help@example.org"],
        },
        "https://example.com/privacy-alias": {
            "status": 200,
            "final_url": "https://example.com/privacy",
            "headers": {"content-type": "text/html"},
            "title": "Privacy Policy (alias)",
            "h1": "Privacy Policy",
            "body_text": "Other content",
            "iframe_count": 0,
            "mailtos": ["mailto:alias@example.org"],
        },
    }

    results = visit_candidate_pages(
        [
            "https://example.com/privacy",
            "https://example.com/privacy-alias",
        ],
        timeout=1,
        browser=dummy_browser_factory(data_by_url),
        block_resources=True,
        delay=0.0,
        user_agent=test_user_agent,
    )

    assert len(results) == 1

    expected_score = score_candidate_page(
        "https://example.com/privacy",
        "Privacy Policy",
        "Privacy Policy",
        body_text,
    )
    assert results[0].final_url == "https://example.com/privacy"
    assert results[0].score == expected_score
    assert results[0].mailto_hrefs == ["mailto:help@example.org"]


def test_visit_candidate_pages_sleeps_between_candidates(
    monkeypatch, dummy_browser_factory, test_user_agent
) -> None:
    data_by_url = {
        "https://example.com/a": {
            "status": 200,
            "final_url": "https://example.com/a",
            "headers": {"content-type": "text/html"},
            "title": "Privacy Policy",
            "h1": "Privacy Policy",
            "body_text": "Contact a@example.com " + ("x" * 500),
            "iframe_count": 0,
            "mailtos": [],
        },
        "https://example.com/b": {
            "status": 200,
            "final_url": "https://example.com/b",
            "headers": {"content-type": "text/html"},
            "title": "Privacy Policy",
            "h1": "Privacy Policy",
            "body_text": "Contact b@example.com " + ("x" * 500),
            "iframe_count": 0,
            "mailtos": [],
        },
    }

    sleeps: list[float] = []

    def fake_sleep(value: float) -> None:
        sleeps.append(value)

    monkeypatch.setattr("exitlight.crawler.visitor.time.sleep", fake_sleep)

    _results = visit_candidate_pages(
        ["https://example.com/a", "https://example.com/b"],
        timeout=1,
        browser=dummy_browser_factory(data_by_url),
        block_resources=True,
        delay=0.5,
        user_agent=test_user_agent,
    )

    assert sleeps == [0.5]


def test_visit_and_extract_links_follows_meta_refresh(
    dummy_browser_factory, test_user_agent
) -> None:
    data_by_url = {
        "https://example.com": {
            "status": 200,
            "final_url": "https://example.com",
            "headers": {"content-type": "text/html"},
            "meta_refresh": "0; url=/home",
            "body_text": "Welcome",
            "iframe_count": 0,
        },
        "https://example.com/home": {
            "status": 200,
            "final_url": "https://example.com/home",
            "headers": {"content-type": "text/html"},
            "body_text": "Welcome home",
            "iframe_count": 0,
            "anchors": [
                {
                    "text": "Privacy Policy",
                    "href": "https://example.com/privacy",
                    "rel": "privacy-policy",
                },
                {
                    "text": "Privacy",
                    "href": "https://example.com/privacy",
                    "rel": "",
                },
                {
                    "text": "Legal",
                    "href": "https://example.com/legal",
                    "rel": "",
                },
            ],
        },
    }
    final_url, links = visit_and_extract_links(
        "https://example.com",
        timeout=1,
        browser=dummy_browser_factory(data_by_url),
        block_resources=True,
        user_agent=test_user_agent,
    )
    assert final_url == "https://example.com/home"
    assert [link.href for link in links] == [
        "https://example.com/privacy",
        "https://example.com/legal",
    ]
    assert links[0] == Link(
        text="Privacy Policy",
        href="https://example.com/privacy",
        rel="privacy-policy",
    )


def test_visit_and_extract_links_skips_non_html(
    dummy_browser_factory, test_user_agent
) -> None:
    data_by_url = {
        "https://example.com/privacy.pdf": {
            "status": 200,
            "final_url": "https://example.com/privacy.pdf",
            "headers": {"content-type": "application/pdf"},
            "body_text": "",
            "iframe_count": 0,
        }
    }
    final_url, links = visit_and_extract_links(
        "https://example.com/privacy.pdf",
        timeout=1,
        browser=dummy_browser_factory(data_by_url),
        block_resources=True,
        user_agent=test_user_agent,
    )
    assert final_url == "https://example.com/privacy.pdf"
    assert links == []


def test_visit_and_extract_links_skips_iframe_wrapper(
    dummy_browser_factory, test_user_agent
) -> None:
    data_by_url = {
        "https://example.com": {
            "status": 200,
            "final_url": "https://example.com",
            "headers": {"content-type": "text/html"},
            "body_text": "Read more",
            "iframe_count": 1,
        }
    }
    final_url, links = visit_and_extract_links(
        "https://example.com",
        timeout=1,
        browser=dummy_browser_factory(data_by_url),
        block_resources=True,
        user_agent=test_user_agent,
    )
    assert final_url == "https://example.com"
    assert links == []


def test_normalize_source_url_adds_https() -> None:
    assert normalize_source_url("example.com/path") == "https://example.com/path"


def test_normalize_source_url_allows_full_url() -> None:
    assert normalize_source_url("http://example.com") == "http://example.com"


def test_normalize_source_url_requires_value() -> None:
    with pytest.raises(UsageError):
        normalize_source_url("   ")
