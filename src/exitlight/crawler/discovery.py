import re
from collections.abc import Sequence

from exitlight.crawler.models import Link, SelectionMode

_REL_PRIVACY_POLICY_REGEX = re.compile(r"(?:^|\s)privacy-policy(?:\s|$)", re.I)
_PRIVACY_WORD_REGEX = re.compile(r"\bprivacy\b", re.I)
_FALLBACK_LINK_KEYWORDS_REGEX = re.compile(r"\bprivacy\b|\blegal\b", re.I)


def _link_search_text(link: Link) -> str:
    return f"{link.text}\n{link.href}"


def text_priority_candidate_indices(
    links: Sequence[Link],
) -> tuple[list[int], SelectionMode] | None:
    """Select candidate indices based on strong privacy text matches.

    Prefers exact "Privacy Policy" anchor text and otherwise falls back to any
    anchor text containing the word "privacy".
    """
    tier1: list[int] = []
    tier2: list[int] = []

    for idx, link in enumerate(links):
        text = (link.text or "").strip()
        if not text:
            continue
        normalized = re.sub(r"\s+", " ", text).strip()
        if normalized.casefold() == "privacy policy":
            tier1.append(idx)
        elif _PRIVACY_WORD_REGEX.search(normalized):
            tier2.append(idx)

    if tier1:
        return tier1, "text:privacy-policy"
    if tier2:
        return tier2, "text:privacy"
    return None


def keyword_candidate_indices(links: Sequence[Link]) -> list[int]:
    """Select candidate indices using a broad keyword fallback."""

    candidate_indices: list[int] = []
    for idx, link in enumerate(links):
        if _FALLBACK_LINK_KEYWORDS_REGEX.search(_link_search_text(link)):
            candidate_indices.append(idx)
    return candidate_indices


def rel_privacy_candidate_indices(links: Sequence[Link]) -> list[int] | None:
    """Select candidate indices by matching `rel=privacy-policy` hints."""

    candidate_indices: list[int] = []
    for idx, link in enumerate(links):
        if not isinstance(link.rel, str) or not link.rel.strip():
            continue
        if _REL_PRIVACY_POLICY_REGEX.search(link.rel):
            candidate_indices.append(idx)
    return candidate_indices or None
