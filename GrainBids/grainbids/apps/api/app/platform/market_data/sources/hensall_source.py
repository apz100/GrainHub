"""
Hensall Co-op cash bid scraper.

Primary path (2026-12-17): Hensall's legacy public DTN AgHost
portal at dtn.hdc.on.ca, rendered with Playwright and parsed by
aghost_source.parse_aghost_html. The modern hensallco-op.ca page
embeds the DTN content-services widget, but GitHub-runner renders
get a Cloudflare challenge (HTTP 403, "Just a moment...") before
the widget ever loads — that is why this source returned no rows
in production. The legacy portal is the same company's public
board, serves the same aggregate locations the modern widget
defaults to ("HC Locations" theLocation=1, "Manitoba"
theLocation=6; Test/Test1 options are skipped), and is not
Cloudflare-challenged. Location labels stay as published —
"HC Locations" is an aggregate, never dressed up as a town.

Fallback: the modern hensallco-op.ca <dtn-table> widget render
(original path), used only if the legacy portal yields no rows.

Normalizes to the standard schema:
Location | Name | Delivery | Delivery End | Futures Month | Futures Price
Change | Basis | Bushel Cash Price | MT Cash Price
"""

from __future__ import annotations

from typing import List, Dict

import pandas as pd
from bs4 import BeautifulSoup
from playwright.sync_api import TimeoutError as PWTimeout

HENSALL_URL = "https://hensallco-op.ca/Cash-Bids.htm"
HENSALL_LABEL = "Hensall Co-op"
HENSALL_AGHOST_BASE = (
    "https://dtn.hdc.on.ca/index.cfm?show=11&mid=3&layout=19&cmid=all"
)
# (theLocation value, published label) — Test/Test1 (7/8) excluded.
HENSALL_AGHOST_LOCATIONS = (("1", "HC Locations"), ("6", "Manitoba"))
_HEADERS_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36"
)


def _html_table_to_df(html: str) -> pd.DataFrame:
    soup = BeautifulSoup(html, "html.parser")
    tbl = soup.find("table")
    if not tbl:
        return pd.DataFrame()

    thead = tbl.find("thead")
    if not thead:
        return pd.DataFrame()
    header_cells = thead.find_all("th")
    headers = [th.get_text(strip=True) for th in header_cells]
    if not headers:
        return pd.DataFrame()

    tbody = tbl.find("tbody")
    if not tbody:
        return pd.DataFrame()

    rows = []
    for tr in tbody.find_all("tr"):
        tds = tr.find_all("td")
        if not tds:
            continue
        vals = [td.get_text(strip=True) for td in tds]
        # tolerate extra "Chart" column
        if len(vals) < len(headers):
            continue
        vals = vals[: len(headers)]
        # 🚫 skip rows that are completely empty
        if all(v == "" for v in vals):
            continue
        rows.append(dict(zip(headers, vals)))

    if not rows:
        return pd.DataFrame()

    return pd.DataFrame(rows)


def _normalize_hensall_df(df_raw: pd.DataFrame, commodity_name: str) -> pd.DataFrame:
    """
    Take a raw DataFrame from a single Hensall <table> and reshape it
    into the columns our main pipeline expects.
    """
    if df_raw.empty:
        return df_raw

    df = df_raw.copy()
    # drop rows that are fully empty/NaN
    df = df.dropna(how="all")

    # Hensall headers look like:
    # LOCATION | DELIVERY LABEL | CASH PRICE | BASIS | SYMBOL | FUTURES PRICE | CHANGE | CONVERTED CASH PRICE | Chart
    cols_lower = {c.lower(): c for c in df.columns}

    def pick(*candidates: str) -> str | None:
        for cand in candidates:
            cand_l = cand.lower()
            if cand_l in cols_lower:
                return cols_lower[cand_l]
        # substring fallback
        for c in df.columns:
            cl = c.lower()
            for cand in candidates:
                if cand.lower() in cl:
                    return c
        return None

    loc_col = pick("location")
    deliv_col = pick("delivery label", "delivery")
    cash_col = pick("cash price", "cash")
    basis_col = pick("basis")
    symbol_col = pick("symbol")
    fut_price_col = pick("futures price", "futures")
    change_col = pick("change")
    mt_col = pick("converted cash price", "converted price", "converted", "price (tonne)")

    out = pd.DataFrame()

    out["Location"] = df[loc_col] if loc_col else HENSALL_LABEL
    out["Name"] = commodity_name or "Hensall"

    out["Delivery"] = df[deliv_col] if deliv_col else ""
    out["Delivery End"] = ""

    out["Futures Month"] = df[symbol_col] if symbol_col else ""
    out["Futures Price"] = df[fut_price_col] if fut_price_col else ""

    out["Change"] = df[change_col] if change_col else ""
    out["Basis"] = df[basis_col] if basis_col else ""

    out["Bushel Cash Price"] = df[cash_col] if cash_col else ""
    out["MT Cash Price"] = df[mt_col] if mt_col else ""

    return out


