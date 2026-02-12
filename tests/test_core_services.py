import json
import math

import pytest

from exitlight.common.errors import UsageError
from exitlight.core.services import (
    generate_batch_report_json,
    generate_url_report_json,
    generate_url_report_plain,
)
from exitlight.crawler.models import CrawlOptions, CrawlResult


def test_services_builds_output_and_dedupes_emails(
    monkeypatch, make_candidate_page, make_crawl_result, test_user_agent
) -> None:
    def fake_crawl_pages(
        _url: str, _options: CrawlOptions, *, browser_manager: object
    ) -> CrawlResult:
        return make_crawl_result(
            candidates=[
                make_candidate_page(
                    input_url="https://example.com/privacy",
                    final_url="https://example.com/privacy",
                    body_text="Contact dpo@example.com",
                    mailto_hrefs=["mailto:privacy@example.com"],
                    score=20,
                    source="Privacy Policy",
                ),
                make_candidate_page(
                    input_url="https://example.com/legal",
                    final_url="https://example.com/legal",
                    body_text="Contact DPO@example.com",
                    mailto_hrefs=[],
                    score=5,
                    source="Legal",
                ),
                make_candidate_page(
                    input_url="https://example.com/skip",
                    final_url="https://example.com/skip",
                    body_text="Contact skip@example.com",
                    mailto_hrefs=[],
                    score=0,
                    skipped_reason="iframe_wrapper",
                    source="Skip",
                ),
            ]
        )

    monkeypatch.setattr(
        "exitlight.core.services.visit_privacy_candidates",
        fake_crawl_pages,
    )

    content, exit_code = generate_url_report_json(
        "example.com",
        max_candidates=10,
        timeout=1.0,
        block_resources=True,
        delay=0.0,
        ignore_robots=False,
        user_agent=test_user_agent,
    )
    output = json.loads(content)
    assert exit_code == 0
    assert output["input_url"] == "example.com"
    assert output["source_url"] == "https://example.com"
    assert output["final_url"] == "https://example.com"
    assert output["stats"]["candidate_count"] == 3
    assert output["stats"]["email_count"] == 2
    assert output["emails"][0]["email"] == "dpo@example.com"
    assert output["emails"][1]["email"] == "privacy@example.com"


def test_services_plain_outputs_emails_only(
    monkeypatch, make_candidate_page, make_crawl_result, test_user_agent
) -> None:
    def fake_crawl_pages(
        _url: str, _options: CrawlOptions, *, browser_manager: object
    ) -> CrawlResult:
        return make_crawl_result(
            candidates=[
                make_candidate_page(
                    input_url="https://example.com/privacy",
                    final_url="https://example.com/privacy",
                    body_text="Contact privacy@example.com and dpo@example.com",
                    mailto_hrefs=[],
                    score=10,
                    source="Privacy Policy",
                )
            ]
        )

    monkeypatch.setattr(
        "exitlight.core.services.visit_privacy_candidates",
        fake_crawl_pages,
    )

    content, exit_code = generate_url_report_plain(
        "example.com",
        max_candidates=10,
        timeout=1.0,
        block_resources=True,
        delay=0.0,
        ignore_robots=False,
        user_agent=test_user_agent,
    )
    assert exit_code == 0
    assert content == "dpo@example.com\nprivacy@example.com\n"


def test_services_passes_block_resources_option(
    monkeypatch, make_crawl_result, test_user_agent
) -> None:
    called: dict[str, object] = {}

    def fake_crawl_pages(
        _url: str, options: CrawlOptions, *, browser_manager: object
    ) -> CrawlResult:
        called["block_resources"] = options.block_resources
        return make_crawl_result(candidates=[])

    monkeypatch.setattr(
        "exitlight.core.services.visit_privacy_candidates",
        fake_crawl_pages,
    )

    _content, exit_code = generate_url_report_json(
        "example.com",
        max_candidates=10,
        timeout=1.0,
        block_resources=False,
        delay=0.0,
        ignore_robots=False,
        user_agent=test_user_agent,
    )
    assert exit_code == 0
    assert not called["block_resources"]


def test_services_batch_sleeps_between_urls(
    monkeypatch, tmp_path, make_crawl_result, test_user_agent
) -> None:
    input_file = tmp_path / "urls.txt"
    input_file.write_text("a.example\nb.example\n", encoding="utf-8")

    sleeps: list[float] = []

    def fake_sleep(value: float) -> None:
        sleeps.append(value)

    def fake_visit(
        _input_url: str, _options: CrawlOptions, *, browser_manager: object
    ) -> CrawlResult:
        return make_crawl_result(candidates=[])

    monkeypatch.setattr("exitlight.core.services.time.sleep", fake_sleep)
    monkeypatch.setattr(
        "exitlight.core.services.visit_privacy_candidates",
        fake_visit,
    )

    _content, exit_code = generate_batch_report_json(
        str(input_file),
        max_candidates=10,
        timeout=1.0,
        block_resources=True,
        delay=0.25,
        ignore_robots=False,
        user_agent=test_user_agent,
    )
    assert exit_code == 0
    assert sleeps == [0.25]


