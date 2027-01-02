"""tests/webui/test_static_assets.py — the shipped-frontend pins,
COMPACT ([1.0.0.1] the suite's massive reduction: the 255-test
historical battery is retired; what lives here are the CURRENT
contracts — the cache-version pins, the js_bundle discipline, the
pane-loading surface, and the cut-round's own frontend pins).

Run:  python -m pytest tests/webui/test_static_assets.py -q"""

from __future__ import annotations

import re
from pathlib import Path

from tests.webui.conftest import REPO
from tests.webui.js_bundle import JS_MODULES, WEBUI_JS

APP_CSS = REPO / "webui" / "static" / "css" / "app.css"
TPL = REPO / "webui" / "templates"
_JS = WEBUI_JS
_CSS = APP_CSS.read_text(encoding="utf-8")
_BASE = (TPL / "base.html").read_text(encoding="utf-8")
TAB_PARTIALS = [
    "partials/tab_preco.html", "partials/tab_financials.html",
    "partials/tab_valuation.html", "partials/tab_historical.html",
    "partials/tab_proventos.html", "partials/tab_options.html",
    # [1.0.0.9] the 🤝 Empréstimos tab's own shell (the user's
    # placement: the main company tab bar, right after Opções)
    "partials/tab_emprestimos.html",
    "partials/tab_shareholders.html", "partials/tab_insiders.html",
    "partials/tab_governance.html", "pages/macro.html",
    "pages/mercado.html",
]


# ── the cache-bust pins (the ?v= contract) ──────────────────────────────────

def test_css_and_asset_versions():
    """The live cache-bust versions ride base.html — [1.0.0.13] the
    CACHE-BUST REPAIR round: app.css v=193 → v=194 (the 1.0.0.12
    round changed app.css WITHOUT the bump — the sync tabs' air never
    reached a cached browser; 194 refetches it + the partial-verdict
    amber) and the JS family v=201 → v=202 (20-company-charts.js:
    appendSyncLog's sync.partial label + its seat at the table-refresh
    condition). [1.0.0.14] the JS family v=202 → v=203 (40-sim-widgets:
    the PAINEL LIVE CADENCE + the Simular rename; 80-settings-boot:
    the blurb). [1.0.0.17] the JS family v=203 → v=204 (70-carteira-
    page.js: the LIVE-FIRST Evolução + the Diário - Mensal - Anual
    granularity bar) — app.css stays 194 (the round touched no CSS
    rule — the ALWAYS bump-what-changed discipline).
    [1.0.0.18] the JS family v=204 → v=205 AND app.css v=194 → v=195
    (the four-surface round: the progressive answer's staged paint in
    10-flight-charts.js, the cadence's failed-tick staleness marker in
    40-sim-widgets.js, the macro side-by-side mobile tabs in
    20-company-charts.js, the Posições' Custo Coberto column in
    70-carteira-page.js — and app.css's own tab rules + the three new
    themes' color-scheme rows).
    [1.0.0.19] the JS family v=205 → v=206 AND app.css v=195 → v=196
    (the grid round + the sim twin: the company 1×1 default + the
    manager's eager catalog + the drag's own claim + the one-line
    rows + the transactional reset in 50-grid-system.js; the covering
    legs + the provenance badges + the deferred stale note in
    40-sim-widgets.js and 70-carteira-page.js; the After Hours
    per-paper read + the Contratos (qtd) vocabulary in
    30-ticker-tools.js; the select separator + the mercado day picker
    in 20-company-charts.js — and app.css's own one-line manager rows
    + the menu hover round).
    [1.0.0.20] the JS family v=206 → v=207 AND app.css v=196 → v=197
    [1.0.0.21] the JS family v=207 → v=208 AND app.css v=197 → v=198
    [1.0.0.22] the JS family v=208 → v=209 (the chart tooltip marker)
    (the historical-backfill + painel-polish round: the ticker card's
    day-colored chart + the ⭐ ranking badge + the dot's breathing
    room in 30-ticker-tools.js; the boot reset's both lists + the
    company-identity page tag in 50-grid-system.js — and app.css's
    own is-neg spark palette + the tk-star + the port card's
    width-aware font + the menu's deepened active hover on every
    family).
    [1.0.0.24] the JS family v=210 → v=211 AND app.css v=199 → v=200
    (the menu-reorder + proventos-B3 + investidores-into-fluxo round:
    00-bootstrap.js's mercado loader — the classe param + the fluxo
    investidores seat; 10-flight-charts.js's applyMercadoState — the
    classe pill row survives subtab switches; 20-company-charts.js —
    the [1.0.0.19]-era investidores comment — and app.css's own
    .val-subnav2 dashed-underline rule, the second pill row's own
    look)."""
    # [1.0.0.25] the JS family v=211 → v=212 AND app.css v=200 → v=201
    # (the data_sources/BDI round: 30-ticker-tools.js — the ticker
    # cards' icones-b3 company icon; app.css — the .home-tk-icon pair,
    # the Sync page's .sync-coverage column + the .sync-group-row
    # bands).
    # [1.0.0.28] the JS family v=213 → v=214 AND app.css v=202 → v=203
    # (the POMO4 alignment round: app.css's prov-table badge leak,
    # 20-company-charts's Tipo header, 10-flight-charts's medians
    # timeout).
    # [1.0.0.29] the JS family v=214 → v=215 AND app.css v=203 → v=204
    # (the tabs-wrap + fetch-budget round: app.css — the 📕 card's
    # home-alert-tabs flex-wrap (the "scroll to reach Todos" report) +
    # every range bar's wrap + the 58→64px ex-date track; 10-flight-
    # charts — fetchWithBudget + the medians poller; 30-ticker-tools —
    # the comparison pane's medians poll).
    # [1.0.0.31] the JS family v=215 → v=216 (the medians poller +
    # fetchWithBudget own REAL AbortController budgets — openai's
    # P2-9); app.css stays v=205 (no CSS touched this round).
    # [1.0.0.30] app.css v=204 → v=205 (the proventos-date round: BOTH
    # date tracks fixed 64px — the DPA chip owns the elastic track, a
    # highlighted "Data pag." never ellipsizes; the JS family rides
    # 215 unchanged — no JS touched this round).
    # [1.0.0.26] the JS family v=212 → v=213 AND app.css v=201 → v=202
    # (the debugging + data_sources round: every fix is python-side —
    # the launcher pair, the class-digit map, the R$ mil re-denomination,
    # the zero-session fences, the DDM dedup, the belt hardening, the
    # live-quote walk off the reader's path — so the pins move on the
    # ALWAYS rule alone: a browser holding the old family must never
    # serve one file from the new round beside a cached mate).
    # [1.0.0.42] the JS family v=218 → v=219 + app.css v=206 → v=207
    # (the frontend round: the histogram marker + Mensal pill + the
    # grouped heatmap/table layouts + the left-column prose contract
    # + the yellow patrimônio line + the curvas client default).
    # [1.0.0.45] THE MISSED BUMP REPAIRED — 43 and 44 changed assets
    # WITHOUT bumping the family (the browsers kept serving the
    # 1.0.0.42 files and every shipped UI fix read as "you still
    # didn't do this"): the JS family v=219 → v=220 + app.css
    # v=207 → v=208.
    # [1.0.0.47] the family bump: JS v=221 → v=222 (the DCF+TIR boxes
    # ride the heatmap_boxes renderer — the value cell's chip support
    # in 20-company-charts). app.css stays v=209 (no css change).
    # [1.0.0.50] the family bump: JS v=224 → v=225 (the carteira
    # live no-data controls round + the shared mensal token) —
    # app.css stays v=210 (no css change this round)
    # [1.0.0.51] the family bump: JS v=225 → v=226 (the carteira
    # renderProventos repair + the mensal pills out of the chart card
    # + the anual company-style selector + the dual-color legend + the
    # force-flag delegation; 20-company-charts — the radar explanation
    # pair + the sbs_group pairs) — app.css stays v=210 (no css change:
    # every layout rides existing grids)
    # [1.0.0.52] the family bump: JS v=226 → v=227 + app.css
    # v=210 → v=211 (the valuation TABS branch in
    # 20-company-charts, the Simular live dots in 40-sim-widgets, the
    # macro widget's delta line + the (12m)/(ano) swap in
    # 30-ticker-tools, the anual legend fontColor + the empty-state
    # pills in 70-carteira-page; app.css grows the pair's card look
    # + the macro delta block line)
    # [1.0.0.49] the family bump: JS v=223 → v=224 (the kpi_boxes
    # renderer + the carteira live round) + app.css v=209 → v=210
    # (.val-kpi-boxes — the boxes grid). The changed set:
    # 20-company-charts.js (kpi_boxes) and 70-carteira-page.js (the
    # live mensal/anual round).
    # [1.0.0.53] the family bump: JS v=227 → v=228 + app.css v=211 →
    # v=212 (the POSIÇÕES COLUMN SETTINGS round — the 🧱 popover,
    # the dividend/peso columns, the 💾 PNG/JPG export and the dot
    # move in 70-carteira-page.js; the pos-tools/pos-pop CSS in
    # app.css; the evolução 💾 exports in 10-flight-charts.js).
    # [1.0.0.54] the family bump: JS v=228 → v=229 + app.css v=212 →
    # v=213 (THE POSIÇÕES EXPORT ROUND — the ⠿ drag rows + the 🗑️ hide
    # + the 💾 text + the XLSX/HTML export in 70-carteira-page.js,
    # the dates-back intradiário axis; the radar's name/value cell
    # + the soft palette in 20-company-charts.js; the pos-drag CSS
    # + the pair's same-size boxes + the name/value cell CSS in
    # app.css).
    # [1.0.0.55] the family bump: JS v=229 → v=230 + app.css v=213 →
    # v=214 (the user's own rules round — the per-column foot + the
    # proventos 60s tick in 70-carteira-page.js; the radar's
    # metric-own ladder + the kv range tooltip in
    # 20-company-charts.js; the macro 2×2,5 default + the ⚙️
    # inheritance in 80-settings-boot.js; the always-3-column macro
    # grid + the tightened family rows in app.css).
    # [1.0.0.56] the family bump: JS v=230 → v=231 + app.css v=214 →
    # v=215 (the four-reviews round — the PNG sign colors + the
    # mensal bar's current-month read + the tick's pause/re-arm +
    # the proventos sort twin in 70-carteira-page.js; the macro
    # card's bigger titles + vertical breathing in app.css).
    # [1.0.0.57] the family bump: JS v=231 → v=232 + app.css v=215 →
    # v=216 (the 📋 Resumo tab — the yearly summary table with its
    # FONT-sign colors + the 💾 export quartet, the resumo slug
    # maps in 60-alerts-global.js, and the tick's keep-charts-alive
    # + boot-epoch round in 70-carteira-page.js).
    # [1.0.0.59] the family bump: JS v=233 → v=234 + css v=216 → v=217
    # (the Resumo's own round — the 🧱 Colunas manager + the sheet's
    # own reads changed JS and CSS together).
    # [1.0.0.58] the family bump: JS v=232 → v=233 (css stays v=216 —
    # no css changed): the 📋 Resumo tab's spreadsheet-structure
    # round — the year selector (current year default), the ALL/YEAR
    # views, the sheet's 14 columns, the export quartet riding the
    # visible view (70-carteira-page.js).
    # [1.0.0.68] THE STRUCTURAL CACHE-BUSTER — the tags read the
    # {{ asset_v }} global (webui/templating.py = core.version's ONE
    # stamp), so the literal-version pins are retired: the family
    # cannot drift from the code again (the hand-bump discipline
    # missed .60–.67 — eight rounds of JS changes the browsers never
    # saw). The vendor files stay ?v=47 (frozen third-party libs).
    assert "app.css?v={{ asset_v() }}" in _BASE
    for name in ("00-bootstrap", "10-flight-charts", "20-company-charts",
                 "30-ticker-tools", "40-sim-widgets", "50-grid-system",
                 "60-alerts-global", "70-carteira-page",
                 "80-settings-boot"):
        assert f"{name}.js?v={{{{ asset_v() }}}}" in _BASE
    from webui.templating import templates as _tpl
    from core.version import __version__ as _v
    # [1.0.0.69] THE FINGERPRINT JOINED (the four .68 reviews' one
    # residual: the version stamp alone is only as strong as the bump
    # discipline — an asset-only edit without a core/version.py bump
    # reproduced the .60–.67 stale-cache class). asset_v reads
    # ``{version}-{content8}``: the stamp rides the head (readable,
    # greppable), the 8-hex content hash over the live js/css trees
    # answers the change signal by construction.
    assert _tpl.env.globals["asset_v"]().startswith(_v + "-")
    assert re.fullmatch(r"1\.0\.0\.\d+-[0-9a-f]{8}",
                        _tpl.env.globals["asset_v"]()), (
        "the asset cache-buster must ride the version stamp AND the "
        "live trees' content fingerprint")


