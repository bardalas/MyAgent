import re
import requests
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlparse

def fetch_site_text(url: str, max_pages: int = 6, timeout: int = 15) -> dict:
    visited = set()
    to_visit = [url]
    pages = []
    seed_host = urlparse(url).netloc

    def clean(text: str) -> str:
        text = re.sub(r"\s+", " ", text or "").strip()
        return text[:8000]

    while to_visit and len(pages) < max_pages:
        u = to_visit.pop(0)
        if u in visited:
            continue
        visited.add(u)

        try:
            r = requests.get(u, timeout=timeout, headers={"User-Agent":"Mozilla/5.0"})
        except Exception:
            continue
        if r.status_code >= 400:
            continue

        soup = BeautifulSoup(r.text, "html.parser")
        title = (soup.title.text.strip() if soup.title else "")
        desc = ""
        md = soup.find("meta", attrs={"name":"description"})
        if md and md.get("content"):
            desc = md["content"].strip()

        for tag in soup(["script","style","noscript"]):
            tag.decompose()

        text = clean(soup.get_text(" "))

        pages.append({"url": u, "title": title, "meta_description": desc, "text": text})

        for a in soup.find_all("a", href=True):
            full = urljoin(u, a["href"])
            try:
                parsed = urlparse(full)
            except Exception:
                continue
            if parsed.netloc == seed_host and full not in visited and len(to_visit) < 40:
                if any(full.lower().endswith(ext) for ext in [".pdf",".jpg",".png",".zip",".mp4",".svg"]):
                    continue
                to_visit.append(full)

    return {"seed": url, "pages": pages}
