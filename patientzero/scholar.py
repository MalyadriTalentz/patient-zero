"""Scholarly tools: OpenAlex search (papers with DOIs, years, citation counts, abstracts) and DOI verification."""
from __future__ import annotations

import re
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
        rows = r.json().get("results", []) if r.ok else []
    except Exception:
        return []
    return [_item(w) for w in rows]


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


def lookup(url: str) -> dict | None:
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
        return None
    try:
        r = requests.get(f"{OA}/{key}", headers=HEADERS, timeout=15)
        return _item(r.json()) if r.ok else None
    except Exception:
        return None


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
