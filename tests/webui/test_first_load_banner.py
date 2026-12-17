"""tests/webui/test_first_load_banner.py — [1.0.0.8] THE FIRST-LOAD
BANNER's own pins (the user's ask: "on fresh install make webui display
that its first loading, so its downloading db, etc and will take a while
to be ready loading").

The contract under pin:

  - THE FLAG — the dashboard route computes first_load server-side:
    fresh = NONE of the four family roots' core DBs exists yet
    (cvm/dfp.db · b3/cotahist.db · bcb/sgs.db · ddm/acoes.db);
  - THE BANNER — the template renders #first-load-banner (role=status,
    the title, the "Sincronizar tudo agora" button riding the SAME
    .sync-all-btn delegated handler the Sync page's own button owns,
    the Dispensar button) ONLY when the flag is true;
  - THE OFF SWITCH — any ONE of the four core DBs existing is enough:
    the banner never renders again (a tree that owns ANY data is not
    "loading").

The banner's own source pins (the JS boot, the CSS card, the template
ids) live in tests/webui/test_static_assets.py's
TestTheLendingAndFirstLoadFrontend — the static-assets home.

Run:  python -m pytest tests/webui/test_first_load_banner.py -q"""
from __future__ import annotations


def test_the_banner_renders_on_a_fresh_root(client):
    """A fresh install (no core DBs at all) opens the dashboard WITH
    the banner — the promise the page makes while the DBs download."""
    r = client.get("/webui")
    assert r.status_code == 200
    assert 'id="first-load-banner"' in r.text
    assert "first-load-banner" in r.text
    assert "Primeiro carregamento" in r.text
    assert "estão sendo baixadas" in r.text
    # the actions: the SAME delegated .sync-all-btn the Sync page rides
    # + the session dismiss
    assert 'id="first-load-sync"' in r.text
    assert 'class="sync-btn sync-all-btn"' in r.text
    assert 'id="first-load-dismiss"' in r.text
    # the auto-start status span the JS boot fills
    assert 'id="first-load-status"' in r.text
    # the banner is a STATUS for assistive tech, not a silent box
    assert 'role="status"' in r.text


def test_no_banner_once_any_core_db_exists(client, tmp_path):
    """Any ONE of the four family roots' core DBs existing is enough —
    the tree owns data, the banner never renders (create cvm/dfp.db)."""
    (tmp_path / "cvm").mkdir(parents=True, exist_ok=True)
    # [1.0.0.9] a REAL file (the size gate: a 0-byte DB no longer
    # kills the banner — openai P3-4, the failed-first-sync case)
    (tmp_path / "cvm" / "dfp.db").write_bytes(b"SQLite format 3\x00")
    r = client.get("/webui")
    assert r.status_code == 200
    assert 'id="first-load-banner"' not in r.text
    assert "Primeiro carregamento" not in r.text


def test_each_core_db_alone_kills_the_banner(client, tmp_path):
    """The other three core DBs each own the same off switch — the flag
    is the ANY-of verdict, not a cvm/dfp.db special case."""
    for sub, db in (("b3", "cotahist.db"), ("bcb", "sgs.db"),
                    ("ddm", "acoes.db")):
        d = tmp_path / sub
        d.mkdir(parents=True, exist_ok=True)
        # [1.0.0.9] non-empty bytes — the size gate (P3-4)
        (d / db).write_bytes(b"SQLite format 3\x00")
    r = client.get("/webui")
    assert r.status_code == 200
    assert 'id="first-load-banner"' not in r.text


def test_the_company_page_stays_banner_free(client):
    """The banner is the DASHBOARD's own fresh-install voice — no other
    page carries it (a company page answers its own honest empty)."""
    r = client.get("/webui/company/PETR4")
    assert r.status_code == 200
    assert 'id="first-load-banner"' not in r.text


def test_a_zero_byte_core_db_keeps_the_banner(client, tmp_path):
    """[1.0.0.9] openai P3-4 — a FAILED first sync that created an
    EMPTY core DB (0 bytes) used to kill the banner (exists() alone
    read "has data" while nothing was downloaded). The gate now asks
    for a NON-EMPTY file: the banner stays, the retry stays honest."""
    (tmp_path / "b3").mkdir(parents=True, exist_ok=True)
    (tmp_path / "b3" / "cotahist.db").write_bytes(b"")   # the 0-byte case
    r = client.get("/webui")
    assert r.status_code == 200
    assert 'id="first-load-banner"' in r.text     # the banner stays
