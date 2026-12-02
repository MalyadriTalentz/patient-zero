"""Deterministic checks. Everything the model says about a page is verified here against the saved page text."""
import re

_TRANS = str.maketrans({
    "‘": "'", "’": "'", "‚": "'", "‛": "'", "′": "'",
    "“": '"', "”": '"', "„": '"', "″": '"',
    "‐": "-", "‑": "-", "‒": "-", "–": "-", "—": "-", "−": "-",
    " ": " ", " ": " ", " ": " ", "​": "", "‌": "", "‍": "", "﻿": "",
    "­": "", "…": "...",
})
MARKER = re.compile(r"\s?\[L\d{1,4}\]")  # the link markers we add for the model: "research by Google [L12]"


def norm(s: str) -> str:
    """Lowercase, unify quotes/dashes/spaces, collapse whitespace."""
    s = (s or "").translate(_TRANS)
    return re.sub(r"\s+", " ", s).strip().lower()


def loose(s: str) -> str:
    """norm() without link markers and without punctuation, keeping what matters in figures (4.99, 1,285, 53%, $)."""
    s = norm(MARKER.sub("", s or ""))
    s = re.sub(r"[^\w%$€£₹.,\- ]+", " ", s)
    s = re.sub(r"(?<!\d)[.,]|[.,](?!\d)", " ", s)
    s = re.sub(r"(?<!\w)-|-(?!\w)", " ", s)  # bullets and dashes, but keep 3-second, e-commerce
    return re.sub(r"\s+", " ", s).strip()


def quote_on_page(quote: str, page_text: str) -> tuple[bool, str]:
    """Is `quote` on the page word for word? Returns (ok, how).

    how: "exact" (after normalising quotes, dashes and spaces), "loose" (ignoring punctuation),
    "segments" (the quote uses "..." and every piece is on the page, in order), or why it failed.
    """
    q = MARKER.sub("", quote or "").strip()
    q = re.sub(r"^\s*(?:[-*•>#]+|\d+[.)])\s+", "", q).replace("**", "").strip()  # markdown bullets/bold
    if len(norm(q)) < 8:
        return False, "quote missing or too short"
    if norm(q) in norm(page_text):
        return True, "exact"
    lp = loose(page_text)
    if loose(q) in lp:
        return True, "loose"
    parts = [p for p in re.split(r"\[\.\.\.\]|\.\.\.", q.translate(_TRANS)) if len(loose(p)) >= 12]
    if len(parts) >= 2:
        pos = 0
        for p in parts:
            i = lp.find(loose(p), pos)
            if i < 0:
                return False, "not on page"
            pos = i + len(loose(p))
        return True, "segments"
    return False, "not on page"


def context(quote: str, page_text: str, width: int = 260) -> str:
    """The quote with some surrounding page text, for display. Empty if not found."""
    t = re.sub(r"\s+", " ", page_text or "")
    q = re.sub(r"\s+", " ", MARKER.sub("", quote or "")).strip()
    i = t.lower().find(q.lower()) if q else -1
    if i < 0:
        return ""
    a, b = max(0, i - width), min(len(t), i + len(q) + width)
    return ("…" if a else "") + t[a:b] + ("…" if b < len(t) else "")


# ------------------------------------------------------------------ numbers

_WORDS = {w: i for i, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen "
    "sixteen seventeen eighteen nineteen twenty".split())}
_WORDS.update({"thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90,
               "hundred": 100})
_WORD_RE = "|".join(sorted(_WORDS, key=len, reverse=True))
_FRACTIONS = {"half": 50.0, "a third": 33.3, "one third": 33.3, "a quarter": 25.0, "one quarter": 25.0,
              "two thirds": 66.7, "two-thirds": 66.7, "three quarters": 75.0, "three-quarters": 75.0}
_NUM = re.compile(r"(?<![\w.])(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d+))?(?!\d)")
_WORDNUM = re.compile(rf"\b({_WORD_RE})(?:[- ]({_WORD_RE}))?\b")
_RATIO = re.compile(rf"\b(\d+|{_WORD_RE})\s+(?:in|out of)\s+(\d+|{_WORD_RE})\b")


def _val(w: str) -> float | None:
    w = w.strip()
    if w.isdigit():
        return float(w)
    return float(_WORDS[w]) if w in _WORDS else None


