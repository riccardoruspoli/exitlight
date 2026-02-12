from exitlight.core.extract import extract_emails_from_mailto, extract_emails_from_text


def test_extract_emails_from_text_handles_obfuscation() -> None:
    text = "Contact support [at] example [dot] com or DPO@example.org"
    emails = extract_emails_from_text(text)
    assert emails == {"support@example.com", "dpo@example.org"}


def test_extract_emails_from_mailto_filters_non_mailto() -> None:
    assert extract_emails_from_mailto("https://example.com") == set()
    assert extract_emails_from_mailto("") == set()


def test_extract_emails_from_mailto_parses_multiple() -> None:
    emails = extract_emails_from_mailto("mailto:privacy@example.com;help@example.org")
    assert emails == {"privacy@example.com", "help@example.org"}
