import re

_STRONG_PRIVACY_KEYWORDS_REGEX = re.compile(
    r"\bprivacy policy\b|\bprivacy notice\b|\bprivacy statement\b|\bdata protection officer\b|\bdpo\b",
    re.I,
)
_WEAK_PRIVACY_KEYWORDS_REGEX = re.compile(
    r"\bprivacy\b|\bdata protection\b|\bgdpr\b", re.I
)
_COOKIE_NEGATIVE_KEYWORDS_REGEX = re.compile(
    r"\bcookie settings\b|\bcookie preferences\b|\bmanage cookies\b|\bconsent\b|\bvendor(s)?\b|\biab\b",
    re.I,
)
_SETTINGS_NEGATIVE_KEYWORDS_REGEX = re.compile(
    r"\bprivacy settings\b|\bprivacy preferences\b|\baccount\b|\bprofile\b|\blogin\b|\bsign\s?in\b|/settings\b|/account\b",
    re.I,
)
_DELETION_KEYWORDS_REGEX = re.compile(
    r"\berasure\b|\bdelete\b|\bdeletion\b|\bcancel(lation)?\b|\bart\.?\s*17\b|\bright to erasure\b",
    re.I,
)
_EMAIL_ADDRESS_REGEX = re.compile(r"(\b[A-Z0-9_.+-]+@[A-Z0-9-]+\.[A-Z0-9-.]+\b)", re.I)
_PRIVACY_POLICY_PATH_REGEX = re.compile(
    r"/privacy\b|privacy[-_/]policy|privacypolicy|/legal/privacy\b", re.I
)


def score_candidate_page(
    final_url: str | None, title: str, h1: str, body_text: str
) -> int:
    """Score a candidate page for being a privacy policy / notice.

    This is a heuristic score (not a probability). It boosts pages that contain
    strong privacy/legal terms and down-ranks cookie/consent UIs, settings pages,
    and very short content.
    """
    score = 0
    title = title or ""
    h1 = h1 or ""
    body_text = body_text or ""
    final_url = final_url or ""

    head_blob = f"{title}\n{h1}"
    all_blob = f"{head_blob}\n{body_text}"

    if _STRONG_PRIVACY_KEYWORDS_REGEX.search(head_blob):
        score += 25
    elif _STRONG_PRIVACY_KEYWORDS_REGEX.search(body_text):
        score += 15

    if _WEAK_PRIVACY_KEYWORDS_REGEX.search(head_blob):
        score += 8
    elif _WEAK_PRIVACY_KEYWORDS_REGEX.search(body_text):
        score += 4

    if _PRIVACY_POLICY_PATH_REGEX.search(final_url):
        score += 6

    if _DELETION_KEYWORDS_REGEX.search(body_text):
        score += 4

    if _EMAIL_ADDRESS_REGEX.search(body_text):
        score += 1

    if _COOKIE_NEGATIVE_KEYWORDS_REGEX.search(all_blob):
        score -= 12

    if _SETTINGS_NEGATIVE_KEYWORDS_REGEX.search(all_blob):
        score -= 10

    if len(body_text.strip()) < 400:
        score -= 3

    return score
