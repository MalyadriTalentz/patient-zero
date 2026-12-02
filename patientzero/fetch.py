"""Our own fetcher: page text, numbered links and a saved copy of every page.

The model never picks a free URL. It can only answer "follow link [n]" from the list made here,
and every quote it gives is checked against the text saved here.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import io
import json
import re
import subprocess
import tempfile
import time
from dataclasses import asdict, dataclass, field
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup
from pypdf import PdfReader

from . import config

HEADERS = {"User-Agent": config.USER_AGENT, "Accept": "text/html,application/xhtml+xml,application/pdf;q=0.9,*/*;q=0.8"}
_DROP = ["script", "style", "noscript", "svg", "iframe", "template", "nav", "form", "button", "select", "canvas"]
_BLOCK = ["p", "div", "li", "ul", "ol", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "td", "th", "table", "section",
          "article", "header", "footer", "blockquote", "figcaption", "figure", "aside", "main", "dd", "dt", "pre",
          "caption", "sup", "small"]
_SHARE = re.compile(r"(twitter\.com/intent|x\.com/intent|facebook\.com/sharer|linkedin\.com/share|reddit\.com/submit|"
                    r"pinterest\.com/pin/create|wa\.me/|api\.whatsapp|t\.me/share|mailto:|/share\?|addtoany)", re.I)
_URL_IN_TEXT = re.compile(r"https?://[^\s<>\"')\]]+")


@dataclass
class Page:
    url: str                       # the URL we were asked to open
    final_url: str = ""            # after redirects (for archive copies: the archived URL)
    ok: bool = False
    status: int | None = None
    kind: str = ""                 # html | pdf | text
    title: str = ""
    text: str = ""                 # clean text: every check runs against this
    marked: str = ""               # same text with " [Ln]" after each link, for the model
    links: list = field(default_factory=list)   # [{"n": 1, "url": ..., "text": anchor}]
    fetched_at: str = ""
    via: str = "live"              # live | live (curl) | Claude web fetch | web archive | saved copy
    error: str = ""
    redirected: bool = False
    archive_url: str = ""
    archived_on: str = ""          # YYYY-MM-DD of the archive capture
    published: str = ""            # the page's own date, if it states one (YYYY-MM-DD)
    secs: float = 0.0

    def domain(self) -> str:
        return urlparse(self.final_url or self.url).netloc.removeprefix("www.")

    def meta(self) -> dict:
        """Everything except the full text, for trail JSON."""
        d = asdict(self)
        d.pop("text"), d.pop("marked")
        d["n_links"] = len(d.pop("links"))
        d["chars"] = len(self.text)
        d["domain"] = self.domain()
        return d


def _now() -> str:
    return dt.datetime.now(dt.timezone.utc).astimezone().isoformat(timespec="seconds")


def _clean(t: str) -> str:
    t = re.sub(r"[ \t\r\f\v ]+", " ", t)
    return re.sub(r"\s*\n\s*", "\n", t).strip()


def _redirected(a: str, b: str) -> bool:
    """True if b is a different page from a (ignoring http/https, www., a trailing slash and the query string)."""
    def key(u):
        p = urlparse(u)
        return p.netloc.lower().removeprefix("www."), p.path.rstrip("/").lower()
    return key(a) != key(b)


def _date(s: str) -> str:
    m = re.search(r"(19|20)\d\d-\d\d-\d\d", s or "")
    return m.group(0) if m else ""


# ------------------------------------------------------------------ parsing

def parse_html(raw: bytes, base: str) -> dict:
    soup = BeautifulSoup(raw, "html.parser")
    title = soup.title.get_text(" ", strip=True) if soup.title else ""
    og = soup.find("meta", attrs={"property": "og:title"})
    if og and og.get("content"):
        title = og["content"].strip()
    published = ""
    for attrs in ({"property": "article:published_time"}, {"name": "date"}, {"itemprop": "datePublished"},
                  {"name": "citation_publication_date"}, {"name": "DC.date"}):
        m = soup.find("meta", attrs=attrs)
        if m and _date(m.get("content", "")):
            published = _date(m["content"])
            break
    if not published:
        tm = soup.find("time", attrs={"datetime": True})
        published = _date(tm["datetime"]) if tm else ""

    for t in soup(_DROP):
        t.decompose()
    for br in soup.find_all("br"):
        br.replace_with("\n")
    for t in soup.find_all(_BLOCK):
        t.insert_before("\n")
        t.insert_after("\n")

    links, index, tagged = [], {}, []
    page_key = urlparse(base)._replace(fragment="").geturl().rstrip("/")
    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        if not href or href.startswith(("#", "javascript:", "tel:", "mailto:")):
            continue
        u = urljoin(base, href).split("#")[0]
        if not u.startswith(("http://", "https://")) or _SHARE.search(u) or u.rstrip("/") == page_key:
            continue
        n = index.get(u)
        if n is None:
            n = index[u] = len(links) + 1
            links.append({"n": n, "url": u, "text": re.sub(r"\s+", " ", a.get_text(" ", strip=True))[:80]})
        tagged.append((a, n))

    text = _clean(soup.get_text(""))
    for a, n in tagged:
        a.append(f" [L{n}]")
    marked = _clean(soup.get_text(""))
    return {"kind": "html", "title": title, "text": text, "marked": marked, "links": links, "published": published}


def parse_pdf(raw: bytes) -> dict:
    reader = PdfReader(io.BytesIO(raw))
    texts, uris = [], []
    for p in reader.pages[:120]:
        try:
            texts.append(p.extract_text() or "")
        except Exception:
            texts.append("")
        try:
            for a in p.get("/Annots") or []:
                o = a.get_object()
                act = o.get("/A")
                act = act.get_object() if act is not None else None
                if act is not None and act.get("/URI"):
                    uris.append(str(act["/URI"]))
        except Exception:
            pass
    text = _clean("\n".join(texts))
    uris += [u.rstrip(".,;:") for u in _URL_IN_TEXT.findall(text)]
    links = [{"n": i + 1, "url": u, "text": ""} for i, u in enumerate(dict.fromkeys(uris))]
    title = ""
    try:
        title = (reader.metadata.title or "") if reader.metadata else ""
    except Exception:
        pass
    return {"kind": "pdf", "title": str(title), "text": text, "marked": text, "links": links, "published": ""}


def parse_plain(text: str) -> dict:
    text = _clean(text)
    uris = [u.rstrip(".,;:") for u in _URL_IN_TEXT.findall(text)]
    links = [{"n": i + 1, "url": u, "text": ""} for i, u in enumerate(dict.fromkeys(uris))]
    return {"kind": "text", "title": "", "text": text, "marked": text, "links": links, "published": ""}


def _is_pdf(content_type: str, url: str, raw: bytes) -> bool:
    return "pdf" in (content_type or "").lower() or url.lower().split("?")[0].endswith(".pdf") or raw[:5] == b"%PDF-"


def build_page(url: str, final_url: str, status: int | None, content_type: str, raw: bytes, via: str,
               secs: float) -> Page:
    page = Page(url=url, final_url=final_url, status=status, via=via, fetched_at=_now(), secs=round(secs, 1))
    if status is None or status >= 400:
        page.error = f"HTTP {status}" if status else "no response"
        return page
    try:
        parsed = parse_pdf(raw) if _is_pdf(content_type, final_url, raw) else parse_html(raw, final_url)
    except Exception as e:  # unreadable file: report it, don't crash the trail
        page.error = f"could not read page ({type(e).__name__})"
        return page
    for k, v in parsed.items():
        setattr(page, k, v)
    page.redirected = _redirected(url, final_url)
    page.ok = len(page.text) > 300
    if not page.ok:
        page.error = "page has almost no text (it may need JavaScript)" if parsed["kind"] == "html" else "no text"
    return page


# ------------------------------------------------------------------ fetching

def _requests_get(url: str):
    last = None
    for _ in range(2):  # one retry on a timeout or dropped connection
        try:
            r = requests.get(url, headers=HEADERS, timeout=(10, config.FETCH_TIMEOUT), allow_redirects=True)
            return r.status_code, r.url, r.headers.get("content-type", ""), r.content, None
        except (requests.Timeout, requests.ConnectionError) as e:
            last = e
        except requests.RequestException as e:
            return None, url, "", b"", type(e).__name__
    return None, url, "", b"", type(last).__name__ if last else "error"


def _curl_get(url: str):
    """Same honest user agent, different HTTP client: some hosts stall Python's client but answer curl."""
    with tempfile.NamedTemporaryFile() as body:
        try:
            out = subprocess.run(
                ["curl", "-sSL", "--max-time", str(int(config.FETCH_TIMEOUT)), "-A", config.USER_AGENT,
                 "-o", body.name, "-w", "%{http_code}\t%{url_effective}\t%{content_type}", url],
                capture_output=True, text=True, timeout=config.FETCH_TIMEOUT + 5)
        except Exception as e:
            return None, url, "", b"", type(e).__name__
        parts = (out.stdout or "").split("\t")
        if len(parts) < 3 or not parts[0].isdigit() or parts[0] == "000":
            return None, url, "", b"", (out.stderr or "curl failed").strip()[:80]
        return int(parts[0]), parts[1] or url, parts[2], open(body.name, "rb").read(), None


