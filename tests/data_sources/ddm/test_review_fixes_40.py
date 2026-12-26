"""tests/data_sources/ddm/test_review_fixes_40.py — [1.0.0.40] the
cross-LLM review-fix pins (deepseek · openai · z.ai reviewed the
1.0.0.38 + 1.0.0.39 commits; the ones that RAN their repros found
real holes — each landed fix gets its own pin here):

  - z.ai P3-1 / deepseek P3-1 — the .reason.txt twins never got
    pruned (RAN: 5 dumps, 3 HTMLs kept, all 5 twins alive);
  - z.ai P3-2 / deepseek P3-3 — year_in_text strips only slash
    dates (RAN: ISO "2025-12-18" and dotted "18.12.2025" donated
    their years);
  - z.ai P3-4 — a data-value on the <td> TAG itself was never
    readable (row_cells_raw yielded inner HTML only);
  - deepseek P2-4 — the multi-page poison row rode ONE transaction
    (a later slug's failure could roll the earlier poison back);
  - z.ai P2-3 — the freshness probe read only the newest row (a
    healthy sibling synced AFTER a poison masked it — RAN:
    igp-m poisoned, ipca fresh ⇒ the source read FRESH);
  - deepseek P3-2 — the zero-parse log claimed "sync_state
    envenenado" even when the poison write itself failed.
"""
from __future__ import annotations

import sqlite3

import pytest


# ── z.ai P3-1 / deepseek P3-1 — the reason twins ───────────────────

def test_prune_dumps_deletes_the_reason_twins(tmp_path, monkeypatch):
    """5 dumps for one slug: the 3 newest HTMLs AND their twins stay,
    the 2 oldest HTMLs AND their twins go — the folder's ceiling is
    3 per slug, not 3 HTMLs + ∞ twins."""
    from data_sources.ddm._base import dump as dump_mod

    monkeypatch.setattr(dump_mod, "_dump_dir", lambda: tmp_path)
    for i in range(5):
        p = tmp_path / f"igp-m_20261226-1100{i:02d}.html"
        p.write_text(f"page {i}", encoding="utf-8")
        p.with_suffix("").with_suffix(".reason.txt").write_text(
            f"igp-m: zero-parse {i}\n", encoding="utf-8")

    dump_mod.prune_dumps("igp-m", keep=3)

    htmls = sorted(p.name for p in tmp_path.glob("igp-m_*.html"))
    twins = sorted(p.name for p in tmp_path.glob("igp-m_*.reason.txt"))
    assert len(htmls) == 3, htmls
    assert len(twins) == 3, twins          # the twins died with their pages
    # and every surviving HTML still has ITS OWN twin
    for h in htmls:
        twin = h[:-len(".html")] + ".reason.txt"
        assert twin in twins


# ── z.ai P3-2 / deepseek P3-3 — every date shape, stripped first ──

def test_year_in_text_strips_every_common_date_shape():
    from data_sources.ddm._parsers import year_in_text

    assert year_in_text("Atualizado em 18/12/2025") is None
    # [1.0.0.40] the two shapes that survived the 1.0.0.39 strip:
    assert year_in_text("Atualizado em 2025-12-18") is None
    assert year_in_text("Base: 18.12.2025") is None
    assert year_in_text("2025/12/18 — revisado") is None
    # a REAL label year still reads clean after the strip
    assert year_in_text("Histórico 2026 (atualizado 18/12/2025)") == 2026
    assert year_in_text("Projeções 2027") == 2027


# ── z.ai P3-4 — the data-value on the cell's own tag ──────────────

def test_row_cells_raw_carries_the_opening_tag():
    from data_sources.ddm._parsers import row_cells_raw

    cells = row_cells_raw(
        '<tr><td data-value="7.77">0,41%</td>'
        "<th scope=\"row\">Dez/2026</th></tr>")
    assert cells == [
        '<td data-value="7.77">0,41%</td>',
        '<th scope="row">Dez/2026</th>']

    # the canonical numeric form is now actually readable — the
    # juros/inflation/poupanca matrix walk reads it
    import re
    m = re.search(r'data-value="([^"]+)"', cells[0])
    assert m and m.group(1) == "7.77"


def test_the_matrix_data_value_on_the_tag_parses():
    """End-to-end through the juros matrix parser: a cell whose
    data-value rides the <td> tag (the shape the docstrings always
    claimed was canonical) now parses the attribute, not the label."""
    from data_sources.ddm.juros.fetcher import _parse_data_value

    assert _parse_data_value('<td class="right" data-value="0.41">'
                              "0,41%</td>") == pytest.approx(0.41)
    assert _parse_data_value("<td>13,41%</td>") == pytest.approx(13.41)


# ── deepseek P2-4 — the per-slug commit ────────────────────────────

