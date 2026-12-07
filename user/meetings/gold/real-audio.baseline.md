# real-audio (57 min): prompt-change history

Scored by hand against `real-audio.json`. Extraction varies run to run even at temperature=0, so treat single-run numbers as rough. Prompt lives in `src/extract.py`.

## Version scores
| Metric (vs key) | Baseline | v2 | v3 | v4 (current) |
|---|---|---|---|---|
| Required action items found (3) | 2 | 3 | 3 | 3 |
| Owners correct (2) | 0 | 2 | 2 | 2 |
| Due date "lundi soir" kept | no | no | yes | yes |
| Action item precision | 3/5 | 4/7 | 4/4 | 4/4 |
| Must-not items as action items | 2 | 0 | 0 | 0 |
| Duplicates / trivia | - | 3 | 0 | 0 |
| Decisions (expect 0) | 1 | 0 | 1 | 0 |
| Open questions total / valid | 6/3 | 20/3 | 4/~2 | varies |
| Quotes on open questions | 0 | yes | yes | yes |

## What each version changed
- **Baseline**: original prompt. Over-extracted; null owners; no quotes on open questions.
- **v2**: commitments-only action items; owner from speaker label; added quote to open questions (schema change). Fixed quote-check bug (labels inside a quote dropped everything). Side effect: open questions ballooned to 20.
- **v3**: owner is the doer not the asker; keep stated dates; merge duplicate/trivial items; fewer open questions. Action items clean (4/4). Workshop still miscounted as a decision.
- **v4 (locked)**: decision = explicitly agreed/settled only (a future meeting is not a decision); scan transcript to drop answered questions. Decisions fixed to 0. Answered-question rule unreliable in one pass.

## Verify pass (added after v4)
Second LLM call, scoped to **decisions + open questions** (not action items — broad verification dropped the real first-person commitment A3). Drops items the transcript resolves; logs reasons; on API failure leaves notes unchanged. 33 tests pass.

## Still open
- Q1 (workshop date not set) consistently missed.
- "mise à jour knowledge base" question (answered 14:59) sometimes survives; Q3 (KB as a service) flickers in/out.
- Run-to-run variance → need an averaging harness (deferred) for trustworthy comparison.