def test_the_cache_buster_is_content_derived(tmp_path):
    """[1.0.0.69] THE CONTENT DERIVATION (deepseek P2-1 + openai's
    third P2 + z.ai P3-4 on the .68 — their one ship-differently):
    a JS/CSS edit WITHOUT a core/version.py bump must still change
    every ?v= URL — the eight-round miss class dies by construction,
    not by discipline. The fingerprint walks a temp static tree: the
    same bytes answer the same hash (a rebuild never busts needlessly
    — mtime never rides), and ONE byte-level edit in ONE file answers
    a different hash."""
    from webui.templating import _asset_fingerprint
    static = tmp_path / "static"
    (static / "js" / "modules").mkdir(parents=True)
    (static / "css").mkdir(parents=True)
    (static / "js" / "modules" / "00-bootstrap.js").write_text(
        "// the module body\n", encoding="utf-8")
    (static / "css" / "app.css").write_text(
        ".content { padding: 1px; }\n", encoding="utf-8")
    fp1 = _asset_fingerprint(static)
    assert re.fullmatch(r"[0-9a-f]{8}", fp1)
    # identical bytes → identical fingerprint (rebuild-stable)
    assert _asset_fingerprint(static) == fp1
    # ONE byte-level edit in ONE file → a different fingerprint
    # (the version stamp never moved)
    (static / "css" / "app.css").write_text(
        ".content { padding: 2px; }\n", encoding="utf-8")
    fp2 = _asset_fingerprint(static)
    assert fp2 != fp1, "a CSS edit without a version bump must bust"
    # a NEW file changes it too (the walk sees the whole tree)
    (static / "js" / "modules" / "90-new.js").write_text(
        "// new\n", encoding="utf-8")
    assert _asset_fingerprint(static) != fp2


def test_static_version_bumped():
    """[1.0.0.68] the literal-version guard retired with the family
    discipline it policed: the tags read the {{ asset_v }} global, so
    there is no hand-bumped number to leave stale. What stays is the
    class guard the eight-round miss (.60-.67 changed JS while the
    tags stayed ?v=234 from .59) proves matters: NO live module or
    app.css tag may carry a literal numeric ?v= again — a number is
    the miss class, the version stamp is the fix."""
    base = (TPL / "base.html").read_text(encoding="utf-8")
    # no live module/app.css tag carries a literal numeric family
    assert not re.search(r'modules/[^"?]+\.js\?v=\d', base), (
        "a module tag carries a hand-bumped ?v=N — the miss class "
        "that kept browsers on the .59 JS through .67")
    assert not re.search(r"app\.css\?v=\d", base), (
        "app.css carries a hand-bumped ?v=N — the miss class")
    # the vendor files keep their frozen family (they never change)
    assert 'src="/static/vendor/htmx.min.js?v=47"' in base
    # [1.0.0.69] THE PIN IS TAG-AWARE (deepseek's P3-1 on the .68):
    # base.html's own changelog comments carry literal ?v=234/?v=163
    # strings — a regex over the RAW file must only match the TAG
    # shape (modules/…js?v=N inside a src=), never the comment text.
    # The doctored twin: a comment-shaped ?v=999 must NOT trip, a
    # tag-shaped one MUST.
    _rx = re.compile(r'modules/[^"?]+\.js\?v=\d')
    assert not _rx.search("<!-- [1.0.0.59] THE FAMILY BUMP — ?v=999 "
                          "(the comment's own changelog text) -->")
    assert _rx.search('src="/static/js/modules/00-bootstrap.js?v=999"')
    # the old hand-bumped families never ride a live tag again
    assert "00-bootstrap.js?v=234" not in base
    assert "app.css?v=217" not in base


def test_the_changed_module_is_explicitly_pinned():
    """[1.0.0.14] the openai 1.0.0.13 review's action item — the module
    that CHANGED carries its own named pin. [1.0.0.68] the tags ride
    the {{ asset_v }} global, so the named pin reads the token on the
    round's own changed set — the .68 round's changed modules are
    20-company-charts.js (the tk cell + the annual range semantics),
    30-ticker-tools.js (the popstate alloc leg) and
    70-carteira-page.js (the popstate alloc leg + the resumo % trio's
    plain cells + the live-anual selector's seat): a future edit that
    re-hardcodes a literal version on any of them fails here first."""
    assert "10-flight-charts.js?v={{ asset_v() }}" in _BASE
    assert "20-company-charts.js?v={{ asset_v() }}" in _BASE
    assert "30-ticker-tools.js?v={{ asset_v() }}" in _BASE
    assert "40-sim-widgets.js?v={{ asset_v() }}" in _BASE
    assert "70-carteira-page.js?v={{ asset_v() }}" in _BASE


# ── the js_bundle discipline ─────────────────────────────────────────────────

def test_the_bundle_is_the_whole_client():
    """The concatenation (the browser's own order) carries the app's
    anchors — and it is EXACTLY what js_bundle serves."""
    js = WEBUI_JS
    for anchor in ("function initCarteiraPage()",
                   "function renderValChart(",
                   "function initSidePanel()",
                   "initApp();"):
        assert anchor in js, anchor
    assert js == "".join(
        p.read_text(encoding="utf-8") for p in JS_MODULES)


def test_the_modules_dir_carries_only_the_family():
    mods_dir = REPO / "webui" / "static" / "js" / "modules"
    on_disk = sorted(p.name for p in mods_dir.glob("*"))
    assert on_disk == sorted(p.name for p in JS_MODULES)
    for p in JS_MODULES:
        src = p.read_text(encoding="utf-8")
        assert src.strip(), p.name
        assert src.endswith("\n"), p.name


# ── the lazy-pane surface ─────────────────────────────────────────────────────

def test_pane_loading_include_everywhere():
    """Every lazy pane wears the shared spinner placeholder."""
    inc = (TPL / "partials" / "_pane_loading.html").read_text(encoding="utf-8")
    assert 'class="pane-loading"' in inc
    assert "pane-loading-elapsed" in inc
    assert "pane-spinner" in inc
    assert 'role="status"' in inc
    for rel in TAB_PARTIALS:
        src = (TPL / rel).read_text(encoding="utf-8")
        assert 'class="loading"' not in src, f"{rel} kept a bare placeholder"
        assert 'include "partials/_pane_loading.html"' in src, rel
    js = WEBUI_JS
    assert "function paneTickerTick" in js
    assert "setInterval(paneTickerTick, 1000)" in js
    css = APP_CSS.read_text(encoding="utf-8")
    assert re.search(r"\.pane-spinner\s*\{[^}]*animation", css)
    assert re.search(r"@keyframes pane-spin", css)


def test_pane_loading_http_fragment(client):
    """The served fragment carries the placeholder markup — the include
    renders through the fragment pipeline."""
    r = client.get("/api/webui/company/PETR4/tab/valuation")
    assert r.status_code == 200
    assert 'class="pane-loading"' in r.text
    assert 'pane-loading-elapsed' in r.text


# ── the load-bearing JS glue pins ───────────────────────────────────────────

def test_settings_wire_selector_matches_controls_only():
    src = WEBUI_JS
    assert ("root.querySelectorAll('input[data-key], select[data-key], "
            "textarea[data-key]')") in src
    assert "root.querySelectorAll('[data-key]')" not in src


def test_carteira_views_map_includes_caixa_and_agenda():
    src = WEBUI_JS
    assert "caixa: 'cart-caixa', agenda: 'cart-agenda'" in src