_ROBOTS: dict[str, object] = {}


def robots_allows(url: str) -> bool:
    """Respect robots.txt for our user agent. If robots.txt can't be read, allow (the usual convention)."""
    from urllib.robotparser import RobotFileParser
    p = urlparse(url)
    host = f"{p.scheme}://{p.netloc}"
    rp = _ROBOTS.get(host)
    if rp is None:
        rp = RobotFileParser()
        try:
            r = requests.get(host + "/robots.txt", headers=HEADERS, timeout=6)
            rp.parse(r.text.splitlines() if r.status_code == 200 else [])
        except Exception:
            rp.parse([])
        _ROBOTS[host] = rp
    return rp.can_fetch("PatientZero", url)


def fetch_live(url: str) -> Page:
    """Fetch with our honest user agent. If Python's client is refused or stalls, try curl once with the SAME
    user agent: some hosts block the client library, not the identity. A refusal of our identity is respected."""
    t = time.time()
    if not robots_allows(url):
        page = Page(url=url, final_url=url, via="live", fetched_at=_now())
        page.error = "the site's robots.txt asks automated tools not to fetch this page"
        return page
    status, final, ctype, raw, err = _requests_get(url)
    via = "live"
    if status in (403, 429, 503) or (status is None and err in ("ReadTimeout", "ConnectTimeout", "Timeout",
                                                                 "ConnectionError")):
        c_status, c_final, c_ctype, c_raw, c_err = _curl_get(url)
        if c_status is not None:
            status, final, ctype, raw, err, via = c_status, c_final, c_ctype, c_raw, None, "live (curl)"
        else:
            err = c_err or err
    page = build_page(url, final, status, ctype, raw, via, time.time() - t)
    if status is None:
        page.error = f"no response ({err})"
    return page