def _collect_dtn_tables(page, timeout_ms: int = 60_000) -> List[Dict[str, str]]:
    """Wait for the DTN cash-bids widget to render <dtn-table> elements
    and return [{name, html}] per widget.

    The widget is slow to appear: its JS (920 KB) must load, then it
    fetches bid data from api.dtn.com — a single direct probe of that
    API took ~22 s on a cold gateway — and only then renders the
    tables. The previous code waited a blind 5 s after
    domcontentloaded and usually found nothing ("no dtn-table
    elements found", run 46103946452). Waiting on the element itself
    (60 s by default, inside the adapter's 90 s timeout) is robust to
    however long the widget + API take. Raises PWTimeout if nothing
    renders.
    """
    page.wait_for_selector("dtn-table", timeout=timeout_ms)
    return page.eval_on_selector_all(
        "dtn-table",
        """
        els => els.map(el => {
            const parent = el.parentElement;
            let name = "";
            if (parent) {
                const h1 = parent.querySelector("h1");
                if (h1) name = h1.textContent.trim();
            }
            const tbl = el.querySelector("table");
            return {
                name,
                html: tbl ? tbl.outerHTML : ""
            };
        })
        """,
    )


# ---------------------------------------------------------------------------
# Page diagnostics (fix/hensall-diagnostics)
#
# The DTN widget has failed to render in the GitHub runner twice
# (runs 46103946452, 46112649557) with only "no dtn-table elements
# found" to show for it. This collector records what the browser
# itself saw — console messages, page errors, failed requests, bad
# HTTP responses, and the lifecycle of requests to the hosts that
# matter (DTN, Cloudflare, the Hensall site) — so the next failure
# can be told apart from a guess: a Cloudflare challenge page, a
# blocked/failed DTN script or API call, a JS error in the widget,
# or the widget simply never starting. Diagnostics only: it changes
# no wait, no parse, no retry behaviour. Everything is capped so a
# failure dump stays readable in the Actions log.
# ---------------------------------------------------------------------------

_DIAG_PREFIX = "[HENSALL DIAG]"
_DIAG_MAX_PER_BUCKET = 15  # entries kept per bucket; the rest counted
_DIAG_MAX_TEXT = 300  # chars per entry
_DIAG_MAX_URL = 200  # chars per URL in a line
# Hosts whose requests are tracked start-to-finish: if the DTN widget
# JS loads but its api.dtn.com call never completes, or the
# Cloudflare challenge script answers 403, that shows here even
# though no response/failed event fires for a hung request.
_DIAG_INTERESTING_HOSTS = ("dtn.com", "cloudflare", "hensallco-op.ca")


