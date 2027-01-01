# The BraFin release page — the default template

> **What this is.** The delivery page the user LIKED (1.0.0.60's format) is
> the default for every release from now on. This file + the template next
> to it are the contract. When a release page drifts (over-simplified, no
> tabs, missing copy buttons), RESTORE from here.

## Where things live

| File | Purpose |
| --- | --- |
| `docs/release/release-page-template.html` | the page skeleton — placeholders + the fixed script |
| `docs/release/RELEASE_PAGE.md` | this guide (the rules + the restore prompt) |
| in the assistant's sandbox | `/home/z/my-project/templates/` — the same two files, kept for fresh sessions |

## The rules (what the page MUST always have)

1. **One self-contained HTML file** — no external assets, no JS libraries,
   dark theme, opens straight from a download (works over `file://`).
2. **Tabs** — 🚀 Overview · 📦 Install & commands · 🧠 The reviews, executed ·
   the round's own area panes · ✅ The tiers · 📁 Files · 📨 LLM review prompt.
   Never collapse it into one long page. The hash in the URL follows the tab.
3. **The overview owns**: 4-6 stat cards (big number + one-line story), the
   📌 "What this round is" note (the user's own reports that seeded the
   round, the verdicts), and the TL;DR table (Area · What it does · Source).
4. **The install pane owns**: unpack command, run command, commit+push
   block, the test tiers block — every block behind a working copy button.
5. **Every pre block and every prompt has a working 📋 copy button.**
   The copy engine MUST be the hardened one from the template (the .60 page
   shipped a stray `]` in the script that killed every button on the page —
   a SyntaxError in the script block is the #1 way this breaks).
6. **Rich, not summarized**: tables, code blocks with copy buttons, emotes,
   P1/P2/P3 chips, verdict chips, notes (warn/flag/ok/bad). The user's
   standing complaint is over-simplified pages — when in doubt, ADD detail.
7. **The reviews pane owns**: the verdict-by-verdict table AND the
   "disclosed, not executed" note — a finding deliberately not fixed is
   NAMED with the why, never silently dropped.
8. **The files pane owns**: every changed file with a what-changed line +
   the full commit message behind a copy button.
9. **The prompt pane owns**: the raw next-round LLM review prompt behind a
   copy button (this page is the prompt's only home — the app tab
   retired in 1.0.0.65).

## How to build a release page (the recipe)

1. Copy `release-page-template.html`.
2. Replace every `{{PLACEHOLDER}}`:
   `{{VERSION}}` · `{{ROUND_NAME}}` · `{{ROUND_SUBTITLE}}` ·
   `{{FILES_CHANGED}}` · `{{STAT_CARDS}}` · `{{ROUND_NOTE}}` ·
   `{{TLDR_TABLE}}` · `{{RUN_NOTE}}` · `{{WINDOWS_NOTE}}` (or delete) ·
   `{{REVIEWS_TABLE}}` · `{{REVIEWS_DISCLOSED}}` · `{{AREA_PANE_BUTTONS}}` ·
   `{{AREA_PANES}}` · `{{TIER_DEV}}` · `{{TIER_RELEASE}}` · `{{TIER_PG}}` ·
   `{{TIER_CLOCK}}` · `{{TIER_TZ}}` · `{{NEW_PINS_TABLE}}` ·
   `{{FILES_TABLE}}` · `{{COMMIT_MESSAGE}}` · `{{LLM_PROMPT}}`.
3. Name the file `brafin-<version>.html` and ship it next to the zip.
4. **Verify before shipping**: open the file, click EVERY copy button
   (each must answer "✅ copied!"), click every tab, check the hash-nav
   (`#files` etc. lands on the right pane after reload).

## The restore prompt (paste this when the page drifts)

> You drifted from the release-page format. Restore it now:
> read `docs/release/RELEASE_PAGE.md` and
> `docs/release/release-page-template.html` in this repo (the exact
> delivery-page format I approved — tabs, stat cards, TL;DR table, reviews
> verdict table, tiers, files + commit message, LLM prompt; every block
> behind a working copy button), and rebuild this round's delivery page
> from that template: one self-contained dark HTML file, rich — never
> simplified. If those files are missing in the repo, they also live at
> `/home/z/my-project/templates/` in your sandbox. Do not summarize the
> round into fewer panes; do not drop the copy buttons; do not hand-write
> the page script — use the template's hardened script (a stray bracket
> once killed every button on the page).