def test_services_crawl_returns_json_and_exit_code(
    monkeypatch, make_candidate_page, make_crawl_result, test_user_agent
) -> None:
    def fake_crawl_pages(
        _url: str, _options: CrawlOptions, *, browser_manager: object
    ) -> CrawlResult:
        return make_crawl_result(
            candidates=[
                make_candidate_page(
                    input_url="https://example.com/privacy",
                    final_url="https://example.com/privacy",
                    body_text="Contact privacy@example.com",
                    mailto_hrefs=[],
                    score=10,
                    source="Privacy Policy",
                )
            ]
        )

    monkeypatch.setattr(
        "exitlight.core.services.visit_privacy_candidates",
        fake_crawl_pages,
    )

    content, exit_code = generate_url_report_json(
        "https://example.com",
        max_candidates=5,
        timeout=1.0,
        block_resources=True,
        delay=0.0,
        ignore_robots=False,
        user_agent=test_user_agent,
    )
    payload = json.loads(content)
    assert exit_code == 0
    assert payload["input_url"] == "example.com"
    assert payload["source_url"] == "https://example.com"
    assert payload["candidates"][0]["url"] == "https://example.com/privacy"


def test_services_rejects_empty_url(test_user_agent) -> None:
    with pytest.raises(UsageError):
        generate_url_report_json(
            "   ",
            max_candidates=1,
            timeout=1.0,
            block_resources=True,
            delay=0.0,
            ignore_robots=False,
            user_agent=test_user_agent,
        )


def test_services_rejects_invalid_options(test_user_agent) -> None:
    with pytest.raises(UsageError):
        generate_url_report_json(
            "example.com",
            max_candidates=0,
            timeout=1.0,
            block_resources=True,
            delay=0.0,
            ignore_robots=False,
            user_agent=test_user_agent,
        )
    with pytest.raises(UsageError):
        generate_url_report_json(
            "example.com",
            max_candidates=1,
            timeout=0,
            block_resources=True,
            delay=0.0,
            ignore_robots=False,
            user_agent=test_user_agent,
        )
    with pytest.raises(UsageError):
        generate_url_report_json(
            "example.com",
            max_candidates=1,
            timeout=1.0,
            block_resources=True,
            delay=-1,
            ignore_robots=False,
            user_agent=test_user_agent,
        )


def test_services_batch_generates_single_json_object(
    tmp_path, monkeypatch, make_crawl_result, test_user_agent
) -> None:
    input_file = tmp_path / "urls.txt"
    input_file.write_text("example.com\n\nhttps://two.example\n", encoding="utf-8")

    def fake_visit(
        input_url: str, options: CrawlOptions, *, browser_manager: object
    ) -> CrawlResult:
        assert options.max_candidates == 10
        assert math.isclose(options.timeout, 1.0)
        assert options.block_resources
        assert math.isclose(options.delay, 0.0)
        assert not options.ignore_robots
        if input_url == "example.com":
            return make_crawl_result(candidates=[])
        if input_url == "https://two.example":
            return make_crawl_result(
                input_url="https://two.example",
                source_url="https://two.example",
                final_url=None,
                candidates=[],
            )
        raise AssertionError(f"unexpected url: {input_url}")

    monkeypatch.setattr(
        "exitlight.core.services.visit_privacy_candidates",
        fake_visit,
    )

    content, exit_code = generate_batch_report_json(
        str(input_file),
        max_candidates=10,
        timeout=1.0,
        block_resources=True,
        delay=0.0,
        ignore_robots=False,
        user_agent=test_user_agent,
    )
    payload = json.loads(content)
    assert exit_code == 0
    assert payload["input_file"].endswith("urls.txt")
    assert payload["stats"]["source_count"] == 2
    assert payload["stats"]["success_count"] == 1
    assert payload["stats"]["failure_count"] == 1
    assert len(payload["results"]) == 2
    assert payload["results"][0]["input_url"] == "example.com"
    assert payload["results"][1]["input_url"] == "https://two.example"


def test_services_batch_exit_code_is_one_only_if_all_fail(
    tmp_path, monkeypatch, make_crawl_result, test_user_agent
) -> None:
    input_file = tmp_path / "urls.txt"
    input_file.write_text("example.com\n", encoding="utf-8")

    def fake_visit(
        _input_url: str, _options: CrawlOptions, *, browser_manager: object
    ) -> CrawlResult:
        return make_crawl_result(final_url=None, candidates=[])

    monkeypatch.setattr(
        "exitlight.core.services.visit_privacy_candidates",
        fake_visit,
    )

    _content, exit_code = generate_batch_report_json(
        str(input_file),
        max_candidates=10,
        timeout=1.0,
        block_resources=True,
        delay=0.0,
        ignore_robots=False,
        user_agent=test_user_agent,
    )
    assert exit_code == 1


def test_services_batch_rejects_invalid_url_line(tmp_path, test_user_agent) -> None:
    input_file = tmp_path / "urls.txt"
    input_file.write_text("# comment\n", encoding="utf-8")

    with pytest.raises(UsageError):
        generate_batch_report_json(
            str(input_file),
            max_candidates=10,
            timeout=1.0,
            block_resources=True,
            delay=0.0,
            ignore_robots=False,
            user_agent=test_user_agent,
        )


def test_services_shutdowns_browser_manager_on_error(
    monkeypatch, browser_manager_spy, test_user_agent
) -> None:
    state, spy_cls = browser_manager_spy

    def fake_visit(*_args, **_kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr("exitlight.core.services.BrowserManager", spy_cls)
    monkeypatch.setattr("exitlight.core.services.visit_privacy_candidates", fake_visit)

    with pytest.raises(RuntimeError):
        generate_url_report_json(
            "example.com",
            max_candidates=1,
            timeout=1.0,
            block_resources=True,
            delay=0.0,
            ignore_robots=False,
            user_agent=test_user_agent,
        )

    assert state["instances"]
    assert state["instances"][0].shutdown_called == 1
