"""tests/data_sources/ddm/test_multipage_zero_obs.py — [1.0.0.9]
deepseek P2-1 — THE MULTI-PAGE ZERO-PARSE HONESTY's own pins.

The user's fresh-install diagnostics carried focus.db "tabela principal
vazia" while the DDM sync showed green — 1.0.0.8 fixed the SINGLE-page
family (focus); the MULTI-page family (inflation/juros/poupanca — the
sync_multi_page walk) had the same hole one level up, and WORSE: a page
that fetched OK but parsed to ZERO observations was silently SKIPPED —
no per_index entry, no sync_state, no error — the outer verdict stayed
"ok" while the source stayed empty forever (the old loop's comment
"Already errored above; skip." was wrong about why the branch fires: a
FETCH error lands in per_index ABOVE; a zero-parse reaching it
unerrored is a parser that found nothing).

Pinned here through the REAL inflation sync_all (the fetcher + the
parser monkeypatched at the engine's own bound names — everything
downstream, the catalog, the row mapper, the sync_state write, is the
production path), against an isolated data root:

  - one slug fetch-ok + parse → []: an ERROR entry in results naming
    "0 observações", index_failed counts it, NO sync_state row for it
    (the table never wears a fake "synced"), and the outer status is
    partial (not ok);
  - the healthy slug still lands its rows + its own sync_state (the
    honesty never costs the real sync);
  - a fetch-error slug keeps its pre-existing behavior (error entry,
    counted, no row).
"""
from __future__ import annotations

import pytest

import data_sources.ddm.inflation.sync_engine as ise
from data_sources.ddm.inflation.catalog import connect, ensure_schema
from data_sources.ddm.inflation.catalog import INDEX_CATALOG


@pytest.fixture(autouse=True)
def _isolated_root(tmp_path, monkeypatch):
    """The fresh-install machine: an isolated data root (the same
    _isolated_root pattern the DDM/b3 suites ride)."""
    from core.config import cfg
    monkeypatch.delenv("WEBUI_DATA_ROOT", raising=False)
    monkeypatch.setattr(cfg, "database_root", str(tmp_path), raising=False)


def _counts() -> tuple[int, int, list[str]]:
    """(index_observations rows, sync_state rows, the sync_state slugs)
    through the REAL inflation catalog — the "nada gravado" claim is a
    table read, not an assumption."""
    conn = connect(read_only=False)
    try:
        ensure_schema(conn)
        obs = conn.execute(
            "SELECT COUNT(*) FROM index_observations").fetchone()[0]
        st = conn.execute(
            "SELECT slug FROM sync_state").fetchall()
        return obs, len(st), [r["slug"] for r in st]
    finally:
        conn.close()


