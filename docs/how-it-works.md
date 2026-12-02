### The loop

```
question ──► Claude + web search ──► answer with a real citation (url + cited text)
                                         │
                       ┌─────────────────▼─────────────────┐
                       │ open_page(url)                    │  live fetch (honest user agent, robots.txt)
                       │   └ fallbacks, each labelled:     │  → Anthropic web fetch → web archive copy
                       │ text + numbered links [n] saved   │  memory: every page saved with its fetch time
                       └─────────────────┬─────────────────┘
                       ┌─────────────────▼─────────────────┐
                       │ read_page (Claude Haiku, forced   │  "quote the sentence with the number,
                       │ schema-shaped tool call)          │   which link [n] is its source, is this
                       └─────────────────┬─────────────────┘   page the original research?"
                       ┌─────────────────▼─────────────────┐
                       │ CODE CHECKS (no model)            │  quote is on the page word for word
                       │   fail → re-ask once with the     │  the number in the quote matches
                       │   exact error                     │  link [n] exists on the page
                       └─────────────────┬─────────────────┘  method quote is on the page
                                         │
         original + method quoted ◄──────┼──────► link [n] → next page (loop)
                     no source given ◄───┤
     names a source but no link ─► one search, then check the page found
                 number not on page ◄────┘
```

### Tools
- **open_page**: our own fetcher. It returns clean text, text with link markers `[n]`, and the numbered link list. The model can only answer "follow link [n]"; it never chooses a URL.
- **Fallbacks**: Anthropic's web fetch tool, then the Internet Archive copy closest to the citing page's date. When a cited page now redirects elsewhere and the number is gone, the archive copy from the time it was cited is read instead. Every attempt is shown on the card.
- **read_page**: Claude Haiku with a forced, schema-shaped tool call (`record_page`).
- **compare**: finds what changed between a source and the page repeating it (number, measure, population, year, place, certainty). A change is kept only if both sides' words are in the checked quotes.
- **find_named_source**: when a page credits "Google" without a link, one web search per trail, and the page found must actually state the number.

### Memory
- Every fetched page is saved (`cache/`) with its fetch time and route (live, Anthropic fetch, archive), so every quote stays checkable and trails can be replayed.
- Every trail is saved as JSON (`runs/`), with every check, every retry and every failed fetch.

### Guardrails
- **Verdicts are decided by code, not by a model.** A verdict is a pure function of the steps that passed the checks, and it states a fact about where the evidence stops. It never says "false".
- **Nothing unchecked is used.** A quote that isn't on the page, a link number that doesn't exist, or a method quote that can't be found is sent back to the model once with the exact error. If it fails again, it is dropped.
- **Stop rules**: original research with its method quoted, no source, a named source with no link, the number missing, blocked, a loop, 5 pages, or a time budget.
- **Honest fetching**: an honest user agent (`PatientZero/0.1`), robots.txt respected, no disguised browsers, proxies or paywall bypasses. Blocked pages are reported as blocked.
- **Cost guard** on the public demo: saved trails by default, live runs need a click, 3 per session, and an hourly cap.
- **Fairness**: Patient Zero rates pages, not people. The bias test (Evaluation tab) checks that pages identical except for the group named get identical outcomes.
