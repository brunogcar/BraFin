"""core/version.py — [1.0.0.57] THE ONE VERSION STAMP.

[1.0.0.57] THE FOUR-FRONTIER-REVIEWS-EXECUTED + THE USER'S-NEW-REPORTS
ROUND — the user's own asks (the new 📋 Resumo tab BEFORE 📌 Posições
"to show Resumo" — the spreadsheet's own columns, "MAX and MIN are the
patrimonio, the rest i guess you can figure out whats what and how to
calc it", "instead of color background, use the colors to the font",
"also add 💾 Exportar a tabela 🖼️ PNG 📊 XLSX 📄 HTML to those
tables"; the b3_dividends "[b3_div] never finishes as it tries to
fetch everything and its slow" + the PETR4 probe warning "check fix
or remove this warning, PETR - PETR3 - PETR4 i dont know what should
you look for in that db"; the delivery page "again page got worse,
less info, less tables, less emotes" + the split install commands +
"and tests"; the README update) + the FOUR frontier reviews of the
56 commit (mistral · deepseek · openai · z.ai — every P1/P2/P3
executed, adjudicated or pinned) + the review of the 56 commit + the
general bug hunt the round asked for.

Z.AI'S P1 — THE ZOO LEAK, DEAD (the round's only REJECT): the 56
round's raising-ladder pin called _ZOO() without the database_root
fixture, so its synthetic instruments.db went to the PRODUCTION root
— a fresh clone went 3-RED on every tier (the completeness pins read
a table-less partial file as a real sync) and a real-catalog box grew
8 zoo rows per suite run. The fixture joins (one word), the
completeness pins skip on a partial catalog (a file existing is not
a sync), the tripwire watches the b3 catalogs themselves now (shadow
copy + shape compare + restore — the dividends twin that pre-existed
at 55 rides the same belt).

MISTRAL'S F1 + OPENAI'S P2-1 + DEEPSEEK'S P2-2 + Z.AI'S P3, CONVERGED
— THE ONE CLOCK, COMPLETED: the 56 round moved the 🎯 Meta mensal
bar's MONTH KEY to brazil_now() but left the paid filter on the HOST
clock, so a UTC host (docker's default) disagreed with its own bar
for ~3h every day — mistral EXECUTED the seam (card 200,00 vs bars
0,00 at 2027-01-01T02:00Z) and all four reviews named it. Every
'today' in portfolio_provents reads Brasília now (the _today()
helper), the pin's min(host, BRT) crutch is RETIRED, and the pin
carries the tz_sensitive marker (the TZ=UTC CI leg owns exactly this
seam). The boundary repro runs through the real rig: the card and
the bars agree on BOTH sides of the Brasília midnight.

OPENAI'S P2-2 + MISTRAL'S F2 + MISTRAL'S TICK NOTE — THE PROVENTOS
TICK'S OWN HONESTY ROUND: the 56 shape destroyed both charts at
fetch START (a slow tick left the canvases BLANK — the charts now
die only when the new pane replaces the old one, after the
generation check), a tick that answered an error/empty payload
replaced the working pane with the error box (a refresh never blanks
a working view — the PROV_ERR harness run executes the guard), and
the old boot's 60s interval + document-level visibilitychange
listener leaked forever across HTMX re-entries (the frozen st.view
kill-check never fired while its $() found the NEW pane — the BOOT
EPOCH on window retires both, and the listener REMOVES ITSELF). The
sort twin keys the TABLE inside the pane now (deepseek's P3-3 —
same-named columns can never cross-restore).

DEEPSEEK'S P2-1 — THE PURE-SHORT COMPOSITE: "any short → —" threw
away the one honest number a pure-short book owns (Σcost ÷ Σqty with
both negative = the average SHORT price). The guard is the MIXED
book's alone now: pure-long keeps its composite, pure-short finally
gets its own, mixed stays "—" — the pure-short pin rides beside the
56 mixed one.

THE B3 STRAGGLER PIN'S THREE KNOBS (z.ai's P3 + openai's P2-3 +
deepseek's P3-1): the 0.25s submit gate is a module constant now
(_SUBMIT_FLOOR — the pin shrinks all three knobs together, the
machine-speed margin ~0.10s → ~0.29s), and the publication wait is
on the OBSERVABLE (the cache itself, bounded), never a fixed 300ms
sleep.

THE DEAD-BRANCH DETECTOR'S OWN GRAMMAR (mistral's F4 + openai's
P3-4 + z.ai's #9): `for (; 0; )` flags now (the cond-slot literal
the 56 regex missed), `do { … } while (0)` is SPARED (its body runs
once — the 56 verdict was wrong for the form), and the supported
grammar is NAMED exactly in the harness (the falsy loop literals,
the if mispaste shapes, and what stays outside: 0.0 · 0x0 · 0n ·
!true · while (null) · compounds — a parser's job, on the record).

THE FRESHNESS WALK'S PER-FILE MEMO (mistral's F5 + openai's P3-5 +
deepseek's P3-4 + z.ai's #7): the barrier's success path walked
~25 catalogs with a read-only connection each on every bridge click
— verdicts that only change when a DB is WRITTEN. Each probe keys
its file's own (mtime, size, inode) now: an unchanged file answers
from memory, a sync that lands re-probes exactly that db (the
signature IS the invalidation — no TTL window in file mode).

THE USER'S OWN TWO — the b3_dividends walk and the 📋 Resumo tab:
the walk's retry ladder never rides a TIMEOUT again (the ladder was
built for the portal's 403/429 rate-limits — a hung source retried
TWICE with the family sleeps: 3×8s + 4s + 10s = 38s per root, ×15
roots ÷ 6 workers ≈ two-and-a-half minutes before the breaker could
trip; a timeout raises after the first attempt now and a dead
source aborts in ~25s), and the health probe's notes lead with the
SOURCE-level read ("a fonte não está respondendo (sonda de saúde:
…)") — the ticker that confused the user leaves the messages, and
the abort detail no longer repeats it. The Resumo tab is the FIRST
carteira tab: one row per year (aportes · retiradas · compras ·
vendas · proventos · patrimônio fim · MAX · MIN · variação), the
sign colors on the FONT, the 💾 PNG/XLSX/HTML export quartet, the
/resumo deep link, and its own service + routes + pins
(portfolio_yearly.py — the ladder's own run_qty × the cotahist
close at each pregão, the proventos entitlement join, the Caixa
ledger).

THE DELIVERY PAGE'S OWN ROUND: the 56 page was thinner than the 54
one ("again page got worse, less info, less tables, less emotes") —
the 57 page restores the full detail + the tables + the emotes, and
the commands split into THREE blocks each with its own copy button
(install+run · git · tests), plus the review prompt block.
"""

__version__ = "1.0.0.57"
