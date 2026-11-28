# Subtitle Style Rules (Vietnamese target)

All values are **configurable starting defaults**, to be tuned with real samples (decision D-012). Violations produce quality flags in the editor and in `GET /projects/{id}/qa-flags`; they never silently change text.

| Rule | Default | Flag |
|---|---|---|
| Max lines per subtitle | 2 | `too_many_lines` |
| Max characters per line | 42 | `line_too_long` |
| Reading speed (characters per second) | <= 17 target, warn above ~20 | `cps_high` |
| Min duration | 1000 ms | `too_short` |
| Max duration | 7000 ms | `too_long_duration` |
| Min gap between consecutive entries | 80 ms | `gap_small` |
| Overlap inside a track | not allowed unless flagged | `overlap` |
| Unchanged Chinese characters left in translation | none | `untranslated` |
| Empty translation | none | `empty_translation` |
| Translation much longer than source | ratio threshold configurable | `suspicious_length` |

## Line wrapping
- Wrap at word boundaries; prefer balanced lines (bottom line not longer than top when possible).
- Do not break inside a proper name, number with unit or a glossary term.
- Count characters in Unicode code points (Vietnamese diacritics must not break counting; normalize to NFC before measuring).

## Display
- Dialogue and on-screen text have separate default positions/styles (e.g. on-screen text at top or a distinct style) so they do not overlap visually.
- Italic/colors for off-screen or multiple speakers are optional per project, not automatic.

## Prompting
The translation prompt receives the limits for the track so the provider can shorten; post-validation still flags overruns. Never truncate automatically.
