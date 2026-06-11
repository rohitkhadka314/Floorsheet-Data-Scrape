"""
Merolagani Floorsheet Scraper  (fixed v3)
==========================================
Pagination mechanism: the site uses a custom PagerControl with a hidden
submit button (btnPaging). To go to page N, set hdnCurrentPage=N and
include btnPaging in the POST body — do NOT use __doPostBack or __EVENTTARGET.

Requirements:
    pip install requests beautifulsoup4

Usage:
    python merolagani_floorsheet_scraper.py
"""

import csv
import time
import re
import sys
from datetime import datetime

import requests
from bs4 import BeautifulSoup
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

# ── CONFIG ─────────────────────────────────────────────────────────────────────
URL           = "https://www.merolagani.com/Floorsheet.aspx"
today         = datetime.now()
OUTPUT_FILE   = f"floorsheet_data_{today.strftime('%Y-%m-%d_%H-%M-%S')}.csv"
DELAY_SECONDS = 1.5   # be polite; increase if you get rate-limited
MAX_PAGES     = None  # None = all pages; set e.g. 5 to test first 5 pages
# ───────────────────────────────────────────────────────────────────────────────

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Referer":         URL,
    "Accept-Language": "en-US,en;q=0.9",
    "Accept":          "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Encoding": "gzip, deflate, br",
    "Connection":      "keep-alive",
    "Cache-Control":   "no-cache",
}

CSV_COLUMNS = [
    "serial_no", "transaction_no", "symbol",
    "buyer", "seller", "quantity", "rate", "amount",
]


def make_session() -> requests.Session:
    session = requests.Session()
    session.headers.update(HEADERS)
    retry = Retry(
        total=4,
        backoff_factor=2,
        status_forcelist=[429, 500, 502, 503, 504],
        allowed_methods=["GET", "POST"],
    )
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("http://",  adapter)
    session.mount("https://", adapter)
    return session


def get_all_hidden_fields(soup: BeautifulSoup) -> dict:
    """Return every hidden input on the page as name→value."""
    return {
        inp["name"]: inp.get("value", "") or ""
        for inp in soup.find_all("input", type="hidden")
        if inp.get("name")
    }


def build_page_payload(soup: BeautifulSoup, page: int) -> dict:
    """
    Replicate what changePageIndex(page, hdnID, btnID) does in JS:
      1. Set hdnCurrentPage = page  (for BOTH PagerControl1 and PagerControl2)
      2. Submit via btnPaging        (include it in the POST with an empty value)

    __EVENTTARGET and __EVENTARGUMENT are left blank — this is a direct
    button submit, not a __doPostBack call.
    """
    payload = get_all_hidden_fields(soup)

    # Set the target page on both pager controls
    payload["ctl00$ContentPlaceHolder1$PagerControl1$hdnCurrentPage"] = str(page)
    payload["ctl00$ContentPlaceHolder1$PagerControl2$hdnCurrentPage"] = str(page)

    # Simulate clicking the hidden submit button (btnPaging)
    # Including the button name with an empty value is how browsers signal
    # which submit button was pressed.
    payload["ctl00$ContentPlaceHolder1$PagerControl1$btnPaging"] = ""

    # Clear the doPostBack targets so the server doesn't misroute the event
    payload["__EVENTTARGET"]   = ""
    payload["__EVENTARGUMENT"] = ""

    return payload


def parse_table(soup: BeautifulSoup) -> list[dict]:
    """Parse floorsheet table rows into a list of dicts."""
    rows = []
    table = None
    for t in soup.find_all("table"):
        headers = [th.get_text(strip=True) for th in t.find_all("th")]
        if "Transact. No." in headers or "Symbol" in headers:
            table = t
            break
    if not table:
        return rows

    for tr in table.find_all("tr")[1:]:   # skip header row
        tds = tr.find_all("td")
        if len(tds) < 8:
            continue
        rows.append({
            "serial_no":      tds[0].get_text(strip=True),
            "transaction_no": tds[1].get_text(strip=True),
            "symbol":         tds[2].get_text(strip=True),
            "buyer":          tds[3].get_text(strip=True),
            "seller":         tds[4].get_text(strip=True),
            "quantity":       tds[5].get_text(strip=True).replace(",", ""),
            "rate":           tds[6].get_text(strip=True).replace(",", ""),
            "amount":         tds[7].get_text(strip=True).replace(",", ""),
        })
    return rows


def get_total_pages(soup: BeautifulSoup) -> int:
    """Read 'Total pages: N' from the PagerControl span."""
    m = re.search(r"Total\s+pages:\s*(\d+)", soup.get_text(), re.IGNORECASE)
    return int(m.group(1)) if m else 1


def scrape():
    session = make_session()

    # ── Page 1 via GET ──────────────────────────────────────────────────────
    print(f"[{datetime.now():%H:%M:%S}] Fetching page 1 …")
    resp = session.get(URL, timeout=60)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")

    total_pages = get_total_pages(soup)
    if MAX_PAGES:
        total_pages = min(total_pages, MAX_PAGES)
    print(f"  → Total pages to scrape: {total_pages}")

    page1_rows = parse_table(soup)
    print(f"  → Page 1: {len(page1_rows)} records")

    if not page1_rows:
        print("ERROR: Could not parse page 1 — check the site is accessible.")
        return []

    all_rows = list(page1_rows)

    with open(OUTPUT_FILE, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        writer.writerows(page1_rows)

        for page in range(2, total_pages + 1):
            time.sleep(DELAY_SECONDS)
            print(
                f"[{datetime.now():%H:%M:%S}] Fetching page {page}/{total_pages} …",
                end=" ", flush=True,
            )

            try:
                payload = build_page_payload(soup, page)
                resp = session.post(URL, data=payload, timeout=45)
                resp.raise_for_status()
                new_soup = BeautifulSoup(resp.text, "html.parser")
                rows = parse_table(new_soup)

                if not rows:
                    print(f"WARNING: no rows returned — skipping page {page}")
                    continue

                # Duplicate-page guard
                if rows[0]["serial_no"] == page1_rows[0]["serial_no"] and page > 2:
                    print(f"⚠  Duplicate of page 1 detected — stopping early.")
                    break

                # Update soup so next iteration gets fresh __VIEWSTATE
                soup = new_soup

                print(f"{len(rows)} records  (first serial: {rows[0]['serial_no']})")
                writer.writerows(rows)
                all_rows.extend(rows)

            except requests.RequestException as exc:
                print(f"ERROR: {exc} — skipping page {page}")
                continue

    print(f"\n✅  Done! {len(all_rows)} total records saved to '{OUTPUT_FILE}'")
    return all_rows


if __name__ == "__main__":
    try:
        scrape()
    except KeyboardInterrupt:
        print("\nInterrupted by user.")
        sys.exit(0)