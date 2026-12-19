"""tests/webui/test_grid_system_round.py — [1.0.0.19] THE GRID SYSTEM
ROUND's own source pins (the company defaults + the manager's three bugs
+ the two open roadmap items).

The repo owns NO runtime JS harness (no jsdom/playwright, no node test
runner — only js_bundle's concatenation and the source pins), so this
file pins the shipped SOURCE of 50-grid-system.js + the app.css rules
the same way test_static_assets pins its contracts: the exact shipped
lines, so a regression fails here first.

What the browser must still verify by hand (the integrator's list —
no harness can):
  A  a fresh company page's never-saved cards render 1 col × 1 row; a
     saved layout keeps its sizes; the per-view ♻️ walks back to 1×1.
  B  🧩 lists every view the page has BUILT (across company tab swaps
     — the previous tab's panes stay listed; the carteira's 🪙
     Proventos / 🥧 Alocação stay listed from any view).
  C  dragging a company card LEFT lands it at the pointer cell (the
     covered card flows right); the wide card at the right edge reads
     flush right; the drop commits exactly the preview.
  D  the manager's card rows keep col + row on ONE line on every view
     (company tabs + painel), long labels ellipsize.

Run:  python -m pytest tests/webui/test_grid_system_round.py -q
"""

from __future__ import annotations

from tests.webui.conftest import REPO

JS = (REPO / "webui" / "static" / "js" / "modules"
      / "50-grid-system.js").read_text(encoding="utf-8")
CSS = (REPO / "webui" / "static" / "css" / "app.css").read_text(encoding="utf-8")


# ═════════════════════════════════════════════════════════════════════════════
# [1.0.0.19] A — THE COMPANY PAGES' 1×1 DEFAULT
# ═════════════════════════════════════════════════════════════════════════════

class TestTheOneByOneDefault:
    """Every never-saved card enters a page grid at EXACTLY 1 col × 1
    row ('small' = 1 column in spanFor's vocabulary, height 1 = the one
    92px row in tracksFor's); a SAVED layout keeps its saved sizes (the
    L·3 contract) and the ♻️ owns the path back."""

    def test_the_default_constants_pin_the_door(self):
        assert "var DEF_W = 'small', DEF_H = 1;" in JS

    def test_every_default_walks_the_constants(self):
        # the registration (kpis) …
        assert "defWidth: c.width || DEF_W," in JS
        assert "defHeight: c.height || DEF_H });" in JS
        # … the fresh-card append (entriesFor) …
        assert "width: c.defWidth || DEF_W," in JS
        assert "height: c.defHeight || DEF_H });" in JS
        # … and the manager's re-add all answer the same 1×1 door
        assert "entries.push({ id: id, width: DEF_W, height: DEF_H });" in JS

    def test_the_vocabulary_maps_the_one_by_one(self):
        # 'small' IS one column …
        assert "if (e.width === 'small') return 1;" in JS
        # … and height 1 IS one row (2 half-unit tracks + the gap)
        assert "return Math.max(2, Math.round(Math.min(10, h) * 2));" in JS

    def test_the_saved_layout_keeps_its_sizes(self):
        """entriesFor reads the saved entry verbatim (never re-defaults a
        saved card) — the documented L·3 behavior, verify-only."""
        assert "var out = saved.filter(function(e) { return alive[e.id]; });" in JS


# ═════════════════════════════════════════════════════════════════════════════
# [1.0.0.19] B — THE MANAGER'S EAGER, REGISTRATION-SCOPED CATALOG
# ═════════════════════════════════════════════════════════════════════════════

class TestTheEagerViewCatalog:
    """The manager lists every view REGISTERED for the current page —
    never again only the ones whose .pg-grid node is in the DOM (the
    company tab swaps remove the previous tab's nodes; the carteira's
    lazy panes mount on demand)."""

    def test_the_catalog_is_the_registration_not_the_dom(self):
        assert ("// [1.0.0.19] B — THE CATALOG IS THE REGISTRATION "
                "(eager), never") in JS
        # the page-scoped walk — no .pg-grid DOM query gates it anymore
        assert "if (v.page !== page) return;" in JS

    def test_the_registration_carries_label_and_id_before_mount(self):
        """The card catalog (label + id) exists from the kpis() call —
        the manager reads it even before the grid mounts."""
        assert "_views[key] = { cards: reg, page: pageTag() };" in JS
        assert "reg.push({ id: id, label: c.label || (c.id || ''),\n                 html: c.html || null," in JS


