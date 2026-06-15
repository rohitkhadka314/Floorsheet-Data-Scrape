"""
Diagnostic 2 - check PagerControl behaviour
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

r1 = session.get(URL, timeout=30)
soup1 = BeautifulSoup(r1.text, "html.parser")

hidden = {}
for inp in soup1.find_all("input", type="hidden"):
    name = inp.get("name", "")
    hidden[name] = inp.get("value", "") or ""

# ── Test A: PagerControl1 as target, page index 1 (0-based) ──
print("=== TEST A: PagerControl1, hdnCurrentPage=1 ===")
p = dict(hidden)
p.update({
    "__EVENTTARGET":   "ctl00$ContentPlaceHolder1$PagerControl1",
    "__EVENTARGUMENT": "1",
    "__LASTFOCUS":     "",
    "ctl00$ContentPlaceHolder1$PagerControl1$hdnCurrentPage": "1",
    "ctl00$ContentPlaceHolder1$PagerControl2$hdnCurrentPage": "1",
})
r = session.post(URL, data=p, timeout=30)
s = BeautifulSoup(r.text, "html.parser")
tables = s.find_all("table")
print(f"  Tables: {len(tables)},  response length: {len(r.text)}")
for t in tables:
    rows = t.find_all("tr")
    print(f"    rows={len(rows)}, headers={[th.get_text(strip=True) for th in t.find_all('th')][:5]}")
m = re.search(r'Showing.*?(\d[\d,]*)\s*-\s*(\d[\d,]*)', r.text)
if m: print(f"  Showing: {m.group(1)} - {m.group(2)}")

# ── Test B: lbtnSearchFloorsheet as target with page in hdnCurrentPage ──
print("\n=== TEST B: lbtnSearchFloorsheet, hdnCurrentPage=1 ===")
p2 = dict(hidden)
p2.update({
    "__EVENTTARGET":   "ctl00$ContentPlaceHolder1$lbtnSearchFloorsheet",
    "__EVENTARGUMENT": "",
    "__LASTFOCUS":     "",
    "ctl00$ContentPlaceHolder1$PagerControl1$hdnCurrentPage": "1",
    "ctl00$ContentPlaceHolder1$PagerControl2$hdnCurrentPage": "1",
})
r2 = session.post(URL, data=p2, timeout=30)
s2 = BeautifulSoup(r2.text, "html.parser")
tables2 = s2.find_all("table")
print(f"  Tables: {len(tables2)},  response length: {len(r2.text)}")
for t in tables2:
    rows = t.find_all("tr")
    print(f"    rows={len(rows)}, headers={[th.get_text(strip=True) for th in t.find_all('th')][:5]}")
m2 = re.search(r'Showing.*?(\d[\d,]*)\s*-\s*(\d[\d,]*)', r2.text)
if m2: print(f"  Showing: {m2.group(1)} - {m2.group(2)}")

# ── Test C: PagerControl2 as target ──
print("\n=== TEST C: PagerControl2, hdnCurrentPage=1 ===")
p3 = dict(hidden)
p3.update({
    "__EVENTTARGET":   "ctl00$ContentPlaceHolder1$PagerControl2",
    "__EVENTARGUMENT": "1",
    "__LASTFOCUS":     "",
    "ctl00$ContentPlaceHolder1$PagerControl1$hdnCurrentPage": "1",
    "ctl00$ContentPlaceHolder1$PagerControl2$hdnCurrentPage": "1",
})
r3 = session.post(URL, data=p3, timeout=30)
s3 = BeautifulSoup(r3.text, "html.parser")
tables3 = s3.find_all("table")
print(f"  Tables: {len(tables3)},  response length: {len(r3.text)}")
for t in tables3:
    rows = t.find_all("tr")
    print(f"    rows={len(rows)}, headers={[th.get_text(strip=True) for th in t.find_all('th')][:5]}")
m3 = re.search(r'Showing.*?(\d[\d,]*)\s*-\s*(\d[\d,]*)', r3.text)
if m3: print(f"  Showing: {m3.group(1)} - {m3.group(2)}")

# ── Also dump 300 chars of raw response around "Showing" for Test A ──
print("\n=== RAW snippet from Test A response ===")
idx = r.text.find("Showing")
if idx >= 0:
    print(r.text[max(0,idx-50):idx+300])
else:
    print("'Showing' not found — first 500 chars:")
    print(r.text[:500])