def test_lazy_loaders_carry_flight_tokens():
    src = WEBUI_JS
    for gen in ("st.txsGen", "st.provGen", "st.notasGen"):
        assert gen in src, gen
    assert "if (gen !== st.txsGen || scopeStr() !== wantScope) return;" in src
    assert "if (gen !== st.provGen || scopeStr() !== wantScope) return;" in src
    assert "if (gen !== st.notasGen || st.level.id !== wantAcc) return;" in src


def test_templates_render_pills():
    """The Identificação table ships the ISIN pill; the identity card
    ships the ticker pill; the Insiders nav gains Por Ativo."""
    visao = (TPL / "partials" / "tab_visao_geral.html").read_text(encoding="utf-8")
    assert "header.isin_color" in visao and "v-pill" in visao
    identity = (TPL / "partials" / "identity_card.html").read_text(encoding="utf-8")
    assert "header.ticker_color" in identity and "v-pill-lg" in identity
    ins = (TPL / "partials" / "tab_insiders.html").read_text(encoding="utf-8")
    assert "by_ativo" in ins and "Por Ativo" in ins
    assert 'id="tab-ins-by_ativo"' in ins
    assert "_pane_loading.html" in ins


# ═════════════════════════════════════════════════════════════════════════════
# [1.0.0.0] THE CUT ROUND's frontend pins + [1.0.0.1] their updates
# ═════════════════════════════════════════════════════════════════════════════

class TestTheCurrentFrontend:
    """The HOJE highlight, the DPA chip compact/clamp, the pill's grid
    cell, the narrow-card budget, the JS cluster negative-volume
    inversion — plus the [1.0.0.1] refinements (the resolvedOptions
    guard, the plain string fallback, the amber narrow padding)."""

    @staticmethod
    def _js(name: str) -> str:
        return (REPO / "webui" / "static" / "js" / "modules" / name
                ).read_text(encoding="utf-8")

    def test_the_hoje_highlight(self):
        js30 = self._js("30-ticker-tools.js")
        css = _CSS
        # the renderer compares both date cells against the Brasília day
        assert "function _todayBR()" in js30
        assert "America/Sao_Paulo" in js30
        assert "var _todayBRv = _todayBR();" in js30
        assert "(_exToday ? ' alert-today' : '')" in js30
        assert "(_dueToday ? ' alert-today' : '')" in js30
        assert "(_exToday ? ' · HOJE' : '')" in js30
        # [1.0.0.1] the resolvedOptions guard — an engine that silently
        # ignores the timeZone option must answer "" (never the local
        # day's highlight)
        assert "fmt.resolvedOptions().timeZone !== 'America/Sao_Paulo'" \
            in js30
        # the CSS: amber on both cells + the dark twin
        assert ".home-alert-item .alert-ex.alert-today," in css
        assert ".home-alert-item .alert-due.alert-today {" in css
        assert "color: #b45309;" in css
        assert '[data-theme="dark"] .home-alert-item .alert-ex.alert-today,' \
            in css

    def test_the_dpa_chip_and_the_pill(self):
        import re as _re
        css = _CSS
        js30 = self._js("30-ticker-tools.js")
        # the chip's title carries the FULL value (the clamp's
        # disclosure — [1.0.0.33] the dpa_full_br payload field keeps
        # the full-precision rate where the 1-decimal chip can point)
        assert "var _dpaFull = (it.dpa_full_br || it.value_br || '');" \
            in js30
        assert "valEsc(_dpaFull) +" in js30
        assert "' · Faixa de valor (DPA): '" in js30
        # the non-tabbed chip's compact + clamp twin
        m_chip = _re.search(
            r"\.home-alert-item \.alert-val \.dpa-chip \{[^}]*\}", css)
        assert m_chip and "font-size: 10.5px;" in m_chip.group(0)
        assert "max-width: 100%;" in m_chip.group(0)
        assert "box-sizing: border-box;" in m_chip.group(0)
        # the pill respects its grid cell (the 7-char edge)
        m_pill = _re.search(
            r"\.home-alert-item \.alert-tk \.v-pill \{[^}]*\}", css)
        assert m_pill and "max-width: 100%;" in m_pill.group(0)
        assert "box-sizing: border-box;" in m_pill.group(0)

    def test_the_narrow_card_budget(self):
        import re as _re
        css = _CSS
        m_media = _re.search(r"@media \(max-width: 374px\) \{.*?\n\}",
                             css, re.S)
        assert m_media, "the narrow-card media query must exist"
        block = m_media.group(0)
        assert "52px 40px 64px 52px minmax(36px, 1fr);" in block
        # [1.0.0.1] the amber HOJE chip's own padding drops at the
        # narrow budget (the 0 4px padding ellipsized a highlighted
        # date past the 36px-min tail)
        assert re.search(
            r"\.alert-due\.alert-today \{\s*padding: 0 1px;?\s*\}", block)

    def test_the_js_cluster_negative_inversion(self):
        js30 = self._js("30-ticker-tools.js")
        js70 = self._js("70-carteira-page.js")
        assert "var _volN = typeof it.vol === 'number' ? it.vol : null;" \
            in js30
        assert "} else if (_volN < 0) {" in js30
        assert "else if (r.vol < 0) { volCls = buy ? 'val-neg'" in js70
        # [1.0.0.1] the STRING fallback is PLAIN (19o — never the
        # un-inverted positive rule)
        assert "} else if (String(it.vol_br || '')" not in js30

    def test_the_renderer_picks_the_headers_shape(self):
        js30 = self._js("30-ticker-tools.js")
        assert "items.some(function(x) { return x && x.cluster; })" in js30
        assert "' home-alert-cols-cluster'" in js30
        assert "' home-alert-cols-ex'" in js30


# ═════════════════════════════════════════════════════════════════════════════
# [1.0.0.3] THE CAIXA/LUCRO FRONTEND EVIDENCE (the review of 1.0.0.2's
# gap: the round's caixa prefill + Lucro $ claims rode no static pin —
# the browser-level claim now has a SOURCE-level twin: the exact lines
# the shipped JS carries, pinned so a regression fails HERE first)
# ═════════════════════════════════════════════════════════════════════════════

