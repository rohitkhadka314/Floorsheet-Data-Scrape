"""
Diagnostic script - paste the output back to Claude
"""
import requests
from bs4 import BeautifulSoup
import re

URL = "https://www.merolagani.com/Floorsheet.aspx"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Referer": URL,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
    "Accept-Encoding": "gzip, deflate, br",
    "Connection": "keep-alive",
}

session = requests.Session()
session.headers.update(HEADERS)

# ── Step 1: GET page 1 ──
print("=== GET page 1 ===")
r1 = session.get(URL, timeout=30)
print(f"Status: {r1.status_code}")
soup1 = BeautifulSoup(r1.text, "html.parser")

# Print ALL hidden fields
print("\n--- Hidden fields ---")
hidden = {}
for inp in soup1.find_all("input", type="hidden"):
    name = inp.get("name", "")
    val  = (inp.get("value", "") or "")
    hidden[name] = val
    print(f"  {name!r}: {val[:80]!r}{'...' if len(val) > 80 else ''}")

# Print cookies
print("\n--- Cookies after GET ---")
for k, v in session.cookies.items():
    print(f"  {k}: {v[:80]}")

# ── Step 2: POST to page 2 ──
print("\n\n=== POST to page 2 ===")
payload = dict(hidden)
payload.update({
    "__EVENTTARGET":   "ctl00$ContentPlaceHolder1$AspNetPager1",
    "__EVENTARGUMENT": "2",
    "__LASTFOCUS":     "",
})
print("Payload keys:", list(payload.keys()))

r2 = session.post(URL, data=payload, timeout=30)
print(f"Status: {r2.status_code}")
print(f"Response length: {len(r2.text)}")

soup2 = BeautifulSoup(r2.text, "html.parser")

# Check for error messages
print("\n--- Page text snippets ---")
text = soup2.get_text()
for snippet in re.findall(r'.{0,60}(error|Error|invalid|Invalid|expired|Expired|page|Page).{0,60}', text):
    print(f"  {snippet.strip()!r}")

# Check tables
tables = soup2.find_all("table")
print(f"\n--- Tables found: {len(tables)} ---")
for i, t in enumerate(tables):
    rows = t.find_all("tr")
    headers = [th.get_text(strip=True) for th in t.find_all("th")]
    print(f"  Table {i}: {len(rows)} rows, headers={headers[:6]}")

# Check pagination text
m = re.search(r'Showing.*?(\d+).*?of.*?(\d+)', text)
if m:
    print(f"\n--- Pagination: showing {m.group(1)} of {m.group(2)} ---")

# Print a 500-char slice of the body around "Showing" 
idx = r2.text.find("Showing")
if idx >= 0:
    print(f"\n--- Body around 'Showing' ---")
    print(r2.text[max(0,idx-100):idx+400])

# ── Step 3: Try Page$2 format ──
print("\n\n=== POST to page 2 (Page$2 format) ===")
payload2 = dict(hidden)
payload2.update({
    "__EVENTTARGET":   "ctl00$ContentPlaceHolder1$AspNetPager1",
    "__EVENTARGUMENT": "Page$2",
    "__LASTFOCUS":     "",
})
r3 = session.post(URL, data=payload2, timeout=30)
print(f"Status: {r3.status_code}")
soup3 = BeautifulSoup(r3.text, "html.parser")
tables3 = soup3.find_all("table")
print(f"Tables found: {len(tables3)}")
for i, t in enumerate(tables3):
    rows = t.find_all("tr")
    headers = [th.get_text(strip=True) for th in t.find_all("th")]
    print(f"  Table {i}: {len(rows)} rows, headers={headers[:6]}")
m3 = re.search(r'Showing.*?(\d+).*?of.*?(\d+)', soup3.get_text())
if m3:
    print(f"Pagination: showing {m3.group(1)} of {m3.group(2)}")