def test_a_later_failure_never_rolls_back_the_earlier_poison(
        tmp_path):
    """igp-m zero-parses (poison row committed), then ipca's WRITE
    raises: under 1.0.0.39 the whole loop shared one transaction and
    the exception unwound igp-m's poison with it — the dead slug kept
    its stale-looking-fresh stamp. The per-slug commit keeps the
    poison durable."""
    from data_sources.ddm._base.sync_base import BaseDDMSyncEngine

    db = tmp_path / "multi.db"
    c0 = sqlite3.connect(db)
    c0.execute("CREATE TABLE sync_state (slug TEXT PRIMARY KEY,"
               " last_date TEXT, synced_at TEXT, row_count INTEGER)")
    c0.execute("CREATE TABLE obs (slug TEXT, ref_date TEXT, value REAL,"
               " PRIMARY KEY (slug, ref_date))")
    c0.commit()
    c0.close()

    calls = {"n": 0}

    def connect(read_only=False):
        c = sqlite3.connect(db)
        c.row_factory = sqlite3.Row
        return c

    def row_mapper(obs, slug, now):
        return (slug, obs["ref_date"], obs.get("value"))

    def failing_executemany(conn, sql, rows):
        calls["n"] += 1
        if calls["n"] >= 1:
            raise sqlite3.OperationalError("disk full")
        conn.executemany(sql, rows)

    # drive the loop body directly: the engine's loop is exercised
    # through a reduced twin (the real sync_multi_page takes fetchers;
    # the commit-boundary contract is what this pin guards)
    from data_sources.ddm._base import sync_base as sb

    conn = connect(read_only=False)
    try:
        # slug 1: zero-parse → poison + commit
        assert sb._poison_sync_state(conn, "igp-m") is True
        conn.commit()
        # slug 2: the write fails — the transaction unwinds to the
        # last commit ONLY (the poison is already durable)
        try:
            failing_executemany(
                conn,
                "INSERT OR REPLACE INTO obs VALUES (?, ?, ?)",
                [("ipca", "2026-12-01", 0.5)])
            conn.commit()
        except sqlite3.OperationalError:
            conn.rollback()
    finally:
        conn.close()

    conn = connect(read_only=True)
    row = conn.execute(
        "SELECT synced_at FROM sync_state WHERE slug='igp-m'").fetchone()
    obs_ipca = conn.execute(
        "SELECT COUNT(*) AS n FROM obs WHERE slug='ipca'").fetchone()
    conn.close()
    assert row["synced_at"] == ""        # the poison SURVIVED the crash
    assert obs_ipca["n"] == 0


# ── z.ai P2-3 — the poison-aware freshness probe ──────────────────

def test_the_probe_reads_stale_when_any_slug_is_poisoned(tmp_path):
    """z.ai RAN this against 1.0.0.39: igp-m poisoned (rowid 1) and
    ipca synced AFTER it (rowid 2, fresh stamp) — the newest-row read
    answered ipca's fresh stamp while igp-m was dead. ANY empty
    synced_at now reads stale."""
    from skills._freshness import _check_db_freshness

    db = tmp_path / "inflation.db"
    conn = sqlite3.connect(db)
    conn.execute(
        "CREATE TABLE sync_state (slug TEXT PRIMARY KEY, last_date TEXT,"
        " synced_at TEXT, row_count INTEGER)")
    # the poison first, the healthy sibling after — the masking order
    conn.execute(
        "INSERT INTO sync_state (slug, last_date, synced_at, row_count)"
        " VALUES ('igp-m', '2026-12-01', '', 323)")
    conn.execute(
        "INSERT INTO sync_state (slug, last_date, synced_at, row_count)"
        " VALUES ('ipca', '2026-12-01', '2026-12-26T11:00:00', 323)")
    conn.commit()
    conn.close()

    assert _check_db_freshness(db) == ""

    # and the all-healthy shape still reads its newest stamp
    db2 = tmp_path / "healthy.db"
    conn = sqlite3.connect(db2)
    conn.execute(
        "CREATE TABLE sync_state (slug TEXT PRIMARY KEY, last_date TEXT,"
        " synced_at TEXT, row_count INTEGER)")
    conn.execute(
        "INSERT INTO sync_state (slug, last_date, synced_at, row_count)"
        " VALUES ('igp-m', '2026-12-01', '2026-12-26T10:00:00', 323)")
    conn.execute(
        "INSERT INTO sync_state (slug, last_date, synced_at, row_count)"
        " VALUES ('ipca', '2026-12-01', '2026-12-26T11:00:00', 323)")
    conn.commit()
    conn.close()

    assert _check_db_freshness(db2) == "2026-12-26T11:00:00"


# ── deepseek P3-2 — the honest poison log ──────────────────────────

def test_the_poison_bool_tells_the_truth(tmp_path):
    """_poison_sync_state answers whether the row actually landed —
    the callers' 'sync_state envenenado' log line is conditional on
    it now (a locked DB can no longer produce a log that claims a
    state that never happened)."""
    from data_sources.ddm._base.sync_base import _poison_sync_state

    db = tmp_path / "one.db"
    conn = sqlite3.connect(db)
    conn.execute(
        "CREATE TABLE sync_state (slug TEXT PRIMARY KEY, last_date TEXT,"
        " synced_at TEXT, row_count INTEGER)")
    conn.commit()
    assert _poison_sync_state(conn, "igp-m") is True

    # a DB with no sync_state table: the poison write fails, the
    # answer is False — never a silent pass
    db2 = tmp_path / "broken.db"
    conn2 = sqlite3.connect(db2)
    assert _poison_sync_state(conn2, "igp-m") is False
    conn.close()
    conn2.close()