def numbers_in(text: str) -> list[tuple[float, str]]:
    """Every number in a text as (value, kind): "digits", "words" (five -> 5) or "ratio" (one in four -> 25)."""
    t = norm(text)
    out: list[tuple[float, str]] = []
    for m in _NUM.finditer(t):
        out.append((float(m.group(1).replace(",", "") + ("." + m.group(2) if m.group(2) else "")), "digits"))
    for m in _RATIO.finditer(t):
        a, b = _val(m.group(1)), _val(m.group(2))
        if a is not None and b:
            out.append((round(100 * a / b, 1), "ratio"))
    for m in _WORDNUM.finditer(t):
        a, b = _WORDS[m.group(1)], _WORDS.get(m.group(2) or "", None)
        if b is not None and a >= 20 and 0 < b < 10:
            out.append((float(a + b), "words"))       # twenty-five
        else:
            out.append((float(a), "words"))
            if b is not None:
                out.append((float(b), "words"))
    for w, v in _FRACTIONS.items():
        if re.search(rf"\b{w}\b", t):
            out.append((v, "ratio"))
    return out


def figure_values(figure: str) -> list[float]:
    """The numbers that make up a figure: "$4.99 million" -> [4.99], "5 to 25 times" -> [5, 25], "one in five" -> [20].

    Digits win; then ratios; then number words. Years are dropped unless they are the only number.
    """
    found = numbers_in(figure)
    for kind in ("digits", "ratio", "words"):
        vals = [v for v, k in found if k == kind]
        if vals:
            if kind == "digits":
                nonyear = [v for v in vals if not (1900 <= v <= 2100 and v == int(v))]
                vals = nonyear or vals
            return list(dict.fromkeys(vals))
    return []


def _close(a: float, b: float) -> str | None:
    if abs(a - b) < 1e-9:
        return "exact"
    if round(a) == round(b) or abs(a - b) <= 0.02 * max(abs(a), abs(b)):
        return "approx"
    return None


def figure_in_text(figure: str, text: str) -> tuple[str, list[float]]:
    """Does `text` state the figure? Returns ("exact" | "approx" | "absent", matched values).

    Every number in the figure must appear ("5 to 25" needs 5 and 25). "approx" covers rounding (70.22 vs 70)
    and words or ratios (five vs 5; one in four vs 25%).
    """
    want = figure_values(figure)
    if not want:
        return "absent", []
    have = numbers_in(text)
    worst, hit = "exact", []
    for w in want:
        best = None
        for v, kind in have:
            c = _close(w, v)
            if c == "exact" and kind != "digits":
                c = "approx"
            if c == "exact":
                best = "exact"
                break
            if c == "approx":
                best = "approx"
        if best is None:
            return "absent", hit
        hit.append(w)
        if best == "approx":
            worst = "approx"
    return worst, hit


def first_figure(claim: str) -> str:
    """The first figure-like phrase in a pasted claim: "53%", "$4.99 million", "5 to 25 times", "one in four"."""
    t = (claim or "").translate(_TRANS)
    pats = [
        r"[$€£₹]\s?\d[\d,]*(?:\.\d+)?\s?(?:million|billion|trillion|m|bn|k)?\b",
        r"\d[\d,]*(?:\.\d+)?\s?(?:%|percent|per cent)",
        r"\d[\d,]*(?:\.\d+)?\s?(?:to|-)\s?\d[\d,]*(?:\.\d+)?\s?(?:times|x|%)?",
        rf"\b(?:{_WORD_RE}|\d+)\s+(?:in|out of)\s+(?:{_WORD_RE}|\d+)\b",
        r"\d[\d,]*(?:\.\d+)?",
        rf"\b(?:{_WORD_RE})\s+times\b",
    ]
    for p in pats:
        m = re.search(p, t, re.I)
        if m:
            return m.group(0).strip()
    return ""


def footnotes_for(figure: str, text: str) -> dict[str, str]:
    """Footnotes attached to the lines that state the figure: "…3 seconds to load 6" or "…load [6]" or a "6" alone on
    the next line, matched to the LAST later line that starts with that number ("6 Google Data, … n=3.7K")."""
    lines = [ln.strip() for ln in (text or "").split("\n")]
    out: dict[str, str] = {}
    for i, ln in enumerate(lines):
        if not ln or figure_in_text(figure, ln)[0] == "absent":
            continue
        refs = re.findall(r"\[(\d{1,3})\]", ln) + re.findall(r"(?<=[a-z.%)\"'])(\d{1,2})$", ln)
        if i + 1 < len(lines) and re.fullmatch(r"\[?\d{1,3}\]?", lines[i + 1]):
            refs.append(lines[i + 1].strip("[]"))
        for n in refs:
            for later in reversed(lines[i + 2:]):
                m = re.match(rf"^\[?{n}\]?[.):]?\s+(\S.{{10,500}})$", later)
                if m:
                    out[n] = m.group(1)
                    break
    return dict(list(out.items())[:5])
