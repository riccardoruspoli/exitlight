from __future__ import annotations

import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest

SRC_PATH = Path(__file__).resolve().parents[1] / "src"
if SRC_PATH.exists():
    sys.path.insert(0, str(SRC_PATH))

if TYPE_CHECKING:
    from exitlight.crawler.models import CandidatePage, CrawlResult


class FakeBrowserManager:
    def get_browser(self) -> object:
        return object()


class _DummyResponse:
    def __init__(self, status: int | None, headers: dict[str, str]) -> None:
        self.status = status
        self.headers = headers


class _DummyMetaLocator:
    def __init__(self, content: str | None = None) -> None:
        self._content = content or ""
        self.first = self

    def count(self) -> int:
        return 1 if self._content else 0

    def get_attribute(self, _name: str) -> str:
        return self._content


class _DummyPage:
    def __init__(self, data_by_url: dict[str, dict[str, Any]]) -> None:
        self._data_by_url = data_by_url
        self._current: dict[str, Any] = {}
        self.url = ""

    def set_default_navigation_timeout(self, _timeout_ms: float) -> None:
        return None

    def goto(self, url: str, **_kwargs: object) -> _DummyResponse:
        self._current = self._data_by_url[url]
        self.url = str(self._current.get("final_url", url))
        status = self._current.get("status")
        headers = self._current.get("headers")
        return _DummyResponse(
            status if isinstance(status, int) else None,
            headers if isinstance(headers, dict) else {},
        )

    def title(self) -> str:
        return str(self._current.get("title", ""))

    def locator(self, selector: str) -> object:
        if selector.startswith("meta"):
            return _DummyMetaLocator(self._current.get("meta_refresh"))
        return _DummyMetaLocator("")

    def evaluate(self, script: str) -> object:
        if "querySelectorAll('iframe')" in script:
            return int(self._current.get("iframe_count", 0))
        if "querySelector('h1')" in script:
            return str(self._current.get("h1", ""))
        return str(self._current.get("body_text", ""))

    def eval_on_selector_all(self, selector: str, _script: str) -> list[object]:
        if "mailto" in selector:
            mailtos = self._current.get("mailtos")
            if isinstance(mailtos, list):
                return mailtos
            return []
        anchors = self._current.get("anchors")
        if isinstance(anchors, list):
            return anchors
        return []


class _DummyContext:
    def __init__(self, data_by_url: dict[str, dict[str, Any]]) -> None:
        self._page = _DummyPage(data_by_url)

    def new_page(self) -> _DummyPage:
        return self._page

    def close(self) -> None:
        return None


class _DummyBrowser:
    def __init__(self, data_by_url: dict[str, dict[str, Any]]) -> None:
        self._data_by_url = data_by_url

    def new_context(self, **_kwargs: object) -> _DummyContext:
        return _DummyContext(self._data_by_url)


@pytest.fixture
def browser_manager() -> FakeBrowserManager:
    return FakeBrowserManager()


@pytest.fixture
def dummy_browser_factory():
    def _factory(data_by_url: dict[str, dict[str, Any]]) -> _DummyBrowser:
        return _DummyBrowser(data_by_url)

    return _factory


@pytest.fixture
def cli_call_recorder():
    called: dict[str, object] = {}

    def make(return_value: tuple[str, int], *, key: str):
        def fake(
            target: str,
            *,
            max_candidates: int,
            timeout: float,
            block_resources: bool,
            delay: float,
            ignore_robots: bool,
            user_agent: str,
        ) -> tuple[str, int]:
            called[key] = target
            called["max_candidates"] = max_candidates
            called["timeout"] = timeout
            called["block_resources"] = block_resources
            called["delay"] = delay
            called["ignore_robots"] = ignore_robots
            called["user_agent"] = user_agent
            return return_value

        return fake

    return called, make


@pytest.fixture
def make_candidate_page():
    def _make(**overrides: object) -> CandidatePage:
        from exitlight.crawler.models import CandidatePage

        values: dict[str, object] = {
            "input_url": "https://example.com/privacy",
            "final_url": "https://example.com/privacy",
            "status": 200,
        }
        values.update(overrides)
        return CandidatePage(**values)

    return _make


@pytest.fixture
def make_crawl_result():
    def _make(**overrides: object) -> CrawlResult:
        from exitlight.crawler.models import CrawlResult

        values: dict[str, object] = {
            "input_url": "example.com",
            "source_url": "https://example.com",
            "final_url": "https://example.com",
            "candidates": [],
        }
        values.update(overrides)
        return CrawlResult(**values)

    return _make


@pytest.fixture
def robots_cache(monkeypatch):
    from exitlight.crawler import robots

    monkeypatch.setattr(robots, "_ROBOTS_CACHE", {})
    return robots._ROBOTS_CACHE


@pytest.fixture
def browser_manager_spy():
    state: dict[str, list[object]] = {"instances": []}

    class SpyBrowserManager:
        def __init__(self) -> None:
            self.shutdown_called = 0
            state["instances"].append(self)

        def get_browser(self) -> object:
            return object()

        def shutdown(self) -> None:
            self.shutdown_called += 1

    return state, SpyBrowserManager


@pytest.fixture
def urlopen_recorder(monkeypatch):
    from exitlight.crawler import robots

    calls: list[object] = []

    class DummyResponse:
        def __init__(self, body: str) -> None:
            self._body = body.encode("utf-8")

        def read(self) -> bytes:
            return self._body

        def __enter__(self) -> DummyResponse:
            return self

        def __exit__(self, _exc_type, _exc, _tb) -> None:
            return None

    def install(
        *,
        body: str = "",
        exc: Exception | None = None,
    ) -> list[object]:
        def fake_urlopen(request, timeout: float):
            calls.append(request)
            if exc is not None:
                raise exc
            return DummyResponse(body)

        monkeypatch.setattr(robots, "urlopen", fake_urlopen)
        return calls

    return install


@pytest.fixture
def test_user_agent() -> str:
    return "TestUA"
