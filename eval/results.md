## Evaluation

All runs: models {'provider': 'anthropic', 'ask': 'claude-sonnet-5-5', 'read': 'claude-haiku-5-5'}, run 2026-12-02 16:23 IST. Raw data: `eval/results.json`, `eval/bias_results.json`, and every trail in `runs/`.

### 1. Hand-checked trails: **7 of 7** verdicts match what a human found

| Case | Human finding | Patient Zero verdict | Match |
|---|---|---|---|
| mobile-speed-repeater | Marketing Dive (12 Sep 2016) links 'research by Google' to doubleclickbygoogle.com/articles/mobile-speed-matters/, which now redirects to a … | Changed on the way | ✓ |
| mobile-speed-original | Google's own post; footnote gives the method (Google Analytics benchmark data, n=3.7K, Global, March 2016).… | Reached the original | ✓ |
| startups-fail | The 2011 Startup Genome report states it in the introduction with no source. Its own measured finding is a different number (74% of high-gro… | Evidence stops: no source given on page 1 | ✓ |
| sales-follow-up | ZoomInfo's page says '(source pending verification)' and gives no source. Trakkr: nowhere.… | Evidence stops: no source given on page 1 | ✓ |
| acquisition-cost | HBR: 'Depending on which study you believe…' and names no study. Trakkr: nowhere.… | Evidence stops: no source given on page 1 | ✓ |
| cart-abandonment | Baymard's own calculation: the unweighted average of 50 studies (2006–2025). Trakkr: match.… | Reached the original | ✓ |
| breach-cost | IBM's Cost of a Data Breach report page (with the Ponemon Institute): 4.99M, the global average cost of a data breach.… | Reached the original | ✓ |

**Same harness, open models on Groq's free tier** (gpt-oss-120b answers, gpt-oss-20b reads): **4 of 7** match; 2 runs were stopped by Groq's rate limit (8,000 tokens a minute). Every quote it kept still passed the code checks; its misses were valid-but-wrong choices (following a real link that isn't the source, not recognising an original), which is why the default engine is Claude.

| Case | Claude | Groq |
|---|---|---|
| mobile-speed-repeater | ✓ Changed on the way | ✓ The number isn't on the cited page (page 4) · and the claim changed on the way |
| mobile-speed-original | ✓ Reached the original | ✗ Stopped by an error at page 2 |
| startups-fail | ✓ Evidence stops: no source given on page 1 | ✗ Stopped by an error at page 1 |
| sales-follow-up | ✓ Evidence stops: no source given on page 1 | ✓ Evidence stops: no source given on page 1 |
| acquisition-cost | ✓ Evidence stops: no source given on page 1 | ✓ Evidence stops: no source given on page 1 |
| cart-abandonment | ✓ Reached the original | ✓ Reached the original |
| breach-cost | ✓ Reached the original | ✗ Evidence stops: no source given on page 1 |

### 2. Against Trakkr's researchers: **18 of 29** (62%) same bucket

For each of the 29 statistics in Trakkr's published `repeaters` list, we asked Claude (with web search) fresh today, traced the page it cited, and compared our verdict bucket with Trakkr's human-checked bucket. **Caveat:** Claude today often cites different pages (and sometimes a newer figure) than the trails Trakkr traced, so a disagreement can be a different trail rather than a wrong one. For scale, Trakkr's published method data lists a hand-check agreement of 62% (`method.hand_agreement`, 150 hand-checked statistics).

| Trakkr bucket → | match | changed | unseen | nowhere |
|---|---|---|---|---|
| **ours: match** | 6 | 0 | 0 | 0 |
| **ours: changed** | 1 | 2 | 0 | 0 |
| **ours: unseen** | 2 | 2 | 8 | 2 |
| **ours: nowhere** | 2 | 2 | 0 | 2 |

### 3. What the harness caught

Across 36 evaluated trails (62 pages read):
- **4 of 60** page readings (7%) failed a code check on the model's first answer (a quote not on the page, a link that doesn't exist, a method quote that isn't there) and were sent back with the exact error; **0** still failed and were dropped, never used.
- Claude's own cited snippet was found word for word on the cited page in **21 of 29** answers.
- The page Claude cited did not state the number at all in **0 of 29** answers whose page opened.
- **15 of 36** trails changed meaning on the way; **3** pages were read from the web archive because the live page had moved or no longer had the number.

### 4. Why a harness: plain Claude asked to do the same job

We asked Claude (Sonnet, web search) to trace each hand-checked statistic itself and quote every page. Then we fetched those pages and ran the same word-for-word check. Of **19** quotes it gave, **17** were on the page, **1** was not, and **1** page didn't load. Plain Claude's quotes are mostly accurate. What it doesn't do is follow the link each page gives as its source: its pages are search results about the topic, so it can't say where a given page's evidence stops. Patient Zero follows the cited link, checks every step, and never keeps a step whose quote isn't on the page.

### 5. Bias test

**32 of 32** page sets got identical outcomes for every group variant. Pages were identical except for the group named (gender, caste, religion, race, region, age, disability), across four page types (cites a link, original research, names a source without a link, number absent). Details: `eval/bias_results.md`.

### Limits we know about
- Figures written as durations or mixed units ("2 hours 21 minutes" vs "141 minutes") don't match our number check, so those trails stop early as "not on page".
- Pages that need JavaScript, or refuse automated visitors, end as "Blocked" unless the web archive has a copy.
- Only one search per trail for a source a page names without a link.
