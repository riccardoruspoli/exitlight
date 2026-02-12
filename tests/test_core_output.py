import json

from exitlight.core.models import (
    BatchOutputResult,
    CandidateRecord,
    EmailRecord,
    OutputResult,
)
from exitlight.core.output import (
    serialize_batch_output_plain,
    serialize_output_json,
    serialize_output_plain,
)


def test_serialize_output_json_includes_stats() -> None:
    result = OutputResult(
        input_url="example.com",
        source_url="https://example.com",
        final_url="https://example.com",
        candidates=[
            CandidateRecord(
                url="https://example.com/privacy",
                source="Privacy Policy",
                score=10,
                emails=["privacy@example.com"],
            )
        ],
        emails=[
            EmailRecord(
                email="privacy@example.com",
                candidate_urls=["https://example.com/privacy"],
            )
        ],
        stats={"candidate_count": 1},
    )
    payload = json.loads(serialize_output_json(result))
    assert payload["input_url"] == "example.com"
    assert payload["source_url"] == "https://example.com"
    assert payload["final_url"] == "https://example.com"
    assert payload["stats"]["candidate_count"] == 1
    assert payload["candidates"][0]["emails"] == ["privacy@example.com"]


def test_serialize_output_plain_outputs_emails_one_per_line() -> None:
    result = OutputResult(
        input_url="example.com",
        source_url="https://example.com",
        final_url="https://example.com",
        candidates=[],
        emails=[
            EmailRecord(
                email="a@example.com", candidate_urls=["https://example.com/privacy"]
            ),
            EmailRecord(
                email="b@example.com", candidate_urls=["https://example.com/privacy"]
            ),
        ],
        stats={},
    )
    assert serialize_output_plain(result) == "a@example.com\nb@example.com\n"


def test_serialize_output_plain_outputs_dash_when_no_emails() -> None:
    result = OutputResult(
        input_url="example.com",
        source_url="https://example.com",
        final_url=None,
        candidates=[],
        emails=[],
        stats=None,
    )
    assert serialize_output_plain(result) == "No email addresses\n"


def test_serialize_batch_output_plain_prints_blocks_per_input_url() -> None:
    batch = BatchOutputResult(
        input_file="urls.txt",
        results=[
            OutputResult(
                input_url="example.com",
                source_url="https://example.com",
                final_url="https://example.com",
                candidates=[],
                emails=[
                    EmailRecord(
                        email="privacy@example.com",
                        candidate_urls=["https://example.com/privacy"],
                    )
                ],
                stats=None,
            ),
            OutputResult(
                input_url="noemail.com",
                source_url="https://noemail.com",
                final_url="https://noemail.com",
                candidates=[],
                emails=[],
                stats=None,
            ),
        ],
        stats=None,
    )
    assert (
        serialize_batch_output_plain(batch)
        == "example.com\nprivacy@example.com\n\nnoemail.com\nNo email addresses\n\n"
    )