class TestTheCaixaAndLucroFrontend:
    """The [1.0.0.2] caixa edit prefill (the vocabulary translation),
    the edit-vs-create door (PUT vs POST), and the Lucro $ sign colors
    (rows + the Total foot) — pinned at the exact shipped lines."""

    @staticmethod
    def _js70() -> str:
        return (REPO / "webui" / "static" / "js" / "modules"
                / "70-carteira-page.js").read_text(encoding="utf-8")

    def test_the_edit_prefill_translates_the_rows_vocabulary(self):
        """The movement rows carry the DISPLAY vocabulary ('aporte'/
        'retirada' — funds_report's own) while the form's select owns
        the STORE vocabulary ('deposit'/'withdraw'): the prefill
        translates back BEFORE the fill — both directions, or the
        select renders EMPTY and the first save answers 400."""
        js = self._js70()
        assert "$('cart-fund-kind').value = f" in js
        assert "(f.kind === 'retirada' ? 'withdraw' : 'deposit')" in js

    def test_the_edit_door_puts_never_post_dups(self):
        """An EDIT routes through PUT /funds/{id} (in place — the same
        row); only a CREATE rides the POST door. The doubling never
        lived here — but the pin keeps it that way."""
        js = self._js70()
        assert "st.editFund" in js
        assert "api('PUT', '/funds/' + st.editFund, body)" in js
        assert "api('POST', '/funds', body)" in js
        # the edit branch answers the PUT, the create branch the POST
        assert ("var call = st.editFund\n"
                "      ? api('PUT', '/funds/' + st.editFund, body)\n"
                "      : api('POST', '/funds', body);") in js

    def test_the_lucro_money_cell_wears_the_sign_colors(self):
        """The Lucro $ cell (the rows + the Total foot) rides the SAME
        signed-value vocabulary as Lucro % — signedHtml()'s own
        val-pos/val-neg classes, the neutral zero."""
        js = self._js70()
        # [1.0.0.4] the 1.0.0.3 review's P3 answered: the ONE loose
        # assert ("at least one occurrence anywhere") claimed more than
        # it proved — the ROW cell and the TOTAL foot are pinned as the
        # exact shipped expressions now, each on its own.
        assert "signedHtml(r.profit)" in js
        # [1.0.0.55] the per-column foot maps its own column key — the
        # Lucro $ foot cell is the profit lane of the map's own ternary
        assert "k === 'profit' ? signedHtml(v)" in js
        # the vocabulary itself: positive → val-pos, negative → val-neg,
        # unsigned/zero → val-zero (the CSS keeps zero neutral)
        assert "val-neg" in js and "val-pos" in js and "val-zero" in js
        css = _CSS
        assert ".val-pos {" in css or ".val-pos{" in css
        assert ".val-neg {" in css or ".val-neg{" in css
        # zero stays neutral — never a colored zero
        assert "val-zero" in css

    def test_the_proventos_pane_owns_its_60s_tick_55(self):
        """[1.0.0.55] THE GOAL BARS' OWN TICK (the user's report: "i
        received more proventos and bar to goals, didnt get updated"
        — the pane used to load ONCE per view switch, so a page left
        open never saw a payment date pass or a dividends sync land):
        ONE owned interval (the 49 liveHist rule — a re-render
        replaces the previous timer, never adds), self-clearing the
        moment the pane stops being the visible view. The math's pin
        lives in test_carteira (the goal bars move with new paid
        events).

        [1.0.0.56] F1 — THE HIDDEN TAB PAUSES, NEVER KILLS (mistral's
        F1 + claude's P2-2 on the 55 reviews, converged): the 55
        shape cleared the interval on the first backgrounded tick and
        nothing re-armed it — the tick the round shipped for exactly
        the user's staleness report died on the most common tab habit
        there is. Pinned here: the kill condition owns only the
        leaving-the-view shapes (document.hidden is NOT in it), the
        hidden check is its own PAUSE (a bare return), the
        visibilitychange re-arm exists (the 40-sim module's own
        pattern), and the tick's own refetch ({tick: true}) skips the
        ⏳ spinner (F2 — no flash/scroll jump every 60s)."""
        js = self._js70()
        assert "st.provTimer" in js, (
            "the pane's own interval key")
        assert "clearInterval(st.provTimer)" in js, (
            "a re-render replaces the previous timer — never adds")
        assert "'proventos' || document.hidden" not in js, (
            "the hidden tab must NOT kill the tick (the 56 pause "
            "shape) — document.hidden owns its own bare-return pause")
        assert "if (document.hidden) return;   // pause" in js, (
            "the hidden tab PAUSES the tick — the interval stays "
            "armed")
        assert "visibilitychange" in js, (
            "the back-from-hidden re-arm (the 40-sim pattern)")
        assert "loadProventos({ tick: true })" in js, (
            "the tick's own refetch — and the spinner skip")
        assert "var isTick = !!(opts && opts.tick);" in js, (
            "the tick flag the spinner gate reads")
        assert "if (!isTick) {" in js, (
            "the ⏳ spinner paints on view entry ONLY — a tick "
            "refetch keeps the pane on screen (no collapse/flash)")
        assert ", 60000);" in js, (
            "the 60s cadence — the liveHist family's own")

    def test_the_proventos_repaint_keeps_the_sorts_56(self):
        """[1.0.0.56] F2 (mistral's F2 + claude's P2-2) — THE SORT
        STATE SURVIVES THE 60s REPAINT: the global sort handler stores
        the user's sort as data-sort-col/data-sort-dir ON THE TABLE
        ELEMENT (50-grid-system), so the pane's innerHTML wipe killed
        it every tick — a por-ativo sort snapped back to server order
        after 60s. The remember/restore twin (the positions table's own
        54 pair, carried to the surface the tick keeps re-rendering)
        is pinned by its shipped strings."""
        js = self._js70()
        assert "function provRememberSorts(box)" in js, (
            "the remember twin — read BEFORE the wipe")
        assert "function provRestoreSorts(mem)" in js, (
            "the restore twin — re-applied after the panes render")
        # the twin is WIRED into the render (not just defined)
        assert "var _provSortMem = provRememberSorts(box);" in js, (
            "renderProventos remembers before the innerHTML wipe")
        assert "provRestoreSorts(_provSortMem);" in js, (
            "renderProventos restores after the sub-panes render")
        # the key is the header TEXT (survives a column reorder), and
        # the restore re-applies the direction (one click = asc, the
        # second flips to desc — the handler's own contract)
        assert "m.dir === 'desc'" in js, (
            "a remembered DESC sort restores as desc")

    def test_the_proventos_tick_keeps_charts_and_pane_alive_57(self):
        """[1.0.0.57] THE FOUR-REVIEWS TICK ROUND (openai P2-2 +
        mistral F2 + mistral's tick note + deepseek P3-3):

        · CHARTS ALIVE WHILE IN FLIGHT — the 56 shape destroyed
          st.mixChart/st.tkChart at loadProventos' start (on {tick:
          true} too), so a slow request left both canvases BLANK
          while the tables stayed. The destroy calls now live only
          in renderProventos' three paths — "after the response
          passed the generation check, immediately before the old
          pane is replaced" (openai's own words).
        · A TICK NEVER BLANKS THE PANE — an error/empty payload
          under {tick: true} returns at the opts.tick guard BEFORE
          any innerHTML (the executed twin rides the JS gate's
          PROV_ERR run).
        · THE BOOT EPOCH — root._booted rides the ELEMENT, so an
          HTMX re-entry re-boots a fresh closure while the old
          boot's interval + document-level listener leaked forever
          (the frozen st.view kill-check never fired). The epoch
          lives on window; the interval callback and the listener
          self-retire when a newer boot exists — and the listener
          REMOVES ITSELF (never stacks).
        · THE SORT TWIN'S TABLE IDENTITY — the remember/restore
          pair keys the sortable-table INDEX inside the pane beside
          the header text (deepseek P3-3: same-named columns in one
          pane can never cross-restore)."""
        js = self._js70()
        seg = js[js.index("function loadProventos(opts) {"):
                 js.index("function provRememberSorts")]
        assert ".destroy()" not in seg, (
            "loadProventos must NOT destroy the charts at fetch "
            "start — the canvases stayed BLANK during a slow tick "
            "(openai's P2-2). The destroy calls belong to "
            "renderProventos' paths, after the gen check")
        assert "var isTick" in seg and "api('GET', '/proventos" in seg
        # the tick flag rides into the render + the catch keeps the
        # stale pane on transport errors
        assert "{ tick: isTick }" in seg, (
            "the render learns the tick (the error/empty guards)")
        assert "if (isTick) return;" in seg, (
            "a transport-error tick keeps the live pane")
        assert js.count("if (opts && opts.tick) return;") == 2, (
            "BOTH renderProventos guards (error + empty) keep the "
            "pane under a tick — a refresh never blanks a working "
            "view")
        # the boot epoch: the window key + the two self-retire
        # checks + the listener's own removeEventListener
        assert "window._carteiraBootEpoch" in js, (
            "the boot epoch lives on WINDOW (the element-riding "
            "_booted guard never sees an HTMX re-entry)")
        assert js.count(
            "st.bootEpoch !== window._carteiraBootEpoch") == 2, (
            "BOTH the interval callback AND the visibilitychange "
            "listener self-retire against a newer boot (mistral's "
            "F2)")
        assert "removeEventListener('visibilitychange'," in js, (
            "the old boot's listener REMOVES ITSELF — document-level "
            "listeners never stack across re-entries")
        # the sort twin's table identity (deepseek P3-3)
        assert "tIdx: paneTables.indexOf(t)" in js, (
            "the sort memory keys the TABLE inside the pane — a "
            "same-named column in a second sortable table can "
            "never receive another table's sort")
        assert "tables[m.tIdx] || tables[0]" in js, (
            "the restore re-finds THE SAME TABLE before clicking "
            "its header")

    def test_the_resumo_tab_rides_first_57(self):
        """[1.0.0.57] THE 📋 RESUMO TAB (the user's ask: "before tab
        📌 Posições lets add new tab to show Resumo … instead of
        color background, use the colors to the font … also add 💾
        Exportar a tabela 🖼️ PNG 📊 XLSX 📄 HTML to those tables"):
        the pill rides FIRST in the bar, the pane rides FIRST in the
        DOM, the slug maps own the /resumo URL, the loader is wired
        into switchView, the numbers wear the FONT palette
        (val-pos/val-neg spans, never a background class), and the
        💾 menu carries the quartet."""
        js = self._js70()
        alerts = (REPO / "webui" / "static" / "js" / "modules"
                  / "60-alerts-global.js").read_text(encoding="utf-8")
        # the pill rides BEFORE the positions pill
        i_resumo = js.index('data-view="resumo"')
        i_pos = js.index('data-view="positions"')
        assert i_resumo < i_pos, (
            "the 📋 Resumo tab rides FIRST — before 📌 Posições")
        # the pane rides before the positions pane
        assert js.index('id="cart-resumo"') < js.index(
            'id="cart-positions"'), (
            "the Resumo pane rides first in the DOM too")
        # the slug maps (the /resumo deep link + the pill's own URL)
        assert "resumo: 'resumo'" in alerts, (
            "CART_VIEW_SLUGS owns the resumo slug")
        assert "resumo: 'resumo'" in alerts.replace(
            "CART_VIEW_SLUGS", ""), (
            "CART_VIEW_IDS owns the resumo slug too")
        # switchView wires the loader + the pane map
        assert "resumo: 'cart-resumo'" in js, (
            "the switchView pane map lists the resumo view")
        assert "if (v === 'resumo') loadResumo();" in js, (
            "the lazy loader is wired")
        # the FONT colors (the user's ask — never a background)
        assert "function renderResumo(j)" in js
        assert "'val-pos'" in js and "'val-neg'" in js, (
            "the FONT palette rides the cells")
        # the export quartet
        assert 'data-yrly-export="1"' in js, (
            "the 💾 Exportar button")
        assert 'data-yrly-dl="png"' in js and \
            'data-yrly-dl="xlsx"' in js and \
            'data-yrly-dl="html"' in js, (
            "the 🖼️ PNG · 📊 XLSX · 📄 HTML quartet")
        assert "exportYrlyImage('png')" in js, (
            "the PNG painter rides the canvas")
        assert "/yearly-summary/export" in js, (
            "the XLSX/HTML legs ride the server route")
        # the PNG painter reads the SPAN's own computed color (the
        # sign palette rides the font, the same rule the positions
        # painter owns)
        assert "querySelector('.val-pos, .val-neg, .val-zero')" in js

    def test_the_resumo_tab_owns_the_spreadsheet_shape_58(self):
        """[1.0.0.58] THE RESUMO TAB'S OWN SPREADSHEET STRUCTURE (the
        user's ask: "check the pdfs i want for all the years and for
        each year, with a selection to choose the desired year,
        current should be default … i want it the way its structured
        on the pdfs as i had on my spreadsheet") — the year selector
        (id yrly-year, 'Todos os anos' + one option per year, the
        CURRENT year the default via j.current_year), the ALL walk
        ('Ano' first column) and the YEAR walk (the year itself the
        first column header, the by_year block), the sheet's own 14
        columns in the sheet's own order, and the export quartet
        riding the VISIBLE view (the year param on the XLSX/HTML
        legs, the 15-column PNG painter)."""
        js = self._js70()
        # the year selector — the ask's own three legs
        assert 'id="yrly-year"' in js, (
            "the year selector rides the toolbar")
        assert ">Todos os anos</option>" in js, (
            "the ALL walk is the selector's own first option")
        # [1.0.0.67] the DEFAULT YEAR is the LATEST WITH DATA (the
        # user's own boundary report: a Jan-1st book whose last flow
        # is in December opened on an all-zero calendar year) — the
        # payload's default_year owns the pick, current_year stays
        # the honest fallback
        assert "st.yrlyYear = String(j.default_year" in js, (
            "the latest year WITH data is the default pick")
        assert "j.default_year || j.current_year" in js, (
            "the calendar year stays the honest fallback")
        # the year switch re-renders from the cached payload
        assert "st.yrly = j;" in js, (
            "the payload rides the state")
        assert "renderResumo(st.yrly);" in js, (
            "a year switch re-renders from the cache, no refetch")
        # the two views' own first column
        assert "var firstCol = isAll ? 'Ano' : st.yrlyYear;" in js, (
            "ALL answers 'Ano'; a picked year answers the year itself "
            "— the YEAR.pdf header shape")
        assert "((j.by_year || {})[st.yrlyYear] || {})" in js, (
            "the YEAR walk reads the by_year block")
        # [1.0.0.59] ONE map, FROM THE PAYLOAD (openai's P2 + z.ai's
        # P3-7: the 58 tab re-declared all 14 header/key pairs by
        # hand — the service ships the serialized YRLY_COLUMNS and
        # the tab renders FROM it; the hand-declared array is GONE)
        assert "j.columns || []" in js, (
            "the column set reads the payload's own map")
        assert "['Total', 'total', 'sign']" not in js, (
            "the hand-maintained 14-pair array is retired")
        # [1.0.0.61] THE ONE DECLARATIVE PALETTE (z.ai P2-3 +
        # the-one-thing): the hand-maintained YRLY_PAL copy is RETIRED
        # — the column's own ``signed`` flag from the payload owns
        # the table (the same flag the exports and the PNG painter
        # read; a drifted second copy can never come back)
        assert "YRLY_PAL" not in js.replace(
            "the hand-maintained YRLY_PAL copy is GONE", ""), (
            "a second hand-maintained palette copy is back")
        assert "if (c.signed)" in js, (
            "clsFor reads the column's own signed flag")
        # the 🧱 Colunas manager — the same grammar the Posições
        # table owns (the user's ask: "so we can hide, add new
        # columns, reorganize, not just up and down, etc")
        assert "YRLY_COLS_KEY = 'webui_cart_yrly_cols_v1'" in js
        assert 'data-yrly-cols="1"' in js, "the 🧱 Colunas button"
        assert "renderYrlyColsPop" in js
        assert "data-yrlycol-show" in js, "the Ocultas + row adds back"
        assert "data-yrlyrow=" in js, "the ⠿ drag rows"
        # the toolbar's own layout — Ano LEFT, the buttons RIGHT
        assert 'class="cart-year-picker pos-tools-lead">Ano' in js
        assert "💾 Exportar</button>" in js, (
            "the export button reads just 'Exportar' (the 59 rename)")
        # a click OUTSIDE the pops closes them (the Posições
        # contract the user asked for)
        assert "yrlyClosePops();" in js
        # [1.0.0.59] THE DEEP LINK'S OWN BOOT LOADER — the 57/58 boot
        # lit the pill but never LOADED the pane (a fresh /resumo
        # landing answered an empty table; caught by the round's own
        # browser pass). renderAccountPage's lazy-loader block owns
        # the resumo line now, beside the insiders twin.
        assert "if (st.view === 'resumo') loadResumo();" in js, (
            "the /resumo deep link must load its pane on the boot")
        # the export quartet rides the VISIBLE view AND the visible
        # columns (the 🧱 contract, the same rule Posições owns)
        assert "'&year=' + encodeURIComponent(st.yrlyYear || '')" in js, (
            "the XLSX/HTML legs carry the year param")
        assert "'&cols=' + encodeURIComponent(visCols)" in js, (
            "the XLSX/HTML legs carry the visible-columns param")
        assert "st.yrlyYear === '' || st.yrlyYear === undefined" in js, (
            "the painter/popover read the selector's own state")
        # the PNG painter reads the table's own column count (the
        # label + the 🧱-visible ones — never a constant) AND
        # MEASURES every column (the R$ 1M+ overflow, z.ai's P3-6)
        assert "var ths = trs[0].querySelectorAll('th');" in js and \
            "var cols = ths.length;" in js, (
            "the painter measures the table, not a constant")
        assert "ctx.measureText" in js, (
            "the painter measures the widest cell per column")

    def test_the_png_export_keeps_the_sign_colors_56(self):
        """[1.0.0.56] The user's report: "exporting as png isnt setting
        font colors like on the table for the columns lucro % and
        lucro $" — the canvas painter reads the .val-pos/.val-neg
        span's own computed color (the theme's success/danger), so
        the exported image matches the table in every theme."""
        js = self._js70()
        assert "td.querySelector('.val-pos, .val-neg, .val-zero')" in js, (
            "the painter finds the signed span inside the cell")
        assert "getComputedStyle(sgn).color" in js, (
            "the canvas paints the SPAN's own computed color — the "
            "theme's green/red, not a hardcoded hex")

    def test_the_mensal_bar_reads_the_current_month_56(self):
        """[1.0.0.56] The user's report: "i still think 🎯 Meta mensal
        and 🎯 Meta anual are not displaying current mensal and anual
        proventos, as i got paid today some dividents and it didnt
        sumup in the totals" — the bar's old read was the 12m AVERAGE
        (a payment today moved it by valor÷12 — invisible). The bar
        now reads the CURRENT MONTH's receipts (month_br/month_label
        from the payload); the 12m average rides the tooltip (avg_br
        + avg_pct_br) — pinned by the shipped strings; the math's own
        pin lives in test_carteira."""
        js = self._js70()
        assert "valEsc(ig.month_br) + ' de '" in js, (
            "the bar's head read is the CURRENT MONTH total")
        assert "ig.month_label || 'mês atual'" in js, (
            "the tooltip names the month")
        assert "a média dos últimos 12 meses é" in js, (
            "the 12m average survives on the tooltip")
        assert "valEsc(ig.avg_pct_br || '—')" in js, (
            "the 12m average's own pct rides beside it")