class _PageDiagnostics:
    """In-memory capture of one page's console / network evidence."""

    def __init__(self) -> None:
        self.goto_status: str | None = None
        self.total_responses = 0
        self.ok_responses = 0
        # Last N console lines (a deque keeps the most recent, which
        # is what matters when a widget dies late in the load).
        from collections import deque

        self._console: deque[str] = deque(maxlen=_DIAG_MAX_PER_BUCKET)
        self._pageerrors: List[str] = []
        self._failed_requests: List[str] = []
        self._bad_responses: List[str] = []
        # url -> "pending" | "HTTP <status>" | "failed: <reason>",
        # in first-seen order, for interesting hosts only.
        self._tracked: Dict[str, str] = {}
        self._dropped: Dict[str, int] = {
            "pageerrors": 0,
            "failed_requests": 0,
            "bad_responses": 0,
            "interesting": 0,
        }

    # -- recording ---------------------------------------------------

    @staticmethod
    def _short(text: str, limit: int = _DIAG_MAX_TEXT) -> str:
        text = str(text)
        return text if len(text) <= limit else text[:limit] + "…"

    @staticmethod
    def _is_interesting_url(url: str) -> bool:
        return any(host in url for host in _DIAG_INTERESTING_HOSTS)

    def _append(self, bucket: List[str], key: str, entry: str) -> None:
        if len(bucket) < _DIAG_MAX_PER_BUCKET:
            bucket.append(entry)
        else:
            self._dropped[key] += 1

    def attach(self, page) -> None:
        """Register the listeners on a live Playwright page."""
        page.on("console", self._on_console)
        page.on("pageerror", self._on_pageerror)
        page.on("requestfailed", self._on_request_failed)
        page.on("request", self._on_request)
        page.on("response", self._on_response)

    def note_goto(self, response) -> None:
        if response is None:
            self.goto_status = "no response"
        else:
            self.goto_status = f"HTTP {response.status} {response.url}"

    def _on_console(self, message) -> None:
        self._console.append(self._short(f"{message.type}: {message.text}"))

    def _on_pageerror(self, exc) -> None:
        self._append(self._pageerrors, "pageerrors", self._short(str(exc)))

    def _on_request_failed(self, request) -> None:
        url = self._short(request.url, _DIAG_MAX_URL)
        self._append(
            self._failed_requests,
            "failed_requests",
            f"{url} failure={request.failure or 'unknown'}",
        )
        if self._is_interesting_url(request.url):
            self._tracked[request.url] = f"failed: {request.failure or 'unknown'}"

    def _on_request(self, request) -> None:
        if self._is_interesting_url(request.url):
            if request.url not in self._tracked:
                if len(self._tracked) < _DIAG_MAX_PER_BUCKET:
                    self._tracked[request.url] = "pending"
                else:
                    self._dropped["interesting"] += 1

    def _on_response(self, response) -> None:
        self.total_responses += 1
        if 200 <= response.status < 300:
            self.ok_responses += 1
        else:
            self._append(
                self._bad_responses,
                "bad_responses",
                f"HTTP {response.status} {self._short(response.url, _DIAG_MAX_URL)}",
            )
        if self._is_interesting_url(response.url):
            self._tracked[response.url] = f"HTTP {response.status}"

    # -- reporting ---------------------------------------------------

    def _bucket_lines(self, header: str, entries, dropped_key: str, label: str) -> List[str]:
        lines = [f"{_DIAG_PREFIX} {header} ({len(entries)} shown):"]
        # Each entry carries its own label so it stays greppable
        # without its section header.
        lines.extend(f"{_DIAG_PREFIX} {label}: {entry}" for entry in entries)
        dropped = self._dropped[dropped_key]
        if dropped:
            lines.append(f"{_DIAG_PREFIX}   … and {dropped} more (capped)")
        return lines

    def lines(self, page=None) -> List[str]:
        """The full dump, every line prefixed, as plain strings."""
        out: List[str] = [f"{_DIAG_PREFIX} --- Hensall page diagnostics ---"]
        out.append(f"{_DIAG_PREFIX} goto: {self.goto_status or 'unknown'}")
        if page is not None:
            try:
                title = page.title()
            except Exception:
                title = "<unavailable>"
            try:
                url = page.url
            except Exception:
                url = "<unavailable>"
            out.append(f"{_DIAG_PREFIX} page: url={url} title={title!r}")
            # Decisive Cloudflare signal: the challenge page carries
            # these markers; a normally-rendered Hensall page does not.
            try:
                challenged = page.evaluate(
                    "() => !!document.querySelector("
                    "'#challenge-form, .cf-challenge, "
                    "iframe[src*=\"challenges.cloudflare.com\"]')"
                )
            except Exception:
                challenged = "unknown"
            out.append(f"{_DIAG_PREFIX} cloudflare-challenge-markers: {challenged}")
        out.append(
            f"{_DIAG_PREFIX} responses: total={self.total_responses} "
            f"ok={self.ok_responses} bad={len(self._bad_responses)} "
            f"failed_requests={len(self._failed_requests)}"
        )
        out.extend(self._bucket_lines("bad responses (HTTP >= 400)", self._bad_responses, "bad_responses", "bad-response"))
        interesting = [
            f"{state} {self._short(url, _DIAG_MAX_URL)}"
            for url, state in self._tracked.items()
        ]
        out.extend(self._bucket_lines("interesting requests (dtn / cloudflare / hensall)", interesting, "interesting", "interesting-request"))
        out.extend(self._bucket_lines("failed requests", self._failed_requests, "failed_requests", "request-failed"))
        out.extend(self._bucket_lines("page errors", self._pageerrors, "pageerrors", "pageerror"))
        console = list(self._console)
        out.append(f"{_DIAG_PREFIX} console (last {len(console)} shown):")
        # Each console line carries its own "console:" marker so the
        # entry is greppable without its section header.
        out.extend(f"{_DIAG_PREFIX} console: {entry}" for entry in console)
        return out

    def dump(self, page=None) -> None:
        for line in self.lines(page):
            print(line)