def test_one_zero_parse_slug_is_an_error_entry_not_a_silent_skip(
        monkeypatch):
    """[1.0.0.9] THE PIN — the ipca page FETCHES (html present) but its
    parse answers ZERO rows: the results dict carries an ERROR entry
    naming "0 observações", indices_failed counts it, the outer status
    is partial — and the slug's sync_state row is POISONED, not
    silently absent ([1.0.0.39]: the old "no row" contract kept the
    LAST SUCCESS's stamp reading fresh until the stale-hours window
    expired while every hourly sync answered this same error; the
    poison row writes synced_at="" — freshness reads stale IMMEDIATELY
    — and preserves last_date/row_count: the table's own data did
    not change, only the check-in failed). The healthy slug still
    lands its rows and its own real sync_state."""
    bad = list(INDEX_CATALOG.keys())[0]
    good = list(INDEX_CATALOG.keys())[1]
    others = [s for s in INDEX_CATALOG if s not in (good, bad)]

    def _fake_fetch(slug, force=False):
        if slug == bad:
            return {"status": "ok", "html": "<html>um layout que o "
                                             "parser nao reconhece</html>"}
        return {"status": "ok", "html": "<html>o layout bom</html>"}

    def _fake_parse(html):
        if "layout bom" in html:
            return [{
                "ref_date": "2026-11", "month_value": 0.5,
                "year_acumulado": 4.2, "acumulado_12m": 4.1,
            }]
        return []                      # the zero-parse the pin hunts

    monkeypatch.setattr(ise, "fetch_index_page", _fake_fetch)
    monkeypatch.setattr(ise, "parse_historical_table", _fake_parse)

    res = ise.sync_all(force=True)

    assert res["status"] == "partial"            # not "ok"
    assert res["indices_failed"] == 1
    # every OTHER slug (good + any others) still lands its row
    assert res["indices_synced"] == len(INDEX_CATALOG) - 1
    err = res["results"][bad]
    assert err["status"] == "error"
    assert "0 observações" in err["error"]
    ok = res["results"][good]
    assert ok["status"] == "ok" and ok["rows"] == 1
    # every healthy slug landed its row; the zero-parse slug landed NO
    # observation and a POISONED stamp (empty synced_at — the freshness
    # truth about a source that cannot be refreshed)
    obs, n_state, state_slugs = _counts()
    assert obs == len(INDEX_CATALOG) - 1
    assert n_state == len(INDEX_CATALOG)      # every slug, one stamp each
    assert bad in state_slugs                  # …the poisoned one included
    assert good in state_slugs
    conn = connect(read_only=False)
    try:
        ensure_schema(conn)
        row = conn.execute(
            "SELECT synced_at FROM sync_state WHERE slug=?",
            (bad,)).fetchone()
        assert row and row["synced_at"] == ""   # THE poison
    finally:
        conn.close()


def test_the_all_zero_parse_run_is_an_error_never_ok(monkeypatch):
    """The whole-catalog zero-parse (the WAF/layout-change outage): the
    run is an HONEST error — indices_failed counts every slug, the
    outer status is error, NO observation is written, and every slug's
    sync_state row is POISONED ([1.0.0.39]: synced_at="" — the whole
    source reads stale immediately, the last success's stamp cannot
    keep the cards green through the window)."""
    monkeypatch.setattr(
        ise, "fetch_index_page",
        lambda slug, force=False: {"status": "ok", "html": "<html>x</html>"})
    monkeypatch.setattr(
        ise, "parse_historical_table", lambda html: [])

    res = ise.sync_all(force=True)

    assert res["status"] == "error"
    assert res["indices_synced"] == 0
    assert res["indices_failed"] == len(INDEX_CATALOG)
    assert all(r["status"] == "error" and "0 observações" in r["error"]
               for r in res["results"].values())
    obs, n_state, _ = _counts()
    assert obs == 0                            # no observation anywhere
    assert n_state == len(INDEX_CATALOG)       # a poison stamp per slug
    conn = connect(read_only=False)
    try:
        ensure_schema(conn)
        rows = conn.execute(
            "SELECT synced_at FROM sync_state").fetchall()
        assert rows and all(r["synced_at"] == "" for r in rows)
    finally:
        conn.close()


# ── [1.0.0.11] THE CHALLENGE LADDER — classify, backoff, snapshot ────────────

def test_the_challenge_fingerprint_classifier():
    """[1.0.0.11] THE CLASSIFIER (the combined review's PARTIAL verdict
    on the 1.0.0.10 retry — "do not make zero parsed observations the
    sole challenge detector"): a WAF interstitial (CloudFront/
    "Attention Required"/captcha vocabulary) classifies as a
    challenge; a real page (the focus page's own markup) does not."""
    from data_sources.ddm._base.sync_base import classify_html
    assert classify_html(
        "<html><head><title>Attention Required! | Cloudflare</title>"
        "<script>challenge</script></head></html>") == "challenge"
    assert classify_html(
        "<!DOCTYPE html><html lang='pt-BR'><head><title>Boletim Focus"
        " - Dados de Mercado</title></head><body><table class='normal-"
        "table'>…</table></body></html>") == ""
    assert classify_html("") == ""


