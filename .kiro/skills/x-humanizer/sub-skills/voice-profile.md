# Sub-skill: Build / update the Voice & Brand Profile

Builds or refreshes `../../../steering/voice-profile.md` so every writing skill in
this project drafts in the user's real voice instead of a generic "human" voice.
The core path needs only the user's own writing.

## When this runs

- User says "build my voice profile", "learn my voice", or invokes
  `x-humanizer --mode profile`.
- Also offer it the first time a writing skill runs and finds `filled: no`.

## Inputs (any one is enough)

1. **Scraped corpus (default for this project).** The user's own tweets already
   scraped by Apify into the `tweets` / `voice_corpus` tables. Prefer original
   posts and threads over replies; weight better-performing tweets higher.
2. **Pasted samples.** 3-6 of the user's own real X posts pasted in. Enough for
   a first pass when the corpus is not loaded yet.
3. **Manual.** The user can also state their niche, rules, word list and links.

## Steps

1. Gather 3+ real samples of the user's writing (more is better; the full corpus
   is best).
2. Extract the voice fingerprint from the samples, not from assumptions: sentence
   rhythm, recurring openers and closers, punctuation habits (including whether
   they use lowercase starts or `..` pauses), favored vocabulary, words they
   avoid, emoji/hashtag behavior.
3. Infer audience and pillars from the sample topics; confirm rather than guess.
4. Capture hard rules, the user's word list (use / avoid) and CTA/link style the
   samples reveal or the user states.
5. Write `../../../steering/voice-profile.md`: fill sections 1-5, copy the 2-4
   strongest lines verbatim into "Signature examples", and set the Status block to
   `filled: yes`, `source: <corpus|pasted|manual>`, `updated: <today>`. Keep the
   frontmatter block at the top of the file unchanged.
6. Show the filled profile for approval before saving; tell the user every writing
   skill will now match it automatically.

## Hard rules

- Build the fingerprint from the user's ACTUAL samples. Never invent a voice.
- Preserve their quirks (a favorite phrase, an unusual rhythm). Those are the
  point; only the generic AI-tell scrub applies to drafts later, not to the profile.
- With only 3 samples, say it is a first pass; suggest re-running on the full corpus.
- Never put anything the user did not provide into the file.

## Related

- The filled profile is read by this project's writing skills before they draft.
- Re-run any time the user's voice or focus shifts.
