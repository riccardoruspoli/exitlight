import json

from exitlight.core.models import (
    BatchOutputResult,
    CandidateRecord,
    EmailRecord,
    OutputResult,
)


def serialize_output_json(result: OutputResult) -> str:
    """Serialize a single-URL `OutputResult` to JSON."""
    return json.dumps(_output_result_to_payload(result), ensure_ascii=False, indent=2)


def serialize_output_plain(result: OutputResult) -> str:
    """Serialize a single-URL `OutputResult` to a plain-text email list."""
    lines = [email.email for email in result.emails] or ["No email addresses"]
    return "\n".join(lines) + "\n"


def serialize_batch_output_json(result: BatchOutputResult) -> str:
    """Serialize a batch `BatchOutputResult` to JSON."""
    payload = {
        "input_file": result.input_file,
        "results": [_output_result_to_payload(r) for r in result.results],
    }
    if result.stats:
        payload["stats"] = result.stats
    return json.dumps(payload, ensure_ascii=False, indent=2)


def serialize_batch_output_plain(result: BatchOutputResult) -> str:
    """Serialize a batch `BatchOutputResult` to plain text."""
    chunks: list[str] = []
    for item in result.results:
        block_lines = [item.input_url]
        block_lines.extend(
            [email.email for email in item.emails] or ["No email addresses"]
        )
        chunks.append("\n".join(block_lines))
    if not chunks:
        return ""
    return "\n\n".join(chunks) + "\n\n"


def _output_result_to_payload(result: OutputResult) -> dict[str, object]:
    """Convert an `OutputResult` into a JSON-serializable payload."""
    payload: dict[str, object] = {
        "input_url": result.input_url,
        "source_url": result.source_url,
        "final_url": result.final_url,
        "candidates": [_candidate_to_dict(c) for c in result.candidates],
        "emails": [_email_to_dict(e) for e in result.emails],
    }
    if result.stats:
        payload["stats"] = result.stats
    return payload


def _candidate_to_dict(candidate: CandidateRecord) -> dict[str, object]:
    candidate_payload: dict[str, object] = {
        "url": candidate.url,
        "source": candidate.source,
        "score": candidate.score,
        "emails": list(candidate.emails),
    }
    return candidate_payload


def _email_to_dict(email: EmailRecord) -> dict[str, object]:
    return {
        "email": email.email,
        "candidate_urls": list(email.candidate_urls),
    }