def test_the_challenge_backoff_and_the_snapshot_fallback(tmp_path,
                                                          monkeypatch):
    """[1.0.0.11] THE LADDER (the user's fresh-install report: three
    fetches inside ~6s all answered the challenge — the flat 2s retry
    was ONE episode from the WAF's perspective, while the old install's
    single fetch 20s later got the real page): (1) a CHALLENGE retries
    with the 5s→15s→45s backoff (never the old 2s-flat); (2) a
    persistent challenge with a LAST-GOOD SNAPSHOT on disk syncs FROM
    the snapshot — the honest degraded verdict, rows land, the note
    names the provenance; (3) the backoff never runs for a real-page
    zero-parse (the quick 2s retry owns that path)."""
    from core.config import cfg
    monkeypatch.delenv("WEBUI_DATA_ROOT", raising=False)
    monkeypatch.setattr(cfg, "database_root", str(tmp_path),
                        raising=False)
    import time as _time
    sleeps: list[float] = []
    monkeypatch.setattr(_time, "sleep", lambda s: sleeps.append(s))

    from data_sources.ddm._base.sync_base import _save_snapshot
    CHALLENGE = ("<html><head><title>Attention Required! | Cloudflare"
                 "</title><script>cf-challenge</script></head></html>")
    REAL = ("<html><head><title>Boletim Focus - Dados de Mercado"
            "</title></head><body><table class='normal-table'>"
            "</table></body></html>")

    # the LAST-GOOD snapshot: the previous good run's HTML
    _save_snapshot("focus", REAL)

    calls = {"n": 0}

    def fetch_fn(force=False):
        calls["n"] += 1
        return {"status": "ok", "html": CHALLENGE,
                "synced_at": "2026-12-17T00:00:00"}

    # the parser answers rows ONLY for the real page (the challenge
    # page parses to zero — the user's exact failure)
    def parse_fn(html):
        return [{"year": 2026, "indicator": "IPCA", "today": 5.2,
                 "respondents": 145}] if "normal-table" in html else []

    def connect_fn(read_only=False):
        import sqlite3
        conn = sqlite3.connect(str(tmp_path / "focus.db"))
        conn.execute("CREATE TABLE IF NOT EXISTS focus_observations ("
                     "year INTEGER, indicator TEXT, today REAL,"
                     " respondents INTEGER, ref_date TEXT,"
                     " synced_at TEXT)")
        return conn

    def ensure_schema_fn(conn):
        conn.execute("CREATE TABLE IF NOT EXISTS sync_state ("
                     "slug TEXT PRIMARY KEY, last_date TEXT,"
                     " synced_at TEXT, row_count INTEGER)")

    def row_mapper(obs, now):
        return (obs["year"], obs["indicator"], obs["today"],
                obs["respondents"], "", now)

    from data_sources.ddm._base.sync_base import BaseDDMSyncEngine

    class _E(BaseDDMSyncEngine):
        SOURCE_NAME = "focus"

    res = _E.sync_single_page(
        fetch_fn=fetch_fn, parse_fn=parse_fn, connect_fn=connect_fn,
        ensure_schema_fn=ensure_schema_fn,
        insert_sql="INSERT OR REPLACE INTO focus_observations"
                   " (year, indicator, today, respondents, ref_date,"
                   " synced_at) VALUES (?, ?, ?, ?, ?, ?)",
        row_mapper=row_mapper, slug="focus")
    # the challenge path: 1 initial + 3 backoff retries, then the
    # snapshot answers
    assert calls["n"] == 4
    # THE BACKOFF — 5s → 15s → 45s (never the old flat 2s × 2)
    assert sleeps == [5.0, 15.0, 45.0]
    # [1.0.0.12] THE NO-WRITE CONTRACT — the snapshot's rows are
    # ALREADY in the DB (the capturing run wrote them); the degraded
    # verdict re-writes NOTHING with a fabricated fresh ref_date
    # (openai's P2: old market expectations must never wear today's
    # date), answers rows=0 (the count THIS run landed), the honest
    # degraded note naming the snapshot's age, and the poison
    # sync_state row (an EMPTY synced_at — the source reads STALE, the
    # next pass retries the live page).
    assert res["status"] == "ok" and res["rows"] == 0
    assert res.get("degraded") is True
    assert res.get("snapshot") is True
    assert res["snapshot_rows"] == 1          # the snapshot parses
    assert "snapshot" in res["note"]
    assert "re-gravado" in res["note"]       # the provenance sentence
    # nothing landed in the observations table
    import sqlite3 as _sq
    conn = _sq.connect(str(tmp_path / "focus.db"))
    n_obs = conn.execute(
        "SELECT COUNT(*) FROM focus_observations").fetchone()[0]
    state = conn.execute(
        "SELECT synced_at, last_date, row_count FROM sync_state"
        " WHERE slug='focus'").fetchone()
    conn.close()
    assert n_obs == 0
    # the poison row: an EMPTY synced_at + the snapshot's own date
    assert state is not None
    assert state[0] == ""
    assert state[2] == 1