# ═════════════════════════════════════════════════════════════════════════════
# [1.0.0.19] C — THE GESTURE'S OWN CLAIM (left moves + the span clamp)
# ═════════════════════════════════════════════════════════════════════════════

class TestTheGesturesOwnClaim:
    """The packer's pass-1 collision order used to let the
    EARLIER-registered card win the cell, so a drag LEFT onto it lost
    (the card flew back) while a drag RIGHT won. The live gesture's own
    card claims its cell FIRST now (the painel's evict-and-place
    contract, mirrored); the footprint also clamps to the live columns."""

    def test_the_packer_takes_the_claim(self):
        assert "function pack(entries, cols, firstId) {" in JS
        assert "order = [head];" in JS
        assert ("entries.forEach(function(e) { if (e !== head) "
                "order.push(e); });") in JS
        assert "function packInto(entries, cols, firstId) {" in JS

    def test_the_preview_and_the_commit_ride_the_claim(self):
        # the dragover preview marks the dragged card …
        assert ("_live = { key: _drag.key, entries: entries, "
                "gid: _drag.gid,\n                  dragId: _drag.id };") in JS
        # … applyGrid packs the live gesture's card first …
        assert ("(_live && _live.key === key && _live.dragId) "
                "? _live.dragId : null);") in JS
        # … the resize's preview rides the same claim …
        assert ("_live = { key: _rs.key, entries: _rs.entries, "
                "gid: _rs.gid,\n                dragId: _rs.entry.id };") in JS
        # … and the commit threads it through the writeback door
        assert ("function setEntries(key, entries, dirtyIds, whole, "
                "grid, firstId) {") in JS
        assert "if (g) packInto(entries, _pgColsFor(g), firstId || null);" in JS
        assert "setEntries(d.key, entries, [d.id], false, d.grid, d.id);" in JS
        assert ("setEntries(_rs.key, _rs.entries, [_rs.entry.id], false,\n"
                "                  _rs.grid, _rs.entry.id);") in JS
        assert "setEntries(key, entries, [id], false, null, id);" in JS

    def test_the_footprint_clamps_to_the_live_columns(self):
        assert ("me.col = Math.max(0, Math.min(t.col, "
                "_dcols - _dspan));") in JS


# ═════════════════════════════════════════════════════════════════════════════
# [1.0.0.19] D — THE MANAGER'S COMPACT ONE-LINE CARD ROWS
# ═════════════════════════════════════════════════════════════════════════════

class TestTheCompactManagerRows:
    """The manager's row rules used to target .pg-manage-body — a class
    no element carried (dead CSS), so the rows fell to
    .settings-select's width:100% and the col/row controls stacked on
    two lines. The body wraps itself in the class now and every row owns
    ONE compact line: the label ellipsizes, the selects sit together."""

    def test_the_manager_body_carries_the_class(self):
        assert "return '<div class=\"pg-manage-body\">' + h + '</div>';" in JS

    def test_the_label_ellipsizes_and_the_selects_share_the_line(self):
        assert "'<span class=\"hm-row-label\">' + esc(label) + '</span></label>' +" in JS
        assert "title=\"Colunas\" aria-label=\"Colunas\">" in JS
        assert "title=\"Linhas\" aria-label=\"Linhas\">" in JS

    def test_the_css_block_is_alive(self):
        assert ".pg-manage-body .cart-manage-list li {" in CSS
        assert "flex-wrap: nowrap;                 /* one line per card, never wraps */" in CSS
        assert ".pg-manage-body .hm-row-ctl .settings-select {" in CSS
        assert "width: auto; min-width: 0; flex: 0 0 auto;" in CSS
        assert ".pg-manage-body .hm-row .hm-row-label {" in CSS


