<- Back to [DDM Cambial](ARCHITECTURE.md)

# DDM Cambial — INSTRUCTIONS

Rules of engagement for the DDM cambial sub-domain. Read before
editing. [1.0.0.42] this file joins the docs-reorganization round
(the subfolder had shipped with ARCHITECTURE.md only).

## NEVER DO

1. **NEVER read a table's class, id or tab position.** Every table
   on the page owns the same four columns and the parser classifies
   each by its FIRST data row's own label shape (`_classify`) — the
   anchor-free discipline the 1.0.0.39 redesign taught every DDM
   family. A nav/footer table that classifies `''` is IGNORED, never
   an error.

2. **NEVER treat `--` as 0.** It is the DDM missing-value marker —
   `parse_br_number` answers `None`; downstream `None` renders as
   "—" and is excluded from sums.

3. **NEVER store PT-BR value strings in the DB.** The page's values
   are US$ millions with PT-BR thousands (`-2.842` = -2842):
   parse to REAL at the fetcher boundary via `parse_br_number`.

4. **NEVER key the weekly rows by anything but the week's START
   date.** `ref` = `period_start` ISO; the year-crossing week
   (`28/12 a 02/01/2027`) reads both years (the end's year owns the
   start unless the range crosses New Year — `_week_range`'s own
   rule).

5. **NEVER let a "Últimos N" summary row hijack `doze_meses`.**
   [1.0.0.42] z.ai's P3-5 (repro'd on 41): any "Últimos N" label
   used to win the twelve-month seat — the row must carry its own
   number ("12") or its name ("doze").

6. **NEVER trust a malformed week label.** `Semana de 32/13 a
   40/14/2026` answers `None` ([1.0.0.41] z.ai P3-5) — day/month
   validation on BOTH ends, never a garbage ref.

7. **NEVER answer "ok" from a zero-parse.** A fetched page that
   parses to ZERO observations (no summary row, no histórico row)
   is an ERROR: the HTML lands under `<data_root>/ddm_dumps/`
   (evidence, ≤3 per slug with the `.reason.txt` twins) and the
   sync_state row is POISONED (`synced_at=""`) so freshness reads
   stale immediately. A 1.0.0.41 review found the sibling failure
   mode: a tbody-LESS table whose header rode as the first data
   row silently DROPPED the weekly histórico behind a green "ok" —
   `first_data_row` strips the header vocabulary before `_classify`
   ever reads a label.

8. **NEVER write to `cambial.db` from a query function.** All query
   reads open read-only; writes happen only in `sync_engine.py`.

9. **NEVER run network calls in tests.** The pins ride synthetic
   HTML fixtures and monkeypatched `fetch_cambial_page`.

## ALWAYS DO

1. **ALWAYS use `from __future__ import annotations`** at the top of
   every `.py` file (the project convention).

2. **ALWAYS send the full browser headers** (`BROWSER_HEADERS` from
   `data_sources/ddm/_base/fetcher_base` — the full Chrome shape
   minus Accept-Encoding, the set every DDM fetcher but focus wears
   since 1.0.0.39). The DDM WAF is site-wide.

3. **ALWAYS full-replace the summary table** (`DELETE FROM
   cambial_summary` then INSERT the five rows) — it is the page's
   CURRENT picture; a dropped key clears, never ghosts.

4. **ALWAYS re-stamp on a good run** (`checked_in=True`): the
   check-in IS the freshness. The stamp's `last_date` is the page's
   own "Dados até dd/mm/yyyy" (the summary's bare date as fallback)
   — never the sync's wall clock.

5. **ALWAYS read the CHARTS oldest-first, the TABLES newest-first**
   ([1.0.0.42] — the user's ask: "newest date is on the left and
   oldest is on the right, unlike all other charts, invert that").
   `by_scope` serves newest-first; the WebUI charts reverse the
   rows, the tables keep the page's order.

6. **ALWAYS anchor the /ano dólar line on the YEAR-END PTAX** when
   the row's ref is a bare year ([1.0.0.42]: December's PTAX when
   the year closed, else the latest month the series carries) — the
   month-keyed lookup never matches a year.

7. **ALWAYS use PT-BR for user-facing strings** — the KPI labels
   (Hoje · Semana · Mês · Ano · Últimos 12 meses), the degradation
   note ("Fluxo cambial indisponível — sincronize a fonte
   ddm-cambial (DDM — fluxo cambial) na página Sincronização."),
   the error messages.

8. **ALWAYS keep the `ddm-cambial` key four-way agreement**: the
   sync registry entry, the freshness key, the Sincronização
   coverage line, and the WebUI's degradation note name the SAME
   key.

9. **ALWAYS run `py_compile` on changed files before declaring
   done** (`python3 -c "import py_compile;
   py_compile.compile('<file>', doraise=True)"`).

10. **ALWAYS update these docs when the page shape, the sync
    semantics, or the WebUI family change** — the docs are part of
    the contract.

## See also

- [`ARCHITECTURE.md`](ARCHITECTURE.md) — file map + DB schema.
- [`API.md`](API.md) — the query functions + the sync contract.
- [`CHANGELOG.md`](CHANGELOG.md) — version history.