def test_a_persistent_challenge_without_a_snapshot_is_the_honest_error(
        tmp_path, monkeypatch):
    """[1.0.0.11] The fresh-install case (the user's NEW focus.db —
    empty, no snapshot ever saved): a persistent challenge with NO
    last-good HTML answers the honest ERROR (nothing lands, no
    sync_state) — now carrying the DIAGNOSTICS (the page's title + the
    HTTP version) so the next failure on the user's machine says
    exactly what the WAF answered."""
    from core.config import cfg
    monkeypatch.delenv("WEBUI_DATA_ROOT", raising=False)
    monkeypatch.setattr(cfg, "database_root", str(tmp_path),
                        raising=False)
    import time as _time
    monkeypatch.setattr(_time, "sleep", lambda s: None)

    CHALLENGE = ("<html><head><title>Attention Required! | Cloudflare"
                 "</title></head></html>")

    def fetch_fn(force=False):
        return {"status": "ok", "html": CHALLENGE,
                "http_version": "HTTP/2"}

    def parse_fn(html):
        return []

    from data_sources.ddm._base.sync_base import BaseDDMSyncEngine

    class _E(BaseDDMSyncEngine):
        SOURCE_NAME = "focus"

    res = _E.sync_single_page(
        fetch_fn=fetch_fn, parse_fn=parse_fn,
        connect_fn=lambda read_only=False: None,
        ensure_schema_fn=lambda conn: None,
        insert_sql="INSERT INTO x VALUES (?)",
        row_mapper=lambda o, n: (0,), slug="focus")
    assert res["status"] == "error"
    assert res["html_title"] == "Attention Required! | Cloudflare"
    assert res["http_version"] == "HTTP/2"
    assert res["fetched_html_len"] == len(CHALLENGE)


# ── [1.0.0.12] THE BINARY/UNDECODED BODY — the ddm-focus outage's own
# verdict (the user's paste: a 200 whose "html" was 63,954 chars of
# compressed garbage — the header advertised br, the CDN answered br,
# the process had no brotli decoder) ─────────────────────────────────


