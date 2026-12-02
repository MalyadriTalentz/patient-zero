"""Scholarly tools: OpenAlex search (papers with DOIs, years, citation counts, abstracts) and DOI verification."""
from __future__ import annotations

import re
import threading
import xml.etree.ElementTree as ET
import time

import requests
from urllib.parse import unquote

from .fetch import HEADERS
from .textcheck import norm

OA = "https://api.openalex.org/works"


def _abstract(inv: dict | None) -> str:
    if not inv:
        return ""
    pos = [(i, w) for w, idx in inv.items() for i in idx]
    return " ".join(w for _, w in sorted(pos))


def openalex_search(query: str, n: int = 6, since: int | None = None) -> list[dict]:
    """Peer-reviewed or preprint works matching the query, with an abstract, most relevant first."""
    flt = "type:article|review|preprint,has_abstract:true"
    if since:
        flt += f",from_publication_date:{since}-01-01"
    try:
        r = requests.get(OA, headers=HEADERS, timeout=20, params={
            "search": query, "per-page": n, "filter": flt,
            "select": "id,doi,title,publication_year,cited_by_count,type,primary_location,authorships,"
                      "abstract_inverted_index,open_access,is_retracted"})
        if not r.ok:   # OpenAlex's keyless daily budget is shared per network and runs out: fall back, and say so
            STATUS["openalex"] = f"unavailable (HTTP {r.status_code})"
            return crossref_search(query, n, since)
        STATUS["openalex"] = "ok"
        rows = r.json().get("results", [])
    except Exception as e:
        STATUS["openalex"] = f"unavailable ({type(e).__name__})"
        return crossref_search(query, n, since)
    return [_item(w) for w in rows]


STATUS = {}   # which paper index answered, for the run's methods log