# ═════════════════════════════════════════════════════════════════════════════
# [1.0.0.4] THE TEN-LINE WIDGET — the user's ask ("on 🔧 Gerenciar
# Painel we can config the widgets number of lines from 1 > 9 — make
# the max allowed 10"): the height range is 1,0–10,0 now, in 0,5
# steps. The client's three doors are pinned here (the option loop that
# builds the ⚙️ select, the grid's own clamp, the settings page's own
# loop); the server's read-boundary twin lives in test_painel.py
# (_height_units), and the string-form parse range rides settings.py.
# ═════════════════════════════════════════════════════════════════════════════

class TestTheResumoRound60Frontend:
    """[1.0.0.60] THE RESUMO TAB'S OWN ROUND — the executed review
    findings (mistral F1 + openai P2 + z.ai P2-1: the 🧱 reorder; the
    user's asks: R$ on Proventos, the tabs' own URLs, the new hidden
    columns; z.ai's one-thing: the row badge; the PNG's zebra + the
    TOTAL highlight + the local-date filename)."""

    @staticmethod
    def _js70() -> str:
        return (REPO / "webui" / "static" / "js" / "modules"
                / "70-carteira-page.js").read_text(encoding="utf-8")

    def test_the_reorder_owns_the_rendered_order(self):
        """The 59 render filtered allCols by membership (the payload's
        own order) — the 🧱 drag/▲▼ reorganized NOTHING (pop-only
        theater, all three reviews measured it). The stored order
        owns the table now: visKeys.map(byKey…) — never a filter."""
        js = self._js70()
        assert "var byKey = {};" in js, "the byKey map"
        assert "visKeys.map(function(k) { return byKey[k]; })" in js, (
            "the table's columns read the STORED order — the 59 "
            "allCols.filter kept the canonical order")
        assert ("allCols.filter(function(c) {\n"
                "      return visKeys.indexOf(c.key) >= 0;\n"
                "    });") not in js, (
            "the membership filter is retired")

    def test_the_fresh_store_honors_default_on(self):
        """The user's ask ("hide them at first"): a fresh store shows
        the payload's default_on columns only — the six new .60
        columns wait in 🧱 Ocultas."""
        js = self._js70()
        assert "c.default_on !== false" in js, (
            "yrlyVisibleCols reads the payload's own default_on")

    def test_proventos_joins_the_signed_palette(self):
        """mistral's polish + the user's R$ ask: a short payer's
        debit reads RED. [1.0.0.61] the palette is declarative now —
        prov rides the SAME signed flag every signed column reads
        (YRLY_SIGNED server-side; pinned in the columns payload)."""
        from webui.services.carteira.portfolio_yearly import YRLY_SIGNED
        assert "prov" in YRLY_SIGNED
        js = self._js70()
        assert "if (c.signed)" in js, (
            "the table reads the payload's signed flag — prov signs "
            "with it")

    def test_the_row_badges_its_own_dark_tickers(self):
        """z.ai's one-thing: a '—' Lucro row names ITS OWN tickers —
        the badge rides the label cell, the note owns the WHY."""
        js = self._js70()
        assert "r.dark && r.dark.length" in js, "the row's own list"
        assert 'Sem cotação na borda do ' in js, (
            "the badge's title (the string rides a JS concatenation)")

    def test_the_pills_are_anchors_with_their_own_urls(self):
        """The user's ask ("add url for 📌 Posições tab on the links
        on the tab"): every pill is an anchor with its deep link —
        /posicoes included (the 59 viewUrl excluded it)."""
        js = self._js70()
        assert "var pillHref = function(vid)" in js, (
            "the pill href helper")
        assert '<a class="cart-pill' in js, "the anchors"
        # viewUrl carries the posicoes segment now
        assert "return s ? base + '/' + s : base;" in js, (
            "viewUrl owns every slug's segment — the 59 shape "
            "special-cased posicoes back to the bare conta URL")
        # a plain left click stays the in-app switch;
        # [1.0.0.61] z.ai P3-6 + openai P2 — a modified click
        # RETURNS before switchView (Ctrl-click used to open the tab
        # AND switch the current one)
        assert "e.preventDefault();" in js and "e.button !== 0" in js
        assert "return;   // the browser owns the click" in js

    def test_the_png_carries_zebra_and_the_total_highlight(self):
        """The user's ask: the exports "display alternate color lines
        and highlight to total, with bigger font, different
        background and bold data" — the painter's zebra fills, the
        TOTAL row's stronger fill + the 13px bold font, and the
        filename reads the BROWSER's local date (z.ai P3-6:
        toISOString read UTC and stamped tomorrow)."""
        js = self._js70()
        assert "rgba(128,128,128,0.08)" in js, "the zebra fill"
        assert "rgba(128,128,128,0.18)" in js, "the total's fill"
        assert "'700 13px system-ui, sans-serif'" in js, (
            "the TOTAL row's bigger bold font")
        assert "toISOString().slice(0, 10)" not in js, (
            "the UTC filename stamp is retired")
        assert "String(d.getMonth() + 1).padStart(2, '0')" in js, (
            "the local-date helper's own stamp")

    def test_the_posicoes_export_reads_the_one_clock(self):
        """z.ai's P3-6 (openai's P3 twin): the Posições and Resumo
        export stamps read Brasília (the route imports _br_today —
        never the host's date.today)."""
        from pathlib import Path as _P
        _route = _P(REPO / "webui" / "routes" / "portfolio.py") \
            .read_text(encoding="utf-8")
        assert "_br_today().strftime" in _route, (
            "the export stamps read the Brasília clock")
        assert "date.today()" not in _route, (
            "the host-clock stamp is retired")


