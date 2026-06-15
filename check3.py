"""
Diagnostic 3 - find the correct hdnCurrentPage value for page 2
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
hidden = {inp.get("name",""): inp.get("value","") or ""
          for inp in soup1.find_all("input", type="hidden") if inp.get("name")}

def try_page(page_val):
    p = dict(hidden)
    p.update({
        "__EVENTTARGET":   "ctl00$ContentPlaceHolder1$lbtnSearchFloorsheet",
        "__EVENTARGUMENT": "",
        "__LASTFOCUS":     "",
        "ctl00$ContentPlaceHolder1$PagerControl1$hdnCurrentPage": str(page_val),
        "ctl00$ContentPlaceHolder1$PagerControl2$hdnCurrentPage": str(page_val),
    })
    r = session.post(URL, data=p, timeout=30)
    s = BeautifulSoup(r.text, "html.parser")
    m = re.search(r'Showing\s+([\d,]+)\s*-\s*([\d,]+)', r.text)
    rows = sum(len(t.find_all("tr")) - 1 for t in s.find_all("table") if t.find("th"))
    showing = f"{m.group(1)}-{m.group(2)}" if m else "not found"
    print(f"  hdnCurrentPage={page_val!r:>4}  →  showing={showing},  data rows={rows}")

print("Testing different hdnCurrentPage values:")
for v in [0, 1, 2, 3, 500, 501, 1000]:
    try_page(v)