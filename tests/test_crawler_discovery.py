from exitlight.crawler.discovery import (
    _link_search_text,
    keyword_candidate_indices,
    rel_privacy_candidate_indices,
    text_priority_candidate_indices,
)
from exitlight.crawler.models import Link


def test_link_search_text_includes_text_and_href() -> None:
    link = Link(text="Privacy Policy", href="https://example.com/privacy")
    assert _link_search_text(link) == "Privacy Policy\nhttps://example.com/privacy"


def test_text_priority_candidates() -> None:
    links = [
        Link(text="Home", href="https://example.com"),
        Link(text="Privacy Policy", href="https://example.com/privacy"),
        Link(text="Privacy", href="https://example.com/privacy-short"),
    ]

    selection = text_priority_candidate_indices(links)
    assert selection == ([1], "text:privacy-policy")

    links_no_tier1 = [Link(text="Privacy", href="https://example.com/privacy")]
    selection = text_priority_candidate_indices(links_no_tier1)
    assert selection == ([0], "text:privacy")


def test_simple_candidate_indices() -> None:
    links = [
        Link(text="Terms", href="https://example.com/terms"),
        Link(text="Legal", href="https://example.com/legal"),
        Link(text="", href="https://example.com/privacy"),
    ]
    assert keyword_candidate_indices(links) == [1, 2]


def test_rel_privacy_candidate_indices() -> None:
    links = [
        Link(text="Policy", href="https://example.com/privacy", rel="privacy-policy"),
        Link(text="Legal", href="https://example.com/legal", rel=""),
    ]
    assert rel_privacy_candidate_indices(links) == [0]

    no_rel_links = [Link(text="Policy", href="https://example.com/privacy", rel="")]
    assert rel_privacy_candidate_indices(no_rel_links) is None
