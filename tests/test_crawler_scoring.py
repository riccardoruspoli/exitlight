from exitlight.crawler.scoring import score_candidate_page


def test_score_candidate_page_positive_signals() -> None:
    body_text = "Privacy policy. Contact dpo@example.com. Delete my data. " + (
        "x" * 500
    )
    score = score_candidate_page(
        "https://example.com/privacy",
        "Privacy Policy",
        "Privacy Policy",
        body_text,
    )
    assert score == 44