def test_the_binary_classifier_names_undecoded_bodies():
    """classify_html answers "binary" for a body of raw compressed
    bytes (control characters + the U+FFFD replacement dominate),
    "challenge" for a WAF interstitial, "" for a real page — the
    three-way verdict the zero-parse error message rides."""
    from data_sources.ddm._base.sync_base import classify_html
    # compressed garbage (the outage's shape: latin-1-mojibake of
    # brotli bytes through resp.text)
    garbage = "".join(chr((i * 7 + 13) % 256) for i in range(600))
    assert classify_html(garbage) == "binary"
    # the real page and the challenge keep their own verdicts
    assert classify_html(
        "<!DOCTYPE html><html lang='pt-BR'><head><title>Boletim Focus"
        " - Dados de Mercado</title></head><body><table class='normal-"
        "table'>…</table></body></html>") == ""
    assert classify_html(
        "<html><head><title>Attention Required! | Cloudflare</title>"
        "<script>cf-challenge</script></head></html>") == "challenge"
    # a Portuguese page (accents + em-dashes) is still TEXT
    assert classify_html(
        "<!DOCTYPE html><html><body><p>Inflação, juros e câmbio — "
        "expectativas do mercado</p>" * 40 + "</body></html>") == ""


def test_a_binary_body_never_retries_and_names_the_encoding(
        tmp_path, monkeypatch):
    """[1.0.0.12] A BINARY body skips BOTH retry ladders (the same
    headers would earn the same bytes — the challenge backoff and the
    quick retry are for pages, not for compression) and answers the
    honest error naming the content-encoding (the ddm-focus outage's
    own verdict — "layout mudou?" was the wrong question)."""
    from core.config import cfg
    monkeypatch.delenv("WEBUI_DATA_ROOT", raising=False)
    monkeypatch.setattr(cfg, "database_root", str(tmp_path),
                        raising=False)
    import time as _time
    sleeps: list[float] = []
    monkeypatch.setattr(_time, "sleep", lambda s: sleeps.append(s))

    garbage = "".join(chr((i * 7 + 13) % 256) for i in range(2048))
    calls = {"n": 0}

    def fetch_fn(force=False):
        calls["n"] += 1
        return {"status": "ok", "html": garbage,
                "http_version": "HTTP/2", "content_encoding": "br"}

    from data_sources.ddm._base.sync_base import BaseDDMSyncEngine

    class _E(BaseDDMSyncEngine):
        SOURCE_NAME = "focus"

    res = _E.sync_single_page(
        fetch_fn=fetch_fn, parse_fn=lambda html: [],
        connect_fn=lambda read_only=False: None,
        ensure_schema_fn=lambda conn: None,
        insert_sql="INSERT INTO x VALUES (?)",
        row_mapper=lambda o, n: (0,), slug="focus")
    # NO retry of any ladder — one fetch, zero sleeps
    assert calls["n"] == 1
    assert sleeps == []
    # the honest error names the compression
    assert res["status"] == "error"
    assert res["body_class"] == "binary"
    assert res["content_encoding"] == "br"
    assert "br" in res["error"]
    assert "decodific" in res["error"]


def test_the_header_never_advertises_an_undecodable_codec():
    """[1.0.0.12] THE ENCODING NEVER LIES — CLOUDFRONT_HEADERS's
    Accept-Encoding advertises only the codecs THIS process can decode:
    brotli importable → the full Chrome fingerprint (gzip, deflate,
    br); absent → gzip + deflate only (the ddm-focus outage's root
    cause — the CDN's content negotiation can never hand us bytes we
    would pass through undecoded)."""
    from data_sources.ddm._base import fetcher_base as fb
    ae = fb.CLOUDFRONT_HEADERS["Accept-Encoding"]
    if fb._BROTLI_AVAILABLE:
        assert ae == "gzip, deflate, br"
    else:
        assert ae == "gzip, deflate"
        assert "br" not in ae
    # the probe is the header's own truth source
    assert ("br" in ae) == fb._BROTLI_AVAILABLE


# ── [1.0.0.13] THE CLASSIFIER'S C1 HALF + THE POISON ROW'S OWN COUNT ──────────


