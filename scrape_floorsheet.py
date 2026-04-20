"""
Merolagani Floorsheet Scraper
==============================
Scrapes all pages of floorsheet data from https://www.merolagani.com/Floorsheet.aspx
and saves the results to a CSV file.

Requirements:
    pip install requests beautifulsoup4

Usage:
    python merolagani_floorsheet_scraper.py

Optional arguments (edit the CONFIG section below):
    - OUTPUT_FILE   : name of the CSV output file
    - DELAY_SECONDS : polite delay between requests (default 1.5s)
    - MAX_PAGES     : set to None to scrape all pages, or a number to limit
"""

import csv
import time
import re
import sys
from datetime import datetime

import requests
from bs4 import BeautifulSoup

# ── CONFIG ─────────────────────────────────────────────────────────────────────
URL = "https://www.merolagani.com/Floorsheet.aspx"
today = datetime.now()
OUTPUT_FILE = f"floorsheet_data_{today.strftime('%Y-%m-%d_%H-%M-%S')}.csv"
DELAY_SECONDS = 1.5      # be polite; increase if you get rate-limited
MAX_PAGES = None          # None = all pages; set e.g. 5 to test first 5 pages
# ───────────────────────────────────────────────────────────────────────────────

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Referer": URL,
    "Accept-Language": "en-US,en;q=0.9",
}

CSV_COLUMNS = [
    "serial_no", "transaction_no", "symbol",
    "buyer", "seller", "quantity", "rate", "amount"
]


def get_aspnet_fields(soup):
    """Extract hidden ASP.NET form fields needed for postback."""
    fields = {}
    for name in ("__VIEWSTATE", "__VIEWSTATEGENERATOR", "__EVENTVALIDATION",
                 "__VIEWSTATEENCRYPTED"):
        tag = soup.find("input", {"name": name})
        if tag:
            fields[name] = tag.get("value", "")
    return fields


def parse_table(soup):
    """Parse the floorsheet table rows into a list of dicts."""
    rows = []
    table = soup.find("table", {"class": re.compile(r"table", re.I)})
    if not table:
        # fallback: any table with the expected header
        for t in soup.find_all("table"):
            if t.find("th") and "Transact" in t.get_text():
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


def get_total_pages(soup):
    """Try to read total page count from the page text."""
    text = soup.get_text()
    m = re.search(r"Total pages[:\s]+(\d+)", text, re.IGNORECASE)
    if m:
        return int(m.group(1))
    # fallback: count page-number links
    links = soup.find_all("a", href=re.compile(r"void\(0\)"))
    nums = []
    for a in links:
        t = a.get_text(strip=True)
        if t.isdigit():
            nums.append(int(t))
    return max(nums) if nums else 1


def scrape():
    session = requests.Session()
    session.headers.update(HEADERS)
    
    # Add retry strategy
    from requests.adapters import HTTPAdapter
    from urllib3.util.retry import Retry
    
    retry_strategy = Retry(
        total=3,
        backoff_factor=2,
        status_forcelist=[429, 500, 502, 503, 504],
        allowed_methods=["GET", "POST"]
    )
    adapter = HTTPAdapter(max_retries=retry_strategy)
    session.mount("http://", adapter)
    session.mount("https://", adapter)

    print(f"[{datetime.now():%H:%M:%S}] Fetching page 1 …")
    resp = session.get(URL, timeout=60)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")

    total_pages = get_total_pages(soup)
    if MAX_PAGES:
        total_pages = min(total_pages, MAX_PAGES)
    print(f"  → Total pages to scrape: {total_pages}")

    soup = BeautifulSoup(resp.text, "html.parser")

    all_rows = parse_table(soup)
    print(f"  → Page 1: {len(all_rows)} records")

    with open(OUTPUT_FILE, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        writer.writerows(all_rows)

        for page in range(2, total_pages + 1):
            time.sleep(DELAY_SECONDS)
            print(f"[{datetime.now():%H:%M:%S}] Fetching page {page}/{total_pages} …",
                  end=" ", flush=True)

            # Re-fetch the latest hidden fields (viewstate rotates each request)
            asp = get_aspnet_fields(soup)
            payload = {
                "__EVENTTARGET":         "ctl00$ContentPlaceHolder1$AspNetPager1",
                "__EVENTARGUMENT":       str(page),
                "__LASTFOCUS":           "",
                "__VIEWSTATE":           asp.get("__VIEWSTATE", ""),
                "__VIEWSTATEGENERATOR":  asp.get("__VIEWSTATEGENERATOR", ""),
                "__EVENTVALIDATION":     asp.get("__EVENTVALIDATION", ""),
            }
            if asp.get("__VIEWSTATEENCRYPTED"):
                payload["__VIEWSTATEENCRYPTED"] = asp["__VIEWSTATEENCRYPTED"]

            # Some pages use lbtnSearchFloorsheet as the target instead
            # Try the pager target first; fall back to the search button approach
            try:
                resp = session.post(URL, data=payload, timeout=60)
                resp.raise_for_status()
                soup = BeautifulSoup(resp.text, "html.parser")
                rows = parse_table(soup)

                if not rows:
                    # Retry with alternate event target
                    payload["__EVENTTARGET"] = "ctl00$ContentPlaceHolder1$lbtnSearchFloorsheet"
                    payload["__EVENTARGUMENT"] = ""
                    payload["ctl00$ContentPlaceHolder1$AspNetPager1"] = str(page)
                    resp = session.post(URL, data=payload, timeout=60)
                    resp.raise_for_status()
                    soup = BeautifulSoup(resp.text, "html.parser")
                    rows = parse_table(soup)

                print(f"{len(rows)} records")
                writer.writerows(rows)
                all_rows.extend(rows)

            except requests.RequestException as e:
                print(f"ERROR: {e}  — skipping page {page}")
                continue

    print(f"\n✅  Done! {len(all_rows)} total records saved to '{OUTPUT_FILE}'")
    return all_rows


if __name__ == "__main__":
    try:
        scrape()
    except KeyboardInterrupt:
        print("\nInterrupted by user.")
        sys.exit(0)