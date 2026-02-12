from exitlight.core.models import CandidateRecord, EmailRecord, OutputResult


def test_candidate_record_mutable_defaults_are_isolated() -> None:
    record_a = CandidateRecord(
        url="https://example.com/privacy", source="Privacy", score=10
    )
    record_b = CandidateRecord(
        url="https://example.com/privacy", source="Privacy", score=10
    )
    assert record_a.emails == []
    assert record_b.emails == []
    assert record_a.emails is not record_b.emails
    record_a.emails.append("a@example.com")
    assert record_b.emails == []


def test_email_record_mutable_defaults_are_isolated() -> None:
    record_a = EmailRecord(email="privacy@example.com")
    record_b = EmailRecord(email="privacy@example.com")
    assert record_a.candidate_urls == []
    assert record_b.candidate_urls == []
    assert record_a.candidate_urls is not record_b.candidate_urls
    record_a.candidate_urls.append("https://example.com/privacy")
    assert record_b.candidate_urls == []


def test_output_result_mutable_defaults_are_isolated() -> None:
    result_a = OutputResult(
        input_url="example.com",
        source_url="https://example.com",
        final_url=None,
        candidates=[],
        emails=[],
    )
    result_b = OutputResult(
        input_url="example.com",
        source_url="https://example.com",
        final_url=None,
        candidates=[],
        emails=[],
    )
    assert result_a.stats == {}
    assert result_b.stats == {}
    assert result_a.stats is not result_b.stats
    result_a.stats["touched"] = True
    assert "touched" not in result_b.stats