def test_c1_controls_classify_as_binary_too():
    """[1.0.0.13] claude's 1.0.0.12 P3-6 — the binary classifier used
    to count only C0 controls + U+FFFD; under a cp1252/latin-1 decode
    a real compressed body maps 0x80-0x9F to C1 control characters
    (latin-1) or printable cp1252 glyphs, so ~1 in 5 real gzip bodies
    leaked past the probe as "text" (and then failed with the generic
    zero-parse error instead of the binary verdict that names the
    encoding). C1 (U+0080-U+009F) now joins the bad set."""
    from data_sources.ddm._base.sync_base import classify_html
    # a latin-1-decoded gzip body: C1 controls dominate the head
    c1_garbage = "".join(
        chr(0x80 + (i * 13) % 0x20) for i in range(512))
    assert classify_html(c1_garbage) == "binary"
    # accents (U+00C3+), emoji (U+1F300+) and the U+2014 em-dash are
    # NOT C1 — a real PT-BR page stays text
    assert classify_html(
        "<!DOCTYPE html><body><p>Inflação, juros e câmbio — "
        "expectativas 📈</p>" * 40) == ""


def test_the_poison_row_count_is_the_tables_own(monkeypatch, tmp_path):
    """[1.0.0.13] claude's 1.0.0.12 P2-5 — the degraded-snapshot
    fallback used to stamp the SNAPSHOT's parse count as the
    sync_state row_count: with the observations table DELETED or
    empty, the poison row claimed N rows that were not there (and
    focus.py's "Observações" KPI + preflight's MAX(row_count) read
    it). With table_name named, the poison row now carries the
    table's REAL COUNT(*) — 0 over an empty table, the accumulated
    count over a populated one."""
    from core.config import cfg
    monkeypatch.delenv("WEBUI_DATA_ROOT", raising=False)
    monkeypatch.setattr(cfg, "database_root", str(tmp_path),
                        raising=False)
    import time as _time
    monkeypatch.setattr(_time, "sleep", lambda s: None)
    import sqlite3 as _sq

    from data_sources.ddm._base.sync_base import (
        BaseDDMSyncEngine, _save_snapshot,
    )
    CHALLENGE = ("<html><head><title>Attention Required! | Cloudflare"
                 "</title></head></html>")
    REAL = ("<html><head><title>Boletim Focus - Dados de Mercado"
            "</title></head><body><table class='normal-table'>"
            "</table></body></html>")
    _save_snapshot("focus", REAL)

    def connect_fn(read_only=False):
        conn = _sq.connect(str(tmp_path / "focus.db"))
        conn.execute("CREATE TABLE IF NOT EXISTS focus_observations ("
                     "year INTEGER, indicator TEXT, today REAL,"
                     " respondents INTEGER, ref_date TEXT,"
                     " synced_at TEXT)")
        return conn

    def ensure_schema_fn(conn):
        conn.execute("CREATE TABLE IF NOT EXISTS sync_state ("
                     "slug TEXT PRIMARY KEY, last_date TEXT,"
                     " synced_at TEXT, row_count INTEGER)")

    class _E(BaseDDMSyncEngine):
        SOURCE_NAME = "focus"

    # (a) EMPTY table + a snapshot that parses to 1 row: the poison
    # row's row_count is the TABLE's own 0 (never the parse's 1)
    res = _E.sync_single_page(
        fetch_fn=lambda force=False: {"status": "ok", "html": CHALLENGE},
        parse_fn=lambda html: ([{"year": 2026, "indicator": "IPCA",
                                 "today": 5.2, "respondents": 145}]
                               if "normal-table" in html else []),
        connect_fn=connect_fn, ensure_schema_fn=ensure_schema_fn,
        insert_sql="INSERT INTO focus_observations (year, indicator,"
                   " today, respondents, ref_date, synced_at)"
                   " VALUES (?, ?, ?, ?, ?, ?)",
        row_mapper=lambda o, n: (o["year"], o["indicator"], o["today"],
                                 o["respondents"], "", n),
        slug="focus", table_name="focus_observations")
    assert res["status"] == "ok" and res["degraded"] is True
    assert res["snapshot_rows"] == 1            # the snapshot parses
    conn = _sq.connect(str(tmp_path / "focus.db"))
    row = conn.execute("SELECT synced_at, row_count FROM sync_state"
                        " WHERE slug='focus'").fetchone()
    conn.close()
    assert row == ("", 0)                       # the TABLE's own count

    # (b) a POPULATED table (the capturing run's rows landed): the
    # poison row carries the accumulated count, not the parse's
    conn = _sq.connect(str(tmp_path / "focus.db"))
    conn.execute("INSERT INTO focus_observations VALUES"
                 " (2026, 'IPCA', 5.2, 145, '2026-12-01', 'x')")
    conn.commit()
    conn.close()
    res = _E.sync_single_page(
        fetch_fn=lambda force=False: {"status": "ok", "html": CHALLENGE},
        parse_fn=lambda html: ([{"year": 2026, "indicator": "IPCA",
                                 "today": 5.2, "respondents": 145}]
                               if "normal-table" in html else []),
        connect_fn=connect_fn, ensure_schema_fn=ensure_schema_fn,
        insert_sql="INSERT INTO focus_observations (year, indicator,"
                   " today, respondents, ref_date, synced_at)"
                   " VALUES (?, ?, ?, ?, ?, ?)",
        row_mapper=lambda o, n: (o["year"], o["indicator"], o["today"],
                                 o["respondents"], "", n),
        slug="focus", table_name="focus_observations")
    assert res["degraded"] is True
    conn = _sq.connect(str(tmp_path / "focus.db"))
    row = conn.execute("SELECT synced_at, row_count FROM sync_state"
                        " WHERE slug='focus'").fetchone()
    n_obs = conn.execute("SELECT COUNT(*) FROM"
                         " focus_observations").fetchone()[0]
    conn.close()
    assert n_obs == 1                           # nothing re-written
    assert row == ("", 1)                        # the table's own count