class TestTheTenLineWidget:

    @staticmethod
    def _js50() -> str:
        return (REPO / "webui" / "static" / "js" / "modules"
                / "50-grid-system.js").read_text(encoding="utf-8")

    @staticmethod
    def _js80() -> str:
        return (REPO / "webui" / "static" / "js" / "modules"
                / "80-settings-boot.js").read_text(encoding="utf-8")

    def test_the_manage_modal_select_builds_to_ten(self):
        """The ⚙️ Gerenciar Painel height select's option loop tops at
        10,0 — 19 half-steps from 1,0 (the loop rides i=2..20, halves:
        1,0 1,5 … 10,0)."""
        assert "for (var i = 2; i <= 20; i++) {" in self._js80()

    def test_the_grid_clamp_accepts_ten(self):
        """The grid's own height clamp accepts exactly 1–10 (a saved 10
        spans its ten tracks; an 11 answers the family default)."""
        js50 = self._js50()
        assert "h >= 1 && h <= 10" in js50
        # the resize grip's live math answers the same ceiling
        assert "Math.min(10, h)" in js50
        # [1.0.0.5] the 1.0.0.4 review's P2 tail: the RESIZE gesture's
        # own rounding expression is a SECOND, distinct clamp — the
        # pointer-drag path recomputes the half-stepped height from the
        # gesture's own arithmetic (not the saved clamp's `h`), so the
        # ten-line ceiling is pinned on BOTH expressions, each on its own
        assert ("Math.min(10, Math.round(((_rs.h + dh) * 2)) / 2)"
                in js50)

    def test_the_settings_page_loop_builds_to_ten(self):
        """The ⚙️ page's own per-widget height select (the grid manager)
        tops at 10 too — the second loop, same language."""
        assert "for (var i = 1; i <= 10; i += 0.5) {" in self._js50()

    def test_the_range_language_is_honest_everywhere(self):
        """The help/hint copy teaches the shipped range — no stale
        "9,0" claim rides a shipped string the user can read."""
        js80 = self._js80()
        assert "1,0–10,0 linhas em passos de 0,5" in js80
        assert "1,0–9,0" not in js80
        assert "1,0–9,0" not in self._js50()


# ═════════════════════════════════════════════════════════════════════════════
# [1.0.0.8] THE TWO FEATURES' OWN SOURCE PINS — the 🤝 Empréstimos
# subtab (the lending renderer's presence) and the 🚀 first-load
# banner (the id the JS boots on). The same style the cut round's
# pins ride: the exact shipped lines, so a regression fails HERE
# first.
# ═════════════════════════════════════════════════════════════════════════════

class TestTheLendingAndFirstLoadFrontend:
    """The lending sub's renderer vocabulary (label · name · the gate)
    and the first-load banner's boot (the id, the auto-start key, the
    once-guard) — pinned on the shipped source."""

    @staticmethod
    def _js30() -> str:
        return (REPO / "webui" / "static" / "js" / "modules"
                / "30-ticker-tools.js").read_text(encoding="utf-8")

    def test_the_lending_renderer_vocabulary(self):
        js30 = self._js30()
        # the pill label + the empty-state name the source answers
        assert "lending: '🤝 Empréstimos'" in js30
        assert ("lending: 'empréstimo de ativos (securities "
                "lending)'") in js30
        # the dispatch gate routes the lending sub through the
        # source-DB renderer ([1.0.0.10] 🎛️ Opções joined the same
        # gate — the market-wide options pane is a source-DB read)
        assert ("data.sub === 'termo' || data.sub === 'after_hours' ||\n"
                "      data.sub === 'options' || data.sub === 'lending'") in js30
        assert "var isLend = data.sub === 'lending';" in js30
        # the lending column family ([1.0.0.10] the market-wide
        # aggregate: Qtd/Preço/Saldo sortable at 3/4/5 — the per-row
        # Tipo/Mercado left with the company pane's own columns)
        assert "'Qtd (ações)',\n           'Preço médio', 'Saldo (R$)'" in js30
        # [1.0.0.69] the Pregão header joins the lending th-num set
        # (the user's alignment report — index 2 was missing)
        assert "isLend ? [2, 3, 4, 5]" in js30

    def test_the_first_load_banner_boot(self):
        js30 = self._js30()
        assert "function initFirstLoadBanner()" in js30
        assert "initFirstLoadBanner();" in js30
        # the auto-start ONCE key + the 1.5s beat + the status line
        assert "'brafin.firstRunStarted'" in js30
        assert "}, 1500);" in js30
        assert ("'Sincronização iniciada — acompanhe na caixa "
                "abaixo.'") in js30
        # the dashboard template carries the banner's own ids
        dash = (TPL / "pages" / "dashboard.html").read_text(
            encoding="utf-8")
        assert 'id="first-load-banner"' in dash
        assert 'id="first-load-sync"' in dash
        assert 'id="first-load-dismiss"' in dash
        assert 'id="first-load-status"' in dash
        assert "first_load" in dash
        # the sync button rides the SAME delegated handler class the
        # Sync page's own button owns (initSyncButtons)
        assert 'class="sync-btn sync-all-btn"' in dash
        # the banner's own amber card
        css = _CSS
        assert ".first-load-banner {" in css
        assert "border-left: 3px solid var(--color-warning);" in css


# ═════════════════════════════════════════════════════════════════════════════
# [1.0.0.17] THE LIVE-FIRST EVOLUÇÃO — the user's ask (LIVE becomes the
# FIRST tab of 💼 Carteira > 📈 Evolução, and the LIVE granularity bar
# flips to Diário - Mensal - Anual): the pill bar's order, the default
# selection, and the URL contract's two ends — pinned on the shipped
# source so a regression fails HERE first.
# ═════════════════════════════════════════════════════════════════════════════

class TestTheLiveFirstEvolucao:
    """LIVE opens the Evolução pill bar (the default selection arms
    'live', the bare evolucao URL = the LIVE family), the granularity
    bar reads Diário - Mensal - Anual, and curva owns its own explicit
    deep link (evolucao-curva) — LIVE's canonical slug is the bare
    evolucao."""

    @staticmethod
    def _js70() -> str:
        return (REPO / "webui" / "static" / "js" / "modules"
                / "70-carteira-page.js").read_text(encoding="utf-8")

    def test_live_is_the_default_and_the_first_pill(self):
        """The default selection arms 'live' (the bare evolucao deep
        link lands on the LIVE family), and the pill bar OPENS with
        LIVE — the dot + LIVE string rides before the Curva/atribuição/
        taxas pills."""
        js = self._js70()
        assert "var tab = st.perfTab || 'live';" in js
        assert "var tab = st.perfTab || 'curva';" not in js
        # the pill order — LIVE first, then Curva, Atribuição, Taxas
        i_live = js.index("liveTabDotHtml() + ' LIVE'")
        i_curva = js.index("pill('curva', '📈 Curva'")
        i_attr = js.index("pill('attr', '🧮 Atribuição'")
        i_taxas = js.index("pill('taxas', '💸 Taxas'")
        assert i_live < i_curva < i_attr < i_taxas
        # the pane order follows the pill order (LIVE's pane mounts
        # first)
        i_pane_live = js.index('id="cart-perf-live"')
        i_pane_curva = js.index('id="cart-perf-curva"')
        assert i_pane_live < i_pane_curva
        # the LIVE tooltip names the sub-abas in the NEW order
        assert ("sub-abas Diário (ao vivo, ganho do dia × o mesmo "
                "dinheiro em IBOV e S&P 500), Mensal (o acumulado do "
                "mês) e Anual (o ganho final de cada pregão)") in js

    def test_the_granularity_bar_reads_diario_mensal_anual(self):
        """The LIVE sub-subtab bar flips: Diário (the live pregão — the
        tab's own headline) opens, Mensal rides the middle, Anual
        closes the bar."""
        js = self._js70()
        i_d = js.index("pill('diario', '⚡ Diário'")
        i_m = js.index("pill('mensal', '📅 Mensal'")
        i_a = js.index("pill('anual', '🗓️ Anual'")
        assert i_d < i_m < i_a
        # the panes follow the same order (the Diário pane first)
        i_pd = js.index('id="cart-perf-diario"')
        i_pm = js.index('id="cart-live-mensal"')
        i_pa = js.index('id="cart-live-anual"')
        assert i_pd < i_pm < i_pa
        # the default sub stays Diário (the live read is the front door)
        assert "var sub = st.liveTab || 'diario';" in js

    def test_the_url_contract_live_is_the_bare_slug(self):
        """The bare evolucao = the LIVE default (the popstate parse
        arms live + diario), and the pill click pushes LIVE's family
        slug as the CANONICAL bare evolucao while curva — no longer
        the default — pushes its OWN explicit evolucao-curva segment."""
        js = self._js70()
        assert ("if (vseg === 'evolucao') { wantPerf = 'live';"
                " wantLive = 'diario'; }") in js
        # curva's click pushes the explicit segment
        assert "var slug = pt === 'curva' ? 'evolucao-curva'" in js
        # LIVE's click pushes the bare evolucao for Diário (the
        # family's other subs keep their own slugs)
        assert (": (st.liveTab === 'anual' ? 'evolucao-live-anual'\n"
                "               : (st.liveTab === 'mensal' ?"
                " 'evolucao-live-mensal'\n"
                "                  : 'evolucao'))));") in js
        # the on-screen default the repaint decision reads
        assert "var prevPerf = st.perfTab || 'live';" in js


