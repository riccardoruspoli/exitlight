from exitlight.crawler.models import CandidatePage, CrawlResult, VisitedPageSummary


def test_candidate_page_defaults_are_isolated() -> None:
    page_a = CandidatePage(
        input_url="https://example.com/a", final_url=None, status=None
    )
    page_b = CandidatePage(
        input_url="https://example.com/b", final_url=None, status=None
    )

    assert page_a.mailto_hrefs == []
    assert page_b.mailto_hrefs == []
    assert page_a.mailto_hrefs is not page_b.mailto_hrefs
    assert page_a.source is None
    assert page_b.source is None


def test_crawl_result_mutable_defaults_are_isolated() -> None:
    result_a = CrawlResult(
        input_url="example.com",
        source_url="https://example.com",
        final_url=None,
        candidates=[],
    )
    result_b = CrawlResult(
        input_url="example.com",
        source_url="https://example.com",
        final_url=None,
        candidates=[],
    )
    assert result_a.visited_pages == []
    assert result_b.visited_pages == []
    assert result_a.visited_pages is not result_b.visited_pages
    result_a.visited_pages.append(
        VisitedPageSummary(
            input_url="https://example.com",
            final_url="https://example.com",
            status=200,
        )
    )
    assert result_b.visited_pages == []
