"""
Diagnostic 4 - inspect pager control HTML and find what JS the page links call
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
    "Connection": "keep-alive",
}

session = requests.Session()
session.headers.update(HEADERS)
r1 = session.get(URL, timeout=30)
soup = BeautifulSoup(r1.text, "html.parser")

# ── 1. Print the raw HTML of every element with "Pager" or "pager" in id/class ──
print("=== PAGER ELEMENTS (raw HTML) ===")
for tag in soup.find_all(True):
    tid   = tag.get("id", "")
    tcls  = " ".join(tag.get("class", []))
    tname = tag.get("name", "")
    if re.search(r'pager|Pager|PC1|PC2|PagerControl', tid + tcls + tname, re.I):
        print(f"\n<{tag.name} id={tid!r} class={tcls!r} name={tname!r}>")
        print(str(tag)[:600])

# ── 2. Print ALL <a> tags that call __doPostBack or contain page numbers ──
print("\n\n=== PAGE LINKS ===")
for a in soup.find_all("a"):
    href = a.get("href", "")
    onclick = a.get("onclick", "")
    text = a.get_text(strip=True)
    if "__doPostBack" in href + onclick or (text.isdigit() and int(text) <= 20):
        print(f"  text={text!r}  href={href!r}  onclick={onclick!r}")

# ── 3. Find any __doPostBack calls in inline <script> blocks ──
print("\n\n=== doPostBack in scripts ===")
for script in soup.find_all("script"):
    src = script.string or ""
    if "PagerControl" in src or "hdnCurrentPage" in src or "doPostBack" in src:
        print(src[:800])
        print("---")

# ── 4. Dump any element whose id contains "PC1" or "PC2" ──
print("\n\n=== PC1/PC2 elements ===")
for tag in soup.find_all(id=re.compile(r'PC1|PC2|PagerControl', re.I)):
    print(str(tag)[:800])
    print("---")