# ------------------------------------------------------------------ web archive (Wayback Machine)

def archive_capture(url: str, near: str = "") -> str:
    """Timestamp (YYYYMMDDhhmmss) of the successful archive capture of `url` closest to `near` (YYYY-MM-DD),
    or the latest one. Empty if the archive has none."""
    params = {"url": url, "output": "json", "filter": "statuscode:200", "fl": "timestamp"}
    if near:
        params.update(closest=near.replace("-", "")[:8], sort="closest", limit="1")
    else:
        params.update(limit="-1")
    try:
        r = requests.get("https://web.archive.org/cdx/search/cdx", headers=HEADERS, timeout=20, params=params)
        rows = r.json() if r.status_code == 200 and r.text.strip() else []
    except Exception:
        return ""
    stamps = [row[0] for row in rows[1:] if row and str(row[0]).isdigit()]
    return stamps[0] if stamps else ""


def fetch_archived(url: str, near: str = "") -> Page | None:
    """The archive copy of `url` closest to `near` (YYYY-MM-DD), or the latest one. None if there is none."""
    ts = archive_capture(url, near)
    if not ts:
        return None
    t = time.time()
    raw_url = f"https://web.archive.org/web/{ts}id_/{url}"   # id_ = the original bytes and original links
    status, final, ctype, raw, err = _requests_get(raw_url)
    page = build_page(url, url, status, ctype, raw, "web archive", time.time() - t)
    page.archive_url = f"https://web.archive.org/web/{ts}/{url}"
    page.archived_on = f"{ts[:4]}-{ts[4:6]}-{ts[6:8]}"
    page.redirected = False
    if status is None:
        page.error = f"archive copy did not load ({err})"
    return page


# ------------------------------------------------------------------ saved copies

def _cache_file(url: str):
    return config.CACHE / (hashlib.sha1(url.encode()).hexdigest()[:20] + ".json")


def save(page: Page, key: str | None = None) -> None:
    config.CACHE.mkdir(parents=True, exist_ok=True)
    _cache_file(key or page.url).write_text(json.dumps(asdict(page)))


def load(url: str) -> Page | None:
    f = _cache_file(url)
    if not f.exists():
        return None
    try:
        p = Page(**json.loads(f.read_text()))
    except Exception:
        return None
    p.via = f"saved copy ({p.via}, fetched {p.fetched_at[:16].replace('T', ' ')})"
    return p
