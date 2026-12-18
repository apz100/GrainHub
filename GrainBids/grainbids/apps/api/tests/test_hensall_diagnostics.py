"""Tests for the Hensall page diagnostics (fix/hensall-diagnostics).

The DTN widget failed to render in the GitHub runner twice with only
"no dtn-table elements found" to show for it. _PageDiagnostics
records what the browser itself saw — console, page errors, failed
requests, bad responses, and the lifecycle of requests to the hosts
that matter — and dumps it (prefixed [HENSALL DIAG]) on every
failure path, so the next failure can be told apart from a guess.

No live fetching inside pytest. Fake page objects drive the event
capture; one real-browser test proves the listeners actually fire
on a Playwright page (set_content + evaluate, no network).
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from playwright.sync_api import TimeoutError as PWTimeout  # noqa: E402

from app.platform.market_data.sources import hensall_source  # noqa: E402


# ---------------------------------------------------------------------------
# Fake Playwright surface
# ---------------------------------------------------------------------------


class _FakeConsoleMessage:
    def __init__(self, type_, text):
        self.type = type_
        self.text = text


class _FakeRequest:
    def __init__(self, url, failure=None):
        self.url = url
        self.failure = failure


class _FakeResponse:
    def __init__(self, url, status):
        self.url = url
        self.status = status


class _FakePage:
    """Minimal page: event registry + the accessors the diagnostics use."""

    def __init__(self, *, title="Cash Bids", url="https://hensallco-op.ca/Cash-Bids.htm",
                 cf_marker=False, evaluate_raises=False):
        self._handlers: dict[str, list] = {}
        self._title = title
        self.url = url
        self._cf_marker = cf_marker
        self._evaluate_raises = evaluate_raises

    def on(self, event, handler):
        self._handlers.setdefault(event, []).append(handler)

    def fire(self, event, arg):
        for handler in self._handlers.get(event, []):
            handler(arg)

    def title(self):
        return self._title

    def evaluate(self, expr):
        if self._evaluate_raises:
            raise RuntimeError("evaluate boom")
        return self._cf_marker

    # -- fetch_hensall path -------------------------------------------------
    def goto(self, url, **kwargs):
        self.fire("request", _FakeRequest(url))
        resp = _FakeResponse(url, 200)
        self.fire("response", resp)
        return resp

    def wait_for_selector(self, selector, timeout=None):
        raise PWTimeout(f"Timeout waiting for {selector}")

    def eval_on_selector_all(self, selector, script):
        raise AssertionError("should not be reached on the timeout path")

    def close(self):
        pass


class _FakeContext:
    def __init__(self, page):
        self._page = page

    def new_page(self):
        return self._page

    def close(self):
        pass


class _FakeBrowser:
    def __init__(self, context):
        self._context = context

    def new_context(self, **kwargs):
        return self._context

    def close(self):
        pass


class _FakePlaywright:
    def __init__(self, page):
        self.chromium = self
        self._browser = _FakeBrowser(_FakeContext(page))

    def launch(self, headless=True):
        return self._browser


# ---------------------------------------------------------------------------
# Capture: console / errors / requests / responses
# ---------------------------------------------------------------------------


def _attached_page(**kwargs):
    page = _FakePage(**kwargs)
    diag = hensall_source._PageDiagnostics()  # noqa: SLF001
    diag.attach(page)
    return page, diag


def test_console_and_pageerror_recorded_with_types():
    page, diag = _attached_page()
    page.fire("console", _FakeConsoleMessage("error", "No container found"))
    page.fire("console", _FakeConsoleMessage("log", "widget mounted"))
    page.fire("pageerror", RuntimeError("widget exploded"))
    lines = diag.lines(page)
    assert any("console: error: No container found" in line for line in lines)
    assert any("console: log: widget mounted" in line for line in lines)
    assert any("pageerror: widget exploded" in line for line in lines)
    assert all(line.startswith("[HENSALL DIAG]") for line in lines)


def test_bad_responses_listed_ok_responses_only_counted():
    page, diag = _attached_page()
    page.fire("response", _FakeResponse("https://hensallco-op.ca/Cash-Bids.htm", 200))
    page.fire("response", _FakeResponse("https://content-services.dtn.com/widget.js", 403))
    page.fire("response", _FakeResponse("https://api.dtn.com/data", 503))
    lines = diag.lines(page)
    assert any("responses: total=3 ok=1 bad=2 failed_requests=0" in line for line in lines)
    assert any("bad responses" in line for line in lines)
    assert any("HTTP 403 https://content-services.dtn.com/widget.js" in line for line in lines)
    assert any("HTTP 503 https://api.dtn.com/data" in line for line in lines)
    # The 200 is counted, not listed as bad.
    assert not any("HTTP 200" in line and "bad responses" in line for line in lines)


def test_failed_requests_recorded_with_failure_reason():
    page, diag = _attached_page()
    page.fire(
        "requestfailed",
        _FakeRequest("https://api.dtn.com/data", failure="net::ERR_BLOCKED_BY_CLIENT"),
    )
    lines = diag.lines(page)
    assert any("failed_requests=1" in line for line in lines)
    assert any("ERR_BLOCKED_BY_CLIENT" in line for line in lines)


def test_interesting_request_lifecycle_pending_then_resolved():
    page, diag = _attached_page()
    page.fire("request", _FakeRequest("https://api.dtn.com/bids?x=1"))
    page.fire("request", _FakeRequest("https://example.com/other.js"))
    pending = diag.lines(page)
    assert any("pending https://api.dtn.com/bids?x=1" in line for line in pending)
    # Non-interesting hosts are not tracked.
    assert not any("example.com" in line for line in pending)

    page.fire("response", _FakeResponse("https://api.dtn.com/bids?x=1", 200))
    resolved = diag.lines(page)
    assert any("HTTP 200 https://api.dtn.com/bids?x=1" in line for line in resolved)
    assert not any("pending https://api.dtn.com/bids?x=1" in line for line in resolved)


def test_interesting_request_failed_shows_failure():
    page, diag = _attached_page()
    page.fire("request", _FakeRequest("https://content-services.dtn.com/w.js"))
    page.fire("requestfailed", _FakeRequest(
        "https://content-services.dtn.com/w.js", failure="net::ERR_NAME_NOT_RESOLVED"))
    lines = diag.lines(page)
    assert any("failed: net::ERR_NAME_NOT_RESOLVED" in line for line in lines)


def test_goto_status_and_cloudflare_probe():
    page, diag = _attached_page(cf_marker=True)
    diag.note_goto(_FakeResponse("https://hensallco-op.ca/Cash-Bids.htm", 200))
    lines = diag.lines(page)
    assert any("goto: HTTP 200 https://hensallco-op.ca/Cash-Bids.htm" in line for line in lines)
    assert any("page: url=https://hensallco-op.ca/Cash-Bids.htm title='Cash Bids'" in line for line in lines)
    assert any("cloudflare-challenge-markers: True" in line for line in lines)

    diag.note_goto(None)
    assert any("goto: no response" in line for line in diag.lines(page))

    page2, diag2 = _attached_page(evaluate_raises=True)
    assert any(
        "cloudflare-challenge-markers: unknown" in line for line in diag2.lines(page2)
    )


def test_dump_is_capped_and_notes_dropped_entries():
    page, diag = _attached_page()
    for i in range(40):
        page.fire("console", _FakeConsoleMessage("error", f"boom {i}"))
        page.fire("response", _FakeResponse(f"https://cdn.example.com/{i}.js", 500))
    lines = diag.lines(page)
    # 5 header/count lines + at most 15 per bucket (+1 "…and N more"
    # line each) — far below the 80 uncapped entries fed in.
    assert len(lines) <= 5 + 4 * 16
    assert all(line.startswith("[HENSALL DIAG]") for line in lines)
    assert any("… and 25 more (capped)" in line for line in lines)
    # The console keeps the MOST recent entries.
    assert any("boom 39" in line for line in lines)
    assert not any("boom 0" in line for line in lines)


def test_long_entries_truncated():
    page, diag = _attached_page()
    page.fire("console", _FakeConsoleMessage("log", "x" * 500))
    lines = diag.lines(page)
    assert all(len(line) <= len("[HENSALL DIAG] console: log: ") + 301 for line in lines)


# ---------------------------------------------------------------------------
# fetch_hensall failure path dumps the capture
# ---------------------------------------------------------------------------


def test_fetch_timeout_dumps_diagnostics(capsys):
    page = _FakePage()
    df = hensall_source.fetch_hensall(_FakePlaywright(page))
    assert df.empty
    out = capsys.readouterr().out
    assert "[HENSALL WARN] no dtn-table elements found" in out
    assert "[HENSALL DIAG] --- Hensall page diagnostics ---" in out
    assert "[HENSALL DIAG] goto: HTTP 200 https://hensallco-op.ca/Cash-Bids.htm" in out
    assert "[HENSALL DIAG] cloudflare-challenge-markers: False" in out


# ---------------------------------------------------------------------------
# Real Playwright page: listeners actually fire (no network)
# ---------------------------------------------------------------------------


def test_real_page_console_and_pageerror_fire():
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        diag = hensall_source._PageDiagnostics()  # noqa: SLF001
        diag.attach(page)
        page.set_content("<html><body><p>hi</p></body></html>")
        page.evaluate("() => { console.error('real console boom'); console.log('real log'); }")
        page.evaluate("() => setTimeout(() => { throw new Error('real pageerror'); }, 0)")
        page.wait_for_timeout(300)
        lines = diag.lines(page)
        browser.close()
    assert any("console: error: real console boom" in line for line in lines)
    assert any("console: log: real log" in line for line in lines)
    assert any("pageerror: real pageerror" in line for line in lines)