class TestThe10020PainelRound:
    """[1.0.0.20] the user's own picks — the Painel surfaces' pins:
    the 📊 ticker card's chart wears the day's color, the 🃏 ranking
    rows carry the ⭐-carteiras badge and the dot's breathing room,
    the 💼 resumo reads its width-aware font, and the ☰ menu's active
    hover deepens on every family."""

    @staticmethod
    def _js30() -> str:
        return (REPO / "webui" / "static" / "js" / "modules"
                / "30-ticker-tools.js").read_text(encoding="utf-8")

    def test_the_ticker_chart_wears_the_days_color(self):
        js = self._js30()
        # the negative day rides the spark as the is-neg class
        assert "function homeSparkHtml(spark, price, isNeg) {" in js
        assert "(isNeg ? ' is-neg' : '')" in js
        # the caller reads the variation's own sign
        assert "v.charAt(0) === '-') +" in js
        # the CSS palette flip — line + fill, the danger pair
        assert ".home-tk-spark.is-neg .home-tk-spark-line {" in _CSS
        assert ".home-tk-spark.is-neg .home-tk-spark-area {" in _CSS

    def test_the_ranking_rows_carry_the_star_and_the_gap(self):
        js = self._js30()
        # the ⭐ badge rides the server's starred flag, after the pill
        assert ("var starHtml = item.starred" in js
                and 'class="tk-star"' in js)
        assert "title=\"Nas suas carteiras com ⭐\"" in js
        assert "tkPillHtml(item.ticker) + starHtml" in js
        # the dot's breathing room — 6px (the old 4px read as nothing)
        assert ".ticker-row .tk .live-dot { margin-right: 6px; }" in _CSS
        assert ".tk-star {" in _CSS

    def test_the_resumo_reads_its_width_aware_font(self):
        # <=2 columns shrink; >=3 keep the full size
        assert (".home-port-card.painel-w-small .home-port-val,"
                in _CSS)
        assert (".home-port-card.painel-w-medium .home-port-val {"
                "\n  font-size: 11.5px;\n}" in _CSS)
        assert (".home-port-card.painel-w-medium .home-port-lbl {"
                "\n  font-size: 10px;\n}" in _CSS)

    def test_the_menu_active_hover_deepens_everywhere(self):
        # the drawer mix deepened 86% → 78% ("a bit more than you did")
        assert ("color-mix(in srgb, var(--color-brand) 78%, #000)"
                in _CSS)
        # the same treatment now rides the tab bar + subtab pills
        assert ("a.tab-btn.active:hover, a.tab-btn.active:focus-visible,"
                in _CSS)
        assert (".subtab-nav a.subtab-btn.active:hover," in _CSS)
        assert ("color-mix(in srgb, var(--color-brand) 12%, transparent)"
                in _CSS)


class TestTheTickerCardCompanyIcon:
    """[1.0.0.25] THE 📊 KPIs TICKERS CARDS' COMPANY ICON (the user's ask:
    "add company icon image like was added to company header, on the left
    side, before ● IVVB11 ETF"): the card payload carries the icones-b3
    derived URL (the identity card's own base — the community logos
    repo), the client paints it left of the ticker line inside a
    .home-tk-head-text block, and a ticker the base doesn't carry
    degrades to the icon-less card (onerror hides the <img>)."""

    @staticmethod
    def _home() -> str:
        return (REPO / "webui" / "services" / "painel" / "home.py"
                ).read_text(encoding="utf-8")

    @staticmethod
    def _js30() -> str:
        return (REPO / "webui" / "static" / "js" / "modules"
                / "30-ticker-tools.js").read_text(encoding="utf-8")

    def test_the_payload_carries_the_icones_b3_url(self):
        py = self._home()
        assert "icones-b3" in py
        assert ('"icon_url": ("https://raw.githubusercontent.com/thefintz/"'
                in py)
        assert 'icones/" + tk + ".png"' in py

    def test_the_client_paints_the_icon_left_of_the_ticker_line(self):
        js = self._js30()
        assert "home-tk-icon" in js
        assert "tc.icon_url" in js
        # the degrade contract: a ticker the base doesn't carry hides
        # the <img> (the JS escapes the inner quotes)
        assert "onerror=" in js and "this.style.display=" in js
        # the icon rides BEFORE the text block (the user's "on the left
        # side, before"), the text block wrapping the old pair
        assert "iconHtml" in js and "home-tk-head-text" in js
        assert ".home-tk-head-text { min-width: 0; }" in _CSS
        assert ".home-tk-icon {" in _CSS


# ═══════════════════════════════════════════════════════════════════════════════
# [1.0.0.29] THE TABS-WRAP + FETCH-BUDGET + EX-TRACK ROUND's pins
# ═══════════════════════════════════════════════════════════════════════════════

def test_the_home_alert_tabs_row_wraps():
    """[1.0.0.29] the user's tabs report — the 📅 cards' own tab row
    was the ONE tab family in the app without flex-wrap (every page's
    nav wraps): at a narrow card the "Todos" pill measured past the
    card's edge, unreachable (the horizontal scroll to reach the LAST
    tab). The row wraps now — a pill that does not fit drops to the
    next line, never out of reach."""
    import re as _re
    m = _re.search(r"\.home-alert-tabs \{[^}]*\}", _CSS)
    assert m and "flex-wrap: wrap" in m.group(0), (
        "the 📅 cards' tab row must wrap")


def test_every_range_bar_wraps():
    """[1.0.0.29] the same class of fix applied to the range bars —
    .range-selector, .range-bar and .cmp-range-bar join .val-range-bar
    (which already wrapped): a period pill never rides out of reach."""
    import re as _re
    for sel in (r"\.range-selector \{[^}]*\}",
                r"\.range-bar \{[^}]*\}",
                r"\.cmp-range-bar \{[^}]*\}"):
        m = _re.search(sel, _CSS)
        assert m and "flex-wrap: wrap" in m.group(0), sel


def test_the_ex_date_track_fits_the_bold_hoje_date():
    """[1.0.0.29] the user's "22/12/2…" report: the 58px track fit the
    regular dd/mm/aaaa but .alert-today adds BOLD + padding — the
    ellipsis ate the YEAR exactly on the highlighted cell. The ex
    track rides 64px in every has-ex shape (base, tabbed, and the
    narrow budget keeps its own tighter pair).
    [1.0.0.30] the user's SECOND report (a highlighted DATA PAG read
    "30/12/2…"): the 1.0.0.29 fix widened the EX track but left the
    due cell on the elastic tail, which collapses at the 2-column
    width. BOTH date tracks are fixed 64px now — the DPA chip (which
    ellipsizes by design, tooltip and all) owns the elastic track.
    [1.0.0.33] THE SIDE-SCROLLBAR KILL: the family tightened to the
    40px badge track + 4px gaps + 10px side padding (~300px floor —
    the 1.0.0.30 template bottomed out at 316px, past a 2-unit
    painel card, and .home-card-scroll's overflow-y:auto computed
    overflow-x to auto: the user's "side scroll bar" report). The
    64px date tracks are UNCHANGED — a highlighted date never
    ellipsizes."""
    assert _CSS.count(
        "grid-template-columns: 52px 40px minmax(44px, 1fr) "
        "64px 64px;") >= 3, (
        "the has-ex family (base + tabbed + the header) all ride the "
        "fixed 64px EX and DUE tracks — the elastic cell is the DPA "
        "chip, never a date")
    # [1.0.0.33] the row's own budget: 4px gaps + the 10px sides
    # (the scrollbar kill's own arithmetic — see app.css's [1.0.0.33]
    # comment on the base rule)
    import re as _re
    m_tab = _re.search(
        r"\.home-alert-tabbed \.home-alert-item\.home-alert-has-ex "
        r"\{[^}]*\}", _CSS)
    assert m_tab and "column-gap: 4px;" in m_tab.group(0) and \
        "padding: 4px 10px;" in m_tab.group(0)
    # the amber chip's own padding fits INSIDE the track now
    m = _re.search(
        r"\.home-alert-item \.alert-ex\.alert-today,\s*\n"
        r"\.home-alert-item \.alert-due\.alert-today \{[^}]*\}", _CSS)
    assert m and "padding: 0 2px" in m.group(0)
    # [1.0.0.30] the highlight never GROWS the font (the user: "no
    # need to make the font bigger, just highlight") — bold + the
    # amber tint are the whole vocabulary, no font-size override
    assert "font-size" not in m.group(0), (
        "the HOJE highlight must stay the same font size — the bold "
        "weight + the amber tint carry it (the user's explicit ask)")


def test_the_financeiro_fetch_budget_helper():
    """[1.0.0.29] z.ai's P3-2 — fetchWithBudget: every pane fetch owns
    its own budget, rejects on it, and CLEARS its timer when the
    answer lands."""
    js10 = (REPO / "webui" / "static" / "js" / "modules" /
            "10-flight-charts.js").read_text(encoding="utf-8")
    assert "function fetchWithBudget(url, ms)" in js10
    assert "clearTimeout(t)" in js10
    # the statements fetch rides the budget
    assert "fetchWithBudget('/api/webui/company/'" in js10
    # the medians poller: building + the 3s poll + the ~12 min budget
    assert "function finMediansPoll(ticker, tab, onLanded)" in js10
    assert "data.building" in js10 and "n > 240" in js10


def test_the_red_flags_fetch_rides_the_budget_too():
    """[1.0.0.29] the pane-wide budget contract's third leg — the
    red_flags fetch (20-company-charts.js) rides the same helper a
    module earlier owns."""
    js20 = (REPO / "webui" / "static" / "js" / "modules" /
            "20-company-charts.js").read_text(encoding="utf-8")
    assert ("fetchWithBudget('/api/webui/company/'" in js20 and
            "sections/financials:red_flags" in js20)


def test_the_comparison_column_owns_its_medians_poll():
    """[1.0.0.29] the comparison grid's own poller — the server's
    building:true contract (the medians column fills in when the
    background walk lands; the grid itself already rendered)."""
    js30 = (REPO / "webui" / "static" / "js" / "modules" /
            "30-ticker-tools.js").read_text(encoding="utf-8")
    assert "function cmpMedPoll(ref, seq, n)" in js30
    assert "function cmpMedFill(data)" in js30
    assert "cmpMedFill(null)" in js30, (
        "a budget end degrades the column to '—', the comparison "
        "itself stands")