def _fetch_hensall_aghost(page) -> pd.DataFrame:
    """Render the legacy AgHost portal for each published location."""
    from app.platform.market_data.sources.aghost_source import parse_aghost_html

    frames: List[pd.DataFrame] = []
    for value, label in HENSALL_AGHOST_LOCATIONS:
        url = f"{HENSALL_AGHOST_BASE}&theLocation={value}"
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=60_000)
        except PWTimeout:
            pass
        try:
            page.wait_for_selector(
                "table[name='cashbids-data-table']", timeout=30_000
            )
        except PWTimeout:
            print(f"[HENSALL WARN] AgHost {label}: no bid table appeared")
            continue
        # Cash/basis cells are filled by displayNumber() script as
        # the page parses; give the portal script a moment to run
        # (same settle wait as aghost_source._fetch_aghost).
        page.wait_for_timeout(5_000)
        df = parse_aghost_html(page.content(), value, label)
        # Keep only rows with a real cash price — a static/unfilled
        # render must never land futures-only rows as bids.
        if not df.empty:
            df = df[df["Bushel Cash Price"].astype(str).str.strip() != ""]
        if df.empty:
            print(f"[HENSALL WARN] AgHost {label}: no cash rows parsed")
            continue
        print(f"[HENSALL OK] AgHost {label}: {len(df)} rows")
        frames.append(df)
    if not frames:
        return pd.DataFrame()
    return pd.concat(frames, ignore_index=True).drop_duplicates()


def fetch_hensall(playwright) -> pd.DataFrame:
    """Fetch Hensall bids: legacy AgHost portal first, modern widget
    page as fallback (see module docstring for why)."""
    if playwright is None:
        print("[HENSALL WARN] no browser render available, returning no rows")
        return pd.DataFrame()
    browser = playwright.chromium.launch(headless=True)
    context = browser.new_context(user_agent=_HEADERS_UA)
    page = context.new_page()
    diag = _PageDiagnostics()
    diag.attach(page)
    try:
        try:
            df = _fetch_hensall_aghost(page)
        except Exception as exc:
            print(f"[HENSALL WARN] AgHost path failed: {exc}")
            df = pd.DataFrame()
        if not df.empty:
            print(f"[HENSALL OK] {len(df)} rows via AgHost portal")
            return df

        print("[HENSALL WARN] AgHost path empty; trying modern widget page")
        resp = page.goto(HENSALL_URL, wait_until="domcontentloaded", timeout=60_000)
        diag.note_goto(resp)
        try:
            items: List[Dict[str, str]] = _collect_dtn_tables(page)
        except PWTimeout:
            print(
                "[HENSALL WARN] no dtn-table elements found "
                "(DTN widget did not render within 60s)"
            )
            diag.dump(page)
            return pd.DataFrame()
        all_frames: List[pd.DataFrame] = []
        for item in items:
            html = (item.get("html") or "").strip()
            commodity_name = (item.get("name") or "").strip()
            if not html:
                continue
            df_tbl = _html_table_to_df(html)
            if df_tbl is None or df_tbl.empty:
                continue
            df_norm = _normalize_hensall_df(df_tbl, commodity_name)
            if not df_norm.empty:
                all_frames.append(df_norm)
        if not all_frames:
            print("[HENSALL WARN] parsed 0 rows from Hensall tables")
            diag.dump(page)
            return pd.DataFrame()
        df_all = pd.concat(all_frames, ignore_index=True)
        df_all = df_all.dropna(subset=["Delivery"])
        df_all = df_all[df_all["Delivery"].astype(str).str.strip() != ""]
        print(f"[HENSALL OK] {len(df_all)} rows via modern widget")
        return df_all
    except Exception as e:
        print(f"[HENSALL ERR] {e}")
        diag.dump(page)
        return pd.DataFrame()
    finally:
        context.close()
        browser.close()