# ═════════════════════════════════════════════════════════════════════════════
# [1.0.0.19] E — THE FAILED RESET'S PARKED SAVES + THE COLD-LOAD CASE
# ═════════════════════════════════════════════════════════════════════════════

class TestTheTransactionalReset:
    """The failed reset's restore carries the parked saves (the ONE
    pending merge folds _pending/_dirty into the restored map — they
    surface in the restored grid AND flush-save on their own), and a
    reset whose settings GET had not completed returns the store to
    UNKNOWN (`_layouts = null` + a recovery GET) instead of leaving the
    wiped `{}` masquerading as an authoritative snapshot."""

    def test_the_one_pending_merge_is_the_shared_door(self):
        assert "function _mergePendingInto(base) {" in JS
        assert "_layouts = _mergePendingInto(_layouts);" in JS

    def test_the_failure_restore_merges_the_parked_saves(self):
        assert "var _parked = Object.keys(_pending).length > 0;" in JS
        assert "_layouts = _mergePendingInto(_preReset);" in JS
        assert "if (_parked) scheduleSave();" in JS

    def test_the_cold_case_keeps_the_store_honest(self):
        assert ("        _layouts = null;\n"
                "        loadSettings(function() { refreshManager(); });") in JS


# ═════════════════════════════════════════════════════════════════════════════
# [1.0.0.19] F — THE G4 RESET'S OWNERSHIP GENERATIONS
# ═════════════════════════════════════════════════════════════════════════════

class TestTheResetOwnershipGenerations:
    """`_resetting` was a boolean shared by concurrent resets; the state
    is a GENERATION now — the latest reset owns the window, its refresh
    GET carries its own token (a reset-A refresh can never publish into
    a reset-B window; a plain load never publishes over a live reset),
    and a superseded reset's failure path no-ops."""

    def test_the_generation_counter_replaces_the_boolean(self):
        assert "var _resetGen = 0;" in JS
        assert "var saved = (((_resetGen ? _pending : (_layouts || _pending))[key]) || []);" in JS
        assert "if (_resetGen) {" in JS
        assert "if (_layouts == null || _resetGen) {" in JS

    def test_the_refresh_get_carries_its_own_token(self):
        assert "function loadSettings(cb, resetToken) {" in JS
        assert "if (_resetGen !== 0 && resetToken !== _resetGen) return;" in JS
        assert ("if (resetToken != null && resetToken === _resetGen) "
                "_resetGen = 0;") in JS
        assert "var myReset = ++_resetGen;" in JS
        assert "}, myReset);" in JS

    def test_the_superseded_reset_no_ops(self):
        assert "if (myReset !== _resetGen) return;" in JS


# ═════════════════════════════════════════════════════════════════════════════
# [1.0.0.19] G — THE VERIFY-ONLY PAIR (no engine change; the contracts
# the review asked to adjudicate, pinned as they stand)
# ═════════════════════════════════════════════════════════════════════════════

class TestTheVerifyOnlyPair:
    """G1 — the drag's own pointer identity: the HTML5 DnD owns the
    move gesture; the pointer handlers answer ONLY a live resize (and
    only the owning pid) — a stray pointerup never commits the drag; the
    gid fence guards preview/commit. G2 — the L·3 default vs the SAVED
    layouts: the defaults answer only for never-seen cards; the ♻️ owns
    the one-step path. No engine change shipped for either."""

    def test_g1_the_pointer_handlers_own_only_the_resize(self):
        assert "document.addEventListener('pointerup', function(e) { _rsEnd(false, e.pointerId); });" in JS
        assert "if (pid !== undefined && pid !== _rs.pid) return;" in JS

    def test_g1_the_gid_fence_guards_preview_and_commit(self):
        assert ("var entries = (_live && _live.key === d.key && "
                "_live.gid === d.gid)") in JS
        assert "if (_live && _live.gid === _drag.gid) _live = null;" in JS

    def test_g2_the_reset_owns_the_path_to_the_default(self):
        assert "setEntries(key, [], null, true, null);" in JS


