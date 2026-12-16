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
    "partials/tab_shareholders.html", "partials/tab_insiders.html",
    "partials/tab_governance.html", "pages/macro.html",
    "pages/mercado.html",
]


# ── the cache-bust pins (the ?v= contract) ──────────────────────────────────

def test_css_and_asset_versions():
    """The live cache-bust versions ride base.html — [1.0.0.2] the
    round bumped JS v=195 / CSS v=192 (the caixa edit prefill keeps its
    type + the Lucro $ sign colors + the field-error cue ride this
    bump)."""
    assert "00-bootstrap.js?v=195" in _BASE
    assert "app.css?v=192" in _BASE
    # the family of modules all ride the same bump
    for name in ("30-ticker-tools", "40-sim-widgets", "70-carteira-page"):
        assert f"{name}.js?v=195" in _BASE


def test_static_version_bumped():
    base = (TPL / "base.html").read_text(encoding="utf-8")
    assert "app.css?v=192" in base
    assert "00-bootstrap.js?v=195" in base
    # the stale versions never ride a live tag
    assert "app.css?v=191\"" not in base
    assert "00-bootstrap.js?v=194\"" not in base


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
        # the chip's title carries the FULL value (the clamp's disclosure)
        assert "valEsc(it.value_br || '') +" in js30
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
        # the row cell and the Total foot both route through signedHtml()
        assert "signedHtml(" in js
        # the vocabulary itself: positive → val-pos, negative → val-neg,
        # unsigned/zero → val-zero (the CSS keeps zero neutral)
        assert "val-neg" in js and "val-pos" in js and "val-zero" in js
        css = _CSS
        assert ".val-pos {" in css or ".val-pos{" in css
        assert ".val-neg {" in css or ".val-neg{" in css
        # zero stays neutral — never a colored zero
        assert "val-zero" in css
