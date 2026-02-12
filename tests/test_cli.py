from __future__ import annotations

import math
from pathlib import Path

import pytest

from exitlight import cli


@pytest.mark.parametrize(
    ("target_kind", "fmt", "func_attr", "key"),
    [
        ("file", None, "generate_batch_report_json", "path"),
        ("file", "plain", "generate_batch_report_plain", "path"),
        ("url", None, "generate_url_report_json", "url"),
        ("url", "plain", "generate_url_report_plain", "url"),
    ],
)
def test_cli_selects_mode_and_format(
    tmp_path, monkeypatch, cli_call_recorder, target_kind, fmt, func_attr, key
) -> None:
    called, make = cli_call_recorder
    if target_kind == "file":
        input_file = tmp_path / "urls.txt"
        input_file.write_text("example.com\n", encoding="utf-8")
        target = str(input_file)
    else:
        target = "example.com"

    return_value = ("No email addresses", 0) if fmt == "plain" else ("{}", 0)
    monkeypatch.setattr(cli, func_attr, make(return_value, key=key))
    monkeypatch.setattr(cli, "_write_output", lambda _content, _output_path: None)

    args = [target, "--max-candidates", "5", "--timeout", "1"]
    if fmt:
        args.extend(["--format", fmt])

    exit_code = cli.main(args)
    assert exit_code == 0
    assert called[key] == target
    assert called["max_candidates"] == 5
    assert math.isclose(called["timeout"], 1.0)
    assert called["block_resources"]
    assert math.isclose(called["delay"], 1.0)
    assert not called["ignore_robots"]
    assert isinstance(called["user_agent"], str)


@pytest.mark.parametrize(
    ("args", "expected_key", "expected_value"),
    [
        (["--no-resources-block"], "block_resources", False),
        (["--delay", "0.25"], "delay", 0.25),
        (["--ignore-robots"], "ignore_robots", True),
        (["--user-agent", "MyUA/1.0"], "user_agent", "MyUA/1.0"),
    ],
)
def test_cli_passes_flags(
    monkeypatch, cli_call_recorder, args, expected_key, expected_value
) -> None:
    called, make = cli_call_recorder
    monkeypatch.setattr(cli, "generate_url_report_json", make(("{}", 0), key="url"))
    monkeypatch.setattr(cli, "_write_output", lambda _content, _output_path: None)

    exit_code = cli.main(["example.com", *args])
    assert exit_code == 0
    assert called["url"] == "example.com"
    if isinstance(expected_value, float):
        assert math.isclose(float(called[expected_key]), expected_value)
    else:
        assert called[expected_key] == expected_value


def test_cli_does_not_treat_directory_as_batch_file(
    tmp_path, monkeypatch, cli_call_recorder
) -> None:
    called, make = cli_call_recorder
    monkeypatch.setattr(cli, "generate_url_report_json", make(("{}", 0), key="url"))
    monkeypatch.setattr(cli, "_write_output", lambda _content, _output_path: None)

    exit_code = cli.main([str(Path(tmp_path))])
    assert exit_code == 0
    assert called["url"] == str(Path(tmp_path))