# ── [1.0.0.19] THE FLUXO row_count STAMP + THE SNAPSHOT CACHE'S OWN ROOT ─────


def test_the_fluxo_sync_state_row_count_is_the_tables_own(
        monkeypatch, tmp_path):
    """[1.0.0.19] claude 1's 1.0.0.18 P3-4 claimed fluxo's
    degraded-snapshot fallback could stamp the SNAPSHOT's parse count
    as the sync_state row_count — the VERIFICATION: fluxo never rides
    the ladder (its own header, corrected in 1.0.0.13: the ladder is
    the single-page family's own, and all three riders — acoes ·
    dividends · focus — pass table_name, so the poison row reads the
    table's real COUNT(*) since 1.0.0.13). But the invariant the
    review hunted (a parse count wearing the row_count slot) was real
    one level down, in fluxo's own incremental flow: the stamp was
    len(observations) — the NEW rows only — so a run landing 2 new
    rows over a 3-row table wrote row_count=2. Pinned through the REAL
    fluxo sync_all (fetcher + parser monkeypatched at the engine's own
    bound names — everything downstream, the I12 filter, the INSERT,
    the sync_state write, is the production path): the full-refresh
    run stamps the table's own count, and the incremental run over it
    stamps the ACCUMULATED count — never the parse's new-rows count —
    while the result dict's `rows` keeps THIS run's honest count."""
    import data_sources.ddm.fluxo.sync_engine as fse

    def _obs(dates: list[str]) -> list[dict]:
        return [{"ref_date": d, "estrangeiro": -1.0, "institucional": 2.0,
                 "pessoa_fisica": 3.0, "inst_financeira": 4.0,
                 "outros": 5.0} for d in dates]

    pages = {"p1": _obs(["2026-01-02", "2026-01-05", "2026-01-06"]),
             "p2": _obs(["2026-01-02", "2026-01-05", "2026-01-06",
                         "2026-01-07", "2026-01-08"])}
    which = {"page": "p1"}
    monkeypatch.setattr(
        fse, "fetch_fluxo_page",
        lambda force=False: {"status": "ok", "html": "<html>x</html>"})
    monkeypatch.setattr(fse, "parse_fluxo_table",
                        lambda html: pages[which["page"]])

    # (a) the full-refresh run: 3 rows land, the stamp is the table's
    # own 3 (DELETE + INSERT of the whole page — the counts coincide)
    res1 = fse.sync_all(force=True)
    assert res1["status"] == "ok" and res1["rows"] == 3

    # (b) the incremental run: 2 NEW rows land over the 3 existing —
    # the stamp is the TABLE's own 5, never the parse's 2
    which["page"] = "p2"
    res2 = fse.sync_all(force=False)
    assert res2["status"] == "ok" and res2["rows"] == 2   # THIS run landed 2

    conn = fse.connect(read_only=True)
    try:
        n = conn.execute(
            "SELECT COUNT(*) AS n FROM fluxo_observations").fetchone()["n"]
        state = conn.execute(
            "SELECT synced_at, row_count FROM sync_state"
            " WHERE slug='fluxo'").fetchone()
    finally:
        conn.close()
    assert n == 5
    assert state is not None
    assert state["row_count"] == 5      # the TABLE's own count
    # a healthy stamp, never the ladder's poison "" (fluxo has no
    # degraded path — the live parse owned this run)
    assert state["synced_at"]


