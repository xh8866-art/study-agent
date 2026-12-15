# Slide-deck scale check

Offline, no model calls, on **synthetic** 150-slide decks (`python scale_check.py`). It checks loading, grouping, search and limits. It does **not** measure answer, guide or quiz quality on real slides, which needs a live model and real decks.

## 1. Loading a 150-slide .pptx

- File size 1.43 MB; loaded, chunked and indexed in 0.1 s.
- Slides used: 96 of 150 (average 40 words each).
- Not used, and reported in the app: 16 x hidden slide; 30 x no text, probably an image (OCR is not supported); 8 x under 10 words of text.

## 2. Study units and model calls

- 96 slides are grouped into **20 study units** (about 193 words each).
- A whole-deck study guide makes one call per unit: **about 20 calls**, not 96. At the roughly 2 s per call measured on Databricks for the sample notes, that is about 0.8 minutes. Not measured on this deck.
- A 10-question quiz samples about 13 units: about 13 calls. One question in the Ask tab is 2 to 3 calls.
- The guide is capped at 40 must-know and 60 if-time points, spread evenly across the deck.

## 3. Does search find the right slide? (best case)

Each of the 96 concept slides was asked about as "what does CONCEPT do in TOPIC", among all 96 slides. Every slide has its own distinctive word, so this is **easier than a real deck**.

| | Right slide first | Right slide in top 3 | Refused as a weak match |
|---|---|---|---|
| Relevance gate off (the default for your own notes) | 95/96 | 95/96 | n/a |
| Gate on (tuned for the sample notes, 4.8) | 95/96 | 95/96 | **1/96** |

Vague questions ("TOPIC jobs", 8 topics) returned a slide from the right topic in the top 4 for 8/8.

The gate refused 1 of 96 good questions on this deck. Its threshold (4.8) was tuned on the sample notes, and search scores depend on the notes being searched, so a number that fits one set of notes can be wrong for another. That is why it is off by default for uploads.

Questions where the right slide was not in the top 3: "what does covering do in SQL". A miss like this usually comes from a word that, after stemming, also appears in many other slides (here every slide's filler text contains "covered", which shares a stem with the concept "covering"). Keyword search cannot tell them apart.

## 4. A picture-heavy deck and the 50 MB limit

- A 150-slide deck with a photo on most slides: **43 MB**. Through the same path as an upload (type, size and readability checks, then indexing) it took 0.3 s and was accepted.
- A file over the limit is refused with: "huge.pptx: over 50 MB".
- Pictures are never read, so a diagram's content is not searchable (no OCR).

## What this does not show

- Quality of answers, guides or quizzes from real slides. Terse bullets with repeated terminology are harder for keyword search than this synthetic deck.
- Behaviour with slides exported from Google Slides or Keynote, or with unusual layouts. PDF decks work through the page loader, and a PDF page with no text layer is skipped like an image slide.