def test_the_screener_medians_building_contract_is_pinned():
    """[1.0.0.29] openai's P2-1 — the cold-miss door: building:true +
    the ONE background kick, deduped on the sector's fingerprint, the
    landed payload parking in the payload cache, and the fresh-failure
    grace window."""
    src = (REPO / "webui" / "services" / "tools" /
           "screener.py").read_text(encoding="utf-8")
    assert "_MED_INFLIGHT" in src and "_MED_FAILED" in src
    assert "def _medians_serve_or_kick" in src
    assert "def _build_medians" in src
    assert '"building": True' in src
    assert "_MED_FAILED_GRACE_S = 120.0" in src


# ═════════════════════════════════════════════════════════════════════════════
# [1.0.0.48] THE USER'S CARTEIRA LIST — the exact shipped lines (the
# sortable columns, the DPA chips on R$/ação, the presumido ⚠️ mark
# with the green ✓, the Maiores contribuições right + ticker pills,
# the live-mensal granularity bar, the live-anual period selector)
# ═════════════════════════════════════════════════════════════════════════════

class TestThe48CarteiraRound:
    """Every user-asked surface of the 48 round, pinned at the source
    lines the browser serves (the static-asset family's own
    discipline)."""

    @staticmethod
    def _js70() -> str:
        return (REPO / "webui" / "static" / "js" / "modules"
                / "70-carteira-page.js").read_text(encoding="utf-8")

    def test_the_agenda_tables_are_sortable(self):
        js = self._js70()
        # 📅 Próximas datas — every column rides the generic
        # val-sortable delegated listener (initValTableSort)
        assert '<th class="val-sortable">Data com</th>' in js
        assert '<th class="th-num val-sortable">Qtd</th>' in js
        # the Situação header aligns RIGHT with its own last-column
        # data (the td:last-child rule the header never matched)
        assert '<th class="th-num val-sortable">Situação</th>' in js
        # 📥 Recebimentos + 📋 Eventos recebidos join the family
        assert '<th class="val-sortable">Recebido (presumido)</th>' in js
        assert '<th class="val-sortable">Data com</th>' in js
        assert '<th class="th-num val-sortable">Qtd na data</th>' in js

    def test_the_other_tables_are_sortable(self):
        js = self._js70()
        # 🪙 Por ativo · Sustentabilidade · Insiders · Caixa ·
        # Projeção 90d · Atribuição · Mês a mês
        assert ('<th class="th-num val-sortable" title="Yield sobre '
                'o custo — total recebido ÷ custo atual">YOC</th>'
                in js)
        assert ('<th class="val-sortable" title="O veredicto do payout'
                in js)
        assert '<th class="val-sortable">Semana</th>' in js
        assert '<th class="val-sortable">Nota</th>' in js
        assert '<th class="th-num val-sortable">Mínimo projetado</th>' in js
        assert '<th class="th-num val-sortable">Saldo após</th>' in js
        assert ('<th class="th-num val-sortable" title="A fatia do '
                'retorno total do livro">% do total</th>' in js)
        assert '<th class="th-num val-sortable">Piso</th>' in js

    def test_the_dpa_chip_rides_the_rate_cells(self):
        js = self._js70()
        # the agenda + recebimentos + eventos R$/ação cells paint the
        # payload's own {bg, color, range} chip
        assert 'Faixa de valor (DPA): ' in js
        assert 'dpa-chip' in js
        # three independent builders ride it (the agenda, the
        # recebimentos, the eventos)
        assert js.count("if (r.dpa && r.dpa.bg)") >= 2, (
            "o chip de DPA precisa cavalgar a agenda E os recebimentos")
        assert "if (e.dpa && e.dpa.bg)" in js

    def test_the_presumido_mark_and_the_green_check(self):
        js = self._js70()
        # the presumido ✓ became the yellow attention mark (not
        # confirmed yet — the user's ask)
        assert 'presumido <span title="Presumido — ainda não conferido">⚠️</span>' \
            in js
        # the old plain ✓ is gone from the presumido state
        assert '<span class="muted">presumido ✓</span>' not in js
        # the conferir button's checkmark reads green
        assert '<span class="val-pos">✓</span> conferir</button>' in js

    def test_the_maiores_contribuicoes_column(self):
        js = self._js70()
        # the header aligns right with its data + every ticker in the
        # cell wears the pill (the ticker color scheme)
        assert ('<th class="th-num val-sortable">Maiores contribuições'
                '</th>' in js)
        assert "tkPillHtml(t[0]) + '</a> ('" in js

    def test_the_live_mensal_granularity_bar(self):
        js = self._js70()
        # [1.0.0.49] 📅 Fechamento (the user's ask: never "Diário" —
        # the LIVE tab's ⚡ Diário owns that word) + ⚡ Intradiário
        # (the month's 15m bars — its own lazy payload)
        assert "data-livemensal" in js
        assert "_mensalPillsBar('intradiario')" in js
        assert "loadLiveMonthIntraday" in js
        assert "📅 Fechamento" in js
        assert "'📅 Diário'" not in js
        # the intradiário chart title speaks the cumulative language
        # (the user: "supposed to be like 📅 Diário with acumulado of
        # the month") — the old "Mês intradiário" name is gone
        assert "Acumulado do mês — " in js
        assert "Mês intradiário — " not in js

    def test_the_live_mensal_intradiario_49_round(self):
        js = self._js70()
        # THE WIDGETS RIDE FIRST — the KPI cards answer right under
        # the LIVE tab bar; [1.0.0.51] the pills are the PANE's own
        # row now (below the widgets, ABOVE the chart card — never
        # inside the chart's box, the user's own "you placed 📅
        # Fechamento and ⚡ Intradiário inside the 📅 Acumulado do mês
        # chart" report)
        assert ("var html = kpiCardsHtml('carteira:evolucao-live-mensal-intra', kpis);"
                in js)
        assert "html += pillsBar;" in js
        # the pills precede the chart card (outside its box)
        assert ("html += pillsBar;\n    html += '<div class=\"chart-section "
                "live-chart-section\">'" in js)
        # THE ACCUMULATED-FROM-ZERO read — every series subtracts its
        # own first bar (the user: "starting at 0")
        assert "_cumFromStart" in js
        assert "data: _cumFromStart(j.values)" in js
        assert "data: _cumFromStart(j.ibov_values)" in js
        assert "data: _cumFromStart(j.sp_values)" in js
        # THE FILLED AREAS on all three series (the user: "only
        # carteira has area color filled")
        assert js.count("stepped: true, fill: true, spanGaps: true") >= 3
        # THE ONE-INTERVAL RULE + the mode-aware reload (the user's
        # "reloading every few seconds and data disappear" — the 48
        # leak stacked one interval per cycle, and the tick always
        # walked the diário payload into the intradiário renderer)
        assert "function _liveHistReload(which, force)" in js
        assert ("if (st.liveHistTimer) {\n"
                "      clearInterval(st.liveHistTimer);\n"
                "      st.liveHistTimer = null;\n"
                "    }" in js)
        assert "loadLiveMonthIntraday(force)" in js

    def test_the_live_anual_period_selector(self):
        js = self._js70()
        # Tudo · 10A · 5A · 4A · 3A · 2A · 1A — the pills + the
        # years param on the ask + the window label on the header
        assert "data-liveyears" in js
        assert "_pk(30, 'Tudo') + _pk(10, '10A') + _pk(5, '5A')" in js
        assert "_pk(4, '4A') + _pk(3, '3A') + _pk(2, '2A') + _pk(1, '1A')" \
            in js
        assert "'&years=' + encodeURIComponent(_yrs)" in js
        assert "j.window_label || String(j.year" in js
        # [1.0.0.49] the pills rode UNDER the chart title (the user's
        # ask: "under chart title 🗓️ Ganho por pregão — 2026, not
        # above the chart") — [1.0.0.51] the company-style chips —
        # [1.0.0.68] the ANUAL bar moved INSIDE THE CANVAS (the
        # user's ask: "period selector is under the chart, should be
        # inside"): the overlay rides the chart-container's own
        # top-right band (.live-range-in) while the MENSAL bar stays
        # OUTSIDE the card (the pane's own sub-tab row) and the
        # no-data/empty shapes keep the plain pills-row
        assert "pillsInside +" in js
        assert "html += pillsOutside;" in js
        # the overlay class rides the container + the plain row
        # keeps the company chips (the Cotação Histórica contract —
        # the .68 builder parameterizes the class: pills-row for the
        # plain shapes, live-range-in for the in-chart overlay)
        assert "live-range-in" in js
        assert "_barHtml('pills-row')" in js
        assert "_barHtml('live-range-in')" in js
        assert '\'<div class="range-selector \' + cls' in js
        assert "class=\"range-btn' +" in js
        assert "(_y === v ? ' active' : '')" in js
        # [1.0.0.51] the dual-color legend (the user: "legend Ganho do
        # dia is red or green depending on the first entry, while
        # both colors are legend to those bars")
        assert "generateLabels" in js
        assert "'Ganho do dia ▲'" in js
        assert "'Perda do dia ▼'" in js
        # [1.0.0.52] THE MISSING fontColor (the user's report: "you
        # split the legend to explain better, now the letters font are
        # black, and since im in dark theme, normally i think is grey")
        # — Chart.js 4.4 draws each custom item's text with the item's
        # OWN fontColor (a custom generateLabels that omits it paints
        # the canvas default: BLACK). Every custom item carries the
        # theme grey now.
        assert js.count("fontColor: th.text,") >= 3, (
            "every custom legend item must carry the theme text color")
        # [1.0.0.52] z.ai's F-2 on 51 — the EMPTY anual read keeps its
        # period selector (the 51 pillsOutside was mensal-only, so an
        # empty year lost the way OUT of the empty window) — [1.0.0.68]
        # the empty shape keeps the PLAIN row (the overlay has no
        # canvas to ride): pillsOutside + periodBar
        assert "html += pillsOutside + periodBar;" in js
        # [1.0.0.51] the force flag rides the intradiário delegation
        assert "st.liveMensalForce = !!force;" in js
        assert "loadLiveMonthIntraday(_lf);" in js