class TestThe10020LifecycleFence:
    """[1.0.0.20] openai's review on 1.0.0.19 — the two lifecycle
    edges: the eager catalog could never shed another company's
    registrations (every company route read the same 'company' tag),
    and init()'s reset cleared _pageKeys alone. The ticker now rides
    the page tag (one company's registrations can never answer another
    company's page — every TAB of the same company keeps the shared
    tag) and the boot reset owns BOTH lists."""

    def test_the_company_tag_carries_the_ticker(self):
        assert "return 'company:' + (seg || '');" in JS
        assert ("if (p.indexOf('/webui/company/') === 0)"
                " return 'company';") not in JS

    def test_the_boot_reset_owns_both_lists(self):
        assert "_pageKeys = [];" in JS
        assert "_views = {};" in JS


# ═════════════════════════════════════════════════════════════════════════════
# [1.0.0.21] H — THE PAGE-IDENTITY GUARD ON THE CATALOG RESET
# ═════════════════════════════════════════════════════════════════════════════

class TestThePageIdentityGuard:
    """[1.0.0.21] Five reviews on the 1.0.0.20 commit (P2): init() is
    called on the DIRECT load AND inside the htmx:afterSettle boot
    handler (80-settings-boot.js), and the 1.0.0.20 reset wiped
    _pageKeys/_views UNCONDITIONALLY before the `_mo` early return — so
    every settle after the first emptied both registration collections
    and returned without rebuilding (the observer already existed): the
    manager lost the company's registered views after an ordinary HTMX
    subtab/panel transition. The reset is page-scoped now: the page
    identity (pageTag()) is computed once per init and the catalog
    resets ONLY when it changed since the last init (_lastPageTag); the
    observer creation stays once, where it was. Source pins only (the
    repo owns no JS runtime harness — see the module header)."""

    def test_the_last_page_tag_state_rides_the_other_state_vars(self):
        assert "  var _lastPageTag = null;" in JS
        # next to the registration collections it guards
        head = JS.split("function init()")[0]
        assert head.index("var _views = {};") < head.index("var _lastPageTag = null;")
        assert head.index("var _lastPageTag = null;") < head.index("var _mo = null;")

    def test_the_reset_is_guarded_by_the_page_identity_in_order(self):
        """The guarded reset lines, in order: the identity computed
        once, compared to the last init's, stored, THEN both lists
        cleared — all inside the one guard."""
        guarded = ("    var tag = pageTag();\n"
                   "    if (tag !== _lastPageTag) {\n"
                   "      _lastPageTag = tag;\n"
                   "      _pageKeys = [];\n"
                   "      _views = {};\n"
                   "    }\n")
        assert guarded in JS
        # the init body carries exactly ONE reset of each list now
        body = JS.split("  function init() {")[1].split("  var _pgMuts = [];")[0]
        assert body.count("_pageKeys = [];") == 1
        assert body.count("_views = {};") == 1
        assert body.index("var tag = pageTag();") < body.index("_pageKeys = [];")

    def test_the_old_unconditional_wipe_is_gone(self):
        """The 1.0.0.20 shape — both wipes THEN the observer guard —
        must never come back: that ordering is what emptied the catalog
        on every settle."""
        assert ("    _pageKeys = [];\n"
                "    _views = {};\n"
                "    if (_mo) return;") not in JS
        assert JS.count("if (_mo) return;") == 1

    def test_the_observer_guard_stays_right_after_the_reset(self):
        """The observer is created exactly once, exactly where it was —
        the early return follows the guarded reset and precedes the
        MutationObserver construction."""
        seq = ("    if (_mo) return;\n"
               "    if (typeof MutationObserver !== 'undefined') {\n"
               "      _mo = new MutationObserver(")
        assert seq in JS
        assert JS.count("_mo = new MutationObserver(") == 1

    def test_the_identity_guard_rides_the_company_ticker_tag(self):
        """The guard compares the SAME pageTag() the registration
        (page: pageTag()) and the manager's walk (v.page !== page)
        read — one identity for the three readers."""
        assert "_views[key] = { cards: reg, page: pageTag() };" in JS
        assert "var page = pageTag();" in JS
        assert "if (v.page !== page) return;" in JS
        assert "return 'company:' + (seg || '');" in JS
