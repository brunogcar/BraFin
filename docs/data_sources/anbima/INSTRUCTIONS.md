<- Back to [ANBIMA ETTJ](ARCHITECTURE.md)

# ANBIMA ETTJ — INSTRUCTIONS

Rules of engagement for the ANBIMA ETTJ sub-domain. Read before
editing. [1.0.0.42] this file joins the docs-reorganization round
(the family's docs had shipped as architecture prose only).

## NEVER DO

1. **NEVER POST without `escolha=2`.** It is the form's own radio
   choice — the SAME POST without it answers an empty body (verified
   live: 23/12 answered 0 bytes until the field joined). The body is
   always `{"escolha": "2", "Idioma": "PT", "Dt_Ref": <dd/mm/yyyy>,
   "saida": "csv"}`.

2. **NEVER treat an empty HTTP 200 as a portal failure.** An empty
   200 means THE DATE IS NOT PUBLISHED YET — the ladder walks back
   one business day at a time (max 7), and only the 7th consecutive
   empty day is the honest give-up. Conversely a non-200 or an
   `httpx` error IS a failure (no walk-back).

3. **NEVER anchor the ladder on the host's clock.** The start date is
   the BRASÍLIA day (`data_sources/b3/_br_date.br_today`) — a UTC
   host flips the day at 21:00–03:00 BRT and asks for "tomorrow"
   ([1.0.0.41] deepseek P2-4).

4. **NEVER let `_in_circular` go sticky.** The flag is CONSUMED by
   the `Vertices` header it classifies ([1.0.0.41] the reorder case)
   AND armed by a circular heading in BOTH branches — outside a
   section and at a section-ending line ([1.0.0.42] z.ai's residual:
   the heading can land directly after a main-table row, no blank
   line). A sticky or un-armed flag lands the circular pref rates on
   the IPCA curve.

5. **NEVER `INSERT OR REPLACE` a circular row.** The Circular 3.361
   rows carry `from_circular: True` and land with `INSERT OR IGNORE`
   — they only FILL the short vertices (21/42/63) the main table
   lacks; the MAIN table wins a disagreement. Flipping the verb
   silently replaces the curve with the circular table's values.

6. **NEVER store the bond-error section.** `Erro Título a Título`
   (LTN/NTN-F/NTN-B fit errors) rides the same CSV — parsed past,
   never stored (member-grade detail, not charted).

7. **NEVER store raw PT-BR number strings in the DB.** Parse at the
   fetcher boundary via `_br_number` (comma decimals, dot thousands,
   BOTH scientific mantissas — `1,17E-02` and `1.2E-03`). The
   dot-mantissa form used to lose its dot (`12E-03` = 0.012, 10×
   high — [1.0.0.41] deepseek P3-1).

8. **NEVER turn an empty long-end cell into an observation.** From
   ~2520 days on only IPCA is published; the empty cells skip
   (`rate is None → continue`). `None` means "no data", never 0.

9. **NEVER write to `ettj.db` from a query function.** All query
   reads open read-only (`connect(read_only=True)`); writes happen
   only in `sync_engine.py`.

10. **NEVER run network calls in tests.** The pins ride the VERBATIM
    live fixture (`tests/data_sources/anbima/test_ettj_source.py`'s
    `_CSV`) and monkeypatched `httpx.post` responses.

## ALWAYS DO

1. **ALWAYS use `from __future__ import annotations`** at the top
   of every `.py` file (the project convention).

2. **ALWAYS keep dates ISO at the boundary.** `ref_date` is
   `YYYY-MM-DD`; only the POST body formats `dd/mm/yyyy`
   (`Dt_Ref`).

3. **ALWAYS let the observations ACCUMULATE.** One sync = one
   business day's curve; previous curve dates are never deleted —
   the accumulated history is the point of reading ANBIMA direct
   (the DDM page shows 3 dates, the DB owns every synced day).

4. **ALWAYS stamp the ref_date that actually LANDED** in
   `sync_state` (the ladder's winning date, not the requested one)
   — `last_date` and the payload's `last_date` must agree.

5. **ALWAYS answer the zero-parse verdict as an ERROR** ("O CSV veio
   (HTTP 200) porém o parser respondeu 0 observações — o formato
   mudou? Nada gravado.") — never "ok with 0 rows".

6. **ALWAYS use PT-BR for user-facing strings** — the sync's error
   messages, the WebUI's degradation notes ("Curvas de juros
   indisponíveis — sincronize a fonte anbima-ettj (ANBIMA — ETTJ)
   na página Sincronização.").

7. **ALWAYS keep the `anbima-ettj` key four-way agreement**: the
   sync registry entry (`skills/_base/sync_guard.py`), the
   freshness key (`skills/_freshness.py`), the Sincronização page's
   coverage line (`webui/routes/sync.py`), and the WebUI's
   degradation note name the SAME key.

8. **ALWAYS run `py_compile` on changed files before declaring
   done** (`python3 -c "import py_compile;
   py_compile.compile('<file>', doraise=True)"`).

9. **ALWAYS update these docs when the endpoint contract, the CSV
   shape, or the sync semantics change** — the docs are part of the
   contract.

## See also

- [`ARCHITECTURE.md`](ARCHITECTURE.md) — file map + endpoint + DB.
- [`API.md`](API.md) — the query functions + sync contract.
- [`CHANGELOG.md`](CHANGELOG.md) — version history.