def crossref_search(query: str, n: int = 6, since: int | None = None) -> list[dict]:
    """Fallback paper search: Crossref works that have an abstract."""
    flt = "has-abstract:true" + (f",from-pub-date:{since}" if since else "")
    try:
        r = requests.get("https://api.crossref.org/works", headers=HEADERS, timeout=20, params={
            "query.bibliographic": query, "rows": n, "filter": flt,
            "select": "DOI,title,abstract,issued,container-title,author,type,is-referenced-by-count"})
        items = r.json()["message"]["items"] if r.ok else []
    except Exception:
        return []
    out = []
    for m in items:
        doi = m.get("DOI", "")
        out.append({"title": (m.get("title") or [""])[0], "year": ((m.get("issued") or {}).get("date-parts") or [[None]])[0][0],
                    "doi": f"https://doi.org/{doi}" if doi else "", "cites": m.get("is-referenced-by-count", 0), "type": m.get("type"),
                    "venue": (m.get("container-title") or [""])[0],
                    "authors": [f'{a.get("given", "")} {a.get("family", "")}'.strip() for a in (m.get("author") or [])[:3]],
                    "url": f"https://doi.org/{doi}", "oa_url": "", "index": "Crossref",
                    "abstract": re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", m.get("abstract") or "")).strip()[:3000], "retracted": False})
    return [x for x in out if x["title"] and len(x["abstract"]) > 200]


def _item(w: dict) -> dict:
    loc = w.get("primary_location") or {}
    src = (loc.get("source") or {}).get("display_name") or ""
    authors = [a["author"]["display_name"] for a in (w.get("authorships") or [])[:3] if a.get("author")]
    return {"title": w.get("title") or "", "year": w.get("publication_year"), "doi": w.get("doi") or "",
            "cites": w.get("cited_by_count", 0), "type": w.get("type"), "venue": src, "authors": authors,
            "url": (w.get("doi") or loc.get("landing_page_url") or w.get("id") or ""),
            "oa_url": (w.get("open_access") or {}).get("oa_url") or "",
            "abstract": _abstract(w.get("abstract_inverted_index"))[:3000], "openalex": w.get("id"),
            "retracted": bool(w.get("is_retracted"))}


def by_title(title: str) -> dict | None:
    """The same paper in the open index, matched by title (at least 80% of the title's words). Never a guess: no match, no paper."""
    clean = re.sub(r"\s[-|·]\s.{0,40}$", "", title or "")
    words = lambda t: set(re.findall(r"[a-z0-9]+", norm(t)))   # punctuation must not break the match
    want = words(clean)
    if len(want) < 5:
        return None
    for w in openalex_search(clean[:200], 3) + pubmed_search(f"{clean[:200]}[title]", 2):
        have = words(w["title"])
        if len(want & have) / len(want) >= 0.8 and len(want & have) / max(1, len(have)) >= 0.8:
            return w
    return None


def lookup(url: str, title: str = "") -> dict | None:
    """A paper page we can't read (JavaScript-only, or the publisher refuses scripts): find the same paper in
    OpenAlex by its PubMed id or DOI and use the abstract there. We never retry the refused page itself."""
    u = unquote(url)
    m = re.search(r"pubmed\.ncbi\.nlm\.nih\.gov/(\d+)", u) or re.search(r"ncbi\.nlm\.nih\.gov/pubmed/(\d+)", u)
    key = f"pmid:{m.group(1)}" if m else None
    pmc = re.search(r"(PMC\d+)", u)
    if not key and pmc:
        key = f"pmcid:{pmc.group(1)}"
    if not key:
        d = re.search(r"(10\.\d{4,9}/[^\s?&#]+)", u)
        key = f"doi:{d.group(1).rstrip('.')}" if d else None
    if not key:
        return by_title(title)
    try:
        r = requests.get(f"{OA}/{key}", headers=HEADERS, timeout=15)
        return _item(r.json()) if r.ok else by_title(title)
    except Exception:
        return by_title(title)


def verify_doi(doi: str, title: str = "") -> dict:
    """Does the DOI exist in Crossref, and does its title match the one cited? (Catches invented citations.)"""
    d = re.sub(r"^https?://(dx\.)?doi\.org/", "", (doi or "").strip(), flags=re.I)
    if not d:
        return {"doi": "", "exists": None, "title_match": None}
    for wait in (0, 2, 5):  # Crossref rate-limits bursts (429): back off, never guess
        time.sleep(wait)
        try:
            r = requests.get(f"https://api.crossref.org/works/{d}", headers=HEADERS, timeout=15)
        except Exception as e:
            r = None
            err = type(e).__name__
            continue
        if r.status_code not in (429, 503):
            break
    if r is None:
        return {"doi": d, "exists": None, "title_match": None, "error": err}
    if r.status_code == 404:
        return {"doi": d, "exists": False, "title_match": False}
    if not r.ok:
        return {"doi": d, "exists": None, "title_match": None, "error": f"HTTP {r.status_code}"}
    m = r.json().get("message", {})
    real = (m.get("title") or [""])[0]
    a, b = set(norm(real).split()), set(norm(title).split())
    match = bool(a and b) and len(a & b) / max(1, min(len(a), len(b))) >= 0.6
    return {"doi": d, "exists": True, "title_match": match if title else None, "crossref_title": real,
            "year": ((m.get("issued") or {}).get("date-parts") or [[None]])[0][0],
            "journal": (m.get("container-title") or [""])[0], "retracted": "retract" in (real or "").lower()}


def apa(src: dict) -> str:
    """A short APA-style reference from what we actually retrieved."""
    au = src.get("authors") or []
    who = (", ".join(au[:2]) + (" et al." if len(au) > 2 else "")) if au else (src.get("site") or "")
    yr = src.get("year") or "n.d."
    venue = f" {src['venue']}." if src.get("venue") else ""
    link = src.get("doi") or src.get("url") or ""
    return f"{who} ({yr}). {src.get('title', '').rstrip('.')}.{venue} {link}".strip()


# ------------------------------------------------------------------ PubMed / PMC through NCBI's official E-utilities API

EUTILS = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"
_ncbi_lock, _ncbi_last = threading.Lock(), [0.0]
DESIGN = {"Meta-Analysis": "meta-analysis or systematic review", "Systematic Review": "meta-analysis or systematic review",
          "Randomized Controlled Trial": "randomised experiment", "Observational Study": "observational study"}


def _ncbi(endpoint: str, **params):
    """NCBI asks for at most 3 requests a second without a key: we space ours out."""
    with _ncbi_lock:
        time.sleep(max(0.0, 0.36 - (time.time() - _ncbi_last[0])))
        _ncbi_last[0] = time.time()
    try:
        r = requests.get(EUTILS + endpoint, params={**params, "tool": "patientzero"}, headers=HEADERS, timeout=20)
        return r if r.ok else None
    except Exception:
        return None


def _txt(el) -> str:
    return re.sub(r"\s+", " ", "".join(el.itertext())).strip() if el is not None else ""


def pubmed_fetch(pmids: list[str]) -> list[dict]:
    """Title, abstract, year, authors, journal, DOI, PMC id and INDEXED publication types for each PubMed id."""
    r = _ncbi("efetch.fcgi", db="pubmed", id=",".join(pmids), retmode="xml") if pmids else None
    if r is None:
        return []
    out = []
    try:
        root = ET.fromstring(r.content)
    except ET.ParseError:
        return []
    for a in root.iter("PubmedArticle"):
        # the article's own ids only: a.iter() would also walk the reference list and take a cited paper's DOI
        ids = {i.get("IdType"): (i.text or "") for i in a.findall("PubmedData/ArticleIdList/ArticleId")}
        types = [_txt(t) for t in a.iter("PublicationType")]
        pmid = _txt(a.find(".//PMID"))
        year = _txt(a.find(".//JournalIssue/PubDate/Year")) or _txt(a.find(".//ArticleDate/Year")) or \
            (re.search(r"\d{4}", _txt(a.find(".//JournalIssue/PubDate/MedlineDate"))) or [""])[0]
        authors = [f'{_txt(x.find("ForeName"))} {_txt(x.find("LastName"))}'.strip() for x in list(a.iter("Author"))[:3]]
        doi = ids.get("doi", "")
        out.append({"title": _txt(a.find(".//ArticleTitle")), "year": int(year) if year.isdigit() else None,
                    "doi": f"https://doi.org/{doi}" if doi else "", "pmid": pmid, "pmcid": ids.get("pmc", ""),
                    "venue": _txt(a.find(".//Journal/Title")), "authors": [x for x in authors if x],
                    "url": f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/", "oa_url": "",
                    "abstract": " ".join(_txt(x) for x in a.iter("AbstractText"))[:4000], "pub_types": types,
                    "indexed_design": next((DESIGN[t] for t in types if t in DESIGN), None),
                    "retracted": "Retracted Publication" in types})
    return out


def pubmed_search(query: str, n: int = 4, since: int | None = None) -> list[dict]:
    term = query + (f" AND {since}:3000[dp]" if since else "")
    r = _ncbi("esearch.fcgi", db="pubmed", term=term, retmax=n, retmode="json", sort="relevance")
    try:
        ids = r.json()["esearchresult"]["idlist"] if r is not None else []
    except Exception:
        ids = []
    return [x for x in pubmed_fetch(ids) if x["abstract"]]


def pmc_fulltext(pmcid: str) -> str:
    """Open full text of a PubMed Central article, as plain text (body only: no reference list)."""
    r = _ncbi("efetch.fcgi", db="pmc", id=re.sub(r"\D", "", pmcid), retmode="xml")
    if r is None:
        return ""
    try:
        body = ET.fromstring(r.content).find(".//body")
    except ET.ParseError:
        return ""
    if body is None:
        return ""
    parts = []
    for el in body.iter():
        if el.tag in ("title", "p", "td", "th"):
            t = _txt(el)
            if t:
                parts.append(("\n" + t) if el.tag == "title" else t)
    return "\n".join(parts)


def ncbi_lookup(url: str) -> dict | None:
    """A pubmed.ncbi or pmc.ncbi page (they need JavaScript or refuse scripts): the same record through the API."""
    u = unquote(url)
    m = re.search(r"pubmed\.ncbi\.nlm\.nih\.gov/(\d+)", u) or re.search(r"ncbi\.nlm\.nih\.gov/pubmed/(\d+)", u)
    pmc = re.search(r"(PMC\d+)", u)
    if m:
        got = pubmed_fetch([m.group(1)])
    elif pmc:   # the PMC record names its own PubMed id
        r = _ncbi("efetch.fcgi", db="pmc", id=pmc.group(1)[3:], retmode="xml")
        try:
            pmid = next((_txt(x) for x in ET.fromstring(r.content).iter("article-id") if x.get("pub-id-type") == "pmid"), "")
        except Exception:
            pmid = ""
        got = pubmed_fetch([pmid]) if pmid else []
        if got:
            got[0]["pmcid"] = pmc.group(1)
    else:
        return None
    return got[0] if got else None