def test_the_snapshot_cache_keys_by_the_resolved_root(tmp_path,
                                                     monkeypatch):
    """[1.0.0.19] claude 2's 1.0.0.18 P2-2 — the snapshot dir read
    cfg.database_root ALONE while its own docstring promised "the data
    root's own hidden dir": the resolver chain puts WEBUI_DATA_ROOT
    FIRST (it beats DATABASE_ROOT), so one process walking two env
    roots shared ONE hidden dir — root B's degraded fallback re-parsed
    ROOT A's snapshot (a foreign tree's last-good HTML answering as
    B's own). The dir now rides resolve_data_root()[0] — the _ISIN
    cache's own 1.0.0.13 fix's pattern (tests/data_sources/b3/api/
    test_dividends_bulk.py): two roots, two caches."""
    from core.config import cfg
    from data_sources.ddm._base.sync_base import (
        _load_snapshot, _save_snapshot, _snapshot_dir,
    )

    root_a = tmp_path / "rootA"
    root_b = tmp_path / "rootB"
    root_a.mkdir()
    root_b.mkdir()

    # root A rides the DATABASE_ROOT arm of the chain (cfg.database_root)
    monkeypatch.setattr(cfg, "database_root", str(root_a), raising=False)
    _save_snapshot("focus", "SNAP-A")
    assert _snapshot_dir() == root_a / ".ddm_cache"
    assert (root_a / ".ddm_cache" / "focus.html").exists()
    assert (root_a / ".ddm_cache" / "focus.meta.json").exists()
    html, _ = _load_snapshot("focus")
    assert html == "SNAP-A"

    # root B rides the ENV root (the precedence the OLD dir missed —
    # same cfg.database_root, DIFFERENT resolved root): B's cache is
    # its OWN (A's snapshot never leaks in), and a save under B lands
    # in B's tree — the two roots never share one hidden dir again.
    monkeypatch.setenv("WEBUI_DATA_ROOT", str(root_b))
    assert _snapshot_dir() == root_b / ".ddm_cache"
    html_b, meta_b = _load_snapshot("focus")
    assert html_b == "" and meta_b == {}       # A's snapshot stays in A
    _save_snapshot("focus", "SNAP-B")
    assert (root_b / ".ddm_cache" / "focus.html").read_text(
        encoding="utf-8") == "SNAP-B"
    assert (root_a / ".ddm_cache" / "focus.html").read_text(
        encoding="utf-8") == "SNAP-A"          # A's own cache untouched
